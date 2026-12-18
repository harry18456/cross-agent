"""Where the user's tool folders are, and which folders are not projects.

- UserDirs: home plus the Codex and Copilot folders. Without --home and
  XA_HOME, CODEX_HOME and COPILOT_HOME move those two folders, as they do for
  the tools themselves.
- home_conflict: init, link and mcp refuse the home folder (and its parents),
  because linking ~/.claude/skills as a whole would hand every Claude-only
  skill to the other tools.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from xa.fsutil import XaError, is_within, same_path


@dataclass(frozen=True)
class UserDirs:
    home: Path
    codex: Path  # where Codex reads AGENTS.md
    copilot: Path  # where Copilot CLI reads copilot-instructions.md
    explicit: bool = True  # home came from --home or XA_HOME

    @classmethod
    def for_home(cls, home: Path) -> UserDirs:
        home = Path(os.path.abspath(home))
        return cls(home=home, codex=home / ".codex", copilot=home / ".copilot")


def user_dirs(home: Path, explicit: bool, environ: Mapping[str, str] | None = None) -> UserDirs:
    base = UserDirs.for_home(home)
    if explicit:
        return base
    env = os.environ if environ is None else environ

    def folder(name: str, default: Path) -> Path:
        value = env.get(name, "").strip()
        return Path(os.path.abspath(os.path.expanduser(value))) if value else default

    return UserDirs(
        home=base.home,
        codex=folder("CODEX_HOME", base.codex),
        copilot=folder("COPILOT_HOME", base.copilot),
        explicit=False,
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


def home_conflict(project: Path, home: Path) -> str | None:
    """Why project must not be treated as a project folder, or None."""
    project = Path(os.path.abspath(project))
    for h in _homes(home):
        if is_within(h, project) or is_within(h, project, resolve=True):
            what = "your home folder" if same_path(os.path.realpath(h), os.path.realpath(project)) else (
                "a folder that contains your home folder"
            )
            return f"{project.as_posix()} is {what}"
    for h in _homes(home):
        for name in (".claude", ".agents"):
            if same_path(os.path.realpath(project / name), os.path.realpath(h / name)):
                return f"{(project / name).as_posix()} is the same folder as {(h / name).as_posix()}"
    return None


def refuse_home_project(project: Path, home: Path, command: str) -> None:
    """Exit 2 when project is the home folder (or shares its tool folders)."""
    problem = home_conflict(project, home)
    if problem is not None:
        raise XaError(
            f"{problem}; `xa {command}` works on project folders only.",
            2,
            details=[
                "For user-level skills use `xa skills share NAME` (move a Claude skill to ~/.agents/skills)",
                "or `xa skills link NAME` (show a ~/.agents/skills skill to Claude Code).",
            ],
        )
