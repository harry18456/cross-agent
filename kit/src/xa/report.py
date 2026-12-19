"""Findings (doctor-style results) and diff rendering."""

from __future__ import annotations

import difflib
import os
import string
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from xa.fsutil import decode_for_display, split_lines

LEVELS = ("error", "warning", "info")
_ASCII_LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)


@dataclass
class Finding:
    level: str
    code: str
    message: str
    fix: str = ""
    path: str = ""  # a path the user handles by hand: printed on its own line, never inside a command

    def __post_init__(self) -> None:
        if self.level not in LEVELS:
            raise ValueError(f"unknown level {self.level!r}")

    def to_dict(self) -> dict[str, str]:
        out = {"level": self.level, "code": self.code, "message": self.message, "fix": self.fix}
        if self.path:
            out["path"] = self.path
        return out


def ascii_lower(name: str) -> str:
    """name with only A to Z lowered: names that differ only in the case of those letters are one name to
    Windows and macOS.

    Every other character must match exactly. casefold() is wider: it also joins U+017F (long s) with s,
    which Windows keeps apart (tested), and ß with ss.
    """
    return name.translate(_ASCII_LOWER)


def spelling_findings(code: str, folder: Path, shown: str, wanted: str, effect: str) -> list[Finding]:
    """Warnings for files in folder named like wanted in another case (agents.md for AGENTS.md).

    Windows and macOS ignore case when they open a file; Linux does not. The
    names come from os.listdir, which gives the real spelling on every system.
    shown: the folder as shown ("" for the project root). effect: what goes
    wrong on Linux.
    """
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    prefix = f"{shown}/" if shown else ""
    out = []
    for name in sorted(n for n in names if n != wanted and ascii_lower(n) == ascii_lower(wanted)):
        if wanted in names:
            message = (
                f"{prefix}{name} and {prefix}{wanted} differ only in case: Linux keeps both, but Windows and macOS "
                "keep only one of them."
            )
            fix = f"Merge {name} into {wanted} and delete it."
        else:
            message = f"{prefix}{name} is not spelled {wanted}: Windows and macOS read it anyway, but on Linux {effect}."
            fix = f"Rename it to {wanted}."
        out.append(Finding("warning", code, message, fix))
    return out


def has_errors(findings: list[Finding]) -> bool:
    return any(f.level == "error" for f in findings)


def summarize(findings: list[Finding]) -> str:
    counts = {level: sum(1 for f in findings if f.level == level) for level in LEVELS}
    errors = f"{counts['error']} error" + ("" if counts["error"] == 1 else "s")
    warnings = f"{counts['warning']} warning" + ("" if counts["warning"] == 1 else "s")
    return f"{errors}, {warnings}, {counts['info']} info"


def format_findings(findings: list[Finding]) -> list[str]:
    """One line per finding, plus a "fix:" line when there is a fix."""
    if not findings:
        return ["No problems found."]
    out = []
    for f in findings:
        out.append(f"{f.level:<8}{f.code}: {f.message}")
        if f.fix:
            out.append(f"{'':<8}fix: {f.fix}")
        if f.path:
            out.append(f"{'':<13}{f.path}")
    return out


def render_diff(
    old: bytes | None,
    new: bytes | None,
    label: str,
    transform: Callable[[str], str] | None = None,
    context: int = 3,
) -> list[str]:
    """Unified diff lines between two file versions (None means the file is absent).

    transform rewrites both texts before diffing (used to hide secrets).
    context: unchanged lines shown around each change.
    """
    if old == new:
        return []
    old_text, new_text = decode_for_display(old), decode_for_display(new)
    if transform is not None:
        old_text, new_text = transform(old_text), transform(new_text)
    out = []
    for line in difflib.unified_diff(
        split_lines(old_text),
        split_lines(new_text),
        fromfile="/dev/null" if old is None else f"a/{label}",
        tofile="/dev/null" if new is None else f"b/{label}",
        n=context,
    ):
        if line.endswith("\n"):
            out.append(line.rstrip("\r\n"))
        else:
            out.extend([line, "\\ No newline at end of file"])
    return out
