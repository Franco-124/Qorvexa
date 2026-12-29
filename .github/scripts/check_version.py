"""Check that every component has the same version, and that it is the one of the release tag.

Usage: check_version.py [tag]
"""

import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[2]


def component_versions() -> dict[str, str]:
    versions = {
        path: tomllib.loads((ROOT / path).read_text())["project"]["version"]
        for path in ("sdk/python/pyproject.toml", "backend/pyproject.toml")
    }
    package = json.loads((ROOT / "frontend/package.json").read_text())
    # npm writes 0.1.0-rc.1 where Python writes 0.1.0rc1.
    versions["frontend/package.json"] = re.sub(r"-(a|b|rc)\.", r"\1", package["version"])
    return versions


def main() -> None:
    tag = sys.argv[1] if len(sys.argv) > 1 else ""
    versions = component_versions()
    expected = tag.removeprefix("v") if tag else versions["sdk/python/pyproject.toml"]
    wrong = [f"{path} has {found}" for path, found in versions.items() if found != expected]
    if wrong:
        sys.exit(f"Expected version {expected}, but {', '.join(wrong)}")
    print(f"Version {expected}")


if __name__ == "__main__":
    main()
