"""
LLM Client — Groq Wrapper
==========================
Lightweight wrapper around the Groq SDK with structured logging.
Falls back to a dry-run mode if no API key is configured.
"""
import os
import json
from typing import Optional

from loguru import logger

try:
    from groq import Groq
    GROQ_AVAILABLE = True
except ImportError:
    GROQ_AVAILABLE = False


class LLMClient:
    """Thin wrapper around the Groq chat completions API."""

    def __init__(self, model: Optional[str] = None):
        self.model = model or os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
        self.dry_run = False

        api_key = os.getenv("GROQ_API_KEY")
        if not api_key or api_key.startswith("gsk_your") or not GROQ_AVAILABLE:
            logger.warning("LLMClient: no GROQ_API_KEY configured — running in dry-run mode")
            self._client = None
            self.dry_run = True
            return

        self._client = Groq(api_key=api_key)
        logger.info(f"LLMClient: backend=groq model={self.model}")

    def complete(
        self,
        messages: list[dict],
        tools: Optional[list[dict]] = None,
        tool_choice: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> dict:
        """
        Run a chat completion. Returns the parsed message dict.
        If tools are provided, the response may include tool_calls.
        """
        if self.dry_run:
            return self._dry_run_response(messages, tools)

        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            if tool_choice:
                kwargs["tool_choice"] = tool_choice

        resp = self._client.chat.completions.create(**kwargs)
        return resp.choices[0].message.model_dump()

    def _dry_run_response(self, messages: list[dict], tools: Optional[list[dict]]) -> dict:
        """Produce a plausible fake response for offline testing."""
        if tools:
            # Pick the first tool by default in dry-run
            tool = tools[0]
            return {
                "role": "assistant",
                "content": "Dry-run: no LLM configured.",
                "tool_calls": [{
                    "id": "dry-run-call-001",
                    "type": "function",
                    "function": {
                        "name": tool["function"]["name"],
                        "arguments": json.dumps({"reasoning": "Dry-run placeholder"}),
                    },
                }],
            }
        return {
            "role": "assistant",
            "content": "Dry-run: no LLM configured. Please set GROQ_API_KEY in .env",
        }
