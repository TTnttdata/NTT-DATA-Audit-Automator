from __future__ import annotations

from typing import Dict, List, Tuple


def select_chunks_with_budget(
    *,
    chunks: List[Dict],
    max_chars: int,
    head_chars: int = 1500,
    per_chunk_chars: int = 2000,
) -> Tuple[str, Dict[str, int]]:
    """Build a prompt text from normalized payload chunks under a simple character budget.

    Strategy (deterministic, cheap):
    - Always include first `head_chars` characters of concatenated doc as context.
    - Then include chunk texts truncated to `per_chunk_chars` until max_chars reached.
    """
    texts: List[str] = []
    used = 0
    included_chunks = 0

    # Head context
    all_concat = ""
    for ch in chunks:
        t = ch.get("text") if isinstance(ch, dict) else None
        if isinstance(t, str):
            all_concat += t + "\n"
        if len(all_concat) >= head_chars:
            break

    head = all_concat[:head_chars]
    if head:
        texts.append(head)
        used += len(head)

    # Add per-chunk
    for ch in chunks:
        if used >= max_chars:
            break
        t = ch.get("text") if isinstance(ch, dict) else None
        if not isinstance(t, str) or not t.strip():
            continue
        snippet = t[:per_chunk_chars]
        if used + len(snippet) + 2 > max_chars:
            break
        texts.append(snippet)
        used += len(snippet) + 2
        included_chunks += 1

    return "\n\n".join(texts), {"used_chars": used, "included_chunks": included_chunks, "max_chars": max_chars}
