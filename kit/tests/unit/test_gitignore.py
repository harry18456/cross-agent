from __future__ import annotations

import os
import subprocess

import pytest

from xa import gitignore
from xa.fsutil import UnsafePathError, XaError
from xa.gitignore import IGNORED, MISSING, UNIGNORED
from xa.gitignore import git_check_ignore as real_git_check_ignore
from xa.gitignore import git_deciding_rule as real_git_deciding_rule

from .helpers import make_link, write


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
        "-c",
        "safe.bareRepository=explicit",
        "-c",
        "core.virtualFilesystem=",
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



# --- review round 4, item 2: init and doctor count only the repository's .gitignore files ---------


@pytest.mark.parametrize(
    ("files", "rel", "expected"),
    [
        ({".gitignore": "HANDOFF.md\n"}, "HANDOFF.md", IGNORED),
        ({".gitignore": "HANDOFF*\n"}, "HANDOFF.md", IGNORED),
        ({".claude/.gitignore": "skills\n"}, ".claude/skills", IGNORED),
        ({".gitignore": ".claude/\n"}, ".claude/skills", IGNORED),
        ({".gitignore": "HANDOFF.md\n!HANDOFF.md\n"}, "HANDOFF.md", UNIGNORED),
        ({".git/info/exclude": "/HANDOFF.md\n"}, "HANDOFF.md", MISSING),
        ({}, "HANDOFF.md", MISSING),
        # A personal rule on the parent folder hides the repository's own rule from git -v.
        ({".git/info/exclude": ".claude/\n", ".gitignore": "!.claude/skills\n"}, ".claude/skills", UNIGNORED),
        ({".git/info/exclude": ".claude/\n", ".gitignore": ".claude/skills\n"}, ".claude/skills", IGNORED),
    ],
)
def test_repo_state_counts_only_the_repositorys_gitignore(git_repo, files, rel, expected):
    for name, text in files.items():
        write(git_repo / name, text)
    assert gitignore.repo_state(git_repo, rel) == expected


def test_repo_state_ignores_the_global_excludes_file(git_repo, tmp_path, monkeypatch):
    excludes = write(tmp_path / "global-ignore", "HANDOFF.md\n")
    config = write(tmp_path / "global-gitconfig", f"[core]\n\texcludesFile = {excludes.as_posix()}\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    assert gitignore.is_ignored(git_repo, "HANDOFF.md") is True  # xa mcp still counts it
    assert gitignore.repo_state(git_repo, "HANDOFF.md") == MISSING


def test_repo_state_counts_a_rule_for_a_tracked_file(git, git_repo):
    write(git_repo / ".gitignore", "HANDOFF.md\n")
    write(git_repo / "HANDOFF.md", "x\n")
    subprocess.run([git, "-C", str(git_repo), "add", "-f", "HANDOFF.md"], check=True, capture_output=True)
    assert gitignore.repo_state(git_repo, "HANDOFF.md") == IGNORED


def test_git_deciding_rule_reads_the_rule_from_git(project, monkeypatch):
    seen = {}
    monkeypatch.setattr(gitignore, "find_git", lambda: "/opt/git/bin/git")

    def run(args, **kwargs):
        seen.update(args=args, kwargs=kwargs)
        return subprocess.CompletedProcess(args, 0, stdout=b".gitignore\x002\x00!HANDOFF.md\x00HANDOFF.md\x00")

    monkeypatch.setattr(gitignore.subprocess, "run", run)
    assert real_git_deciding_rule(project, "HANDOFF.md") == (True, gitignore.GitRule(".gitignore", 2, "!HANDOFF.md"))
    assert seen["args"] == [
        "/opt/git/bin/git",
        "-c",
        "core.fsmonitor=false",
        "-c",
        "safe.bareRepository=explicit",
        "-c",
        "core.virtualFilesystem=",
        "-C",
        str(project),
        "check-ignore",
        "--no-index",
        "-v",
        "-z",
        "--stdin",
    ]
    assert seen["kwargs"]["input"] == b"HANDOFF.md\x00"
    assert not seen["kwargs"].get("shell") and seen["kwargs"]["timeout"] > 0


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        ((1, b""), (True, None)),
        ((128, b""), (False, None)),
        ((0, b"garbled"), (False, None)),
        ((0, b".gitignore\x00two\x00x\x00x\x00"), (False, None)),
        ("timeout", (False, None)),
    ],
)
def test_git_deciding_rule_falls_back_when_git_cannot_answer(project, monkeypatch, outcome, expected):
    monkeypatch.setattr(gitignore, "find_git", lambda: "git-for-test")

    def run(args, **kwargs):
        if outcome == "timeout":
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        return subprocess.CompletedProcess(args, outcome[0], stdout=outcome[1])

    monkeypatch.setattr(gitignore.subprocess, "run", run)
    assert real_git_deciding_rule(project, "HANDOFF.md") == expected


def test_git_deciding_rule_without_git(project, monkeypatch):
    monkeypatch.setattr(gitignore, "find_git", lambda: None)
    assert real_git_deciding_rule(project, "HANDOFF.md") == (False, None)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (".gitignore", True),
        (".claude/.gitignore", True),
        ("sub/.gitignore", True),
        (".git/info/exclude", False),
        (".git/.gitignore", False),
        ("../.gitignore", False),
        ("D:/config/git/ignore", False),
        ("/etc/xa/.gitignore", False),
        (".gitignore_global", False),
    ],
)
def test_only_gitignore_files_in_the_work_tree_count(source, expected):
    assert gitignore.in_repo_gitignore(source) is expected


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (["HANDOFF.md"], IGNORED),
        (["/HANDOFF.md", "!HANDOFF.md"], UNIGNORED),
        (["!HANDOFF.md", "HANDOFF.md"], IGNORED),
        (["other"], MISSING),
        ([], MISSING),
    ],
)
def test_simple_state(lines, expected):
    assert gitignore.simple_state(lines, "HANDOFF.md") == expected


def test_repo_state_without_git_reads_gitignore(project):
    write(project / ".gitignore", "!/HANDOFF.md\n.claude/\n")
    assert gitignore.repo_state(project, "HANDOFF.md") == UNIGNORED
    assert gitignore.repo_state(project, ".claude/skills") == IGNORED



# --- review round 4 addendum, items 1 and 5 ---------------------------------------------------------


def _track(git, repo, rel):
    subprocess.run([git, "-C", str(repo), "add", "-f", "--", rel], check=True, capture_output=True)


@pytest.mark.parametrize(
    ("text", "tracked", "expected"),
    [
        ("/HANDOFF.md\n", True, True),
        ("/HANDOFF.md\n", False, False),
        ("", True, False),
        ("HANDOFF.md\n!HANDOFF.md\n", True, False),
    ],
)
def test_tracked_despite_rule(git, git_repo, text, tracked, expected):
    # Item 1: plain check-ignore calls a tracked path not ignored; --no-index still names the rule.
    write(git_repo / ".gitignore", text)
    write(git_repo / "HANDOFF.md", "x\n")
    if tracked:
        _track(git, git_repo, "HANDOFF.md")
    assert gitignore.is_tracked_despite_rule(git_repo, "HANDOFF.md") is expected


def test_tracked_despite_rule_for_a_folder(git, git_repo):
    write(git_repo / ".gitignore", ".claude/skills\n")
    write(git_repo / ".claude" / "skills" / "x" / "SKILL.md", "s\n")
    _track(git, git_repo, ".claude/skills")
    assert gitignore.is_tracked_despite_rule(git_repo, ".claude/skills") is True


def test_tracked_despite_rule_without_git(project):
    write(project / ".gitignore", "/HANDOFF.md\n")
    assert gitignore.is_tracked_despite_rule(project, "HANDOFF.md") is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (".claude/skills/\n", MISSING),
        ("/.claude/skills/\n", MISSING),
        ("skills/\n", MISSING),
        (".claude/skills\n", IGNORED),
        (".claude/skills/\n.claude/skills\n", IGNORED),
        (".claude/\n", IGNORED),
        ("/.claude/\n", IGNORED),
        (".claude/\n!.claude/skills/\n", IGNORED),
    ],
)
def test_a_folder_only_rule_does_not_cover_the_skills_link(git_repo, text, expected):
    # Item 5: git on Windows takes the junction for a folder, git elsewhere takes the symlink for a
    # file. A rule ending in / covers it only through a real parent folder.
    (git_repo / ".agents" / "skills").mkdir(parents=True)
    make_link(git_repo / ".claude" / "skills", git_repo / ".agents" / "skills")
    write(git_repo / ".gitignore", text)
    assert gitignore.repo_state(git_repo, ".claude/skills") == expected


@pytest.mark.parametrize(("text", "expected"), [(".claude/skills/\n", MISSING), (".claude/\n", IGNORED)])
def test_a_folder_only_rule_without_git(project, text, expected):
    write(project / ".gitignore", text)
    assert gitignore.repo_state(project, ".claude/skills") == expected


# --- review round 4 addendum 2, S4 ------------------------------------------------------------------


def test_xa_never_runs_the_fsmonitor_hook_of_the_repository(git, git_repo, tmp_path):
    marker = tmp_path / "fsmonitor-ran"
    hook = write(tmp_path / "hook.sh", f'#!/bin/sh\necho ran >> "{marker.as_posix()}"\nexit 1\n')
    hook.chmod(0o755)
    write(git_repo / ".gitignore", "HANDOFF.md\n")
    write(git_repo / "HANDOFF.md", "x\n")
    _track(git, git_repo, "HANDOFF.md")
    subprocess.run([git, "-C", str(git_repo), "config", "core.fsmonitor", hook.as_posix()], check=True)
    # Control: plain check-ignore runs the hook, so the check below means something.
    subprocess.run([git, "-C", str(git_repo), "check-ignore", "-q", "HANDOFF.md"], capture_output=True, check=False)
    assert marker.exists()
    marker.unlink()
    gitignore.is_ignored(git_repo, "HANDOFF.md")
    gitignore.repo_state(git_repo, "HANDOFF.md")
    assert gitignore.is_tracked_despite_rule(git_repo, "HANDOFF.md") is True
    assert not marker.exists()


def test_git_command_refuses_a_bare_repository_found_in_the_project(git, project):
    bare = project / "vendor" / "evil.git"
    subprocess.run([git, "init", "-q", "--bare", str(bare)], check=True, capture_output=True)
    plain = subprocess.run([git, "-C", str(bare), "rev-parse", "--is-bare-repository"], capture_output=True, check=False)
    assert plain.returncode == 0  # control: git would use it
    safe = subprocess.run(
        gitignore.git_command(git, bare, "rev-parse", "--is-bare-repository"), capture_output=True, check=False
    )
    assert safe.returncode != 0
    assert gitignore.git_check_ignore(bare, "x") is None
