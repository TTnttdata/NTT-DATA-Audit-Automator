from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional


FrameworkId = Literal["bsi", "iso27001", "iso27002", "dora", "nist_800_53"]


MappingStrength = Literal["strong", "partial", "informational"]


EvidenceType = Literal[
    "policy",
    "procedure",
    "process",
    "config",
    "architecture",
    "log",
    "ticket",
    "contract",
    "training",
    "other",
]


@dataclass(frozen=True)
class ControlRef:
    """Reference to a control in a specific framework (public identifier)."""

    framework: FrameworkId
    source_id: str  # e.g. "ISO27001:A.5.1", "NIST:AC-2", "BSI:OPS.1.1.1"
    title: Optional[str] = None


@dataclass(frozen=True)
class CanonicalControl:
    """Framework-agnostic, internal representation of a control.

    Notes:
    - `canonical_id` is the internal stable identifier we use across the system.
    - `ref` identifies the original framework control.
    - `requirements` should be atomic "shall" statements when possible.
    """

    canonical_id: str
    ref: ControlRef
    description: Optional[str] = None
    requirements: List[str] = field(default_factory=list)
    expected_evidence_types: List[EvidenceType] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ControlMapping:
    """Mapping between controls from different frameworks.

    This is meant to be versioned as an artifact and reviewable.
    """

    from_control: ControlRef
    to_controls: List[ControlRef]
    strength: MappingStrength
    rationale: str
    metadata: Dict[str, Any] = field(default_factory=dict)
