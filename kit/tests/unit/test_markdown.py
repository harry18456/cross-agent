from __future__ import annotations

import pytest

from xa import markdown
from xa.markdown import (
    find_references,
    parse_frontmatter,
    starts_with_frontmatter,
    todo_lines,
)
from xa.project import default_template_dir

from .helpers import guard_network


def test_parses_simple_fields():
    fm = parse_frontmatter("---\nname: demo\ndescription: Does demo.\n---\n# body\n")
    assert fm is not None
    assert fm.fields == {"name": "demo", "description": "Does demo."}
    assert fm.keys == ["name", "description"]


def test_returns_none_without_frontmatter():
    assert parse_frontmatter("# title\nname: x\n") is None
    assert parse_frontmatter("") is None


def test_returns_none_when_unterminated():
    assert parse_frontmatter("---\nname: demo\n# never closed\n") is None


def test_handles_bom_and_crlf():
    fm = parse_frontmatter("\ufeff---\r\nname: demo\r\ndescription: d\r\n---\r\n")
    assert fm.fields == {"name": "demo", "description": "d"}


def test_folded_block_scalar_joins_lines():
    text = "---\nname: demo\ndescription: >\n  first line\n  second line\nlicense: MIT\n---\n"
    fm = parse_frontmatter(text)
    assert fm.fields["description"] == "first line second line"
    assert fm.fields["license"] == "MIT"


def test_literal_block_scalar_keeps_newlines():
    text = "---\ndescription: |-\n  one\n  two\nname: demo\n---\n"
    fm = parse_frontmatter(text)
    assert fm.fields["description"] == "one\ntwo"
    assert fm.fields["name"] == "demo"


def test_block_scalar_with_blank_line_paragraphs():
    text = "---\ndescription: >\n  a\n  b\n\n  c\nname: x\n---\n"
    assert parse_frontmatter(text).fields["description"] == "a b\nc"


def test_quoted_values_and_colons():
    text = "---\nname: \"demo\"\ndescription: 'It''s: fine'\nurl: https://example.com/x\n---\n"
    fm = parse_frontmatter(text)
    assert fm.fields["name"] == "demo"
    assert fm.fields["description"] == "It's: fine"
    assert fm.fields["url"] == "https://example.com/x"


def test_double_quoted_escapes():
    fm = parse_frontmatter('---\ndescription: "say \\"hi\\"\\n"\n---\n')
    assert fm.fields["description"] == 'say "hi"\n'


def test_nested_metadata_only_records_the_key():
    text = "---\nname: demo\nmetadata:\n  author: someone\n  version: \"1.0\"\ndescription: d\n---\n"
    fm = parse_frontmatter(text)
    assert fm.keys == ["name", "metadata", "description"]
    assert fm.fields["metadata"] is None
    assert "author" not in fm.fields


def test_plain_scalar_continuation_and_comments():
    text = "---\n# a comment\nname: demo # trailing comment\ndescription: long text\n  continues here\n---\n"
    fm = parse_frontmatter(text)
    assert fm.fields["name"] == "demo"
    assert fm.fields["description"] == "long text continues here"


def test_empty_value_is_none():
    fm = parse_frontmatter("---\nname:\ndescription: d\n---\n")
    assert fm.fields["name"] is None


def test_list_values_record_key_only():
    fm = parse_frontmatter("---\nallowed-tools:\n  - Read\n  - Bash\nname: x\n---\n")
    assert fm.keys == ["allowed-tools", "name"]


def test_starts_with_frontmatter():
    assert starts_with_frontmatter("---\nx: 1\n---\n")
    assert starts_with_frontmatter("\ufeff---  \r\nx: 1\r\n")
    assert not starts_with_frontmatter("# Title\n---\n")
    assert not starts_with_frontmatter("")


def test_find_references_detects_both_syntaxes():
    text = "intro\n@docs/style.md\nsee @[guide](docs/guide.md) here\nemail a@b.com\n@ spaced\n"
    refs = find_references(text)
    assert refs == [(2, "@docs/style.md"), (3, "see @[guide](docs/guide.md) here")]


def test_find_references_skips_code_fences():
    text = "```\n@not/a/ref.md\n```\n~~~md\n@[x](y)\n~~~\n@real.md\n"
    assert find_references(text) == [(7, "@real.md")]


# --- inline references (items 11 and 12) -------------------------------------------


def test_inline_references_find_at_paths_after_whitespace():
    from xa.markdown import inline_references

    text = "Read @docs/a.md, then @b.md.\nmail a@b.com\n  @indented.md\n@line-start.md\n"
    assert inline_references(text) == [(1, "docs/a.md"), (1, "b.md"), (3, "indented.md")]


def test_inline_references_skip_code_spans_and_fences():
    from xa.markdown import inline_references

    text = "use `@a.md` or ``x @b.md y`` but @c.md\n```\nsee @d.md\n```\nun`closed @e.md\n"
    assert inline_references(text) == [(1, "c.md"), (5, "e.md")]


# --- batch 4, item D: only the text of a mention says whether it is a network location ----------

SHARE_HOME = r"\\wsl.localhost\Ubuntu\home\u"


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("docs/style.md", False),
        ("../docs/style.md", False),
        ("~/docs/style.md", False),
        ("//attacker/share/a.md", True),
        (r"\??\UNC\attacker\share\a.md", True),
        ("~///attacker/share/a.md", True),  # ~ expands to //attacker/share: that leaves home
    ],
)
@pytest.mark.parametrize("home", ["local", "share"])
def test_network_reference_judges_the_mention_not_the_folder_it_is_in(tmp_path, monkeypatch, target, expected, home):
    seen = guard_network(monkeypatch)
    assert markdown.network_reference(target, tmp_path if home == "local" else SHARE_HOME) is expected
    assert seen == []


# --- open TODO lines (xa init, xa doctor and xa guide) -----------------------------------------


def test_every_todo_line_of_the_shipped_template_is_open():
    template = (default_template_dir() / "AGENTS.md").read_text(encoding="utf-8")
    numbers = todo_lines(template)
    assert numbers == [n for n, line in enumerate(template.splitlines(), 1) if "TODO" in line]
    assert len(numbers) == 10


@pytest.mark.parametrize(
    "line",
    [
        "<!--TODO-->",
        "<!-- TODO (when the app starts): add rows for the source layout. -->",
        "| Decisions | `docs/` <!-- `TODO`: the folder --> |",
        "- Test: `TODO`",
        "- Test: `TODO` (when package.json exists)",
        "- Test: `TODO (when package.json exists): test command`",
        "- Test: TODO (when package.json exists)",
        "Setup:TODO.",
        "- \u6e2c\u8a66\uff1a`TODO`\uff08\u7b49 package.json\uff09",  # Chinese text, with its own colon
        "- \u6e2c\u8a66\uff1aTODO\u7b49 package.json",
        "| Source layout | TODO |",
        "|`TODO`|`docs/`|",
        "- TODO: add the rules of this project",
        "  * `TODO` (when there is code)",
        "5. TODO",
        "6) TODO",
    ],
)
def test_a_todo_where_a_value_belongs_is_open(line):
    assert todo_lines(f"# Title\n\n{line}\r\nmore\n") == [3]


@pytest.mark.parametrize(
    "line",
    [
        "5. Never leave TODO comments in the code",
        "Fix every `TODO` before a release",
        "- Test: `pytest`, and look for TODO comments",
        "- todo: this word is not the marker",
        "- TODOs live in the issue tracker",
        "| Open tasks | `TODO.md` |",
        "- Open tasks: TODO/",
        "- Before a commit, run `grep -rE 'FIXME|TODO' src`",
        r"| Search | `grep 'FIXME\|TODO' src` |",
        "<!-- Leave no TODO here. -->",
    ],
)
def test_todo_in_running_text_is_not_open(line):
    assert todo_lines(f"{line}\n") == []


def test_a_todo_in_a_fenced_block_is_an_example():
    assert todo_lines("```\n- Test: `TODO`\n```\n- Lint: `TODO`\n~~~\n<!-- TODO -->\n~~~\n") == [4]
