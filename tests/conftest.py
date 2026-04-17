"""Shared pytest fixtures for the AI Agent Pipeline.

Tests run fully offline: stub LLM, in-memory database, no Redis. The
rate limiter is left enabled so its behavior is exercised too — it
fails open when Redis is unavailable, which is the intended contract.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("USE_STUB_LLM", "true")
os.environ.setdefault(
    "DATABASE_URL", "postgresql://pipeline:pipeline@127.0.0.1:1/pipeline"
)
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:1/0")

from agent.core.cache import RedisCache  # noqa: E402
from agent.core.config import get_settings  # noqa: E402
from agent.database import db as db_module  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_singletons():
    """Reset singletons between tests so state does not leak."""
    db_module.reset_db_for_tests()
    RedisCache.reset_for_tests()
    get_settings.cache_clear()
    yield
    db_module.reset_db_for_tests()
    RedisCache.reset_for_tests()
