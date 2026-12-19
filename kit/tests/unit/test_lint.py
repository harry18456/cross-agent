"""Review round 4, item 4: ruff is a locked dev dependency and finds nothing.

tests/e2e is not covered yet; it is linted separately.
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[2]
LINTED = ("src", "tests")


def test_ruff_is_a_locked_dev_dependency_for_python_311():
    project = tomllib.loads((KIT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["tool"]["ruff"]["target-version"] == "py311"
    names = [dep.split(">")[0].split("=")[0].split("<")[0].strip() for dep in project["dependency-groups"]["dev"]]
    assert "ruff" in names
    lock = tomllib.loads((KIT / "uv.lock").read_text(encoding="utf-8"))
    assert any(package["name"] == "ruff" for package in lock["package"])


def test_fixtures_are_linted_for_the_python_on_path():
    # The e2e tests start tests/fixtures/mcp_probe_server.py with `python` from PATH, not with
    # xa's Python, so ruff must not rewrite it for 3.11 (for example datetime.UTC).
    project = tomllib.loads((KIT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["tool"]["ruff"]["per-file-target-version"] == {"tests/fixtures/*.py": "py39"}
    probe = (KIT / "tests" / "fixtures" / "mcp_probe_server.py").read_text(encoding="utf-8")
    assert "datetime.UTC" not in probe


def test_ruff_finds_no_problems():
    pytest.importorskip("ruff", reason="ruff is in the dev dependency group")
    result = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--no-cache", *LINTED],
        cwd=KIT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
