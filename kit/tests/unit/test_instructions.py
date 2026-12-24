"""xa init, instruction files: every row of the first table in docs/decisions/0012."""

from __future__ import annotations

import codecs
import os
import random
import re
import stat
import subprocess
from pathlib import Path

import pytest

from xa import fsutil, instructions
from xa import project as project_mod

from .helpers import symlinks_supported, tree_snapshot, write

TEMPLATE = (project_mod.default_template_dir() / "AGENTS.md").read_text(encoding="utf-8")
SECTION = instructions.handoff_section(TEMPLATE)
POINTER = "@AGENTS.md\n"
MERGE = "Merge CLAUDE.md into AGENTS.md. Keep every rule. Where two rules disagree, ask me."


def block(name: str = "SPECTRA", body: str = "Use Spectra.", newline: str = "\n") -> str:
    return newline.join([f"<!-- {name}:START v1.0.2 -->", "", body, "", f"<!-- {name}:END -->"])


def text(project: Path, rel: str) -> str:
    """The file's text with its line ends as they are, without a byte order mark."""
    return (project / rel).read_bytes().decode("utf-8-sig")


def backups(home: Path, project: Path, rel: str) -> list[bytes]:
    return [p.read_bytes() for p in (home / ".agents" / "xa" / "backups").glob(f"*/projects/{project.name}/{rel}")]


def agents_then_unchanged(run_xa, project: Path) -> str:
    """Run init again: it must succeed and change nothing. Returns what it printed."""
    before = tree_snapshot(project)
    code, out, _ = run_xa("init", project)
    assert code == 0
    assert tree_snapshot(project) == before
    return out


# --- one row, one test ------------------------------------------------------------------


def test_no_instruction_file_gets_the_template(home, project, run_xa):
    assert run_xa("init", project)[0] == 0
    assert text(project, "AGENTS.md") == TEMPLATE
    assert not (project / "CLAUDE.md").exists()
    agents_then_unchanged(run_xa, project)


def test_only_claude_md_moves_its_content(home, project, run_xa):
    own = "# Rules\n\nUse tabs.\n\n\n- one\n  - two  \n"
    write(project / "CLAUDE.md", own)
    code, out, _ = run_xa("init", project)
    assert code == 0
    assert text(project, "AGENTS.md") == f"{own}\n{SECTION}\n"
    assert text(project, "CLAUDE.md") == POINTER
    assert backups(home, project, "CLAUDE.md") == [own.encode()]
    assert "created AGENTS.md: 4 lines from CLAUDE.md, then the handoff rules" in out.splitlines()
    assert any(line.startswith("changed CLAUDE.md: now the line @AGENTS.md (backup: ~/") for line in out.splitlines())
    agents_then_unchanged(run_xa, project)


@pytest.mark.parametrize("agents_text", ["", "\n\n", block(body="For Codex.") + "\n"])
def test_content_moves_into_an_agents_md_without_its_own(home, project, run_xa, agents_text):
    mine = block(body="For Claude.")
    write(project / "CLAUDE.md", f"{mine}\n\n# Rules\n\nUse tabs.\n")
    write(project / "AGENTS.md", agents_text)
    code, out, _ = run_xa("init", project)
    assert code == 0
    theirs = f"\n{agents_text}" if agents_text.strip() else ""
    assert text(project, "AGENTS.md") == f"# Rules\n\nUse tabs.\n\n{SECTION}\n{theirs}"
    assert text(project, "CLAUDE.md") == f"{POINTER}\n{mine}\n"
    assert "kept 1 managed block: SPECTRA" in out
    assert backups(home, project, "AGENTS.md") == [agents_text.encode()]
    agents_then_unchanged(run_xa, project)


def test_same_content_leaves_the_pointer_in_claude_md(home, project, run_xa):
    # Blank lines, line ends and managed blocks do not make a difference.
    write(project / "CLAUDE.md", f"# Rules\r\n\r\n\r\nUse tabs.\r\n\r\n{block(newline=chr(13) + chr(10))}\r\n")
    write(project / "AGENTS.md", "# Rules\n\nUse tabs.\n")
    code, _, _ = run_xa("init", project)
    assert code == 0
    assert text(project, "AGENTS.md") == f"# Rules\n\nUse tabs.\n\n{SECTION}\n"
    assert text(project, "CLAUDE.md") == "@AGENTS.md\r\n\r\n" + block(newline="\r\n") + "\r\n"
    agents_then_unchanged(run_xa, project)


@pytest.mark.parametrize("agents_text", [None, "Mine. See HANDOFF.md.\n", block(body="For Codex.") + "\n"])
@pytest.mark.parametrize("claude_text", ["", " \n\n", block() + "\n", block() + "\n\n" + block("OPSX")])
def test_claude_md_without_own_content_gets_the_line(home, project, run_xa, claude_text, agents_text):
    write(project / "CLAUDE.md", claude_text)
    if agents_text is not None:
        write(project / "AGENTS.md", agents_text)
    assert run_xa("init", project)[0] == 0
    assert text(project, "CLAUDE.md") == POINTER + (f"\n{claude_text.strip()}\n" if claude_text.strip() else "")
    if agents_text is None:
        assert text(project, "AGENTS.md") == TEMPLATE
    elif "HANDOFF.md" in agents_text:
        assert text(project, "AGENTS.md") == agents_text
    else:
        assert text(project, "AGENTS.md") == f"{agents_text}\n{SECTION}\n"
    agents_then_unchanged(run_xa, project)


@pytest.mark.parametrize("agents_text", [None, "Other rules. See HANDOFF.md.\n"])
@pytest.mark.parametrize(
    "claude_text",
    [
        "@AGENTS.md\n",
        "@./AGENTS.md\n\nOnly for Claude Code.\n",
        "# Title\r\n\r\n@AGENTS.md\r\nMore.",
        "See @AGENTS.md for the rules.\n",
        "- @AGENTS.md\n",
        f"{block()}\n@AGENTS.md\n",
    ],
)
def test_claude_md_that_imports_agents_md_is_left_alone(home, project, run_xa, claude_text, agents_text):
    write(project / "CLAUDE.md", claude_text)
    if agents_text is not None:
        write(project / "AGENTS.md", agents_text)
    assert run_xa("init", project)[0] == 0
    assert text(project, "CLAUDE.md") == claude_text
    assert text(project, "AGENTS.md") == (agents_text or TEMPLATE)
    agents_then_unchanged(run_xa, project)


@pytest.mark.parametrize(
    "claude_text",
    [
        "Do not write `@AGENTS.md` here.\n",
        "```\n@AGENTS.md\n```\n",
        "~~~md\n@AGENTS.md\n~~~\nMore.\n",
        "<!-- @AGENTS.md -->\n",
        "<!-- not now:\n@AGENTS.md\n-->\n",
        "@AGENTS.md.bak\n",
        "@docs/AGENTS.md\n",
        "me@AGENTS.md\n",
        "@agents.md\n",
        # Claude Code takes everything up to the next space as the path.
        "(see @AGENTS.md)\n",
    ],
)
def test_text_that_only_looks_like_the_import_is_content(home, project, run_xa, claude_text):
    write(project / "CLAUDE.md", claude_text)
    assert run_xa("init", project)[0] == 0
    assert text(project, "CLAUDE.md") == POINTER
    assert text(project, "AGENTS.md") == f"{claude_text}\n{SECTION}\n"


def test_the_import_inside_a_managed_block_does_not_count(home, project, run_xa):
    managed = block(body="@AGENTS.md")
    write(project / "CLAUDE.md", managed + "\n")
    assert run_xa("init", project)[0] == 0
    assert text(project, "CLAUDE.md") == f"{POINTER}\n{managed}\n"


@pytest.mark.parametrize("managed", ["", "\n" + block() + "\n"])
def test_different_content_stops_and_changes_neither(home, project, run_xa, managed):
    write(project / "CLAUDE.md", f"# Rules\n\nPRIVATE-A\nPRIVATE-B\n{managed}")
    write(project / "AGENTS.md", "# Rules\n\nPRIVATE-C\n")
    before = tree_snapshot(project)
    code, out, err = run_xa("init", project)
    after = tree_snapshot(project)
    assert code == 1
    assert {rel: after[rel] for rel in before} == before
    lines = out.splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith("instructions: not done: "))
    assert "CLAUDE.md (3 lines) and AGENTS.md (2 lines) differ" in lines[index]
    assert lines[index + 1].strip().startswith(f"{MERGE} Then make CLAUDE.md a single line: @AGENTS.md")
    assert ("SPECTRA" in lines[index + 1]) == bool(managed)
    assert "PRIVATE" not in out + err
    # The rest of xa init still runs.
    assert (project / ".gitignore").is_file()
    assert fsutil.is_link(project / ".claude" / "skills")


@pytest.mark.parametrize("rel", ["GEMINI.md", ".github/copilot-instructions.md"])
def test_one_other_instruction_file_is_copied(home, project, run_xa, rel):
    original = "# Rules\r\n\r\nUse tabs.\r\n"
    write(project / rel, original)
    code, out, _ = run_xa("init", project)
    assert code == 0
    assert text(project, "AGENTS.md") == (f"# Rules\n\nUse tabs.\n\n{SECTION}\n").replace("\n", "\r\n")
    assert text(project, rel) == original
    assert not (project / "CLAUDE.md").exists()
    assert f"created AGENTS.md: 2 lines from {rel}, then the handoff rules" in out.splitlines()
    agents_then_unchanged(run_xa, project)


def test_two_other_instruction_files_stop(home, project, run_xa):
    write(project / "GEMINI.md", "PRIVATE-A\n")
    write(project / ".github" / "copilot-instructions.md", "PRIVATE-B\nPRIVATE-C\n")
    code, out, _ = run_xa("init", project)
    assert code == 1
    assert not (project / "AGENTS.md").exists()
    assert "GEMINI.md (1 line) and .github/copilot-instructions.md (2 lines)" in out
    assert "Merge GEMINI.md and .github/copilot-instructions.md into AGENTS.md. Keep every rule." in out
    assert "PRIVATE" not in out


@pytest.mark.parametrize("empty", ["", "@AGENTS.md\n", block() + "\n"])
def test_an_other_file_without_own_content_is_no_source(home, project, run_xa, empty):
    write(project / "GEMINI.md", empty)
    assert run_xa("init", project)[0] == 0
    assert text(project, "AGENTS.md") == TEMPLATE
    assert text(project, "GEMINI.md") == empty


def test_other_files_do_not_matter_next_to_claude_md(home, project, run_xa):
    write(project / "GEMINI.md", "For agy.\n")
    write(project / ".github" / "copilot-instructions.md", "For Copilot.\n")
    write(project / "CLAUDE.md", "# Rules\n")
    assert run_xa("init", project)[0] == 0
    assert text(project, "AGENTS.md").startswith("# Rules\n")
    assert text(project, "GEMINI.md") == "For agy.\n"


@pytest.mark.parametrize("kind", ["symlink", "hard link"])
@pytest.mark.parametrize(("real", "link"), [("AGENTS.md", "CLAUDE.md"), ("CLAUDE.md", "AGENTS.md")])
def test_one_file_under_both_names_is_left_alone(home, project, tmp_path, run_xa, kind, real, link):
    write(project / real, "# Rules\n")
    if kind == "hard link":
        os.link(project / real, project / link)
    elif symlinks_supported(tmp_path):
        os.symlink(real, project / link)
    else:
        pytest.skip("this system cannot create symlinks")
    before = tree_snapshot(project)
    code, out, _ = run_xa("init", project)
    after = tree_snapshot(project)
    assert code == 0
    assert {rel: after[rel] for rel in before} == before
    assert "one file" in out


# --- a template that nobody filled in ---------------------------------------------------


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("managed", ["", "\n" + block(body="For Codex.") + "\n"])
def test_a_template_that_nobody_filled_in_is_no_content(home, project, run_xa, managed, newline):
    # xa init left one next to CLAUDE.md before decision 0012.
    template = (TEMPLATE + managed).replace("\n", newline)
    write(project / "AGENTS.md", template.encode())
    write(project / "CLAUDE.md", "# Rules\n\nUse tabs.\n")
    assert run_xa("init", project)[0] == 0
    assert text(project, "AGENTS.md") == f"# Rules\n\nUse tabs.\n\n{SECTION}\n{managed}".replace("\n", newline)
    assert text(project, "CLAUDE.md") == POINTER
    assert backups(home, project, "AGENTS.md") == [template.encode()]
    agents_then_unchanged(run_xa, project)


def test_a_template_with_one_line_filled_in_is_content(home, project, run_xa):
    write(project / "AGENTS.md", TEMPLATE.replace("# <!-- TODO: project name -->", "# Shop"))
    write(project / "CLAUDE.md", "# Rules\n")
    before = (text(project, "AGENTS.md"), text(project, "CLAUDE.md"))
    assert run_xa("init", project)[0] == 1
    assert (text(project, "AGENTS.md"), text(project, "CLAUDE.md")) == before


# --- text that git ignores --------------------------------------------------------------

FOR_CLAUDE_ONLY = "put the line @AGENTS.md at the top of CLAUDE.md"


@pytest.mark.parametrize("args", [(), ("--dry-run",)])
@pytest.mark.parametrize("rel", ["CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md"])
def test_text_that_git_ignores_does_not_go_into_a_file_that_git_sees(home, project, run_xa, rel, args):
    write(project / rel, "# Rules\n\nPRIVATE-A\n")
    write(project / ".gitignore", f"{rel}\n")
    code, out, err = run_xa("init", project, *args)
    assert code == 1
    assert text(project, rel) == "# Rules\n\nPRIVATE-A\n"
    assert not (project / "AGENTS.md").exists()
    assert f"instructions: not done: git ignores {rel} but not AGENTS.md" in out
    assert "add AGENTS.md to .gitignore too" in out
    assert (FOR_CLAUDE_ONLY in out) == (rel == "CLAUDE.md")
    assert "PRIVATE" not in out + err


def test_ignored_text_next_to_a_shared_agents_md_is_not_to_be_merged(home, project, run_xa):
    write(project / "CLAUDE.md", "PRIVATE-A\n")
    write(project / "AGENTS.md", "# Team rules\n")
    write(project / ".gitignore", "CLAUDE.md\n")
    code, out, _ = run_xa("init", project)
    assert code == 1
    assert (text(project, "CLAUDE.md"), text(project, "AGENTS.md")) == ("PRIVATE-A\n", "# Team rules\n")
    assert "Merge" not in out and "add AGENTS.md to .gitignore" not in out
    assert FOR_CLAUDE_ONLY in out


@pytest.mark.parametrize(
    ("claude_text", "ignored", "agents_text"),
    [
        ("Mine.\n", "CLAUDE.md\nAGENTS.md\n", f"Mine.\n\n{SECTION}\n"),  # keep it out of git
        ("Mine.\n", "", f"Mine.\n\n{SECTION}\n"),  # share it
        ("@AGENTS.md\n\nMine.\n", "CLAUDE.md\n", TEMPLATE),  # keep it for Claude Code
    ],
)
def test_every_way_out_for_ignored_text_works(home, project, run_xa, claude_text, ignored, agents_text):
    write(project / "CLAUDE.md", claude_text)
    write(project / ".gitignore", ignored)
    assert run_xa("init", project)[0] == 0
    assert text(project, "AGENTS.md") == agents_text
    agents_then_unchanged(run_xa, project)


@pytest.mark.parametrize("claude_text", [block() + "\n", "# Team rules\n"])
def test_an_ignored_claude_md_gets_the_line_when_no_text_moves(home, project, run_xa, claude_text):
    write(project / "CLAUDE.md", claude_text)
    write(project / "AGENTS.md", "# Team rules\n")
    write(project / ".gitignore", "CLAUDE.md\n")
    assert run_xa("init", project)[0] == 0
    assert text(project, "CLAUDE.md").startswith(POINTER)


def test_the_repositorys_own_exclude_file_counts_too(home, git_repo, run_xa):
    write(git_repo / "CLAUDE.md", "Mine.\n")
    write(git_repo / ".git" / "info" / "exclude", "CLAUDE.md\n")
    assert run_xa("init", git_repo)[0] == 1
    assert not (git_repo / "AGENTS.md").exists()


def test_a_tracked_claude_md_is_no_secret_whatever_the_rules_say(home, git, git_repo, run_xa):
    write(git_repo / "CLAUDE.md", "Ours.\n")
    write(git_repo / ".gitignore", "CLAUDE.md\n")
    subprocess.run([git, "-C", str(git_repo), "add", "-f", "CLAUDE.md"], check=True, capture_output=True)
    assert run_xa("init", git_repo)[0] == 0
    assert text(git_repo, "AGENTS.md").startswith("Ours.\n")


# --- the handoff rules --------------------------------------------------------------------


def test_the_handoff_section_is_the_templates_own_rules():
    # One source: a change of the two rules in the template must show up here.
    rules = [line for line in TEMPLATE.splitlines() if re.match(r"\d+\. ", line) and "HANDOFF.md" in line]
    assert len(rules) == 2
    heading, blank, *added = SECTION.splitlines()
    assert heading.startswith("## ") and blank == ""
    assert [line.split(". ", 1)[1] for line in added] == [line.split(". ", 1)[1] for line in rules]
    assert [line.split(". ", 1)[0] for line in added] == ["1", "2"]
    for part in ("`status: open`", "`resume` skill", "`status: done`", "`handoff` skill"):
        assert part in SECTION


def test_a_template_without_handoff_rules_gives_no_section():
    assert instructions.handoff_section("# Project rules\n\n1. Be nice.\n") == ""


def test_agents_md_without_the_handoff_rules_gets_them_at_the_end(home, project, run_xa):
    original = codecs.BOM_UTF8 + b"# Rules\r\n\r\n" + block(newline="\r\n").encode()
    write(project / "AGENTS.md", original)
    code, out, _ = run_xa("init", project)
    assert code == 0
    assert (project / "AGENTS.md").read_bytes() == original + f"\n\n{SECTION}\n".replace("\n", "\r\n").encode()
    assert backups(home, project, "AGENTS.md") == [original]
    assert any(line.startswith("changed AGENTS.md: added the handoff rules at the end") for line in out.splitlines())
    agents_then_unchanged(run_xa, project)


def test_agents_md_that_mentions_the_handoff_file_is_left_alone(home, project, run_xa):
    write(project / "AGENTS.md", "Leave notes in `HANDOFF.md`.\n")
    out = run_xa("init", project)[1]
    assert text(project, "AGENTS.md") == "Leave notes in `HANDOFF.md`.\n"
    assert "skipped AGENTS.md (already exists)" in out.splitlines()


def test_moved_content_with_its_own_handoff_rules_gets_no_second_copy(home, project, run_xa):
    write(project / "CLAUDE.md", "Leave notes in HANDOFF.md.\n")
    out = run_xa("init", project)[1]
    assert text(project, "AGENTS.md") == "Leave notes in HANDOFF.md.\n"
    assert "created AGENTS.md: 1 line from CLAUDE.md" in out.splitlines()


# --- managed blocks -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "end"),
    [
        ("<!-- SPECTRA:START v1.0.2 -->", "<!-- SPECTRA:END -->"),
        ("<!-- spectra:start -->", "<!-- Spectra:End -->"),
        ("<!-- tool:BEGIN (generated; do not edit) -->", "<!-- tool:END -->"),
        ("<!-- MY_TOOL_START -->", "<!-- MY_TOOL_END -->"),
        ("<!-- my-tool-start -->", "<!-- my-tool-end -->"),
        ("<!-- BACKLOG.MD GUIDELINES START -->", "<!-- BACKLOG.MD GUIDELINES END -->"),
        ("<!--X:START-->", "<!--X:END-->"),
        ("  <!-- X : START -->  ", "<!-- X : END -->"),
    ],
)
def test_managed_block_markers(start, end):
    managed = f"{start}\nBody.\n{end}"
    parts = instructions.split_parts(f"Before.\n\n{managed}\n\nAfter.\n")
    assert [body for _name, body in parts.blocks] == [managed]
    assert parts.own == "Before.\n\nAfter."


@pytest.mark.parametrize(
    "ordinary",
    [
        "<!-- SPECTRA:START -->\nNo end.",
        "<!-- SPECTRA:END -->\nNo start.",
        "<!-- SPECTRA:END -->\nWrong order.\n<!-- SPECTRA:START -->",
        "<!-- SPECTRA:START -->\nAnother name.\n<!-- OPSX:END -->",
        "Text <!-- SPECTRA:START -->\nNot a whole line.\n<!-- SPECTRA:END -->",
        "<!-- A:START --> text <!-- A:END -->",
        "```\n<!-- SPECTRA:START -->\nFenced.\n<!-- SPECTRA:END -->\n```",
        "<!-- Where to start -->\nPlain comments.\n<!-- The end -->",
    ],
)
def test_text_that_is_no_managed_block(ordinary):
    parts = instructions.split_parts(ordinary + "\n")
    assert parts.blocks == []
    assert parts.own == ordinary


def test_an_unclosed_marker_does_not_swallow_the_next_block():
    good = block()
    parts = instructions.split_parts(f"<!-- SPECTRA:START -->\nStray.\n{good}\n")
    assert parts.blocks == [("SPECTRA", good)]
    assert parts.own == "<!-- SPECTRA:START -->\nStray."


def test_blocks_next_to_each_other_and_inside_text():
    first, second = block("ONE"), block("TWO", body="```\n<!-- TWO:END -->\n```")
    parts = instructions.split_parts(f"A\n\n{first}\n{second}\n\nB\n\n\nC\n")
    assert parts.blocks == [("ONE", first), ("TWO", second)]
    assert parts.own == "A\n\nB\n\n\nC"


# --- files xa must not change -----------------------------------------------------------------


@pytest.mark.parametrize("bad", ["CLAUDE.md", "AGENTS.md"])
def test_a_file_that_cannot_be_decoded_leaves_both_alone(home, project, run_xa, bad):
    other = {"CLAUDE.md": "AGENTS.md", "AGENTS.md": "CLAUDE.md"}[bad]
    write(project / bad, b"\xff\xfe rules")
    write(project / other, block() + "\n")
    before = tree_snapshot(project)
    code, out, _ = run_xa("init", project)
    after = tree_snapshot(project)
    assert code == 1
    assert {rel: after[rel] for rel in before} == before
    assert f"instructions: not done: {bad} is not valid UTF-8" in out
    assert (project / ".gitignore").is_file()


def test_an_undecodable_claude_md_alone_gets_no_template_next_to_it(home, project, run_xa):
    write(project / "CLAUDE.md", b"\xff\xfe rules")
    assert run_xa("init", project)[0] == 1
    assert not (project / "AGENTS.md").exists()


@pytest.mark.parametrize("problem", ["read-only", "hard link", "folder"])
def test_a_claude_md_xa_cannot_replace_leaves_both_alone(home, project, tmp_path, run_xa, problem):
    path = project / "CLAUDE.md"
    if problem == "folder":
        path.mkdir()
    else:
        write(path, "# Rules\n")
    if problem == "hard link":
        os.link(path, tmp_path / "other-name.md")
    elif problem == "read-only":
        os.chmod(path, stat.S_IREAD)
    code, out, _ = run_xa("init", project)
    if problem == "read-only":
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    assert code == 1
    assert "instructions: not done: CLAUDE.md " in out
    assert not (project / "AGENTS.md").exists()
    assert problem == "folder" or text(project, "CLAUDE.md") == "# Rules\n"


def test_a_read_only_claude_md_that_needs_no_change_is_fine(home, project, run_xa):
    write(project / "CLAUDE.md", POINTER)
    os.chmod(project / "CLAUDE.md", stat.S_IREAD)
    code = run_xa("init", project)[0]
    os.chmod(project / "CLAUDE.md", stat.S_IREAD | stat.S_IWRITE)
    assert code == 0
    assert text(project, "AGENTS.md") == TEMPLATE


def test_a_claude_md_that_links_to_another_file_is_not_rewritten(home, project, tmp_path, run_xa):
    # Other names may point at that file too: writing @AGENTS.md through the link would change them.
    if not symlinks_supported(tmp_path):
        pytest.skip("this system cannot create symlinks")
    write(project / "docs" / "rules.md", "# Rules\n")
    os.symlink(os.path.join("docs", "rules.md"), project / "CLAUDE.md")
    code, out, _ = run_xa("init", project)
    assert code == 1
    assert "CLAUDE.md is a symlink to docs/rules.md" in out
    assert text(project, "docs/rules.md") == "# Rules\n"
    assert not (project / "AGENTS.md").exists()


@pytest.mark.parametrize("other", ["Rules. See HANDOFF.md.\n", block() + "\n"])
@pytest.mark.parametrize(("rel", "link"), [("CLAUDE.md", "AGENTS.md"), ("CLAUDE.md", "./AGENTS.md"), ("AGENTS.md", "CLAUDE.md")])
def test_a_symlink_that_git_wrote_as_text_is_left_alone(home, project, run_xa, rel, link, other):
    # core.symlinks=false, common on Windows: any other text there breaks the link for everyone else.
    write(project / rel, link)
    write(project / link, other)
    code, out, _ = run_xa("init", project)
    assert code == 1
    assert text(project, rel) == link and text(project, link) == other
    line = next(line for line in out.splitlines() if line.startswith("instructions: not done: "))
    assert f"{rel} holds only the text {link}" in line and "core.symlinks" in line


@pytest.mark.parametrize("rel", [".claude/CLAUDE.md", "CLAUDE.local.md"])
def test_other_claude_files_are_not_converted(home, project, run_xa, rel):
    write(project / rel, "# Mine\n")
    assert run_xa("init", project)[0] == 0
    assert text(project, rel) == "# Mine\n"
    assert text(project, "AGENTS.md") == TEMPLATE


# --- writing ------------------------------------------------------------------------------------


def test_a_failure_between_the_two_writes_loses_nothing(home, project, run_xa, monkeypatch):
    own = "# Rules\n\nUse tabs.\n"
    write(project / "CLAUDE.md", own + "\n" + block() + "\n")
    real = fsutil.Scope.write

    def locked(self, path, data, mode=None):
        if path.name == "CLAUDE.md":
            raise PermissionError(13, "open in an editor")
        return real(self, path, data, mode)

    with monkeypatch.context() as patch:
        patch.setattr(fsutil.Scope, "write", locked)
        code, out, _ = run_xa("init", project)
    assert code == 1
    assert "open in an editor" in out
    assert text(project, "AGENTS.md").startswith(own)
    assert text(project, "CLAUDE.md").startswith(own)

    # The second run sees the same content plus the handoff rules, and finishes the job.
    assert run_xa("init", project)[0] == 0
    assert text(project, "AGENTS.md") == f"{own}\n{SECTION}\n"
    assert text(project, "CLAUDE.md") == f"{POINTER}\n{block()}\n"


def test_claude_md_is_not_touched_when_agents_md_cannot_be_written(home, project, run_xa, monkeypatch):
    write(project / "CLAUDE.md", "# Rules\n")
    real = fsutil.Scope.write

    def full(self, path, data, mode=None):
        if path.name == "AGENTS.md":
            raise OSError(28, "No space left on device")
        return real(self, path, data, mode)

    monkeypatch.setattr(fsutil.Scope, "write", full)
    code, out, _ = run_xa("init", project)
    assert code == 1
    assert "No space left on device" in out
    assert text(project, "CLAUDE.md") == "# Rules\n"
    assert (project / ".gitignore").is_file()


@pytest.mark.parametrize("bom", [b"", codecs.BOM_UTF8])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_line_ends_and_the_byte_order_mark_are_kept(home, project, run_xa, newline, bom):
    own = newline.join(["# 規則", "", "用 tab。", ""])
    write(project / "CLAUDE.md", bom + own.encode() + newline.encode() + block(newline=newline).encode())
    assert run_xa("init", project)[0] == 0
    section = SECTION.replace("\n", newline)
    assert (project / "AGENTS.md").read_bytes() == bom + f"{own}{newline}{section}{newline}".encode()
    expected = newline.join(["@AGENTS.md", "", block(newline=newline), ""])
    assert (project / "CLAUDE.md").read_bytes() == bom + expected.encode()


def test_moved_text_takes_the_line_ends_of_an_existing_agents_md(home, project, run_xa):
    theirs = block(newline="\r\n")
    write(project / "CLAUDE.md", "# Rules\n\nUse tabs.\n")
    write(project / "AGENTS.md", theirs)
    assert run_xa("init", project)[0] == 0
    expected = f"# Rules\n\nUse tabs.\n\n{SECTION}\n\n".replace("\n", "\r\n") + theirs + "\r\n"
    assert text(project, "AGENTS.md") == expected


def test_dry_run_writes_nothing_and_says_the_same(home, project, tmp_path, run_xa):
    write(project / "CLAUDE.md", "PRIVATE-A\n\n" + block() + "\n")
    before = tree_snapshot(tmp_path)
    code, out, _ = run_xa("init", project, "--dry-run")
    assert code == 0
    assert tree_snapshot(tmp_path) == before
    assert "would create AGENTS.md: 1 line from CLAUDE.md, then the handoff rules" in out.splitlines()
    assert "would change CLAUDE.md: now the line @AGENTS.md; kept 1 managed block: SPECTRA" in out.splitlines()
    assert "PRIVATE" not in out
    assert "init: 3 file(s) to create, 0 skipped." in out.splitlines()


def test_init_counts_the_moved_agents_md_as_created(home, project, run_xa):
    write(project / "CLAUDE.md", "# Rules\n")
    assert "init: 3 file(s) created, 0 skipped." in run_xa("init", project)[1].splitlines()


# --- one general rule over many generated pairs --------------------------------------------------

LINES = ["# Rules", "Use tabs.", "- one", "  - two", "Text with `@AGENTS.md` in code.", "<!-- a note -->", "規則 😀"]
FENCES = ["```\n<!-- SPECTRA:START -->\n@AGENTS.md\n<!-- SPECTRA:END -->\n```", "~~~sh\nmake test\n~~~"]
BLOCKS = [block(), block("OPSX", "- a\n\n- b"), "<!-- my-tool begin -->\n@AGENTS.md\n<!-- my-tool end -->"]


def generated_file(rng: random.Random, imports: bool) -> tuple[bytes, list[str], list[str]] | None:
    """(file content, its own lines, its managed blocks), or None for no file."""
    if rng.random() < 0.1:
        return None
    newline = rng.choice(["\n", "\n", "\r\n"])
    pieces, own, blocks = [], [], []
    for _ in range(rng.choice([0, 1, 2, 4, 7])):
        kind = rng.choice(["line", "line", "line", "fence", "block"] + ["import"] * imports)
        if kind == "block":
            managed = rng.choice(BLOCKS).replace("\n", newline)
            blocks.append(managed)
            pieces.append(managed)
        elif kind == "import":
            pieces.append(rng.choice(["@AGENTS.md", "See @./AGENTS.md for more."]))
        else:
            piece = rng.choice(LINES if kind == "line" else FENCES)
            own += [line for line in piece.split("\n") if line.strip()]
            pieces.append(piece.replace("\n", newline))
        pieces += [""] * rng.choice([0, 1, 1, 2])
    content = newline.join(pieces) + rng.choice(["", newline])
    return rng.choice([b"", b"", codecs.BOM_UTF8]) + content.encode(), own, blocks


def contains_in_order(lines: list[str], wanted: list[str]) -> bool:
    rest = iter(lines)
    return all(line in rest for line in wanted)


def test_no_line_is_lost_for_any_pair_of_files(home, project, capsys):
    rng = random.Random(12)
    seen = {"stopped": 0, "moved": 0, "kept": 0}
    for number in range(120):  # one project folder: the skills and the link are there after the first pair
        for name in ("CLAUDE.md", "AGENTS.md"):
            (project / name).unlink(missing_ok=True)
        claude = generated_file(rng, imports=rng.random() < 0.3)
        agents = generated_file(rng, imports=False)
        if agents is not None and claude is not None and rng.random() < 0.2:
            agents = claude
        for name, made in (("CLAUDE.md", claude), ("AGENTS.md", agents)):
            if made is not None:
                write(project / name, made[0])
        before = tree_snapshot(project)
        code = project_mod.run_init(home, project)
        out = capsys.readouterr().out
        first = tree_snapshot(project)
        context = f"pair {number}: {before}\n{out}"
        if code == 1:
            seen["stopped"] += 1
            assert "instructions: not done" in out, context
            assert {rel: first[rel] for rel in before} == before, context
            assert claude and agents and claude[1] and agents[1], context
            continue
        assert code == 0, context
        agents_lines = [line.rstrip("\r") for line in text(project, "AGENTS.md").split("\n")]
        assert "HANDOFF.md" in text(project, "AGENTS.md"), context
        for made in (agents, claude if claude and before["CLAUDE.md"] != first["CLAUDE.md"] else None):
            assert made is None or contains_in_order(agents_lines, made[1]), context
        for name, made in (("CLAUDE.md", claude), ("AGENTS.md", agents)):
            for managed in made[2] if made else []:
                assert text(project, name).count(managed) == made[2].count(managed), context
        if claude is not None:
            seen["moved" if before["CLAUDE.md"] != first["CLAUDE.md"] else "kept"] += 1
            assert instructions.split_parts(text(project, "CLAUDE.md")).pointer, context
        assert project_mod.run_init(home, project) == 0, context
        assert tree_snapshot(project) == first, context + capsys.readouterr().out
    assert min(seen.values()) >= 10, seen
