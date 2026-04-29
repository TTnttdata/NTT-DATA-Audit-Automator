from __future__ import annotations

from io import BytesIO
from typing import Optional

import openpyxl

from ..models import SourceRef
from ..normalize import create_normalized_document, sha256_bytes


def extract_xlsx(*, content_bytes: bytes, max_cells_per_sheet: int = 50_000) -> str:
    wb = openpyxl.load_workbook(BytesIO(content_bytes), data_only=True, read_only=True)
    lines: list[str] = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        lines.append(f"# Sheet: {sheet_name}")

        cell_count = 0
        for row in ws.iter_rows(values_only=True):
            row_values = []
            for v in row:
                cell_count += 1
                if cell_count > max_cells_per_sheet:
                    lines.append("[TRUNCATED: sheet cell limit reached]")
                    break
                if v is None:
                    row_values.append("")
                else:
                    row_values.append(str(v).strip())
            if row_values:
                # compact representation
                joined = " | ".join(row_values).strip()
                if joined:
                    lines.append(joined)
            if cell_count > max_cells_per_sheet:
                break

        lines.append("")  # blank line between sheets

    return "\n".join(lines).strip()


def normalize_xlsx(
    *,
    source_uri: str,
    content_bytes: bytes,
    source_type: str = "customer",
    title: Optional[str] = None,
):
    content_hash = sha256_bytes(content_bytes)
    text = extract_xlsx(content_bytes=content_bytes)

    source = SourceRef(
        uri=source_uri,
        source_type=source_type,  # type: ignore[arg-type]
        title=title,
        content_hash_sha256=content_hash,
    )

    return create_normalized_document(
        source=source,
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        text=text,
        extractor="xlsx",
        metadata={},
    )
