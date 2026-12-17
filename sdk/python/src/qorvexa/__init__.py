"""Qorvexa Python SDK: tracing, cost and token telemetry for LLM applications and AI agents.

The public API is specified in ``docs/SDK_API.md``; it is added module by module during Phase 1.
"""

import logging

from qorvexa.client import Client
from qorvexa.context import wrap_context
from qorvexa.errors import ConfigurationError
from qorvexa.providers.anthropic import instrument_anthropic
from qorvexa.providers.openai import instrument_openai
from qorvexa.records import SDK_VERSION
from qorvexa.span import Span
from qorvexa.stats import ClientStats

__version__: str = SDK_VERSION

# Library logging etiquette: emit nothing unless the application configures logging.
logging.getLogger("qorvexa").addHandler(logging.NullHandler())

__all__ = [
    "Client",
    "ClientStats",
    "ConfigurationError",
    "Span",
    "__version__",
    "instrument_anthropic",
    "instrument_openai",
    "wrap_context",
]
