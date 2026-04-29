from __future__ import annotations

from dataclasses import asdict
from typing import Dict, Iterable, List, Optional, Tuple

from .nist_800_63_4_models import (
    AssuranceResult,
    AssuranceTarget,
    EvidenceKind,
    EvidenceSignal,
    IdentityAssuranceLevel,
    AuthenticatorAssuranceLevel,
    FederationAssuranceLevel,
)


def _present_kinds(signals: Iterable[EvidenceSignal], *, min_confidence: float = 0.6) -> Dict[EvidenceKind, EvidenceSignal]:
    """Return the best signal per kind that is present with sufficient confidence."""
    best: Dict[EvidenceKind, EvidenceSignal] = {}
    for s in signals:
        if not s.present:
            continue
        if s.confidence < min_confidence:
            continue
        existing = best.get(s.kind)
        if existing is None or s.confidence > existing.confidence:
            best[s.kind] = s
    return best


def _can_meet(required: List[EvidenceKind], present: Dict[EvidenceKind, EvidenceSignal]) -> Tuple[bool, List[EvidenceKind]]:
    missing = [k for k in required if k not in present]
    return (len(missing) == 0, missing)


# NOTE:
# This is a pragmatic MVP ruleset, not a full re-implementation of the SP 800-63-4 text.
# Goal: deterministic, explainable scoring based on evidence signals.
# You can later replace these requirements with a curated, versioned rule table derived from the publication.

IAL_REQUIREMENTS: Dict[IdentityAssuranceLevel, List[EvidenceKind]] = {
    "IAL1": ["identity_evidence"],
    "IAL2": ["identity_evidence", "identity_resolution", "identity_validation", "verification"],
    "IAL3": ["identity_evidence", "identity_resolution", "identity_validation", "verification"],
}

AAL_REQUIREMENTS: Dict[AuthenticatorAssuranceLevel, List[EvidenceKind]] = {
    "AAL1": ["session_management"],
    "AAL2": ["mfa", "session_management", "risk_assessment"],
    "AAL3": ["mfa", "phishing_resistant", "hardware_key", "session_management", "risk_assessment", "device_binding"],
}

FAL_REQUIREMENTS: Dict[FederationAssuranceLevel, List[EvidenceKind]] = {
    "FAL1": ["federation_metadata"],
    "FAL2": ["federation_metadata", "assertion_protection"],
    "FAL3": ["federation_metadata", "assertion_protection", "token_binding"],
}


def evaluate_assurance(
    *,
    target: AssuranceTarget,
    signals: List[EvidenceSignal],
    min_confidence: float = 0.6,
) -> AssuranceResult:
    present = _present_kinds(signals, min_confidence=min_confidence)
    gaps: List[str] = []
    used_signals = list(present.values())

    achieved_ial: Optional[IdentityAssuranceLevel] = None
    achieved_aal: Optional[AuthenticatorAssuranceLevel] = None
    achieved_fal: Optional[FederationAssuranceLevel] = None

    # Evaluate IAL
    if target.ial:
        req = IAL_REQUIREMENTS[target.ial]
        ok, missing = _can_meet(req, present)
        if ok:
            achieved_ial = target.ial
        else:
            achieved_ial = None
            gaps.append(f"IAL target {target.ial} not met. Missing evidence kinds: {missing}")

    # Evaluate AAL
    if target.aal:
        req = AAL_REQUIREMENTS[target.aal]
        ok, missing = _can_meet(req, present)
        if ok:
            achieved_aal = target.aal
        else:
            achieved_aal = None
            gaps.append(f"AAL target {target.aal} not met. Missing evidence kinds: {missing}")

    # Evaluate FAL
    if target.fal:
        req = FAL_REQUIREMENTS[target.fal]
        ok, missing = _can_meet(req, present)
        if ok:
            achieved_fal = target.fal
        else:
            achieved_fal = None
            gaps.append(f"FAL target {target.fal} not met. Missing evidence kinds: {missing}")

    return AssuranceResult(
        target=target,
        achieved_ial=achieved_ial,
        achieved_aal=achieved_aal,
        achieved_fal=achieved_fal,
        gaps=gaps,
        used_signals=used_signals,
        metadata={
            "min_confidence": min_confidence,
            "present_kinds": sorted(list(present.keys())),
            "rules_version": "mvp-0.1",
        },
    )


def assurance_result_to_dict(result: AssuranceResult) -> dict:
    """Serialize result into JSON-friendly dict."""
    d = asdict(result)
    return d
