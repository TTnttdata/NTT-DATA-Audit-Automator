from __future__ import annotations

from typing import Optional

from ..models import SourceRef
from ..normalize import create_normalized_document, sha256_bytes


def extract_txt(*, source_uri: str, content_bytes: bytes, encoding: str = "utf-8") -> str:
    return content_bytes.decode(encoding, errors="replace")


def normalize_txt(
    *,
    source_uri: str,
    content_bytes: bytes,
    source_type: str = "customer",
    title: Optional[str] = None,
    encoding: str = "utf-8",
):
    content_hash = sha256_bytes(content_bytes)
    text = extract_txt(source_uri=source_uri, content_bytes=content_bytes, encoding=encoding)

    source = SourceRef(
        uri=source_uri,
        source_type=source_type,  # type: ignore[arg-type]
        title=title,
        content_hash_sha256=content_hash,
    )

    return create_normalized_document(
        source=source,
        mime_type="text/plain",
        text=text,
        extractor="txt",
        metadata={"encoding": encoding},
    )
