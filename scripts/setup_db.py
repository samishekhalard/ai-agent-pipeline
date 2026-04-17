"""Initialize the PostgreSQL schema for the AI Agent Pipeline.

Usage::

    python -m scripts.setup_db

This is idempotent and safe to rerun.
"""

from __future__ import annotations

import sys

from loguru import logger

from agent.database.db import get_db


def main() -> int:
    """Ensure the database schema exists.

    Returns:
        int: 0 on success, 1 if no live database is available.
    """
    db = get_db()
    if not db.connected:
        logger.error("No PostgreSQL connection available; check DATABASE_URL")
        return 1
    logger.info("Database schema ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
