"""xa guide: a text that any agent follows to fill in AGENTS.md together with the user.

It is a command and not a third skill in the project template: the setup happens once, but a skill
stays in every project, and every tool loads its description in every session.
"""

from __future__ import annotations

import importlib.resources
from importlib.resources.abc import Traversable

from xa.fsutil import XaError
from xa.output import say

ASK_AN_AGENT = 'Tell any agent in this folder: "Run xa guide and follow it with me."'


def guide_file() -> Traversable:
    """The text inside the package. It is not in the project template, so xa init does not copy it."""
    return importlib.resources.files("xa").joinpath("templates", "guide.md")


def todo_note(count: int) -> str:
    """What xa init and xa doctor say about the open TODO lines (see markdown.todo_lines)."""
    return f"AGENTS.md has {count} TODO line" + ("" if count == 1 else "s")


def run_guide() -> int:
    file = guide_file()
    if not file.is_file():
        raise XaError("the text of xa guide is missing from this xa install")
    say(*file.read_text(encoding="utf-8").splitlines())
    return 0
