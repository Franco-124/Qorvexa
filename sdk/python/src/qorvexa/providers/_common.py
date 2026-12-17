"""Building blocks shared by provider adapters: guarded span calls and result readers.

Everything here follows the SDK rule that telemetry never breaks the application: failures in
Qorvexa code are logged on the ``qorvexa`` logger, while the provider's own results and
exceptions reach the caller unchanged.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from qorvexa.span import Span, Usage

logger = logging.getLogger("qorvexa")

Observer = Callable[[Span, Any], None]

INSTRUMENTED_MARKER = "__qorvexa_instrumented__"
UNKNOWN_MODEL = "unknown"


def supported_version(version: str, minimum: tuple[int, int], below_major: int) -> bool:
    """Whether ``version`` (``"X.Y.Z..."``) is in ``[minimum, below_major.0)``."""
    match = re.match(r"(\d+)\.(\d+)", version)
    if match is None:
        return False
    major_minor = (int(match.group(1)), int(match.group(2)))
    return minimum <= major_minor < (below_major, 0)


def requested_model(kwargs: dict[str, Any]) -> str:
    """The model the caller asked for, used until the provider reports the one it served."""
    model = kwargs.get("model")
    return model if isinstance(model, str) and model else UNKNOWN_MODEL


def observe_safely(observer: Observer, span: Span, item: object) -> None:
    """Run ``observer`` on a provider result; log and continue if it fails."""
    try:
        observer(span, item)
    except Exception:  # telemetry must never break the application
        logger.warning("Qorvexa could not read a provider response; usage stays unknown")


def record_llm(span: Span, provider: str, model: object, usage: Usage | None) -> None:
    """Set the reported model (when present) and normalized usage (when reported)."""
    if isinstance(model, str) and model:
        span.set_llm(provider, model)
    if usage is not None:
        span.set_usage(**asdict(usage))
