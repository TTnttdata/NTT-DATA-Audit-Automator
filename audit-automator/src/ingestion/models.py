from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Literal, Optional


SourceType = Literal["customer", "official", "internal"]


@dataclass(frozen=True)
class Provenance:
    extractor: str
    extracted_at_utc: str
    extractor_version: str = "1"


@dataclass(frozen=True)
class SourceRef:
    """
    Reference to the original source of a document.

    Notes:
    - For GCS sources, use gs://bucket/path
    - For official sources, use a URL in `uri` and keep `version`/`published_at` if known.
    """
    uri: str
    source_type: SourceType = "customer"
    title: Optional[str] = None
    version: Optional[str] = None
    published_at: Optional[str] = None  # ISO-8601 string
    content_hash_sha256: Optional[str] = None


@dataclass(frozen=True)
class NormalizedDocument:
    """
    Canonical document representation used across the pipeline.

    Important: downstream stages should reference this model rather than parsing
    raw PDFs/DOCX/XLSX directly.
    """
    doc_id: str
    source: SourceRef
    mime_type: str
    text: str
    provenance: Provenance
    metadata: Dict[str, Any]

    @staticmethod
    def now_utc_iso() -> str:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
