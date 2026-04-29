from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from .nist_800_63_4_models import AssuranceTarget, EvidenceSignal
from .nist_800_63_4_rules import assurance_result_to_dict, evaluate_assurance
from .evidence_batch import extract_signals_gcs_batch, extract_signals_local_batch


def run_assurance_from_batch(
    *,
    batch_source: str,
    batch_input: str,
    recursive: bool = True,
    min_confidence: float = 0.6,
    target: Optional[Dict[str, Any]] = None,
    signals_output: Optional[str] = None,
    assurance_output: Optional[str] = None,
    gcs_client: Any = None,
) -> Dict[str, Any]:
    """One-shot helper: batch extract -> assurance evaluate.

    Returns a report dict containing:
      - extracted signals (deduped)
      - extraction stats
      - assurance result
    """
    if target is None:
        target = {"aal": "AAL2"}  # sensible default for MVP

    if batch_source == "local":
        signals, stats = extract_signals_local_batch(input_path=batch_input, recursive=recursive)
    elif batch_source == "gcs":
        if gcs_client is None:
            raise ValueError("gcs_client is required when batch_source='gcs'")
        signals, stats = extract_signals_gcs_batch(gcs_client=gcs_client, prefix=batch_input, recursive=recursive)
    else:
        raise ValueError("batch_source must be 'local' or 'gcs'")

    assurance_target = AssuranceTarget(**target)
    result = evaluate_assurance(
        target=assurance_target,
        signals=signals,
        min_confidence=min_confidence,
    )

    report = {
        "target": target,
        "min_confidence": min_confidence,
        "extraction": stats,
        "signals": [asdict(s) for s in signals],
        "assurance_result": assurance_result_to_dict(result),
    }

    if signals_output:
        out_path = Path(signals_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({"signals": [asdict(s) for s in signals], "stats": stats}, ensure_ascii=False, indent=2), encoding="utf-8")

    if assurance_output:
        out_path = Path(assurance_output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(assurance_result_to_dict(result), ensure_ascii=False, indent=2), encoding="utf-8")

    return report
