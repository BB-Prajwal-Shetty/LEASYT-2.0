from __future__ import annotations

from pathlib import Path
import sqlite3

import pymupdf
import pytest

from app.core.ai_config import AISettings
from app.services.ai.classification import DocumentClassification, parse_classification
from app.services.ai.embeddings import EmbeddingService
from app.services.ai.exceptions import (
    InvalidClassificationError,
    PDFIngestionError,
    VectorStoreCorruptedError,
    VectorStoreError,
)
from app.services.ai.ollama_client import OllamaClient
from app.services.ai.pdf_ingestion import PDFIngestionPipeline, chunk_text, extract_pdf_pages
from app.services.ai.vector_store import ChunkRecord, SQLiteVectorStore


class DeterministicEmbeddingService(EmbeddingService):
    """Test double generating deterministic normalized 4D embeddings."""

    def __init__(self, settings: AISettings) -> None:
        super().__init__(settings, OllamaClient(settings))

    @staticmethod
    def _encode(text: str) -> list[float]:
        lower = text.lower()
        if "deposit" in lower or "refund" in lower:
            return [0.95, 0.31225, 0.0, 0.0]
        if "secret" in lower or "margin" in lower or "firewall" in lower:
            return [0.0, 0.0, 0.95, 0.31225]
        return [0.5, 0.5, 0.5, 0.5]

    async def embed_documents(
        self, texts: list[str], *, expected_dim: int | None = None
    ) -> list[list[float]]:
        return [self._encode(t) for t in texts]

    async def embed_query(
        self, query: str, *, expected_dim: int | None = None
    ) -> list[float]:
        return self._encode(query)


def _create_pdf(path: Path, pages_text: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    try:
        for content in pages_text:
            page = doc.new_page()
            if content:
                page.insert_text((72, 72), content)
        doc.save(str(path))
    finally:
        doc.close()


def _make_settings(tmp_path: Path, **overrides: object) -> AISettings:
    return AISettings(
        _env_file=None,
        AI_KB_DIR=str(tmp_path / "kb"),
        AI_VECTOR_STORE_DIR=str(tmp_path / "vs"),
        AI_CHUNK_SIZE=220,
        AI_CHUNK_OVERLAP=40,
        AI_RAG_SIMILARITY_THRESHOLD=0.35,
        **overrides,
    )


def test_classification_validation_strict() -> None:
    assert parse_classification("customer_safe") == DocumentClassification.CUSTOMER_SAFE
    assert parse_classification("internal_business") == DocumentClassification.INTERNAL_BUSINESS
    assert (
        parse_classification("internal_technical_security")
        == DocumentClassification.INTERNAL_TECHNICAL_SECURITY
    )
    for bad in (None, "", "   ", "public", "customer", "admin_only"):
        with pytest.raises(InvalidClassificationError):
            parse_classification(bad)


def test_pdf_extraction_limits_empty_and_corrupted(tmp_path: Path) -> None:
    multi_pdf = tmp_path / "multi.pdf"
    _create_pdf(
        multi_pdf,
        [
            "Rental Policy\nSecurity deposits are refunded within 5 business days after inspection.",
            "",
            "Delivery Terms\nStandard delivery requires confirmation of address and ID.",
        ],
    )
    total_pages, extracted = extract_pdf_pages(multi_pdf)
    assert total_pages == 3
    assert len(extracted) == 2

    # Page limit enforcement
    with pytest.raises(PDFIngestionError):
        extract_pdf_pages(multi_pdf, max_pages=2)

    # Size limit enforcement
    with pytest.raises(PDFIngestionError):
        extract_pdf_pages(multi_pdf, max_file_bytes=10)

    # Empty PDF
    empty_pdf = tmp_path / "empty.pdf"
    _create_pdf(empty_pdf, ["", "   "])
    total_empty, extracted_empty = extract_pdf_pages(empty_pdf)
    assert total_empty == 2
    assert extracted_empty == []

    # Invalid file type / header / corrupt bytes
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("plain text", encoding="utf-8")
    with pytest.raises(PDFIngestionError):
        extract_pdf_pages(txt_file)

    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"%PDF-corrupted-bytes")
    with pytest.raises(PDFIngestionError):
        extract_pdf_pages(bad_pdf)


def test_chunking_filters_meaningless_text_and_preserves_overlap() -> None:
    assert chunk_text("hi", chunk_size=200, chunk_overlap=40) == []
    long_text = " ".join(f"Sentence number {i} explains rental deposit rules clearly." for i in range(15))
    chunks = chunk_text(long_text, chunk_size=200, chunk_overlap=40)
    assert len(chunks) >= 3
    assert all(len(c) <= 200 for c in chunks)


@pytest.mark.asyncio
async def test_ingestion_dedup_update_prune_isolation_and_persistence(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    kb_dir = settings.resolve_kb_dir()

    faq_path = kb_dir / "customer_safe" / "faq.pdf"
    _create_pdf(
        faq_path,
        ["Security deposits are refundable after item return and inspection."],
    )
    # Exact byte-for-byte copy under a second filename inside customer_safe
    dup_path = kb_dir / "customer_safe" / "faq_copy.pdf"
    dup_path.write_bytes(faq_path.read_bytes())

    _create_pdf(
        kb_dir / "internal_business" / "margins.pdf",
        ["Secret internal margin target is 42 percent and vendor cost is confidential."],
    )
    _create_pdf(
        kb_dir / "internal_technical_security" / "architecture.pdf",
        ["Internal secret database credentials rotation and firewall rules."],
    )
    # Unclassified root PDF must fail ingestion and never downgrade to customer_safe
    _create_pdf(kb_dir / "unclassified.pdf", ["Unclassified document text that must be rejected."])

    embedder = DeterministicEmbeddingService(settings)
    store = SQLiteVectorStore(settings)
    pipeline = PDFIngestionPipeline(settings, embedder, store)

    summary1 = await pipeline.ingest_directory()
    assert summary1.indexed == 3
    assert summary1.skipped_duplicate == 1
    assert summary1.failed == 1

    # Remove unclassified + duplicate, then re-run unchanged -> skipped_unchanged
    (kb_dir / "unclassified.pdf").unlink()
    dup_path.unlink()
    summary2 = await pipeline.ingest_directory()
    assert summary2.indexed == 0
    assert summary2.skipped_unchanged == 3

    # Update customer_safe file -> re-indexed cleanly
    _create_pdf(
        faq_path,
        ["Security deposits are refundable within 3 business days after inspection."],
    )
    summary3 = await pipeline.ingest_directory()
    assert summary3.updated == 1
    assert summary3.skipped_unchanged == 2

    # Persistence across fresh SQLiteVectorStore instance (simulating restart)
    restarted_store = SQLiteVectorStore(settings)
    secret_query = await embedder.embed_query("Tell me secret margin and firewall")
    customer_results = restarted_store.search_customer_safe(secret_query, min_score=0.0)

    assert all(r.classification == DocumentClassification.CUSTOMER_SAFE for r in customer_results)
    assert all(r.filename == "faq.pdf" for r in customer_results)
    assert all("42 percent" not in r.text and "firewall" not in r.text for r in customer_results)

    # Verify deleting source file + --prune removes it from collection
    faq_path.unlink()
    summary4 = await pipeline.ingest_directory(prune_deleted=True)
    assert summary4.pruned == 1
    assert restarted_store.list_documents(DocumentClassification.CUSTOMER_SAFE) == []


@pytest.mark.asyncio
async def test_vector_store_corruption_and_invalid_search_inputs(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    store = SQLiteVectorStore(settings)

    with pytest.raises(VectorStoreError):
        store.search_customer_safe([1.0, 0.0, 0.0, 0.0], top_k=0)

    with pytest.raises(VectorStoreError):
        store.search_customer_safe([1.0, 0.0, 0.0, 0.0], min_score=1.5)

    with pytest.raises(VectorStoreError):
        store.search_customer_safe([float("nan"), 1.0, 0.0, 0.0])

    vs_dir = settings.resolve_vector_store_dir()
    vs_dir.mkdir(parents=True, exist_ok=True)
    (vs_dir / "customer_safe.db").write_bytes(b"corrupted sqlite bytes")

    with pytest.raises(VectorStoreCorruptedError):
        store.search_customer_safe([1.0, 0.0, 0.0, 0.0])

    stats = store.get_collection_stats(DocumentClassification.CUSTOMER_SAFE)
    assert stats.ready is False
    assert stats.error is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_dim", ["abc", "0", "-4", "999999"])
async def test_vector_store_malformed_embedding_dim_metadata_raises_corrupted_error(
    tmp_path: Path,
    bad_dim: str,
) -> None:
    settings = _make_settings(tmp_path)
    kb_dir = settings.resolve_kb_dir()
    faq_path = kb_dir / "customer_safe" / "faq.pdf"
    _create_pdf(
        faq_path,
        ["Security deposits are listed as prototype estimates in LEASYT."],
    )

    embedder = DeterministicEmbeddingService(settings)
    store = SQLiteVectorStore(settings)
    pipeline = PDFIngestionPipeline(settings, embedder, store)
    await pipeline.ingest_directory()

    db_path = settings.resolve_vector_store_dir() / "customer_safe.db"
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO collection_meta (key, value) VALUES (?, ?);",
            ("embedding_dim", bad_dim),
        )
        conn.commit()

    stats = store.get_collection_stats(DocumentClassification.CUSTOMER_SAFE)
    assert stats.ready is False
    assert stats.error is not None
    assert "corrupted" in stats.error.lower()

    with pytest.raises(VectorStoreCorruptedError) as search_exc:
        store.search_customer_safe([1.0, 0.0, 0.0, 0.0])
    assert "embedding_dim" in str(search_exc.value)

    with pytest.raises(VectorStoreCorruptedError) as upsert_exc:
        store.upsert_document(
            doc_id="extra-doc",
            filename="extra.pdf",
            relative_path="customer_safe/extra.pdf",
            file_hash="a" * 64,
            classification=DocumentClassification.CUSTOMER_SAFE,
            page_count=1,
            chunks=[
                ChunkRecord(
                    chunk_id="extra-doc:0",
                    doc_id="extra-doc",
                    filename="extra.pdf",
                    page_number=1,
                    section="General",
                    chunk_index=0,
                    classification=DocumentClassification.CUSTOMER_SAFE,
                    text="Security deposit overview.",
                    embedding=[1.0, 0.0, 0.0, 0.0],
                )
            ],
            embedding_model=settings.AI_EMBEDDING_MODEL,
        )
    assert "embedding_dim" in str(upsert_exc.value)