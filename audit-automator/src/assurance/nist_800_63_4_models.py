from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional


# NIST SP 800-63-4 (draft) builds on the IAL/AAL/FAL concepts from the 800-63 series.
# We model them as enums so that policy/rules can be deterministic and testable.


IdentityAssuranceLevel = Literal["IAL1", "IAL2", "IAL3"]
AuthenticatorAssuranceLevel = Literal["AAL1", "AAL2", "AAL3"]
FederationAssuranceLevel = Literal["FAL1", "FAL2", "FAL3"]


AssuranceDimension = Literal["identity", "authenticator", "federation"]


EvidenceKind = Literal[
    # identity proofing / identity evidence
    "identity_evidence",
    "identity_resolution",
    "identity_validation",
    "verification",
    # authenticator / auth
    "mfa",
    "phishing_resistant",
    "hardware_key",
    "device_binding",
    "risk_assessment",
    "session_management",
    # federation
    "assertion_protection",
    "token_binding",
    "federation_metadata",
    # generic
    "policy_document",
    "configuration",
    "logs",
    "test_results",
    "other",
]


@dataclass(frozen=True)
class EvidenceSignal:
    """Atomic evidence signal extracted from documents/configs/logs.

    This is intentionally framework-agnostic; the mapping from signals to
    assurance requirements is deterministic (rules).
    """

    kind: EvidenceKind
    present: bool
    confidence: float = 1.0  # 0..1
    source_refs: List[str] = field(default_factory=list)  # URIs/doc_ids
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AssuranceTarget:
    """Desired target assurance levels for an assessment scope."""

    ial: Optional[IdentityAssuranceLevel] = None
    aal: Optional[AuthenticatorAssuranceLevel] = None
    fal: Optional[FederationAssuranceLevel] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AssuranceResult:
    """Deterministic result of evaluating evidence signals against a target."""

    target: AssuranceTarget
    achieved_ial: Optional[IdentityAssuranceLevel]
    achieved_aal: Optional[AuthenticatorAssuranceLevel]
    achieved_fal: Optional[FederationAssuranceLevel]
    gaps: List[str]
    used_signals: List[EvidenceSignal] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
