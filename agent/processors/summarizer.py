"""High-level summarization interface used by the API layer."""

from __future__ import annotations

from agent.core.llm_client import LocalLLMClient


def summarize(text: str, max_tokens: int = 160) -> str:
    """Summarize ``text`` using the shared local LLM client.

    Args:
        text: Document text to summarize.
        max_tokens: Soft upper bound on summary tokens.

    Returns:
        str: Concise summary of the input.
    """
    client = LocalLLMClient.instance()
    return client.summarize(text, max_tokens=max_tokens)
