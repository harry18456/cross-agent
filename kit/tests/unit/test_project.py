from __future__ import annotations

import codecs
import errno
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from xa import fsutil
from xa import project as project_mod
from xa.fsutil import XaError

from .helpers import (
    make_broken_link,
    make_link,
    make_skill,
    skill_text,
    symlinks_supported,
    tree_snapshot,
    write,
)


def agents(p: Path) -> Path:
    return p / ".agents" / "skills"


def claude(p: Path) -> Path:
    return p / ".claude" / "skills"


def backups(home: Path) -> Path:
    return home / ".agents" / "xa" / "backups"


@pytest.fixture
def templates(tmp_path) -> Path:
    """Same layout as the real templates; the handoff format lives in the handoff skill."""
    root = tmp_path / "fake-templates" / "project"
    write(root / "AGENTS.md", "# Project rules\n")
    write(root / ".agents" / "skills" / "handoff" / "SKILL.md", skill_text("handoff"))
    write(root / ".agents" / "skills" / "resume" / "SKILL.md", skill_text("resume"))
    write(root / "__pycache__" / "junk.pyc", b"\0")
    return root


# --- link ------------------------------------------------------------------------------


def test_link_fresh_project_creates_both_sides(home, project, run_xa):
    code, out, _ = run_xa("link", project)
    assert code == 0
    assert agents(project).is_dir() and not fsutil.is_link(agents(project))
    assert fsutil.is_link(claude(project))
    assert fsutil.points_to(claude(project), agents(project))
    assert f"link: created {fsutil.LINK_WORD} .claude/skills -> .agents/skills" in out.splitlines()


@pytest.mark.skipif(os.name != "nt", reason="junctions exist only on Windows")
def test_link_uses_a_junction_on_windows(home, project, run_xa):
    run_xa("link", project)
    assert fsutil.is_junction(claude(project))


def test_link_makes_skills_visible_through_claude(home, project, run_xa):
    make_skill(agents(project), "demo")
    run_xa("link", project)
    assert (claude(project) / "demo" / "SKILL.md").is_file()


def test_link_is_idempotent(home, project, run_xa):
    run_xa("link", project)
    code, out, _ = run_xa("link", project)
    assert code == 0
    assert "OK" in out


def test_link_refuses_wrong_target(home, project, tmp_path, run_xa):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    agents(project).mkdir(parents=True)
    make_link(claude(project), elsewhere)
    code, _, _err = run_xa("link", project)
    assert code == 2
    assert fsutil.points_to(claude(project), elsewhere)


def test_link_refuses_broken_link(home, project, tmp_path, run_xa):
    make_broken_link(claude(project), tmp_path / "gone")

    def listing():  # rglob would walk into the broken link on Python 3.11
        return sorted(os.listdir(project)), sorted(os.listdir(project / ".claude"))

    before = listing()
    code, _, err = run_xa("link", project)
    assert code == 2
    assert "broken" in err
    assert listing() == before


def test_link_replaces_empty_real_folder(home, project, run_xa):
    claude(project).mkdir(parents=True)
    assert run_xa("link", project)[0] == 0
    assert fsutil.points_to(claude(project), agents(project))


def test_link_moves_no_skill_without_migrate(home, project, run_xa):
    # Decision 0012: the other side becomes the link (see test_skill_layouts).
    make_skill(claude(project), "demo")
    before = tree_snapshot(claude(project))
    assert run_xa("link", project)[0] == 0
    assert tree_snapshot(claude(project)) == before
    assert not fsutil.is_link(claude(project))


def test_link_refuses_file_in_place_of_folder(home, project, run_xa):
    write(claude(project), "not a folder")
    assert run_xa("link", project)[0] == 2


def test_link_refuses_agents_skills_file(home, project, run_xa):
    write(agents(project), "not a folder")
    assert run_xa("link", project)[0] == 2
    assert not os.path.lexists(claude(project))


def test_link_refuses_broken_agents_link(home, project, tmp_path, run_xa):
    make_broken_link(agents(project), tmp_path / "gone")
    assert run_xa("link", project)[0] == 2


def test_link_refuses_reverse_link(home, project, run_xa):
    make_skill(claude(project), "demo")
    make_link(agents(project), claude(project))
    code, _, _err = run_xa("link", project, "--migrate")
    assert code == 2
    assert (claude(project) / "demo" / "SKILL.md").is_file()


def test_link_refuses_missing_project(home, tmp_path, run_xa):
    assert run_xa("link", tmp_path / "nope")[0] == 2


def test_link_dry_run_changes_nothing(home, project, tmp_path, run_xa):
    before = tree_snapshot(tmp_path)  # home and project
    code, out, _ = run_xa("link", project, "--dry-run")
    assert code == 0
    assert tree_snapshot(tmp_path) == before
    assert "would" in out


# --- migrate ---------------------------------------------------------------------------


def test_migrate_moves_and_dedupes(home, project, run_xa):
    make_skill(claude(project), "moved", extra={"ref/a.md": "a"})
    make_skill(claude(project), "dup")
    make_skill(agents(project), "dup")
    make_skill(agents(project), "kept")
    moved_content = tree_snapshot(claude(project) / "moved")
    code, _out, _ = run_xa("link", project, "--migrate")
    assert code == 0
    assert fsutil.points_to(claude(project), agents(project))
    assert tree_snapshot(agents(project) / "moved") == moved_content
    assert sorted(p.name for p in agents(project).iterdir()) == ["dup", "kept", "moved"]
    saved = list(backups(home).glob(f"*/projects/{project.name}/.claude/skills/dup/SKILL.md"))
    assert len(saved) == 1


def test_migrate_removes_link_already_pointing_at_agents(home, project, run_xa):
    make_skill(agents(project), "demo")
    make_link(claude(project) / "demo", agents(project) / "demo")
    assert run_xa("link", project, "--migrate")[0] == 0
    assert fsutil.points_to(claude(project), agents(project))
    assert (agents(project) / "demo" / "SKILL.md").is_file()


@pytest.mark.parametrize("problem", ["conflict", "loose-file", "foreign-link"])
def test_migrate_aborts_without_changing_anything(home, project, tmp_path, run_xa, problem):
    make_skill(claude(project), "fine")
    if problem == "conflict":
        make_skill(claude(project), "demo")
        make_skill(agents(project), "demo", body=skill_text("demo", "Other."))
    elif problem == "loose-file":
        write(claude(project) / "notes.txt", "x")
    else:
        elsewhere = make_skill(tmp_path / "elsewhere", "demo")
        make_link(claude(project) / "demo", elsewhere)
    before = tree_snapshot(project)
    code, _, _err = run_xa("link", project, "--migrate")
    assert code == 2
    assert tree_snapshot(project) == before
    assert not fsutil.is_link(claude(project))
    assert not backups(home).exists()


def test_migrate_dry_run_changes_nothing(home, project, tmp_path, run_xa):
    make_skill(claude(project), "demo")
    make_skill(claude(project), "dup")
    make_skill(agents(project), "dup")
    before = tree_snapshot(tmp_path)  # home and project
    code, out, _ = run_xa("link", project, "--migrate", "--dry-run")
    assert code == 0
    assert tree_snapshot(tmp_path) == before
    assert "would move .claude/skills/demo" in out


def test_link_refuses_writes_through_links_leaving_project(home, project, tmp_path, run_xa):
    outside = tmp_path / "outside"
    outside.mkdir()
    make_link(project / ".agents", outside)
    make_skill(claude(project), "demo")
    code, _, _err = run_xa("link", project, "--migrate")
    assert code == 2
    assert not (outside / "skills").exists()


# --- init -------------------------------------------------------------------------------


def test_init_copies_templates_gitignore_and_links(home, project, templates, capsys):
    code = project_mod.run_init(home, project, template_dir=templates)
    out = capsys.readouterr().out
    assert code == 0
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == "# Project rules\n"
    assert (agents(project) / "handoff" / "SKILL.md").is_file()
    assert (agents(project) / "resume" / "SKILL.md").is_file()
    assert not (project / "__pycache__").exists()
    assert (project / ".gitignore").read_text(encoding="utf-8") == "/HANDOFF.md\n.claude/skills\n"
    assert fsutil.points_to(claude(project), agents(project))
    assert "xa doctor" in out


def test_init_skips_existing_files(home, project, templates, capsys):
    write(project / "AGENTS.md", "mine\n")
    project_mod.run_init(home, project, template_dir=templates)
    out = capsys.readouterr().out
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == "mine\n"
    assert "skipped" in out and "AGENTS.md" in out


def test_init_appends_only_missing_gitignore_lines(home, project, templates):
    original = codecs.BOM_UTF8 + b"node_modules\r\n/.claude/skills\r\n"
    write(project / ".gitignore", original)
    project_mod.run_init(home, project, template_dir=templates)
    data = (project / ".gitignore").read_bytes()
    assert data == original + b"/HANDOFF.md\r\n"
    saved = list(backups(home).glob(f"*/projects/{project.name}/.gitignore"))
    assert saved and saved[0].read_bytes() == original


def test_init_gitignore_without_final_newline(home, project, templates):
    write(project / ".gitignore", "dist")
    project_mod.run_init(home, project, template_dir=templates)
    assert (project / ".gitignore").read_text(encoding="utf-8") == "dist\n/HANDOFF.md\n.claude/skills\n"


@pytest.mark.parametrize("text", [".claude/skills\nHANDOFF.md\n", "/.claude/skills\n/HANDOFF.md\n"])
def test_init_leaves_complete_gitignore_alone(home, project, templates, text):
    write(project / ".gitignore", text)
    project_mod.run_init(home, project, template_dir=templates)
    assert not backups(home).exists()


def test_init_dry_run_writes_nothing(home, project, templates, tmp_path, capsys):
    before = tree_snapshot(tmp_path)  # home and project
    code = project_mod.run_init(home, project, dry_run=True, template_dir=templates)
    out = capsys.readouterr().out
    assert code == 0
    assert tree_snapshot(tmp_path) == before
    assert "would create AGENTS.md" in out
    assert "+.claude/skills" in out


def test_init_creates_missing_project_folder(home, tmp_path, templates):
    target = tmp_path / "new" / "proj"
    assert project_mod.run_init(home, target, template_dir=templates) == 0
    assert (target / "AGENTS.md").is_file()


def test_init_reports_link_problem_but_keeps_other_work(home, project, templates, tmp_path, capsys):
    (tmp_path / "elsewhere").mkdir()
    make_link(claude(project), tmp_path / "elsewhere")
    code = project_mod.run_init(home, project, template_dir=templates)
    out = capsys.readouterr().out
    assert code == 1
    assert (project / "AGENTS.md").is_file()
    assert (project / ".gitignore").is_file()
    assert "link: not done: .claude/skills is a wrong " in out


def test_init_refuses_template_paths_leaving_project(home, project, templates, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    make_link(project / ".agents", outside)
    with pytest.raises(fsutil.UnsafePathError):
        project_mod.run_init(home, project, template_dir=templates)
    assert list(outside.iterdir()) == []
    assert not (project / "AGENTS.md").exists()


def test_init_refuses_file_as_project(home, tmp_path, templates):
    f = write(tmp_path / "file.txt", "x")
    with pytest.raises(fsutil.XaError):
        project_mod.run_init(home, f, template_dir=templates)


def test_init_cli_uses_packaged_templates(home, project, templates, monkeypatch, run_xa):
    monkeypatch.setattr(project_mod, "default_template_dir", lambda: templates)
    code, _out, _ = run_xa("init", project)
    assert code == 0
    assert (project / "AGENTS.md").is_file()


def test_init_errors_when_templates_missing(home, project, tmp_path, monkeypatch, run_xa):
    monkeypatch.setattr(project_mod, "default_template_dir", lambda: tmp_path / "nothing")
    assert run_xa("init", project)[0] == 2


def test_default_template_dir_points_into_package():
    path = project_mod.default_template_dir()
    assert path.name == "project"
    assert Path(str(path)).parent.name == "templates"


def test_gitignore_missing_helper(project):
    assert project_mod.gitignore_missing(project) == ["/HANDOFF.md", ".claude/skills"]
    write(project / ".gitignore", "HANDOFF.md\n")
    assert project_mod.gitignore_missing(project) == [".claude/skills"]
    write(project / ".gitignore", ".agents/HANDOFF.md\n")
    assert project_mod.gitignore_missing(project) == ["/HANDOFF.md", ".claude/skills"]


def test_link_accepts_dangling_link_to_the_folder_it_creates(home, project, run_xa):
    run_xa("link", project)
    os.rmdir(agents(project))
    assert fsutil.entry_state(claude(project), agents(project)) == "broken"
    code, _out, _ = run_xa("link", project)
    assert code == 0
    assert agents(project).is_dir()
    assert fsutil.points_to(claude(project), agents(project))


def test_init_reports_unreadable_gitignore_and_continues(home, project, templates, capsys):
    write(project / ".gitignore", b"\xff\xfe bad")
    code = project_mod.run_init(home, project, template_dir=templates)
    out = capsys.readouterr().out
    assert code == 1
    assert ".gitignore: not changed" in out
    assert (project / ".gitignore").read_bytes() == b"\xff\xfe bad"
    assert fsutil.points_to(claude(project), agents(project))


def test_backup_paths_are_shown_with_tilde(home, project, templates, capsys):
    write(project / ".gitignore", "dist\n")
    project_mod.run_init(home, project, template_dir=templates)
    out = capsys.readouterr().out
    assert "(backup: ~/.agents/xa/backups/" in out


def test_messages_use_past_tense_after_changes(home, project, templates, capsys):
    project_mod.run_init(home, project, dry_run=True, template_dir=templates)
    dry = capsys.readouterr().out
    assert f"link: would create {fsutil.LINK_WORD} .claude/skills -> .agents/skills" in dry
    assert "file(s) to create" in dry
    project_mod.run_init(home, project, template_dir=templates)
    done = capsys.readouterr().out
    assert f"link: created {fsutil.LINK_WORD} .claude/skills -> .agents/skills" in done
    assert "file(s) created" in done


# --- review round 2 --------------------------------------------------------------------------


def test_init_keeps_an_old_handoff_line(home, project, templates):
    # Item 17: the handoff file moved to the repo root; old lines stay untouched.
    write(project / ".gitignore", ".agents/HANDOFF.md\n")
    project_mod.run_init(home, project, template_dir=templates)
    assert (project / ".gitignore").read_text(encoding="utf-8") == ".agents/HANDOFF.md\n/HANDOFF.md\n.claude/skills\n"


@pytest.mark.parametrize("command", ["init", "link"])
def test_project_commands_refuse_the_home_folder(home, tmp_path, monkeypatch, templates, run_xa, command):
    # Item 1: never junction ~/.claude/skills as a whole.
    monkeypatch.setattr(project_mod, "default_template_dir", lambda: templates)
    make_skill(claude(home), "mine")
    before = tree_snapshot(tmp_path)
    for target in (home, home.parent):
        code, _, err = run_xa(command, target)
        assert code == 2
        assert "xa skills share" in err and "xa skills link" in err
    assert tree_snapshot(tmp_path) == before


def test_project_commands_refuse_path_home_with_another_home_option(split_homes, templates, monkeypatch, run_xa):
    monkeypatch.setattr(project_mod, "default_template_dir", lambda: templates)
    for command in ("init", "link"):
        assert run_xa(command, split_homes.user)[0] == 2
    assert not (split_homes.user / ".claude").exists()
    assert run_xa("init", split_homes.project)[0] == 0
    assert fsutil.points_to(claude(split_homes.project), agents(split_homes.project))


@pytest.mark.parametrize("name", [".claude", ".agents"])
def test_link_refuses_a_project_that_shares_home_tool_folders(home, project, run_xa, name):
    (home / name).mkdir()
    make_link(project / name, home / name)
    code, _, err = run_xa("link", project)
    assert code == 2
    assert name in err
    assert not os.path.lexists(home / ".claude" / "skills")


def test_link_refuses_when_claude_and_agents_are_the_same_folder(home, project, run_xa):
    # Item 8.
    (project / ".agents").mkdir()
    make_link(project / ".claude", project / ".agents")
    code, _, err = run_xa("link", project)
    assert code == 2
    assert "same folder" in err
    assert sorted(os.listdir(project / ".agents")) == []


def test_link_refuses_when_one_tool_folder_is_inside_the_other(home, project, run_xa):
    (project / ".claude" / "inner").mkdir(parents=True)
    make_link(project / ".agents", project / ".claude" / "inner")
    code, _, err = run_xa("link", project)
    assert code == 2
    assert "inside" in err
    assert os.listdir(project / ".claude" / "inner") == []


def test_migrate_moves_duplicates_into_the_backup_without_copying(home, project, run_xa, monkeypatch):
    # Item 6: one rename, never copy-then-delete.
    make_skill(claude(project), "dup", extra={"ref.md": "r"})
    make_skill(agents(project), "dup", extra={"ref.md": "r"})

    def no_copy(*args, **kwargs):
        raise AssertionError("migration must not copy files")

    monkeypatch.setattr(fsutil, "copy_tree", no_copy)
    monkeypatch.setattr(fsutil.shutil, "copy2", no_copy)
    code, out, _ = run_xa("link", project, "--migrate")
    assert code == 0
    assert fsutil.points_to(claude(project), agents(project))
    saved = list(backups(home).glob(f"*/projects/{project.name}/.claude/skills/dup/ref.md"))
    assert len(saved) == 1
    assert "link: moved .claude/skills into the backup: ~/.agents/xa/backups/" in out


def test_migrate_prints_each_step_when_it_is_done(home, project, run_xa):
    make_skill(claude(project), "moved")
    make_skill(claude(project), "dup")
    make_skill(agents(project), "dup")
    out = run_xa("link", project, "--migrate")[1].splitlines()
    moved = out.index("link: moved .claude/skills/moved to .agents/skills/moved")
    retired = next(i for i, line in enumerate(out) if line.startswith("link: moved .claude/skills into the backup"))
    linked = out.index(f"link: created {fsutil.LINK_WORD} .claude/skills -> .agents/skills")
    assert moved < retired < linked


def test_migrate_sets_duplicates_aside_when_the_backup_is_on_another_volume(home, project, run_xa, monkeypatch):
    make_skill(claude(project), "dup")
    make_skill(agents(project), "dup")

    def cross_volume(self, path):
        raise OSError(errno.EXDEV, "cross-device link")

    monkeypatch.setattr(fsutil.Scope, "stash", cross_volume)
    code, out, _ = run_xa("link", project, "--migrate")
    assert code == 0
    assert fsutil.points_to(claude(project), agents(project))
    assert not [n for n in os.listdir(project / ".claude") if ".xa-old-" in n]
    assert list(backups(home).glob(f"*/projects/{project.name}/.claude/skills/dup/SKILL.md"))
    assert ".skills.xa-old-" in out


def test_migrate_moves_duplicates_back_when_the_link_fails(home, project, run_xa, monkeypatch):
    make_skill(claude(project), "moved")
    make_skill(claude(project), "dup")
    make_skill(agents(project), "dup")

    def fail(link, target, root=None):
        raise OSError("no junctions today")

    monkeypatch.setattr(project_mod, "create_dir_link", fail)
    code, _, err = run_xa("link", project, "--migrate")
    assert code == 1
    assert not fsutil.is_link(claude(project))
    assert (claude(project) / "dup" / "SKILL.md").is_file()
    assert (agents(project) / "moved" / "SKILL.md").is_file()
    assert "moved .claude/skills back" in err


def test_migrate_failure_after_a_change_exits_1(home, project, run_xa, monkeypatch):
    make_skill(claude(project), "a")
    make_skill(claude(project), "b")
    real_move = fsutil.move_dir
    calls = []

    def second_fails(src, dst, exit_code=2):
        calls.append(src)
        if len(calls) == 2:
            raise fsutil.XaError("simulated: destination exists", exit_code)
        real_move(src, dst, exit_code)

    monkeypatch.setattr(project_mod, "move_dir", second_fails)
    code, out, err = run_xa("link", project, "--migrate")
    assert code == 1
    assert "link: moved .claude/skills/a to .agents/skills/a" in out
    assert "simulated" in err


def test_migrate_refuses_moves_between_volumes(home, project, run_xa, monkeypatch):
    make_skill(claude(project), "demo")
    monkeypatch.setattr(project_mod, "same_volume", lambda a, b: False)
    before = tree_snapshot(project)
    code, _, err = run_xa("link", project, "--migrate")
    assert code == 2
    assert "volume" in err
    assert tree_snapshot(project) == before


def test_init_reports_gitignore_that_resolves_outside(home, project, templates, tmp_path, monkeypatch, capsys):
    # Item 4: check the real location before reading .gitignore.
    write(project / ".gitignore", "dist\n")
    real = os.path.realpath
    monkeypatch.setattr(
        os.path,
        "realpath",
        lambda p, *a, **k: str(tmp_path / "outside" / ".gitignore") if str(p).endswith(".gitignore") else real(p, *a, **k),
    )
    code = project_mod.run_init(home, project, template_dir=templates)
    out = capsys.readouterr().out
    assert code == 1
    assert ".gitignore: not changed: refusing to read" in out
    assert (project / ".gitignore").read_text(encoding="utf-8") == "dist\n"


def test_init_template_write_failure_exits_1(home, project, templates, monkeypatch):
    real_write = fsutil.Scope.write
    calls = []

    def second_fails(self, path, data, mode=None):
        calls.append(path)
        if len(calls) == 2:
            raise PermissionError(13, "Permission denied")
        return real_write(self, path, data, mode)

    monkeypatch.setattr(fsutil.Scope, "write", second_fails)
    with pytest.raises(XaError) as info:
        project_mod.run_init(home, project, template_dir=templates)
    assert info.value.exit_code == 1
    assert "1 file(s) were created before" in str(info.value)



# --- review round 3 ----------------------------------------------------------------------------


def _exdev(self, path):
    raise OSError(errno.EXDEV, "cross-device link")


def test_migrate_stash_failure_before_any_change_exits_2(home, project, run_xa, monkeypatch):
    # Item 5: only duplicates, so retiring .claude/skills is the first change.
    make_skill(claude(project), "dup")
    make_skill(agents(project), "dup")

    def locked(src, dst):
        raise PermissionError(13, "locked")

    monkeypatch.setattr(fsutil, "rename_path", locked)
    before = tree_snapshot(project)
    code, _, err = run_xa("link", project, "--migrate")
    assert code == 2
    assert "Nothing was changed" in err
    assert tree_snapshot(project) == before
    assert list(backups(home).iterdir()) == []


def test_migrate_move_back_failure_says_how_to_recover(home, project, run_xa, monkeypatch):
    # Item 4.
    make_skill(claude(project), "dup")
    make_skill(agents(project), "dup")

    def no_link(link, target, root=None):
        raise OSError("no junctions today")

    def locked(src, dst):
        raise OSError("locked by an editor")

    monkeypatch.setattr(project_mod, "create_dir_link", no_link)
    monkeypatch.setattr(project_mod, "rename_path", locked)
    code, _, err = run_xa("link", project, "--migrate")
    assert code == 1
    for part in ("no junctions today", "locked by an editor", "~/.agents/xa/backups/", "run `xa link`"):
        assert part in err


def test_link_warns_about_leftover_copies(home, project, run_xa):
    # Item 1. Round 4: "dup" is not in .agents/skills, so xa keeps the folder and shows its path.
    leftover = make_skill(project / ".claude" / ".skills.xa-old-1a2b3c4d", "dup").parent
    code, out, _ = run_xa("link", project)
    assert code == 0
    lines = out.splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith("warning:"))
    assert ".claude/.skills.xa-old-1a2b3c4d" in lines[index] and "git add -A" in lines[index]
    assert "relative to the project folder" in lines[index]
    assert lines[index + 1] == "  .claude/.skills.xa-old-1a2b3c4d"
    assert "rm -rf" not in out and "rmdir" not in out
    assert leftover.is_dir()


@pytest.mark.skipif(sys.platform == "win32", reason="xa makes junctions on Windows")
def test_project_link_is_a_relative_symlink_that_survives_a_rename(home, tmp_path, run_xa):
    # Batch 4, L5: a real symlink, so only where xa makes symlinks.
    if not symlinks_supported(tmp_path):
        pytest.skip("this system cannot create symlinks")
    project = tmp_path / "work" / "proj"
    project.mkdir(parents=True)
    assert run_xa("link", project)[0] == 0
    assert os.readlink(claude(project)) == os.path.join("..", ".agents", "skills")
    renamed = project.rename(tmp_path / "work" / "renamed")
    code, out, _ = run_xa("link", renamed)
    assert code == 0 and "link: OK" in out


def test_link_accepts_an_absolute_symlink_that_is_right(home, project, tmp_path, monkeypatch, run_xa):
    if not symlinks_supported(tmp_path):
        pytest.skip("this system cannot create symlinks")
    agents(project).mkdir(parents=True)
    claude(project).parent.mkdir(parents=True)
    os.symlink(os.path.abspath(agents(project)), claude(project), target_is_directory=True)
    before = os.readlink(claude(project))
    code, out, _ = run_xa("link", project)
    assert code == 0 and "link: OK" in out and os.readlink(claude(project)) == before


@pytest.mark.parametrize("command", ["link", "init"])
def test_a_broken_link_left_by_a_moved_project_is_replaced(home, project, tmp_path, run_xa, command):
    # Batch 4, L8: the project moved, so its .claude/skills points at the old .agents/skills.
    old = tmp_path / "old" / "proj" / ".agents" / "skills"
    make_broken_link(claude(project), old)
    shown = fsutil.read_link_target(claude(project)).as_posix()
    before = tree_snapshot(project)
    code, out, _ = run_xa(command, project, "--dry-run")
    assert code == 0 and f"would remove broken link .claude/skills (it pointed to {shown})" in out
    assert tree_snapshot(project) == before
    code, out, _ = run_xa(command, project)
    assert code == 0
    assert f"removed broken link .claude/skills (it pointed to {shown})" in out
    assert fsutil.points_to(claude(project), agents(project))
    code, out, _ = run_xa("link", project)
    assert code == 0 and "link: OK" in out


@pytest.mark.parametrize("gone", ["gone", "old/agents/skills", "old/.agents/other", "old/.agents/skills/demo"])
def test_other_broken_links_are_still_refused(home, project, tmp_path, run_xa, gone):
    make_broken_link(claude(project), tmp_path / gone)
    before = tree_snapshot(project)
    code, _, err = run_xa("link", project)
    assert code == 2 and "broken" in err
    assert tree_snapshot(project) == before


def test_link_names_the_command_that_removes_a_link_here(home, project, tmp_path, run_xa):
    # Batch 4, L3.
    make_broken_link(claude(project), tmp_path / "gone")
    code, _, err = run_xa("link", project)
    assert code == 2 and f"remove it ({fsutil.REMOVE_LINK_COMMAND})" in err


def test_link_and_doctor_show_a_wrong_link_target_the_same_way(home, project, tmp_path, run_xa):
    # Batch 4, L3: both show where the link points as read_link_target reads it.
    (tmp_path / "elsewhere").mkdir()
    make_link(claude(project), tmp_path / "elsewhere")
    expected = fsutil.link_target_display(claude(project), project)
    assert expected == fsutil.read_link_target(claude(project)).as_posix()  # outside the project: absolute
    _, _, err = run_xa("link", project)
    assert f"to {expected};" in err
    _, out, _ = run_xa("doctor", project, "--no-global", "--json")
    finding = next(f for f in json.loads(out) if f["code"] == "claude-skills-link-wrong")
    assert f"to {expected}," in finding["message"]
    assert f"({fsutil.REMOVE_LINK_COMMAND} .claude/skills)" in finding["fix"]


def test_link_never_prints_a_project_path_with_shell_syntax(home, tmp_path, run_xa):
    # Batch 4, item G: the path of a leftover xa keeps is shown relative to the project folder.
    project = tmp_path / "work" / "proj$(touch pwned)"
    make_skill(project / ".claude" / ".skills.xa-old-1a2b3c4d", "dup")
    code, out, err = run_xa("link", project)
    assert code == 0 and "  .claude/.skills.xa-old-1a2b3c4d" in out.splitlines()
    assert "$(" not in out + err


def test_migrate_dry_run_says_what_the_run_does_with_a_leftover(home, project, run_xa):
    # Batch 4, item G: the move brings the leftover's files into .agents/skills, so the run deletes it.
    make_skill(claude(project), "dup", extra={"ref.md": "r"})
    leftover = make_skill(project / ".claude" / ".skills.xa-old-1a2b3c4d", "dup", extra={"ref.md": "r"}).parent
    code, out, _ = run_xa("link", project, "--migrate", "--dry-run")
    assert code == 0 and "would remove .claude/.skills.xa-old-1a2b3c4d" in out
    assert "does not delete it" not in out and leftover.is_dir()
    code, out, _ = run_xa("link", project, "--migrate")
    assert code == 0 and "removed .claude/.skills.xa-old-1a2b3c4d" in out
    assert not os.path.lexists(leftover)


def test_migrate_cleanup_deletes_skill_md_first(home, project, run_xa, monkeypatch):
    make_skill(claude(project), "dup", extra={"ref.md": "r"})
    make_skill(agents(project), "dup", extra={"ref.md": "r"})
    monkeypatch.setattr(fsutil.Scope, "stash", _exdev)
    calls = []
    real = project_mod.remove_set_aside
    monkeypatch.setattr(project_mod, "remove_set_aside", lambda path: (calls.append(path), real(path)))
    assert run_xa("link", project, "--migrate")[0] == 0
    assert len(calls) == 1 and calls[0].name.startswith(".skills.xa-old-")
    assert fsutil.find_leftovers(project / ".claude") == []


def test_migrate_interrupted_cleanup_prints_the_leftover_hint(home, project, run_xa, monkeypatch):
    make_skill(claude(project), "dup")
    make_skill(agents(project), "dup")
    monkeypatch.setattr(fsutil.Scope, "stash", _exdev)

    def interrupt(path):
        raise KeyboardInterrupt

    monkeypatch.setattr(project_mod, "remove_set_aside", interrupt)
    try:
        code, out, err = run_xa("link", project, "--migrate")
    except KeyboardInterrupt:
        pytest.fail("KeyboardInterrupt escaped from xa")
    assert code == 130
    assert fsutil.points_to(claude(project), agents(project))
    leftovers = fsutil.find_leftovers(project / ".claude")
    assert len(leftovers) == 1
    # Round 4: the copy matches .agents/skills, so the next `xa link` deletes it.
    assert "git add -A" in out + err and "Run `xa link`: it deletes the folder." in out + err
    assert "rm -rf" not in out + err



def test_init_asks_git_which_lines_are_missing(home, git_repo, templates):
    # Item 7: `.claude/` already keeps .claude/skills out of git.
    write(git_repo / ".gitignore", ".claude/\n")
    project_mod.run_init(home, git_repo, template_dir=templates)
    assert (git_repo / ".gitignore").read_text(encoding="utf-8") == ".claude/\n/HANDOFF.md\n"


def test_init_without_git_counts_a_parent_folder_line(home, project, templates):
    write(project / ".gitignore", ".claude/\n")
    project_mod.run_init(home, project, template_dir=templates)
    assert (project / ".gitignore").read_text(encoding="utf-8") == ".claude/\n/HANDOFF.md\n"



# --- review round 4, item 2 -------------------------------------------------------------------------


def test_init_adds_lines_that_only_personal_rules_cover(home, git_repo, templates):
    # A teammate's clone has no .git/info/exclude: the shared .gitignore needs the lines.
    write(git_repo / ".git" / "info" / "exclude", "/HANDOFF.md\n.claude/\n")
    project_mod.run_init(home, git_repo, template_dir=templates)
    assert (git_repo / ".gitignore").read_text(encoding="utf-8") == "/HANDOFF.md\n.claude/skills\n"


# Batch 4, item A: only an explicit ! rule keeps a path in git; xa warns about it and leaves it.
EXPLICIT_BANGS = "/HANDOFF.md\n!HANDOFF.md\n.claude/skills\n!.claude/skills/\n"
ALLOWLIST = "*\n!*/\n!*.md\n!.gitignore\n"


def _assert_bang_warnings(out: str) -> None:
    assert "as you chose" not in out
    assert (
        ".gitignore: warning: not adding /HANDOFF.md: line 2 of .gitignore (!HANDOFF.md) keeps HANDOFF.md in git, "
        "so `git add -A` would commit the handoff notes. To ignore it, add the line /HANDOFF.md after line 2 of "
        ".gitignore."
    ) in out
    assert (
        ".gitignore: warning: not adding .claude/skills: line 4 of .gitignore (!.claude/skills/) keeps .claude/skills "
        "in git, so `git add -A` would commit the skill copies in it. To ignore it, add the line .claude/skills after "
        "line 4 of .gitignore."
    ) in out


def test_init_warns_about_an_explicit_bang_rule_and_keeps_it(home, git_repo, templates, capsys):
    write(git_repo / ".gitignore", EXPLICIT_BANGS)
    project_mod.run_init(home, git_repo, template_dir=templates)
    assert (git_repo / ".gitignore").read_text(encoding="utf-8") == EXPLICIT_BANGS
    _assert_bang_warnings(capsys.readouterr().out)


def test_init_warns_about_an_explicit_bang_rule_without_git(home, project, templates, capsys):
    write(project / ".gitignore", EXPLICIT_BANGS)
    project_mod.run_init(home, project, template_dir=templates)
    assert (project / ".gitignore").read_text(encoding="utf-8") == EXPLICIT_BANGS
    _assert_bang_warnings(capsys.readouterr().out)


def _git_would_add(git, repo) -> str:
    return subprocess.run(
        [git, "-C", str(repo), "add", "-A", "--dry-run"], capture_output=True, text=True, check=True
    ).stdout


@pytest.mark.parametrize("text", [ALLOWLIST, ".*\n!.claude/\n!.gitignore\n"])
def test_init_appends_after_broad_bang_rules_so_git_ignores_both(home, git, git_repo, templates, text, capsys):
    write(git_repo / ".gitignore", text)
    write(git_repo / "HANDOFF.md", "---\nstatus: open\n---\n")
    project_mod.run_init(home, git_repo, template_dir=templates)
    expected = text + "/HANDOFF.md\n.claude/skills\n"
    assert (git_repo / ".gitignore").read_text(encoding="utf-8") == expected
    added = _git_would_add(git, git_repo)
    assert "HANDOFF.md" not in added and ".claude/skills" not in added
    assert "AGENTS.md" in added  # control: git still adds the rest
    capsys.readouterr()
    project_mod.run_init(home, git_repo, template_dir=templates)
    assert (git_repo / ".gitignore").read_text(encoding="utf-8") == expected
    assert ".gitignore: OK" in capsys.readouterr().out


# Batch 4, item B: git reports another rule once the junction exists; init decides once, before it does.
B_TEXT = "/HANDOFF.md\n.claude/*\n!.claude/settings.json\n.claude/skills/\n"


def test_init_decides_gitignore_once_whether_or_not_the_link_exists(home, git, git_repo, templates, capsys):
    write(git_repo / ".gitignore", B_TEXT)
    project_mod.run_init(home, git_repo, dry_run=True, template_dir=templates)
    assert ".gitignore: OK" in capsys.readouterr().out
    for _ in range(2):
        project_mod.run_init(home, git_repo, template_dir=templates)
        assert (git_repo / ".gitignore").read_text(encoding="utf-8") == B_TEXT
        assert ".gitignore: OK" in capsys.readouterr().out
    assert fsutil.points_to(claude(git_repo), agents(git_repo))
    assert ".claude/skills" not in _git_would_add(git, git_repo)  # git agrees: the link is ignored


def test_init_dry_run_predicts_the_lines_it_adds(home, git, git_repo, templates, capsys):
    write(git_repo / ".gitignore", ALLOWLIST)
    project_mod.run_init(home, git_repo, dry_run=True, template_dir=templates)
    dry = capsys.readouterr().out
    assert "+/HANDOFF.md" in dry and "+.claude/skills" in dry
    project_mod.run_init(home, git_repo, template_dir=templates)
    assert (git_repo / ".gitignore").read_text(encoding="utf-8") == ALLOWLIST + "/HANDOFF.md\n.claude/skills\n"



# --- review round 4 addendum ------------------------------------------------------------------------


def test_init_twice_keeps_gitignore_when_a_listed_file_is_tracked(home, git, git_repo, templates):
    # Item 1: git check-ignore calls a tracked file not ignored even with a rule; init must not add it again.
    text = "/HANDOFF.md\n.claude/skills\n"
    write(git_repo / ".gitignore", text)
    write(git_repo / "HANDOFF.md", "x\n")
    subprocess.run([git, "-C", str(git_repo), "add", "-f", "HANDOFF.md"], check=True, capture_output=True)
    for _ in range(2):
        project_mod.run_init(home, git_repo, template_dir=templates)
        assert (git_repo / ".gitignore").read_text(encoding="utf-8") == text


def test_init_adds_the_skills_line_next_to_a_folder_only_rule(home, git_repo, templates):
    # Item 5: ".claude/skills/" matches folders only, and .claude/skills is a link.
    write(git_repo / ".gitignore", "/HANDOFF.md\n.claude/skills/\n")
    for _ in range(2):
        project_mod.run_init(home, git_repo, template_dir=templates)
        assert (git_repo / ".gitignore").read_text(encoding="utf-8") == "/HANDOFF.md\n.claude/skills/\n.claude/skills\n"



def _shared_leftover(project: Path) -> Path:
    make_skill(agents(project), "dup", extra={"ref.md": "r"})
    leftover = make_skill(project / ".claude" / ".skills.xa-old-1a2b3c4d", "dup", extra={"ref.md": "r"}).parent
    (leftover / "dup" / "SKILL.md").unlink()  # half deleted
    return leftover


def test_link_deletes_a_leftover_whose_files_are_all_shared(home, project, run_xa):
    # Round 4 addendum, item 3.
    leftover = _shared_leftover(project)
    code, out, _ = run_xa("link", project)
    assert code == 0
    assert not os.path.lexists(leftover)
    assert "removed .claude/.skills.xa-old-1a2b3c4d" in out
    backups = list((home / ".agents" / "xa" / "backups").rglob("ref.md"))
    assert len(backups) == 1 and agents(project).joinpath("dup", "ref.md").read_text() == "r"


def test_link_dry_run_keeps_the_leftover(home, project, run_xa):
    leftover = _shared_leftover(project)
    code, out, _ = run_xa("link", project, "--dry-run")
    assert code == 0 and "would remove .claude/.skills.xa-old-1a2b3c4d" in out
    assert leftover.is_dir()


def test_refused_link_keeps_the_leftover(home, project, tmp_path, run_xa):
    leftover = _shared_leftover(project)
    (tmp_path / "elsewhere").mkdir()
    make_link(claude(project), tmp_path / "elsewhere")
    code, _, err = run_xa("link", project)
    assert code == 2
    assert leftover.is_dir() and "xa link" in err


def test_link_ignores_a_folder_with_a_crafted_leftover_name(home, project, run_xa):
    # Round 4 addendum 2, S1: never treat (or print) such a name as something xa made.
    crafted = make_skill(project / ".claude" / ".$(echo X).xa-old-1a2b3c4d", "dup").parent
    code, out, err = run_xa("link", project)
    assert code == 0 and crafted.is_dir()
    assert "$(echo X)" not in out + err


def test_link_reports_a_leftover_it_cannot_delete(home, project, run_xa, monkeypatch):
    leftover = _shared_leftover(project)

    def locked(path):
        raise PermissionError(13, "locked by an editor")

    monkeypatch.setattr(project_mod, "remove_set_aside", locked)
    code, _, err = run_xa("link", project)
    assert code == 1
    assert "locked by an editor" in err
    assert "Check the folder, then delete it yourself. Its path, relative to the project folder:" in err
    assert f"  {leftover.relative_to(project).as_posix()}" in err.splitlines()


# --- the last lines of xa init: xa guide while AGENTS.md has open TODO lines ----------------------

ASK = 'Tell any agent in this folder: "Run xa guide and follow it with me."'
CHECK = "Next: run `xa doctor` to check the setup."


@pytest.mark.parametrize("extra", [(), ("--dry-run",)])
def test_init_points_to_the_guide_while_the_template_has_todos(home, project, run_xa, extra):
    for _run in range(2):
        code, out, _ = run_xa("init", project, *extra)
        assert code == 0
        assert out.splitlines()[-1] == f"Next: AGENTS.md has 11 TODO lines. {ASK}"
        assert CHECK not in out


@pytest.mark.parametrize("extra", [(), ("--dry-run",)])
@pytest.mark.parametrize(
    "text, last",
    [
        ("# Shop\n\n- Lint: `TODO` (when there is code)\n", f"Next: AGENTS.md has 1 TODO line. {ASK}"),
        ("# Shop\n\nNever leave TODO comments in the code. See HANDOFF.md.\n", CHECK),
    ],
)
def test_init_counts_the_todos_of_a_file_it_did_not_create(home, project, run_xa, text, last, extra):
    # The first text gets the handoff rules, the second one stays as it is.
    write(project / "AGENTS.md", text)
    assert run_xa("init", project, *extra)[1].splitlines()[-1] == last


@pytest.mark.parametrize("extra", [("--dry-run",), ()])
def test_init_counts_the_todos_that_are_left_after_the_run(home, project, run_xa, extra):
    # The content of CLAUDE.md takes the place of a template that nobody filled in.
    template = (project_mod.default_template_dir() / "AGENTS.md").read_bytes()
    write(project / "AGENTS.md", template)
    write(project / "CLAUDE.md", "# Shop\n\nUse tabs.\n")
    assert run_xa("init", project, *extra)[1].splitlines()[-1] == CHECK


@pytest.mark.parametrize("extra", [("--dry-run",), ()])
def test_init_counts_the_todos_also_when_it_leaves_the_files_alone(home, project, run_xa, extra):
    write(project / "AGENTS.md", "# Shop\n\n- Setup: TODO\n- Test: TODO\n")
    write(project / "CLAUDE.md", "# Other\n")
    code, out, _ = run_xa("init", project, *extra)
    assert code == 1 and "instructions: not done" in out
    assert out.splitlines()[-1] == f"Next: AGENTS.md has 2 TODO lines. {ASK}"


def test_init_survives_an_agents_md_it_cannot_read(home, project, run_xa):
    write(project / "AGENTS.md", b"\xff\xfe TODO")
    code, out, _ = run_xa("init", project)
    assert code == 1 and out.splitlines()[-1] == CHECK


def test_init_keeps_the_mcp_line_after_the_guide_line(home, project, run_xa):
    write(project / ".mcp.json", json.dumps({"mcpServers": {"fs": {"command": "npx"}}}))
    last = run_xa("init", project)[1].splitlines()[-2:]
    assert last == [f"Next: AGENTS.md has 11 TODO lines. {ASK}", "MCP: run `xa mcp` to give every tool the same servers."]


def test_init_does_not_copy_the_guide(home, project, run_xa):
    assert run_xa("init", project)[0] == 0
    assert not [rel for rel in tree_snapshot(project) if rel.endswith("guide.md")]
