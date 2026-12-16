"""Smoke tests for the package skeleton."""

from importlib.metadata import version

import qorvexa


def test_package_exposes_installed_version() -> None:
    assert qorvexa.__version__ == version("qorvexa")


def test_package_ships_type_information() -> None:
    from importlib.resources import files

    assert files("qorvexa").joinpath("py.typed").is_file()
