"""PostgreSQL persistence layer with an in-memory fallback for tests."""

from __future__ import annotations

import itertools
import json
import threading
from datetime import datetime, timezone
from typing import Any

from loguru import logger

from agent.core.config import Settings, get_settings
from agent.core.models import ProcessResult


class Database:
    """Thin wrapper around psycopg with an in-memory fallback.

    If the configured PostgreSQL server is unavailable, the class keeps
    results in an in-memory list so demos and tests keep running. The
    fallback is intentionally not persistent across restarts.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._pool: Any = None
        self._memory: list[dict[str, Any]] = []
        self._id_seq = itertools.count(1)
        self._lock = threading.Lock()
        self._connect()

    def _connect(self) -> None:
        """Open a psycopg connection pool; fall back to memory on failure."""
        try:
            from psycopg_pool import ConnectionPool

            self._pool = ConnectionPool(
                conninfo=self.settings.database_url,
                min_size=1,
                max_size=5,
                kwargs={"autocommit": True},
                open=True,
                timeout=5.0,
            )
            with self._pool.connection() as conn:
                conn.execute("SELECT 1")
            self._ensure_schema()
            logger.info("PostgreSQL connection pool ready")
        except Exception as exc:
            logger.warning("DB unavailable ({exc}); using in-memory store", exc=exc)
            self._pool = None

    def _ensure_schema(self) -> None:
        """Create the ``processed_documents`` table if it does not exist."""
        ddl = """
        CREATE TABLE IF NOT EXISTS processed_documents (
            id SERIAL PRIMARY KEY,
            filename VARCHAR(255) NOT NULL,
            classification VARCHAR(50) NOT NULL,
            confidence FLOAT NOT NULL,
            summary TEXT,
            entities JSONB NOT NULL DEFAULT '[]'::jsonb,
            processing_time_ms INTEGER NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_processed_documents_created_at
            ON processed_documents (created_at DESC);
        """
        if self._pool is None:
            return
        with self._pool.connection() as conn:
            conn.execute(ddl)

    @property
    def connected(self) -> bool:
        """True if a live database pool is in use."""
        return self._pool is not None

    def save(self, result: ProcessResult) -> ProcessResult:
        """Persist ``result`` and return a copy enriched with id/created_at.

        Args:
            result: Fully populated pipeline result (id/created_at may be
                unset).

        Returns:
            ProcessResult: Result with ``id`` and ``created_at`` filled in.
        """
        entities_json = [e.model_dump() for e in result.entities]
        if self._pool is None:
            with self._lock:
                row_id = next(self._id_seq)
                row = {
                    "id": row_id,
                    "filename": result.filename,
                    "classification": result.classification.label,
                    "confidence": result.classification.confidence,
                    "summary": result.summary,
                    "entities": entities_json,
                    "processing_time_ms": result.processing_time_ms,
                    "created_at": datetime.now(timezone.utc),
                }
                self._memory.append(row)
            return result.model_copy(update={"id": row["id"], "created_at": row["created_at"]})

        sql = """
        INSERT INTO processed_documents
            (filename, classification, confidence, summary, entities, processing_time_ms)
        VALUES (%s, %s, %s, %s, %s::jsonb, %s)
        RETURNING id, created_at;
        """
        with self._pool.connection() as conn:
            cur = conn.execute(
                sql,
                (
                    result.filename,
                    result.classification.label,
                    result.classification.confidence,
                    result.summary,
                    json.dumps(entities_json),
                    result.processing_time_ms,
                ),
            )
            row = cur.fetchone()
        return result.model_copy(update={"id": row[0], "created_at": row[1]})

    def list_results(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return the most recent results up to ``limit``."""
        if self._pool is None:
            with self._lock:
                rows = sorted(self._memory, key=lambda r: r["id"], reverse=True)[:limit]
                return [self._serialize(r) for r in rows]
        sql = """
        SELECT id, filename, classification, confidence, summary, entities,
               processing_time_ms, created_at
        FROM processed_documents
        ORDER BY created_at DESC
        LIMIT %s;
        """
        with self._pool.connection() as conn:
            cur = conn.execute(sql, (limit,))
            rows = cur.fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_result(self, result_id: int) -> dict[str, Any] | None:
        """Return a single result by id, or None if it does not exist."""
        if self._pool is None:
            with self._lock:
                for row in self._memory:
                    if row["id"] == result_id:
                        return self._serialize(row)
            return None
        sql = """
        SELECT id, filename, classification, confidence, summary, entities,
               processing_time_ms, created_at
        FROM processed_documents WHERE id = %s;
        """
        with self._pool.connection() as conn:
            cur = conn.execute(sql, (result_id,))
            row = cur.fetchone()
        return self._row_to_dict(row) if row else None

    @staticmethod
    def _row_to_dict(row: tuple[Any, ...]) -> dict[str, Any]:
        """Convert a psycopg row tuple to a JSON-friendly dict."""
        return {
            "id": row[0],
            "filename": row[1],
            "classification": row[2],
            "confidence": row[3],
            "summary": row[4],
            "entities": row[5],
            "processing_time_ms": row[6],
            "created_at": row[7].isoformat() if row[7] else None,
        }

    @staticmethod
    def _serialize(row: dict[str, Any]) -> dict[str, Any]:
        """Convert an in-memory row to a JSON-friendly dict."""
        out = dict(row)
        ts = out.get("created_at")
        if isinstance(ts, datetime):
            out["created_at"] = ts.isoformat()
        return out


_db_instance: Database | None = None
_db_lock = threading.Lock()


def get_db() -> Database:
    """Return the process-wide database singleton."""
    global _db_instance
    with _db_lock:
        if _db_instance is None:
            _db_instance = Database()
        return _db_instance


def reset_db_for_tests() -> None:
    """Reset the singleton so tests can re-initialize it."""
    global _db_instance
    with _db_lock:
        _db_instance = None
