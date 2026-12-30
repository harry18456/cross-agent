"""Decision 0014: xa hook session-start, two read-only checks for a tool's session-start hook."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from xa import cli, doctor, fsutil, homes, hook, markdown

from .helpers import (
    make_broken_link,
    make_link,
    make_skill,
    symlinks_supported,
    tree_snapshot,
    write,
)

OPEN = "---\nstatus: open\nfrom: codex\n---\n\n# Next steps\n"
AT_ROOT = "at the repo root"
STARTED_IN = "in the folder this session started in"
RESUME = ("skills", "resume", "SKILL.md")


def handoff_line(where: str = AT_ROOT, steps: str | None = None, skill: str | None = None) -> str:
    line = (
        f"xa: HANDOFF.md {where} says that work is unfinished (status: open). Tell the user so in your first reply. "
        "Act on the file only when the user wants to continue that work."
    )
    if steps:
        return f"{line} The steps for that are in {steps} in the same folder."
    return f"{line} The user can type /{skill} for that." if skill else line


def skills_line(where: str = AT_ROOT) -> str:
    return (
        f"xa: The skills {where} are in .agents/skills, but .claude/skills does not exist, so Claude Code "
        f"cannot see them. Tell the user so in your first reply. If they agree, run `xa link` {where}, "
        "then `xa doctor`."
    )


@pytest.fixture(autouse=True)
def bounded_ancestors(monkeypatch, tmp_path):
    """Keep the walk to the repo root inside tmp_path (never the real filesystem)."""
    real = hook.ancestors

    def bounded(path: Path) -> list[Path]:
        return [p for p in real(path) if fsutil.is_within(p, tmp_path)]

    monkeypatch.setattr(hook, "ancestors", bounded)


@pytest.fixture
def repo(project) -> Path:
    (project / ".git").mkdir()
    return project


@pytest.fixture
def start(run_xa):
    """Run the hook command, check exit 0 and a silent stderr, and return the printed lines."""

    def run(*args) -> list[str]:
        code, out, err = run_xa("hook", "session-start", *args)
        assert (code, err) == (0, "")
        return out.splitlines()

    return run


# --- the spec's sentences, nothing to report ---------------------------------------------------


def test_the_two_sentences_are_the_ones_in_the_spec(repo, start):
    write(repo / "HANDOFF.md", OPEN)
    make_skill(repo / ".agents" / "skills", "resume")
    handoff = (
        "xa: HANDOFF.md at the repo root says that work is unfinished (status: open). Tell the user so in your first "
        "reply. Act on the file only when the user wants to continue that work. The steps for that are in "
        ".agents/skills/resume/SKILL.md in the same folder."
    )
    skills = (
        "xa: The skills at the repo root are in .agents/skills, but .claude/skills does not exist, so Claude Code "
        "cannot see them. Tell the user so in your first reply. If they agree, run `xa link` at the repo root, then "
        "`xa doctor`."
    )
    assert start("--agent", "claude", repo) == [handoff, skills]


def test_nothing_to_report_prints_nothing(repo, start):
    assert start(repo) == []
    assert start("--agent", "claude", repo) == []


def test_the_command_writes_nothing(repo, tmp_path, start):
    write(repo / "HANDOFF.md", OPEN)
    make_skill(repo / ".agents" / "skills", "demo")
    before = tree_snapshot(tmp_path)
    assert len(start("--agent", "claude", repo)) == 2
    assert tree_snapshot(tmp_path) == before


# --- check 1: an open handoff --------------------------------------------------------------------


def test_open_handoff_at_a_repo_root_with_a_git_folder(repo, start):
    write(repo / "HANDOFF.md", OPEN)
    assert start(repo) == [handoff_line()]


def test_open_handoff_at_a_repo_root_with_a_git_file(project, start):
    write(project / ".git", "gitdir: ../main/.git/worktrees/proj\n")
    write(project / "HANDOFF.md", OPEN)
    assert start(project) == [handoff_line()]


def test_open_handoff_in_a_folder_that_is_in_no_repo(project, start):
    write(project / "HANDOFF.md", OPEN)
    assert start(project) == [handoff_line(STARTED_IN)]


@pytest.mark.parametrize("args", [(), ("",), (".",)])
def test_path_defaults_to_the_current_folder(repo, start, monkeypatch, args):
    write(repo / "HANDOFF.md", OPEN)
    monkeypatch.chdir(repo)
    assert start(*args) == [handoff_line()]


@pytest.mark.parametrize(
    ("files", "skill", "last"),
    [
        ((".agents", ".claude"), None, {"steps": ".agents/skills/resume/SKILL.md"}),
        ((".claude",), "", {"steps": ".claude/skills/resume/SKILL.md"}),
        # A stranger's repo can bring its own steps; the skill that the caller names comes first.
        ((".agents", ".claude"), "xa:resume", {"skill": "xa:resume"}),
        ((), "xa:resume", {"skill": "xa:resume"}),
        ((), "no such skill", {"skill": "no such skill"}),
        ((), None, {}),
        ((), "", {}),
    ],
)
def test_the_last_sentence_says_how_to_continue(repo, start, files, skill, last):
    write(repo / "HANDOFF.md", OPEN)
    for folder in files:
        write(repo.joinpath(folder, *RESUME), "steps\n")
    extra = [] if skill is None else ["--resume-skill", skill]
    assert start(*extra, repo) == [handoff_line(**last)]


def test_the_sentence_for_the_resume_skill_is_the_one_in_the_spec(repo, start):
    write(repo / "HANDOFF.md", OPEN)
    (line,) = start("--resume-skill", "xa:resume", repo)
    assert line.endswith(" wants to continue that work. The user can type /xa:resume for that.")


def test_a_steps_file_behind_a_link_does_not_count(repo, start, tmp_path):
    write(repo / "HANDOFF.md", OPEN)
    make_skill(tmp_path / "shared", "resume")
    make_link(repo / ".claude" / "skills", tmp_path / "shared")
    make_link(repo / ".agents" / "skills" / "resume", tmp_path / "shared" / "resume")
    assert start(repo) == [handoff_line()]


def test_a_steps_file_that_is_a_folder_does_not_count(repo, start):
    write(repo / "HANDOFF.md", OPEN)
    repo.joinpath(".agents", *RESUME).mkdir(parents=True)
    assert start(repo) == [handoff_line()]


def test_the_steps_file_is_looked_for_next_to_the_handoff(repo, start):
    make_skill(repo / ".agents" / "skills", "resume")
    write(repo / "sub" / "HANDOFF.md", OPEN)
    assert start(repo / "sub") == [handoff_line(STARTED_IN)]


def test_control_characters_in_the_skill_name_stay_on_one_line(repo, start):
    write(repo / "HANDOFF.md", OPEN)
    assert start("--resume-skill", "a\nb\x1b[0m", repo) == [handoff_line(skill="a\\x0ab\\x1b[0m")]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "---\nstatus: done\n---\n",
        "---\nfrom: codex\n---\nstatus: open\n",
        "status: open\n",
        "---\nstatus: open\n",
        "---\nstatus: open\nnote: " + "x" * 4096 + "\n---\n",
        b"\xff\xfe\x00\x01",
    ],
    ids=["empty", "done", "no-status", "no-frontmatter", "never-closed", "closed-too-late", "binary"],
)
def test_a_handoff_that_is_not_open(repo, start, text):
    write(repo / "HANDOFF.md", text)
    assert start(repo) == []


def test_frontmatter_that_closes_at_byte_4096_counts(repo, start):
    head, tail = "---\nstatus: open\nnote: ", "\n---"
    text = head + "x" * (4096 - len(head) - len(tail)) + tail
    write(repo / "HANDOFF.md", text + "\n\n" + "body\n" * 5000)
    assert start(repo) == [handoff_line()]


@pytest.mark.parametrize("over", [1, 2, 3])
def test_frontmatter_that_closes_just_past_byte_4096_does_not_count(repo, start, over):
    head, tail = "---\nstatus: open\nnote: ", "\n---"
    write(repo / "HANDOFF.md", head + "x" * (4096 + over - len(head) - len(tail)) + tail)
    assert start(repo) == []


def test_a_cut_character_after_the_frontmatter_is_harmless(repo, start):
    text = OPEN.encode()
    write(repo / "HANDOFF.md", text + b"x" * (4095 - len(text)) + "交接".encode())
    assert start(repo) == [handoff_line()]


@pytest.mark.parametrize("line", ["Status: open", "status: Open", "status: OPEN", 'status: "open"', "status: opened"])
def test_the_status_is_read_as_xa_doctor_reads_it(repo, start, line):
    write(repo / "HANDOFF.md", f"---\n{line}\n---\n")
    assert bool(start(repo)) == bool(doctor._check_handoff(repo))


@pytest.mark.parametrize("value", ["Open", "OPEN", '"open"', "open  # comment"])
def test_the_status_value_ignores_case(repo, start, value):
    write(repo / "HANDOFF.md", f"\ufeff---\r\nstatus: {value}\r\n---\r\n")
    assert start(repo) == [handoff_line()]


def test_doctor_and_the_hook_share_one_status_function(repo, start, monkeypatch):
    write(repo / "HANDOFF.md", "---\nstatus: done\n---\n")
    for module in (doctor, hook):
        assert module.handoff_is_open is markdown.handoff_is_open
        monkeypatch.setattr(module, "handoff_is_open", lambda text: True)
    assert start(repo) and doctor._check_handoff(repo)


def _record_opens(monkeypatch) -> list[object]:
    """Record every os.open call, so a swallowed error cannot hide one."""
    calls: list[object] = []
    real = os.open

    def recorded(path, *args, **kwargs):
        calls.append(path)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", recorded)
    return calls


def test_a_handoff_folder_is_not_opened(repo, start, monkeypatch):
    write(repo / "HANDOFF.md" / "x.md", OPEN)
    calls = _record_opens(monkeypatch)
    assert start(repo) == []
    assert calls == []


def test_a_handoff_junction_is_not_opened(repo, start, monkeypatch, tmp_path):
    make_link(repo / "HANDOFF.md", tmp_path)
    calls = _record_opens(monkeypatch)
    assert start(repo) == []
    assert calls == []


def test_a_handoff_symlink_is_not_opened(repo, start, monkeypatch, tmp_path):
    if not symlinks_supported(tmp_path):
        pytest.skip("this platform cannot create symlinks here")
    os.symlink(write(tmp_path / "real.md", OPEN), repo / "HANDOFF.md")
    calls = _record_opens(monkeypatch)
    assert start(repo) == []
    assert calls == []


def _run_process(*args, **kwargs) -> subprocess.CompletedProcess[str]:
    """xa in its own process. The walk is not bounded there: PATH must be a repo root."""
    command = [sys.executable, "-m", "xa", "hook", "session-start", *map(str, args)]
    return subprocess.run(command, stderr=subprocess.PIPE, text=True, timeout=30, check=False, **kwargs)


@pytest.mark.skipif(sys.platform == "win32", reason="named pipes in folders are POSIX only")
def test_a_handoff_fifo_is_not_opened(repo, start, monkeypatch):
    os.mkfifo(repo / "HANDOFF.md")
    result = _run_process(repo, stdout=subprocess.PIPE)  # a plain open blocks: the timeout fails the test
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    calls = _record_opens(monkeypatch)  # an open with O_NONBLOCK does not block, but shows up here
    assert start(repo) == []
    assert calls == []


READ_START = "import sys; from pathlib import Path; from xa import hook; print(hook._read_start(Path(sys.argv[1])))"


@pytest.mark.skipif(sys.platform == "win32", reason="the open flags are POSIX only")
def test_a_handoff_swapped_after_the_check_is_not_followed_and_does_not_block(tmp_path):
    os.symlink(write(tmp_path / "real.md", OPEN), tmp_path / "link.md")
    with pytest.raises(OSError):
        hook._read_start(tmp_path / "link.md")
    os.mkfifo(tmp_path / "pipe.md")
    command = [sys.executable, "-c", READ_START, str(tmp_path / "pipe.md")]
    result = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)
    assert (result.returncode, result.stdout) == (0, "b''\n")


def test_the_content_of_the_handoff_is_never_printed(repo, run_xa):
    write(repo / "HANDOFF.md", "---\nstatus: open\nfrom: MARKER-FROM\n---\n\nMARKER-BODY\n")
    make_skill(repo / ".agents" / "skills", "MARKER-SKILL")
    code, out, err = run_xa("hook", "session-start", "--agent", "claude", repo)
    assert code == 0 and len(out.splitlines()) == 2
    assert "MARKER" not in out + err


@pytest.mark.parametrize("line", ["a" + " " * 4000 + "x", "a" + " " * 4000 + ":x", "a: b" + " " * 4000 + "x"])
def test_a_crafted_long_line_does_not_hang(repo, start, line):
    write(repo / "HANDOFF.md", f"---\nstatus: open\n{line}\n---\n")
    before = time.monotonic()
    assert start(repo) == [handoff_line()]
    assert time.monotonic() - before < 5


# --- which folders are checked --------------------------------------------------------------------


def test_a_handoff_at_the_repo_root_is_found_from_a_subfolder(repo, start):
    write(repo / "HANDOFF.md", OPEN)
    make_skill(repo / ".agents" / "skills", "resume")
    (repo / "a" / "b").mkdir(parents=True)
    steps = ".agents/skills/resume/SKILL.md"
    assert start("--agent", "claude", repo / "a" / "b") == [handoff_line(steps=steps), skills_line()]


def test_the_folder_the_session_started_in_comes_first(repo, start):
    for folder in (repo, repo / "sub"):
        write(folder / "HANDOFF.md", OPEN)
        make_skill(folder / ".agents" / "skills", "demo")
    assert start("--agent", "claude", repo / "sub") == [handoff_line(STARTED_IN), skills_line(STARTED_IN)]


def test_each_check_picks_its_own_folder(repo, start):
    write(repo / "HANDOFF.md", OPEN)
    make_skill(repo / "sub" / ".agents" / "skills", "demo")
    assert start("--agent", "claude", repo / "sub") == [handoff_line(), skills_line(STARTED_IN)]


def test_the_walk_stops_at_the_nearest_repo(repo, start):
    write(repo / "HANDOFF.md", OPEN)
    (repo / "inner" / ".git").mkdir(parents=True)
    assert start(repo / "inner") == []


def test_folders_between_path_and_the_root_are_not_checked(repo, start):
    write(repo / "a" / "HANDOFF.md", OPEN)
    (repo / "a" / "b").mkdir()
    assert start(repo / "a" / "b") == []


def test_a_git_link_does_not_make_a_repo_root(project, start, tmp_path):
    (tmp_path / "elsewhere").mkdir()
    make_link(project / ".git", tmp_path / "elsewhere")
    write(project / "HANDOFF.md", OPEN)
    (project / "sub").mkdir()
    assert start(project) == [handoff_line(STARTED_IN)]
    assert start(project / "sub") == []


def test_the_home_folder_is_not_a_repo_root(home, start):
    (home / ".git").mkdir()
    write(home / "HANDOFF.md", OPEN)
    sub = home / "code" / "new"
    sub.mkdir(parents=True)
    assert start(sub) == []
    (home / "code" / ".git").mkdir()
    write(home / "code" / "HANDOFF.md", OPEN)
    assert start(sub) == [handoff_line()]


def test_the_walk_does_not_go_past_the_home_folder(home, tmp_path, start):
    (tmp_path / ".git").mkdir()
    write(tmp_path / "HANDOFF.md", OPEN)
    (home / "new").mkdir()
    assert start(home / "new") == []
    assert start(home) == []


def test_the_home_folder_itself_is_checked_as_path(home, start):
    write(home / "HANDOFF.md", OPEN)
    assert start(home) == [handoff_line(STARTED_IN)]
    (home / ".git").mkdir()
    assert start(home) == [handoff_line()]


def _home_repo(home: Path) -> Path:
    (home / ".git").mkdir()
    write(home / "HANDOFF.md", OPEN)
    (home / "new").mkdir()
    return home / "new"


def test_the_home_folder_is_recognised_through_a_link(home, start, monkeypatch, tmp_path):
    folder = _home_repo(home)
    link = make_link(tmp_path / "home-link", home)
    monkeypatch.setattr(homes, "real_home", lambda: link)
    assert start(folder) == []


def test_the_home_folder_is_recognised_by_the_file_system(home, start, monkeypatch, tmp_path):
    # As on macOS, where realpath keeps the letter case it was given: only os.stat shows it is one folder.
    folder = _home_repo(home)
    link = make_link(tmp_path / "home-link", home)
    monkeypatch.setattr(homes, "real_home", lambda: link)
    monkeypatch.setattr(os.path, "realpath", lambda path, **kwargs: os.path.abspath(path))
    assert start(folder) == []


def test_the_walk_resolves_paths_a_fixed_number_of_times(home, repo, start, monkeypatch):
    # Resolving every ancestor took 50 s at a depth of 1,900.
    write(repo / "HANDOFF.md", OPEN)
    deep = repo.joinpath(*["d"] * 25)
    deep.mkdir(parents=True)
    calls: list[object] = []
    real = os.path.realpath

    def counted(path, **kwargs):
        calls.append(path)
        return real(path, **kwargs)

    monkeypatch.setattr(os.path, "realpath", counted)
    assert start(deep) == [handoff_line()]
    assert len(calls) <= 2


def test_the_walk_starts_at_the_real_path(repo, start, tmp_path):
    write(repo / "HANDOFF.md", OPEN)
    (repo / "sub").mkdir()
    assert start(make_link(tmp_path / "lnk", repo / "sub")) == [handoff_line()]
    (tmp_path / "other").mkdir()
    assert start(make_link(repo / "ext", tmp_path / "other")) == []


# --- who owns the .git above the project folder (Linux and macOS) -------------------------------------


def _owned_by(monkeypatch, folder: Path, mine: bool) -> None:
    owner = os.lstat(folder / ".git").st_uid
    monkeypatch.setattr(hook, "_current_user", lambda: owner if mine else owner + 1)


@pytest.mark.parametrize("mine", [True, False])
def test_a_git_folder_above_must_belong_to_the_user(repo, start, monkeypatch, mine):
    write(repo / "HANDOFF.md", OPEN)
    (repo / "sub").mkdir()
    _owned_by(monkeypatch, repo, mine)
    assert start(repo / "sub") == ([handoff_line()] if mine else [])


def test_the_project_folder_is_checked_whoever_owns_it(repo, start, monkeypatch):
    write(repo / "HANDOFF.md", OPEN)
    _owned_by(monkeypatch, repo, mine=False)
    assert start(repo) == [handoff_line()]


def test_a_git_folder_of_someone_else_ends_the_search(repo, start, monkeypatch):
    write(repo / "HANDOFF.md", OPEN)
    inner = repo / "inner"
    (inner / ".git").mkdir(parents=True)
    (inner / "sub").mkdir()
    foreign = os.lstat(inner / ".git")
    monkeypatch.setattr(hook, "_is_foreign", lambda st: os.path.samestat(st, foreign))
    assert start(inner / "sub") == []


def test_the_current_user():
    if sys.platform == "win32":
        assert hook._current_user() is None
    else:
        assert hook._current_user() == os.geteuid()


def test_without_a_home_folder_the_walk_goes_on(repo, start, monkeypatch):
    monkeypatch.setattr(homes, "real_home", lambda: None)
    write(repo / "HANDOFF.md", OPEN)
    (repo / "sub").mkdir()
    assert start(repo / "sub") == [handoff_line()]


def test_path_and_its_parents_may_be_links(repo, start, tmp_path):
    write(repo / "HANDOFF.md", OPEN)
    make_skill(repo / ".agents" / "skills", "demo")
    (repo / "sub").mkdir()
    link = make_link(tmp_path / "linked", repo)
    assert start("--agent", "claude", link) == [handoff_line(), skills_line()]
    assert start("--agent", "claude", link / "sub") == [handoff_line(), skills_line()]


def test_the_unbounded_walk_reaches_the_filesystem_root(tmp_path):
    chain = fsutil.all_ancestors(tmp_path)
    assert chain[0] == tmp_path
    assert chain[-1] == Path(tmp_path.anchor)


# --- check 2: skills that Claude Code cannot see ----------------------------------------------------


def test_unlinked_skills_are_reported_for_claude_only(repo, start):
    make_skill(repo / ".agents" / "skills", "demo")
    assert start("--agent", "claude", repo) == [skills_line()]
    assert start(repo) == []


def test_unlinked_skills_with_a_real_claude_folder(project, start):
    make_skill(project / ".agents" / "skills", "demo")
    write(project / ".claude" / "settings.json", "{}")
    assert start("--agent", "claude", project) == [skills_line(STARTED_IN)]


def _claude_skills_folder(repo: Path, tmp_path: Path) -> None:
    (repo / ".claude" / "skills").mkdir(parents=True)


def _claude_skills_file(repo: Path, tmp_path: Path) -> None:
    write(repo / ".claude" / "skills", "../.agents/skills")


def _claude_file(repo: Path, tmp_path: Path) -> None:
    write(repo / ".claude", "x")


def _claude_skills_broken_link(repo: Path, tmp_path: Path) -> None:
    make_broken_link(repo / ".claude" / "skills", tmp_path / "gone")


def _claude_link(repo: Path, tmp_path: Path) -> None:
    (tmp_path / "elsewhere").mkdir()
    make_link(repo / ".claude", tmp_path / "elsewhere")


def _claude_broken_link(repo: Path, tmp_path: Path) -> None:
    make_broken_link(repo / ".claude", tmp_path / "gone")


@pytest.mark.parametrize(
    "prepare",
    [
        _claude_skills_folder,
        _claude_skills_file,
        _claude_skills_broken_link,
        _claude_file,
        _claude_link,
        _claude_broken_link,
    ],
)
def test_no_skills_line_when_the_claude_side_is_there(repo, start, tmp_path, prepare):
    make_skill(repo / ".agents" / "skills", "demo")
    prepare(repo, tmp_path)
    assert start("--agent", "claude", repo) == []


def _only_dot_folders(repo: Path, tmp_path: Path) -> None:
    make_skill(repo / ".agents" / "skills", ".system")


def _no_skill_files(repo: Path, tmp_path: Path) -> None:
    write(repo / ".agents" / "skills" / "SKILL.md", "x")
    write(repo / ".agents" / "skills" / "notes" / "README.md", "x")
    (repo / ".agents" / "skills" / "odd" / "SKILL.md").mkdir(parents=True)


def _only_a_linked_skill(repo: Path, tmp_path: Path) -> None:
    make_link(repo / ".agents" / "skills" / "demo", make_skill(tmp_path / "shared", "demo"))


def _agents_link(repo: Path, tmp_path: Path) -> None:
    make_skill(tmp_path / "shared" / "skills", "demo")
    make_link(repo / ".agents", tmp_path / "shared")


def _agents_skills_link(repo: Path, tmp_path: Path) -> None:
    make_skill(tmp_path / "shared", "demo")
    make_link(repo / ".agents" / "skills", tmp_path / "shared")


def _agents_skills_file(repo: Path, tmp_path: Path) -> None:
    write(repo / ".agents" / "skills", "x")


@pytest.mark.parametrize(
    "prepare",
    [_only_dot_folders, _no_skill_files, _only_a_linked_skill, _agents_link, _agents_skills_link, _agents_skills_file],
)
def test_no_skills_line_without_a_real_project_skill(repo, start, tmp_path, prepare):
    prepare(repo, tmp_path)
    assert start("--agent", "claude", repo) == []


@pytest.mark.parametrize("denied_path", [".claude", ".claude/skills"])
def test_no_skills_line_when_the_claude_side_cannot_be_examined(repo, start, monkeypatch, denied_path):
    make_skill(repo / ".agents" / "skills", "demo")
    (repo / ".claude").mkdir()
    target = repo / denied_path
    real = os.lstat

    def denied(path, *args, **kwargs):
        if Path(path) == target:
            raise PermissionError(13, "denied")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", denied)
    assert start("--agent", "claude", repo) == []


class _Entries:
    """os.scandir for a folder of count files, then one real skill folder."""

    def __init__(self, count: int) -> None:
        self.count, self.seen = count, 0

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        pass

    def __iter__(self):
        for i in range(self.count):
            self.seen += 1
            yield SimpleNamespace(name=f"file{i}", is_dir=lambda *, follow_symlinks: False)
        self.seen += 1
        yield SimpleNamespace(name="demo", is_dir=lambda *, follow_symlinks: not follow_symlinks)


@pytest.mark.parametrize(("files", "found"), [(49, True), (50, False), (20_000, False)])
def test_at_most_50_entries_are_looked_at_and_files_cost_nothing(repo, start, monkeypatch, files, found):
    make_skill(repo / ".agents" / "skills", "demo")
    entries = _Entries(files)
    monkeypatch.setattr(os, "scandir", lambda path: entries)
    looked: list[str] = []
    real = os.lstat

    def recorded(path, *args, **kwargs):
        looked.append(str(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", recorded)
    assert start("--agent", "claude", repo) == ([skills_line()] if found else [])
    assert entries.seen == 50
    assert not [path for path in looked if "file" in path]


@pytest.mark.parametrize("linked", ["HANDOFF.md", ".agents", ".agents/skills/demo", ".claude", ".git"])
def test_a_reparse_point_that_stands_for_another_path_is_a_link(project, start, monkeypatch, linked):
    # A symlink made by WSL on a Windows drive: lstat calls it a regular file, only its tag tells.
    write(project / "HANDOFF.md", OPEN)
    make_skill(project / ".agents" / "skills", "demo")
    (project / ".git").mkdir()
    (project / ".claude").mkdir()
    target = project / linked
    real = os.lstat

    def tagged(path, *args, **kwargs):
        st = real(path, *args, **kwargs)
        if Path(path) != target:
            return st
        return SimpleNamespace(st_mode=st.st_mode, st_uid=st.st_uid, st_reparse_tag=0xA000001D)

    monkeypatch.setattr(os, "lstat", tagged)
    where = STARTED_IN if linked == ".git" else AT_ROOT
    lines = [] if linked == "HANDOFF.md" else [handoff_line(where)]
    lines += [skills_line(where)] if linked in ("HANDOFF.md", ".git") else []
    assert start("--agent", "claude", project) == lines


def test_a_reparse_point_of_another_kind_is_not_a_link(repo, start, monkeypatch):
    # For example a file that OneDrive keeps online (0x9000001A).
    write(repo / "HANDOFF.md", OPEN)
    real = os.lstat

    def tagged(path, *args, **kwargs):
        st = real(path, *args, **kwargs)
        return SimpleNamespace(st_mode=st.st_mode, st_uid=st.st_uid, st_reparse_tag=0x9000001A)

    monkeypatch.setattr(os, "lstat", tagged)
    assert start(repo) == [handoff_line()]


def test_no_skills_line_where_xa_link_refuses(home, repo, start, monkeypatch):
    make_skill(home / ".agents" / "skills", "demo")
    assert start("--agent", "claude", home) == []
    make_skill(repo / ".agents" / "skills", "demo")
    seen = []

    def conflict(*args):
        seen.append(args)
        return "a reason"

    monkeypatch.setattr(homes, "home_conflict", conflict)
    assert start("--agent", "claude", repo) == []
    assert seen == [(repo, home)]


def test_the_real_home_counts_not_xa_home(split_homes, start):
    make_skill(split_homes.user / ".agents" / "skills", "demo")
    assert start("--agent", "claude", split_homes.user) == []


def test_no_skills_line_without_a_home_folder(repo, start, monkeypatch):
    write(repo / "HANDOFF.md", OPEN)
    make_skill(repo / ".agents" / "skills", "demo")
    monkeypatch.setattr(homes, "real_home", lambda: None)
    assert start("--agent", "claude", repo) == [handoff_line()]


# --- it never fails ------------------------------------------------------------------------------


def _raise(*args, **kwargs):
    raise AssertionError("must not be called")


def test_a_missing_path_prints_nothing(repo, start):
    write(repo / "HANDOFF.md", OPEN)
    assert start("--agent", "claude", repo / "nope") == []
    assert start(repo / "HANDOFF.md") == []
    assert start("bad\0path") == []


def test_a_current_folder_that_is_gone_prints_nothing(start, monkeypatch):
    def gone(path, **kwargs):
        raise FileNotFoundError(2, "gone")

    monkeypatch.setattr(os.path, "realpath", gone)
    assert start() == []


@pytest.mark.parametrize("error", [OSError("x"), ValueError("x"), RuntimeError("x"), RecursionError("x")])
def test_one_failing_check_does_not_stop_the_other(repo, start, monkeypatch, error):
    write(repo / "HANDOFF.md", OPEN)
    make_skill(repo / ".agents" / "skills", "demo")

    def fail(*args):
        raise error

    with monkeypatch.context() as patch:
        patch.setattr(hook, "handoff_is_open", fail)
        assert start("--agent", "claude", repo) == [skills_line()]
    with monkeypatch.context() as patch:
        patch.setattr(homes, "home_conflict", fail)
        assert start("--agent", "claude", repo) == [handoff_line()]


def _denied(monkeypatch, name: str, target: Path) -> None:
    """os.<name> raises PermissionError for target only."""
    real = getattr(os, name)

    def denied(path, *args, **kwargs):
        if Path(path) == target:
            raise PermissionError(13, "denied")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, name, denied)


def test_one_unreadable_folder_does_not_hide_the_other(repo, start, monkeypatch):
    for folder in (repo, repo / "sub"):
        write(folder / "HANDOFF.md", OPEN)
        make_skill(folder / ".agents" / "skills", "demo")
    _denied(monkeypatch, "open", repo / "sub" / "HANDOFF.md")
    _denied(monkeypatch, "scandir", repo / "sub" / ".agents" / "skills")
    assert start("--agent", "claude", repo / "sub") == [handoff_line(), skills_line()]


def test_a_failing_walk_still_checks_path(repo, start, monkeypatch):
    write(repo / "HANDOFF.md", OPEN)
    monkeypatch.setattr(hook, "ancestors", _raise)
    assert start(repo) == [handoff_line()]


def test_it_reads_no_user_settings_and_starts_no_process(repo, start, monkeypatch, tmp_path):
    write(repo / "HANDOFF.md", OPEN)
    make_skill(repo / ".agents" / "skills", "demo")
    calls = []

    def recorded(*args, **kwargs):  # an error alone could be swallowed
        calls.append(args)
        raise AssertionError("must not start a process")

    for name in ("run", "Popen"):
        monkeypatch.setattr(subprocess, name, recorded)
    monkeypatch.setattr(cli, "resolve_home", _raise)
    monkeypatch.setattr(cli, "user_dirs", _raise)
    monkeypatch.setenv("XA_HOME", str(tmp_path / "no-such-home"))
    assert start("--agent", "claude", repo) == [handoff_line(), skills_line()]
    assert calls == []


AUDITED = """
import json, sys
events = []
sys.addaudithook(lambda name, args: events.append((name, str(args[0]) if args else "")))
from xa import cli
code = cli.main(sys.argv[1:])
print(json.dumps(events), file=sys.stderr)
sys.exit(code)
"""
PROCESS_EVENTS = {
    "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile", "os.startfile/2",
    "os.fork", "os.forkpty", "pty.spawn", "_winapi.CreateProcess",
}  # fmt: skip


def test_the_interpreter_sees_no_process_and_no_other_file_opened(repo):
    write(repo / "HANDOFF.md", OPEN)
    make_skill(repo / ".agents" / "skills", "resume")
    write(repo / ".claude" / "settings.json", "{}")
    (repo / "sub").mkdir()
    command = [sys.executable, "-c", AUDITED, "hook", "session-start", "--agent", "claude", str(repo / "sub")]
    result = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 0, result.stderr
    steps = ".agents/skills/resume/SKILL.md"
    assert result.stdout.splitlines() == [handoff_line(steps=steps), skills_line()]
    events = json.loads(result.stderr)
    assert [name for name, _ in events if name in PROCESS_EVENTS] == []
    opened = [path for name, path in events if name == "open" and fsutil.is_within(path, repo)]
    assert opened == [str(repo / "HANDOFF.md")]


def test_without_stdout_nothing_is_printed(repo, monkeypatch, capsys):
    write(repo / "HANDOFF.md", OPEN)
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", None)  # what Python sets when it starts with fd 1 closed
        assert cli.main(["hook", "session-start", str(repo)]) == 0
    assert capsys.readouterr() == ("", "")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX shell to close fd 1")
def test_a_process_started_with_stdout_closed_exits_0(repo):
    write(repo / "HANDOFF.md", OPEN)
    command = ["sh", "-c", 'exec "$@" >&-', "sh", sys.executable, "-m", "xa", "hook", "session-start", str(repo)]
    result = subprocess.run(command, stderr=subprocess.PIPE, text=True, timeout=30, check=False)
    assert (result.returncode, result.stderr) == (0, "")


def test_a_closed_output_pipe_is_not_an_error(repo):
    write(repo / "HANDOFF.md", OPEN)
    reader, writer = os.pipe()
    os.close(reader)
    try:
        result = _run_process(repo, stdout=writer)
    finally:
        os.close(writer)
    assert (result.returncode, result.stderr) == (0, "")


# --- arguments --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "args", [("session-start", "--agent", "codex"), (), ("session-end",), ("session-start", "a", "b")]
)
def test_usage_errors_exit_2(run_xa, args):
    code, out, err = run_xa("hook", *args)
    assert (code, out) == (2, "")
    assert err.startswith("usage: xa ")


def test_home_is_accepted_and_ignored(repo, run_xa, tmp_path):
    write(repo / "HANDOFF.md", OPEN)
    missing = tmp_path / "no-such-home"
    expected = (0, handoff_line() + "\n", "")
    assert run_xa("--home", missing, "hook", "session-start", repo) == expected
    assert run_xa("hook", "--home", missing, "session-start", repo) == expected
    assert run_xa("hook", "session-start", "--home", missing, repo) == expected
