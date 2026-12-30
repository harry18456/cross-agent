"""Tiny Markdown helpers: frontmatter parsing and import-reference detection.

The frontmatter parser is deliberately small (no PyYAML). It understands
top-level "key: value" lines, quoted values, plain multi-line values, and the
">" / "|" block scalars. Nested mappings or lists (such as metadata) only
record the key, with value None.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from xa.fsutil import (
    StrPath,
    expand_home,
    is_network_path,
    is_within,
    normalize_newlines,
)

SPEC_FIELDS = ("name", "description", "license", "compatibility", "metadata", "allowed-tools")

_KEY_LINE = re.compile(
    r"""^(?P<key>"[^"]*"|'[^']*'|[^\s#:'"\-][^:]*?)\s*:(?:[ \t]+(?P<rest>.*?))?[ \t]*$"""
)
_BLOCK_INDICATOR = re.compile(r"^(?P<style>[|>])(?P<a>[+-]?)\d?(?P<b>[+-]?)\s*(?:#.*)?$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_LINE_REF = re.compile(r"^@\S")
_AGY_REF = re.compile(r"@\[[^\]\n]*\]\([^)\n]*\)")
_INLINE_REF = re.compile(r"(?<!\S)@([^\s`]+)")
_TRAILING_PUNCTUATION = ".,;:!?)]}>'\""
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
# The word TODO where a value belongs (see todo_lines). TODO.md, TODOs and TODO/ are other words, and a | is a
# table cell only in a line that starts with one. \uff1a is the colon of Chinese text.
_OPEN_TODO = re.compile(
    r"(?:<!--|[:\uff1a]|^\s*(?:[-*+]|\d+[.)])\s|^\s*\|(?:.*(?<!\\)\|)?)\s*`?TODO(?![A-Za-z0-9_/]|[.-][A-Za-z0-9])"
)


@dataclass
class Frontmatter:
    fields: dict[str, str | None] = field(default_factory=dict)
    keys: list[str] = field(default_factory=list)


def _lines(text: str) -> list[str]:
    return normalize_newlines(text.removeprefix("\ufeff")).split("\n")


def starts_with_frontmatter(text: str) -> bool:
    """True when the first line is "---" (a YAML frontmatter opener)."""
    return _lines(text)[0].strip() == "---"


def parse_frontmatter(text: str) -> Frontmatter | None:
    """Parse a leading --- block. None when absent or never closed."""
    lines = _lines(text)
    if lines[0].strip() != "---":
        return None
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() in ("---", "...")), None)
    if end is None:
        return None
    body = lines[1:end]
    result = Frontmatter()
    i = 0
    while i < len(body):
        line = body[i]
        i += 1
        if not line.strip() or line.startswith("#") or line[0] in " \t":
            continue
        match = _KEY_LINE.match(line)
        if not match:
            continue
        cont = []
        while i < len(body) and (not body[i].strip() or body[i][0] in " \t"):
            cont.append(body[i])
            i += 1
        key = match["key"].strip("\"'")
        if key not in result.fields:
            result.keys.append(key)
        result.fields[key] = _value((match["rest"] or "").strip(), cont)
    return result


def handoff_is_open(text: str) -> bool:
    """True when the frontmatter of a handoff file says status: open (xa doctor and xa hook ask this)."""
    fm = parse_frontmatter(text)
    return fm is not None and (fm.fields.get("status") or "").strip().lower() == "open"


def _value(rest: str, cont: list[str]) -> str | None:
    block = _BLOCK_INDICATOR.match(rest)
    if block:
        return _block_scalar(block["style"], cont)
    if rest == "":
        return None  # empty, or a nested mapping / list
    if rest.startswith('"'):
        return _double_quoted(rest)
    if rest.startswith("'"):
        return _single_quoted(rest)
    value = re.sub(r"\s+#.*$", "", rest)
    extra = [c.strip() for c in cont if c.strip()]
    return " ".join([value, *extra]) if extra else value


def _block_scalar(style: str, cont: list[str]) -> str:
    filled = [c for c in cont if c.strip()]
    if not filled:
        return ""
    indent = min(len(c) - len(c.lstrip(" \t")) for c in filled)
    lines = [c[indent:].rstrip() if c.strip() else "" for c in cont]
    while lines and lines[-1] == "":
        lines.pop()
    if style == "|":
        return "\n".join(lines)
    text = ""
    for idx, line in enumerate(lines):
        if idx == 0:
            text = line
        elif line == "":
            text += "\n"
        elif lines[idx - 1] == "":
            text += line
        else:
            text += " " + line
    return text


def _double_quoted(rest: str) -> str:
    i = 1
    while i < len(rest):
        if rest[i] == "\\":
            i += 2
            continue
        if rest[i] == '"':
            try:
                value = json.loads(rest[: i + 1])
            except ValueError:
                return rest[1:i]
            return value if isinstance(value, str) else rest[1:i]
        i += 1
    return rest[1:]


def _single_quoted(rest: str) -> str:
    out = []
    i = 1
    while i < len(rest):
        if rest[i] == "'":
            if rest[i + 1 : i + 2] == "'":
                out.append("'")
                i += 2
                continue
            break
        out.append(rest[i])
        i += 1
    return "".join(out)


def outside_fences(lines: list[str]) -> list[int]:
    """The indexes of the lines outside fenced code blocks (the fence lines belong to the block)."""
    out = []
    fence: str | None = None
    for index, line in enumerate(lines):
        opener = _FENCE.match(line)
        if fence is not None:
            if opener and opener.group(1)[0] == fence[0] and len(opener.group(1)) >= len(fence):
                fence = None
            continue
        if opener:
            fence = opener.group(1)
            continue
        out.append(index)
    return out


def _unfenced_lines(text: str) -> list[tuple[int, str]]:
    """(line number, line) for every line outside fenced code blocks."""
    lines = _lines(text)
    return [(index + 1, lines[index]) for index in outside_fences(lines)]


def todo_lines(text: str) -> list[int]:
    """The numbers of the lines with an open TODO: outside fenced code blocks, the word stands where a value
    belongs. That is the start of an HTML comment, of a table cell or of a list item, or the place after a colon,
    each with or without a backtick before the word.

    TODO in running text ("Never leave TODO comments in the code") is not open.
    """
    return [number for number, line in _unfenced_lines(text) if _OPEN_TODO.search(line)]


def find_references(text: str) -> list[tuple[int, str]]:
    """Lines that Claude Code (@path) or agy (@[label](path)) treat as imports.

    Lines inside fenced code blocks are ignored. Returns (line number, line).
    """
    return [
        (number, line.rstrip())
        for number, line in _unfenced_lines(text)
        if _LINE_REF.match(line) or _AGY_REF.search(line)
    ]


def _blank_code_spans(line: str) -> str:
    """Replace `code spans` with spaces (a span closes with the same number of backticks)."""
    runs = [(m.start(), m.end()) for m in re.finditer(r"`+", line)]
    chars = list(line)
    i = 0
    while i < len(runs):
        start, end = runs[i]
        width = end - start
        close = next((k for k in range(i + 1, len(runs)) if runs[k][1] - runs[k][0] == width), None)
        if close is None:
            i += 1
            continue
        for pos in range(start, runs[close][1]):
            chars[pos] = " "
        i = close + 1
    return "".join(chars)


def import_path(target: str, base: StrPath, home: StrPath) -> Path:
    """The file Claude Code imports for @target written in a file in folder base.

    Claude starts relative paths at the folder of the file that holds the
    import; a leading ~/ means home.
    """
    path = expand_home(target, home)
    return path if path.is_absolute() else Path(base) / path


def network_reference(target: str, home: StrPath) -> bool:
    """@target names a network location by itself (see fsutil.is_network_path).

    Only the text counts, and what a leading ~ expands to when that leaves home
    (~///host/share is //host/share). Where the file that holds the mention is
    does not count: a relative path or ~/path in a project or home on a share
    (\\\\wsl.localhost\\...) stays on that share, which the user chose.
    """
    if is_network_path(target):
        return True
    expanded = expand_home(target, home)
    return is_network_path(expanded) and not is_within(expanded, home)


def inline_references(text: str) -> list[tuple[int, str]]:
    """@path mentions after whitespace, outside code spans and fenced code blocks.

    Claude Code imports such a path when the file exists; callers check that.
    A line that starts with @ is left to find_references. Returns (line number, path).
    """
    found = []
    for number, line in _unfenced_lines(text):
        for match in _INLINE_REF.finditer(_blank_code_spans(line)):
            if match.start() == 0:
                continue
            token = match.group(1).rstrip(_TRAILING_PUNCTUATION)
            if token:
                found.append((number, token))
    return found


def imported_paths(text: str) -> set[str]:
    """Every @path that is surely an import: outside code spans, fenced code blocks and HTML comments.

    The path runs up to the next space, so "@a.md)" is not an import of a.md. inline_references
    is wider: it feeds warnings, and there a path too many does no harm.
    """
    visible = _HTML_COMMENT.sub("", "\n".join(line for _number, line in _unfenced_lines(text)))
    return {m.group(1) for line in visible.split("\n") for m in _INLINE_REF.finditer(_blank_code_spans(line))}
