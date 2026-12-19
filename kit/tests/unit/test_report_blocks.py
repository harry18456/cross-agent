from __future__ import annotations

import json
import os

import pytest

from xa import blocks, report
from xa.report import Finding, format_findings, has_errors, render_diff, summarize

# --- findings ---------------------------------------------------------------------


def test_finding_to_dict_has_level_code_message_fix():
    f = Finding("warning", "x-code", "Something.", "Do this.")
    assert f.to_dict() == {"level": "warning", "code": "x-code", "message": "Something.", "fix": "Do this."}
    json.dumps(f.to_dict())


def test_finding_rejects_unknown_level():
    with pytest.raises(ValueError):
        Finding("fatal", "x", "m")


def test_format_findings_shows_level_code_and_fix():
    lines = format_findings([Finding("error", "a-b", "Broken.", "Fix it."), Finding("info", "c", "Note.")])
    assert lines == ["error   a-b: Broken.", "        fix: Fix it.", "info    c: Note."]
    assert format_findings([]) == ["No problems found."]


def test_summarize_and_has_errors():
    findings = [Finding("error", "a", "m"), Finding("warning", "b", "m"), Finding("warning", "c", "m")]
    assert summarize(findings) == "1 error, 2 warnings, 0 info"
    assert has_errors(findings)
    assert not has_errors(findings[1:])


def test_render_diff_marks_new_and_removed_files():
    created = render_diff(None, b"a\nb\n", "x.md")
    assert "--- /dev/null" in created and "+++ b/x.md" in created and "+a" in created
    removed = render_diff(b"a\n", None, "x.md")
    assert "+++ /dev/null" in removed and "-a" in removed
    assert render_diff(b"same\n", b"same\n", "x.md") == []


def test_render_diff_notes_missing_final_newline():
    out = render_diff(b"a", b"a\nb\n", "x.md")
    assert "\\ No newline at end of file" in out


def test_render_diff_lines_have_no_line_breaks():
    out = render_diff(b"a\r\nb\r\n", b"a\r\nc\r\n", "x.md")
    assert "-b" in out and "+c" in out
    assert not any("\n" in line or "\r" in line for line in out)


def test_render_diff_can_transform_both_sides():
    out = render_diff(b"secret=1\n", b"secret=2\n", "x", transform=lambda t: t.replace("1", "*").replace("2", "*"))
    assert out == []


# --- blocks -------------------------------------------------------------------------

BEGIN = "<!-- b -->"
END = "<!-- e -->"


def find(text):
    return blocks.find_block(text, lambda s: s == BEGIN, lambda s: s == END, "test")


def test_find_block_none_without_markers():
    assert find("plain\ntext\n") is None


def test_find_block_span_covers_marker_lines():
    text = "a\n<!-- b -->\nx\n<!-- e -->\nz\n"
    span = find(text)
    assert text[span.start : span.end] == "<!-- b -->\nx\n<!-- e -->"
    assert text[span.end_nl :] == "z\n"


@pytest.mark.parametrize(
    "text",
    [
        "<!-- b -->\nx\n",
        "x\n<!-- e -->\n",
        "<!-- e -->\n<!-- b -->\n",
        "<!-- b -->\n<!-- e -->\n<!-- b -->\n<!-- e -->\n",
    ],
)
def test_find_block_rejects_broken_markers(text):
    with pytest.raises(blocks.MarkerError):
        find(text)


def test_replace_block_keeps_outside_bytes():
    text = "head\r\n\r\n<!-- b -->\r\nold\r\n<!-- e -->\r\ntail  \r\n"
    out = blocks.replace_block(text, find(text), "<!-- b -->\r\nnew\r\n<!-- e -->")
    assert out == "head\r\n\r\n<!-- b -->\r\nnew\r\n<!-- e -->\r\ntail  \r\n"


def test_append_block_adds_one_blank_line():
    assert blocks.append_block("", "B", "\n") == "B\n"
    assert blocks.append_block("a\n", "B", "\n") == "a\n\nB\n"
    assert blocks.append_block("a", "B", "\r\n") == "a\r\n\r\nB\r\n"


def test_strip_block_round_trips_append():
    original = "keep me\nplease\n"
    added = blocks.append_block(original, "<!-- b -->\nx\n<!-- e -->", "\n")
    assert blocks.strip_block(added, find(added)) == original


def test_strip_block_in_the_middle():
    text = "a\n\n<!-- b -->\nx\n<!-- e -->\nc\n"
    assert blocks.strip_block(text, find(text)) == "a\nc\n"


def test_strip_block_at_start_of_file():
    text = "<!-- b -->\nx\n<!-- e -->\n"
    assert blocks.strip_block(text, find(text)) == ""



def test_a_finding_path_gets_its_own_line():
    # Round 4 addendum 2, S1: a path the user handles by hand is never part of a command.
    f = Finding("warning", "x-code", "Something.", "Delete it yourself:", path="C:/a b/$(x)")
    assert format_findings([f]) == ["warning x-code: Something.", "        fix: Delete it yourself:", "             C:/a b/$(x)"]
    assert f.to_dict()["path"] == "C:/a b/$(x)"
    assert "path" not in Finding("info", "y", "m").to_dict()


# --- batch 4, L7: names in another case ---------------------------------------------------------


def test_spelling_findings_name_the_twin_when_both_spellings_exist(tmp_path, monkeypatch):
    # Only a case-sensitive file system (Linux) holds both; Windows and macOS keep one.
    real_listdir = os.listdir

    def listdir(path):
        return ["AGENTS.md", "agents.md"] if path == tmp_path else real_listdir(path)

    monkeypatch.setattr(report.os, "listdir", listdir)
    found = report.spelling_findings("agents-md-case", tmp_path, "", "AGENTS.md", "the tools do not read it")
    assert [f.code for f in found] == ["agents-md-case"]
    assert "agents.md and AGENTS.md differ only in case" in found[0].message
    assert found[0].fix == "Merge agents.md into AGENTS.md and delete it."


def test_spelling_findings_ignore_a_folder_that_cannot_be_listed(tmp_path):
    assert report.spelling_findings("skill-md-case", tmp_path / "missing", "x", "SKILL.md", "y") == []
