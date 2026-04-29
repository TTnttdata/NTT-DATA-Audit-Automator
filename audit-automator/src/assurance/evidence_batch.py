from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .nist_800_63_4_models import EvidenceSignal
from .evidence_extractor_regex import extract_from_normalized_document_payload


def _iter_local_json_files(root: str, *, recursive: bool = True) -> Iterable[Path]:
    p = Path(root)
    if p.is_file() and p.suffix.lower() == ".json":
        yield p
        return
    if not p.exists():
        return
    pattern = "**/*.json" if recursive else "*.json"
    for fp in p.glob(pattern):
        if fp.is_file():
            yield fp


def _dedupe_best_signal(signals: Iterable[EvidenceSignal]) -> Dict[str, EvidenceSignal]:
    """Deduplicate by kind keeping the highest-confidence signal and merging source refs.

    Note: intentionally deterministic, used by both regex and LLM extraction paths.
    """
    best: Dict[str, EvidenceSignal] = {}
    for s in signals:
        key = s.kind
        existing = best.get(key)
        if existing is None:
            best[key] = s
            continue

        if s.confidence > existing.confidence:
            merged_refs = sorted(set(existing.source_refs + s.source_refs))
            merged_details = {**(existing.details or {}), **(s.details or {})}
            best[key] = EvidenceSignal(
                kind=s.kind,
                present=True,
                confidence=s.confidence,
                source_refs=merged_refs,
                details=merged_details,
            )
        else:
            merged_refs = sorted(set(existing.source_refs + s.source_refs))
            best[key] = EvidenceSignal(
                kind=existing.kind,
                present=True,
                confidence=existing.confidence,
                source_refs=merged_refs,
                details=existing.details,
            )
    return best


def extract_signals_local_batch(
    *,
    input_path: str,
    recursive: bool = True,
    per_doc_output_dir: Optional[str] = None,
) -> Tuple[List[EvidenceSignal], Dict[str, Any]]:
    all_signals: List[EvidenceSignal] = []
    docs = 0
    errors: List[str] = []

    per_doc_dir = Path(per_doc_output_dir) if per_doc_output_dir else None
    if per_doc_dir:
        per_doc_dir.mkdir(parents=True, exist_ok=True)

    for fp in _iter_local_json_files(input_path, recursive=recursive):
        try:
            payload = json.loads(fp.read_text(encoding="utf-8"))
            signals = extract_from_normalized_document_payload(payload, source_ref=str(fp))
            docs += 1
            all_signals.extend(signals)

            if per_doc_dir:
                out = per_doc_dir / (fp.stem + ".signals.json")
                out.write_text(json.dumps({"signals": [asdict(s) for s in signals]}, ensure_ascii=False, indent=2), encoding="utf-8")

        except Exception as e:
            errors.append(f"{fp}: {e}")

    deduped = list(_dedupe_best_signal(all_signals).values())
    stats = {
        "docs_processed": docs,
        "signals_raw": len(all_signals),
        "signals_deduped": len(deduped),
        "errors": errors,
    }
    return deduped, stats


def extract_signals_gcs_batch(
    *,
    gcs_client: Any,
    prefix: str,
    recursive: bool = True,
    max_files: int = 2000,
) -> Tuple[List[EvidenceSignal], Dict[str, Any]]:
    """Extract signals from GCS normalized JSON objects under a prefix.

    Expected that gcs_client exposes:
      - list_blobs(prefix) -> iterable of blob names
      - download_as_text(blob_name) -> str
    If your GcsClient differs, adapt here.
    """
    all_signals: List[EvidenceSignal] = []
    docs = 0
    errors: List[str] = []

    # Best-effort: support both list_blobs and list_files style APIs.
    blob_names: List[str] = []
    if hasattr(gcs_client, "list_blobs"):
        blob_names = list(gcs_client.list_blobs(prefix))  # type: ignore[attr-defined]
    elif hasattr(gcs_client, "list_files"):
        blob_names = list(gcs_client.list_files(prefix))  # type: ignore[attr-defined]
    else:
        raise AttributeError("GcsClient must provide list_blobs(prefix) or list_files(prefix)")

    # Optional filtering for recursion:
    if not recursive:
        base = prefix.rstrip("/") + "/"
        blob_names = [b for b in blob_names if b.startswith(base) and "/" not in b[len(base):]]

    for name in blob_names[:max_files]:
        if not name.lower().endswith(".json"):
            continue
        try:
            if hasattr(gcs_client, "download_as_text"):
                txt = gcs_client.download_as_text(name)  # type: ignore[attr-defined]
            elif hasattr(gcs_client, "download_text"):
                txt = gcs_client.download_text(name)  # type: ignore[attr-defined]
            else:
                # fall back if client exposes download_blob or similar
                txt = gcs_client.download_blob(name).decode("utf-8")  # type: ignore[attr-defined]

            payload = json.loads(txt)
            signals = extract_from_normalized_document_payload(payload, source_ref=f"gcs://{name}")
            docs += 1
            all_signals.extend(signals)
        except Exception as e:
            errors.append(f"{name}: {e}")

    deduped = list(_dedupe_best_signal(all_signals).values())
    stats = {
        "docs_processed": docs,
        "signals_raw": len(all_signals),
        "signals_deduped": len(deduped),
        "errors": errors,
        "listed": len(blob_names),
        "max_files": max_files,
    }
    return deduped, stats
