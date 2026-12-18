"""All output goes through xa.output, which hides raw control characters."""

from __future__ import annotations

import json

from xa import output


def test_say_prints_each_argument_as_one_line(capsys):
    output.say("first", "second")
    assert capsys.readouterr().out == "first\nsecond\n"


def test_say_without_arguments_prints_nothing(capsys):
    output.say()
    output.say(*[])
    assert capsys.readouterr().out == ""
    output.say("")
    assert capsys.readouterr().out == "\n"


def test_say_escapes_control_characters_inside_a_line(capsys):
    output.say("name\x1b[31m red\nfake: line\r\t\x00\x7f\x85")
    out = capsys.readouterr().out
    assert out == "name\\x1b[31m red\\x0afake: line\\x0d\t\\x00\\x7f\\x85\n"


def test_say_keeps_tabs(capsys):
    # Round 3, item 13: a TAB cannot forge a line or a terminal code; diffs and tables keep it.
    output.say("a\tb", "\tindented")
    assert capsys.readouterr().out == "a\tb\n\tindented\n"


def test_say_keeps_printable_unicode(capsys):
    output.say("中文 ü — ok")
    assert capsys.readouterr().out == "中文 ü — ok\n"


def test_say_can_write_to_stderr(capsys):
    output.say("problem", err=True)
    captured = capsys.readouterr()
    assert captured.err == "problem\n" and captured.out == ""


def test_emit_json_never_prints_raw_control_characters(capsys):
    output.emit_json({"name": "a\x1bb\nc"})
    out = capsys.readouterr().out
    assert "\x1b" not in out
    assert json.loads(out) == {"name": "a\x1bb\nc"}
