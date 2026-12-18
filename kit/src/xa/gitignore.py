"""Whether git ignores a path in the project.

Two questions, both answered by git when the project is in a git work tree and
git is on PATH:

- is_ignored (xa mcp): is the path ignored on this machine? Every .gitignore,
  .git/info/exclude and the user's global excludes count, with globs and !
  rules; a tracked file counts as not ignored (git would commit its changes).
- repo_state (xa init, xa doctor): do the repository's own .gitignore files
  ignore it? Only those files travel with a clone, so .git/info/exclude and
  global excludes do not count. "unignored" means a ! rule there keeps the
  path in git on purpose.

Without git, xa reads the project's .gitignore in a simple way: whole lines
only, no globs. A line naming the path or one of its parent folders ignores
it; a later ! line naming the path or a parent folder makes it not ignored.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

from xa.fsutil import TextDoc, XaError, ensure_within, split_lines

NAME = ".gitignore"
GIT_TIMEOUT = 15  # seconds
# Settings that keep the project's own git config from running commands.
GIT_SAFETY = (
    "-c",
    "core.fsmonitor=false",  # plain check-ignore runs the fsmonitor hook
    "-c",
    "safe.bareRepository=explicit",  # a bare repository committed inside the project
    "-c",
    "core.virtualFilesystem=",  # the hook of VFS for Git builds
)
IGNORED, UNIGNORED, MISSING = "ignored", "unignored", "missing"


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


def git_command(git: str, project: Path, *args: str) -> list[str]:
    """git ARGS in PROJECT, with GIT_SAFETY before -C."""
    return [git, *GIT_SAFETY, "-C", str(project), *args]


def git_check_ignore(project: Path, rel: str) -> bool | None:
    """git's answer for PROJECT/rel; None when git cannot answer.

    No git on PATH, not a git work tree, a timeout or any other exit code than
    0 (ignored) and 1 (not ignored) all mean "cannot answer". See GIT_SAFETY.
    """
    git = find_git()
    if git is None:
        return None
    try:
        result = subprocess.run(
            git_command(git, project, "check-ignore", "-q", "--", rel),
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


def simple_state(lines: list[str], rel: str) -> str:
    """The fallback reading of .gitignore lines (see the module docstring).

    The last line that names rel or a parent folder decides. A line ending in
    "/" names a folder, so it counts only for parent folders.
    """
    parts = rel.split("/")
    parents = {"/".join(parts[:i]) for i in range(1, len(parts))}
    state = MISSING
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        name = line.removeprefix("!").removeprefix("/")
        folder_only = name.endswith("/")
        name = name.removesuffix("/")
        if name in parents or (name == rel and not folder_only):
            state = UNIGNORED if negated else IGNORED
    return state


def simple_ignored(lines: list[str], rel: str) -> bool:
    return simple_state(lines, rel) == IGNORED


@dataclass(frozen=True)
class GitRule:
    source: str  # the file the pattern is in, as git prints it
    line: int
    pattern: str  # starts with "!" for a rule that un-ignores


def git_deciding_rule(project: Path, rel: str) -> tuple[bool, GitRule | None]:
    """(git answered, the rule that decides for PROJECT/rel or None) from git.

    `git check-ignore --no-index -v` reports the last matching rule, ! rules
    included (exit 0 for those too), whether or not the file is tracked.
    """
    git = find_git()
    if git is None:
        return False, None
    try:
        result = subprocess.run(
            git_command(git, project, "check-ignore", "--no-index", "-v", "-z", "--stdin"),
            input=rel.encode("utf-8") + b"\0",
            capture_output=True,
            timeout=GIT_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False, None
    if result.returncode == 1:
        return True, None
    fields = result.stdout.split(b"\0")
    if result.returncode != 0 or len(fields) < 4:
        return False, None
    source, line, pattern = (field.decode("utf-8", "replace") for field in fields[:3])
    try:
        return True, GitRule(source, int(line), pattern)
    except ValueError:
        return False, None


def in_repo_gitignore(source: str) -> bool:
    """A .gitignore file inside the work tree; git prints those relative to its top.

    .git/info/exclude and the global excludes file (an absolute path) are personal.
    """
    if os.path.isabs(source) or PureWindowsPath(source).anchor or source.startswith("/"):
        return False
    parts = PurePosixPath(source).parts
    return bool(parts) and parts[-1] == NAME and ".git" not in parts and ".." not in parts


def repo_state(project: Path, rel: str, lines: list[str] | None = None) -> str:
    """How the repository's own .gitignore files treat PROJECT/rel: IGNORED, UNIGNORED or MISSING.

    lines: the project's .gitignore lines when the caller has read them already.
    Raises XaError when .gitignore must be read and cannot be (see read_lines).
    """
    answered, rule = git_deciding_rule(project, rel)
    if (
        answered
        and rule is not None
        and in_repo_gitignore(rule.source)
        and not _folder_rule_on_the_path(project, rel, rule)
    ):
        return UNIGNORED if rule.pattern.startswith("!") else IGNORED
    # git cannot answer, or no rule in the repository decided. A personal rule
    # that excludes a parent folder hides the repository's own rule from git,
    # so read the project's .gitignore as well.
    if lines is None:
        lines = read_lines(project) or []
    return simple_state(lines, rel)


def _folder_rule_on_the_path(project: Path, rel: str, rule: GitRule) -> bool:
    """rule ends in "/" (folders only) and matches rel itself, not a parent folder.

    git on Windows takes the .claude/skills junction for a folder; git on Linux
    and macOS takes the symlink for a file. Such a rule does not ignore the link
    for everyone. Through a parent folder it does: git then reports the same
    rule for the parent.
    """
    if not rule.pattern.endswith("/"):
        return False
    parent = rel.rpartition("/")[0]
    return not parent or git_deciding_rule(project, parent) != (True, rule)


def untrack_command(project: Path, rel: str) -> str:
    """The git command that stops tracking PROJECT/rel and keeps it on disk (-r unless it is a file)."""
    recursive = "" if os.path.isfile(project / rel) else "-r "
    return f"git rm {recursive}--cached {rel}"


def is_tracked_despite_rule(project: Path, rel: str) -> bool:
    """A git rule ignores PROJECT/rel, but git tracks it (or files in it), so the rule has no effect.

    Plain `git check-ignore` calls a tracked path not ignored; with --no-index
    it still reports the rule.
    """
    answered, rule = git_deciding_rule(project, rel)
    if not answered or rule is None or rule.pattern.startswith("!"):
        return False
    return git_check_ignore(project, rel) is False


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
