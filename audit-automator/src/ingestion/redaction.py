from __future__ import annotations

import re

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# German IBAN format heuristic (accepts spaces)
_IBAN_RE = re.compile(r"\bDE\d{2}(?:\s?\d{4}){4}\s?\d{2}\b")
# Very coarse phone heuristic; intentionally conservative to reduce false positives.
_PHONE_RE = re.compile(r"\b(?:\+?\d[\d\s().-]{7,}\d)\b")


def redact_text(text: str) -> str:
    """Basic deterministic redaction.

    MVP: mask obvious PII-like patterns.
    This is NOT a replacement for a proper DLP solution.
    """
    # order matters: redact IBAN before phone to avoid partial masking
    text = _IBAN_RE.sub("[REDACTED_IBAN]", text)
    text = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = _PHONE_RE.sub("[REDACTED_PHONE]", text)
    return text
