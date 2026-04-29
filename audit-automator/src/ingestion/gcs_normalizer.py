from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict
from typing import Optional

from src.clients.gcs_client import GcsClient
from src.constants import (
    NORMALIZED_DOCS_CUSTOMER_PREFIX,
    NORMALIZED_DOCS_REDACTED_PREFIX,
)
from src.ingestion.extractors.docx_extractor import normalize_docx
from src.ingestion.extractors.txt_extractor import normalize_txt
from src.ingestion.extractors.xlsx_extractor import normalize_xlsx
from src.ingestion.normalize import normalized_document_to_json
from src.ingestion.redaction import redact_text
from src.ingestion.models import NormalizedDocument, SourceRef


def _extension(path: str) -> str:
    _, ext = os.path.splitext(path)
    return ext.lower().lstrip(".")


def _write_doc_json(gcs: GcsClient, prefix: str, doc: NormalizedDocument) -> str:
    blob_name = f"{prefix}{doc.doc_id}.json"
    if gcs.blob_exists(blob_name):
        logging.info("Normalized doc already exists, skipping: %s", blob_name)
        return blob_name
    gcs.upload_from_string(normalized_document_to_json(doc), blob_name)
    return blob_name


def normalize_gcs_sources(
    *,
    gcs: GcsClient,
    source_prefix: str,
    write_redacted: bool = True,
    limit: Optional[int] = None,
) -> dict:
    """
    Normalizes supported documents found under `source_prefix` in the configured bucket.

    Writes:
    - full customer text -> NORMALIZED_DOCS_CUSTOMER_PREFIX/{doc_id}.json
    - optional redacted text -> NORMALIZED_DOCS_REDACTED_PREFIX/{doc_id}.json
    """
    blobs = gcs.list_files(prefix=source_prefix)
    processed = 0
    skipped_unsupported = 0
    outputs: list[dict] = []

    for blob in blobs:
        if limit is not None and processed >= limit:
            break

        name = blob.name
        ext = _extension(name)

        if ext not in {"txt", "docx", "xlsx"}:
            skipped_unsupported += 1
            continue

        content_bytes = gcs.download_blob_as_bytes(blob)
        source_uri = f"gs://{gcs.config.bucket_name}/{name}"

        if ext == "txt":
            doc = normalize_txt(source_uri=source_uri, content_bytes=content_bytes, title=os.path.basename(name))
        elif ext == "docx":
            doc = normalize_docx(source_uri=source_uri, content_bytes=content_bytes, title=os.path.basename(name))
        elif ext == "xlsx":
            doc = normalize_xlsx(source_uri=source_uri, content_bytes=content_bytes, title=os.path.basename(name))
        else:
            skipped_unsupported += 1
            continue

        full_path = _write_doc_json(gcs, NORMALIZED_DOCS_CUSTOMER_PREFIX, doc)

        redacted_path = None
        if write_redacted:
            redacted_doc = NormalizedDocument(
                doc_id=doc.doc_id,
                source=SourceRef(
                    uri=doc.source.uri,
                    source_type=doc.source.source_type,
                    title=doc.source.title,
                    version=doc.source.version,
                    published_at=doc.source.published_at,
                    content_hash_sha256=doc.source.content_hash_sha256,
                ),
                mime_type=doc.mime_type,
                text=redact_text(doc.text),
                provenance=doc.provenance,
                metadata={**doc.metadata, "redacted": True},
            )
            redacted_path = _write_doc_json(gcs, NORMALIZED_DOCS_REDACTED_PREFIX, redacted_doc)

        outputs.append(
            {
                "source": name,
                "doc_id": doc.doc_id,
                "full": full_path,
                "redacted": redacted_path,
            }
        )
        processed += 1

    summary = {
        "processed": processed,
        "skipped_unsupported": skipped_unsupported,
        "outputs": outputs,
    }
    logging.info("Normalization summary: %s", json.dumps(summary, ensure_ascii=False))
    return summary
