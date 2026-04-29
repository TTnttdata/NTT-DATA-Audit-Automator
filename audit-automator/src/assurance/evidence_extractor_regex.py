from __future__ import annotations

import re
from dataclasses import asdict
from typing import Any, Dict, Iterable, List, Tuple

from .nist_800_63_4_models import EvidenceSignal


# Minimal deterministic baseline patterns.
# These are intentionally conservative; false negatives are acceptable for MVP,
# false positives should be minimized.
_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("mfa", re.compile(r"\b(mfa|multi[- ]factor|two[- ]factor|2fa)\b", re.IGNORECASE)),
    ("phishing_resistant", re.compile(r"\b(phishing[- ]resistant|fido2|webauthn)\b", re.IGNORECASE)),
    ("hardware_key", re.compile(r"\b(yubikey|hardware (token|key)|security key)\b", re.IGNORECASE)),
    ("device_binding", re.compile(r"\b(device binding|bound device|device[- ]bound)\b", re.IGNORECASE)),
    ("session_management", re.compile(r"\b(session (timeout|management)|idle timeout|reauthentication)\b", re.IGNORECASE)),
    ("risk_assessment", re.compile(r"\b(risk assessment|risk[- ]based|conditional access)\b", re.IGNORECASE)),
    ("logging", re.compile(r"\b(logging|audit log|siem|splunk|sentinel)\b", re.IGNORECASE)),
    ("identity_evidence", re.compile(r"\b(identity evidence|id document|passport|national id)\b", re.IGNORECASE)),
    ("identity_resolution", re.compile(r"\b(identity resolution|resolve identity)\b", re.IGNORECASE)),
    ("identity_validation", re.compile(r"\b(identity validation|validate identity)\b", re.IGNORECASE)),
    ("verification", re.compile(r"\b(identity verification|verify identity|verification)\b", re.IGNORECASE)),
    ("federation_metadata", re.compile(r"\b(federation metadata|saml metadata|openid configuration|oidc metadata)\b", re.IGNORECASE)),
    ("assertion_protection", re.compile(r"\b(assertion (encryption|signing)|signed assertion|encrypted assertion)\b", re.IGNORECASE)),
    ("token_binding", re.compile(r"\b(token binding|cnf|confirmation claim|dpop)\b", re.IGNORECASE)),
]


_KIND_MAP: Dict[str, str] = {
    "logging": "logs",
}


def extract_evidence_signals_from_text(
    text: str,
    *,
    source_ref: str = "",
    min_hits: int = 1,
) -> List[EvidenceSignal]:
    """Extract EvidenceSignals from a chunk of text using regex heuristics."""
    signals: List[EvidenceSignal] = []
    if not text:
        return signals

    for raw_kind, pattern in _PATTERNS:
        hits = len(pattern.findall(text))
        if hits < min_hits:
            continue
        kind = _KIND_MAP.get(raw_kind, raw_kind)
        # Deterministic confidence heuristic: more hits => higher confidence (capped).
        confidence = min(1.0, 0.6 + 0.1 * float(min(hits, 4)))
        signals.append(
            EvidenceSignal(
                kind=kind,  # type: ignore[arg-type]
                present=True,
                confidence=confidence,
                source_refs=[source_ref] if source_ref else [],
                details={"hits": hits, "pattern": raw_kind},
            )
        )

    return signals


def extract_from_normalized_document_payload(payload: Dict[str, Any], *, source_ref: str) -> List[EvidenceSignal]:
    """Extract signals from a normalized doc JSON payload.

    We try common fields:
    - 'text'
    - 'content'
    - 'chunks' with 'text'
    """
    texts: List[str] = []
    for k in ("text", "content"):
        v = payload.get(k)
        if isinstance(v, str) and v.strip():
            texts.append(v)

    chunks = payload.get("chunks")
    if isinstance(chunks, list):
        for ch in chunks:
            if isinstance(ch, dict) and isinstance(ch.get("text"), str):
                texts.append(ch["text"])

    combined = "\n".join(texts)
    return extract_evidence_signals_from_text(combined, source_ref=source_ref)


def signals_to_jsonable(signals: Iterable[EvidenceSignal]) -> List[dict]:
    return [asdict(s) for s in signals]
