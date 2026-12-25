from __future__ import annotations

import asyncio
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import pymupdf

from app.core.ai_config import AISettings
from app.services.ai.classification import DocumentClassification, parse_classification
from app.services.ai.embeddings import EmbeddingService
from app.services.ai.exceptions import InvalidClassificationError, PDFIngestionError
from app.services.ai.vector_store import ChunkRecord, SQLiteVectorStore

_WHITESPACE_RE = re.compile(r"[ \t\r\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ALNUM_RE = re.compile(r"[A-Za-z0-9]")

MIN_MEANINGFUL_CHUNK_CHARS = 30
MIN_MEANINGFUL_ALNUM_COUNT = 12


@dataclass(frozen=True, slots=True)
class ExtractedPage:
    page_number: int
    section: str | None
    text: str


@dataclass(frozen=True, slots=True)
class TextChunk:
    chunk_index: int
    page_number: int
    section: str | None
    text: str


@dataclass(frozen=True, slots=True)
class IngestionFileResult:
    relative_path: str
    classification: str | None
    status: str  # indexed | updated | skipped_unchanged | skipped_duplicate | skipped_empty | failed
    chunk_count: int = 0
    page_count: int = 0
    error: str | None = None


@dataclass(slots=True)
class IngestionSummary:
    total_files_scanned: int = 0
    indexed: int = 0
    updated: int = 0
    skipped_unchanged: int = 0
    skipped_duplicate: int = 0
    skipped_empty: int = 0
    pruned: int = 0
    failed: int = 0
    total_chunks_indexed: int = 0
    results: list[IngestionFileResult] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _clean_text(raw: str) -> str:
    cleaned = _CONTROL_CHARS_RE.sub("", raw)
    lines = [_WHITESPACE_RE.sub(" ", line).strip() for line in cleaned.splitlines()]
    joined = "\n".join(lines)
    return _MULTI_NEWLINE_RE.sub("\n\n", joined).strip()


def _is_meaningful_chunk(text: str) -> bool:
    if len(text) < MIN_MEANINGFUL_CHUNK_CHARS:
        return False
    return len(_ALNUM_RE.findall(text)) >= MIN_MEANINGFUL_ALNUM_COUNT


def _infer_section_from_page(text: str) -> str | None:
    for line in text.splitlines():
        candidate = line.strip()
        if 3 <= len(candidate) <= 80 and not candidate.endswith("."):
            if candidate.istitle() or candidate.isupper() or candidate.startswith("#"):
                return candidate.lstrip("# ").strip()
    return None


def _build_toc_page_map(doc: pymupdf.Document) -> dict[int, str]:
    toc_map: dict[int, str] = {}
    try:
        toc = doc.get_toc(simple=True)
    except Exception:
        return toc_map

    for item in toc:
        if len(item) >= 3 and isinstance(item[1], str) and isinstance(item[2], int):
            title = item[1].strip()
            page_num = item[2]
            if title and page_num >= 1:
                toc_map[page_num] = title
    return toc_map


def validate_pdf_file(
    pdf_path: Path,
    *,
    max_file_bytes: int,
) -> None:
    """Validate file existence, extension, non-empty/bounded size, and PDF magic header."""
    if not pdf_path.exists() or not pdf_path.is_file():
        raise PDFIngestionError(f"PDF file not found: {pdf_path.name}")
    if pdf_path.suffix.lower() != ".pdf":
        raise PDFIngestionError(f"Unsupported file type '{pdf_path.name}'; only .pdf is allowed.")

    size_bytes = pdf_path.stat().st_size
    if size_bytes == 0:
        raise PDFIngestionError(f"PDF file '{pdf_path.name}' is 0 bytes.")
    if size_bytes > max_file_bytes:
        raise PDFIngestionError(
            f"PDF '{pdf_path.name}' ({size_bytes} bytes) exceeds limit of {max_file_bytes} bytes."
        )

    with pdf_path.open("rb") as handle:
        header = handle.read(5)
    if header != b"%PDF-":
        raise PDFIngestionError(f"File '{pdf_path.name}' does not have a valid %PDF- header.")


def extract_pdf_pages(
    pdf_path: Path,
    *,
    max_file_bytes: int = 25 * 1024 * 1024,
    max_pages: int = 300,
) -> tuple[int, list[ExtractedPage]]:
    """
    Extract cleaned text per page from a validated local PDF using PyMuPDF.
    Returns (total_page_count, non_empty_extracted_pages).
    """
    validate_pdf_file(pdf_path, max_file_bytes=max_file_bytes)

    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception as exc:
        raise PDFIngestionError(
            f"Unable to open PDF '{pdf_path.name}'.",
            detail=str(exc),
        ) from exc

    try:
        if doc.is_encrypted and not doc.authenticate(""):
            raise PDFIngestionError(
                f"PDF '{pdf_path.name}' is password-protected and cannot be ingested."
            )

        total_pages = len(doc)
        if total_pages > max_pages:
            raise PDFIngestionError(
                f"PDF '{pdf_path.name}' has {total_pages} pages, exceeding limit of {max_pages}."
            )
        if total_pages == 0:
            return 0, []

        toc_map = _build_toc_page_map(doc)
        active_section: str | None = None
        pages: list[ExtractedPage] = []

        for idx in range(total_pages):
            page_number = idx + 1
            if page_number in toc_map:
                active_section = toc_map[page_number]

            try:
                page = doc.load_page(idx)
                raw_text = page.get_text("text") or ""
            except Exception as exc:
                raise PDFIngestionError(
                    f"Failed extracting text from '{pdf_path.name}' page {page_number}.",
                    detail=str(exc),
                ) from exc

            cleaned = _clean_text(raw_text)
            if not cleaned:
                continue

            page_section = (
                toc_map.get(page_number)
                or _infer_section_from_page(cleaned)
                or active_section
            )
            if page_section:
                active_section = page_section

            pages.append(
                ExtractedPage(
                    page_number=page_number,
                    section=page_section,
                    text=cleaned,
                )
            )

        return total_pages, pages
    finally:
        doc.close()


def chunk_text(
    text: str,
    *,
    chunk_size: int,
    chunk_overlap: int,
) -> list[str]:
    """Split normalized text into overlapping boundary-aware chunks."""
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size")

    cleaned = _clean_text(text)
    if not cleaned:
        return []

    if len(cleaned) <= chunk_size:
        return [cleaned] if _is_meaningful_chunk(cleaned) else []

    chunks: list[str] = []
    start = 0
    text_len = len(cleaned)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len:
            min_split = start + int(chunk_size * 0.5)
            split_pos = -1
            for sep in ("\n\n", "\n", ". ", "? ", "! ", " "):
                candidate = cleaned.rfind(sep, min_split, end)
                if candidate != -1:
                    split_pos = candidate + len(sep)
                    break
            if split_pos > start:
                end = split_pos

        piece = cleaned[start:end].strip()
        if _is_meaningful_chunk(piece):
            chunks.append(piece)

        if end >= text_len:
            break

        start = max(start + 1, end - chunk_overlap)

    return chunks


def chunk_extracted_pages(
    pages: Iterable[ExtractedPage],
    *,
    chunk_size: int,
    chunk_overlap: int,
) -> list[TextChunk]:
    all_chunks: list[TextChunk] = []
    running_index = 0
    for page in pages:
        for piece in chunk_text(
            page.text,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        ):
            all_chunks.append(
                TextChunk(
                    chunk_index=running_index,
                    page_number=page.page_number,
                    section=page.section,
                    text=piece,
                )
            )
            running_index += 1
    return all_chunks


def _compute_file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(65536)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


class PDFIngestionPipeline:
    """Controlled operator pipeline for classifying, chunking, embedding, and indexing PDFs."""

    def __init__(
        self,
        settings: AISettings,
        embedding_service: EmbeddingService,
        vector_store: SQLiteVectorStore,
    ) -> None:
        self._settings = settings
        self._embeddings = embedding_service
        self._store = vector_store

    def _ensure_within_kb(self, path: Path, kb_root: Path) -> Path:
        if path.is_symlink():
            raise PDFIngestionError(
                f"Symlinks are not permitted in the knowledge base: '{path.name}'."
            )
        resolved = path.resolve(strict=True)
        try:
            resolved.relative_to(kb_root)
        except ValueError as exc:
            raise PDFIngestionError(
                f"Access denied: '{path.name}' is outside the controlled knowledge-base directory."
            ) from exc
        return resolved

    def _resolve_classification(
        self,
        pdf_path: Path,
        kb_root: Path,
        explicit_classification: DocumentClassification | None = None,
    ) -> DocumentClassification:
        rel_parts = pdf_path.relative_to(kb_root).parts
        folder_classification: DocumentClassification | None = None
        if len(rel_parts) >= 2:
            folder_classification = parse_classification(rel_parts[0])

        sidecar_path = pdf_path.with_suffix(".meta.json")
        sidecar_classification: DocumentClassification | None = None
        if sidecar_path.exists():
            self._ensure_within_kb(sidecar_path, kb_root)
            try:
                meta = json.loads(sidecar_path.read_text(encoding="utf-8"))
                if not isinstance(meta, dict):
                    raise InvalidClassificationError(
                        f"Metadata sidecar for '{pdf_path.name}' must be a JSON object."
                    )
                sidecar_classification = parse_classification(meta.get("classification"))
            except InvalidClassificationError:
                raise
            except Exception as exc:
                raise InvalidClassificationError(
                    f"Invalid metadata sidecar for '{pdf_path.name}'."
                ) from exc

        candidates = [
            c
            for c in (explicit_classification, folder_classification, sidecar_classification)
            if c is not None
        ]
        if not candidates:
            raise InvalidClassificationError(
                f"Missing classification for '{pdf_path.name}'. Place PDFs inside "
                "customer_safe/, internal_business/, or internal_technical_security/."
            )
        if len(set(candidates)) > 1:
            raise InvalidClassificationError(
                f"Conflicting classifications detected for '{pdf_path.name}'."
            )
        return candidates[0]

    def discover_pdfs(
        self,
        *,
        kb_dir: Path | None = None,
        classification_filter: DocumentClassification | None = None,
    ) -> list[Path]:
        kb_root = (kb_dir or self._settings.resolve_kb_dir()).resolve()
        if not kb_root.exists() or not kb_root.is_dir():
            raise PDFIngestionError(f"Knowledge base directory does not exist: {kb_root}")

        pdfs: list[Path] = []
        for candidate in sorted(kb_root.rglob("*.pdf")):
            if candidate.is_file():
                self._ensure_within_kb(candidate, kb_root)
                if classification_filter is not None:
                    rel_parts = candidate.relative_to(kb_root).parts
                    if len(rel_parts) < 2:
                        continue
                    try:
                        folder_cls = parse_classification(rel_parts[0])
                    except InvalidClassificationError:
                        continue
                    if folder_cls != classification_filter:
                        continue
                pdfs.append(candidate)
        return pdfs

    async def ingest_file(
        self,
        pdf_path: Path,
        *,
        kb_dir: Path | None = None,
        classification: DocumentClassification | None = None,
        force_reindex: bool = False,
        dry_run: bool = False,
    ) -> IngestionFileResult:
        kb_root = (kb_dir or self._settings.resolve_kb_dir()).resolve()
        resolved_pdf = self._ensure_within_kb(pdf_path, kb_root)
        rel_path = resolved_pdf.relative_to(kb_root).as_posix()

        resolved_cls = self._resolve_classification(
            resolved_pdf,
            kb_root,
            explicit_classification=classification,
        )
        doc_id = hashlib.sha256(f"{resolved_cls.value}:{rel_path}".encode("utf-8")).hexdigest()[:32]

        validate_pdf_file(
            resolved_pdf,
            max_file_bytes=self._settings.AI_MAX_PDF_FILE_BYTES,
        )
        file_hash = await asyncio.to_thread(_compute_file_sha256, resolved_pdf)

        existing_hash = await asyncio.to_thread(
            self._store.get_document_hash, doc_id, resolved_cls
        )
        if existing_hash == file_hash and not force_reindex:
            return IngestionFileResult(
                relative_path=rel_path,
                classification=resolved_cls.value,
                status="skipped_unchanged",
            )

        duplicate_doc = await asyncio.to_thread(
            self._store.find_document_by_hash, file_hash, resolved_cls
        )
        if duplicate_doc is not None and duplicate_doc.doc_id != doc_id and not force_reindex:
            return IngestionFileResult(
                relative_path=rel_path,
                classification=resolved_cls.value,
                status="skipped_duplicate",
            )

        page_count, extracted_pages = await asyncio.to_thread(
            extract_pdf_pages,
            resolved_pdf,
            max_file_bytes=self._settings.AI_MAX_PDF_FILE_BYTES,
            max_pages=self._settings.AI_MAX_PDF_PAGES,
        )
        if not extracted_pages:
            return IngestionFileResult(
                relative_path=rel_path,
                classification=resolved_cls.value,
                status="skipped_empty",
                page_count=page_count,
            )

        chunks = chunk_extracted_pages(
            extracted_pages,
            chunk_size=self._settings.AI_CHUNK_SIZE,
            chunk_overlap=self._settings.AI_CHUNK_OVERLAP,
        )
        if not chunks:
            return IngestionFileResult(
                relative_path=rel_path,
                classification=resolved_cls.value,
                status="skipped_empty",
                page_count=page_count,
            )

        if dry_run:
            return IngestionFileResult(
                relative_path=rel_path,
                classification=resolved_cls.value,
                status="updated" if existing_hash is not None else "indexed",
                chunk_count=len(chunks),
                page_count=page_count,
            )

        vectors = await self._embeddings.embed_documents([c.text for c in chunks])
        records = [
            ChunkRecord(
                chunk_id=f"{doc_id}:{chunk.chunk_index}",
                doc_id=doc_id,
                filename=resolved_pdf.name,
                page_number=chunk.page_number,
                section=chunk.section,
                chunk_index=chunk.chunk_index,
                classification=resolved_cls,
                text=chunk.text,
                embedding=vector,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]

        stored_count = await asyncio.to_thread(
            self._store.upsert_document,
            doc_id=doc_id,
            filename=resolved_pdf.name,
            relative_path=rel_path,
            file_hash=file_hash,
            classification=resolved_cls,
            page_count=page_count,
            chunks=records,
            embedding_model=self._embeddings.model_name,
        )

        return IngestionFileResult(
            relative_path=rel_path,
            classification=resolved_cls.value,
            status="updated" if existing_hash is not None else "indexed",
            chunk_count=stored_count,
            page_count=page_count,
        )

    async def ingest_directory(
        self,
        *,
        kb_dir: Path | None = None,
        classification_filter: DocumentClassification | None = None,
        force_reindex: bool = False,
        prune_deleted: bool = False,
        dry_run: bool = False,
    ) -> IngestionSummary:
        kb_root = (kb_dir or self._settings.resolve_kb_dir()).resolve()
        summary = IngestionSummary()

        pdfs = self.discover_pdfs(
            kb_dir=kb_root,
            classification_filter=classification_filter,
        )
        summary.total_files_scanned = len(pdfs)
        seen_by_cls: dict[DocumentClassification, set[str]] = {
            c: set() for c in DocumentClassification
        }

        for pdf in pdfs:
            rel_path = pdf.relative_to(kb_root).as_posix()
            try:
                result = await self.ingest_file(
                    pdf,
                    kb_dir=kb_root,
                    force_reindex=force_reindex,
                    dry_run=dry_run,
                )
                summary.results.append(result)
                if result.classification and result.status != "skipped_duplicate":
                    cls_enum = DocumentClassification(result.classification)
                    doc_id = hashlib.sha256(
                        f"{cls_enum.value}:{rel_path}".encode("utf-8")
                    ).hexdigest()[:32]
                    seen_by_cls[cls_enum].add(doc_id)

                if result.status == "indexed":
                    summary.indexed += 1
                    summary.total_chunks_indexed += result.chunk_count
                elif result.status == "updated":
                    summary.updated += 1
                    summary.total_chunks_indexed += result.chunk_count
                elif result.status == "skipped_unchanged":
                    summary.skipped_unchanged += 1
                elif result.status == "skipped_duplicate":
                    summary.skipped_duplicate += 1
                elif result.status == "skipped_empty":
                    summary.skipped_empty += 1
            except Exception as exc:
                summary.failed += 1
                err_msg = f"{rel_path}: {exc}"
                summary.errors.append(err_msg)
                summary.results.append(
                    IngestionFileResult(
                        relative_path=rel_path,
                        classification=None,
                        status="failed",
                        error=str(exc),
                    )
                )

        if prune_deleted and not dry_run:
            target_classes = (
                [classification_filter]
                if classification_filter is not None
                else list(DocumentClassification)
            )
            for cls_enum in target_classes:
                stored_docs = await asyncio.to_thread(self._store.list_documents, cls_enum)
                for doc in stored_docs:
                    if doc.doc_id not in seen_by_cls[cls_enum]:
                        deleted = await asyncio.to_thread(
                            self._store.delete_document, doc.doc_id, cls_enum
                        )
                        if deleted:
                            summary.pruned += 1

        return summary