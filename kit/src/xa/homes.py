"""Where the user's tool folders are, and which folders are not projects.

- UserDirs: home plus the folders Claude Code, Codex and Copilot CLI read
  their user files from. Without --home and XA_HOME, CLAUDE_CONFIG_DIR (also
  as env.CLAUDE_CONFIG_DIR in Claude Code's settings.json), CODEX_HOME and
  COPILOT_HOME move them, as they do for the tools themselves. The rules
  (docs/research/22 and 23, tested):
  - a value is used as given: no ~ expansion (the tools take ~/x as a folder
    named ~ under the folder they start in); an empty value is unset;
  - any other value must be the absolute path of an existing folder. When it
    is not, the tool's folder is None: xa leaves that tool's user files alone
    and does not fall back to the default folder, which the tool does not read.
  - With --home or XA_HOME, xa follows no variable and no settings file, so it
    writes nothing outside that home.
- home_conflict: init, link and mcp refuse the home folder (and its parents),
  because linking ~/.claude/skills as a whole would hand every Claude-only
  skill to the other tools. The same goes for a project whose .claude is
  Claude Code's settings folder.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from xa.fsutil import (
    XaError,
    home_display,
    is_network_path,
    is_within,
    same_folder,
    same_path,
)
from xa.report import Finding

VARIABLES = {"claude": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME", "copilot": "COPILOT_HOME"}
DEFAULT_DIRS = {"claude": ".claude", "codex": ".codex", "copilot": ".copilot"}
TOOL_NAMES = {"claude": "Claude Code", "codex": "Codex", "copilot": "Copilot CLI"}
INVALID_CODES = {"claude": "claude-config-dir-invalid", "codex": "codex-home-invalid", "copilot": "copilot-home-invalid"}
SETTINGS = "settings.json"


@dataclass(frozen=True)
class DirProblem:
    """A folder variable with a value the tool cannot use as xa would (an unusable folder)."""

    tool: str  # "claude", "codex" or "copilot"
    value: str
    reason: str
    origin: str | None = None  # the settings file it was read from, as shown; None: the environment

    @property
    def variable(self) -> str:
        return VARIABLES[self.tool]

    def message(self) -> str:
        where = f" in {self.origin}" if self.origin else ""
        return f'{self.variable}{where} is "{self.value}", but {self.reason}'

    def fix(self) -> str:
        if self.origin:
            return f"In {self.origin}, set env.{self.variable} to the absolute path of an existing folder, or remove it."
        return f"Set {self.variable} to the absolute path of an existing folder, or unset it."


@dataclass(frozen=True)
class ClaudeLookup:
    """What xa saw on the way to Claude Code's settings folder (for xa doctor).

    unreadable: settings files that are not JSON in the expected shape (taken as unset).
    chained: the settings file in the folder xa moved to, when it names yet another
    folder (chained_to): xa follows one step only.
    ignored: with --home or XA_HOME, <home>/.claude/settings.json when it names a folder.
    """

    unreadable: tuple[Path, ...] = ()
    chained: Path | None = None
    chained_to: str = ""
    ignored: Path | None = None


@dataclass(frozen=True)
class UserDirs:
    home: Path
    claude: Path | None  # where Claude Code reads CLAUDE.md, rules/ and skills/
    codex: Path | None  # where Codex reads AGENTS.md
    copilot: Path | None  # where Copilot CLI reads copilot-instructions.md
    explicit: bool = True  # home came from --home or XA_HOME
    problems: tuple[DirProblem, ...] = ()  # one per tool whose folder is None
    lookup: ClaudeLookup = ClaudeLookup()

    @classmethod
    def for_home(cls, home: Path) -> UserDirs:
        home = Path(os.path.abspath(home))
        return cls(home=home, claude=home / ".claude", codex=home / ".codex", copilot=home / ".copilot")

    def problem(self, tool: str) -> DirProblem | None:
        return next((p for p in self.problems if p.tool == tool), None)

    def folder(self, tool: str) -> Path | None:
        found: Path | None = getattr(self, tool)
        return found

    def moved(self) -> Iterator[tuple[str, Path]]:
        """(tool, folder) for each usable tool folder outside home."""
        for tool in VARIABLES:
            found = self.folder(tool)
            if found is not None and not is_within(found, self.home):
                yield tool, found


def folder_problem(tool: str, value: str, origin: str | None = None) -> str | None:
    """Why value cannot be the tool's folder, or None. Reads nothing but that one folder's type.

    A value read from a settings file (origin) is not opened when it is a network
    path: see is_network_path.
    """
    name = TOOL_NAMES[tool]
    if value.startswith("~"):
        return f"{name} does not expand ~: it reads a folder named ~ under the folder it starts in."
    if not Path(value).is_absolute():
        return f"it is not an absolute path: {name} reads it from the folder it starts in, which changes."
    if origin is not None and is_network_path(value):
        return "it is a network path, and xa does not open a network path it read from a file."
    if not os.path.isdir(value):
        if os.path.exists(value):
            return f"it is not a folder, so {name} cannot read its files there."
        return f"the folder does not exist ({name} does not create it, and xa does not either)."
    return None


def _check(tool: str, value: str, origin: str | None = None) -> tuple[Path | None, DirProblem | None]:
    reason = folder_problem(tool, value, origin)
    if reason is not None:
        return None, DirProblem(tool, value, reason, origin)
    return Path(os.path.abspath(value)), None


def settings_value(path: Path) -> tuple[str, bool]:
    """(env.CLAUDE_CONFIG_DIR in a Claude Code settings file, whether the file could not be parsed).

    Only that one string leaves this function. The rest of env may hold secrets,
    so nothing else of the file is kept, shown or put into a message, not even
    a parser error. A missing file counts as unset.
    """
    try:
        data = path.read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return "", False
    except OSError:
        return "", True
    try:
        parsed = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError):  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        return "", True
    if not isinstance(parsed, dict):
        return "", True
    env = parsed.get("env", {})
    if not isinstance(env, dict):
        return "", True
    value = env.get("CLAUDE_CONFIG_DIR", "")
    if not isinstance(value, str):
        return "", True
    return value, False


def _names_itself(folder: Path, value: str) -> bool:
    return Path(value).is_absolute() and same_folder(folder, value)


def _claude_dir(home: Path, env: Mapping[str, str]) -> tuple[Path | None, DirProblem | None, ClaudeLookup]:
    """Claude Code's settings folder: CLAUDE_CONFIG_DIR, else ~/.claude; then one step through its settings.json.

    docs/research/22 section 3 and 23 section 3.6 (tested): with the variable
    set, ~/.claude/settings.json is not read at all.
    """
    value = env.get("CLAUDE_CONFIG_DIR", "")
    if value:
        start, problem = _check("claude", value)
        if start is None:
            return None, problem, ClaudeLookup()
    else:
        start = home / DEFAULT_DIRS["claude"]
    unreadable: list[Path] = []
    first = start / SETTINGS
    named, broken = settings_value(first)
    if broken:
        unreadable.append(first)
    if not named or _names_itself(start, named):
        return start, None, ClaudeLookup(unreadable=tuple(unreadable))
    moved, problem = _check("claude", named, home_display(first, home))
    if moved is None:
        return None, problem, ClaudeLookup(unreadable=tuple(unreadable))
    # Whether Claude Code moves on again from here is not tested; xa stops and says so (xa doctor).
    second = moved / SETTINGS
    again, broken = settings_value(second)
    if broken:
        unreadable.append(second)
    chained = second if again and not _names_itself(moved, again) else None
    return moved, None, ClaudeLookup(tuple(unreadable), chained, again if chained else "")


def user_dirs(home: Path, explicit: bool, environ: Mapping[str, str] | None = None) -> UserDirs:
    base = UserDirs.for_home(home)
    if explicit:
        # R1: nothing moves the folders. Only note a settings file that would (xa doctor).
        named, _broken = settings_value(base.home / DEFAULT_DIRS["claude"] / SETTINGS)
        ignored = base.home / DEFAULT_DIRS["claude"] / SETTINGS if named else None
        return UserDirs(
            home=base.home,
            claude=base.claude,
            codex=base.codex,
            copilot=base.copilot,
            lookup=ClaudeLookup(ignored=ignored),
        )
    env = os.environ if environ is None else environ
    problems: list[DirProblem] = []
    claude, problem, lookup = _claude_dir(base.home, env)
    if problem is not None:
        problems.append(problem)

    def folder(tool: str, default: Path | None) -> Path | None:
        value = env.get(VARIABLES[tool], "")
        if not value:
            return default
        found, problem = _check(tool, value)
        if problem is not None:
            problems.append(problem)
        return found

    return UserDirs(
        home=base.home,
        claude=claude,
        codex=folder("codex", base.codex),
        copilot=folder("copilot", base.copilot),
        explicit=False,
        problems=tuple(problems),
        lookup=lookup,
    )


def extra_roots(dirs: UserDirs) -> list[tuple[Path, str]]:
    """The usable tool folders outside home, with their backup prefix: places xa may also write."""
    return [(folder, f"env-{VARIABLES[tool]}") for tool, folder in dirs.moved()]


def problem_finding(problem: DirProblem) -> Finding:
    return Finding(
        "warning",
        INVALID_CODES[problem.tool],
        f"{problem.message()} xa leaves {TOOL_NAMES[problem.tool]}'s user files alone, and does not use the "
        f"default folder instead: {TOOL_NAMES[problem.tool]} does not read it either.",
        problem.fix(),
    )


def problem_findings(dirs: UserDirs) -> list[Finding]:
    return [problem_finding(p) for p in dirs.problems]


def refuse_unusable(dirs: UserDirs, tool: str, command: str) -> Path:
    """The tool's folder, or exit 2 explaining the variable that makes it unusable."""
    found = dirs.folder(tool)
    if found is not None:
        return found
    problem = dirs.problem(tool)
    assert problem is not None  # a folder is None only with a problem
    raise XaError(
        f"`xa {command}` changes nothing: {problem.message()}",
        2,
        details=[problem.fix()],
    )


def real_home() -> Path | None:
    """Path.home(), or None when the system cannot tell."""
    try:
        return Path(os.path.abspath(Path.home()))
    except (RuntimeError, KeyError, OSError):
        return None


def _homes(home: Path) -> list[Path]:
    found = [Path(os.path.abspath(home))]
    other = real_home()
    if other is not None and not same_path(other, found[0]):
        found.append(other)
    return found


def _with_parents(home: Path) -> list[Path]:
    """home and every folder above it, spelled as given and as the real path."""
    out: list[Path] = []
    spellings = [home] if is_network_path(home) else [home, Path(os.path.realpath(home))]
    for spelling in spellings:
        for folder in (spelling, *spelling.parents):
            if not any(same_path(folder, seen) for seen in out):
                out.append(folder)
    return out


def home_conflict(project: Path, home: Path, claude: Path | None = None) -> str | None:
    """Why project must not be treated as a project folder, or None.

    Strings first; then, for local paths that exist, the file system itself
    (os.path.samefile), which sees what the strings miss: macOS ignores case by
    default (/users/me is /Users/me), Windows has short names and junctions.
    claude: Claude Code's settings folder (UserDirs.claude) when it is not ~/.claude.
    """
    project = Path(os.path.abspath(project))
    for h in _homes(home):
        if is_within(h, project) or is_within(h, project, resolve=True):
            what = "your home folder" if same_path(os.path.realpath(h), os.path.realpath(project)) else (
                "a folder that contains your home folder"
            )
            return f"{project.as_posix()} is {what}"
    if not is_network_path(project) and os.path.isdir(project):
        for h in _homes(home):
            for folder in _with_parents(h):
                if same_folder(project, folder):
                    at_home = same_folder(folder, h)
                    what = "your home folder" if at_home else "a folder that contains your home folder"
                    return f"{project.as_posix()} is {what}"
    for h in _homes(home):
        for name in (".claude", ".agents"):
            if same_folder(project / name, h / name):
                return f"{(project / name).as_posix()} is the same folder as {(h / name).as_posix()}"
    if claude is not None and same_folder(project / ".claude", claude):
        return (
            f"{(project / '.claude').as_posix()} is Claude Code's user settings folder (CLAUDE_CONFIG_DIR is "
            f"{claude.as_posix()})"
        )
    return None


def refuse_home_project(project: Path, home: Path, command: str, claude: Path | None = None) -> None:
    """Exit 2 when project is the home folder (or shares its tool folders)."""
    problem = home_conflict(project, home, claude)
    if problem is not None:
        raise XaError(
            f"{problem}; `xa {command}` works on project folders only.",
            2,
            details=[
                "For user-level skills use `xa skills share NAME` (move a Claude skill to ~/.agents/skills)",
                "or `xa skills link NAME` (show a ~/.agents/skills skill to Claude Code).",
            ],
        )
