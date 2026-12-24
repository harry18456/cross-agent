"""Planned changes to generated files, and how to report or apply them.

Planning reads each target once (read_target) and records why xa must not
touch it, so --dry-run, --check and doctor all see the same refusals.
Applying handles each target on its own: one failure never stops the others.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from xa.fsutil import (
    Scope,
    TextDoc,
    XaError,
    is_within,
    parent_problem,
    replace_problem,
)
from xa.output import say
from xa.report import render_diff

SECRET_NOTE = (
    "note: values that may be secrets are shown as *** (env and headers values, URL passwords, query values "
    "and token-like parts, args after secret flags, and NAME=VALUE args). This is best effort: keeping these "
    "files out of git is what protects secrets. Add --show-secrets to see them"
)
ONLY_HIDDEN_NOTE = "note: what changes is hidden as ***; add --show-secrets to see it"
HIDDEN_LINE = "# (a line outside the xa block; not shown)"
HIDDEN_NOTE = (
    "note: lines outside the xa block are not shown, since they are yours and may hold secrets; "
    "add --show-secrets to see them"
)


@dataclass
class TargetPlan:
    name: str
    path: Path
    old: bytes | None = None
    new: bytes | None = None  # None: the file should not exist
    refused: str | None = None
    warnings: list[str] = field(default_factory=list)
    details: list[tuple[str, str]] = field(default_factory=list)  # ("add" | "replace" | "prune", server name)
    mask: Callable[[str], str] | None = None  # hides secrets in printed diffs
    file_mode: int | None = None  # permissions for the written file (None: keep or default)
    diff_context: int = 3  # unchanged lines around each change in printed diffs
    empties_link: bool = False  # the update empties a file through the user's symlink
    label: str = ""  # shown instead of path, for a target refused before xa knew where it is

    @property
    def action(self) -> str:
        if self.refused:
            return "refused"
        if self.old == self.new:
            return "unchanged"
        if self.old is None:
            return "create"
        if self.new is None:
            return "delete"
        return "update"


class TargetChanged(XaError):
    """The target is no longer what planning read."""


def read_target(tp: TargetPlan, show: Callable[[Path], str], root: Path, also: Iterable[Path] = ()) -> TextDoc | None:
    """Fill tp.old from the existing file, or set tp.refused when xa must not touch it.

    A file symlink may point into root or into any folder in also (the other
    places the command may write); both sides are compared as real paths.
    Returns the parsed document; None when the file is absent or refused.
    """
    blocker = parent_problem(tp.path)
    if blocker is not None:
        tp.refused = f"{show(blocker)} is not a folder"
        return None
    if not os.path.lexists(tp.path):
        return None
    if os.path.islink(tp.path):
        real = Path(os.path.realpath(tp.path))
        if not any(is_within(real, folder, resolve=True) for folder in (root, *also)):
            tp.refused = f"is a symlink to {show(real)}, outside {show(root)}"
            return None
    problem = replace_problem(tp.path)
    if problem is not None:
        tp.refused = problem
        return None
    tp.old = tp.path.read_bytes()
    try:
        return TextDoc.from_bytes(tp.old, show(tp.path))
    except XaError as exc:
        tp.refused = str(exc)
        return None


_DONE = {"create": "created", "update": "updated", "delete": "deleted"}
_WOULD = {"create": "would create", "update": "would update", "delete": "would delete", "unchanged": "unchanged"}
_DETAIL_DONE = {"add": "added", "replace": "replaced", "prune": "pruned"}
_DETAIL_WOULD = {"add": "would add", "replace": "would replace", "prune": "would prune"}


def _verb(tp: TargetPlan, action: str, remove: bool, verbs: dict[str, str], emptied: str, removed: str) -> str:
    if action == "update" and tp.empties_link:
        return emptied
    if action == "update" and remove:
        return removed
    return verbs[action]


def _current(path: Path) -> bytes | None:
    return path.read_bytes() if os.path.lexists(path) else None


def _apply(tp: TargetPlan, scope: Scope) -> Path | None:
    # Someone may have edited the file since planning read it: never overwrite that.
    if _current(tp.path) != tp.old:
        raise TargetChanged("the file changed after xa read it; run the command again", 1)
    if tp.new is None:
        return scope.delete(tp.path)
    return scope.write(tp.path, tp.new, tp.file_mode)


def _reason(exc: Exception) -> str:
    return exc.oneline() if isinstance(exc, XaError) else str(exc)


def _diff_lines(tp: TargetPlan, shown: str, show_secrets: bool) -> list[str]:
    lines = render_diff(tp.old, tp.new, shown, context=tp.diff_context)
    if tp.mask is None or show_secrets:
        return lines
    masked = render_diff(tp.old, tp.new, shown, tp.mask, context=tp.diff_context)
    if masked == lines:
        return masked
    if not masked:  # the files differ only in hidden values
        return [ONLY_HIDDEN_NOTE]
    body = masked[2:]  # after the ---/+++ lines
    notes = [SECRET_NOTE] if any("***" in line for line in body) else []
    if any(HIDDEN_LINE in line for line in body):
        notes.append(HIDDEN_NOTE)
    return [*masked, *notes]


def process_targets(
    targets: list[TargetPlan],
    scope: Scope,
    show: Callable[[Path], str],
    show_backup: Callable[[Path], str],
    *,
    dry_run: bool = False,
    check: bool = False,
    remove: bool = False,
    show_secrets: bool = False,
) -> bool:
    """Print each target's state; write unless dry_run or check. True if anything failed."""
    failed = False
    for tp in targets:
        shown = tp.label or show(tp.path)
        action = tp.action
        if action == "refused":
            failed = True
            say(f"{tp.name:<8} {shown}: refused: {tp.refused}")
        elif check or dry_run:
            stale = action != "unchanged"
            failed = failed or (check and stale)
            verb = _verb(tp, action, remove, _WOULD, "would empty it (keep the symlink)", "would remove the xa block")
            prefix = "out of date, " if check and stale else ""
            say(f"{tp.name:<8} {shown}: {prefix}{verb}")
            say(*(f"  {_DETAIL_WOULD[kind]}: {name}" for kind, name in tp.details))
            if dry_run:
                say(*_diff_lines(tp, shown, show_secrets))
        elif action == "unchanged":
            say(f"{tp.name:<8} {shown}: unchanged")
        else:
            try:
                saved = _apply(tp, scope)
            except TargetChanged as exc:
                failed = True
                say(f"{tp.name:<8} {shown}: refused: {exc}")
            except (OSError, XaError) as exc:
                failed = True
                say(f"{tp.name:<8} {shown}: failed: {_reason(exc)}")
            else:
                verb = _verb(tp, action, remove, _DONE, "emptied (kept the symlink)", "removed the xa block")
                note = f" (backup: {show_backup(saved)})" if saved else ""
                say(f"{tp.name:<8} {shown}: {verb}{note}")
                say(*(f"  {_DETAIL_DONE[kind]}: {name}" for kind, name in tp.details))
        say(*(f"warning: {warning}" for warning in tp.warnings))
    return failed
