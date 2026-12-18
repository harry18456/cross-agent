"""Generated blocks between a begin and an end marker line inside a user file.

Everything outside the block is kept byte for byte.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from xa.fsutil import XaError, split_lines


class MarkerError(XaError):
    """Markers are unpaired, duplicated or out of order."""


@dataclass
class Span:
    start: int  # first character of the begin-marker line
    end: int  # just after the end-marker text (before its line break)
    end_nl: int  # just after the end-marker line break


def find_block(
    text: str,
    is_begin: Callable[[str], bool],
    is_end: Callable[[str], bool],
    label: str,
) -> Span | None:
    """Locate the block. None when there are no markers at all."""
    begins: list[tuple[int, int, int]] = []
    ends: list[tuple[int, int, int]] = []
    pos = 0
    for line in split_lines(text):
        content = line.rstrip("\r\n")
        stripped = content.strip()
        if is_begin(stripped):
            begins.append((pos, pos + len(content), pos + len(line)))
        elif is_end(stripped):
            ends.append((pos, pos + len(content), pos + len(line)))
        pos += len(line)
    if not begins and not ends:
        return None
    if len(begins) != 1 or len(ends) != 1:
        raise MarkerError(
            f"expected exactly one {label} begin marker and one end marker, "
            f"found {len(begins)} begin and {len(ends)} end"
        )
    if ends[0][0] < begins[0][0]:
        raise MarkerError(f"the {label} end marker comes before the begin marker")
    return Span(start=begins[0][0], end=ends[0][1], end_nl=ends[0][2])


def replace_block(text: str, span: Span, block: str) -> str:
    return text[: span.start] + block + text[span.end :]


def append_block(text: str, block: str, newline: str) -> str:
    """Append block at the end, separated from existing content by one blank line."""
    if text == "":
        return block + newline
    if not text.endswith("\n"):
        text += newline
    return text + newline + block + newline


def strip_block(text: str, span: Span) -> str:
    """Remove the block and the blank line right before it."""
    before = text[: span.start]
    lines = split_lines(before)
    if lines and lines[-1].strip() == "":
        before = before[: -len(lines[-1])]
    return before + text[span.end_nl :]
