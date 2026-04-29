from __future__ import annotations

import json
import logging
from dataclasses import asdict
from typing import Any, Dict, List

from ..clients.m365_sharepoint_client import M365SharePointClient
from .normalize import normalize_document_bytes
from .redaction import redact_text


def _safe_doc_id_from_name(name: str) -> str:
    # Reuse the same simple behavior as the GCS normalizer: keep a stable id but avoid slashes.
    return name.replace("/", "__").replace("\\", "__")


def normalize_sharepoint_sources(
    *,
    sp: M365SharePointClient,
    write_redacted: bool = True,
) -> Dict[str, Any]:
    """Normalize supported files (txt/docx/xlsx) from a SharePoint folder into canonical JSON.

    Uploads results into the configured output folder:
      - customer/{doc_id}.json
      - redacted/{doc_id}.json  (optional)
    """
    source_folder = sp.location.source_folder
    output_folder = sp.location.output_folder

    items = sp.list_children(source_folder)

    processed: List[str] = []
    skipped: List[str] = []
    errors: List[Dict[str, str]] = []

    for item in items:
        try:
            # folders have 'folder' facet
            if "folder" in item:
                skipped.append(item.get("name", "<folder>"))
                continue

            name = item.get("name") or ""
            item_id = item.get("id") or ""
            if not name or not item_id:
                skipped.append(name or "<unnamed>")
                continue

            lower = name.lower()
            if not (lower.endswith(".txt") or lower.endswith(".docx") or lower.endswith(".xlsx")):
                skipped.append(name)
                continue

            logging.info("Normalizing SharePoint file: %s", name)
            raw = sp.download_file_bytes(item_id=item_id)

            normalized = normalize_document_bytes(filename=name, data=raw)

            doc_id = _safe_doc_id_from_name(normalized.id)
            customer_blob_name = f"{output_folder.lstrip('/')}/customer/{doc_id}.json"
            sp.upload_json(
                folder_path="/",  # folder encoded in filename itself for root-path upload endpoint
                filename=customer_blob_name,
                payload=asdict(normalized),
            )

            if write_redacted:
                redacted = asdict(normalized)
                redacted["content"] = redact_text(redacted.get("content", "") or "")
                redacted_blob_name = f"{output_folder.lstrip('/')}/redacted/{doc_id}.json"
                sp.upload_json(
                    folder_path="/",
                    filename=redacted_blob_name,
                    payload=redacted,
                )

            processed.append(name)

        except Exception as e:
            logging.exception("Failed normalizing SharePoint item: %s", item.get("name"))
            errors.append({"name": str(item.get("name")), "error": str(e)})

    summary = {
        "source_folder": source_folder,
        "output_folder": output_folder,
        "processed": processed,
        "skipped": skipped,
        "errors": errors,
        "processed_count": len(processed),
        "skipped_count": len(skipped),
        "error_count": len(errors),
    }
    return summary
