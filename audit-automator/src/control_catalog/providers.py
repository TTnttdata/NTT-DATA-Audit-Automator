from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Protocol

from .models import CanonicalControl, FrameworkId


class ControlCatalogProvider(Protocol):
    """Pluggable interface for loading controls from a framework catalog source."""

    framework: FrameworkId

    def iter_controls(self) -> Iterable[CanonicalControl]:
        """Iterate controls in the provider's framework."""
        raise NotImplementedError


@dataclass(frozen=True)
class ProviderSummary:
    framework: FrameworkId
    control_count: int
