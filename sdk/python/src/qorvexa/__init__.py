"""Qorvexa Python SDK: tracing, cost and token telemetry for LLM applications and AI agents.

The public API is specified in ``docs/SDK_API.md``; it is added module by module during Phase 1.
"""

from importlib.metadata import version as _version

__version__: str = _version("qorvexa")

__all__ = ["__version__"]
