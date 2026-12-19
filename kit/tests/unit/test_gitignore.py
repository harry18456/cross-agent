from __future__ import annotations

import os
import subprocess

import pytest

from xa import gitignore
from xa.fsutil import UnsafePathError, XaError
from xa.gitignore import IGNORED, MISSING, UNIGNORED
from xa.gitignore import git_check_ignore as real_git_check_ignore
from xa.gitignore import git_deciding_rule as real_git_deciding_rule
from xa.gitignore import git_repo_rules as real_git_repo_rules
from xa.gitignore import is_tracked as real_is_tracked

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
        # Batch 4: as in git, an excluded parent folder keeps everything in it excluded ...
        ([".claude/", "!.claude/skills"], ".claude/skills", True),
        # ... and a ! line for a parent folder does not undo a line for the path itself.
        ([".claude/skills", "!.claude/"], ".claude/skills", True),
        ([".claude/", "!.claude/", ".claude/skills/"], ".claude/skills", False),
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
    assert gitignore.repo_state(git_repo, ".claude/skills", folder=True) == expected


@pytest.mark.parametrize(("text", "expected"), [(".claude/skills/\n", MISSING), (".claude/\n", IGNORED)])
def test_a_folder_only_rule_without_git(project, text, expected):
    write(project / ".gitignore", text)
    assert gitignore.repo_state(project, ".claude/skills", folder=True) == expected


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


# --- batch 4, items A and B: only an explicit ! rule keeps a path in git ----------------------------

ALLOWLIST = "*\n!*/\n!*.md\n!.gitignore\n"
LINK = ".claude/skills"


def _git_ignores(git, repo, rel) -> bool:
    """What git itself says about repo/rel (as it is on disk now)."""
    result = subprocess.run([git, "-C", str(repo), "check-ignore", "-q", "--", rel], capture_output=True, check=False)
    assert result.returncode in (0, 1), result.stderr
    return result.returncode == 0


def _states(project, lines=None):
    return gitignore.repo_states(project, ["HANDOFF.md", LINK], {LINK}, lines)


@pytest.mark.parametrize(
    ("pattern", "source", "target", "expected"),
    [
        ("!HANDOFF.md", ".gitignore", "HANDOFF.md", True),
        ("!/HANDOFF.md", ".gitignore", "HANDOFF.md", True),
        ("!.claude/skills/", ".gitignore", LINK, True),
        ("!/.claude/skills", ".gitignore", LINK, True),
        ("!skills", ".claude/.gitignore", LINK, True),  # relative to the folder of its .gitignore
        ("!skills/", ".gitignore", LINK, True),  # no "/" inside: compared with the file name
        ("!HANDOFF.md", ".gitignore", "app/HANDOFF.md", True),
        ("!app/HANDOFF.md", ".gitignore", "app/HANDOFF.md", True),
        ("!*/", ".gitignore", LINK, False),
        ("!*.md", ".gitignore", "HANDOFF.md", False),
        ("!HANDOFF.m?", ".gitignore", "HANDOFF.md", False),
        ("![H]ANDOFF.md", ".gitignore", "HANDOFF.md", False),
        ("!**/HANDOFF.md", ".gitignore", "HANDOFF.md", False),
        ("!.claude/", ".gitignore", LINK, False),  # a parent folder
        ("!.claude", ".gitignore", LINK, False),
        ("!handoff.md", ".gitignore", "HANDOFF.md", False),  # a different spelling
        ("!", ".gitignore", "HANDOFF.md", False),
        ("HANDOFF.md", ".gitignore", "HANDOFF.md", False),  # not a ! rule
    ],
)
def test_explicit_unignore_rule(pattern, source, target, expected):
    assert gitignore.is_explicit(pattern, source, target) is expected


BROAD_BANG_RULES = [
    pytest.param(ALLOWLIST, id="allowlist !*/ and !*.md"),
    pytest.param(".*\n!.claude/\n!.gitignore\n", id="!.claude/"),
    pytest.param(".claude/\n!.claude/\nHANDOFF*\n!*.md\n", id="!.claude/ and !*.md after rules"),
]


@pytest.mark.parametrize("text", BROAD_BANG_RULES)
def test_a_broad_bang_rule_counts_as_a_missing_line_with_git(git_repo, text):
    write(git_repo / ".gitignore", text)
    states = _states(git_repo)
    assert {rel: state.state for rel, state in states.items()} == {"HANDOFF.md": MISSING, LINK: MISSING}


@pytest.mark.parametrize("text", BROAD_BANG_RULES)
def test_a_broad_bang_rule_counts_as_a_missing_line_without_git(project, text):
    write(project / ".gitignore", text)
    assert {rel: state.state for rel, state in _states(project).items()} == {"HANDOFF.md": MISSING, LINK: MISSING}


def test_the_lines_xa_adds_after_broad_bang_rules_win_in_git(git, git_repo):
    write(git_repo / ".gitignore", ALLOWLIST + "/HANDOFF.md\n.claude/skills\n")
    write(git_repo / "HANDOFF.md", "x\n")
    (git_repo / ".agents" / "skills" / "demo").mkdir(parents=True)
    make_link(git_repo / LINK, git_repo / ".agents" / "skills")
    assert {rel: state.state for rel, state in _states(git_repo).items()} == {"HANDOFF.md": IGNORED, LINK: IGNORED}
    assert _git_ignores(git, git_repo, "HANDOFF.md") and _git_ignores(git, git_repo, LINK)


EXPLICIT_BANG_RULES = [
    ("HANDOFF.md\n!/HANDOFF.md\n", "HANDOFF.md", 2, "!/HANDOFF.md", "/HANDOFF.md"),
    ("/HANDOFF.md\n!HANDOFF.md\n", "HANDOFF.md", 2, "!HANDOFF.md", "/HANDOFF.md"),
    ("# keep\n.claude/skills\n!.claude/skills/\n", LINK, 3, "!.claude/skills/", ".claude/skills"),
]


@pytest.mark.parametrize(("text", "rel", "line", "pattern", "entry"), EXPLICIT_BANG_RULES)
def test_an_explicit_bang_rule_is_reported_with_its_place_with_git(git_repo, text, rel, line, pattern, entry):
    write(git_repo / ".gitignore", text)
    state = _states(git_repo)[rel]
    assert state == gitignore.RepoState(UNIGNORED, gitignore.BangRule(".gitignore", line, pattern, entry))


@pytest.mark.parametrize(("text", "rel", "line", "pattern", "entry"), EXPLICIT_BANG_RULES)
def test_an_explicit_bang_rule_is_reported_with_its_place_without_git(project, text, rel, line, pattern, entry):
    write(project / ".gitignore", text)
    state = _states(project)[rel]
    assert state == gitignore.RepoState(UNIGNORED, gitignore.BangRule(".gitignore", line, pattern, entry))


def test_a_bang_rule_for_the_folder_view_of_the_link_counts(git_repo):
    # git on Windows takes the junction for a folder, so !.claude/skills/ un-ignores it there.
    write(git_repo / ".gitignore", ".claude/*\n!.claude/skills/\n")
    assert _states(git_repo)[LINK].state == UNIGNORED
    assert gitignore.repo_state(git_repo, LINK) == IGNORED  # as a file only, .claude/* decides


# Item B: what git reports changes once the junction exists; xa's answer must not.
B_TEXT = "/HANDOFF.md\n.claude/*\n!.claude/settings.json\n.claude/skills/\n"


@pytest.mark.parametrize(("text", "expected"), [(B_TEXT, IGNORED), (ALLOWLIST, MISSING), (".claude/skills/\n", MISSING)])
def test_repo_state_does_not_depend_on_whether_the_link_exists(git_repo, text, expected):
    write(git_repo / ".gitignore", text)
    before = _states(git_repo)[LINK]
    (git_repo / ".agents" / "skills" / "demo").mkdir(parents=True)
    make_link(git_repo / LINK, git_repo / ".agents" / "skills")
    after = _states(git_repo)[LINK]
    assert before.state == after.state == expected


def test_repo_state_in_a_subfolder_of_the_repository(git, tmp_path):
    top = tmp_path / "mono"
    project = top / "app"
    project.mkdir(parents=True)
    subprocess.run([git, "-C", str(top), "init", "-q"], check=True, capture_output=True)
    write(top / ".gitignore", "/app/HANDOFF.md\n!/app/HANDOFF.md\n")
    write(project / ".gitignore", ".claude/skills\n")
    write(project / ".claude" / ".gitignore", "!skills/\n")
    states = _states(project)
    assert states["HANDOFF.md"] == gitignore.RepoState(
        UNIGNORED, gitignore.BangRule("../.gitignore", 2, "!/app/HANDOFF.md", "app/HANDOFF.md")
    )
    assert states[LINK] == gitignore.RepoState(UNIGNORED, gitignore.BangRule(".claude/.gitignore", 1, "!skills/", "/skills"))


def test_a_broad_bang_rule_in_a_deeper_gitignore_is_reported_not_fixed(git, git_repo):
    # A line added to the project's .gitignore cannot win over .claude/.gitignore: deeper files decide first.
    write(git_repo / ".gitignore", ".claude/skills\n")
    write(git_repo / ".claude" / ".gitignore", "!*\n")
    state = _states(git_repo)[LINK]
    assert state == gitignore.RepoState(UNIGNORED, gitignore.BangRule(".claude/.gitignore", 1, "!*", "/skills"))
    (git_repo / ".agents" / "skills").mkdir(parents=True)
    make_link(git_repo / LINK, git_repo / ".agents" / "skills")
    assert not _git_ignores(git, git_repo, LINK)  # control: git agrees the root line does not help


def test_repo_states_never_count_personal_excludes_or_templates(git, git_repo, tmp_path, monkeypatch):
    write(git_repo / ".git" / "info" / "exclude", "/HANDOFF.md\n.claude/\n")
    excludes = write(tmp_path / "global-ignore", "HANDOFF.md\n")
    template = write(tmp_path / "template" / "info" / "exclude", ".claude/\nHANDOFF.md\n").parent.parent
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(write(tmp_path / "gc", f"[core]\n\texcludesFile = {excludes.as_posix()}\n")))
    monkeypatch.setenv("GIT_TEMPLATE_DIR", str(template))
    monkeypatch.setenv("GIT_DIR", str(git_repo / ".git"))  # must not lead the scratch repository astray
    assert {rel: state.state for rel, state in _states(git_repo).items()} == {"HANDOFF.md": MISSING, LINK: MISSING}


def test_repo_states_skip_a_gitignore_that_resolves_outside_the_repository(git_repo, tmp_path):
    outside = write(tmp_path / "outside" / ".gitignore", "skills\n")
    write(git_repo / ".gitignore", "HANDOFF.md\n")
    make_link(git_repo / ".claude", outside.parent)
    states = _states(git_repo)
    assert states["HANDOFF.md"].state == IGNORED
    assert states[LINK].state == MISSING  # .claude/.gitignore leads outside: it never counts


@pytest.mark.parametrize(
    "outcome",
    [
        "no git",
        "not a repository",
        "prefix not utf-8",
        "init fails",
        "check fails",
        "no scratch folder",
        "timeout",
        "bad output",
    ],
)
def test_repo_states_fall_back_when_git_cannot_answer(project, monkeypatch, outcome):
    monkeypatch.setattr(gitignore, "git_repo_rules", real_git_repo_rules)
    monkeypatch.setattr(gitignore, "find_git", lambda: None if outcome == "no git" else "git-for-test")
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if outcome == "timeout":
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        if "rev-parse" in args:
            prefix = b"\xff\n" if outcome == "prefix not utf-8" else b"\n"
            return subprocess.CompletedProcess(args, 128 if outcome == "not a repository" else 0, stdout=prefix)
        if "init" in args:
            return subprocess.CompletedProcess(args, 1 if outcome == "init fails" else 0, stdout=b"")
        if outcome == "check fails":
            return subprocess.CompletedProcess(args, 128, stdout=b"")
        return subprocess.CompletedProcess(args, 0, stdout=b"n/.gitignore\x00one\x00x\x00n/HANDOFF.md\x00")

    def no_folder(*args, **kwargs):
        raise PermissionError("no temporary folder today")

    if outcome == "no scratch folder":
        monkeypatch.setattr(gitignore.tempfile, "TemporaryDirectory", no_folder)
    monkeypatch.setattr(gitignore.subprocess, "run", run)
    write(project / ".gitignore", "!/HANDOFF.md\n.claude/\n")
    assert {rel: state.state for rel, state in _states(project).items()} == {"HANDOFF.md": UNIGNORED, LINK: IGNORED}
    assert outcome == "no git" or calls


def test_a_rule_in_a_deeper_gitignore_never_names_a_path_outside_its_folder():
    assert gitignore.is_explicit("!HANDOFF.md", "sub/.gitignore", "sub/HANDOFF.md")
    assert not gitignore.is_explicit("!HANDOFF.md", "sub/.gitignore", "other/HANDOFF.md")


def test_is_tracked_is_false_without_git(project, monkeypatch):
    monkeypatch.setattr(gitignore, "is_tracked", real_is_tracked)
    monkeypatch.setattr(gitignore, "find_git", lambda: None)
    assert gitignore.is_tracked(project, "HANDOFF.md") is False


def test_scratch_queries_keep_the_safety_settings(project, monkeypatch):
    monkeypatch.setattr(gitignore, "git_repo_rules", real_git_repo_rules)
    monkeypatch.setattr(gitignore, "find_git", lambda: "/opt/git/bin/git")
    seen = []

    def run(args, **kwargs):
        seen.append((args, kwargs))
        if "rev-parse" in args:
            return subprocess.CompletedProcess(args, 0, stdout=b"\n")
        if "check-ignore" in args:
            return subprocess.CompletedProcess(args, 1, stdout=b"")
        return subprocess.CompletedProcess(args, 0, stdout=b"")

    monkeypatch.setattr(gitignore.subprocess, "run", run)
    assert gitignore.repo_state(project, "HANDOFF.md") == MISSING
    assert [args[: len(gitignore.GIT_SAFETY) + 1] for args, _ in seen] == [
        ["/opt/git/bin/git", *gitignore.GIT_SAFETY]
    ] * 3
    assert seen[0][0][-4:] == ["-C", str(project), "rev-parse", "--show-prefix"]
    assert "--template=" in seen[1][0]
    assert ["-c", "core.excludesFile="] == seen[2][0][seen[2][0].index("check-ignore") - 2 : seen[2][0].index("check-ignore")]
    for _, kwargs in seen:
        assert not kwargs.get("shell") and kwargs["timeout"] > 0
    for _, kwargs in seen[1:]:
        assert "GIT_DIR" not in kwargs["env"]
