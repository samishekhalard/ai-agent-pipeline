"""Keyword-weighted document classifier.

Classifies documents into one of: ``legal``, ``financial``, ``technical``,
or ``general``. The model is a small weighted bag-of-words that is fast,
explainable, and dependency-free — which is exactly what a pipeline demo
needs. Swap in a transformer later if higher accuracy is required.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from agent.core.models import Classification

CATEGORY_KEYWORDS: dict[str, dict[str, float]] = {
    "legal": {
        "agreement": 2.0,
        "contract": 2.5,
        "party": 1.5,
        "parties": 1.5,
        "hereby": 2.5,
        "clause": 2.0,
        "jurisdiction": 2.5,
        "liability": 2.0,
        "plaintiff": 3.0,
        "defendant": 3.0,
        "court": 1.5,
        "indemnify": 3.0,
        "whereas": 2.5,
        "shall": 1.0,
        "breach": 2.0,
        "terms": 1.0,
    },
    "financial": {
        "invoice": 2.5,
        "revenue": 2.5,
        "profit": 2.0,
        "loss": 1.5,
        "tax": 1.5,
        "balance": 2.0,
        "audit": 2.0,
        "quarterly": 2.0,
        "earnings": 2.5,
        "dividend": 2.5,
        "budget": 2.0,
        "expense": 2.0,
        "usd": 1.5,
        "eur": 1.5,
        "payment": 1.5,
        "fiscal": 2.5,
    },
    "technical": {
        "api": 2.0,
        "server": 1.5,
        "database": 2.0,
        "deployment": 2.0,
        "kubernetes": 2.5,
        "docker": 2.0,
        "latency": 2.0,
        "throughput": 2.0,
        "microservice": 2.5,
        "endpoint": 2.0,
        "schema": 1.5,
        "python": 1.5,
        "json": 1.5,
        "architecture": 1.5,
        "pipeline": 1.5,
        "infrastructure": 2.0,
    },
    "general": {
        "hello": 0.5,
        "meeting": 0.8,
        "team": 0.5,
        "update": 0.5,
        "please": 0.3,
        "thanks": 0.3,
        "regards": 0.5,
        "letter": 0.8,
        "note": 0.5,
    },
}

_TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z\-]{1,}")


def _tokenize(text: str) -> list[str]:
    """Lowercase alphabetic tokenizer suitable for English prose.

    Args:
        text: Raw document text.

    Returns:
        list[str]: Lowercased tokens of length ≥ 2.
    """
    return [m.group(0).lower() for m in _TOKEN_RE.finditer(text)]


def classify(text: str) -> Classification:
    """Classify a document into a fixed set of categories.

    Args:
        text: Document text.

    Returns:
        Classification: Best label with per-category scores normalized
        via softmax. A completely empty document resolves to ``general``
        with low confidence.
    """
    tokens = _tokenize(text)
    if not tokens:
        return Classification(
            label="general",
            confidence=0.25,
            scores={c: 0.25 for c in CATEGORY_KEYWORDS},
        )

    counts = Counter(tokens)
    raw_scores: dict[str, float] = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        score = sum(counts.get(k, 0) * w for k, w in keywords.items())
        raw_scores[category] = score

    if all(v == 0 for v in raw_scores.values()):
        return Classification(
            label="general",
            confidence=0.4,
            scores={c: 0.25 for c in CATEGORY_KEYWORDS},
        )

    max_raw = max(raw_scores.values())
    exps = {c: math.exp(v - max_raw) for c, v in raw_scores.items()}
    total = sum(exps.values())
    probs = {c: v / total for c, v in exps.items()}
    label = max(probs, key=probs.get)
    return Classification(
        label=label,
        confidence=round(probs[label], 4),
        scores={c: round(v, 4) for c, v in probs.items()},
    )
