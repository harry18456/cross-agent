"""xa sync: copy one shared instruction file into each tool's user-level file.

file mode  - the whole target file is generated and starts with an xa header.
block mode - only the text between two markers is generated; the rest of the
             file belongs to the user and is kept byte for byte.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from xa.blocks import MarkerError, append_block, find_block, replace_block, strip_block
from xa.fsutil import (
    Backup,
    Scope,
    TextDoc,
    XaError,
    expand_home,
    home_display,
    is_within,
    normalize_newlines,
    same_folder,
    same_path,
    split_lines,
    to_newline,
)
from xa.homes import DirProblem, UserDirs, extra_roots
from xa.markdown import (
    find_references,
    import_path,
    inline_references,
    network_reference,
    starts_with_frontmatter,
)
from xa.output import say
from xa.targets import TargetPlan, process_targets, read_target

SOURCE_REL = Path(".agents") / "instructions" / "shared.md"
CLAUDE_RULE = Path("rules") / "xa-shared.md"  # relative to Claude Code's settings folder (UserDirs.claude)
CLAUDE_TARGET = Path(".claude") / CLAUDE_RULE  # where that is by default: relative to home
TARGET_NAMES = ("claude", "codex", "agy", "copilot")
# Targets that a folder variable moves (see homes), and how they are shown when it is unusable.
TARGET_LABELS = {
    "claude": "$CLAUDE_CONFIG_DIR/rules/xa-shared.md",
    "codex": "$CODEX_HOME/AGENTS.md",
    "copilot": "$COPILOT_HOME/copilot-instructions.md",
}
FILE_MODE_TARGETS = frozenset({"claude"})  # the others are block mode
SIZE_LIMITS = {
    "codex": (32 * 1024, "over 32 KiB; Codex stops reading instructions past 32 KiB in total"),
    "agy": (24_000, "over 24,000 bytes; agy truncates instruction files past that size"),
}
HEADER_PREFIX = "<!-- xa:generated"
BEGIN_PREFIX = "<!-- xa:shared:begin"
END_MARKER = "<!-- xa:shared:end -->"
CODEX_OVERRIDE = "AGENTS.override.md"
_HEADER_SOURCE = re.compile(r"^<!-- xa:generated source=(.+) — edit the source, then run: xa sync -->$")
_BEGIN_SOURCE = re.compile(r"^<!-- xa:shared:begin \(generated from (.+); edit the source, then run: xa sync\) -->$")


class SourceMissing(XaError):
    """The shared source file does not exist."""


def header_line(source_display: str) -> str:
    return f"{HEADER_PREFIX} source={source_display} — edit the source, then run: xa sync -->"


def begin_line(source_display: str) -> str:
    return f"{BEGIN_PREFIX} (generated from {source_display}; edit the source, then run: xa sync) -->"


def _is_begin(line: str) -> bool:
    return line.startswith(BEGIN_PREFIX) and line.endswith("-->")


def _is_end(line: str) -> bool:
    return line == END_MARKER


def has_block(data: bytes | None) -> bool:
    """True when the file has an xa block, found the way xa sync finds it (see _is_begin).

    A begin marker edited by hand still counts (xa doctor must agree with xa sync).
    """
    if not data:
        return False
    return any(_is_begin(line.strip()) for line in split_lines(data.decode("utf-8-sig", "replace")))


def target_paths(dirs: UserDirs) -> dict[str, Path]:
    """Where each target is. A target whose folder variable is unusable is left out: see target_problem."""
    found = {
        "claude": dirs.claude / CLAUDE_RULE if dirs.claude is not None else None,
        "codex": dirs.codex / "AGENTS.md" if dirs.codex is not None else None,
        "agy": dirs.home / ".gemini" / "config" / "AGENTS.md",
        "copilot": dirs.copilot / "copilot-instructions.md" if dirs.copilot is not None else None,
    }
    return {name: path for name, path in found.items() if path is not None}


def target_problem(dirs: UserDirs, name: str) -> DirProblem | None:
    """Why the target has no usable folder (an unusable CLAUDE_CONFIG_DIR, CODEX_HOME or COPILOT_HOME)."""
    return dirs.problem(name) if name in TARGET_LABELS else None


def claude_rules(dirs: UserDirs) -> Path | None:
    """The folder Claude Code reads xa-shared.md from: its @ paths start there."""
    return dirs.claude / CLAUDE_RULE.parent if dirs.claude is not None else None


def _root_for(path: Path, dirs: UserDirs) -> Path:
    for folder, _label in extra_roots(dirs):
        if is_within(path, folder):
            return folder
    return dirs.home


@dataclass
class SyncPlan:
    home: Path
    source_display: str
    targets: list[TargetPlan]


def parse_only(value: str | None) -> list[str]:
    if value is None:
        return list(TARGET_NAMES)
    names = [part.strip() for part in value.split(",")]
    unknown = [n for n in names if n not in TARGET_NAMES]
    if not names or unknown:
        raise XaError(f"--only takes a comma list of: {', '.join(TARGET_NAMES)} (got {value!r})")
    return [n for n in TARGET_NAMES if n in names]


def load_source(path: Path, home: Path, rules: Path | None) -> str:
    """Return the source text (LF, ends with a newline).

    rules: the folder Claude Code reads the copy from (None: unknown, as
    CLAUDE_CONFIG_DIR is unusable; inline @ paths are then not looked up).
    """
    shown = home_display(path, home)
    if not path.is_file():
        raise SourceMissing(
            f"source {shown} not found. Write the instructions all tools should share "
            f"there, or pass --source FILE."
        )
    text = normalize_newlines(TextDoc.read(path, shown).text)
    if starts_with_frontmatter(text):
        raise XaError(
            f"source {shown} starts with YAML frontmatter; each tool treats frontmatter "
            f"differently, so remove it."
        )
    for line in split_lines(text):
        stripped = line.strip()
        if stripped.startswith(HEADER_PREFIX) or _is_begin(stripped) or _is_end(stripped):
            raise XaError(f"source {shown} contains an xa marker line; remove it: {stripped}")
    imports = list(find_references(text))
    # Claude Code reads the copy in <claude>/rules/, so relative paths start there.
    for number, target in inline_references(text):
        if network_reference(target, home):  # never open it: see is_network_path
            imports.append(
                (number, f"@{target} (a network location: xa does not open it, and Claude Code would try to import it)")
            )
            continue
        if rules is None:
            continue
        found = import_path(target, rules, home)
        if os.path.isfile(found):  # Claude Code imports files, not folders
            imports.append(
                (number, f"@{target} ({home_display(found, home)} exists, so Claude Code would import it)")
            )
    if imports:
        raise XaError(
            f"source {shown} contains @ imports; Codex never expands them, and Claude and agy use "
            f"different syntax. Write the text itself, or name the file without @:",
            details=[f"line {number}: {what}" for number, what in sorted(imports)],
        )
    if text and not text.endswith("\n"):
        text += "\n"
    return text


def _same_file(a: Path, b: Path) -> bool:
    if same_path(os.path.realpath(a), os.path.realpath(b)):
        return True
    try:
        return os.path.samefile(a, b)  # hard links
    except OSError:
        return False


def codex_override_warning(dirs: UserDirs) -> str | None:
    """Codex reads AGENTS.override.md instead of AGENTS.md when it has content."""
    if dirs.codex is None:
        return None
    path = dirs.codex / CODEX_OVERRIDE
    try:
        data = path.read_bytes()
    except OSError:
        return None
    # Codex trims whitespace (Rust's str::trim) but keeps U+FEFF, so a file holding only a BOM still
    # hides AGENTS.md: keep the BOM here (docs/research/20 section 6.1). str.strip() drops nearly the
    # same characters as trim (it also drops U+001C to U+001F). Bytes that are not UTF-8 count as
    # content: warn rather than stay silent.
    if not data.decode("utf-8", "replace").strip():
        return None
    return (
        f"{home_display(path, dirs.home)} exists and is not empty; Codex reads it instead of AGENTS.md, "
        f"so the xa block in AGENTS.md has no effect there"
    )


def _plan_file_mode(tp: TargetPlan, doc: TextDoc | None, source: str | None, shown: str, remove: bool) -> None:
    # An empty file (or only a BOM and blank lines) holds nothing of the user's,
    # for example what `xa sync --remove` leaves behind a symlink.
    empty = doc is not None and doc.text.strip() == ""
    if doc is not None and not empty:
        first = split_lines(doc.text)[0].strip()
        if not first.startswith(HEADER_PREFIX):
            tp.refused = (
                "this file was not generated by xa (no xa header on the first line); "
                "move its content into the source, delete it, then run xa sync"
            )
            return
    if remove:
        if empty:
            tp.new = tp.old
        elif os.path.islink(tp.path):
            # A symlink belongs to the user (for example a dotfiles repo): keep
            # it, and empty the file through it, as Scope.write does.
            tp.new, tp.empties_link = b"", True
        else:
            tp.new = None
        return
    content = f"{header_line(shown)}\n\n{source}"
    tp.new = doc.encode(to_newline(content, doc.newline)) if doc else content.encode("utf-8")


def _plan_block_mode(tp: TargetPlan, doc: TextDoc | None, source: str | None, shown: str, remove: bool) -> None:
    span = None
    if doc is not None:
        try:
            span = find_block(doc.text, _is_begin, _is_end, "xa:shared")
        except MarkerError as exc:
            tp.refused = f"{exc}; fix or delete the markers by hand"
            return
    if remove:
        if doc is None or span is None:
            tp.new = tp.old
            return
        rest = strip_block(doc.text, span)
        if rest.strip() != "":
            tp.new = doc.encode(rest)
        elif os.path.islink(tp.path):  # never delete a user's symlink; empty the file through it
            tp.new, tp.empties_link = b"", True
        else:
            tp.new = None
        return
    block = f"{begin_line(shown)}\n{source}{END_MARKER}"
    if doc is None:
        tp.new = (block + "\n").encode("utf-8")
        return
    block = to_newline(block, doc.newline)
    text = append_block(doc.text, block, doc.newline) if span is None else replace_block(doc.text, span, block)
    tp.new = doc.encode(text)


def plan_sync(
    home: Path,
    source: Path | None = None,
    only: list[str] | None = None,
    remove: bool = False,
    dirs: UserDirs | None = None,
) -> SyncPlan:
    dirs = dirs or UserDirs.for_home(home)
    home = dirs.home
    src = Path(os.path.abspath(source)) if source else home / SOURCE_REL
    shown = home_display(src, home)
    paths = target_paths(dirs)
    names = only or list(TARGET_NAMES)
    for name in names:
        if name in paths and _same_file(src, paths[name]):
            raise XaError(f"source {shown} is also the {name} target; keep the source in its own file")
    text = None if remove else load_source(src, home, claude_rules(dirs))
    roots = [home, *(folder for folder, _label in extra_roots(dirs))]

    def show(path: Path) -> str:
        return home_display(path, home)

    plan = SyncPlan(home=home, source_display=shown, targets=[])
    for name in names:
        problem = target_problem(dirs, name)
        if problem is not None:
            # The tool does not read its default folder either, so xa writes nowhere for it.
            label = TARGET_LABELS[name]
            refused = f"{problem.message()} {problem.fix()}"
            plan.targets.append(TargetPlan(name=name, path=Path(label), label=label, refused=refused))
            continue
        tp = TargetPlan(name=name, path=paths[name])
        doc = read_target(tp, show, _root_for(tp.path, dirs), roots)
        if not tp.refused:
            planner: Callable[..., None] = _plan_file_mode if name in FILE_MODE_TARGETS else _plan_block_mode
            planner(tp, doc, text, shown, remove)
        limit = SIZE_LIMITS.get(name)
        if limit and tp.new is not None and len(tp.new) > limit[0] and not tp.refused:
            tp.warnings.append(f"{show(tp.path)} would be {len(tp.new):,} bytes, {limit[1]}")
        plan.targets.append(tp)
    return plan


def recorded_sources(dirs: UserDirs) -> dict[str, str]:
    """The source each existing target says it was generated from (as displayed)."""
    found: dict[str, str] = {}
    for name, path in target_paths(dirs).items():
        try:
            lines = split_lines(TextDoc.read(path).text) if os.path.isfile(path) else []
        except (OSError, XaError):
            continue
        if name in FILE_MODE_TARGETS:
            lines, pattern = lines[:1], _HEADER_SOURCE
        else:
            pattern = _BEGIN_SOURCE
        for line in lines:
            match = pattern.match(line.strip())
            if match:
                found[name] = match.group(1)
                break
    return found


def stale_claude_target(dirs: UserDirs) -> Path | None:
    """~/.claude/rules/xa-shared.md when xa wrote it and Claude Code no longer reads it.

    That is when CLAUDE_CONFIG_DIR moves Claude Code's settings folder away from
    ~/.claude (docs/research/22 section 3). xa never deletes the file.
    """
    old = dirs.home / CLAUDE_TARGET
    if dirs.claude is not None and same_folder(dirs.claude, dirs.home / ".claude"):
        return None
    current = target_paths(dirs).get("claude")
    if current is not None and _same_file(old, current):  # <claude>/rules links to ~/.claude/rules
        return None
    try:
        lines = split_lines(TextDoc.read(old).text)[:1] if os.path.isfile(old) else []
    except (OSError, XaError):
        return None
    return old if lines and lines[0].strip().startswith(HEADER_PREFIX) else None


def source_from_display(display: str, home: Path) -> Path:
    """Undo home_display: ~/x becomes <home>/x."""
    return expand_home(display, home)


def run_sync(
    home: Path,
    source: Path | None = None,
    only: str | None = None,
    dry_run: bool = False,
    check: bool = False,
    remove: bool = False,
    dirs: UserDirs | None = None,
) -> int:
    dirs = dirs or UserDirs.for_home(home)
    names = parse_only(only)
    plan = plan_sync(dirs.home, source, names, remove, dirs)
    if not remove:
        say(f"source: {plan.source_display}")
        override = codex_override_warning(dirs) if "codex" in names else None
        if override:
            say(f"warning: {override}")
    scope = Scope.for_home(plan.home, Backup(plan.home), extra=extra_roots(dirs))

    def show(path: Path) -> str:
        return home_display(path, plan.home)

    failed = process_targets(plan.targets, scope, show, show, dry_run=dry_run, check=check, remove=remove)
    return 1 if failed else 0
