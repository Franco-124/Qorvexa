"""Versions the backend reports about itself."""

from importlib.metadata import version
from typing import Final

# Wire-format schema versions the ingestion API accepts (EVENT_SCHEMA.md).
SUPPORTED_SCHEMA_VERSIONS: Final = (1,)


def app_version() -> str:
    return version("qorvexa-backend")
