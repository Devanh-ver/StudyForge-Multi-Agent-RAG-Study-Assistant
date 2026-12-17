"""Compatibility helpers for restricted Windows Python installations.

LangChain imports ``xxhash`` through LangSmith even when tracing is disabled.
Some managed Windows devices block that optional native extension. StudyForge
does not use LangSmith tracing, so provide a stable stdlib hash facade only when
the extension cannot load. This keeps LangGraph importable; enabling LangSmith
sampling on this fallback is not intended.
"""
from __future__ import annotations

import hashlib
import logging
import sys
import types

log = logging.getLogger(__name__)

try:
    import xxhash as _xxhash  # noqa: F401
except (ImportError, OSError) as exc:
    class _Hash128:
        def __init__(self, value: bytes):
            self._digest = hashlib.blake2b(value, digest_size=16).digest()

        def digest(self) -> bytes:
            return self._digest

        def intdigest(self) -> int:
            return int.from_bytes(self._digest, "little")

    fallback = types.ModuleType("xxhash")
    fallback.xxh3_128 = lambda value=b"": _Hash128(value)
    sys.modules["xxhash"] = fallback
    log.warning("xxhash native module unavailable; LangSmith tracing hash fallback active: %s", exc)
