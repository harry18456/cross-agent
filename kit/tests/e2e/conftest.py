"""End-to-end tests against the real agent CLIs (claude, codex, agy).

They are skipped unless XA_E2E=1, cost real model calls, and take tens of
minutes. Run from the repo root, for example:

    XA_E2E=1 XA_E2E_LOG_DIR=<dir> uv run --no-project --with pytest \
        python -m pytest kit/tests/e2e -m e2e -v -s

Optional environment variables:
    XA_E2E_LOG_DIR       where raw output, calls.jsonl and snapshots go
    XA_E2E_KEEP=1        keep sandboxes instead of deleting them
    XA_E2E_PYTHON        a Python that has pytest, for the sandboxes (default: a fresh uv venv); E7 installs xa in it
    XA_E2E_CLAUDE_MODEL  default "sonnet"; XA_E2E_CODEX_MODEL and XA_E2E_AGY_MODEL default to the CLI's own default

Each `claude -p` run leaves a folder named like *xa-e2e-* under
~/.claude/projects/. The tests do not delete it; remove those folders by hand.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import harness

collect_ignore = ["fixtures", "hidden"]


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "e2e: drives real agent CLIs; runs only when XA_E2E=1")


@pytest.fixture(scope="session")
def sandbox_python() -> Path:
    """A Python with pytest that the agents find first on PATH inside the sandboxes."""
    configured = os.environ.get("XA_E2E_PYTHON")
    if configured:
        yield Path(configured)
        return
    venv = harness.shared_temp_dir(f"{harness.SANDBOX_PREFIX}venv-")  # Codex runs it as another account
    subprocess.run(["uv", "venv", "--quiet", "--allow-existing", "--python", "3.13", str(venv)], check=True)
    python = venv / "Scripts" / "python.exe"
    subprocess.run(["uv", "pip", "install", "--quiet", "--python", str(python), "pytest"], check=True)
    yield python
    shutil.rmtree(venv, ignore_errors=True)


@pytest.fixture(scope="session")
def sandbox_path(sandbox_python: Path) -> list[Path]:
    """Directories to put in front of PATH for every agent call."""
    return [sandbox_python.parent]


@pytest.fixture(scope="session", autouse=True)
def _record_versions() -> None:
    if os.environ.get("XA_E2E") == "1":
        harness.record({
            "event": "session_start",
            "versions": {t: harness.tool_version(t) for t in ("claude", "codex", "agy", "git")},
            "python": sys.version.split()[0],
        })
