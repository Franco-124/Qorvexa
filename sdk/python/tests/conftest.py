"""Shared fixtures for the SDK test suite."""

import os

import pytest


@pytest.fixture(autouse=True)
def _isolate_qorvexa_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove ambient QORVEXA_* variables so tests never depend on the developer's shell."""
    for name in list(os.environ):
        if name.startswith("QORVEXA_"):
            monkeypatch.delenv(name)
