"""xa init, instruction files: start from whichever file the project has (docs/decisions/0012).

AGENTS.md holds the project's own text. CLAUDE.md is the line @AGENTS.md plus the blocks that
other tools manage in it. Such a block stays in its file: its tool looks for it there.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from xa import gitignore
from xa.blocks import append_block
from xa.fsutil import (
    TextDoc,
    XaError,
    ensure_within,
    is_link,
    link_target_display,
    normalize_newlines,
    replace_problem,
    split_lines,
    to_newline,
)
from xa.markdown import imported_paths, outside_fences

AGENTS = "AGENTS.md"
CLAUDE = "CLAUDE.md"
OTHER_SOURCES = ("GEMINI.md", ".github/copilot-instructions.md")
POINTER = f"@{AGENTS}"
POINTER_PATHS = frozenset({AGENTS, f"./{AGENTS}"})
HANDOFF = "HANDOFF.md"
HANDOFF_HEADING = "## Handoff between agents"
FOR_CLAUDE_ONLY = f"put the line {POINTER} at the top of {CLAUDE}"

_HANDOFF_RULE = re.compile(r"^\d+\. (.*HANDOFF\.md.*)$", re.MULTILINE)
_COMMENT_LINE = re.compile(r"^ {0,3}<!--((?:(?!-->).)*)-->\s*$")
_MARKER = re.compile(r"\s*([^\s:_-].*?)[\s:_-](START|BEGIN|END)\b", re.IGNORECASE)


def handoff_section(template: str) -> str:
    """The rules about HANDOFF.md in the AGENTS.md template, under their own heading ("" when it has none)."""
    rules = _HANDOFF_RULE.findall(normalize_newlines(template))
    return "\n".join([HANDOFF_HEADING, "", *(f"{n}. {rule}" for n, rule in enumerate(rules, 1))]) if rules else ""


# --- one file -------------------------------------------------------------------------


@dataclass
class Parts:
    own: str  # what is not in a managed block, without blank lines at both ends or a last line end
    blocks: list[tuple[str, str]]  # (name, text from marker to marker) of each managed block
    pointer: bool  # the own text imports AGENTS.md

    @property
    def lines(self) -> list[str]:
        """The own lines, without blank lines and line ends."""
        return _filled(self.own)


def _filled(text: str) -> list[str]:
    return [line.rstrip("\r\n") for line in split_lines(text) if line.strip()]


def _marker(line: str) -> tuple[str, bool] | None:
    """(name, True for an end marker) when the whole line is a managed-block marker."""
    comment = _COMMENT_LINE.match(line)
    found = _MARKER.match(comment[1]) if comment else None
    return (found[1].rstrip(" \t:_-"), found[2].upper() == "END") if found else None


def _managed(lines: list[str]) -> list[tuple[str, int, int]]:
    """(name, first line, last line) of each managed block: a start marker, then the end marker of that name.

    A start marker that is followed by another start of the same name, or by no end, is ordinary text.
    """
    markers = [(index, *found) for index in outside_fences(lines) if (found := _marker(lines[index])) is not None]
    out = []
    position = 0
    while position < len(markers):
        first, name, is_end = markers[position]
        position += 1
        same = next((k for k in range(position, len(markers)) if markers[k][1].casefold() == name.casefold()), None)
        if not is_end and same is not None and markers[same][2]:
            out.append((name, first, markers[same][0]))
            position = same + 1
    return out


def split_parts(text: str) -> Parts:
    """Split a file's text into its own content and the blocks that other tools manage."""
    lines = split_lines(text)
    blocks = []
    dropped: set[int] = set()
    for name, first, last in _managed(lines):
        blocks.append((name, "".join(lines[first : last + 1]).rstrip("\r\n")))
        blank_before = first > 0 and not lines[first - 1].strip()
        dropped.update(range(first - blank_before, last + 1))
    own = [line for index, line in enumerate(lines) if index not in dropped]
    pointer = not POINTER_PATHS.isdisjoint(imported_paths("".join(own)))
    if pointer:
        own = [line for line in own if line.strip().removeprefix("@") not in POINTER_PATHS]
    while own and not own[0].strip():
        own.pop(0)
    while own and not own[-1].strip():
        own.pop()
    return Parts("".join(own).rstrip("\r\n"), blocks, pointer)


@dataclass
class _File:
    rel: str
    doc: TextDoc
    parts: Parts

    @property
    def shown(self) -> str:
        return f"{self.rel} ({_count(len(self.parts.lines), 'line')})"


def _read(project: Path, rel: str) -> _File | None:
    path = project / rel
    if not os.path.lexists(path):
        return None
    ensure_within(path, project, resolve=True, verb="read")
    if not os.path.isfile(path):
        raise XaError(f"{rel} exists but is not a regular file")
    doc = TextDoc.read(path, rel)
    return _File(rel, doc, split_parts(doc.text))


def one_file(project: Path) -> bool:
    """CLAUDE.md and AGENTS.md are the same file: one of them is a link to the other."""
    try:
        return os.path.samefile(project / CLAUDE, project / AGENTS)
    except OSError:
        return False


def link_as_text(rel: str, text: str) -> str | None:
    """Why xa leaves rel (CLAUDE.md or AGENTS.md) alone when it holds only the name of the other one."""
    if text.strip().removeprefix("./") not in (AGENTS, CLAUDE):
        return None
    return (
        f"{rel} holds only the text {text.strip()}. Git writes a symlink like that when core.symlinks is off, and any "
        f"other text there breaks the link for everyone else. Turn core.symlinks on and check the file out again; "
        f"if it is no symlink in git, replace it yourself"
    )


def claude_reads_agents(project: Path) -> bool:
    """The project's own CLAUDE.md is AGENTS.md, or imports it."""
    if one_file(project):
        return True
    try:
        claude = _read(project, CLAUDE)
    except (OSError, XaError):
        return False
    return claude is not None and claude.parts.pointer


def agents_text(project: Path) -> str:
    """The text of AGENTS.md, "" when there is no such file or xa cannot read it."""
    try:
        agents = _read(project, AGENTS)
    except (OSError, XaError):
        return ""
    return agents.doc.text if agents is not None else ""


def is_private(project: Path, rel: str) -> bool:
    """git ignores rel but not AGENTS.md, so text that goes from one to the other goes into git."""
    return gitignore.is_ignored(project, rel) and not gitignore.is_ignored(project, AGENTS)


# --- the plan ---------------------------------------------------------------------------


@dataclass
class Change:
    rel: str
    data: bytes
    what: str = ""  # a summary: line counts and block names, never file content


@dataclass
class Plan:
    changes: list[Change]  # to write in this order, so that a failure in between loses nothing
    left: list[str]  # files that stay as they are, with the reason


def _count(number: int, what: str) -> str:
    return f"{number} {what}" + ("" if number == 1 else "s")


def _join(pieces: list[str], newline: str) -> str:
    return (newline * 2).join(pieces) + newline


def _kept(parts: Parts) -> str:
    names = ", ".join(name for name, _text in parts.blocks)
    return f"; kept {_count(len(parts.blocks), 'managed block')}: {names}" if names else ""


def _with_content_of(source: _File, agents: _File | None, section: str) -> Change:
    """AGENTS.md with the own content of source, then the handoff rules, then the blocks it already had."""
    # An AGENTS.md without a line break shows no newline style: take the one of the source.
    doc = agents.doc if agents is not None and "\n" in agents.doc.text else source.doc
    own = source.parts.own
    if doc.newline != source.doc.newline:
        own = to_newline(normalize_newlines(own), doc.newline)
    blocks = [text for _name, text in agents.parts.blocks] if agents is not None else []
    what = f"{_count(len(source.parts.lines), 'line')} from {source.rel}"
    if section and not any(HANDOFF in piece for piece in (own, *blocks)):
        blocks.insert(0, to_newline(section, doc.newline))
        what += ", then the handoff rules"
    what += _kept(agents.parts) if agents is not None else ""
    return Change(AGENTS, doc.encode(_join([own, *blocks], doc.newline)), what)


def _with_handoff_rules(agents: _File, section: str) -> Change:
    doc = agents.doc
    text = append_block(doc.text, to_newline(section, doc.newline), doc.newline)
    return Change(AGENTS, doc.encode(text), "added the handoff rules at the end")


def _only_the_pointer(claude: _File) -> Change:
    text = _join([POINTER, *(block for _name, block in claude.parts.blocks)], claude.doc.newline)
    return Change(CLAUDE, claude.doc.encode(text), f"now the line {POINTER}{_kept(claude.parts)}")


def _stop(first: _File, second: _File, why: str, merge: str) -> XaError:
    return XaError(f"{first.shown} and {second.shown} {why}. Paste this to any agent:", details=[merge])


def _private(rel: str, shared: bool) -> XaError:
    """shared: AGENTS.md has text of its own, so it is no copy that git could ignore as well."""
    ways = [f"keep the text for Claude Code only: {FOR_CLAUDE_ONLY};"] if rel == CLAUDE else []
    ways += [] if shared else [f"keep the text out of git: add {AGENTS} to .gitignore too;"]
    ways += [f"let git have the text: delete the rule that ignores {rel}."]
    why = f"git ignores {rel} but not {AGENTS}, so its text may be private, and xa did not copy it"
    return XaError(f"{why}. Choose one, then run xa init again:", details=ways)


def _other_source(project: Path) -> _File | None:
    """GEMINI.md or Copilot's file, for a project without AGENTS.md and CLAUDE.md."""
    found = [f for rel in OTHER_SOURCES if (f := _read(project, rel)) is not None and f.parts.own]
    if len(found) > 1:
        merge = f"Merge {found[0].rel} and {found[1].rel} into {AGENTS}."
        merge += " Keep every rule. Where two rules disagree, ask me."
        raise _stop(found[0], found[1], f"both exist, so xa did not create {AGENTS}", merge)
    return found[0] if found else None


def _check_replaceable(project: Path, rel: str) -> None:
    path = project / rel
    if not os.path.lexists(path):
        return
    if rel == CLAUDE and is_link(path):
        # Another name may lead to that file too: the one line would replace the text there.
        raise XaError(f"{rel} is a symlink to {link_target_display(path, project)}; xa does not rewrite that file")
    problem = replace_problem(path)
    if problem is not None:
        raise XaError(f"{rel} {problem}")


def plan(project: Path, template: bytes) -> Plan:
    """What xa init does with the instruction files. Raises XaError when it must leave them alone.

    template: the AGENTS.md for a project that has no instruction file yet.
    """
    if one_file(project):
        return Plan([], [f"{CLAUDE} and {AGENTS} (one file)"])
    agents, claude = _read(project, AGENTS), _read(project, CLAUDE)
    for file in (claude, agents):
        problem = link_as_text(file.rel, file.doc.text) if file is not None else None
        if problem is not None:
            raise XaError(problem)
    template_text = template.decode("utf-8")
    section = handoff_section(template_text)
    # Before decision 0012 xa init left the template next to CLAUDE.md. Nobody wrote anything in it yet.
    has_own = agents is not None and agents.parts.lines not in ([], _filled(template_text))
    if claude is None:
        source = _other_source(project) if agents is None else None
    else:
        source = claude if claude.parts.own and not claude.parts.pointer else None

    # The same content plus the handoff rules is what a run leaves that could not write CLAUDE.md.
    same = (source.parts.lines, source.parts.lines + _filled(section)) if source is not None else ()
    if source is not None and (agents is None or agents.parts.lines not in same) and is_private(project, source.rel):
        raise _private(source.rel, has_own)

    changes: list[Change] = []
    left: list[str] = []
    if source is not None and not has_own:
        changes.append(_with_content_of(source, agents, section))
    elif agents is None:
        changes.append(Change(AGENTS, template))
    else:
        if source is not None and agents.parts.lines not in same:
            merge = f"Merge {CLAUDE} into {AGENTS}. Keep every rule. Where two rules disagree, ask me."
            merge += f" Then make {CLAUDE} a single line: {POINTER}"
            names = ", ".join(name for name, _text in source.parts.blocks)
            merge += f" (keep its managed blocks below that line: {names})" if names else ""
            raise _stop(source, agents, "differ, so xa changed neither", merge)
        if section and HANDOFF not in agents.doc.text:
            changes.append(_with_handoff_rules(agents, section))
        else:
            left.append(f"{AGENTS} (already exists)")
    if claude is not None and claude.parts.pointer:
        left.append(f"{CLAUDE} (already imports {AGENTS})")
    elif claude is not None:
        changes.append(_only_the_pointer(claude))
    for change in changes:
        _check_replaceable(project, change.rel)
    return Plan(changes, left)
