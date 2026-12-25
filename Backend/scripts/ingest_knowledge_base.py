from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from app.core.config import get_settings
from app.services.ai.classification import DocumentClassification, parse_classification
from app.services.ai.embeddings import EmbeddingService
from app.services.ai.ollama_client import OllamaClient
from app.services.ai.pdf_ingestion import PDFIngestionPipeline
from app.services.ai.vector_store import SQLiteVectorStore


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Operator CLI for ingesting classified PDF documents into LEASYT's local vector store."
    )
    parser.add_argument(
        "--kb-dir",
        type=Path,
        default=None,
        help="Controlled knowledge-base directory (defaults to AI_KB_DIR).",
    )
    parser.add_argument(
        "--classification",
        type=str,
        default="all",
        choices=[
            "all",
            DocumentClassification.CUSTOMER_SAFE.value,
            DocumentClassification.INTERNAL_BUSINESS.value,
            DocumentClassification.INTERNAL_TECHNICAL_SECURITY.value,
        ],
        help="Optional classification filter.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-index PDFs even if SHA-256 content hashes are unchanged.",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="Remove documents from the vector store that no longer exist on disk.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate PDFs, classifications, and chunking without calling Ollama or writing vectors.",
    )
    return parser


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings().ai
    ollama_client = OllamaClient(settings)
    embedding_service = EmbeddingService(settings, ollama_client)
    vector_store = SQLiteVectorStore(settings)
    pipeline = PDFIngestionPipeline(settings, embedding_service, vector_store)

    cls_filter: DocumentClassification | None = None
    if args.classification != "all":
        cls_filter = parse_classification(args.classification)

    summary = await pipeline.ingest_directory(
        kb_dir=args.kb_dir,
        classification_filter=cls_filter,
        force_reindex=args.force,
        prune_deleted=args.prune,
        dry_run=args.dry_run,
    )

    output = {
        "total_files_scanned": summary.total_files_scanned,
        "indexed": summary.indexed,
        "updated": summary.updated,
        "skipped_unchanged": summary.skipped_unchanged,
        "skipped_duplicate": summary.skipped_duplicate,
        "skipped_empty": summary.skipped_empty,
        "pruned": summary.pruned,
        "failed": summary.failed,
        "total_chunks_indexed": summary.total_chunks_indexed,
        "errors": summary.errors,
    }
    print(json.dumps(output, indent=2))
    return 1 if summary.failed > 0 else 0


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())