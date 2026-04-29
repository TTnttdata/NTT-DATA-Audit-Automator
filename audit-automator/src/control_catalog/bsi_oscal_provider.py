from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional

from .models import CanonicalControl, ControlRef
from .providers import ControlCatalogProvider


def _stable_canonical_id(framework: str, source_id: str) -> str:
    h = hashlib.sha256()
    h.update(framework.encode("utf-8"))
    h.update(b":")
    h.update(source_id.encode("utf-8"))
    return h.hexdigest()


def _extract_level(control_obj: Dict[str, Any]) -> Optional[str]:
    for prop in control_obj.get("props", []) or []:
        if prop.get("name") == "level":
            return prop.get("value")
    return None


@dataclass(frozen=True)
class BsiOscalProvider(ControlCatalogProvider):
    """Loads BSI Grundschutz controls from the OSCAL JSON file already shipped with the repo.

    This is a wrapper around the existing asset, intended as a canonical provider
    for cross-framework mapping and assessment.
    """

    catalog_path: str = "audit-automator/assets/json/BSI_GS_OSCAL_current_2023_benutzerdefinierte.json"
    framework: str = "bsi"  # type: ignore[assignment]

    def iter_controls(self) -> Iterable[CanonicalControl]:
        # Resolve path relative to the audit-automator package root, so it works
        # when executed from repo root (common in CI/tests).
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        catalog_path = self.catalog_path

        # First try relative to src/ (audit-automator/src/.. => audit-automator/)
        candidate = os.path.join(base_dir, catalog_path)
        if os.path.exists(candidate):
            catalog_path = candidate
        elif os.path.exists(os.path.abspath(catalog_path)):
            # Also allow passing a direct path from repo root or absolute path
            catalog_path = os.path.abspath(catalog_path)

        with open(catalog_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        catalog = (data.get("catalog") or {}) if isinstance(data, dict) else {}
        for layer_group in catalog.get("groups", []) or []:
            for baustein_group in layer_group.get("groups", []) or []:
                baustein_id = baustein_group.get("id")
                controls = baustein_group.get("controls", []) or []
                for c in controls:
                    source_id = c.get("id")
                    if not source_id:
                        continue

                    title = c.get("title")
                    desc = c.get("description")
                    level = _extract_level(c)

                    ref = ControlRef(framework="bsi", source_id=source_id, title=title)
                    canonical_id = _stable_canonical_id("bsi", source_id)

                    requirements: List[str] = []
                    # BSI OSCAL sometimes uses "statements" for text; keep it best-effort.
                    for stmt in c.get("statements", []) or []:
                        t = (stmt.get("description") or stmt.get("text") or "").strip()
                        if t:
                            requirements.append(t)

                    metadata: Dict[str, Any] = {
                        "baustein_id": baustein_id,
                        "level": level,
                    }

                    yield CanonicalControl(
                        canonical_id=canonical_id,
                        ref=ref,
                        description=desc,
                        requirements=requirements,
                        expected_evidence_types=[],
                        metadata=metadata,
                    )
