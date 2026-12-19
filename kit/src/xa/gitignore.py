"""Whether git ignores a path in the project.

Two questions, both answered by git when the project is in a git work tree and
git is on PATH:

- is_ignored (xa mcp): is the path ignored on this machine? Every .gitignore,
  .git/info/exclude and the user's global excludes count, with globs and !
  rules; a tracked file counts as not ignored (git would commit its changes).
- repo_states (xa init, xa doctor): do the repository's own .gitignore files
  ignore it for everyone who clones the repository? Only those files travel
  with a clone. xa copies the .gitignore files on the way to the path into a
  scratch repository and asks git there, so .git/info/exclude, the global
  excludes and whether the path exists yet do not change the answer. A link
  (the .claude/skills junction or symlink) is asked about twice: as a folder,
  as git on Windows sees a junction, and as a file, as git on Linux and macOS
  sees a symlink. It must be ignored both ways.

  "unignored" means an explicit ! rule (see is_explicit) keeps the path in git.
  Any other ! rule that decides (a wildcard such as !*/ or a parent folder such
  as !.claude/) counts as "missing": a line added at the end of the project's
  .gitignore wins over it. A ! rule in a .gitignore deeper than the project's
  own (such as .claude/.gitignore) counts as "unignored": deeper files decide
  first, so a line added to the project's .gitignore would not help.

Without git, xa reads the project's .gitignore in a simple way: whole lines
only, no globs. As in git, a line naming a parent folder excludes everything
in it, and a later ! line for the path cannot bring it back; otherwise the last
line naming the path itself decides. A line ending in "/" names a folder.
"""

from __future__ import annotations

import os
import posixpath
import shutil
import subprocess
import tempfile
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

from xa.fsutil import TextDoc, XaError, ensure_within, is_link, is_within, split_lines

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
# Variables that would point git at another repository than the scratch one (see git_repo_rules).
_REPO_ENV = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE",
        "GIT_TEMPLATE_DIR",
    }
)
_WILDCARDS = frozenset("*?[")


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


@dataclass(frozen=True)
class GitRule:
    source: str  # the file the pattern is in, as git prints it
    line: int
    pattern: str  # starts with "!" for a rule that un-ignores


@dataclass(frozen=True)
class BangRule:
    """The ! rule that decides for a path, in one of the repository's .gitignore files."""

    file: str  # that .gitignore, relative to the project ("/"-separated)
    line: int
    pattern: str
    entry: str  # the line that ignores the path again when added after this one, in the same file


@dataclass(frozen=True)
class RepoState:
    state: str  # IGNORED, UNIGNORED or MISSING
    bang: BangRule | None = None  # the ! rule behind UNIGNORED, and behind MISSING when one decided


def is_explicit(pattern: str, source: str, target: str) -> bool:
    """pattern is a ! rule that names target itself: no wildcard, not a parent folder.

    source (the .gitignore that holds the rule) and target are "/"-separated
    paths relative to the same folder. Without its leading "!", leading "/" and
    trailing "/", the rule must be target relative to the folder of source; a
    rule with no "/" left is compared with the file name, as git matches it.
    """
    if not pattern.startswith("!"):
        return False
    name = pattern[1:].removeprefix("/").removesuffix("/")
    if not name or _WILDCARDS.intersection(name):
        return False
    folder = posixpath.dirname(source)
    if folder:
        if not target.startswith(folder + "/"):
            return False
        target = target[len(folder) + 1 :]
    return name == (target if "/" in name else target.rpartition("/")[2])


# --- the simple reading (no git, or not a git work tree) --------------------------------------


def _last_line(lines: list[str], name: str, as_folder: bool) -> GitRule | None:
    """The last line of the project's .gitignore that names name (a line ending in "/" only as_folder)."""
    found = None
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        bare = line.removeprefix("!").removeprefix("/")
        if bare.removesuffix("/") == name and (as_folder or not bare.endswith("/")):
            found = GitRule(NAME, number, line)
    return found


def simple_rule(lines: list[str], rel: str, as_folder: bool = False) -> GitRule | None:
    """The line that decides for rel in the simple reading (see the module docstring)."""
    parts = rel.split("/")
    for depth in range(1, len(parts)):
        rule = _last_line(lines, "/".join(parts[:depth]), as_folder=True)
        if rule is not None and not rule.pattern.startswith("!"):
            return rule
    return _last_line(lines, rel, as_folder)


def simple_state(lines: list[str], rel: str, folder: bool = False) -> str:
    """IGNORED, UNIGNORED or MISSING for rel in the simple reading; folder: rel is a link to a folder."""
    views = [_judge(simple_rule(lines, rel, as_folder), "", rel) for as_folder in _views(folder)]
    return _worst(views).state


def simple_ignored(lines: list[str], rel: str) -> bool:
    return simple_state(lines, rel) == IGNORED


# --- the repository's own .gitignore files (xa init, xa doctor) -------------------------------


def _views(folder: bool) -> tuple[bool, ...]:
    """How to ask about a path: as a file, and for a link to a folder also as a folder."""
    return (False, True) if folder else (False,)


def _run_git(
    args: list[str], data: bytes = b"", env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[bytes] | None:
    """Run git without a shell; None when it cannot start or does not finish in time."""
    try:
        return subprocess.run(args, input=data, capture_output=True, timeout=GIT_TIMEOUT, check=False, env=env)
    except (OSError, subprocess.SubprocessError):
        return None


def _copy_gitignores(top: Path, dest: Path, full: str) -> None:
    """Copy the .gitignore files in the folders from top down to the folder of top/full into dest.

    A link is skipped (git does not read a .gitignore that is a symlink), and so
    is a file that resolves outside top.
    """
    parts = full.split("/")[:-1]
    for depth in range(len(parts) + 1):
        source = top.joinpath(*parts[:depth], NAME)
        if is_link(source) or not source.is_file() or not is_within(source, top, resolve=True):
            continue
        copy = dest.joinpath(*parts[:depth], NAME)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, copy)


def git_repo_rules(
    project: Path, rels: Sequence[str], folders: Collection[str]
) -> tuple[str, dict[tuple[str, bool], GitRule]] | None:
    """Which rule of the repository's own .gitignore files decides for each PROJECT/rel, from git.

    Returns (where the project is in its work tree: "" or "sub/dir/", {(rel,
    as_folder): rule}). Each rel is asked about as a file, the rels in folders
    also as a folder; a path no rule matches is left out. GitRule.source is
    relative to the top of the work tree. None when git cannot answer: no git,
    not a git work tree, an error or a timeout.

    git runs in a scratch repository that holds only copies of those .gitignore
    files, with no template, no excludes file and none of the variables that
    point git at another repository.
    """
    git = find_git()
    if git is None:
        return None
    shown = _run_git(git_command(git, project, "rev-parse", "--show-prefix"))
    if shown is None or shown.returncode != 0:
        return None
    try:
        prefix = shown.stdout.decode("utf-8").rstrip("\r\n")
    except UnicodeDecodeError:
        return None
    top = project
    for _ in [part for part in prefix.split("/") if part]:
        top = top.parent
    env = {key: value for key, value in os.environ.items() if key.upper() not in _REPO_ENV}
    asked: dict[str, tuple[str, bool]] = {}
    try:
        with tempfile.TemporaryDirectory(prefix="xa-gitignore-", ignore_cleanup_errors=True) as tmp:
            scratch = Path(tmp)
            made = _run_git([git, *GIT_SAFETY, "init", "-q", "--template=", str(scratch)], env=env)
            if made is None or made.returncode != 0:
                return None
            for rel in rels:
                full = prefix + rel
                for as_folder in _views(rel in folders):
                    view = "d" if as_folder else "n"
                    _copy_gitignores(top, scratch / view, full)
                    if as_folder:
                        (scratch / view / full).mkdir(parents=True, exist_ok=True)
                    asked[f"{view}/{full}"] = (rel, as_folder)
            checked = _run_git(
                [git, *GIT_SAFETY, "-C", str(scratch), "-c", "core.excludesFile=", "check-ignore", "--no-index"]
                + ["-v", "-z", "--stdin"],
                b"".join(path.encode("utf-8") + b"\0" for path in asked),
                env,
            )
    except OSError:
        return None
    if checked is None or checked.returncode not in (0, 1):
        return None
    fields = checked.stdout.split(b"\0")
    rules: dict[tuple[str, bool], GitRule] = {}
    for start in range(0, len(fields) - 3, 4):
        source, line, pattern, path = (field.decode("utf-8", "replace") for field in fields[start : start + 4])
        key = asked.get(path)
        if key is None or not line.isdigit():
            return None
        rules[key] = GitRule(source.partition("/")[2], int(line), pattern)
    return prefix, rules


def _judge(rule: GitRule | None, prefix: str, rel: str) -> RepoState:
    """What rule (from git_repo_rules or simple_rule) means for PROJECT/rel; prefix: see git_repo_rules."""
    if rule is None:
        return RepoState(MISSING)
    if not rule.pattern.startswith("!"):
        return RepoState(IGNORED)
    target = prefix + rel
    folder = posixpath.dirname(rule.source)
    inside = target[len(folder) + 1 :] if folder else target
    bang = BangRule(
        posixpath.relpath("/" + rule.source, "/" + prefix),
        rule.line,
        rule.pattern,
        inside if "/" in inside else "/" + inside,
    )
    # Every source is on the way to target, so a longer folder is a deeper one.
    deeper = len(folder) > len(prefix.rstrip("/"))
    return RepoState(UNIGNORED if deeper or is_explicit(rule.pattern, rule.source, target) else MISSING, bang)


def _worst(views: list[RepoState]) -> RepoState:
    """A link must be ignored both as a folder and as a file: UNIGNORED, then MISSING, wins."""
    for state in (UNIGNORED, MISSING):
        found = [view for view in views if view.state == state]
        if found:
            return next((view for view in found if view.bang is not None), found[0])
    return views[0]


def repo_states(
    project: Path, rels: Sequence[str], folders: Collection[str] = (), lines: list[str] | None = None
) -> dict[str, RepoState]:
    """How the repository's own .gitignore files treat each PROJECT/rel (see the module docstring).

    folders: the rels that are links to folders. lines: the project's
    .gitignore lines when the caller has read them already. Raises XaError when
    git cannot answer and .gitignore cannot be read (see read_lines).
    """
    answer = git_repo_rules(project, rels, folders)
    if answer is not None:
        prefix, found = answer
        rules: dict[tuple[str, bool], GitRule | None] = dict(found)
    else:
        prefix = ""
        if lines is None:
            lines = read_lines(project) or []
        rules = {(rel, view): simple_rule(lines, rel, view) for rel in rels for view in _views(rel in folders)}
    return {
        rel: _worst([_judge(rules.get((rel, view)), prefix, rel) for view in _views(rel in folders)]) for rel in rels
    }


def repo_state(project: Path, rel: str, lines: list[str] | None = None, folder: bool = False) -> str:
    """IGNORED, UNIGNORED or MISSING for one path (see repo_states)."""
    return repo_states(project, [rel], [rel] if folder else (), lines)[rel].state


# --- git's view on this machine (xa mcp, tracked files) ---------------------------------------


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


def untrack_command(project: Path, rel: str) -> str:
    """The git command that stops tracking PROJECT/rel and keeps it on disk (-r unless it is a file)."""
    recursive = "" if os.path.isfile(project / rel) else "-r "
    return f"git rm {recursive}--cached {rel}"


def is_tracked(project: Path, rel: str) -> bool:
    """git tracks PROJECT/rel, or a file in it. False when git cannot tell (no git, not a work tree, an error)."""
    git = find_git()
    if git is None:
        return False
    result = _run_git(git_command(git, project, "ls-files", "-z", "--", rel))
    return result is not None and result.returncode == 0 and bool(result.stdout)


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
