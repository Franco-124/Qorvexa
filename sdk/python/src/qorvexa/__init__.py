"""Qorvexa Python SDK: tracing, cost and token telemetry for LLM applications and AI agents.

The public API is specified in ``docs/SDK_API.md``; it is added module by module during Phase 1.
"""

import logging
from importlib.metadata import version as _version

from qorvexa.client import Client
from qorvexa.context import wrap_context
from qorvexa.errors import ConfigurationError
from qorvexa.span import Span

__version__: str = _version("qorvexa")

# Library logging etiquette: emit nothing unless the application configures logging.
logging.getLogger("qorvexa").addHandler(logging.NullHandler())

__all__ = ["Client", "ConfigurationError", "Span", "__version__", "wrap_context"]
