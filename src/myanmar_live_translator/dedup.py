"""Remove repeated words caused by overlapping ASR windows."""

from __future__ import annotations

import re

_STRIP = ".,!?;:()[]{}\"'“”。，！？；："


def _words(text: str) -> list[str]:
    return [word.strip(_STRIP).lower() for word in text.split() if word.strip(_STRIP)]


def dedup_text(previous: str, new: str) -> str:
    """Drop from ``new`` the longest word overlap with the tail of ``previous``."""
    new = new.strip()
    if not new:
        return ""
    prev_words = _words(previous)
    new_words = new.split()
    if not prev_words or not new_words:
        return new

    limit = min(len(prev_words), len(new_words))
    for size in range(limit, 0, -1):
        if _words(" ".join(prev_words[-size:])) == _words(" ".join(new_words[:size])):
            return " ".join(new_words[size:]).strip()
    return new
