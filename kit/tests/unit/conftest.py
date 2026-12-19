from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from xa import cli, gitignore

# Variables that change where the real tools keep their files. A value from the
# developer's own environment must never leak into a test.
TOOL_ENV = ("CODEX_HOME", "COPILOT_HOME", "CLAUDE_CONFIG_DIR")
# Variables that point git at another repository or configuration.
GIT_ENV = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_COMMON_DIR",
    "GIT_CONFIG",
    "GIT_CONFIG_SYSTEM",
    "GIT_CONFIG_PARAMETERS",
    "GIT_CONFIG_COUNT",
)
REAL_GIT_CHECK_IGNORE = gitignore.git_check_ignore
REAL_GIT_DECIDING_RULE = gitignore.git_deciding_rule
REAL_GIT_REPO_RULES = gitignore.git_repo_rules
REAL_IS_TRACKED = gitignore.is_tracked


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch) -> Path:
    """Point every notion of "home" at a temp dir so no test touches the real one."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("XA_HOME", str(home))
    for name in TOOL_ENV + GIT_ENV:
        monkeypatch.delenv(name, raising=False)
    # git must never find a repository above the test's temp folder, nor read
    # the developer's config or excludes (the paths below do not exist).
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "no-global-gitconfig"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "no-xdg-config"))
    # By default xa reads .gitignore itself (the fallback); tests that need git
    # itself use the `git` fixture.
    monkeypatch.setattr(gitignore, "git_check_ignore", lambda project, rel: None)
    monkeypatch.setattr(gitignore, "git_deciding_rule", lambda project, rel: (False, None))
    monkeypatch.setattr(gitignore, "git_repo_rules", lambda project, rels, folders: None)
    monkeypatch.setattr(gitignore, "is_tracked", lambda project, rel: False)
    return home


@pytest.fixture
def home(isolated_home) -> Path:
    return isolated_home


@pytest.fixture
def project(tmp_path) -> Path:
    path = tmp_path / "work" / "proj"
    path.mkdir(parents=True)
    return path


@dataclass
class SplitHomes:
    user: Path  # what Path.home() returns
    home: Path  # what xa uses (--home / XA_HOME)
    project: Path  # a project folder under Path.home()


@pytest.fixture
def split_homes(tmp_path, monkeypatch, isolated_home) -> SplitHomes:
    """Path.home() and --home are different folders; the project lives under Path.home()."""
    user = tmp_path / "user-home"
    project = user / "code" / "proj"
    project.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    assert Path.home() == user
    return SplitHomes(user=user, home=isolated_home, project=project)


@pytest.fixture
def run_xa(capsys):
    """Run the CLI in-process and return (exit_code, stdout, stderr)."""

    def run(*args) -> tuple[int, str, str]:
        code = cli.main([str(a) for a in args])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run


@pytest.fixture
def git(monkeypatch) -> str:
    """Let xa ask the real git (check-ignore, ls-files). Skips when git is not on PATH."""
    path = gitignore.find_git()
    if path is None:
        pytest.skip("git is not on PATH")
    monkeypatch.setattr(gitignore, "git_check_ignore", REAL_GIT_CHECK_IGNORE)
    monkeypatch.setattr(gitignore, "git_deciding_rule", REAL_GIT_DECIDING_RULE)
    monkeypatch.setattr(gitignore, "git_repo_rules", REAL_GIT_REPO_RULES)
    monkeypatch.setattr(gitignore, "is_tracked", REAL_IS_TRACKED)
    return path


@pytest.fixture
def git_repo(git, project) -> Path:
    """The project folder as a fresh git repository."""
    subprocess.run([git, "-C", str(project), "init", "-q"], check=True, capture_output=True)
    return project
