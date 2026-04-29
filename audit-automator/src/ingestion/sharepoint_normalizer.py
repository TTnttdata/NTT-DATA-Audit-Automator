from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict
from typing import Any, Dict, List, Optional

from ..clients.m365_sharepoint_client import M365SharePointClient
from .extractors.docx_extractor import normalize_docx
from .extractors.txt_extractor import normalize_txt
from .extractors.xlsx_extractor import normalize_xlsx
from .models import NormalizedDocument
from .redaction import redact_text


def _extension(filename: str) -> str:
    _, ext = os.path.splitext(filename)
    return ext.lower().lstrip(".")


def normalize_sharepoint_sources(
    *,
    sp: M365SharePointClient,
    write_redacted: bool = True,
) -> Dict[str, Any]:
    """Normalize supported files (txt/docx/xlsx) from a SharePoint folder into canonical JSON.

    Uploads results into the configured output folder (as paths under the drive root):
      - {output_folder}/customer/{doc_id}.json
      - {output_folder}/redacted/{doc_id}.json  (optional)
    """
    source_folder = sp.location.source_folder
    output_folder = sp.location.output_folder

    # Keep behavior consistent with the GCS normalizer: customer/redacted subfolders
    customer_prefix = f"{output_folder.lstrip('/')}/customer/"
    redacted_prefix = f"{output_folder.lstrip('/')}/redacted/"

    items = sp.list_children(source_folder)

    processed: List[str] = []
    skipped: List[str] = []
    errors: List[Dict[str, str]] = []
    outputs: List[Dict[str, Optional[str]]] = []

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

            ext = _extension(name)
            if ext not in {"txt", "docx", "xlsx"}:
                skipped.append(name)
                continue

            logging.info("Normalizing SharePoint file: %s", name)
            raw = sp.download_file_bytes(item_id=item_id)

            source_uri = f"sharepoint://{sp.location.site_url}{source_folder}/{name}"

            if ext == "txt":
                doc = normalize_txt(source_uri=source_uri, content_bytes=raw, title=name)
            elif ext == "docx":
                doc = normalize_docx(source_uri=source_uri, content_bytes=raw, title=name)
            elif ext == "xlsx":
                doc = normalize_xlsx(source_uri=source_uri, content_bytes=raw, title=name)
            else:
                skipped.append(name)
                continue

            customer_path = f"{customer_prefix}{doc.doc_id}.json"
            sp.upload_json(
                folder_path="/",  # root-path endpoint; folder is encoded in filename path
                filename=customer_path,
                payload=asdict(doc),
            )

            redacted_path = None
            if write_redacted:
                redacted_doc = NormalizedDocument(
                    doc_id=doc.doc_id,
                    source=doc.source,
                    mime_type=doc.mime_type,
                    text=redact_text(doc.text),
                    provenance=doc.provenance,
                    metadata={**doc.metadata, "redacted": True},
                )
                redacted_path = f"{redacted_prefix}{doc.doc_id}.json"
                sp.upload_json(
                    folder_path="/",
                    filename=redacted_path,
                    payload=asdict(redacted_doc),
                )

            processed.append(name)
            outputs.append({"source": name, "customer": customer_path, "redacted": redacted_path})

        except Exception as e:
            logging.exception("Failed normalizing SharePoint item: %s", item.get("name"))
            errors.append({"name": str(item.get("name")), "error": str(e)})

    summary = {
        "source_folder": source_folder,
        "output_folder": output_folder,
        "processed": processed,
        "skipped": skipped,
        "errors": errors,
        "outputs": outputs,
        "processed_count": len(processed),
        "skipped_count": len(skipped),
        "error_count": len(errors),
    }
    logging.info("SharePoint normalization summary: %s", json.dumps(summary, ensure_ascii=False))
    return summary
