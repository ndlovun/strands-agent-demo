"""Deterministic prompt handling for guardrail-sensitive educational questions."""

from __future__ import annotations

import re

_GENERAL_COMPARISON = re.compile(
    r"^\s*when\s+(?:should|would|do)\s+i\s+use\s+(.+?\s+(?:vs\.?|versus|instead of|rather than)\s+.+?)\??\s*$",
    re.IGNORECASE,
)


def normalize_general_comparison(prompt: str) -> str:
    """Rewrite an unambiguously generic strategy comparison without first-person phrasing."""
    match = _GENERAL_COMPARISON.match(prompt)
    if not match:
        return prompt

    strategies = match.group(1)
    return (
        "For general education, compare the market conditions in which a hypothetical trader "
        f"might use {strategies}. Explain mechanics, trade-offs, and risks without making a "
        "personal recommendation."
    )
