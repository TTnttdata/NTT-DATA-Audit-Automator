from __future__ import annotations

from dataclasses import asdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ..assurance.nist_800_63_4_models import EvidenceSignal
from ..control_catalog.models import CanonicalControl
from .linking_artifact import SignalToControlLinkingArtifact


def _index_rules(artifact: SignalToControlLinkingArtifact) -> Dict[str, list]:
    out: Dict[str, list] = {}
    for r in artifact.rules:
        out.setdefault(r.signal_kind, []).extend(r.controls)
    return out


def build_control_evidence_matrix(
    *,
    controls: Iterable[CanonicalControl],
    signals: Iterable[EvidenceSignal],
    linking: SignalToControlLinkingArtifact,
    min_confidence: float = 0.0,
) -> Dict[str, Any]:
    """Build a per-control evidence matrix.

    Output shape is designed for JSON:
      - controls: list of {control_ref, title, evidence_items[], best_confidence, has_evidence}
      - stats: counts
    """
    rule_index = _index_rules(linking)

    # Pre-index signals by kind
    sigs_by_kind: Dict[str, List[EvidenceSignal]] = {}
    for s in signals:
        if not s.present:
            continue
        if s.confidence < min_confidence:
            continue
        sigs_by_kind.setdefault(s.kind, []).append(s)

    matrix_controls: List[Dict[str, Any]] = []
    controls_total = 0
    with_evidence = 0

    for c in controls:
        controls_total += 1

        evidence_items: List[Dict[str, Any]] = []
        best = 0.0

        # find which signal_kinds map to this control
        mapped_kinds: List[str] = []
        for kind, mapped_controls in rule_index.items():
            if any(mc.source_id == c.ref.source_id for mc in mapped_controls):
                mapped_kinds.append(kind)

        for kind in mapped_kinds:
            for sig in sigs_by_kind.get(kind, []):
                best = max(best, float(sig.confidence))
                evidence_items.append(
                    {
                        "signal_kind": sig.kind,
                        "confidence": sig.confidence,
                        "source_refs": sig.source_refs,
                        "details": sig.details or {},
                    }
                )

        has_evidence = len(evidence_items) > 0
        if has_evidence:
            with_evidence += 1

        matrix_controls.append(
            {
                "control_ref": asdict(c.ref),
                "title": c.ref.title,
                "has_evidence": has_evidence,
                "best_confidence": best,
                "evidence_items": evidence_items,
            }
        )

    return {
        "framework": linking.framework,
        "linking_version": linking.version,
        "min_confidence": min_confidence,
        "stats": {
            "controls_total": controls_total,
            "controls_with_evidence": with_evidence,
            "coverage_ratio": (with_evidence / controls_total) if controls_total else 0.0,
        },
        "controls": matrix_controls,
    }
