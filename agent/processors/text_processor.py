"""Text normalization and lightweight named-entity extraction."""

from __future__ import annotations

import re

from agent.core.models import Entity

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_URL_RE = re.compile(r"https?://[^\s)>\]]+")
_DATE_RE = re.compile(
    r"\b("
    r"\d{4}-\d{2}-\d{2}"
    r"|\d{1,2}/\d{1,2}/\d{2,4}"
    r"|(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+\d{1,2},?\s+\d{4}"
    r")\b"
)
_MONEY_RE = re.compile(r"(?:\$|USD\s?|EUR\s?|€|£)\s?\d{1,3}(?:[,\d]{0,})(?:\.\d+)?")
_ORG_RE = re.compile(
    r"\b[A-Z][a-zA-Z0-9&]{2,}(?:\s+[A-Z][a-zA-Z0-9&]+){0,4}"
    r"\s+(?:Inc|LLC|Ltd|Corp|Corporation|Company|GmbH|PLC)\b\.?"
)
_NUMBER_RE = re.compile(r"\b\d{3,}(?:\.\d+)?\b")


def normalize_whitespace(text: str) -> str:
    """Collapse repeated whitespace into single spaces.

    Args:
        text: Raw input text.

    Returns:
        str: Text with runs of whitespace collapsed to single spaces.
    """
    return re.sub(r"\s+", " ", text).strip()


def extract_entities(text: str) -> list[Entity]:
    """Extract entities using compiled regex patterns.

    This is intentionally dependency-free so the pipeline can run in a
    small container. Replace with spaCy's ``en_core_web_sm`` if higher
    recall is required.

    Args:
        text: Document text.

    Returns:
        list[Entity]: Entities sorted by offset, de-duplicated by
        (label, start, end).
    """
    entities: list[Entity] = []
    patterns: list[tuple[re.Pattern[str], str]] = [
        (_EMAIL_RE, "EMAIL"),
        (_URL_RE, "URL"),
        (_DATE_RE, "DATE"),
        (_MONEY_RE, "MONEY"),
        (_ORG_RE, "ORG"),
        (_NUMBER_RE, "NUMBER"),
    ]
    for pattern, label in patterns:
        for match in pattern.finditer(text):
            entities.append(
                Entity(
                    text=match.group(0).strip(),
                    label=label,
                    start=match.start(),
                    end=match.end(),
                )
            )

    seen: set[tuple[str, int, int]] = set()
    unique: list[Entity] = []
    for ent in sorted(entities, key=lambda e: (e.start, e.end)):
        key = (ent.label, ent.start, ent.end)
        if key in seen:
            continue
        seen.add(key)
        unique.append(ent)
    return unique


def word_count(text: str) -> int:
    """Return the number of whitespace-delimited tokens in ``text``."""
    return len(text.split())
