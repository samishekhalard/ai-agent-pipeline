"""Tests for the document classifier."""

from __future__ import annotations

from agent.processors.classifier import classify


def test_classifies_legal_document():
    text = (
        "This agreement is entered into by the parties hereby. "
        "Jurisdiction: Delaware. The plaintiff and defendant shall abide "
        "by all clauses. Breach of contract will incur liability."
    )
    result = classify(text)
    assert result.label == "legal"
    assert result.confidence > 0.5


def test_classifies_financial_document():
    text = (
        "Quarterly earnings report for fiscal Q3. Revenue was USD 12M, "
        "up 8% YoY. Dividend of $0.25 per share. Audit complete."
    )
    result = classify(text)
    assert result.label == "financial"
    assert result.confidence > 0.4


def test_classifies_technical_document():
    text = (
        "The microservice exposes a REST API over HTTPS. The deployment "
        "uses Kubernetes and Docker. Database schema is PostgreSQL. "
        "Average endpoint latency under load is 42ms."
    )
    result = classify(text)
    assert result.label == "technical"
    assert result.confidence > 0.4


def test_empty_document_defaults_to_general():
    result = classify("")
    assert result.label == "general"
    assert 0.0 <= result.confidence <= 1.0


def test_scores_are_probabilities():
    result = classify("Hello team, quick note on the meeting update.")
    total = sum(result.scores.values())
    # scores are rounded to 4 decimals when serialized
    assert abs(total - 1.0) < 1e-3
    assert all(0.0 <= v <= 1.0 for v in result.scores.values())
