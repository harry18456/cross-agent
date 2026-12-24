"""Batch 5: the skill files themselves.

- M5: SKILL.md must be spelled exactly (docs/research/20 section 3.4; 23 sections 3.4, 4.3 and 5.2).
- M8: the note that agy does not list single-skill links was tested on Windows only.
- M9: project skill folders whose names differ only in case (xa doctor).
- M10: a SKILL.md that is itself a symlink: Codex does not list the skill (23 section 4.2). Only a
  warning; xa never follows that symlink, as its target may be a network path.
"""

from __future__ import annotations

import builtins
import io
import json
import os
from pathlib import Path

import pytest

from xa import doctor, fsutil, skills

from .helpers import (
    make_link,
    make_skill,
    skill_text,
    symlinks_supported,
    tree_snapshot,
    write,
)

GITIGNORE = "/HANDOFF.md\n.claude/skills\n"


@pytest.fixture(autouse=True)
def bounded_ancestors(monkeypatch, tmp_path):
    """Keep doctor's CLAUDE.md ancestor walk inside tmp_path (never the real filesystem)."""
    real = doctor.ancestors
    monkeypatch.setattr(doctor, "ancestors", lambda path: [p for p in real(path) if fsutil.is_within(p, tmp_path)])


def claude(home: Path) -> Path:
    return home / ".claude" / "skills"


def agents(home: Path) -> Path:
    return home / ".agents" / "skills"


def status_json(run_xa) -> tuple[int, dict]:
    code, out, _ = run_xa("skills", "status", "--json")
    return code, json.loads(out)


def codes(data: dict | list) -> list[str]:
    findings = data["findings"] if isinstance(data, dict) else data
    return [f["code"] for f in findings]


def good_project(project: Path) -> Path:
    write(project / "AGENTS.md", "# Rules\n\nBe kind. Leave notes in HANDOFF.md.\n")
    make_skill(project / ".agents" / "skills", "demo")
    make_link(project / ".claude" / "skills", project / ".agents" / "skills")
    write(project / ".gitignore", GITIGNORE)
    return project


def run(run_xa, project, *extra) -> tuple[int, list[dict]]:
    code, out, _ = run_xa("doctor", project, "--json", *extra)
    return code, json.loads(out)


def level_of(findings: list[dict], code: str) -> str:
    return next(f["level"] for f in findings if f["code"] == code)


def pretend_unfollowed_symlink(monkeypatch, skill_md: Path, target: str) -> None:
    """skill_md is a regular file that xa must take for a symlink to target, and never follow.

    Following it (stat, open) fails the test: the target may be a network path.
    """
    key = os.path.normcase(os.path.abspath(skill_md))

    def mine(path) -> bool:
        try:
            return os.path.normcase(os.path.abspath(os.fspath(path))) == key
        except TypeError:
            return False

    true_islink, true_readlink, true_stat = os.path.islink, os.readlink, os.stat
    monkeypatch.setattr(os.path, "islink", lambda p: mine(p) or true_islink(p))
    monkeypatch.setattr(os, "readlink", lambda p, *a, **k: target if mine(p) else true_readlink(p, *a, **k))

    def stat(path, *args, **kwargs):
        if mine(path) and kwargs.get("follow_symlinks", True):
            raise AssertionError(f"xa followed the symlink {path}")
        return true_stat(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", stat)
    for name in ("isfile", "isdir", "exists", "getsize"):  # Windows has C versions that skip os.stat
        true_check = getattr(os.path, name)

        def check(path, _name=name, _true=true_check):
            if mine(path):
                raise AssertionError(f"xa followed the symlink {path} ({_name})")
            return _true(path)

        monkeypatch.setattr(os.path, name, check)
    for owner in (builtins, io):
        true_open = owner.open

        def guarded(file, *args, _open=true_open, **kwargs):
            if mine(file):
                raise AssertionError(f"xa opened the symlink {file}")
            return _open(file, *args, **kwargs)

        monkeypatch.setattr(owner, "open", guarded)


# --- xa skills ---------------------------------------------------------------------------------------


def _lowercase_skill(root: Path, name: str) -> Path:
    """A skill folder whose file is skill.md: Windows and macOS open it as SKILL.md, Codex does not."""
    return write(root / name / "skill.md", skill_text(name)).parent


def test_status_does_not_list_a_folder_whose_skill_md_differs_in_case(home, run_xa):
    _lowercase_skill(agents(home), "demo")
    _code, data = status_json(run_xa)
    assert data["skills"] == []
    assert "skill-md-case" in codes(data)


@pytest.mark.parametrize("command", ["share", "link"])
def test_share_and_link_refuse_a_skill_md_that_differs_only_in_case(home, run_xa, command):
    _lowercase_skill(claude(home) if command == "share" else agents(home), "demo")
    before = tree_snapshot(home)
    code, _, err = run_xa("skills", command, "demo")
    assert code == 2
    assert "skill.md" in err and "Rename it to SKILL.md" in err
    assert tree_snapshot(home) == before


def test_has_skill_file_wants_the_exact_name(tmp_path):
    assert skills.has_skill_file(make_skill(tmp_path, "good"))
    assert not skills.has_skill_file(_lowercase_skill(tmp_path, "lower"))
    assert not skills.has_skill_file(write(tmp_path / "folder" / "SKILL.md" / "x", "a SKILL.md folder").parent.parent)
    assert not skills.has_skill_file(tmp_path / "missing")


# --- batch 5, M8: what the agy note rests on -------------------------------------------------------------


def test_share_says_the_agy_single_skill_rule_was_tested_on_windows(home, tmp_path, run_xa):
    make_skill(claude(home), "demo")
    make_link(agents(home) / "demo", make_skill(tmp_path / "elsewhere", "demo"))
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 2
    assert "agy does not list single-skill links (tested on Windows)" in err


# --- batch 5, M10: a SKILL.md that is itself a symlink ---------------------------------------------------


@pytest.mark.parametrize("where", ["agents", "claude"])
def test_status_warns_about_a_skill_md_that_is_a_symlink(home, monkeypatch, run_xa, where):
    folder = make_skill(agents(home) if where == "agents" else claude(home), "demo")
    pretend_unfollowed_symlink(monkeypatch, folder / "SKILL.md", "\\\\attacker\\share\\SKILL.md")
    code, data = status_json(run_xa)
    assert code == 0
    found = next(f for f in data["findings"] if f["code"] == "skill-md-symlink")
    assert found["level"] == "warning"
    assert f"~/.{where}/skills/demo/SKILL.md" in found["message"] and "Codex" in found["message"]
    assert "regular file" in found["fix"]
    assert [s["name"] for s in data["skills"]] == ["demo"]  # still a skill, only a warning


def test_status_does_not_report_a_linked_skill_folder_twice(home, monkeypatch, run_xa):
    real = make_skill(agents(home), "demo")
    make_link(claude(home) / "demo", real)
    pretend_unfollowed_symlink(monkeypatch, real / "SKILL.md", "elsewhere/SKILL.md")
    _code, data = status_json(run_xa)
    assert [f["code"] for f in data["findings"]].count("skill-md-symlink") == 1


def test_link_still_links_a_skill_whose_skill_md_is_a_symlink(home, monkeypatch, run_xa):
    real = make_skill(agents(home), "demo")
    pretend_unfollowed_symlink(monkeypatch, real / "SKILL.md", "elsewhere/SKILL.md")
    assert run_xa("skills", "link", "demo")[0] == 0
    assert fsutil.is_link(claude(home) / "demo")


def test_share_still_shares_a_skill_whose_skill_md_is_a_real_symlink(home, tmp_path, run_xa):
    if not symlinks_supported(tmp_path):
        pytest.skip("this machine cannot create symlinks")
    body = write(tmp_path / "bodies" / "demo.md", skill_text("demo"))
    folder = claude(home) / "demo"
    folder.mkdir(parents=True)
    os.symlink(body, folder / "SKILL.md")
    assert run_xa("skills", "share", "demo")[0] == 0
    assert os.path.islink(agents(home) / "demo" / "SKILL.md")
    _code, data = status_json(run_xa)
    assert [f["code"] for f in data["findings"]].count("skill-md-symlink") == 1


# --- after the sixth review: a SKILL.md that is a relative symlink out of its skill folder ------------------
# share and unshare move the folder. A relative link is resolved from the folder that holds it, so it points
# somewhere else after the move. xa does not follow SKILL.md, so it refuses before it moves anything.


@pytest.mark.parametrize("extra", [(), ("--dry-run",)])
def test_share_refuses_a_skill_md_that_is_a_relative_link_out_of_the_folder(home, monkeypatch, run_xa, extra):
    folder = make_skill(claude(home), "rs")
    pretend_unfollowed_symlink(monkeypatch, folder / "SKILL.md", os.path.join("..", "..", "bodies", "rs.md"))
    before = tree_snapshot(home)
    code, _out, err = run_xa("skills", "share", "rs", *extra)
    assert code == 2
    assert "relative" in err and "SKILL.md" in err
    assert tree_snapshot(home) == before


def test_share_still_moves_a_skill_md_that_links_inside_the_folder(home, monkeypatch, run_xa):
    folder = make_skill(claude(home), "rs", extra={"docs/real.md": "body\n"})
    pretend_unfollowed_symlink(monkeypatch, folder / "SKILL.md", os.path.join("docs", "real.md"))
    code, out, _err = run_xa("skills", "share", "rs", "--dry-run")
    assert code == 0
    assert "move" in out


def test_unshare_refuses_a_skill_md_that_is_a_relative_link_out_of_the_folder(home, monkeypatch, run_xa):
    real = make_skill(agents(home), "rs")
    make_link(claude(home) / "rs", real)
    pretend_unfollowed_symlink(monkeypatch, real / "SKILL.md", os.path.join("..", "..", "bodies", "rs.md"))
    code, _out, err = run_xa("skills", "unshare", "rs", "--dry-run")
    assert code == 2
    assert "relative" in err and "SKILL.md" in err


def test_share_refuses_a_real_relative_skill_md_link_and_moves_nothing(home, tmp_path, run_xa):
    if not symlinks_supported(tmp_path):
        pytest.skip("this machine cannot create symlinks")
    body = write(tmp_path / "bodies" / "rs.md", skill_text("rs"))
    folder = claude(home) / "rs"
    folder.mkdir(parents=True)
    os.symlink(os.path.relpath(body, folder), folder / "SKILL.md")
    code, _out, err = run_xa("skills", "share", "rs")
    assert code == 2
    assert "relative" in err
    assert (folder / "SKILL.md").read_text(encoding="utf-8") == skill_text("rs")
    assert not os.path.lexists(agents(home) / "rs")


def test_skill_md_symlink_warning_does_not_say_the_file_reads_fine(home, monkeypatch, run_xa):
    folder = make_skill(agents(home), "demo")
    pretend_unfollowed_symlink(monkeypatch, folder / "SKILL.md", "elsewhere/SKILL.md")
    _code, data = status_json(run_xa)
    found = next(f for f in data["findings"] if f["code"] == "skill-md-symlink")
    assert "does not follow" in found["message"]
    assert "reads fine" not in found["message"]


# --- xa doctor ---------------------------------------------------------------------------------------


def test_skill_folder_link_warning_says_where_agy_was_tested(home, project, tmp_path, run_xa):
    good_project(project)
    make_link(project / ".agents" / "skills" / "linked", make_skill(tmp_path / "shared", "linked"))
    _, findings = run(run_xa, project, "--no-global")
    found = next(f for f in findings if f["code"] == "skill-folder-is-link")
    assert "(tested on Windows)" in found["message"]


# --- batch 5, M9: project skill folders whose names differ only in case ----------------------------------


def _case_sensitive(folder: Path) -> bool:
    (folder / "Probe").mkdir()
    try:
        return not (folder / "probe").exists()
    finally:
        (folder / "Probe").rmdir()


def test_skill_folders_differing_only_in_case_are_a_warning(home, project, run_xa):
    good_project(project)
    root = project / ".agents" / "skills"
    if not _case_sensitive(root):
        pytest.skip("this file system ignores case; see the mock version below")
    make_skill(root, "Demo", body=skill_text("Demo"))
    _, findings = run(run_xa, project, "--no-global")
    found = next(f for f in findings if f["code"] == "skill-name-case")
    assert found["level"] == "warning"
    assert ".agents/skills/Demo" in found["message"] and ".agents/skills/demo" in found["message"]
    assert "Windows and macOS" in found["message"]


def test_skill_folders_differing_only_in_case_are_found_by_their_listed_names(home, project, monkeypatch, run_xa):
    # Every platform. Where the file system ignores case there is one folder, and os.listdir is made
    # to list it under a second spelling, as a Linux checkout has two.
    good_project(project)
    root = project / ".agents" / "skills"
    if _case_sensitive(project):
        make_skill(root, "DEMO", body=skill_text("DEMO"))
    else:
        true_listdir = os.listdir

        def listdir(path="."):
            names = true_listdir(path)
            same = os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(root))
            return [*names, "DEMO"] if same else names

        monkeypatch.setattr(os, "listdir", listdir)
    _, findings = run(run_xa, project, "--no-global")
    found = next(f for f in findings if f["code"] == "skill-name-case")
    assert ".agents/skills/DEMO" in found["message"] and ".agents/skills/demo" in found["message"]


def test_skill_names_that_differ_by_more_than_case_are_fine(home, project, run_xa):
    good_project(project)
    make_skill(project / ".agents" / "skills", "demo-two", body=skill_text("demo-two"))
    _, findings = run(run_xa, project, "--no-global")
    assert "skill-name-case" not in codes(findings)


# --- batch 5, M10: a SKILL.md that is itself a symlink ---------------------------------------------------


def test_project_skill_md_symlink_is_a_warning_and_is_never_followed(home, project, monkeypatch, run_xa):
    good_project(project)
    skill_md = project / ".agents" / "skills" / "demo" / "SKILL.md"
    pretend_unfollowed_symlink(monkeypatch, skill_md, "\\\\attacker\\share\\SKILL.md")
    _, findings = run(run_xa, project, "--no-global")
    found = next(f for f in findings if f["code"] == "skill-md-symlink")
    assert found["level"] == "warning"
    assert ".agents/skills/demo/SKILL.md" in found["message"] and "Codex" in found["message"]
    assert "regular file" in found["fix"] and "whole skill folder" in found["fix"]


def test_project_skill_md_real_symlink_is_a_warning(home, project, tmp_path, run_xa):
    if not symlinks_supported(tmp_path):
        pytest.skip("this machine cannot create symlinks")
    good_project(project)
    skill_md = project / ".agents" / "skills" / "demo" / "SKILL.md"
    body = write(tmp_path / "bodies" / "demo.md", skill_md.read_text(encoding="utf-8"))
    skill_md.unlink()
    os.symlink(body, skill_md)
    _, findings = run(run_xa, project, "--no-global")
    assert level_of(findings, "skill-md-symlink") == "warning"


def test_a_linked_project_skill_folder_is_not_a_skill_md_symlink(home, project, tmp_path, run_xa):
    good_project(project)
    make_link(project / ".agents" / "skills" / "linked", make_skill(tmp_path / "shared", "linked"))
    _, findings = run(run_xa, project, "--no-global")
    assert "skill-md-symlink" not in codes(findings)
