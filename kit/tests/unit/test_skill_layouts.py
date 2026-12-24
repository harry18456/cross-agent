"""xa init and xa link, skills: every row of the second table in docs/decisions/0012."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from xa import doctor, fsutil
from xa import project as project_mod

from .helpers import (
    make_broken_link,
    make_link,
    make_skill,
    skill_text,
    symlinks_supported,
    tree_snapshot,
    write,
)

OK = "link: OK, .agents/skills -> .claude/skills"
CREATED = f"link: created {fsutil.LINK_WORD} .agents/skills -> .claude/skills"


@pytest.fixture(autouse=True)
def bounded_ancestors(monkeypatch, tmp_path):
    """Keep doctor's walk to the parent folders inside tmp_path."""
    real = doctor.ancestors
    monkeypatch.setattr(doctor, "ancestors", lambda path: [p for p in real(path) if fsutil.is_within(p, tmp_path)])


def agents(p: Path) -> Path:
    return p / ".agents" / "skills"


def claude(p: Path) -> Path:
    return p / ".claude" / "skills"


def gitignore(p: Path) -> str:
    return (p / ".gitignore").read_text(encoding="utf-8")


def finding_codes(run_xa, project: Path) -> dict[str, dict]:
    out = run_xa("doctor", project, "--no-global", "--json")[1]
    return {f["code"]: f for f in json.loads(out)}


# --- only .claude/skills -------------------------------------------------------------------


@pytest.mark.parametrize("command", ["link", "init"])
@pytest.mark.parametrize("empty_agents_folder", [False, True])
def test_a_real_claude_folder_is_linked_from_agents(home, project, run_xa, command, empty_agents_folder):
    make_skill(claude(project), "demo", extra={"ref/a.md": "a"})
    if empty_agents_folder:
        agents(project).mkdir(parents=True)
    content = tree_snapshot(claude(project) / "demo")
    code, out, _ = run_xa(command, project)
    assert code == 0
    assert CREATED in out.splitlines()
    assert not fsutil.is_link(claude(project)) and fsutil.points_to(agents(project), claude(project))
    assert tree_snapshot(agents(project) / "demo") == content  # the same files, not moved
    before = tree_snapshot(project)
    code, out, _ = run_xa(command, project)
    assert code == 0 and OK in out.splitlines()
    assert tree_snapshot(project) == before


def test_init_puts_the_template_skills_into_the_real_claude_folder(home, project, run_xa):
    make_skill(claude(project), "demo")
    code, out, _ = run_xa("init", project)
    assert code == 0
    assert "created .claude/skills/handoff/SKILL.md" in out.splitlines()
    assert "created .claude/skills/resume/SKILL.md" in out.splitlines()
    assert sorted(os.listdir(claude(project))) == ["demo", "handoff", "resume"]
    assert "init: 3 file(s) created, 0 skipped." in out.splitlines()
    # .gitignore names the link, never the folder that holds the files.
    assert gitignore(project) == "/HANDOFF.md\n.agents/skills\n"
    assert not {code for code in finding_codes(run_xa, project) if "skills" in code or "gitignore" in code}


def test_an_empty_claude_folder_counts_as_missing(home, project, run_xa):
    make_skill(agents(project), "demo")
    claude(project).mkdir(parents=True)
    assert run_xa("init", project)[0] == 0
    assert fsutil.points_to(claude(project), agents(project)) and not fsutil.is_link(agents(project))
    assert gitignore(project) == "/HANDOFF.md\n.claude/skills\n"


@pytest.mark.parametrize("command", ["link", "init"])
def test_the_reverse_link_is_a_finished_state(home, project, run_xa, command):
    make_skill(claude(project), "demo")
    make_link(agents(project), claude(project))
    code, out, _ = run_xa(command, project)
    assert code == 0 and OK in out.splitlines()
    assert (claude(project) / "demo" / "SKILL.md").is_file() and not fsutil.is_link(claude(project))


def test_the_reverse_link_stays_when_the_real_folder_is_empty_or_gone(home, project, run_xa):
    # git does not keep an empty folder: a checkout can remove .claude/skills and leave the ignored link.
    claude(project).mkdir(parents=True)
    make_link(agents(project), claude(project))
    assert OK in run_xa("link", project)[1].splitlines()
    os.rmdir(claude(project))
    code, _, _ = run_xa("link", project)
    assert code == 0
    assert claude(project).is_dir() and not fsutil.is_link(claude(project))
    assert fsutil.points_to(agents(project), claude(project))


@pytest.mark.parametrize("command", ["link", "init"])
def test_a_broken_reverse_link_left_by_a_moved_project_is_replaced(home, project, tmp_path, run_xa, command):
    make_skill(claude(project), "demo")
    make_broken_link(agents(project), tmp_path / "old" / "proj" / ".claude" / "skills")
    fix = finding_codes(run_xa, project)["agents-skills-link-broken"]["fix"]
    assert fix == "Run `xa link`: it replaces the link."
    code, out, _ = run_xa(command, project)
    assert code == 0 and CREATED in out.splitlines()
    assert "removed broken link .agents/skills (it pointed to" in out
    assert (agents(project) / "demo" / "SKILL.md").is_file()


def test_another_agents_link_is_refused(home, project, tmp_path, run_xa):
    make_skill(claude(project), "demo")
    (tmp_path / "elsewhere").mkdir()
    make_link(agents(project), tmp_path / "elsewhere")
    before = tree_snapshot(project)
    code, _, err = run_xa("link", project)
    assert code == 2
    assert ".agents/skills is a wrong " in err and fsutil.REMOVE_LINK_COMMAND in err
    assert tree_snapshot(project) == before
    assert finding_codes(run_xa, project)["agents-skills-link-wrong"]["level"] == "error"


@pytest.mark.parametrize("rel", [".agents/skills", ".agents"])
def test_a_file_in_place_of_the_agents_folder_is_refused(home, project, run_xa, rel):
    make_skill(claude(project), "demo")
    write(project / rel, "not a folder")
    code, _, err = run_xa("link", project)
    assert code == 2 and rel in err
    assert (project / rel).read_text() == "not a folder"


@pytest.mark.parametrize("command", ["link", "init"])
def test_dry_run_of_the_reverse_link_changes_nothing(home, project, tmp_path, run_xa, command):
    make_skill(claude(project), "demo")
    before = tree_snapshot(tmp_path)
    code, out, _ = run_xa(command, project, "--dry-run")
    assert code == 0
    assert tree_snapshot(tmp_path) == before
    assert f"link: would create {fsutil.LINK_WORD} .agents/skills -> .claude/skills" in out.splitlines()
    if command == "init":
        assert "would create .claude/skills/handoff/SKILL.md" in out.splitlines()
        assert "+.agents/skills" in out.splitlines()


@pytest.mark.skipif(sys.platform == "win32", reason="xa makes junctions on Windows")
def test_the_reverse_link_is_a_relative_symlink(home, project, tmp_path, run_xa):
    if not symlinks_supported(tmp_path):
        pytest.skip("this system cannot create symlinks")
    make_skill(claude(project), "demo")
    assert run_xa("link", project)[0] == 0
    assert os.readlink(agents(project)) == os.path.join("..", ".claude", "skills")


def test_migrate_still_collects_the_skills_in_agents(home, project, run_xa):
    make_skill(claude(project), "demo")
    assert run_xa("link", project, "--migrate")[0] == 0
    assert fsutil.points_to(claude(project), agents(project)) and not fsutil.is_link(agents(project))
    assert (agents(project) / "demo" / "SKILL.md").is_file()


# --- both are real folders --------------------------------------------------------------------


@pytest.fixture
def both(project) -> Path:
    for name in ("same", "one", "two"):
        make_skill(claude(project), name)
    make_skill(agents(project), "same")
    make_skill(agents(project), "other")
    for name in ("apply", "review"):
        make_skill(claude(project), name, body=skill_text(name, "Run /apply."))
        make_skill(agents(project), name, body=skill_text(name, "Run $apply."))
    write(claude(project) / "notes.txt", "not a skill")
    return project


def test_link_leaves_two_real_folders_alone_and_reports(home, both, run_xa):
    before = tree_snapshot(both)
    code, out, _ = run_xa("link", both)
    assert code == 0
    assert tree_snapshot(both) == before
    lines = out.splitlines()
    assert lines[0].startswith("link: OK, .claude/skills and .agents/skills are both real folders")
    assert "  1 the same, 2 only in .claude/skills, 1 only in .agents/skills, 2 different" in lines
    assert "  only in .claude/skills: one, two" in lines
    assert "  only in .agents/skills: other" in lines
    assert "  different: apply, review" in lines
    assert "one version per agent" in lines[-1] and "xa link --migrate" in lines[-1]


def test_init_adds_only_its_own_skills_to_two_real_folders(home, both, run_xa):
    write(agents(both) / "handoff" / "SKILL.md", "mine\n")
    before = tree_snapshot(both)
    code, out, _ = run_xa("init", both)
    after = tree_snapshot(both)
    assert code == 0
    assert {rel: after[rel] for rel in before} == before
    new = {rel for rel in after if rel not in before and rel.endswith("SKILL.md")}
    assert new == {f".{side}/SKILL.md" for side in ("claude/skills/handoff", "claude/skills/resume", "agents/skills/resume")}
    assert "skipped .agents/skills/handoff/SKILL.md (already exists)" in out.splitlines()
    assert "  different: apply, handoff, review" in out.splitlines()
    # Neither folder is a link, so neither is ignored.
    assert gitignore(both) == "/HANDOFF.md\n"
    code, _, _ = run_xa("init", both)
    assert code == 0 and tree_snapshot(both) == after


def test_doctor_reports_two_real_folders_as_info_with_counts(home, both, run_xa):
    run_xa("init", both)
    findings = finding_codes(run_xa, both)
    assert not {code for code in findings if "gitignore" in code}
    real = findings["claude-skills-not-linked"]
    assert real["level"] == "info"
    assert "3 the same, 2 only in .claude/skills, 1 only in .agents/skills, 2 different" in real["message"]


def test_two_equal_folders_have_no_names_to_list(home, project, run_xa):
    make_skill(claude(project), "same")
    make_skill(agents(project), "same")
    lines = run_xa("link", project)[1].splitlines()
    assert "  1 the same, 0 only in .claude/skills, 0 only in .agents/skills, 0 different" in lines
    assert not [line for line in lines if line.startswith(("  only in", "  different:"))]


def test_two_real_folders_keep_a_leftover_of_a_migration(home, both, run_xa):
    leftover = make_skill(both / ".claude" / ".skills.xa-old-1a2b3c4d", "same").parent
    code, out, _ = run_xa("link", both)
    assert code == 0 and leftover.is_dir()
    assert "warning: " in out


# --- .gitignore ----------------------------------------------------------------------------------


@pytest.mark.parametrize("layout", ["agents", "claude", "both"])
def test_the_gitignore_lines_follow_the_layout(project, layout):
    if layout != "agents":
        make_skill(claude(project), "demo")
    if layout != "claude":
        make_skill(agents(project), "demo")
    assert project_mod.skills_layout(project) == layout
    linked = {"agents": [".claude/skills"], "claude": [".agents/skills"], "both": []}[layout]
    assert project_mod.gitignore_missing(project) == ["/HANDOFF.md", *linked]


def test_init_warns_about_a_bang_rule_for_the_reverse_link(home, project, run_xa):
    make_skill(claude(project), "demo")
    write(project / ".gitignore", "/HANDOFF.md\n!.agents/skills\n")
    code, out, _ = run_xa("init", project)
    assert code == 0
    assert gitignore(project) == "/HANDOFF.md\n!.agents/skills\n"
    assert "keeps .agents/skills in git" in out
    assert "keeps .agents/skills in git" in finding_codes(run_xa, project)["gitignore-entry-unignored"]["message"]


def test_git_sees_the_real_folder_and_ignores_the_link(home, git, git_repo, run_xa):
    make_skill(claude(git_repo), "demo")
    assert run_xa("init", git_repo)[0] == 0
    subprocess.run([git, "-C", str(git_repo), "add", "-A"], check=True, capture_output=True)
    listed = subprocess.run([git, "-C", str(git_repo), "ls-files"], check=True, capture_output=True, text=True).stdout
    assert ".claude/skills/demo/SKILL.md" in listed.splitlines()
    assert ".agents" not in listed


@pytest.mark.parametrize("line", [".claude/skills", "/.claude/skills/"])
def test_doctor_says_when_gitignore_names_the_real_folder(home, project, run_xa, line):
    # An older xa init, or the other layout before a migration, left that line. xa does not remove lines.
    make_skill(claude(project), "demo")
    write(project / ".gitignore", f"{line}\n")
    assert run_xa("init", project)[0] == 0
    assert gitignore(project) == f"{line}\n/HANDOFF.md\n.agents/skills\n"
    ignored = finding_codes(run_xa, project)["gitignore-ignores-skills"]
    assert ignored["level"] == "info"
    assert ".gitignore lists .claude/skills, the folder that holds the skills" in ignored["message"]


def test_doctor_accepts_a_line_for_the_link_or_for_all_of_claude(home, project, run_xa):
    make_skill(claude(project), "demo")
    write(project / ".gitignore", ".claude/\n")
    assert run_xa("init", project)[0] == 0
    assert "gitignore-ignores-skills" not in finding_codes(run_xa, project)


# --- the three groups of files together ------------------------------------------------------


@pytest.mark.parametrize("start", ["claude", "codex"])
def test_a_project_with_the_files_of_one_tool_ends_up_complete(home, project, run_xa, start):
    server = {"command": "npx", "args": ["-y", "fs-mcp"]}
    if start == "claude":
        write(project / "CLAUDE.md", "# Demo\n\nUse tabs.\n")
        make_skill(claude(project), "demo")
        write(project / ".mcp.json", json.dumps({"mcpServers": {"fs": server}}))
    else:
        write(project / "AGENTS.md", "# Demo\n\nUse tabs.\n")
        make_skill(agents(project), "demo")
        write(project / ".codex" / "config.toml", '[mcp_servers.fs]\ncommand = "npx"\nargs = ["-y", "fs-mcp"]\n')
    assert run_xa("init", project)[0] == 0
    before = tree_snapshot(project)
    code, out, _ = run_xa("init", project)
    assert code == 0 and tree_snapshot(project) == before
    assert out.splitlines()[-1].startswith("MCP: run `xa mcp`")
    assert run_xa("mcp", project)[0] == 0
    # Nothing is left to do, and every tool finds the same three things.
    assert finding_codes(run_xa, project) == {}
    assert run_xa("init", project)[1].splitlines()[-1].startswith("Next: ")
    assert "Use tabs." in (project / "AGENTS.md").read_text(encoding="utf-8")
    assert sorted(os.listdir(agents(project))) == sorted(os.listdir(claude(project))) == ["demo", "handoff", "resume"]
    for rel in (".mcp.json", ".agents/mcp_config.json"):
        assert json.loads((project / rel).read_text(encoding="utf-8")) == {"mcpServers": {"fs": server}}
