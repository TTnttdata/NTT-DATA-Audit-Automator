from __future__ import annotations

import json
from dataclasses import asdict
from typing import Dict, List, Set, Tuple

from .models import ControlMapping, MappingArtifact, MappingControlRef


def load_mapping_artifact(path: str) -> MappingArtifact:
    with open(path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    mappings: List[ControlMapping] = []
    for m in payload.get("mappings") or []:
        from_control = MappingControlRef(**m["from_control"])
        to_controls = [MappingControlRef(**t) for t in (m.get("to_controls") or [])]
        mappings.append(
            ControlMapping(
                from_control=from_control,
                to_controls=to_controls,
                strength=m.get("strength", "partial"),
                rationale=m.get("rationale", ""),
                metadata=m.get("metadata") or {},
            )
        )

    return MappingArtifact(
        version=payload.get("version", "unknown"),
        from_framework=payload["from_framework"],
        to_framework=payload["to_framework"],
        mappings=mappings,
        metadata=payload.get("metadata") or {},
    )


def validate_mapping_artifact(
    artifact: MappingArtifact,
    *,
    from_control_ids: Set[str],
    to_control_ids: Set[str],
) -> Tuple[List[str], Dict[str, int]]:
    errors: List[str] = []
    stats = {
        "mappings": len(artifact.mappings),
        "unique_from_controls": len({m.from_control.source_id for m in artifact.mappings}),
        "total_to_refs": sum(len(m.to_controls) for m in artifact.mappings),
    }

    for i, m in enumerate(artifact.mappings):
        if m.from_control.framework != artifact.from_framework:
            errors.append(f"mappings[{i}].from_control.framework={m.from_control.framework} != artifact.from_framework={artifact.from_framework}")
        if m.from_control.source_id not in from_control_ids:
            errors.append(f"mappings[{i}].from_control.source_id not found: {m.from_control.source_id}")

        for j, t in enumerate(m.to_controls):
            if t.framework != artifact.to_framework:
                errors.append(f"mappings[{i}].to_controls[{j}].framework={t.framework} != artifact.to_framework={artifact.to_framework}")
            if t.source_id not in to_control_ids:
                errors.append(f"mappings[{i}].to_controls[{j}].source_id not found: {t.source_id}")

        if not m.to_controls:
            errors.append(f"mappings[{i}] has empty to_controls")

    return errors, stats


def compute_coverage(
    artifact: MappingArtifact,
    *,
    from_control_ids: Set[str],
) -> Dict[str, float]:
    mapped_from = {m.from_control.source_id for m in artifact.mappings}
    total = len(from_control_ids) or 1
    return {
        "from_total": float(len(from_control_ids)),
        "from_mapped": float(len(mapped_from & from_control_ids)),
        "from_coverage": float(len(mapped_from & from_control_ids)) / float(total),
    }


def mapping_artifact_to_dict(artifact: MappingArtifact) -> dict:
    return asdict(artifact)
