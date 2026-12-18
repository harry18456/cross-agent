"""Whether git ignores a path in the project.

With git on PATH and the project inside a git work tree, git answers itself
(git check-ignore): every .gitignore, .git/info/exclude and the user's global
excludes count, with globs and ! rules, and a tracked file counts as not
ignored (git would commit its changes).

Otherwise xa reads the project's .gitignore in a simple way: whole lines only,
no globs. A line naming the path or one of its parent folders ignores it; a
later ! line naming the path or a parent folder makes it not ignored again.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from xa.fsutil import TextDoc, XaError, ensure_within, split_lines

NAME = ".gitignore"
GIT_TIMEOUT = 15  # seconds


def read_lines(project: Path) -> list[str] | None:
    """Stripped lines of PROJECT/.gitignore; None when there is none.

    Raises XaError when the file resolves outside the project or is not UTF-8.
    """
    path = project / NAME
    ensure_within(path, project, resolve=True, verb="read")
    if not os.path.lexists(path):
        return None
    if not path.is_file():
        raise XaError(f"{NAME} is not a regular file")
    return [line.strip() for line in split_lines(TextDoc.read(path, NAME).text)]


def has_entry(lines: list[str], entry: str) -> bool:
    """True when a line is entry, with or without a leading "/"."""
    want = entry.removeprefix("/")
    return any(line.removeprefix("/") == want for line in lines)


def find_git() -> str | None:
    """git from an absolute PATH entry.

    Never the current folder: Windows looks there first (so does shutil.which
    on Windows), and a cloned repository could ship its own git.exe.
    """
    names = ("git.exe",) if os.name == "nt" else ("git",)
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = entry.strip().strip('"')
        if not folder or not os.path.isabs(folder):
            continue
        for name in names:
            candidate = os.path.join(folder, name)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
    return None


def git_check_ignore(project: Path, rel: str) -> bool | None:
    """git's answer for PROJECT/rel; None when git cannot answer.

    No git on PATH, not a git work tree, a timeout or any other exit code than
    0 (ignored) and 1 (not ignored) all mean "cannot answer". core.fsmonitor is
    turned off: a cloned repository's config must not run a command.
    """
    git = find_git()
    if git is None:
        return None
    try:
        result = subprocess.run(
            [git, "-c", "core.fsmonitor=false", "-C", str(project), "check-ignore", "-q", "--", rel],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=GIT_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode in (0, 1):
        return result.returncode == 0
    return None


def simple_ignored(lines: list[str], rel: str) -> bool:
    """The fallback reading of .gitignore lines (see the module docstring).

    A line ending in "/" names a folder, so it counts only for parent folders.
    """
    parts = rel.split("/")
    parents = {"/".join(parts[:i]) for i in range(1, len(parts))}
    ignored = False
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        name = line.removeprefix("!").removeprefix("/")
        folder_only = name.endswith("/")
        name = name.removesuffix("/")
        if name in parents or (name == rel and not folder_only):
            ignored = not negated
    return ignored


def is_ignored(project: Path, rel: str, lines: list[str] | None = None) -> bool:
    """Whether git ignores PROJECT/rel (a "/"-separated path).

    lines: the .gitignore lines when the caller has read them already.
    Raises XaError when the fallback cannot read .gitignore (see read_lines).
    """
    answer = git_check_ignore(project, rel)
    if answer is not None:
        return answer
    if lines is None:
        lines = read_lines(project) or []
    return simple_ignored(lines, rel)
