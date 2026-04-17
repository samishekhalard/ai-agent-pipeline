"""Tests for text processing and entity extraction."""

from __future__ import annotations

from agent.processors.text_processor import (
    extract_entities,
    normalize_whitespace,
    word_count,
)


def test_normalize_whitespace_collapses_runs():
    assert normalize_whitespace("a\n\n  b\t c") == "a b c"


def test_word_count_splits_on_whitespace():
    assert word_count("one two three") == 3


def test_extracts_email():
    text = "Contact us at team@example.com for details."
    ents = extract_entities(text)
    assert any(e.label == "EMAIL" and e.text == "team@example.com" for e in ents)


def test_extracts_url():
    text = "See https://example.com/docs for the spec."
    ents = extract_entities(text)
    assert any(e.label == "URL" and "example.com" in e.text for e in ents)


def test_extracts_money_and_date():
    text = "The invoice for $12,500.00 is due 2026-05-01."
    ents = extract_entities(text)
    labels = {e.label for e in ents}
    assert "MONEY" in labels
    assert "DATE" in labels


def test_extracts_organization():
    text = "Signed by Acme Corp. and Globex LLC today."
    ents = extract_entities(text)
    org_texts = [e.text for e in ents if e.label == "ORG"]
    assert any("Acme" in t for t in org_texts)


def test_entities_are_sorted_by_offset():
    text = "Email a@b.com then visit https://x.io on 2026-01-01."
    ents = extract_entities(text)
    offsets = [e.start for e in ents]
    assert offsets == sorted(offsets)


def test_entities_are_unique():
    text = "a@b.com a@b.com"
    ents = extract_entities(text)
    emails = [e for e in ents if e.label == "EMAIL"]
    # Same surface form at different offsets is allowed; same offset is not.
    assert len({(e.start, e.end) for e in emails}) == len(emails)
