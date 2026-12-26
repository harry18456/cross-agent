from __future__ import annotations

import errno
import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest

from xa import fsutil, skills

from .helpers import (
    make_broken_link,
    make_link,
    make_skill,
    skill_text,
    symlinks_supported,
    tree_snapshot,
    write,
)


def claude(home: Path) -> Path:
    return home / ".claude" / "skills"


def agents(home: Path) -> Path:
    return home / ".agents" / "skills"


def backups(home: Path) -> Path:
    return home / ".agents" / "xa" / "backups"


def status_json(run_xa) -> tuple[int, dict]:
    code, out, _ = run_xa("skills", "status", "--json")
    return code, json.loads(out)


def codes(data: dict) -> list[str]:
    return [f["code"] for f in data["findings"]]


# --- status ----------------------------------------------------------------------------


def test_status_with_no_skills(home, run_xa):
    code, out, _ = run_xa("skills", "status")
    assert code == 0
    assert "No skills found" in out


def test_status_lists_skills_from_every_directory(home, run_xa):
    for rel in skills.SCAN_DIRS:
        make_skill(home / rel, "everywhere")
    make_skill(claude(home), "solo")
    code, data = status_json(run_xa)
    assert code == 0
    names = {s["name"]: s for s in data["skills"]}
    assert set(names) == {"everywhere", "solo"}
    dirs = [loc["dir"] for loc in names["everywhere"]["locations"]]
    assert dirs == [f"~/{rel}" for rel in skills.SCAN_DIRS]
    hashes = {loc["hash"] for loc in names["everywhere"]["locations"]}
    assert len(hashes) == 1
    assert codes(data) == []


def test_status_skips_dot_folders_and_folders_without_skill_md(home, run_xa):
    make_skill(agents(home), ".system")
    (agents(home) / "no-skill-md").mkdir(parents=True)
    write(agents(home) / "loose-file.md", "x")
    _code, data = status_json(run_xa)
    assert data["skills"] == []


def test_status_text_table_shows_junction_target(home, run_xa):
    real = make_skill(agents(home), "demo")
    make_link(claude(home) / "demo", real)
    code, out, _ = run_xa("skills", "status")
    assert code == 0
    assert "demo" in out
    assert "junction" in out or "symlink" in out
    assert "-> ~/.agents/skills/demo" in out


def test_status_json_describes_link_instances(home, run_xa):
    real = make_skill(agents(home), "demo")
    make_link(claude(home) / "demo", real)
    _, data = status_json(run_xa)
    locs = {loc["dir"]: loc for loc in data["skills"][0]["locations"]}
    assert locs["~/.agents/skills"]["kind"] == "dir"
    assert locs["~/.claude/skills"]["kind"] in ("junction", "symlink")
    assert locs["~/.claude/skills"]["target"] == "~/.agents/skills/demo"
    assert locs["~/.claude/skills"]["broken"] is False
    assert len(locs["~/.agents/skills"]["hash"]) == 64


def test_status_reports_broken_skill_link_as_error(home, tmp_path, run_xa):
    make_broken_link(claude(home) / "gone", tmp_path / "vanished")
    code, data = status_json(run_xa)
    assert code == 1
    assert "skill-link-broken" in codes(data)
    loc = data["skills"][0]["locations"][0]
    assert loc["broken"] is True and loc["hash"] is None


def test_status_reports_broken_skills_directory_link(home, tmp_path, run_xa):
    make_broken_link(claude(home), tmp_path / "vanished")
    code, data = status_json(run_xa)
    assert code == 1
    assert "skills-dir-link-broken" in codes(data)


def test_status_warns_when_same_name_differs(home, run_xa):
    make_skill(claude(home), "demo")
    make_skill(home / ".copilot" / "skills", "demo", body=skill_text("demo", "Other text."))
    code, data = status_json(run_xa)
    assert code == 0
    finding = next(f for f in data["findings"] if f["code"] == "skill-diverged")
    # They may differ on purpose: a real skill had one version per tool.
    assert finding["level"] == "warning"
    assert finding["fix"] == (
        "Leave them if they differ on purpose, for example one version per tool. Otherwise keep one copy and update "
        "or delete the others (`xa skills share` moves a Claude copy into ~/.agents/skills)."
    )


def test_status_info_when_agents_skill_missing_in_claude(home, run_xa):
    make_skill(agents(home), "demo")
    _, data = status_json(run_xa)
    finding = next(f for f in data["findings"] if f["code"] == "skill-not-in-claude")
    assert finding["level"] == "info"
    assert "xa skills link demo" in finding["fix"]


def test_status_warns_when_gemini_copy_shadows_agents(home, run_xa):
    make_skill(agents(home), "demo")
    make_link(claude(home) / "demo", agents(home) / "demo")
    make_skill(home / ".gemini" / "config" / "skills", "demo", body=skill_text("demo", "Older."))
    _, data = status_json(run_xa)
    shadow = [f for f in data["findings"] if f["code"] == "skill-agy-shadowed"]
    assert len(shadow) == 1
    assert "~/.gemini/config/skills/demo" in shadow[0]["message"]


def test_status_no_shadow_warning_for_identical_gemini_copy(home, run_xa):
    make_skill(agents(home), "demo")
    make_skill(home / ".gemini" / "skills", "demo")
    _, data = status_json(run_xa)
    assert "skill-agy-shadowed" not in codes(data)


def test_status_whole_directory_junction_counts_as_visible(home, run_xa):
    make_skill(agents(home), "demo")
    claude(home).parent.mkdir(parents=True)
    make_link(claude(home), agents(home))
    code, out, _ = run_xa("skills", "status")
    assert code == 0
    assert "skill-not-in-claude" not in out
    assert "~/.claude/skills ->" in out


def test_status_text_lists_findings(home, run_xa):
    make_skill(agents(home), "demo")
    out = run_xa("skills", "status")[1]
    assert "skill-not-in-claude" in out
    assert "1 skill" in out


# --- share -----------------------------------------------------------------------------


def test_share_moves_skill_and_links_it_back(home, run_xa):
    make_skill(claude(home), "demo", extra={"scripts/run.sh": "echo hi\n"})
    before = tree_snapshot(claude(home) / "demo")
    code, _out, _ = run_xa("skills", "share", "demo")
    assert code == 0
    assert tree_snapshot(agents(home) / "demo") == before
    link = claude(home) / "demo"
    assert fsutil.is_link(link)
    assert fsutil.points_to(link, agents(home) / "demo")
    assert (link / "SKILL.md").read_text(encoding="utf-8").startswith("---")
    saved = list(backups(home).glob("*/.claude/skills/demo/SKILL.md"))
    assert len(saved) == 1


@pytest.mark.skipif(os.name != "nt", reason="junction check")
def test_share_creates_a_junction_on_windows(home, run_xa):
    make_skill(claude(home), "demo")
    run_xa("skills", "share", "demo")
    assert fsutil.is_junction(claude(home) / "demo")


def test_share_dedupes_identical_copy(home, run_xa):
    make_skill(claude(home), "demo")
    make_skill(agents(home), "demo")
    code, _, _ = run_xa("skills", "share", "demo")
    assert code == 0
    assert fsutil.points_to(claude(home) / "demo", agents(home) / "demo")
    assert list(backups(home).glob("*/.claude/skills/demo/SKILL.md"))


def test_share_refuses_different_content(home, run_xa):
    make_skill(claude(home), "demo")
    make_skill(agents(home), "demo", body=skill_text("demo", "Changed."))
    before = tree_snapshot(home)
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 2
    assert "differs: SKILL.md" in err
    assert tree_snapshot(home) == before


@pytest.mark.parametrize("setup", ["missing", "no-skill-md", "file"])
def test_share_requires_a_real_skill_folder(home, run_xa, setup):
    if setup == "no-skill-md":
        (claude(home) / "demo").mkdir(parents=True)
    elif setup == "file":
        write(claude(home) / "demo", "x")
    assert run_xa("skills", "share", "demo")[0] == 2


def test_share_refuses_existing_link(home, run_xa):
    real = make_skill(agents(home), "demo")
    make_link(claude(home) / "demo", real)
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 2
    assert "already" in err


def test_share_refuses_when_agents_copy_is_a_link(home, tmp_path, run_xa):
    make_skill(claude(home), "demo")
    elsewhere = make_skill(tmp_path / "elsewhere", "demo")
    make_link(agents(home) / "demo", elsewhere)
    assert run_xa("skills", "share", "demo")[0] == 2


def test_share_refuses_when_both_paths_are_the_same_folder(home, run_xa):
    make_skill(agents(home), "demo")
    claude(home).parent.mkdir(parents=True)
    make_link(claude(home), agents(home))
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 2
    assert "same folder" in err
    assert (agents(home) / "demo" / "SKILL.md").exists()


def test_share_dry_run_changes_nothing(home, run_xa):
    make_skill(claude(home), "demo")
    make_skill(claude(home), "dup")
    make_skill(agents(home), "dup")
    before = tree_snapshot(home)
    for name in ("demo", "dup"):
        assert run_xa("skills", "share", name, "--dry-run")[0] == 0
    code, out, _ = run_xa("skills", "share", "demo", "--dry-run")
    assert code == 0
    assert tree_snapshot(home) == before
    assert not fsutil.is_link(claude(home) / "demo")
    assert "would" in out


def test_share_rolls_back_when_link_creation_fails(home, run_xa, monkeypatch):
    make_skill(claude(home), "demo")

    def fail(link, target, root=None):
        raise OSError("no junctions today")

    monkeypatch.setattr(skills, "create_dir_link", fail)
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 1
    assert (claude(home) / "demo" / "SKILL.md").is_file()
    assert not fsutil.is_link(claude(home) / "demo")
    assert not os.path.lexists(agents(home) / "demo")
    assert "backup: ~/.agents/xa/backups/" in err


def test_share_reports_unreadable_link(home, tmp_path, run_xa, monkeypatch):
    make_skill(claude(home), "demo")
    empty = tmp_path / "empty"
    empty.mkdir()
    real_create = fsutil.create_dir_link
    monkeypatch.setattr(skills, "create_dir_link", lambda link, target, root=None: real_create(link, empty, root=root))
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 1
    assert "SKILL.md" in err


@pytest.mark.parametrize("name", ["..", "../x", "a/b", "a\\b", "/abs", ".", "C:x"])
def test_share_blocks_path_traversal(home, run_xa, name):
    make_skill(claude(home), "demo")
    before = tree_snapshot(home)
    code, _, _err = run_xa("skills", "share", name)
    assert code == 2
    assert tree_snapshot(home) == before


# --- unshare ---------------------------------------------------------------------------


def test_unshare_moves_skill_back(home, run_xa):
    make_skill(claude(home), "demo", extra={"ref.md": "r"})
    content = tree_snapshot(claude(home) / "demo")
    run_xa("skills", "share", "demo")
    code, _out, _ = run_xa("skills", "unshare", "demo")
    assert code == 0
    assert not fsutil.is_link(claude(home) / "demo")
    assert tree_snapshot(claude(home) / "demo") == content
    assert not os.path.lexists(agents(home) / "demo")


def test_unshare_refuses_real_folder(home, run_xa):
    make_skill(claude(home), "demo")
    assert run_xa("skills", "unshare", "demo")[0] == 2


def test_unshare_refuses_missing(home, run_xa):
    assert run_xa("skills", "unshare", "demo")[0] == 2


def test_unshare_refuses_link_to_elsewhere(home, tmp_path, run_xa):
    elsewhere = make_skill(tmp_path / "elsewhere", "demo")
    make_link(claude(home) / "demo", elsewhere)
    make_skill(agents(home), "demo")
    assert run_xa("skills", "unshare", "demo")[0] == 2
    assert (elsewhere / "SKILL.md").exists()


def test_unshare_dry_run_changes_nothing(home, run_xa):
    make_skill(claude(home), "demo")
    run_xa("skills", "share", "demo")
    before = tree_snapshot(home)
    code, _out, _ = run_xa("skills", "unshare", "demo", "--dry-run")
    assert code == 0
    assert fsutil.is_link(claude(home) / "demo")
    assert tree_snapshot(home) == before


def test_unshare_restores_link_when_move_fails(home, run_xa, monkeypatch):
    make_skill(claude(home), "demo")
    run_xa("skills", "share", "demo")

    def fail(src, dst, exit_code=2):
        raise OSError("locked")

    monkeypatch.setattr(skills, "move_dir", fail)
    code, _, _ = run_xa("skills", "unshare", "demo")
    assert code == 1
    assert fsutil.points_to(claude(home) / "demo", agents(home) / "demo")
    assert (agents(home) / "demo" / "SKILL.md").exists()


# --- link ------------------------------------------------------------------------------


def test_link_creates_junction_and_parent(home, run_xa):
    make_skill(agents(home), "demo")
    code, _out, _ = run_xa("skills", "link", "demo")
    assert code == 0
    assert fsutil.points_to(claude(home) / "demo", agents(home) / "demo")
    assert (claude(home) / "demo" / "SKILL.md").is_file()


def test_link_is_idempotent(home, run_xa):
    make_skill(agents(home), "demo")
    run_xa("skills", "link", "demo")
    code, out, _ = run_xa("skills", "link", "demo")
    assert code == 0
    assert "already" in out


def test_link_refuses_real_claude_folder(home, run_xa):
    make_skill(agents(home), "demo")
    make_skill(claude(home), "demo")
    code, _, err = run_xa("skills", "link", "demo")
    assert code == 2
    assert "xa skills share demo" in err


def test_link_requires_agents_skill(home, run_xa):
    assert run_xa("skills", "link", "demo")[0] == 2


def test_link_refuses_wrong_or_broken_link(home, tmp_path, run_xa):
    make_skill(agents(home), "demo")
    make_broken_link(claude(home) / "demo", tmp_path / "gone")
    assert run_xa("skills", "link", "demo")[0] == 2


def test_link_accepts_whole_directory_junction(home, run_xa):
    make_skill(agents(home), "demo")
    claude(home).parent.mkdir(parents=True)
    make_link(claude(home), agents(home))
    code, out, _ = run_xa("skills", "link", "demo")
    assert code == 0
    assert "already" in out


def test_link_dry_run_changes_nothing(home, run_xa):
    make_skill(agents(home), "demo")
    before = tree_snapshot(home)
    code, out, _ = run_xa("skills", "link", "demo", "--dry-run")
    assert code == 0
    assert tree_snapshot(home) == before
    assert "would" in out


def test_link_blocks_path_traversal(home, run_xa):
    assert run_xa("skills", "link", "../..")[0] == 2


def test_share_conflict_report_keeps_file_names_intact(home, run_xa):
    make_skill(claude(home), "demo", extra={"first-steps.md": "a"})
    make_skill(agents(home), "demo", extra={"first-steps.md": "b"})
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 2
    assert "differs: first-steps.md" in err


def test_diverged_message_groups_locations_by_content(home, run_xa):
    make_skill(agents(home), "demo")
    make_link(claude(home) / "demo", agents(home) / "demo")
    make_skill(home / ".copilot" / "skills", "demo", body=skill_text("demo", "Other."))
    _, data = status_json(run_xa)
    message = next(f["message"] for f in data["findings"] if f["code"] == "skill-diverged")
    assert message.count("~/.claude/skills") == 1
    assert "~/.claude/skills, ~/.agents/skills" in message
    assert message.count(";") == 1


# --- review round 2 ----------------------------------------------------------------------------


def test_status_warns_when_claude_skills_itself_is_a_link(home, run_xa):
    # Item 1: decision 0003 keeps ~/.claude/skills a real folder.
    make_skill(agents(home), "demo")
    claude(home).parent.mkdir(parents=True)
    make_link(claude(home), agents(home))
    code, data = status_json(run_xa)
    assert code == 0
    finding = next(f for f in data["findings"] if f["code"] == "claude-skills-dir-is-link")
    assert finding["level"] == "warning"
    assert "xa skills link" in finding["fix"]


def test_share_dedupe_moves_the_claude_copy_into_the_backup_without_copying(home, run_xa, monkeypatch):
    # Item 6: one rename into the backup, never copy-then-delete.
    make_skill(claude(home), "demo", extra={"ref.md": "r"})
    make_skill(agents(home), "demo", extra={"ref.md": "r"})

    def no_copy(*args, **kwargs):
        raise AssertionError("dedupe must not copy")

    monkeypatch.setattr(fsutil, "copy_tree", no_copy)
    monkeypatch.setattr(fsutil.shutil, "copy2", no_copy)
    code, _out, _ = run_xa("skills", "share", "demo")
    assert code == 0
    assert fsutil.points_to(claude(home) / "demo", agents(home) / "demo")
    saved = list(backups(home).glob("*/.claude/skills/demo/ref.md"))
    assert len(saved) == 1


def test_share_dedupe_sets_the_copy_aside_when_the_backup_is_on_another_volume(home, run_xa, monkeypatch):
    make_skill(claude(home), "demo")
    make_skill(agents(home), "demo")

    def cross_volume(self, path):
        raise OSError(errno.EXDEV, "cross-device link")

    monkeypatch.setattr(fsutil.Scope, "stash", cross_volume)
    code, out, _ = run_xa("skills", "share", "demo")
    assert code == 0
    assert fsutil.points_to(claude(home) / "demo", agents(home) / "demo")
    assert not [n for n in os.listdir(claude(home)) if ".xa-old-" in n]
    assert list(backups(home).glob("*/.claude/skills/demo/SKILL.md"))
    assert ".demo.xa-old-" in out


def test_share_dedupe_moves_the_copy_back_when_the_link_fails(home, run_xa, monkeypatch):
    make_skill(claude(home), "demo", extra={"ref.md": "mine"})
    make_skill(agents(home), "demo", extra={"ref.md": "mine"})

    def fail(link, target, root=None):
        raise OSError("no junctions today")

    monkeypatch.setattr(skills, "create_dir_link", fail)
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 1
    assert not fsutil.is_link(claude(home) / "demo")
    assert (claude(home) / "demo" / "ref.md").read_text(encoding="utf-8") == "mine"
    assert "moved ~/.claude/skills/demo back" in err


def test_share_prints_each_step_when_it_is_done(home, run_xa):
    make_skill(claude(home), "demo")
    lines = run_xa("skills", "share", "demo")[1].splitlines()
    backed = next(i for i, line in enumerate(lines) if line.startswith("backed up ~/.claude/skills/demo to ~/"))
    moved = lines.index("moved ~/.claude/skills/demo to ~/.agents/skills/demo")
    linked = lines.index(f"created {fsutil.LINK_WORD} ~/.claude/skills/demo -> ~/.agents/skills/demo")
    assert backed < moved < linked


@pytest.mark.parametrize("command", ["share", "unshare"])
def test_moves_between_volumes_are_refused_up_front(home, run_xa, monkeypatch, command):
    make_skill(claude(home), "demo")
    if command == "unshare":
        run_xa("skills", "share", "demo")
    monkeypatch.setattr(skills, "same_volume", lambda a, b: False)
    before = tree_snapshot(home)
    code, _, err = run_xa("skills", command, "demo")
    assert code == 2
    assert "volume" in err
    assert tree_snapshot(home) == before


@pytest.mark.parametrize("command", ["share", "unshare", "link"])
def test_names_that_differ_only_in_case_are_refused(home, run_xa, command):
    # Item 9: on Windows "demo" would silently match "Demo".
    if command == "link":
        make_skill(agents(home), "Demo")
    elif command == "share":
        make_skill(claude(home), "Demo")
    else:
        make_skill(claude(home), "Demo")
        run_xa("skills", "share", "Demo")
    before = tree_snapshot(home)
    code, _, err = run_xa("skills", command, "demo")
    assert code == 2
    assert "did you mean Demo?" in err
    assert tree_snapshot(home) == before


@pytest.mark.skipif(os.name != "nt", reason="names differing in case are one folder only on Windows")
def test_status_groups_names_case_insensitively_on_windows(home, run_xa):
    make_skill(agents(home), "Demo")
    make_skill(claude(home), "demo", body=skill_text("Demo"))
    _, data = status_json(run_xa)
    assert len(data["skills"]) == 1
    assert "skill-not-in-claude" not in codes(data)


def test_unshare_failure_after_removing_the_link_reports_the_backup(home, run_xa, monkeypatch):
    make_skill(claude(home), "demo")
    run_xa("skills", "share", "demo")

    def fail(src, dst, exit_code=2):
        raise OSError("locked")

    monkeypatch.setattr(skills, "move_dir", fail)
    code, _, err = run_xa("skills", "unshare", "demo")
    assert code == 1
    assert "backup: ~/.agents/xa/backups/" in err



# --- review round 3 ----------------------------------------------------------------------------


def _exdev(self, path):
    raise OSError(errno.EXDEV, "cross-device link")


def _no_link(link, target, root=None):
    raise OSError("no junctions today")


def _run_catching_interrupt(run_xa, *args):
    try:
        return run_xa(*args)
    except KeyboardInterrupt:
        pytest.fail("KeyboardInterrupt escaped from xa")


def test_share_stash_failure_changes_nothing_and_exits_2(home, run_xa, monkeypatch):
    # Item 5.
    make_skill(claude(home), "demo")
    make_skill(agents(home), "demo")
    before = tree_snapshot(home)

    def locked(src, dst):
        raise PermissionError(13, "locked")

    monkeypatch.setattr(fsutil, "rename_path", locked)
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 2
    assert "nothing was changed" in err
    after = {k: v for k, v in tree_snapshot(home).items() if not k.startswith(".agents/xa")}
    assert after == before
    assert list(backups(home).iterdir()) == []


def test_share_set_aside_failure_changes_nothing_and_exits_2(home, run_xa, monkeypatch):
    make_skill(claude(home), "demo")
    make_skill(agents(home), "demo")
    monkeypatch.setattr(fsutil.Scope, "stash", _exdev)

    def locked(src, dst):
        raise PermissionError(13, "locked")

    monkeypatch.setattr(fsutil, "rename_path", locked)
    before = tree_snapshot(home)
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 2
    assert "nothing was changed" in err
    assert tree_snapshot(home) == before


def test_status_warns_about_leftover_copies(home, run_xa):
    # Item 1.
    make_skill(claude(home), ".demo.xa-old-1a2b3c4d")
    _, data = status_json(run_xa)
    finding = next(f for f in data["findings"] if f["code"] == "xa-old-leftover")
    assert finding["level"] == "warning"
    assert "~/.claude/skills/.demo.xa-old-1a2b3c4d" in finding["message"]
    # Round 4: no copy in ~/.agents/skills, so the user checks it; the path stands alone.
    assert finding["fix"] == "Check the folder, then delete it yourself. Its path, relative to ~/.claude/skills:"
    assert finding["path"] == ".demo.xa-old-1a2b3c4d"
    assert data["skills"] == []


def test_share_cleanup_deletes_skill_md_first(home, run_xa, monkeypatch):
    make_skill(claude(home), "demo", extra={"ref.md": "r"})
    make_skill(agents(home), "demo", extra={"ref.md": "r"})
    monkeypatch.setattr(fsutil.Scope, "stash", _exdev)
    calls = []
    real = skills.remove_set_aside
    monkeypatch.setattr(skills, "remove_set_aside", lambda path: (calls.append(path), real(path)))
    assert run_xa("skills", "share", "demo")[0] == 0
    assert len(calls) == 1 and calls[0].name.startswith(".demo.xa-old-")
    assert fsutil.find_leftovers(claude(home)) == []


def test_share_interrupted_cleanup_prints_the_leftover_hint(home, run_xa, monkeypatch):
    make_skill(claude(home), "demo")
    make_skill(agents(home), "demo")
    monkeypatch.setattr(fsutil.Scope, "stash", _exdev)

    def interrupt(path):
        raise KeyboardInterrupt

    monkeypatch.setattr(skills, "remove_set_aside", interrupt)
    code, out, err = _run_catching_interrupt(run_xa, "skills", "share", "demo")
    assert code == 130
    assert fsutil.points_to(claude(home) / "demo", agents(home) / "demo")
    leftovers = fsutil.find_leftovers(claude(home))
    assert len(leftovers) == 1
    text = out + err
    assert "Run `xa skills link demo`: it deletes the folder." in text and "rm -rf" not in text


def test_share_move_back_failure_says_where_the_skill_is(home, run_xa, monkeypatch):
    # Item 4.
    make_skill(claude(home), "demo")
    monkeypatch.setattr(skills, "create_dir_link", _no_link)
    real_move = fsutil.move_dir
    calls = []

    def second_fails(src, dst, exit_code=2):
        calls.append(src)
        if len(calls) == 2:
            raise OSError("locked by an editor")
        real_move(src, dst, exit_code)

    monkeypatch.setattr(skills, "move_dir", second_fails)
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 1
    for part in (
        "no junctions today",
        "locked by an editor",
        "The skill is now in ~/.agents/skills/demo",
        "move ~/.agents/skills/demo back to ~/.claude/skills/demo",
        "~/.agents/xa/backups/",
    ):
        assert part in err
    assert (agents(home) / "demo" / "SKILL.md").is_file()


def test_share_dedupe_move_back_failure_says_where_the_copy_is(home, run_xa, monkeypatch):
    make_skill(claude(home), "demo")
    make_skill(agents(home), "demo")
    monkeypatch.setattr(skills, "create_dir_link", _no_link)

    def locked(src, dst):
        raise OSError("locked by an editor")

    monkeypatch.setattr(skills, "rename_path", locked)
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 1
    for part in ("no junctions today", "locked by an editor", "now in ~/.agents/xa/backups/", "xa skills link demo"):
        assert part in err
    assert not os.path.lexists(claude(home) / "demo")


def test_unshare_relink_failure_says_how_to_recover(home, run_xa, monkeypatch):
    make_skill(claude(home), "demo")
    run_xa("skills", "share", "demo")

    def locked(src, dst, exit_code=2):
        raise OSError("locked by an editor")

    monkeypatch.setattr(skills, "move_dir", locked)
    monkeypatch.setattr(skills, "create_dir_link", _no_link)
    code, _, err = run_xa("skills", "unshare", "demo")
    assert code == 1
    for part in ("locked by an editor", "no junctions today", "still in ~/.agents/skills/demo", "xa skills link demo"):
        assert part in err



def _follow_tool_homes(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    """CODEX_HOME and COPILOT_HOME outside home; no --home and no XA_HOME."""
    codex_home, copilot_home = tmp_path / "codex-home", tmp_path / "copilot-home"
    codex_home.mkdir()  # batch 5, M4: each must name an existing folder
    copilot_home.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.setenv("COPILOT_HOME", str(copilot_home))
    monkeypatch.delenv("XA_HOME")
    return codex_home, copilot_home


def test_status_follows_codex_home_and_copilot_home(home, tmp_path, monkeypatch, run_xa):
    # Item 9: same rule as sync; the tools read $CODEX_HOME/skills and $COPILOT_HOME/skills.
    codex_home, copilot_home = _follow_tool_homes(tmp_path, monkeypatch)
    make_skill(codex_home / "skills", "from-codex")
    make_skill(copilot_home / "skills", "from-copilot")
    make_skill(home / ".codex" / "skills", "not-read")  # CODEX_HOME moved this folder
    _, data = status_json(run_xa)
    where = {s["name"]: [loc["dir"] for loc in s["locations"]] for s in data["skills"]}
    assert where == {
        "from-codex": [(codex_home / "skills").as_posix()],
        "from-copilot": [(copilot_home / "skills").as_posix()],
    }
    _, out, _ = run_xa("skills", "status")
    assert (codex_home / "skills").as_posix() in out
    assert "~/.codex/skills" not in out


def test_status_compares_skills_under_codex_home(home, tmp_path, monkeypatch, run_xa):
    codex_home, _ = _follow_tool_homes(tmp_path, monkeypatch)
    make_skill(agents(home), "demo")
    make_skill(codex_home / "skills", "demo", extra={"notes.md": "different"})
    _, data = status_json(run_xa)
    diverged = [f["message"] for f in data["findings"] if f["code"] == "skill-diverged"]
    assert len(diverged) == 1
    assert (codex_home / "skills").as_posix() in diverged[0]


def test_status_ignores_tool_home_variables_with_an_explicit_home(home, tmp_path, monkeypatch, run_xa):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex-home"))
    make_skill(tmp_path / "codex-home" / "skills", "from-codex")
    make_skill(home / ".codex" / "skills", "default-codex")
    _, data = status_json(run_xa)  # XA_HOME is set
    assert [s["name"] for s in data["skills"]] == ["default-codex"]
    assert [loc["dir"] for loc in data["skills"][0]["locations"]] == ["~/.codex/skills"]


def test_status_lists_the_folders_it_scanned(home, tmp_path, monkeypatch, run_xa):
    codex_home, copilot_home = _follow_tool_homes(tmp_path, monkeypatch)
    _, out, _ = run_xa("skills", "status")
    assert (codex_home / "skills").as_posix() in out
    assert (copilot_home / "skills").as_posix() in out
    assert "~/.agents/skills" in out



@pytest.mark.parametrize("typed", ["Demo", "demo", "DEMO"])
def test_share_with_both_copies_differing_only_in_case_says_to_rename(home, run_xa, typed):
    # Item 11: before, each name was refused with "did you mean" the other one.
    make_skill(claude(home), "Demo")
    make_skill(agents(home), "demo")
    before = tree_snapshot(home)
    code, _, err = run_xa("skills", "share", typed)
    assert code == 2
    assert "did you mean" not in err
    assert "~/.claude/skills/Demo and ~/.agents/skills/demo differ only in case" in err
    assert "Rename one of them" in err and "`xa skills share NAME`" in err
    assert tree_snapshot(home) == before


def test_link_with_both_copies_differing_only_in_case_names_its_own_command(home, run_xa):
    make_skill(claude(home), "Demo")
    make_skill(agents(home), "demo")
    code, _, err = run_xa("skills", "link", "demo")
    assert code == 2
    assert "differ only in case" in err and "`xa skills link NAME`" in err
    assert "did you mean" not in err


def test_a_name_on_one_side_only_still_gets_did_you_mean(home, run_xa):
    make_skill(claude(home), "Demo")
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 2
    assert "did you mean Demo?" in err



def test_share_stash_refused_by_the_backup_changes_nothing_and_exits_2(home, run_xa, monkeypatch):
    # Item 5: the backup itself refuses (an XaError, not an OSError).
    make_skill(claude(home), "demo")
    make_skill(agents(home), "demo")
    before = tree_snapshot(home)

    def refused(self, path):
        raise fsutil.XaError("backup folder is not writable")

    monkeypatch.setattr(fsutil.Scope, "stash", refused)
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 2
    assert "backup folder is not writable" in err and "nothing was changed" in err
    assert tree_snapshot(home) == before


def test_share_cleanup_failure_exits_1_and_names_the_leftover(home, run_xa, monkeypatch):
    # Item 1: the junction is in place; the copy set aside could not be deleted.
    make_skill(claude(home), "demo")
    make_skill(agents(home), "demo")
    monkeypatch.setattr(fsutil.Scope, "stash", _exdev)

    def locked(path):
        raise PermissionError(13, "locked by an editor")

    monkeypatch.setattr(skills, "remove_set_aside", locked)
    code, _, err = run_xa("skills", "share", "demo")
    assert code == 1
    assert fsutil.points_to(claude(home) / "demo", agents(home) / "demo")
    leftovers = fsutil.find_leftovers(claude(home))
    assert len(leftovers) == 1
    assert "locked by an editor" in err
    assert "Run `xa skills link demo`: it deletes the folder." in err and "rm -rf" not in err



def test_status_table_keeps_columns_apart_for_long_folders(home, tmp_path, monkeypatch, run_xa):
    # Item 9: a folder outside home is shown in full; the KIND column must not run into it.
    codex_home, _ = _follow_tool_homes(tmp_path, monkeypatch)
    make_skill(codex_home / "deep" / "enough" / "to" / "be" / "long" / "skills", "x")  # not scanned
    make_skill(codex_home / "skills", "demo")
    _, out, _ = run_xa("skills", "status")
    where = (codex_home / "skills").as_posix()
    assert len(where) > 34
    rows = out.splitlines()
    header = next(line for line in rows if line.startswith("SKILL"))
    row = next(line for line in rows if line.startswith("demo"))
    assert re.search(re.escape(where) + r" {2,}dir {2,}[0-9a-f]{12}$", row)
    assert header.index("KIND") == row.index("dir")



# --- review round 4 addendum, item 3 ----------------------------------------------------------------


def _user_leftover(home: Path, name: str = "demo") -> Path:
    """A copy of ~/.agents/skills/NAME left behind by a share, with its SKILL.md already deleted."""
    shared = make_skill(agents(home), name, extra={"ref.md": "r"})
    leftover = claude(home) / f".{name}.xa-old-1a2b3c4d"
    shutil.copytree(shared, leftover)
    (leftover / "SKILL.md").unlink()
    return leftover


def test_skills_link_deletes_a_leftover_whose_files_are_all_shared(home, run_xa):
    leftover = _user_leftover(home)
    other = _user_leftover(home, "other")
    code, out, _ = run_xa("skills", "link", "demo")
    assert code == 0
    assert not os.path.lexists(leftover) and other.is_dir()  # only the named skill's leftover
    assert "removed ~/.claude/skills/.demo.xa-old-1a2b3c4d" in out
    assert list((home / ".agents" / "xa" / "backups").rglob("ref.md"))


def test_skills_link_keeps_a_leftover_that_differs(home, run_xa):
    leftover = _user_leftover(home)
    write(leftover / "ref.md", "changed")
    code, out, _ = run_xa("skills", "link", "demo")
    assert code == 0 and leftover.is_dir()
    lines = out.splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith("warning:"))
    assert lines[index + 1] == "  .demo.xa-old-1a2b3c4d"


def test_skills_share_dry_run_says_what_the_run_does_with_a_leftover(home, run_xa):
    # Batch 4, item G: after the move the leftover's files are in ~/.agents/skills, so the run deletes it.
    make_skill(claude(home), "demo", extra={"ref.md": "r"})
    leftover = claude(home) / ".demo.xa-old-1a2b3c4d"
    shutil.copytree(claude(home) / "demo", leftover)
    code, out, _ = run_xa("skills", "share", "demo", "--dry-run")
    assert code == 0 and "would remove ~/.claude/skills/.demo.xa-old-1a2b3c4d" in out
    assert "does not delete it" not in out and leftover.is_dir()
    assert run_xa("skills", "share", "demo")[0] == 0
    assert not os.path.lexists(leftover)


def test_skills_share_deletes_the_leftover_of_that_skill(home, run_xa):
    leftover = _user_leftover(home)
    make_skill(claude(home), "demo", extra={"ref.md": "r"})
    assert run_xa("skills", "share", "demo")[0] == 0
    assert not os.path.lexists(leftover)


def test_status_only_reports_a_leftover(home, run_xa):
    leftover = _user_leftover(home)
    _, data = status_json(run_xa)
    finding = next(f for f in data["findings"] if f["code"] == "xa-old-leftover")
    assert finding["fix"] == "Run `xa skills link demo`: it deletes the folder."
    assert leftover.is_dir()


def test_skills_link_dry_run_keeps_the_leftover(home, run_xa):
    leftover = _user_leftover(home)
    code, out, _ = run_xa("skills", "link", "demo", "--dry-run")
    assert code == 0 and "would remove ~/.claude/skills/.demo.xa-old-1a2b3c4d" in out
    assert leftover.is_dir()


def test_skills_link_reports_a_leftover_it_cannot_delete(home, run_xa, monkeypatch):
    _user_leftover(home)

    def locked(path):
        raise PermissionError(13, "locked by an editor")

    monkeypatch.setattr(skills, "remove_set_aside", locked)
    code, _, err = run_xa("skills", "link", "demo")
    assert code == 1
    assert "locked by an editor" in err and "  .demo.xa-old-1a2b3c4d" in err.splitlines()
    assert "relative to ~/.claude/skills" in err


def test_status_puts_no_unsafe_skill_name_into_a_command(home, run_xa):
    # Round 4 addendum 2, S1: a skill folder from elsewhere could be named like shell syntax.
    make_skill(agents(home), "a$(echo X)")
    make_skill(agents(home), "plain")
    _, data = status_json(run_xa)
    fixes = {f["message"].split()[1]: f for f in data["findings"] if f["code"] == "skill-not-in-claude"}
    assert fixes["plain"]["fix"] == "Run `xa skills link plain`." and "path" not in fixes["plain"]
    unsafe = fixes["a$(echo"]
    assert "$(echo X)" not in unsafe["fix"] and unsafe["path"] == "a$(echo X)"


def test_link_error_puts_no_unsafe_name_into_a_command(home, run_xa):
    name = "a$(echo X)&b'c"
    make_skill(agents(home), name)
    make_skill(claude(home), name, body="a different copy")
    code, _, err = run_xa("skills", "link", name)
    assert code == 2
    assert "run `xa skills share <the name below>`" in err and f"  {name}" in err.splitlines()


# --- batch 4, L5: on Linux and macOS, links under home are relative symlinks ------------------


def _keep_in(home: Path, folder: Path, *names: str) -> None:
    """Keep ~/.<name> in folder/<name>, reached through a symlink (a dotfiles setup)."""
    for name in names:
        real = folder / name
        real.mkdir(parents=True)
        os.symlink(real, home / f".{name}", target_is_directory=True)


@pytest.mark.skipif(sys.platform == "win32", reason="xa makes junctions on Windows")
@pytest.mark.parametrize(
    ("kept", "expected"),
    [
        ((), ("..", "..", ".agents", "skills", "demo")),
        (("claude",), ("..", "..", "..", ".agents", "skills", "demo")),
        (("claude", "agents"), ("..", "..", "agents", "skills", "demo")),
    ],
    ids=["plain home", "~/.claude in dotfiles", "both in dotfiles"],
)
def test_skills_link_writes_a_relative_symlink_under_home(home, tmp_path, run_xa, kept, expected):
    if not symlinks_supported(tmp_path):
        pytest.skip("this system cannot create symlinks")
    _keep_in(home, home / "dotfiles", *kept)
    make_skill(agents(home), "demo")
    assert run_xa("skills", "link", "demo")[0] == 0
    assert os.readlink(claude(home) / "demo") == os.path.join(*expected)
    assert (claude(home) / "demo" / "SKILL.md").is_file()
    code, out, _ = run_xa("skills", "link", "demo")
    assert code == 0 and "already" in out
    _, data = status_json(run_xa)
    assert not any(f["code"] == "skill-link-broken" for f in data["findings"])


@pytest.mark.skipif(sys.platform == "win32", reason="xa makes junctions on Windows")
def test_skills_share_writes_a_relative_symlink_with_claude_in_dotfiles(home, tmp_path, run_xa):
    if not symlinks_supported(tmp_path):
        pytest.skip("this system cannot create symlinks")
    _keep_in(home, home / "dotfiles", "claude")
    make_skill(claude(home), "demo")
    assert run_xa("skills", "share", "demo")[0] == 0
    assert os.readlink(claude(home) / "demo") == os.path.join("..", "..", "..", ".agents", "skills", "demo")
    assert (claude(home) / "demo" / "SKILL.md").is_file()


@pytest.mark.skipif(sys.platform == "win32", reason="xa makes junctions on Windows")
def test_skills_link_writes_an_absolute_symlink_outside_home(home, tmp_path, run_xa):
    if not symlinks_supported(tmp_path):
        pytest.skip("this system cannot create symlinks")
    _keep_in(home, tmp_path / "elsewhere", "claude")  # ~/.claude lives outside home
    make_skill(agents(home), "demo")
    assert run_xa("skills", "link", "demo")[0] == 0
    assert os.readlink(claude(home) / "demo") == os.path.realpath(agents(home) / "demo")


def test_status_explains_skills_whose_names_differ_only_in_case(home, run_xa):
    # Batch 4, L7: share and link refuse such names, so status must not suggest them.
    make_skill(agents(home), "Demo")
    make_skill(claude(home), "demo", body=skill_text("Demo"))
    _, data = status_json(run_xa)
    case = next(f for f in data["findings"] if f["code"] == "skill-name-case")
    assert case["level"] == "warning"
    assert "~/.agents/skills/Demo" in case["message"] and "~/.claude/skills/demo" in case["message"]
    assert "Windows and macOS" in case["message"] and "Rename" in case["fix"]
    assert "skill-not-in-claude" not in codes(data)
    assert not any("`xa skills" in f["fix"] for f in data["findings"])  # no command to copy
    assert run_xa("skills", "link", "Demo")[0] == 2  # the command it does not suggest is refused


def test_status_warns_about_skill_md_spelled_in_another_case(home, run_xa):
    write(agents(home) / "demo" / "skill.md", skill_text("demo"))
    _, data = status_json(run_xa)
    case = next(f for f in data["findings"] if f["code"] == "skill-md-case")
    assert "~/.agents/skills/demo/skill.md" in case["message"] and case["fix"] == "Rename it to SKILL.md."


def test_status_header_keeps_a_gap_when_every_name_is_short(home, run_xa):
    # Batch 4, L6: names shorter than SKILL used to give the header SKILLWHERE.
    make_skill(agents(home), "ab")
    make_skill(agents(home), "x")
    code, out, _ = run_xa("skills", "status")
    assert code == 0
    header = next(line for line in out.splitlines() if line.startswith("SKILL"))
    assert header.startswith("SKILL  WHERE")
    rows = [line for line in out.splitlines() if line.startswith(("ab ", "x "))]
    assert rows and all(row.index("~/") == header.index("WHERE") for row in rows)
