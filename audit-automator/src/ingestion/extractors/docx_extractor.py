from __future__ import annotations

from io import BytesIO
from typing import Optional

from docx import Document  # python-docx

from ..models import SourceRef
from ..normalize import create_normalized_document, sha256_bytes


def extract_docx(*, content_bytes: bytes) -> str:
    doc = Document(BytesIO(content_bytes))
    # Keep simple deterministic formatting: paragraphs separated by newline
    paragraphs = [(p.text or "").strip() for p in doc.paragraphs]
    return "\n".join([p for p in paragraphs if p])


def normalize_docx(
    *,
    source_uri: str,
    content_bytes: bytes,
    source_type: str = "customer",
    title: Optional[str] = None,
):
    content_hash = sha256_bytes(content_bytes)
    text = extract_docx(content_bytes=content_bytes)

    source = SourceRef(
        uri=source_uri,
        source_type=source_type,  # type: ignore[arg-type]
        title=title,
        content_hash_sha256=content_hash,
    )

    return create_normalized_document(
        source=source,
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        text=text,
        extractor="docx",
        metadata={},
    )
