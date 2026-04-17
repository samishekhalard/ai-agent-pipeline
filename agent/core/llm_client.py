"""Thin wrapper around llama-cpp with a deterministic fallback."""

from __future__ import annotations

import re
import threading
from typing import Any

from loguru import logger

from agent.core.config import Settings, get_settings


class LocalLLMClient:
    """Client that talks to a local llama-cpp model or a stub fallback.

    The stub is used in three cases:

    * ``settings.use_stub_llm`` is True.
    * The configured model file is missing.
    * llama-cpp-python is not installed in the runtime environment.

    This keeps tests and CI runs fast and dependency-free while still
    allowing production deployments to load a real GGUF model.
    """

    _instance: "LocalLLMClient | None" = None
    _lock = threading.Lock()

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._llm: Any = None
        self._load()

    @classmethod
    def instance(cls) -> "LocalLLMClient":
        """Return a process-wide singleton LLM client.

        Returns:
            LocalLLMClient: Shared client used by request handlers.
        """
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _load(self) -> None:
        """Attempt to load llama-cpp; fall back to the stub on any failure."""
        if self.settings.use_stub_llm:
            logger.info("LLM stub mode enabled via settings; skipping model load")
            return
        if not self.settings.model_file_exists:
            logger.warning(
                "Model file missing at {path}; falling back to stub",
                path=self.settings.llm_model_path,
            )
            return
        try:
            from llama_cpp import Llama

            self._llm = Llama(
                model_path=self.settings.llm_model_path,
                n_ctx=self.settings.llm_context_size,
                n_threads=self.settings.llm_threads,
                verbose=False,
            )
            logger.info("Loaded llama-cpp model from {p}", p=self.settings.llm_model_path)
        except Exception as exc:
            logger.warning("llama-cpp load failed ({exc}); using stub", exc=exc)
            self._llm = None

    @property
    def loaded(self) -> bool:
        """True if a real LLM backend is loaded."""
        return self._llm is not None

    def summarize(self, text: str, max_tokens: int = 160) -> str:
        """Return a short summary of ``text``.

        Args:
            text: Document text to summarize.
            max_tokens: Soft upper bound on summary tokens.

        Returns:
            str: A concise, single-paragraph summary.
        """
        if self._llm is None:
            return self._stub_summarize(text)
        prompt = (
            "Summarize the following document in 2-4 sentences. "
            "Be factual and concise.\n\nDocument:\n"
            f"{text[:3000]}\n\nSummary:"
        )
        try:
            output = self._llm(
                prompt,
                max_tokens=max_tokens,
                temperature=0.2,
                stop=["\n\n", "Document:"],
            )
            return output["choices"][0]["text"].strip()
        except Exception as exc:
            logger.warning("LLM inference failed ({exc}); using stub", exc=exc)
            return self._stub_summarize(text)

    @staticmethod
    def _stub_summarize(text: str) -> str:
        """Deterministic extractive summary used when no LLM is available.

        The implementation picks the first two non-trivial sentences and
        trims to ~320 characters. It is good enough to exercise the rest of
        the pipeline in tests.
        """
        cleaned = re.sub(r"\s+", " ", text).strip()
        if not cleaned:
            return ""
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        picked = [s for s in sentences if len(s) > 20][:2] or sentences[:1]
        summary = " ".join(picked).strip()
        if len(summary) > 320:
            summary = summary[:317].rsplit(" ", 1)[0] + "..."
        return summary
