from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from xa import doctor, fsutil

from .helpers import (
    NETWORK_PATHS,
    guard_network,
    make_broken_link,
    make_link,
    make_skill,
    treat_as_share,
    tree_snapshot,
    write,
)

GITIGNORE = "/HANDOFF.md\n.claude/skills\n"


@pytest.fixture(autouse=True)
def bounded_ancestors(monkeypatch, tmp_path):
    """Keep the CLAUDE.md ancestor walk inside tmp_path (never the real filesystem)."""
    real = doctor.ancestors

    def bounded(path: Path) -> list[Path]:
        return [p for p in real(path) if fsutil.is_within(p, tmp_path)]

    monkeypatch.setattr(doctor, "ancestors", bounded)


def good_project(project: Path) -> Path:
    write(project / "AGENTS.md", "# Rules\n\nBe kind. Leave notes in HANDOFF.md.\n")
    make_skill(project / ".agents" / "skills", "demo")
    make_link(project / ".claude" / "skills", project / ".agents" / "skills")
    write(project / ".gitignore", GITIGNORE)
    return project


def run(run_xa, project, *extra) -> tuple[int, list[dict]]:
    code, out, _ = run_xa("doctor", project, "--json", *extra)
    return code, json.loads(out)


def codes(findings: list[dict]) -> list[str]:
    return [f["code"] for f in findings]


def level_of(findings: list[dict], code: str) -> str:
    return next(f["level"] for f in findings if f["code"] == code)


# --- basics --------------------------------------------------------------------------------


def test_clean_project_has_no_findings(home, project, run_xa):
    good_project(project)
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0
    assert findings == []


def test_json_findings_have_level_code_message_fix(home, project, run_xa):
    code, findings = run(run_xa, project, "--no-global")
    assert code == 1
    for f in findings:
        assert set(f) == {"level", "code", "message", "fix"}
        assert f["level"] in ("error", "warning", "info")


def test_text_output_lists_findings_and_summary(home, project, run_xa):
    code, out, _ = run_xa("doctor", project, "--no-global")
    assert code == 1
    assert "agents-md-missing" in out
    assert "error" in out and "fix:" in out


def test_doctor_refuses_missing_project(home, tmp_path, run_xa):
    assert run_xa("doctor", tmp_path / "nope")[0] == 2


def test_unbounded_ancestors_reach_filesystem_root(tmp_path):
    # The autouse fixture bounds doctor.ancestors; check the real walk directly.
    chain = doctor._all_ancestors(tmp_path)
    assert chain[0] == tmp_path
    assert chain[-1] == Path(tmp_path.anchor)


# --- instruction files ------------------------------------------------------------------------


def test_missing_agents_md_is_an_error(home, project, run_xa):
    good_project(project)
    (project / "AGENTS.md").unlink()
    code, findings = run(run_xa, project, "--no-global")
    assert code == 1
    assert level_of(findings, "agents-md-missing") == "error"


@pytest.mark.parametrize("rel", ["CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md"])
def test_claude_md_in_project_is_an_error(home, project, run_xa, rel):
    good_project(project)
    write(project / rel, "x\n")
    code, findings = run(run_xa, project, "--no-global")
    assert code == 1
    assert level_of(findings, "claude-md-shadows-agents-md") == "error"


def test_claude_md_in_parent_folder_is_an_error(home, project, run_xa):
    good_project(project)
    write(project.parent / "CLAUDE.md", "x\n")
    code, findings = run(run_xa, project, "--no-global")
    assert code == 1
    assert "claude-md-shadows-agents-md" in codes(findings)


def test_user_level_claude_md_in_home_is_ignored(home, run_xa):
    project = good_project(home / "code" / "proj")
    write(home / ".claude" / "CLAUDE.md", "global rules\n")
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0
    write(home / "CLAUDE.md", "x\n")
    code, findings = run(run_xa, project, "--no-global")
    assert "claude-md-shadows-agents-md" in codes(findings)


# Decision 0012: xa init starts from any instruction file, and doctor knows what it does.


@pytest.mark.parametrize("text", ["@AGENTS.md\n", "@./AGENTS.md\n\nOnly for Claude Code.\n", "See @AGENTS.md first.\n"])
def test_a_claude_md_that_imports_agents_md_is_fine(home, project, run_xa, text):
    good_project(project)
    write(project / "CLAUDE.md", text)
    assert run(run_xa, project, "--no-global") == (0, [])
    # AGENTS.md is loaded through the import, whatever other CLAUDE.md files there are.
    for path in (project / "CLAUDE.local.md", project / ".claude" / "CLAUDE.md", project.parent / "CLAUDE.md"):
        write(path, "x\n")
    assert run(run_xa, project, "--no-global") == (0, [])


@pytest.mark.parametrize("text", ["`@AGENTS.md`\n", "```\n@AGENTS.md\n```\n", "<!-- @AGENTS.md -->\n", "@AGENTS.md.\n"])
def test_text_that_only_looks_like_the_import_does_not_count(home, project, run_xa, text):
    good_project(project)
    write(project / "CLAUDE.md", text)
    code, findings = run(run_xa, project, "--no-global")
    assert code == 1 and codes(findings) == ["claude-md-shadows-agents-md"]


def test_an_import_in_a_parent_folder_reads_another_agents_md(home, project, run_xa):
    good_project(project)
    write(project.parent / "CLAUDE.md", "@AGENTS.md\n")
    assert "claude-md-shadows-agents-md" in codes(run(run_xa, project, "--no-global")[1])


def test_claude_md_and_agents_md_as_one_file_are_fine(home, project, run_xa):
    good_project(project)
    os.link(project / "AGENTS.md", project / "CLAUDE.md")
    assert run(run_xa, project, "--no-global") == (0, [])


def test_a_symlink_that_git_wrote_as_text_gets_its_own_advice(home, project, run_xa):
    # "make CLAUDE.md a single line" would break the link for everyone else.
    good_project(project)
    write(project / "CLAUDE.md", "AGENTS.md")
    code, findings = run(run_xa, project, "--no-global")
    assert code == 1 and codes(findings) == ["claude-md-shadows-agents-md"]
    assert "core.symlinks" in findings[0]["fix"] and "single line" not in findings[0]["fix"]


@pytest.mark.parametrize("agents_text", ["", "# Same\n"])
def test_the_fix_is_xa_init_when_that_solves_it(home, project, run_xa, agents_text):
    good_project(project)
    write(project / "AGENTS.md", agents_text)
    write(project / "CLAUDE.md", "# Same\n")
    _, findings = run(run_xa, project, "--no-global")
    shadow = next(f for f in findings if f["code"] == "claude-md-shadows-agents-md")
    assert shadow["level"] == "error" and shadow["fix"].startswith("Run `xa init`")
    assert run_xa("init", project)[0] == 0
    assert run(run_xa, project, "--no-global") == (0, [])


def test_the_fix_is_a_merge_when_xa_init_would_stop(home, project, run_xa):
    good_project(project)
    write(project / "CLAUDE.md", "# Other\n")
    _, findings = run(run_xa, project, "--no-global")
    fix = next(f["fix"] for f in findings if f["code"] == "claude-md-shadows-agents-md")
    assert "Merge it into AGENTS.md, then make CLAUDE.md a single line: @AGENTS.md" in fix


def test_the_fix_for_an_ignored_claude_md_does_not_share_its_text(home, project, run_xa):
    good_project(project)
    write(project / "CLAUDE.md", "Mine.\n")
    write(project / ".gitignore", (project / ".gitignore").read_text(encoding="utf-8") + "CLAUDE.md\n")
    _, findings = run(run_xa, project, "--no-global")
    fix = next(f["fix"] for f in findings if f["code"] == "claude-md-shadows-agents-md")
    assert "Merge" not in fix and "put the line @AGENTS.md at the top of CLAUDE.md" in fix


def test_an_unreadable_gitignore_does_not_stop_the_check_of_claude_md(home, project, run_xa):
    good_project(project)
    write(project / "CLAUDE.md", "Mine.\n")
    write(project / ".gitignore", b"\xff\xfe\xfa bad \x80\n")
    _, findings = run(run_xa, project, "--no-global")
    assert {"claude-md-shadows-agents-md", "gitignore-unreadable"} <= set(codes(findings))


@pytest.mark.parametrize("rel", ["CLAUDE.local.md", ".claude/CLAUDE.md"])
def test_xa_init_is_no_fix_for_the_other_claude_files(home, project, run_xa, rel):
    good_project(project)
    write(project / rel, "x\n")
    _, findings = run(run_xa, project, "--no-global")
    assert "xa init" not in next(f["fix"] for f in findings if f["code"] == "claude-md-shadows-agents-md")


def test_agents_md_without_the_handoff_rules_is_info(home, project, run_xa):
    good_project(project)
    write(project / "AGENTS.md", "# Rules\n")
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0 and codes(findings) == ["agents-md-no-handoff-rules"]
    assert findings[0]["level"] == "info" and "Run `xa init`" in findings[0]["fix"]
    assert run_xa("init", project)[0] == 0
    assert run(run_xa, project, "--no-global") == (0, [])


def test_the_handoff_rules_are_added_by_hand_where_xa_init_leaves_the_file_alone(home, project, run_xa):
    good_project(project)
    write(project / "AGENTS.md", "# Rules\n")
    os.link(project / "AGENTS.md", project / "CLAUDE.md")
    _, findings = run(run_xa, project, "--no-global")
    assert codes(findings) == ["agents-md-no-handoff-rules"]
    assert "Run `xa init`" not in findings[0]["fix"]


def test_open_todo_lines_are_info(home, project, run_xa):
    good_project(project)
    write(project / "AGENTS.md", "# Shop\n\nNotes go to HANDOFF.md.\n\n- Setup: `npm ci`\n- Test: `TODO`\n- Lint: TODO\n")
    fix = 'Tell any agent in this folder: "Run xa guide and follow it with me."'
    finding = {"level": "info", "code": "agents-md-todo", "message": "AGENTS.md has 2 TODO lines: 6, 7.", "fix": fix}
    assert run(run_xa, project, "--no-global") == (0, [finding])
    assert finding in run(run_xa, project)[1]
    write(project / "AGENTS.md", "# Shop\n\nNotes go to HANDOFF.md.\n\n- Test: `TODO`\n")
    assert run(run_xa, project, "--no-global") == (0, [{**finding, "message": "AGENTS.md has 1 TODO line: 5."}])


def test_todo_in_running_text_or_in_an_example_is_no_finding(home, project, run_xa):
    good_project(project)
    write(project / "AGENTS.md", "# Shop\n\nLeave no TODO in the code or in HANDOFF.md.\n\n```\n- Test: `TODO`\n```\n")
    assert run(run_xa, project, "--no-global") == (0, [])


def test_a_new_project_has_only_the_todo_finding(home, project, run_xa):
    assert run_xa("init", project)[0] == 0
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0 and codes(findings) == ["agents-md-todo"]
    assert findings[0]["message"].startswith("AGENTS.md has 11 TODO lines: 1, 3, ")


def test_the_home_folder_gets_no_todo_finding(home, run_xa):
    # xa guide sets up a project, and the home folder is none.
    write(home / "AGENTS.md", "# Mine\n\n- Test: `TODO`\n")
    assert "agents-md-todo" not in codes(run(run_xa, home, "--no-global")[1])


def test_an_install_without_its_templates_still_gets_the_findings(home, project, run_xa, monkeypatch, tmp_path):
    good_project(project)
    write(project / "CLAUDE.md", "# Rules\n")
    monkeypatch.setattr("xa.project.default_template_dir", lambda: tmp_path / "not there")
    code, findings = run(run_xa, project, "--no-global")
    assert code == 1 and codes(findings) == ["claude-md-shadows-agents-md"]
    assert "xa init" not in findings[0]["fix"]


@pytest.mark.parametrize(
    "rel, code_name",
    [
        ("GEMINI.md", "gemini-md-present"),
        (".github/copilot-instructions.md", "copilot-instructions-present"),
        (".github/instructions/x.instructions.md", "copilot-instructions-dir-present"),
    ],
)
def test_other_instruction_files_are_warnings(home, project, run_xa, rel, code_name):
    good_project(project)
    write(project / rel, "x\n")
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0
    assert level_of(findings, code_name) == "warning"


def test_agents_md_size_limits(home, project, run_xa):
    good_project(project)
    write(project / "AGENTS.md", "x\n" * 250)
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0
    assert level_of(findings, "agents-md-too-long") == "warning"
    assert "agents-md-too-large" not in codes(findings)

    write(project / "AGENTS.md", "y" * 24_001)
    code, findings = run(run_xa, project, "--no-global")
    assert code == 1
    assert level_of(findings, "agents-md-too-large") == "error"


def test_agents_md_line_limit_is_80(home, project, run_xa):
    # Item 11 (decision 0001): AGENTS.md is a map; aim for 80 lines or fewer.
    good_project(project)
    write(project / "AGENTS.md", "HANDOFF.md\n" * 80)
    _, findings = run(run_xa, project, "--no-global")
    assert findings == []
    write(project / "AGENTS.md", "HANDOFF.md\n" * 81)
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0
    assert level_of(findings, "agents-md-too-long") == "warning"
    assert "81 lines" in next(f["message"] for f in findings if f["code"] == "agents-md-too-long")


def test_agents_md_imports_are_warnings(home, project, run_xa):
    good_project(project)
    write(project / "AGENTS.md", "# R\n@docs/style.md\nsee @[guide](docs/g.md)\n```\n@in/fence.md\n```\n")
    _, findings = run(run_xa, project, "--no-global")
    imports = [f for f in findings if f["code"] == "agents-md-imports"]
    assert len(imports) == 2
    assert all(f["level"] == "warning" for f in imports)


# --- skills layout --------------------------------------------------------------------------


def test_missing_skill_folders_are_warnings(home, project, run_xa):
    write(project / "AGENTS.md", "x\n")
    write(project / ".gitignore", GITIGNORE)
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0
    assert level_of(findings, "agents-skills-missing") == "warning"
    assert level_of(findings, "claude-skills-missing") == "warning"


@pytest.mark.parametrize("kind", ["empty folder", "file"])
def test_a_claude_skills_that_is_no_link_is_a_warning(home, project, run_xa, kind):
    # A real folder with skills of its own is info: see test_skill_layouts.
    good_project(project)
    fsutil.remove_link(project / ".claude" / "skills")
    if kind == "file":
        write(project / ".claude" / "skills", "x")
    else:
        (project / ".claude" / "skills").mkdir()
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0
    assert level_of(findings, "claude-skills-not-linked") == "warning"
    fix = next(f["fix"] for f in findings if f["code"] == "claude-skills-not-linked")
    assert fix == ("Move it away, then run `xa link`." if kind == "file" else "Run `xa link`: it replaces the empty folder.")


def test_wrong_and_broken_claude_skills_links_are_errors(home, project, tmp_path, run_xa):
    good_project(project)
    fsutil.remove_link(project / ".claude" / "skills")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    make_link(project / ".claude" / "skills", elsewhere)
    code, findings = run(run_xa, project, "--no-global")
    assert code == 1
    assert level_of(findings, "claude-skills-link-wrong") == "error"

    fsutil.remove_link(project / ".claude" / "skills")
    make_broken_link(project / ".claude" / "skills", tmp_path / "gone")
    code, findings = run(run_xa, project, "--no-global")
    assert code == 1
    assert level_of(findings, "claude-skills-link-broken") == "error"


# --- SKILL.md frontmatter ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "body, code_name, level",
    [
        ("# no frontmatter\n", "skill-frontmatter-missing", "error"),
        ("---\ndescription: d\n---\n", "skill-name-missing", "error"),
        ("---\nname: demo\n---\n", "skill-description-missing", "error"),
        ("---\nname: other\ndescription: d\n---\n", "skill-name-mismatch", "warning"),
        ("---\nname: demo\ndescription: d\nargument-hint: x\nmetadata:\n  a: b\n---\n", "skill-unknown-fields", "info"),
    ],
)
def test_skill_frontmatter_checks(home, project, run_xa, body, code_name, level):
    good_project(project)
    write(project / ".agents" / "skills" / "demo" / "SKILL.md", body)
    _, findings = run(run_xa, project, "--no-global")
    assert level_of(findings, code_name) == level


def test_unknown_fields_lists_only_non_spec_keys(home, project, run_xa):
    good_project(project)
    body = (
        "---\nname: demo\ndescription: >\n  multi\n  line\nlicense: MIT\n"
        "compatibility: x\nallowed-tools: Read\nuser-invocable: true\n---\n"
    )
    write(project / ".agents" / "skills" / "demo" / "SKILL.md", body)
    _, findings = run(run_xa, project, "--no-global")
    info = next(f for f in findings if f["code"] == "skill-unknown-fields")
    assert "user-invocable" in info["message"]
    assert "license" not in info["message"]


def test_skill_folder_link_is_a_warning(home, project, tmp_path, run_xa):
    good_project(project)
    elsewhere = make_skill(tmp_path / "shared", "linked")
    make_link(project / ".agents" / "skills" / "linked", elsewhere)
    _, findings = run(run_xa, project, "--no-global")
    assert level_of(findings, "skill-folder-is-link") == "warning"


def test_folders_without_skill_md_and_dot_folders_are_ignored(home, project, run_xa):
    good_project(project)
    (project / ".agents" / "skills" / "empty").mkdir()
    write(project / ".agents" / "skills" / ".hidden" / "SKILL.md", "no frontmatter\n")
    _, findings = run(run_xa, project, "--no-global")
    assert findings == []


# --- gitignore, handoff, mcp ---------------------------------------------------------------------


def test_gitignore_missing_entries_are_warnings(home, project, run_xa):
    good_project(project)
    write(project / ".gitignore", "node_modules\n")
    _, findings = run(run_xa, project, "--no-global")
    missing = [f for f in findings if f["code"] == "gitignore-missing-entry"]
    assert len(missing) == 2


def test_open_handoff_is_info(home, project, run_xa):
    # Item 17: the handoff file lives at the repo root.
    good_project(project)
    write(project / "HANDOFF.md", "---\nstatus: open\n---\n# Next\n")
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0
    assert level_of(findings, "handoff-open") == "info"
    assert "HANDOFF.md at the repo root" in next(f["message"] for f in findings if f["code"] == "handoff-open")
    write(project / "HANDOFF.md", "---\nstatus: done\n---\n")
    assert "handoff-open" not in codes(run(run_xa, project, "--no-global")[1])


def test_handoff_in_the_old_place_is_not_read(home, project, run_xa):
    good_project(project)
    write(project / ".agents" / "HANDOFF.md", "---\nstatus: open\n---\n")
    assert "handoff-open" not in codes(run(run_xa, project, "--no-global")[1])


def test_mcp_out_of_date_is_a_warning(home, project, run_xa):
    good_project(project)
    write(project / ".mcp.json", '{"mcpServers": {"x": {"command": "x"}}}')
    _, findings = run(run_xa, project, "--no-global")
    assert level_of(findings, "mcp-out-of-date") == "warning"
    run_xa("mcp", project)
    _, findings = run(run_xa, project, "--no-global")
    assert "mcp-out-of-date" not in codes(findings)


def test_invalid_mcp_json_is_a_warning(home, project, run_xa):
    good_project(project)
    write(project / ".mcp.json", "not json")
    _, findings = run(run_xa, project, "--no-global")
    assert level_of(findings, "mcp-out-of-date") == "warning"


# --- global checks -------------------------------------------------------------------------------


def test_global_sync_not_configured_is_info(home, project, run_xa):
    good_project(project)
    code, findings = run(run_xa, project)
    assert code == 0
    assert level_of(findings, "sync-not-configured") == "info"


def test_global_sync_out_of_date_and_refused(home, project, run_xa):
    good_project(project)
    write(home / ".agents" / "instructions" / "shared.md", "shared\n")
    write(home / ".claude" / "rules" / "xa-shared.md", "# user owned\n")
    code, findings = run(run_xa, project)
    assert code == 0
    # Round 4 addendum, item 7: the other targets do not exist; that is no stale copy.
    assert "sync-out-of-date" not in codes(findings)
    assert level_of(findings, "sync-target-missing") == "info"
    assert "sync-refused" in codes(findings)


def test_global_sync_size_notice(home, project, run_xa):
    good_project(project)
    write(home / ".agents" / "instructions" / "shared.md", "x" * 33_000 + "\n")
    _, findings = run(run_xa, project)
    assert "sync-notice" in codes(findings)


def test_global_sync_source_with_imports_is_invalid(home, project, run_xa):
    # Item 12: xa sync refuses such a source, so doctor reports it.
    good_project(project)
    write(home / ".agents" / "instructions" / "shared.md", "shared\n@ref.md\n")
    _, findings = run(run_xa, project)
    finding = next(f for f in findings if f["code"] == "sync-source-invalid")
    assert "line 2" in finding["message"]


def test_global_sync_invalid_source_is_a_warning(home, project, run_xa):
    good_project(project)
    write(home / ".agents" / "instructions" / "shared.md", "---\nx: 1\n---\n")
    _, findings = run(run_xa, project)
    assert level_of(findings, "sync-source-invalid") == "warning"


def test_global_includes_skills_status_findings(home, project, tmp_path, run_xa):
    good_project(project)
    make_broken_link(home / ".claude" / "skills" / "gone", tmp_path / "vanished")
    code, findings = run(run_xa, project)
    assert code == 1
    assert "skill-link-broken" in codes(findings)
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0
    assert "skill-link-broken" not in codes(findings)


def test_global_sync_clean_after_sync(home, project, run_xa):
    good_project(project)
    write(home / ".agents" / "instructions" / "shared.md", "shared\n")
    run_xa("sync")
    _, findings = run(run_xa, project)
    assert [f for f in findings if f["code"].startswith("sync-")] == []


def test_wrong_link_target_inside_project_is_shown_relative(home, project, run_xa):
    good_project(project)
    fsutil.remove_link(project / ".claude" / "skills")
    (project / "other").mkdir()
    make_link(project / ".claude" / "skills", project / "other")
    _, findings = run(run_xa, project, "--no-global")
    wrong = next(f for f in findings if f["code"] == "claude-skills-link-wrong")
    assert "to other," in wrong["message"]
    assert "~" not in wrong["message"]


# --- review round 2 ---------------------------------------------------------------------------


def test_doctor_changes_nothing(home, project, tmp_path, run_xa):
    good_project(project)
    write(project / ".mcp.json", '{"mcpServers": {"x": {"command": "x"}}}')
    write(home / ".agents" / "instructions" / "shared.md", "shared\n")
    make_skill(home / ".agents" / "skills", "demo")
    before = tree_snapshot(tmp_path)  # home and project
    run(run_xa, project)
    run_xa("doctor", project)
    assert tree_snapshot(tmp_path) == before


def test_inline_imports_of_existing_files_are_warnings(home, project, run_xa):
    # Item 11: Claude Code imports @path anywhere in the text when the file exists.
    good_project(project)
    write(project / "docs" / "style.md", "style\n")
    text = "# R\nRead @docs/style.md first.\nNot @docs/missing.md, `@docs/style.md`, or a@b.c\n"
    write(project / "AGENTS.md", text)
    _, findings = run(run_xa, project, "--no-global")
    imports = [f for f in findings if f["code"] == "agents-md-imports"]
    assert len(imports) == 1
    assert "line 2" in imports[0]["message"] and "@docs/style.md" in imports[0]["message"]


def test_user_claude_md_under_path_home_is_ignored(split_homes, run_xa):
    # Item 11: --home and Path.home() differ; both user-level files are skipped.
    # Round 3, item 15: a file counts only on the project's ancestor path, so test one project
    # under each home (before, the --home file was never on the path).
    write(split_homes.user / ".claude" / "CLAUDE.md", "real user rules\n")
    write(split_homes.home / ".claude" / "CLAUDE.md", "xa home rules\n")
    under_user = good_project(split_homes.project)
    under_home = good_project(split_homes.home / "code" / "proj")
    for project in (under_user, under_home):
        code, findings = run(run_xa, project, "--no-global")
        assert code == 0
        assert "claude-md-shadows-agents-md" not in codes(findings)
    write(split_homes.user / "CLAUDE.md", "x\n")
    write(split_homes.home / "CLAUDE.md", "x\n")
    for project in (under_user, under_home):
        assert "claude-md-shadows-agents-md" in codes(run(run_xa, project, "--no-global")[1])


def test_doctor_follows_the_source_recorded_by_sync(home, project, tmp_path, run_xa):
    # Item 11: after `xa sync --source X`, doctor checks against X.
    good_project(project)
    src = write(tmp_path / "notes" / "rules.md", "shared\n")
    assert run_xa("sync", "--source", src)[0] == 0
    _, findings = run(run_xa, project)
    assert [f for f in findings if f["code"].startswith("sync-")] == []
    write(src, "changed\n")
    _, findings = run(run_xa, project)
    assert "sync-out-of-date" in codes(findings)
    src.unlink()
    _, findings = run(run_xa, project)
    missing = next(f for f in findings if f["code"] == "sync-source-missing")
    assert missing["level"] == "warning" and src.as_posix() in missing["message"]


def test_doctor_reports_targets_from_different_sources(home, project, tmp_path, run_xa):
    good_project(project)
    a = write(tmp_path / "a.md", "a\n")
    b = write(tmp_path / "b.md", "b\n")
    run_xa("sync", "--source", a, "--only", "claude")
    run_xa("sync", "--source", b, "--only", "codex")
    _, findings = run(run_xa, project)
    assert level_of(findings, "sync-mixed-sources") == "warning"


def test_gitignore_that_is_not_utf8_gives_one_finding(home, project, run_xa):
    # Item 11.
    good_project(project)
    write(project / ".gitignore", b"\xff\xfe/HANDOFF.md")
    _, findings = run(run_xa, project, "--no-global")
    gitignore_findings = [f for f in findings if f["code"].startswith("gitignore-")]
    assert len(gitignore_findings) == 1
    assert gitignore_findings[0]["code"] == "gitignore-unreadable"
    assert "UTF-8" in gitignore_findings[0]["fix"]


def test_gitignore_that_resolves_outside_is_not_read(home, project, tmp_path, monkeypatch, run_xa):
    # Item 4.
    good_project(project)
    real = os.path.realpath
    monkeypatch.setattr(
        os.path,
        "realpath",
        lambda p, *a, **k: str(tmp_path / "outside" / ".gitignore") if str(p).endswith(".gitignore") else real(p, *a, **k),
    )
    _, findings = run(run_xa, project, "--no-global")
    finding = next(f for f in findings if f["code"] == "gitignore-unreadable")
    assert "refusing to read" in finding["message"]


def test_old_handoff_gitignore_line_is_info(home, project, run_xa):
    # Item 17.
    good_project(project)
    write(project / ".gitignore", ".agents/HANDOFF.md\n" + GITIGNORE)
    code, findings = run(run_xa, project, "--no-global")
    assert code == 0
    assert level_of(findings, "gitignore-old-handoff-entry") == "info"
    assert "gitignore-missing-entry" not in codes(findings)


def test_doctor_in_home_does_not_suggest_migrate(home, run_xa):
    # Item 1: in the home folder, xa link would refuse; point to xa skills instead.
    make_skill(home / ".claude" / "skills", "mine")
    _, findings = run(run_xa, home, "--no-global")
    assert level_of(findings, "project-is-home") == "warning"
    fixes = " ".join(f["fix"] for f in findings)
    assert "--migrate" not in fixes and "`xa link" not in fixes and "`xa init" not in fixes
    not_linked = next(f for f in findings if f["code"] == "claude-skills-not-linked")
    assert "xa skills share" in not_linked["fix"]


def test_doctor_reports_whole_claude_skills_link(home, project, run_xa):
    good_project(project)
    make_skill(home / ".agents" / "skills", "demo")
    (home / ".claude").mkdir()
    make_link(home / ".claude" / "skills", home / ".agents" / "skills")
    _, findings = run(run_xa, project)
    assert level_of(findings, "claude-skills-dir-is-link") == "warning"


def test_doctor_warns_about_tool_home_variables(home, project, tmp_path, monkeypatch, run_xa):
    # Item 10: only when --home and XA_HOME are not given.
    # Batch 5, M1: xa now follows a usable CLAUDE_CONFIG_DIR, so the old claude-config-dir-set warning is gone.
    good_project(project)
    (tmp_path / "copilot-home").mkdir()
    (tmp_path / "claude-config").mkdir()
    monkeypatch.setenv("COPILOT_HOME", str(tmp_path / "copilot-home"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config"))
    _, findings = run(run_xa, project)
    assert "copilot-home-set" not in codes(findings)
    monkeypatch.delenv("XA_HOME")
    _, findings = run(run_xa, project)
    assert level_of(findings, "copilot-home-set") == "warning"
    assert not [code for code in codes(findings) if code.startswith("claude-config-dir")]


def test_doctor_warns_about_codex_override(home, project, run_xa):
    good_project(project)
    write(home / ".agents" / "instructions" / "shared.md", "shared\n")
    run_xa("sync")
    write(home / ".codex" / "AGENTS.override.md", "# override\n")
    _, findings = run(run_xa, project)
    assert level_of(findings, "codex-override-present") == "warning"



# --- review round 3 ----------------------------------------------------------------------------


def test_doctor_warns_about_leftover_copies(home, project, run_xa):
    # Item 1: leftovers in the project and in ~/.claude/skills.
    good_project(project)
    make_skill(project / ".claude" / ".skills.xa-old-1a2b3c4d", "dup")
    make_skill(home / ".claude" / "skills", ".demo.xa-old-00ff00ff")
    _, findings = run(run_xa, project)
    leftovers = [f for f in findings if f["code"] == "xa-old-leftover"]
    assert len(leftovers) == 2
    assert all(f["level"] == "warning" for f in leftovers)
    assert sum("git add -A" in f["message"] for f in leftovers) == 1  # only the one in the repository
    assert all(f["path"] and "rm -rf" not in f["fix"] for f in leftovers)
    assert (project / ".claude" / ".skills.xa-old-1a2b3c4d").is_dir()  # doctor only reports


def test_doctor_ignores_a_folder_with_a_crafted_leftover_name(home, project, run_xa):
    # Round 4 addendum 2, S1.
    good_project(project)
    make_skill(project / ".claude" / ".$(echo X).xa-old-1a2b3c4d", "dup")
    _, findings = run(run_xa, project, "--no-global")
    assert "xa-old-leftover" not in codes(findings)



def test_doctor_asks_git_whether_entries_are_ignored(home, git_repo, run_xa):
    # Item 7.
    project = good_project(git_repo)
    write(project / ".gitignore", "HANDOFF*\n.claude/\n")
    _, findings = run(run_xa, project, "--no-global")
    assert "gitignore-missing-entry" not in codes(findings)
    # Round 4, item 2: a personal rule (.git/info/exclude) does not count; clones do not have it.
    write(project / ".gitignore", "")
    write(project / ".git" / "info" / "exclude", "/HANDOFF.md\n")
    _, findings = run(run_xa, project, "--no-global")
    missing = [f["message"] for f in findings if f["code"] == "gitignore-missing-entry"]
    assert len(missing) == 2 and "HANDOFF.md" in missing[0] and ".claude/skills" in missing[1]



def test_doctor_scans_skills_under_codex_home(home, project, tmp_path, monkeypatch, run_xa):
    # Item 9: doctor passes CODEX_HOME and COPILOT_HOME on to the skills scan.
    good_project(project)
    codex_home = tmp_path / "codex-home"
    make_skill(home / ".agents" / "skills", "demo")
    make_skill(codex_home / "skills", "demo", extra={"notes.md": "different"})
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.delenv("XA_HOME")
    _, findings = run(run_xa, project)
    assert level_of(findings, "skill-diverged") == "warning"


def test_doctor_copilot_home_fix_names_the_real_folder(home, project, tmp_path, monkeypatch, run_xa):
    # Item 9: a fix the user can follow; xa has no command for it.
    good_project(project)
    copilot_home = tmp_path / "copilot-home"
    copilot_home.mkdir()  # batch 5, M4: COPILOT_HOME must name an existing folder
    monkeypatch.setenv("COPILOT_HOME", str(copilot_home))
    monkeypatch.delenv("XA_HOME")
    _, findings = run(run_xa, project)
    fix = next(f["fix"] for f in findings if f["code"] == "copilot-home-set")
    assert "Unset COPILOT_HOME" in fix
    assert (copilot_home / "skills").as_posix() in fix
    assert "$COPILOT_HOME" not in fix
    assert "`xa" not in fix


def test_doctor_copilot_home_equal_to_the_default_is_not_reported(home, project, monkeypatch, run_xa):
    good_project(project)
    monkeypatch.setenv("COPILOT_HOME", str(home / ".copilot"))
    monkeypatch.delenv("XA_HOME")
    _, findings = run(run_xa, project)
    assert "copilot-home-set" not in codes(findings)


def test_doctor_codex_override_fix_uses_codex_home(home, project, tmp_path, monkeypatch, run_xa):
    # Item 9: name the AGENTS.md that Codex really reads.
    good_project(project)
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()  # batch 5, M4: CODEX_HOME must name an existing folder
    write(home / ".agents" / "instructions" / "shared.md", "shared\n")
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.delenv("XA_HOME")
    assert run_xa("sync")[0] == 0
    write(codex_home / "AGENTS.override.md", "# override\n")
    _, findings = run(run_xa, project)
    fix = next(f["fix"] for f in findings if f["code"] == "codex-override-present")
    assert (codex_home / "AGENTS.md").as_posix() in fix
    assert "~/.codex" not in fix



def _fix(findings: list[dict], code: str) -> str:
    return next(f["fix"] for f in findings if f["code"] == code)


def test_doctor_suggests_plain_sync_for_the_default_source(home, project, run_xa):
    # Item 10.
    good_project(project)
    src = write(home / ".agents" / "instructions" / "shared.md", "shared\n")
    assert run_xa("sync")[0] == 0
    write(src, "changed\n")
    _, findings = run(run_xa, project)
    assert _fix(findings, "sync-out-of-date") == "Run `xa sync`."


def test_doctor_suggests_the_recorded_source_as_a_quoted_absolute_path(home, project, run_xa):
    good_project(project)
    src = write(home / "notes" / "shared.md", "shared\n")  # under home: recorded as ~/notes/shared.md
    assert run_xa("sync", "--source", src)[0] == 0
    write(src, "changed\n")
    _, findings = run(run_xa, project)
    assert _fix(findings, "sync-out-of-date") == f'Run `xa sync --source "{src.as_posix()}"`.'
    src.unlink()
    _, findings = run(run_xa, project)
    assert f'`xa sync --source "{src.as_posix()}"`' in _fix(findings, "sync-source-missing")


def test_doctor_does_not_blame_a_missing_default_for_mixed_sources(home, project, tmp_path, run_xa):
    good_project(project)
    a = write(tmp_path / "a.md", "a\n")
    b = write(tmp_path / "b.md", "b\n")
    run_xa("sync", "--source", a, "--only", "claude")
    run_xa("sync", "--source", b, "--only", "codex")
    _, findings = run(run_xa, project)
    messages = " ".join(f["message"] for f in findings if f["code"].startswith("sync-"))
    assert "generated from ~/.agents/instructions/shared.md" not in messages
    missing = next(f for f in findings if f["code"] == "sync-source-missing")
    assert "default source" in missing["message"]
    assert a.as_posix() in missing["message"] and b.as_posix() in missing["message"]



def test_inline_import_with_tilde_starts_at_home(home, project, run_xa):
    # Item 12.
    good_project(project)
    write(home / "docs" / "guide.md", "guide\n")
    write(project / "AGENTS.md", "# R\nRead @~/docs/guide.md first.\n")
    _, findings = run(run_xa, project, "--no-global")
    imports = [f for f in findings if f["code"] == "agents-md-imports"]
    assert len(imports) == 1 and "@~/docs/guide.md" in imports[0]["message"]



@pytest.mark.parametrize("with_git", [True, False])
def test_doctor_warns_about_an_explicit_bang_rule(home, project, run_xa, request, with_git):
    # Batch 4, item A: where the rule is, what git add -A would commit, and the line that undoes it.
    if with_git:
        request.getfixturevalue("git_repo")
    good_project(project)
    write(project / ".gitignore", ".claude/skills\nHANDOFF.md\n!HANDOFF.md\n")
    _, findings = run(run_xa, project, "--no-global")
    assert "gitignore-missing-entry" not in codes(findings)
    finding = next(f for f in findings if f["code"] == "gitignore-entry-unignored")
    assert finding["level"] == "warning"
    assert finding["message"] == (
        "Line 3 of .gitignore (!HANDOFF.md) keeps HANDOFF.md in git, so `git add -A` would commit the handoff notes."
    )
    assert finding["fix"] == "To ignore it, add the line /HANDOFF.md after line 3 of .gitignore."


@pytest.mark.parametrize(
    ("text", "hints"),
    [("*\n!*/\n!*.md\n!.gitignore\n", ["(!*.md)", "(!*/)"]), (".*\n!.claude/\n!.gitignore\n", ["", ""])],
)
def test_doctor_reports_broad_bang_rules_as_missing_lines(home, git_repo, run_xa, text, hints):
    project = good_project(git_repo)
    write(project / ".gitignore", text)
    _, findings = run(run_xa, project, "--no-global")
    assert "gitignore-entry-unignored" not in codes(findings)
    missing = [f for f in findings if f["code"] == "gitignore-missing-entry"]
    assert [f["level"] for f in missing] == ["warning", "warning"]
    assert all("at the end of .gitignore" in f["fix"] for f in missing)
    assert all(hint in f["message"] for hint, f in zip(hints, missing, strict=True))


def test_doctor_agrees_with_init_whether_or_not_the_link_exists(home, git_repo, run_xa):
    # Batch 4, item B: with the junction in place git reports the rule ending in /; the answer stays the same.
    project = good_project(git_repo)
    write(project / ".gitignore", "/HANDOFF.md\n.claude/*\n!.claude/settings.json\n.claude/skills/\n")
    _, findings = run(run_xa, project, "--no-global")
    assert not [f for f in findings if f["code"].startswith("gitignore")]


@pytest.mark.parametrize(
    ("rel", "entry", "command"),
    [
        ("HANDOFF.md", "/HANDOFF.md", "git rm --cached HANDOFF.md"),
        (".claude/skills", ".claude/skills", "git rm -r --cached .claude/skills"),
    ],
)
def test_doctor_lists_the_line_and_git_rm_for_a_tracked_path_without_a_rule(
    home, git, git_repo, run_xa, rel, entry, command
):
    # Batch 4, item C: one finding tells both steps, so the user does not come back for the second.
    project = good_project(git_repo)
    write(project / "HANDOFF.md", "---\nstatus: done\n---\n")
    write(project / ".gitignore", "")
    subprocess.run([git, "-C", str(project), "add", "-f", "--", rel], check=True, capture_output=True)
    _, findings = run(run_xa, project, "--no-global")
    assert "gitignore-entry-tracked" not in codes(findings)
    missing = [f for f in findings if f["code"] == "gitignore-missing-entry"]
    assert len(missing) == 2
    mine = next(f for f in missing if f"ignore {rel}," in f["message"])
    other = next(f for f in missing if f is not mine)
    assert f"add the line {entry}" in mine["fix"] and command in mine["fix"] and "stay" in mine["fix"]
    assert "git rm" not in other["fix"]


@pytest.mark.parametrize("mention", ["@docs", "@docs/", "@~/guides"])
def test_inline_reference_to_a_folder_is_not_an_import(home, project, run_xa, mention):
    # Round 4 addendum, item 4.
    good_project(project)
    write(project / "docs" / "style.md", "style\n")
    write(home / "guides" / "b.md", "b\n")
    write(project / "AGENTS.md", f"# R\nSee {mention} for details.\n")
    _, findings = run(run_xa, project, "--no-global")
    assert "agents-md-imports" not in codes(findings)



@pytest.mark.parametrize(
    ("rel", "command"),
    [("HANDOFF.md", "git rm --cached HANDOFF.md"), (".claude/skills", "git rm -r --cached .claude/skills")],
)
def test_doctor_suggests_git_rm_cached_for_a_tracked_entry(home, git, git_repo, run_xa, rel, command):
    # Round 4 addendum, item 1: the .gitignore line is there; git ignores it because the path is tracked.
    project = good_project(git_repo)
    write(project / "HANDOFF.md", "---\nstatus: done\n---\n")
    subprocess.run([git, "-C", str(project), "add", "-f", "--", rel], check=True, capture_output=True)
    _, findings = run(run_xa, project, "--no-global")
    assert "gitignore-missing-entry" not in codes(findings)
    tracked = [f for f in findings if f["code"] == "gitignore-entry-tracked"]
    assert len(tracked) == 1 and tracked[0]["level"] == "warning"
    assert rel in tracked[0]["message"]
    assert command in tracked[0]["fix"] and "stay" in tracked[0]["fix"]


def test_doctor_explains_a_folder_only_rule_for_the_skills_link(home, git_repo, run_xa):
    # Round 4 addendum, item 5.
    project = good_project(git_repo)
    write(project / ".gitignore", "/HANDOFF.md\n.claude/skills/\n")
    _, findings = run(run_xa, project, "--no-global")
    missing = [f["message"] for f in findings if f["code"] == "gitignore-missing-entry"]
    assert len(missing) == 1 and ".claude/skills" in missing[0]
    assert "ends in /" in missing[0] and "link" in missing[0]



# --- review round 4 addendum, item 7, and addendum 2, S1 and S2 ----------------------------------


def test_doctor_reports_a_missing_sync_target_as_info(home, project, run_xa):
    good_project(project)
    src = write(home / ".agents" / "instructions" / "shared.md", "shared\n")
    assert run_xa("sync", "--only", "claude,codex")[0] == 0
    _, findings = run(run_xa, project)
    missing = {f["fix"]: f["level"] for f in findings if f["code"] == "sync-target-missing"}
    assert missing == {
        "Run `xa sync --only agy` if you use agy.": "info",
        "Run `xa sync --only copilot` if you use Copilot CLI.": "info",
    }
    assert "sync-out-of-date" not in codes(findings)
    write(src, "changed\n")
    _, findings = run(run_xa, project)
    stale = [f for f in findings if f["code"] == "sync-out-of-date"]
    assert len(stale) == 2 and {f["level"] for f in stale} == {"warning"}
    # Plain `xa sync` would also create the two files the user never had.
    assert {f["fix"] for f in stale} == {"Run `xa sync --only claude,codex`."}


@pytest.mark.parametrize(
    "name", ["a$(echo X).md", "a`x`.md", "a;b.md", "a&b.md", "a%PATH%.md", "a!b.md", "a'b.md", "a(b).md", "a^b.md"]
)
def test_doctor_prints_no_runnable_sync_command_for_an_unsafe_source_path(home, project, tmp_path, run_xa, name):
    good_project(project)
    src = write(tmp_path / "src" / name, "shared\n")
    assert run_xa("sync", "--source", src)[0] == 0
    write(src, "changed\n")
    _, findings = run(run_xa, project)
    stale = [f for f in findings if f["code"] == "sync-out-of-date"]
    assert stale and all(name not in f["fix"] and "--source" in f["fix"] for f in stale)
    assert {f["path"] for f in stale} == {src.as_posix()}
    src.unlink()
    _, findings = run(run_xa, project)
    gone = next(f for f in findings if f["code"] == "sync-source-missing")
    assert name not in gone["fix"] and gone["path"] == src.as_posix()


@pytest.mark.parametrize("target", NETWORK_PATHS)
def test_doctor_never_opens_a_network_path_from_agents_md(home, project, run_xa, monkeypatch, target):
    good_project(project)
    write(project / "AGENTS.md", f"# R\nRead @{target} first.\n")
    seen = guard_network(monkeypatch)
    _, findings = run(run_xa, project, "--no-global")
    assert seen == []
    hits = [f for f in findings if f["code"] == "agents-md-network-path"]
    assert len(hits) == 1 and hits[0]["level"] == "warning"
    assert "did not check" in hits[0]["message"] and "line 2" in hits[0]["message"]


def test_doctor_in_a_project_on_a_share_still_checks_relative_mentions(home, project, run_xa, monkeypatch):
    # Batch 4, item D: a project on \\wsl.localhost\... is not a network mention; only the text after @ counts.
    good_project(project)
    write(project / "docs" / "style.md", "style\n")
    write(home / "guide.md", "guide\n")
    write(project / "AGENTS.md", "# R\nSee @docs/style.md and @~/guide.md.\n")
    treat_as_share(monkeypatch, project, home)
    _, findings = run(run_xa, project, "--no-global")
    assert "agents-md-network-path" not in codes(findings)
    imports = [f["message"] for f in findings if f["code"] == "agents-md-imports"]
    assert len(imports) == 2 and "@docs/style.md" in imports[0] and "@~/guide.md" in imports[1]


def test_doctor_with_home_on_a_share_still_checks_sync(home, project, run_xa, monkeypatch):
    good_project(project)
    write(home / ".agents" / "instructions" / "shared.md", "shared\n")
    assert run_xa("sync")[0] == 0
    treat_as_share(monkeypatch, home)
    _, findings = run(run_xa, project)
    assert "sync-source-network" not in codes(findings)
    assert not [f for f in findings if f["code"].startswith("sync")]


def test_doctor_calls_a_target_without_an_xa_block_unsynced(home, project, run_xa):
    # Batch 4, item I: the user's own ~/.codex/AGENTS.md, and only `xa sync --only claude` ran.
    good_project(project)
    write(home / ".agents" / "instructions" / "shared.md", "shared\n")
    write(home / ".codex" / "AGENTS.md", "# my own Codex rules\n")
    assert run_xa("sync", "--only", "claude")[0] == 0
    _, findings = run(run_xa, project)
    assert "sync-out-of-date" not in codes(findings)
    unsynced = next(f for f in findings if f["code"] == "sync-target-unsynced")
    assert unsynced["level"] == "info" and "~/.codex/AGENTS.md" in unsynced["message"]
    assert "xa sync --only codex" in unsynced["fix"]
    # A stale target elsewhere: the suggested command leaves the unsynced file alone.
    write(home / ".agents" / "instructions" / "shared.md", "changed\n")
    _, findings = run(run_xa, project)
    stale = next(f for f in findings if f["code"] == "sync-out-of-date")
    assert "xa sync --only claude" in stale["fix"] and "codex" not in stale["fix"]
    assert level_of(findings, "sync-target-unsynced") == "info"


def test_doctor_says_xa_link_replaces_a_link_left_by_a_moved_project(home, project, tmp_path, run_xa):
    # Batch 4, L8.
    good_project(project)
    fsutil.remove_link(project / ".claude" / "skills")
    make_broken_link(project / ".claude" / "skills", tmp_path / "old" / "proj" / ".agents" / "skills")
    _, findings = run(run_xa, project, "--no-global")
    broken = next(f for f in findings if f["code"] == "claude-skills-link-broken")
    assert broken["fix"] == "Run `xa link`: it replaces the link."


def test_doctor_warns_about_agents_md_spelled_in_another_case(home, project, run_xa):
    # Batch 4, L7: Windows and macOS open agents.md for AGENTS.md; Linux does not.
    good_project(project)
    (project / "AGENTS.md").rename(project / "Agents.md")
    _, findings = run(run_xa, project, "--no-global")
    case = next(f for f in findings if f["code"] == "agents-md-case")
    assert case["level"] == "warning"
    assert "Agents.md" in case["message"] and "Linux" in case["message"]
    assert case["fix"] == "Rename it to AGENTS.md."


def test_doctor_warns_about_skill_md_spelled_in_another_case(home, project, run_xa):
    good_project(project)
    skill = project / ".agents" / "skills" / "demo"
    (skill / "SKILL.md").rename(skill / "skill.md")
    _, findings = run(run_xa, project, "--no-global")
    case = next(f for f in findings if f["code"] == "skill-md-case")
    assert case["level"] == "warning"
    assert ".agents/skills/demo/skill.md" in case["message"] and "Linux" in case["message"]
    assert case["fix"] == "Rename it to SKILL.md."


def test_doctor_says_nothing_about_case_when_names_are_right(home, project, run_xa):
    good_project(project)
    _, findings = run(run_xa, project, "--no-global")
    assert not [code for code in codes(findings) if code.endswith("-case")]


def test_doctor_reports_a_deeply_nested_codex_config_and_goes_on(home, project, run_xa):
    # Batch 4, item H: 3000 levels of tables used to end doctor in a traceback, hiding every finding.
    good_project(project)
    write(project / ".mcp.json", json.dumps({"mcpServers": {"s": {"command": "s-mcp"}}}))
    write(project / ".codex" / "config.toml", "[mcp_servers.s.tools" + ".a" * 3000 + "]\nx = 1\n")
    write(project / "AGENTS.md", "# R\n" + "line\n" * 100)
    _, findings = run(run_xa, project, "--no-global")
    assert any("nested too deeply" in f["message"] for f in findings)
    assert "agents-md-too-long" in codes(findings)


def test_doctor_never_opens_a_network_source_named_in_a_target(home, project, run_xa, monkeypatch):
    from xa import sync

    good_project(project)
    write(home / ".claude" / "rules" / "xa-shared.md", sync.header_line("//attacker/share/shared.md") + "\n\nshared\n")
    seen = guard_network(monkeypatch)
    _, findings = run(run_xa, project)
    assert seen == []
    hits = [f for f in findings if f["code"] == "sync-source-network"]
    assert len(hits) == 1 and "did not check" in hits[0]["message"]
