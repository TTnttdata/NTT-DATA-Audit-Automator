from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class LinkingRuleControl:
    source_id: str
    rationale: str = ""


@dataclass(frozen=True)
class LinkingRule:
    signal_kind: str
    controls: List[LinkingRuleControl]


@dataclass(frozen=True)
class SignalToControlLinkingArtifact:
    version: str
    framework: str
    rules: List[LinkingRule]
    metadata: Dict[str, Any]


def load_signal_to_control_linking_artifact(path: str) -> SignalToControlLinkingArtifact:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))

    rules: List[LinkingRule] = []
    for r in payload.get("rules") or []:
        controls = [LinkingRuleControl(**c) for c in (r.get("controls") or [])]
        rules.append(LinkingRule(signal_kind=r["signal_kind"], controls=controls))

    return SignalToControlLinkingArtifact(
        version=payload.get("version", "unknown"),
        framework=payload["framework"],
        rules=rules,
        metadata=payload.get("metadata") or {},
    )
