from __future__ import annotations

import os
import subprocess

import pytest

from xa import gitignore
from xa.fsutil import UnsafePathError, XaError
from xa.gitignore import git_check_ignore as real_git_check_ignore

from .helpers import write


def test_read_lines_missing_file_is_none(project):
    assert gitignore.read_lines(project) is None


def test_read_lines_strips_and_keeps_order(project):
    write(project / ".gitignore", "\ufeffa\r\n  /b  \n\nc")
    assert gitignore.read_lines(project) == ["a", "/b", "", "c"]


def test_read_lines_refuses_non_utf8(project):
    write(project / ".gitignore", b"\xff\xfe x")
    with pytest.raises(XaError, match="UTF-8"):
        gitignore.read_lines(project)


def test_read_lines_refuses_a_folder(project):
    (project / ".gitignore").mkdir()
    with pytest.raises(XaError, match="not a regular file"):
        gitignore.read_lines(project)


def test_read_lines_checks_the_real_location(project, tmp_path, monkeypatch):
    import os

    real = os.path.realpath
    monkeypatch.setattr(
        os.path, "realpath", lambda p, *a, **k: str(tmp_path / "x") if str(p).endswith(".gitignore") else real(p, *a, **k)
    )
    write(project / ".gitignore", "a\n")
    with pytest.raises(UnsafePathError, match="refusing to read"):
        gitignore.read_lines(project)


def test_has_entry_accepts_a_leading_slash_either_way():
    assert gitignore.has_entry(["HANDOFF.md"], "/HANDOFF.md")
    assert gitignore.has_entry(["/HANDOFF.md"], "/HANDOFF.md")
    assert gitignore.has_entry(["/.claude/skills"], ".claude/skills")
    assert not gitignore.has_entry(["docs/HANDOFF.md"], "/HANDOFF.md")
    assert not gitignore.has_entry([".claude/skills/"], ".claude/skills")


# --- the simple reading (no git, or not a git repository) ---------------------------


@pytest.mark.parametrize(
    ("lines", "rel", "expected"),
    [
        ([".codex/config.toml"], ".codex/config.toml", True),
        (["/.codex/config.toml"], ".codex/config.toml", True),
        ([".codex"], ".codex/config.toml", True),
        ([".codex/"], ".codex/config.toml", True),  # round 3: a parent folder line counts
        (["/.codex/"], ".codex/config.toml", True),
        ([".claude/"], ".claude/skills", True),
        ([".codex/config.toml/"], ".codex/config.toml", False),
        ([".claude/skills/"], ".claude/skills", False),  # a folder-only line for the path itself
        (["config.toml"], ".codex/config.toml", False),
        (["!.codex"], ".codex/config.toml", False),
        (["# .codex"], ".codex/config.toml", False),
        (["/.mcp*.json"], ".mcp.json", False),  # globs are not read here
        ([".mcp.json", "!.mcp.json"], ".mcp.json", False),  # round 3: a later ! line wins
        ([".mcp.json", "!/.mcp.json"], ".mcp.json", False),
        ([".claude/", "!.claude/skills"], ".claude/skills", False),
        ([".claude/skills", "!.claude/"], ".claude/skills", False),  # ! on a parent folder
        (["!.mcp.json", ".mcp.json"], ".mcp.json", True),  # ... but only when it comes later
        ([".mcp.json", "!other.json"], ".mcp.json", True),
    ],
)
def test_simple_reading(lines, rel, expected):
    assert gitignore.simple_ignored(lines, rel) is expected


def test_without_git_xa_reads_gitignore_itself(project, monkeypatch):
    monkeypatch.setattr(gitignore, "git_check_ignore", real_git_check_ignore)
    monkeypatch.setattr(gitignore, "find_git", lambda: None)
    write(project / ".gitignore", ".claude/\n/.mcp.json\n")
    assert gitignore.is_ignored(project, ".claude/skills") is True
    assert gitignore.is_ignored(project, ".mcp.json") is True
    assert gitignore.is_ignored(project, ".codex/config.toml") is False


def test_without_a_gitignore_nothing_is_ignored(project):
    assert gitignore.is_ignored(project, ".mcp.json") is False


def test_given_lines_are_used_instead_of_reading_the_file(project):
    assert gitignore.is_ignored(project, ".mcp.json", lines=[".mcp.json"]) is True


# --- git check-ignore ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "rel", "expected"),
    [
        ("/.mcp*.json\n", ".mcp.json", True),  # glob
        ("*.toml\n!.codex/config.toml\n", ".codex/config.toml", False),  # ! rule
        (".codex/\n!.codex/config.toml\n", ".codex/config.toml", True),  # a parent folder stays excluded
        (".claude/\n", ".claude/skills", True),  # a parent folder, before it exists
        ("HANDOFF*\n", "HANDOFF.md", True),
        ("", ".mcp.json", False),
    ],
)
def test_git_answers_in_a_repository(git_repo, text, rel, expected):
    write(git_repo / ".gitignore", text)
    assert gitignore.is_ignored(git_repo, rel) is expected


def test_git_reads_info_exclude(git_repo):
    write(git_repo / ".git" / "info" / "exclude", ".agents/\n")
    assert gitignore.is_ignored(git_repo, ".agents/mcp_config.json") is True


def test_git_counts_a_tracked_file_as_not_ignored(git, git_repo):
    write(git_repo / ".gitignore", "*.toml\n")
    write(git_repo / ".codex" / "config.toml", "x = 1\n")
    subprocess.run([git, "-C", str(git_repo), "add", "-f", ".codex/config.toml"], check=True, capture_output=True)
    assert gitignore.is_ignored(git_repo, ".codex/config.toml") is False


def test_outside_a_repository_git_cannot_answer_and_xa_reads_gitignore(git, project):
    write(project / ".gitignore", ".mcp.json\n")
    assert gitignore.git_check_ignore(project, ".mcp.json") is None
    assert gitignore.is_ignored(project, ".mcp.json") is True


def test_git_runs_without_a_shell_with_fsmonitor_off_and_a_timeout(project, monkeypatch):
    seen = {}
    monkeypatch.setattr(gitignore, "find_git", lambda: "/opt/git/bin/git")

    def run(args, **kwargs):
        seen.update(args=args, kwargs=kwargs)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(gitignore.subprocess, "run", run)
    assert real_git_check_ignore(project, ".mcp.json") is True
    assert seen["args"] == [
        "/opt/git/bin/git",
        "-c",
        "core.fsmonitor=false",
        "-C",
        str(project),
        "check-ignore",
        "-q",
        "--",
        ".mcp.json",
    ]
    assert not seen["kwargs"].get("shell")
    assert seen["kwargs"]["timeout"] > 0


@pytest.mark.parametrize("outcome", [1, 128, "timeout", "missing"])
def test_git_answers_only_with_exit_0_or_1(project, monkeypatch, outcome):
    monkeypatch.setattr(gitignore, "find_git", lambda: "git-for-test")

    def run(args, **kwargs):
        if outcome == "timeout":
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        if outcome == "missing":
            raise FileNotFoundError(2, "No such file")
        return subprocess.CompletedProcess(args, outcome)

    monkeypatch.setattr(gitignore.subprocess, "run", run)
    assert real_git_check_ignore(project, ".mcp.json") is (False if outcome == 1 else None)


def test_no_git_on_path_means_git_cannot_answer(project, monkeypatch):
    monkeypatch.setattr(gitignore, "find_git", lambda: None)
    assert real_git_check_ignore(project, ".mcp.json") is None


def test_find_git_never_takes_git_from_the_current_folder(tmp_path, monkeypatch):
    # Windows looks in the current folder first: a cloned repo could ship its own git.exe.
    fake = write(tmp_path / ("git.exe" if os.name == "nt" else "git"), "")
    os.chmod(fake, 0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", os.pathsep.join([".", "", "bin"]))
    assert gitignore.find_git() is None
    monkeypatch.setenv("PATH", str(tmp_path))
    assert gitignore.find_git() == str(fake)
