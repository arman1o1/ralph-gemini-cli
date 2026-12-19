"""Tests validating Gemini CLI extension manifest and command definitions."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from ralph_loop import __version__

tomllib: Any
if sys.version_info >= (3, 11):
    import tomllib as _tomllib

    tomllib = _tomllib
else:  # pragma: no cover - Python 3.10 fallback
    import tomli as _tomli  # type: ignore[import-not-found]

    tomllib = _tomli

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_extension_manifest_matches_package_version() -> None:
    """Verify gemini-extension.json is valid and synced with package __version__."""
    manifest_path = REPO_ROOT / "gemini-extension.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["name"] == "ralph-gemini-cli"
    assert manifest["version"] == __version__
    assert (REPO_ROOT / manifest["contextFileName"]).exists()


def test_all_extension_commands_are_valid_toml() -> None:
    """Verify all commands/*.toml files parse cleanly and define required keys."""
    commands_dir = REPO_ROOT / "commands"
    expected = {
        "ralph-cancel.toml",
        "ralph-history.toml",
        "ralph-iterate.toml",
        "ralph-loop.toml",
        "ralph-resume.toml",
        "ralph-status.toml",
    }
    actual = {p.name for p in commands_dir.glob("*.toml")}
    assert expected.issubset(actual)

    for toml_file in sorted(commands_dir.glob("*.toml")):
        data = tomllib.loads(toml_file.read_text(encoding="utf-8"))
        assert isinstance(data.get("description"), str) and data["description"].strip()
        assert isinstance(data.get("prompt"), str) and data["prompt"].strip()
        assert "$ARGUMENTS" not in data["prompt"]
