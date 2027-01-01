from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import numpy as np

from app.core.ai_config import AISettings
from app.services.ai.classification import (
    DocumentClassification,
    assert_customer_safe,
    collection_name_for_classification,
)
from app.services.ai.exceptions import (
    InvalidClassificationError,
    VectorStoreCorruptedError,
    VectorStoreError,
)

SCHEMA_VERSION = "1"
MAX_TOP_K = 50
MAX_VECTOR_DIM = 16384
_SAFE_COLLECTION_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_EMBEDDING_DIM_META_RE = re.compile(r"^[1-9]\d*$")
_REQUIRED_DOC_COLS = frozenset(
    {
        "doc_id",
        "filename",
        "relative_path",
        "file_hash",
        "classification",
        "page_count",
        "chunk_count",
        "updated_at",
    }
)
_REQUIRED_CHUNK_COLS = frozenset(
    {
        "chunk_id",
        "doc_id",
        "filename",
        "page_number",
        "section",
        "chunk_index",
        "classification",
        "text",
        "embedding",
    }
)


@dataclass(frozen=True, slots=True)
class ChunkRecord:
    chunk_id: str
    doc_id: str
    filename: str
    page_number: int
    section: str | None
    chunk_index: int
    classification: DocumentClassification
    text: str
    embedding: list[float]


@dataclass(frozen=True, slots=True)
class StoredDocumentInfo:
    doc_id: str
    filename: str
    relative_path: str
    file_hash: str
    classification: DocumentClassification
    page_count: int
    chunk_count: int
    updated_at: str


@dataclass(frozen=True, slots=True)
class SearchResult:
    chunk_id: str
    doc_id: str
    filename: str
    page_number: int
    section: str | None
    classification: DocumentClassification
    text: str
    score: float


@dataclass(frozen=True, slots=True)
class CollectionStats:
    collection: str
    classification: DocumentClassification
    ready: bool
    document_count: int
    chunk_count: int
    embedding_model: str | None
    embedding_dim: int | None
    error: str | None = None


def _normalize_vector_f32(raw_vec: Iterable[float], *, label: str) -> np.ndarray:
    try:
        arr64 = np.asarray(list(raw_vec), dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise VectorStoreError(f"{label} contains non-numeric values.") from exc

    if arr64.ndim != 1 or arr64.size == 0 or arr64.size > MAX_VECTOR_DIM:
        raise VectorStoreError(f"{label} has invalid vector dimensions.")
    if not np.all(np.isfinite(arr64)):
        raise VectorStoreError(f"{label} contains NaN or Inf values.")

    norm = float(np.linalg.norm(arr64))
    if norm <= 0.0 or not np.isfinite(norm):
        raise VectorStoreError(f"{label} has invalid L2 norm.")

    unit_vec = (arr64 / norm).astype(np.float32)
    if not np.all(np.isfinite(unit_vec)):
        raise VectorStoreError(f"{label} overflowed during float32 normalization.")
    return unit_vec


class SQLiteVectorStore:
    """
    Persistent local vector store backed by SQLite + NumPy.

    Strict isolation invariant:
    Each DocumentClassification is stored in its own physically separate SQLite
    database file (`<collection_name>.db`). Customer-facing queries use
    `search_customer_safe`, which only ever opens the `customer_safe` database.
    """

    def __init__(self, settings: AISettings) -> None:
        self._settings = settings
        self._base_dir = settings.resolve_vector_store_dir()

    def _validated_collection_name(self, classification: DocumentClassification) -> str:
        name = collection_name_for_classification(classification, self._settings).strip().lower()
        if not _SAFE_COLLECTION_RE.fullmatch(name):
            raise VectorStoreError("Invalid vector collection name configuration.")
        return name

    def _db_path_for(self, classification: DocumentClassification) -> Path:
        collection_name = self._validated_collection_name(classification)
        candidate = (self._base_dir / f"{collection_name}.db").resolve()
        try:
            candidate.relative_to(self._base_dir)
        except ValueError as exc:
            raise VectorStoreError("Vector store path escapes configured base directory.") from exc
        return candidate

    def _connect(self, db_path: Path, *, create_if_missing: bool) -> sqlite3.Connection:
        if create_if_missing:
            db_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(str(db_path), timeout=10.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 5000;")
            if create_if_missing:
                conn.execute("PRAGMA journal_mode = WAL;")
            return conn
        except sqlite3.DatabaseError as exc:
            raise VectorStoreCorruptedError(
                detail=f"Unable to open vector store database {db_path.name}: {exc}"
            ) from exc

    def _ensure_schema(
        self,
        conn: sqlite3.Connection,
        classification: DocumentClassification,
    ) -> None:
        collection_name = self._validated_collection_name(classification)
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS collection_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS documents (
                    doc_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    relative_path TEXT NOT NULL,
                    file_hash TEXT NOT NULL,
                    classification TEXT NOT NULL,
                    page_count INTEGER NOT NULL,
                    chunk_count INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY,
                    doc_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    page_number INTEGER NOT NULL,
                    section TEXT,
                    chunk_index INTEGER NOT NULL,
                    classification TEXT NOT NULL,
                    text TEXT NOT NULL,
                    embedding BLOB NOT NULL,
                    UNIQUE (doc_id, chunk_index),
                    FOREIGN KEY (doc_id) REFERENCES documents (doc_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON chunks (doc_id);
                CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents (file_hash);
                """
            )
            meta = self._read_meta(conn)
            stored_cls = meta.get("classification")
            if stored_cls is None:
                conn.execute(
                    "INSERT INTO collection_meta (key, value) VALUES (?, ?);",
                    ("classification", classification.value),
                )
                conn.execute(
                    "INSERT INTO collection_meta (key, value) VALUES (?, ?);",
                    ("collection_name", collection_name),
                )
                conn.execute(
                    "INSERT INTO collection_meta (key, value) VALUES (?, ?);",
                    ("schema_version", SCHEMA_VERSION),
                )
            else:
                self._validate_meta(meta, classification, collection_name)
        except VectorStoreCorruptedError:
            raise
        except sqlite3.DatabaseError as exc:
            raise VectorStoreCorruptedError(
                detail=f"Vector store schema initialization failed: {exc}"
            ) from exc

    @staticmethod
    def _read_meta(conn: sqlite3.Connection) -> dict[str, str]:
        rows = conn.execute("SELECT key, value FROM collection_meta;").fetchall()
        return {str(r["key"]): str(r["value"]) for r in rows}

    @staticmethod
    def _parse_embedding_dim(raw_value: object) -> int:
        if (
            not isinstance(raw_value, str)
            or _EMBEDDING_DIM_META_RE.fullmatch(raw_value) is None
        ):
            raise VectorStoreCorruptedError(
                detail=f"Invalid embedding_dim metadata '{raw_value}'"
            )
        dim = int(raw_value)
        if dim < 1 or dim > MAX_VECTOR_DIM:
            raise VectorStoreCorruptedError(
                detail=f"Invalid embedding_dim metadata '{raw_value}'"
            )
        return dim

    @classmethod
    def _validate_meta(
        cls,
        meta: dict[str, str],
        classification: DocumentClassification,
        collection_name: str,
    ) -> None:
        if meta.get("classification") != classification.value:
            raise VectorStoreCorruptedError(
                detail=(
                    f"Collection classification mismatch: expected "
                    f"{classification.value}, found {meta.get('classification')}"
                )
            )
        if meta.get("collection_name") != collection_name:
            raise VectorStoreCorruptedError(
                detail=(
                    f"Collection name mismatch: expected {collection_name}, "
                    f"found {meta.get('collection_name')}"
                )
            )
        if meta.get("schema_version") != SCHEMA_VERSION:
            raise VectorStoreCorruptedError(
                detail=f"Unsupported schema_version '{meta.get('schema_version')}'"
            )
        dim_raw = meta.get("embedding_dim")
        if dim_raw is not None:
            cls._parse_embedding_dim(dim_raw)

    def _verify_integrity(
        self,
        conn: sqlite3.Connection,
        classification: DocumentClassification,
    ) -> dict[str, str]:
        try:
            row = conn.execute("PRAGMA quick_check;").fetchone()
        except sqlite3.DatabaseError as exc:
            raise VectorStoreCorruptedError(detail=f"Database integrity check failed: {exc}") from exc

        if row is None or str(row[0]).lower() != "ok":
            raise VectorStoreCorruptedError(detail="SQLite quick_check reported corruption")

        tables = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }
        required = {"collection_meta", "documents", "chunks"}
        if not required.issubset(tables):
            raise VectorStoreCorruptedError(
                detail=f"Missing required vector store tables: {sorted(required - tables)}"
            )

        doc_cols = {
            str(r["name"])
            for r in conn.execute("PRAGMA table_info(documents);").fetchall()
        }
        if not _REQUIRED_DOC_COLS.issubset(doc_cols):
            raise VectorStoreCorruptedError(detail="Corrupted or incompatible documents table schema")

        chunk_cols = {
            str(r["name"])
            for r in conn.execute("PRAGMA table_info(chunks);").fetchall()
        }
        if not _REQUIRED_CHUNK_COLS.issubset(chunk_cols):
            raise VectorStoreCorruptedError(detail="Corrupted or incompatible chunks table schema")

        meta = self._read_meta(conn)
        self._validate_meta(
            meta,
            classification,
            self._validated_collection_name(classification),
        )
        return meta

    def get_document_hash(
        self,
        doc_id: str,
        classification: DocumentClassification,
    ) -> str | None:
        db_path = self._db_path_for(classification)
        if not db_path.exists():
            return None

        conn = self._connect(db_path, create_if_missing=False)
        try:
            self._verify_integrity(conn, classification)
            row = conn.execute(
                "SELECT file_hash, classification FROM documents WHERE doc_id = ?;",
                (doc_id,),
            ).fetchone()
            if row is None:
                return None
            if row["classification"] != classification.value:
                raise VectorStoreCorruptedError(
                    detail="Stored document classification does not match collection"
                )
            return str(row["file_hash"])
        except sqlite3.DatabaseError as exc:
            raise VectorStoreCorruptedError(detail=f"Failed to query document hash: {exc}") from exc
        finally:
            conn.close()

    def find_document_by_hash(
        self,
        file_hash: str,
        classification: DocumentClassification,
    ) -> StoredDocumentInfo | None:
        db_path = self._db_path_for(classification)
        if not db_path.exists():
            return None

        conn = self._connect(db_path, create_if_missing=False)
        try:
            self._verify_integrity(conn, classification)
            row = conn.execute(
                """
                SELECT doc_id, filename, relative_path, file_hash,
                       classification, page_count, chunk_count, updated_at
                FROM documents
                WHERE file_hash = ?
                LIMIT 1;
                """,
                (file_hash,),
            ).fetchone()
            if row is None:
                return None
            return StoredDocumentInfo(
                doc_id=str(row["doc_id"]),
                filename=str(row["filename"]),
                relative_path=str(row["relative_path"]),
                file_hash=str(row["file_hash"]),
                classification=DocumentClassification(str(row["classification"])),
                page_count=int(row["page_count"]),
                chunk_count=int(row["chunk_count"]),
                updated_at=str(row["updated_at"]),
            )
        except sqlite3.DatabaseError as exc:
            raise VectorStoreCorruptedError(detail=f"Failed checking duplicate hash: {exc}") from exc
        finally:
            conn.close()

    def upsert_document(
        self,
        *,
        doc_id: str,
        filename: str,
        relative_path: str,
        file_hash: str,
        classification: DocumentClassification,
        page_count: int,
        chunks: Iterable[ChunkRecord],
        embedding_model: str,
    ) -> int:
        if not doc_id or not filename or not file_hash:
            raise VectorStoreError("Document identifiers and file_hash must be non-empty.")

        chunk_list = list(chunks)
        if not chunk_list:
            raise VectorStoreError("Cannot index a document with zero chunks.")

        expected_dim = len(chunk_list[0].embedding)
        if expected_dim == 0 or expected_dim > MAX_VECTOR_DIM:
            raise VectorStoreError("Invalid chunk embedding dimension.")

        seen_chunk_ids: set[str] = set()
        seen_indices: set[int] = set()
        prepared_rows: list[tuple[object, ...]] = []

        for chunk in chunk_list:
            if not chunk.chunk_id or chunk.doc_id != doc_id:
                raise VectorStoreError("Chunk record doc_id/chunk_id consistency check failed.")
            if chunk.chunk_id in seen_chunk_ids:
                raise VectorStoreError(f"Duplicate chunk_id '{chunk.chunk_id}'.")
            if chunk.chunk_index < 0 or chunk.chunk_index in seen_indices:
                raise VectorStoreError(f"Invalid or duplicate chunk_index {chunk.chunk_index}.")
            if chunk.classification != classification:
                raise InvalidClassificationError(
                    "Chunk classification does not match target document classification."
                )
            if len(chunk.embedding) != expected_dim:
                raise VectorStoreError("All chunks in a document must share embedding dimensions.")

            seen_chunk_ids.add(chunk.chunk_id)
            seen_indices.add(chunk.chunk_index)

            unit_vec = _normalize_vector_f32(
                chunk.embedding,
                label=f"Chunk {chunk.chunk_id}",
            )
            prepared_rows.append(
                (
                    chunk.chunk_id,
                    chunk.doc_id,
                    chunk.filename,
                    chunk.page_number,
                    chunk.section,
                    chunk.chunk_index,
                    classification.value,
                    chunk.text,
                    unit_vec.tobytes(),
                )
            )

        db_path = self._db_path_for(classification)
        conn = self._connect(db_path, create_if_missing=True)
        try:
            with conn:
                self._ensure_schema(conn, classification)
                self._verify_integrity(conn, classification)
                meta = self._read_meta(conn)

                stored_model = meta.get("embedding_model")
                stored_dim_raw = meta.get("embedding_dim")
                if stored_model is not None and stored_model != embedding_model:
                    raise VectorStoreError(
                        f"Collection uses embedding model '{stored_model}', "
                        f"cannot mix with '{embedding_model}' without re-indexing."
                    )
                if stored_dim_raw is not None:
                    stored_dim = self._parse_embedding_dim(stored_dim_raw)
                    if stored_dim != expected_dim:
                        raise VectorStoreError(
                            f"Collection uses dimension {stored_dim}, "
                            f"cannot mix with dimension {expected_dim}."
                        )

                if stored_model is None:
                    conn.execute(
                        "INSERT OR REPLACE INTO collection_meta (key, value) VALUES (?, ?);",
                        ("embedding_model", embedding_model),
                    )
                if stored_dim_raw is None:
                    conn.execute(
                        "INSERT OR REPLACE INTO collection_meta (key, value) VALUES (?, ?);",
                        ("embedding_dim", str(expected_dim)),
                    )

                conn.execute("DELETE FROM documents WHERE doc_id = ?;", (doc_id,))

                updated_at = datetime.now(timezone.utc).isoformat()
                conn.execute(
                    """
                    INSERT INTO documents (
                        doc_id, filename, relative_path, file_hash,
                        classification, page_count, chunk_count, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        doc_id,
                        filename,
                        relative_path,
                        file_hash,
                        classification.value,
                        page_count,
                        len(prepared_rows),
                        updated_at,
                    ),
                )
                conn.executemany(
                    """
                    INSERT INTO chunks (
                        chunk_id, doc_id, filename, page_number, section,
                        chunk_index, classification, text, embedding
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    prepared_rows,
                )
            return len(prepared_rows)
        except sqlite3.DatabaseError as exc:
            raise VectorStoreCorruptedError(
                detail=f"Failed writing document '{filename}' to vector store: {exc}"
            ) from exc
        finally:
            conn.close()

    def delete_document(
        self,
        doc_id: str,
        classification: DocumentClassification,
    ) -> bool:
        db_path = self._db_path_for(classification)
        if not db_path.exists():
            return False

        conn = self._connect(db_path, create_if_missing=False)
        try:
            self._verify_integrity(conn, classification)
            with conn:
                cursor = conn.execute(
                    "DELETE FROM documents WHERE doc_id = ?;",
                    (doc_id,),
                )
                return cursor.rowcount > 0
        except sqlite3.DatabaseError as exc:
            raise VectorStoreCorruptedError(detail=f"Failed deleting document: {exc}") from exc
        finally:
            conn.close()

    def list_documents(
        self,
        classification: DocumentClassification,
    ) -> list[StoredDocumentInfo]:
        db_path = self._db_path_for(classification)
        if not db_path.exists():
            return []

        conn = self._connect(db_path, create_if_missing=False)
        try:
            self._verify_integrity(conn, classification)
            rows = conn.execute(
                """
                SELECT doc_id, filename, relative_path, file_hash,
                       classification, page_count, chunk_count, updated_at
                FROM documents
                ORDER BY filename ASC;
                """
            ).fetchall()
            return [
                StoredDocumentInfo(
                    doc_id=str(r["doc_id"]),
                    filename=str(r["filename"]),
                    relative_path=str(r["relative_path"]),
                    file_hash=str(r["file_hash"]),
                    classification=DocumentClassification(str(r["classification"])),
                    page_count=int(r["page_count"]),
                    chunk_count=int(r["chunk_count"]),
                    updated_at=str(r["updated_at"]),
                )
                for r in rows
            ]
        except sqlite3.DatabaseError as exc:
            raise VectorStoreCorruptedError(detail=f"Failed listing documents: {exc}") from exc
        finally:
            conn.close()

    def get_collection_stats(
        self,
        classification: DocumentClassification,
    ) -> CollectionStats:
        collection_name = self._validated_collection_name(classification)
        db_path = self._db_path_for(classification)
        if not db_path.exists():
            return CollectionStats(
                collection=collection_name,
                classification=classification,
                ready=True,
                document_count=0,
                chunk_count=0,
                embedding_model=None,
                embedding_dim=None,
                error=None,
            )

        conn = self._connect(db_path, create_if_missing=False)
        try:
            meta = self._verify_integrity(conn, classification)
            doc_count = int(conn.execute("SELECT COUNT(*) FROM documents;").fetchone()[0])
            chunk_count = int(conn.execute("SELECT COUNT(*) FROM chunks;").fetchone()[0])
            dim_raw = meta.get("embedding_dim")
            return CollectionStats(
                collection=collection_name,
                classification=classification,
                ready=True,
                document_count=doc_count,
                chunk_count=chunk_count,
                embedding_model=meta.get("embedding_model"),
                embedding_dim=(
                    self._parse_embedding_dim(dim_raw) if dim_raw is not None else None
                ),
                error=None,
            )
        except VectorStoreCorruptedError as exc:
            return CollectionStats(
                collection=collection_name,
                classification=classification,
                ready=False,
                document_count=0,
                chunk_count=0,
                embedding_model=None,
                embedding_dim=None,
                error=exc.user_message,
            )
        except sqlite3.DatabaseError as exc:
            return CollectionStats(
                collection=collection_name,
                classification=classification,
                ready=False,
                document_count=0,
                chunk_count=0,
                embedding_model=None,
                embedding_dim=None,
                error=f"Database error: {exc}",
            )
        finally:
            conn.close()

    def search_customer_safe(
        self,
        query_embedding: list[float],
        *,
        top_k: int | None = None,
        min_score: float | None = None,
        embedding_model: str | None = None,
    ) -> list[SearchResult]:
        """
        Customer-facing semantic search.
        Strictly hard-wired to DocumentClassification.CUSTOMER_SAFE.
        """
        classification = DocumentClassification.CUSTOMER_SAFE
        assert_customer_safe(classification)
        return self._search_isolated_collection(
            classification=classification,
            query_embedding=query_embedding,
            top_k=top_k,
            min_score=min_score,
            embedding_model=embedding_model,
        )

    def search_collection(
        self,
        *,
        classification: DocumentClassification,
        query_embedding: list[float],
        top_k: int | None = None,
        min_score: float | None = None,
        embedding_model: str | None = None,
    ) -> list[SearchResult]:
        """
        Service-layer search for an explicit classification (for future internal/admin use).
        Not exposed to customer routes in Batch 1.
        """
        if not isinstance(classification, DocumentClassification):
            raise InvalidClassificationError("Explicit DocumentClassification is required.")
        return self._search_isolated_collection(
            classification=classification,
            query_embedding=query_embedding,
            top_k=top_k,
            min_score=min_score,
            embedding_model=embedding_model,
        )

    @staticmethod
    def _validate_search_params(
        *,
        top_k: int | None,
        min_score: float | None,
        default_top_k: int,
        default_threshold: float,
    ) -> tuple[int, float]:
        resolved_top_k = default_top_k if top_k is None else top_k
        if isinstance(resolved_top_k, bool) or not isinstance(resolved_top_k, int):
            raise VectorStoreError("top_k must be an integer.")
        if resolved_top_k < 1 or resolved_top_k > MAX_TOP_K:
            raise VectorStoreError(f"top_k must be between 1 and {MAX_TOP_K}.")

        resolved_threshold = default_threshold if min_score is None else min_score
        if isinstance(resolved_threshold, bool) or not isinstance(resolved_threshold, (int, float)):
            raise VectorStoreError("min_score must be a numeric value.")
        resolved_threshold_f = float(resolved_threshold)
        if not np.isfinite(resolved_threshold_f) or not (0.0 <= resolved_threshold_f <= 1.0):
            raise VectorStoreError("min_score must be between 0.0 and 1.0.")

        return resolved_top_k, resolved_threshold_f

    def _search_isolated_collection(
        self,
        *,
        classification: DocumentClassification,
        query_embedding: list[float],
        top_k: int | None,
        min_score: float | None,
        embedding_model: str | None,
    ) -> list[SearchResult]:
        resolved_k, threshold = self._validate_search_params(
            top_k=top_k,
            min_score=min_score,
            default_top_k=self._settings.AI_RAG_TOP_K,
            default_threshold=self._settings.AI_RAG_SIMILARITY_THRESHOLD,
        )
        query_vec = _normalize_vector_f32(query_embedding, label="Query embedding")

        db_path = self._db_path_for(classification)
        if not db_path.exists():
            return []

        conn = self._connect(db_path, create_if_missing=False)
        try:
            meta = self._verify_integrity(conn, classification)

            stored_model = meta.get("embedding_model")
            expected_model = embedding_model or self._settings.AI_EMBEDDING_MODEL
            if stored_model and stored_model != expected_model:
                raise VectorStoreError(
                    f"Collection indexed with '{stored_model}', query uses '{expected_model}'."
                )

            stored_dim_raw = meta.get("embedding_dim")
            if stored_dim_raw is not None:
                stored_dim = self._parse_embedding_dim(stored_dim_raw)
                if stored_dim != int(query_vec.size):
                    raise VectorStoreError(
                        f"Embedding dimension mismatch: index={stored_dim}, query={query_vec.size}."
                    )

            rows = conn.execute(
                """
                SELECT chunk_id, doc_id, filename, page_number, section,
                       classification, text, embedding
                FROM chunks;
                """
            ).fetchall()

            if not rows:
                return []

            dim = int(query_vec.size)
            expected_bytes = dim * 4
            matrix = np.empty((len(rows), dim), dtype=np.float32)

            for idx, r in enumerate(rows):
                if str(r["classification"]) != classification.value:
                    raise VectorStoreCorruptedError(
                        detail="Isolated collection contains cross-classification chunk"
                    )
                blob = bytes(r["embedding"])
                if len(blob) != expected_bytes:
                    raise VectorStoreCorruptedError(
                        detail=(
                            f"Corrupted embedding length for chunk {r['chunk_id']}: "
                            f"expected {expected_bytes} bytes, got {len(blob)}"
                        )
                    )
                vec = np.frombuffer(blob, dtype=np.float32)
                if not np.all(np.isfinite(vec)):
                    raise VectorStoreCorruptedError(
                        detail=f"Non-finite vector data in chunk {r['chunk_id']}"
                    )
                matrix[idx] = vec

            scores = matrix @ query_vec
            ranked_indices = np.argsort(scores)[::-1]
            limit = min(resolved_k, len(rows))

            results: list[SearchResult] = []
            for raw_idx in ranked_indices:
                idx = int(raw_idx)
                score = float(scores[idx])
                if not np.isfinite(score):
                    raise VectorStoreCorruptedError(detail="Non-finite similarity score computed")
                clamped_score = max(0.0, min(1.0, score))
                if clamped_score < threshold:
                    break
                row = rows[idx]
                results.append(
                    SearchResult(
                        chunk_id=str(row["chunk_id"]),
                        doc_id=str(row["doc_id"]),
                        filename=str(row["filename"]),
                        page_number=int(row["page_number"]),
                        section=str(row["section"]) if row["section"] is not None else None,
                        classification=classification,
                        text=str(row["text"]),
                        score=round(clamped_score, 4),
                    )
                )
                if len(results) >= limit:
                    break

            return results
        except sqlite3.DatabaseError as exc:
            raise VectorStoreCorruptedError(detail=f"Vector store search failed: {exc}") from exc
        finally:
            conn.close()