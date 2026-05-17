"""
Observability — Langfuse Wrapper
=================================
Traces every control test to Langfuse (if configured). Falls back to a no-op
implementation if Langfuse env vars are absent, so the system works perfectly
in offline / portable contexts.
"""
import os
from typing import Optional

from loguru import logger


class _NoOpTrace:
    """Drop-in replacement when Langfuse isn't configured."""

    def __init__(self, *args, **kwargs):
        pass

    def span(self, *args, **kwargs):
        return _NoOpTrace()

    def event(self, *args, **kwargs):
        return _NoOpTrace()

    def update(self, *args, **kwargs):
        pass

    def end(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args, **kwargs):
        pass


class _NoOpClient:
    def trace(self, *args, **kwargs):
        return _NoOpTrace()

    def flush(self):
        pass


def get_langfuse_client():
    """Return either a real Langfuse client or a no-op."""
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    host = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    if not public_key or not secret_key or public_key.startswith("pk-lf-your"):
        logger.info("Langfuse not configured — observability disabled (no-op mode)")
        return _NoOpClient()

    try:
        from langfuse import Langfuse
        client = Langfuse(public_key=public_key, secret_key=secret_key, host=host)
        logger.info(f"Langfuse initialized: host={host}")
        return client
    except Exception as e:
        logger.warning(f"Langfuse init failed ({e}) — falling back to no-op")
        return _NoOpClient()
