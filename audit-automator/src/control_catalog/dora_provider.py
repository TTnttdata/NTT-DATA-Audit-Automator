from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List

from .models import CanonicalControl, ControlRef, EvidenceType
from .providers import ControlCatalogProvider


def _stable_canonical_id(framework: str, source_id: str) -> str:
    h = hashlib.sha256()
    h.update(framework.encode("utf-8"))
    h.update(b":")
    h.update(source_id.encode("utf-8"))
    return h.hexdigest()


@dataclass(frozen=True)
class DoraDerivedControlsProvider(ControlCatalogProvider):
    """Loads a curated internal DORA derived controls catalog from JSON.

    Rationale:
    - DORA is regulatory text, not a ready-made control catalog like OSCAL.
    - For MVP we keep a curated, versioned derived-control set in-repo.
    - This provider is deterministic and avoids runtime scraping/network calls.
    """

    catalog_path: str = "audit-automator/assets/json/dora_derived_controls_mvp.json"
    framework: str = "dora"  # type: ignore[assignment]

    def iter_controls(self) -> Iterable[CanonicalControl]:
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        catalog_path = self.catalog_path

        candidate = os.path.join(base_dir, catalog_path)
        if os.path.exists(candidate):
            catalog_path = candidate
        elif os.path.exists(os.path.abspath(catalog_path)):
            catalog_path = os.path.abspath(catalog_path)

        with open(catalog_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        controls = data.get("controls") if isinstance(data, dict) else None
        if not isinstance(controls, list):
            return

        for c in controls:
            if not isinstance(c, dict):
                continue
            source_id = c.get("id")
            if not source_id:
                continue

            title = c.get("title")
            desc = c.get("description")
            requirements = c.get("requirements") or []
            if not isinstance(requirements, list):
                requirements = []

            expected = c.get("expected_evidence_types") or []
            if not isinstance(expected, list):
                expected = []
            expected_evidence_types: List[EvidenceType] = [e for e in expected if isinstance(e, str)]  # type: ignore[assignment]

            metadata: Dict[str, Any] = c.get("metadata") or {}
            if not isinstance(metadata, dict):
                metadata = {}
            metadata = {
                **metadata,
                "catalog_version": data.get("version"),
                "catalog_source_name": (data.get("source") or {}).get("name") if isinstance(data.get("source"), dict) else None,
            }

            ref = ControlRef(framework="dora", source_id=source_id, title=title)
            canonical_id = _stable_canonical_id("dora", source_id)

            yield CanonicalControl(
                canonical_id=canonical_id,
                ref=ref,
                description=desc,
                requirements=[r for r in requirements if isinstance(r, str)],
                expected_evidence_types=expected_evidence_types,
                metadata=metadata,
            )
