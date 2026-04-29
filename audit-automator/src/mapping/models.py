from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional


MappingStrength = Literal["equivalent", "strong", "partial", "weak", "none"]


@dataclass(frozen=True)
class MappingControlRef:
    framework: str
    source_id: str
    title: Optional[str] = None


@dataclass(frozen=True)
class ControlMapping:
    """Represents a mapping from one control to one or more controls in another framework."""

    from_control: MappingControlRef
    to_controls: List[MappingControlRef]
    strength: MappingStrength = "partial"
    rationale: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MappingArtifact:
    version: str
    from_framework: str
    to_framework: str
    mappings: List[ControlMapping]
    metadata: Dict[str, Any] = field(default_factory=dict)
