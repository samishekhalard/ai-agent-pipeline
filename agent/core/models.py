"""Pydantic request and response models for the AI agent API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ProcessRequest(BaseModel):
    """Incoming document payload forwarded by n8n or a direct caller.

    Attributes:
        filename: Original filename used for storage and display.
        content: Raw text contents of the document.
        metadata: Optional free-form metadata from the upstream system.
    """

    filename: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Entity(BaseModel):
    """A single extracted entity from a document.

    Attributes:
        text: Surface form of the entity.
        label: Entity type (EMAIL, URL, DATE, MONEY, ORG, NUMBER).
        start: Character offset where the entity begins.
        end: Character offset where the entity ends.
    """

    text: str
    label: str
    start: int
    end: int


class Classification(BaseModel):
    """Document classification result.

    Attributes:
        label: One of legal, financial, technical, general.
        confidence: Model confidence in the range 0 to 1.
        scores: Per-label scores for transparency.
    """

    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    scores: dict[str, float]


class ProcessResult(BaseModel):
    """Full pipeline result returned by ``POST /process``.

    Attributes:
        id: Row identifier assigned after insert. None if persistence failed.
        filename: Input filename.
        classification: Document classification.
        summary: LLM-generated summary.
        entities: Extracted entities.
        processing_time_ms: Wall-clock duration of the pipeline.
        created_at: Timestamp when the record was stored.
    """

    id: int | None = None
    filename: str
    classification: Classification
    summary: str
    entities: list[Entity]
    processing_time_ms: int
    created_at: datetime | None = None


class HealthStatus(BaseModel):
    """Response model for ``GET /health``."""

    status: str
    service: str
    version: str
    llm_loaded: bool
    database_connected: bool
