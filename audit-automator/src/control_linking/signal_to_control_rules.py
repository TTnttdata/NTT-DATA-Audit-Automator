from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Set, Tuple

from ..assurance.nist_800_63_4_models import EvidenceSignal


@dataclass(frozen=True)
class ControlRef:
    framework: str
    source_id: str
    rationale: str = ""


# Minimal deterministic rule set: map evidence kinds to example control IDs.
# This is intended as a production-safe baseline (transparent & reviewable),
# not as an exhaustive mapping.
_SIGNAL_TO_NIST80053: Dict[str, List[ControlRef]] = {
    "mfa": [ControlRef(framework="nist_800_53", source_id="IA-2", rationale="MFA maps to Identification and Authentication mechanisms.")],
    "phishing_resistant": [ControlRef(framework="nist_800_53", source_id="IA-2", rationale="Phishing-resistant authentication is part of IA-2 strengthened auth.")],
    "hardware_key": [ControlRef(framework="nist_800_53", source_id="IA-2", rationale="Hardware token usage supports IA-2.")],
    "logs": [ControlRef(framework="nist_800_53", source_id="AU-2", rationale="Logging/auditing events."), ControlRef(framework="nist_800_53", source_id="AU-12", rationale="Audit generation.")],
    "session_management": [ControlRef(framework="nist_800_53", source_id="AC-12", rationale="Session termination/timeout control.")],
    "risk_assessment": [ControlRef(framework="nist_800_53", source_id="RA-3", rationale="Risk assessment / risk-based controls.")],
}

_SIGNAL_TO_DORA: Dict[str, List[ControlRef]] = {
    "logs": [ControlRef(framework="dora", source_id="DORA.LOG.01", rationale="Operational logging and monitoring evidence.")],
    "risk_assessment": [ControlRef(framework="dora", source_id="DORA.RISK.01", rationale="Risk management / assessment evidence.")],
    "mfa": [ControlRef(framework="dora", source_id="DORA.IDM.01", rationale="IAM + strong authentication evidence.")],
}


def link_signals_to_controls(
    signals: Iterable[EvidenceSignal],
    *,
    target_frameworks: Set[str],
) -> Dict[str, List[ControlRef]]:
    """Return mapping: evidence_kind -> list of ControlRef."""
    out: Dict[str, List[ControlRef]] = {}
    for s in signals:
        if not s.present:
            continue

        refs: List[ControlRef] = []
        if "nist_800_53" in target_frameworks:
            refs.extend(_SIGNAL_TO_NIST80053.get(s.kind, []))
        if "dora" in target_frameworks:
            refs.extend(_SIGNAL_TO_DORA.get(s.kind, []))

        if refs:
            out[s.kind] = refs
    return out


def compute_control_coverage(linked: Dict[str, List[ControlRef]]) -> Dict[str, object]:
    """Compute simple coverage per framework from linked rules."""
    frameworks: Dict[str, Set[str]] = {}
    for _, refs in linked.items():
        for r in refs:
            frameworks.setdefault(r.framework, set()).add(r.source_id)

    return {
        "frameworks": {fw: {"controls_with_evidence": len(ids), "control_ids": sorted(ids)} for fw, ids in frameworks.items()}
    }
