from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from .nist_800_63_4_models import EvidenceSignal


DEFAULT_PROMPT_PATH = "audit-automator/assets/json/prompts/evidence_signals_extraction_prompt.txt"
DEFAULT_SCHEMA_PATH = "audit-automator/assets/schemas/evidence_signals_schema.json"


def _load_text_prompt(prompt_path: str) -> str:
    p = Path(prompt_path)
    return p.read_text(encoding="utf-8")


def _load_schema(schema_path: str) -> Dict[str, Any]:
    p = Path(schema_path)
    return json.loads(p.read_text(encoding="utf-8"))


def _doc_text_from_payload(payload: Dict[str, Any], *, max_chars: int = 50_000) -> str:
    # keep in sync with regex extractor heuristics
    texts: List[str] = []

    # Prefer chunk budgeting if chunks exist (production hardening: avoid unbounded prompts)
    chunks = payload.get("chunks")
    if isinstance(chunks, list) and chunks:
        from .text_budgeting import select_chunks_with_budget

        txt, _stats = select_chunks_with_budget(chunks=chunks, max_chars=max_chars)
        return txt

    for k in ("text", "content"):
        v = payload.get(k)
        if isinstance(v, str) and v.strip():
            texts.append(v)

    doc_text = "\n".join(texts)
    return doc_text[:max_chars]


async def extract_evidence_signals_llm(
    *,
    ai_client: Any,
    normalized_payload: Dict[str, Any],
    source_ref: str = "",
    prompt_path: str = DEFAULT_PROMPT_PATH,
    schema_path: str = DEFAULT_SCHEMA_PATH,
    model_override: Optional[str] = None,
) -> List[EvidenceSignal]:
    """LLM extraction path via AiClient.generate_validated_json_response.

    - Requires configured AiClient (Vertex AI)
    - Output is validated against evidence_signals_schema.json
    """
    schema = _load_schema(schema_path)
    prompt_template = _load_text_prompt(prompt_path)

    doc_text = _doc_text_from_payload(normalized_payload, max_chars=50_000)

    prompt = prompt_template.replace("{{DOCUMENT_TEXT}}", doc_text)

    response = await ai_client.generate_validated_json_response(
        prompt=prompt,
        json_schema=schema,
        gcs_uris=None,
        request_context_log=f"EvidenceSignalsLLM:{source_ref}",
        model_override=model_override,
    )

    signals: List[EvidenceSignal] = []
    for s in response.get("signals") or []:
        if not isinstance(s, dict):
            continue
        # attach source_ref if model didn't do it
        srcs = s.get("source_refs") or []
        if not isinstance(srcs, list):
            srcs = []
        if source_ref and source_ref not in srcs:
            srcs = [source_ref] + list(srcs)

        signals.append(
            EvidenceSignal(
                kind=s.get("kind"),
                present=bool(s.get("present")),
                confidence=float(s.get("confidence", 1.0)) if s.get("confidence") is not None else 1.0,
                source_refs=[str(x) for x in srcs if x],
                details=s.get("details") or {},
            )
        )

    return signals


def signals_to_jsonable(signals: List[EvidenceSignal]) -> List[dict]:
    return [asdict(s) for s in signals]
