from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Any, Dict, Optional

from .models import NormalizedDocument, Provenance, SourceRef


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_doc_id(
    *,
    content_hash_sha256: str,
    source_uri: str,
    version: Optional[str] = None,
) -> str:
    """
    Stable idempotent identifier.

    Rule:
    - same content + same source uri (+ version) => same doc_id
    """
    h = hashlib.sha256()
    h.update(content_hash_sha256.encode("utf-8"))
    h.update(b"\n")
    h.update(source_uri.encode("utf-8"))
    if version:
        h.update(b"\n")
        h.update(version.encode("utf-8"))
    return h.hexdigest()


def normalized_document_to_json(doc: NormalizedDocument) -> str:
    return json.dumps(asdict(doc), ensure_ascii=False, indent=2)


def create_normalized_document(
    *,
    source: SourceRef,
    mime_type: str,
    text: str,
    extractor: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> NormalizedDocument:
    if source.content_hash_sha256 is None:
        raise ValueError("source.content_hash_sha256 must be set before creating a NormalizedDocument")

    doc_id = compute_doc_id(
        content_hash_sha256=source.content_hash_sha256,
        source_uri=source.uri,
        version=source.version,
    )

    prov = Provenance(
        extractor=extractor,
        extracted_at_utc=NormalizedDocument.now_utc_iso(),
    )

    return NormalizedDocument(
        doc_id=doc_id,
        source=source,
        mime_type=mime_type,
        text=text,
        provenance=prov,
        metadata=dict(metadata or {}),
    )
