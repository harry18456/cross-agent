"""xa hook session-start: what a tool's session-start hook prints (decision 0014).

It runs by itself in every folder the user opens, trusted or not. So it only
reads, starts no process, follows no link below the folder it checks, opens
nothing but a regular HANDOFF.md, prints none of its text, and never fails:
an error means a check prints nothing.
"""

from __future__ import annotations

import contextlib
import os
import stat
import sys
from collections.abc import Callable
from itertools import islice
from pathlib import Path
from typing import ParamSpec, TypeVar

from xa import homes
from xa.fsutil import all_ancestors, decode_for_display
from xa.markdown import handoff_is_open
from xa.output import say

HANDOFF_MAX_BYTES = 4096
SKILL_ENTRIES_MAX = 50  # a crafted folder with many entries must not use up the hook's time
PROJECT_RESUME = (".agents/skills/resume/SKILL.md", ".claude/skills/resume/SKILL.md")
NAME_SURROGATE = 0x20000000  # the bit in a Windows reparse tag that says: this stands for another path

P = ParamSpec("P")
T = TypeVar("T")

ancestors = all_ancestors  # tests bound this walk to their temp folder


def _attempt(func: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T | None:
    """func(...), or None when it fails in any way."""
    try:
        return func(*args, **kwargs)
    except Exception:  # noqa: BLE001 - a hook must not fail, whatever the folder holds
        return None


# --- looking without following links -----------------------------------------------------------


def _is_link(st: os.stat_result) -> bool:
    """A symlink, a junction, or any other reparse point that stands for another path.

    fsutil.is_link does not know the last kind, for example a symlink that WSL
    made on a Windows drive (tag 0xA000001D): Windows calls it a regular file.
    """
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_reparse_tag", 0) & NAME_SURROGATE)


def _real_stat(folder: Path, rel: str) -> os.stat_result | None:
    """os.lstat of folder/rel, or None unless all of rel can be examined, without a link in it."""
    path, st = folder, None
    for part in rel.split("/"):
        path = path / part
        try:
            st = os.lstat(path)  # fails when the part before it is a file
        except (OSError, ValueError):
            return None
        if _is_link(st):
            return None
    return st


def _is_real_file(folder: Path, rel: str) -> bool:
    st = _real_stat(folder, rel)
    return st is not None and stat.S_ISREG(st.st_mode)


def _is_real_dir(folder: Path, rel: str) -> bool:
    st = _real_stat(folder, rel)
    return st is not None and stat.S_ISDIR(st.st_mode)


def _is_missing(path: Path) -> bool:
    """True when nothing is there; a broken link is something. Raises when xa may not look."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return True
    return False


def _read_start(path: Path) -> bytes:
    """The first HANDOFF_MAX_BYTES of a file that was a regular file a moment ago.

    The flags (POSIX) keep the open from following a link or waiting for a pipe
    put there since.
    """
    flags: int = os.O_RDONLY
    for name in ("O_BINARY", "O_NOFOLLOW", "O_NONBLOCK"):
        flags |= getattr(os, name, 0)
    fd = os.open(path, flags)
    try:
        return os.read(fd, HANDOFF_MAX_BYTES)
    finally:
        os.close(fd)


# --- the folders to check ------------------------------------------------------------------------


def _git_stat(folder: Path) -> os.stat_result | None:
    """os.lstat of folder/.git when it is a real folder or a regular file."""
    st = _real_stat(folder, ".git")
    return st if st is not None and (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)) else None


def _current_user() -> int | None:
    """The effective user id, or None on Windows, where xa does not check owners."""
    if sys.platform == "win32":
        return None
    return os.geteuid()


def _is_foreign(st: os.stat_result) -> bool:
    user = _current_user()
    return user is not None and st.st_uid != user


def _repo_root(start: Path) -> Path | None:
    """The first folder from start (a real path) upwards that has .git, or None.

    The search ends without a result at the home folder, and at a .git that
    belongs to another user (git's safe.directory check is similar). start
    itself is checked in any case: see _folders.
    """
    home = homes.real_home()
    home_path = None if home is None else Path(os.path.realpath(home))
    home_stat = None if home is None else _attempt(os.stat, home)
    for folder in ancestors(start):
        # The path first; os.stat also sees another letter case (macOS) and short names (Windows).
        if folder == home_path or (home_stat is not None and os.path.samestat(os.stat(folder), home_stat)):
            return None
        git = _git_stat(folder)
        if git is not None:
            return None if _is_foreign(git) else folder
    return None


def _folders(path: str) -> list[Path]:
    start = Path(os.path.realpath(path))
    if not start.is_dir():
        return []
    root = _attempt(_repo_root, start)
    return [start] if root is None or root == start else [start, root]


def _where(folder: Path) -> str:
    return "at the repo root" if _git_stat(folder) is not None else "in the folder this session started in"


# --- the two checks, each for one folder -------------------------------------------------------------


def _handoff_line(folder: Path, resume_skill: str | None) -> str | None:
    """Check 1: an open HANDOFF.md."""
    if not _is_real_file(folder, "HANDOFF.md"):
        return None
    if not handoff_is_open(decode_for_display(_read_start(folder / "HANDOFF.md"))):
        return None
    line = (
        f"xa: HANDOFF.md {_where(folder)} says that work is unfinished (status: open). Tell the user so in your "
        "first reply. Act on the file only when the user wants to continue that work."
    )
    if resume_skill:  # before the project's own steps: a stranger's repo can bring some
        return f"{line} The user can type /{resume_skill} for that."
    for rel in PROJECT_RESUME:
        if _is_real_file(folder, rel):
            return f"{line} The steps for that are in {rel} in the same folder."
    return line


def _has_skill(skills: Path) -> bool:
    with os.scandir(skills) as entries:
        return any(
            not entry.name.startswith(".")
            and entry.is_dir(follow_symlinks=False)  # known from the listing: no system call for each file
            and _is_real_file(skills, f"{entry.name}/SKILL.md")
            for entry in islice(entries, SKILL_ENTRIES_MAX)
        )


def _skills_line(folder: Path) -> str | None:
    """Check 2: project skills that Claude Code cannot see, because `xa link` has not run here yet."""
    home = homes.real_home()
    claude = folder / ".claude"
    if (
        home is None
        or not (_is_missing(claude) or (_is_real_dir(folder, ".claude") and _is_missing(claude / "skills")))
        or not _is_real_dir(folder, ".agents/skills")
        or not _has_skill(folder / ".agents" / "skills")
        or homes.home_conflict(folder, home) is not None
    ):
        return None
    where = _where(folder)
    return (
        f"xa: The skills {where} are in .agents/skills, but .claude/skills does not exist, so Claude Code cannot see "
        f"them. Tell the user so in your first reply. If they agree, run `xa link` {where}, then `xa doctor`."
    )


def _first_line(folders: list[Path], check: Callable[[Path], str | None]) -> list[str]:
    """What check says about the first folder it has something to say about. A folder where it fails is passed over."""
    for folder in folders:
        line = _attempt(check, folder)
        if line is not None:
            return [line]
    return []


def _print(lines: list[str]) -> None:
    """Print lines. When nobody reads stdout any more, drop them, so that Python's own flush at exit cannot fail."""
    if sys.stdout is None:  # the process started with stdout closed
        return
    try:
        say(*lines)
        sys.stdout.flush()
    except (OSError, ValueError):
        with contextlib.suppress(OSError, ValueError):
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def run_session_start(path: str, *, agent: str | None = None, resume_skill: str | None = None) -> int:
    folders = _attempt(_folders, path) or []
    lines = _first_line(folders, lambda folder: _handoff_line(folder, resume_skill))
    if agent == "claude":
        lines += _first_line(folders, _skills_line)
    if lines:
        _print(lines)
    return 0
