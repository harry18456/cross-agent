from __future__ import annotations

import errno
import inspect
import os
import stat
import sys
from datetime import datetime
from pathlib import Path

import pytest

from xa import fsutil
from xa.fsutil import Backup, Scope, TextDoc, XaError

from .helpers import make_broken_link, make_link, make_skill, symlinks_supported, write

windows_only = pytest.mark.skipif(os.name != "nt", reason="junctions exist only on Windows")
STAMP = datetime(2026, 12, 19, 8, 30, 5)


def _target(tmp_path: Path, name: str = "target") -> Path:
    target = tmp_path / name
    write(target / "f.txt", "hi")
    return target


# --- network paths (batch 4, item D) --------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        r"\??\UNC\host\share\x.md",
        "/??/UNC/host/share/x.md",
        r"\??\GLOBALROOT\Device\Mup\host\share\x.md",
        "/??/GLOBALROOT/Device/Mup/host/share/x.md",
        "\\??/unc\\host/share",
        r"\??\Global\UNC\host\share",
    ],
)
def test_is_network_path_knows_the_nt_forms(path):
    assert fsutil.is_network_path(path)


@pytest.mark.parametrize("path", [r"\??\C:\x.md", "/??/c:/x.md", r"\??\D:", r"C:\x.md", "docs/x.md", "~/x.md", r"\x.md"])
def test_is_network_path_keeps_local_paths_local(path):
    assert not fsutil.is_network_path(path)


# --- links -------------------------------------------------------------------


@windows_only
def test_winapi_create_junction_takes_target_first(tmp_path):
    import _winapi

    target = _target(tmp_path)
    link = tmp_path / "link"
    _winapi.CreateJunction(str(target), str(link))
    assert fsutil.is_junction(link)
    assert os.path.samefile(link, target)
    os.rmdir(link)


def test_create_dir_link_makes_target_visible(tmp_path):
    target = _target(tmp_path)
    link = tmp_path / "link"
    fsutil.create_dir_link(link, target)
    assert fsutil.is_link(link)
    assert not fsutil.is_link(target)
    assert (link / "f.txt").read_text() == "hi"
    assert fsutil.points_to(link, target)


@windows_only
def test_create_dir_link_makes_a_junction_on_windows(tmp_path):
    target = _target(tmp_path)
    link = tmp_path / "link"
    fsutil.create_dir_link(link, target)
    assert fsutil.is_junction(link)
    assert not os.path.islink(link)
    assert fsutil.link_kind(link) == "junction"
    assert fsutil.link_kind(target) is None


def test_isjunction_by_reparse_tag_runs_on_every_platform(tmp_path):
    # Batch 4, L1: Python 3.11 uses it on every system; Windows-only names must not break it.
    folder = tmp_path / "d"
    folder.mkdir()
    file = write(tmp_path / "f.txt", "x")
    for path in (folder, file, tmp_path / "missing"):
        assert fsutil._isjunction_by_reparse_tag(path) is False


def test_isjunction_by_reparse_tag_without_the_windows_constant(tmp_path, monkeypatch):
    monkeypatch.delattr(fsutil.stat, "IO_REPARSE_TAG_MOUNT_POINT", raising=False)
    assert fsutil._isjunction_by_reparse_tag(tmp_path) is False
    monkeypatch.setattr(fsutil.sys, "platform", "linux")
    assert fsutil._isjunction_by_reparse_tag(tmp_path) is False


def test_the_command_that_removes_a_link_fits_the_platform():
    # Batch 4, L3: rmdir cannot remove a symlink on Linux and macOS.
    assert fsutil.REMOVE_LINK_COMMAND == ("rmdir" if sys.platform == "win32" else "unlink")


@windows_only
def test_reparse_tag_fallback_detects_junctions(tmp_path):
    target = _target(tmp_path)
    link = make_link(tmp_path / "link", target)
    assert fsutil._isjunction_by_reparse_tag(link) is True
    assert fsutil._isjunction_by_reparse_tag(target) is False
    assert fsutil._isjunction_by_reparse_tag(tmp_path / "missing") is False


@windows_only
def test_read_link_target_strips_extended_prefix(tmp_path):
    target = _target(tmp_path)
    link = make_link(tmp_path / "link", target)
    resolved = fsutil.read_link_target(link)
    assert not str(resolved).startswith("\\\\?\\")
    assert fsutil.same_path(resolved, target)


def test_strip_extended_prefix_variants():
    assert fsutil._strip_extended_prefix("\\\\?\\C:\\x") == "C:\\x"
    assert fsutil._strip_extended_prefix("\\??\\C:\\x") == "C:\\x"
    assert fsutil._strip_extended_prefix("\\\\?\\UNC\\srv\\share") == "\\\\srv\\share"
    assert fsutil._strip_extended_prefix("/plain/path") == "/plain/path"


def test_entry_state_covers_every_case(tmp_path):
    expected = _target(tmp_path, "expected")
    other = _target(tmp_path, "other")
    real_dir = tmp_path / "d"
    real_dir.mkdir()
    a_file = write(tmp_path / "f", "x")
    ok = make_link(tmp_path / "ok", expected)
    wrong = make_link(tmp_path / "wrong", other)
    broken = make_broken_link(tmp_path / "broken", tmp_path / "gone")

    assert fsutil.entry_state(tmp_path / "none", expected) == "missing"
    assert fsutil.entry_state(real_dir, expected) == "dir"
    assert fsutil.entry_state(a_file, expected) == "file"
    assert fsutil.entry_state(ok, expected) == "ok"
    assert fsutil.entry_state(wrong, expected) == "wrong"
    assert fsutil.entry_state(broken, expected) == "broken"


def test_points_to_accepts_chained_links(tmp_path):
    expected = _target(tmp_path, "expected")
    middle = make_link(tmp_path / "middle", expected)
    outer = make_link(tmp_path / "outer", middle)
    assert fsutil.points_to(outer, expected)


def test_remove_link_keeps_target_content(tmp_path):
    target = _target(tmp_path)
    link = make_link(tmp_path / "link", target)
    fsutil.remove_link(link)
    assert not os.path.lexists(link)
    assert (target / "f.txt").read_text() == "hi"


@windows_only
def test_remove_link_uses_rmdir_for_junctions(tmp_path, monkeypatch):
    target = _target(tmp_path)
    link = make_link(tmp_path / "link", target)
    calls = []
    real_rmdir, real_unlink = os.rmdir, os.unlink
    monkeypatch.setattr(fsutil.os, "rmdir", lambda p: (calls.append("rmdir"), real_rmdir(p)))
    monkeypatch.setattr(fsutil.os, "unlink", lambda p: (calls.append("unlink"), real_unlink(p)))
    fsutil.remove_link(link)
    assert calls == ["rmdir"]


def test_remove_link_uses_unlink_for_symlinks(tmp_path, monkeypatch):
    if not symlinks_supported(tmp_path):
        pytest.skip("this machine cannot create symlinks")
    target = _target(tmp_path)
    link = tmp_path / "sym"
    os.symlink(target, link, target_is_directory=True)
    calls = []
    real_unlink = os.unlink
    monkeypatch.setattr(fsutil.os, "unlink", lambda p: (calls.append("unlink"), real_unlink(p)))
    fsutil.remove_link(link)
    assert calls == ["unlink"]
    assert (target / "f.txt").exists()


def test_remove_link_refuses_real_directory(tmp_path):
    real = _target(tmp_path)
    with pytest.raises(XaError):
        fsutil.remove_link(real)
    assert real.exists()


def test_remove_tree_refuses_links(tmp_path):
    target = _target(tmp_path)
    link = make_link(tmp_path / "link", target)
    with pytest.raises(XaError):
        fsutil.remove_tree(link)
    assert (target / "f.txt").exists()


def test_remove_tree_never_follows_nested_links(tmp_path):
    outside = _target(tmp_path, "outside")
    tree = tmp_path / "tree"
    write(tree / "sub" / "a.txt", "a")
    make_link(tree / "sub" / "lnk", outside)
    fsutil.remove_tree(tree)
    assert not os.path.lexists(tree)
    assert (outside / "f.txt").read_text() == "hi"


def test_remove_tree_deletes_read_only_files(tmp_path):
    tree = tmp_path / "tree"
    ro = write(tree / "ro.txt", "x")
    os.chmod(ro, stat.S_IREAD)
    fsutil.remove_tree(tree)
    assert not tree.exists()


def test_move_dir_moves_whole_tree(tmp_path):
    src = _target(tmp_path, "src")
    dst = tmp_path / "a" / "dst"
    dst.parent.mkdir()
    fsutil.move_dir(src, dst)
    assert not src.exists()
    assert (dst / "f.txt").read_text() == "hi"


def test_move_dir_refuses_existing_destination(tmp_path):
    src = _target(tmp_path, "src")
    dst = _target(tmp_path, "dst")
    with pytest.raises(XaError):
        fsutil.move_dir(src, dst)
    assert (src / "f.txt").exists()


def test_move_dir_reports_cross_volume_moves(tmp_path, monkeypatch):
    src = _target(tmp_path, "src")

    def fail(a, b):
        raise OSError(errno.EXDEV, "cross-device link")

    monkeypatch.setattr(fsutil.os, "rename", fail)
    with pytest.raises(XaError, match="volume"):
        fsutil.move_dir(src, tmp_path / "dst")
    assert (src / "f.txt").exists()


# --- hashing -------------------------------------------------------------------


def test_tree_hash_depends_only_on_relative_paths_and_content(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "elsewhere" / "b"
    for root in (a, b):
        write(root / "SKILL.md", "same")
        write(root / "scripts" / "run.sh", "echo hi")
    assert fsutil.tree_hash(a) == fsutil.tree_hash(b)

    write(b / "scripts" / "run.sh", "echo bye")
    assert fsutil.tree_hash(a) != fsutil.tree_hash(b)


def test_tree_hash_sees_renames_and_extra_files(tmp_path):
    a = write(tmp_path / "a" / "x.md", "1").parent
    b = write(tmp_path / "b" / "y.md", "1").parent
    assert fsutil.tree_hash(a) != fsutil.tree_hash(b)
    c = write(tmp_path / "c" / "x.md", "1").parent
    write(c / "extra.md", "")
    assert fsutil.tree_hash(a) != fsutil.tree_hash(c)


def test_tree_hash_follows_top_level_link(tmp_path):
    target = _target(tmp_path)
    link = make_link(tmp_path / "link", target)
    assert fsutil.tree_hash(link) == fsutil.tree_hash(target)


def test_tree_differences_lists_changed_and_missing_files(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    write(a / "SKILL.md", "1")
    write(b / "SKILL.md", "2")
    write(a / "only-a.md", "")
    write(b / "only-b.md", "")
    assert fsutil.tree_differences(a, b) == [
        "differs: SKILL.md",
        "only in first: only-a.md",
        "only in second: only-b.md",
    ]


# --- containment ---------------------------------------------------------------


def test_is_within_handles_prefix_tricks(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    assert fsutil.is_within(root / "a" / "b", root)
    assert fsutil.is_within(root, root)
    assert not fsutil.is_within(root / ".." / "x", root)
    assert not fsutil.is_within(tmp_path / "rootx", root)


def test_ensure_within_raises_for_escapes(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    with pytest.raises(fsutil.UnsafePathError):
        fsutil.ensure_within(root / ".." / "evil.txt", root)


def test_ensure_within_resolve_catches_link_escape(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = _target(tmp_path, "outside")
    make_link(root / "esc", outside)
    fsutil.ensure_within(root / "esc" / "f.txt", root)  # lexically fine
    with pytest.raises(fsutil.UnsafePathError):
        fsutil.ensure_within(root / "esc" / "f.txt", root, resolve=True)


@pytest.mark.parametrize(
    "name",
    ["", ".", "..", "...", "a/b", "a\\b", "../x", "/abs", "C:\\x", "C:x", "x.", "x ", "a\0b", ".hidden"],
)
def test_validate_name_rejects_unsafe_names(name):
    with pytest.raises(XaError):
        fsutil.validate_name(name)


@pytest.mark.parametrize("name", ["code-review", "my_skill", "x1", "ünïcode"])
def test_validate_name_accepts_folder_names(name):
    assert fsutil.validate_name(name) == name


def test_home_display_uses_tilde(tmp_path):
    home = tmp_path / "home"
    assert fsutil.home_display(home / ".claude" / "skills", home) == "~/.claude/skills"
    assert fsutil.home_display(home, home) == "~"
    other = tmp_path / "other" / "f.md"
    assert fsutil.home_display(other, home) == other.as_posix()


# --- writing -------------------------------------------------------------------


def test_atomic_write_creates_parents_and_leaves_no_temp(tmp_path):
    path = tmp_path / "a" / "b" / "x.md"
    fsutil.atomic_write(path, b"hello")
    assert path.read_bytes() == b"hello"
    assert [p.name for p in path.parent.iterdir()] == ["x.md"]


def test_atomic_write_replaces_via_xa_tmp_file_in_same_dir(tmp_path, monkeypatch):
    path = write(tmp_path / "x.md", "old")
    seen = []
    real_replace = os.replace

    def spy(src, dst):
        seen.append(Path(src))
        real_replace(src, dst)

    monkeypatch.setattr(fsutil.os, "replace", spy)
    fsutil.atomic_write(path, b"new")
    assert path.read_bytes() == b"new"
    assert seen[0].parent == path.parent
    assert seen[0].suffix == ".xa-tmp"
    assert not seen[0].name.endswith(".md")


def test_atomic_write_cleans_up_on_failure(tmp_path, monkeypatch):
    path = write(tmp_path / "d" / "x.md", "old")

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(fsutil.os, "replace", boom)
    with pytest.raises(OSError):
        fsutil.atomic_write(path, b"new")
    assert path.read_bytes() == b"old"
    assert [p.name for p in path.parent.iterdir()] == ["x.md"]


# --- text documents --------------------------------------------------------------


def test_textdoc_round_trips_bom_and_crlf():
    raw = b"\xef\xbb\xbfa\r\nb\r\n"
    doc = TextDoc.from_bytes(raw)
    assert doc.bom is True
    assert doc.newline == "\r\n"
    assert doc.text == "a\r\nb\r\n"
    assert doc.encode(doc.text) == raw


def test_textdoc_defaults_to_lf_without_bom():
    doc = TextDoc.from_bytes(b"")
    assert (doc.bom, doc.newline, doc.text) == (False, "\n", "")
    assert TextDoc.from_bytes(b"a\nb\r\nc\n").newline == "\n"


def test_textdoc_rejects_invalid_utf8():
    with pytest.raises(XaError):
        TextDoc.from_bytes(b"\xff\xfe bad")


def test_split_lines_splits_only_on_newline():
    text = "a\x0cb\r\nc\u2028d\ne"
    assert fsutil.split_lines(text) == ["a\x0cb\r\n", "c\u2028d\n", "e"]
    assert "".join(fsutil.split_lines(text)) == text
    assert fsutil.split_lines("") == []


def test_to_newline_converts_lf_text():
    assert fsutil.to_newline("a\nb\n", "\r\n") == "a\r\nb\r\n"
    assert fsutil.to_newline("a\nb\n", "\n") == "a\nb\n"
    assert fsutil.normalize_newlines("a\r\nb\rc\n") == "a\nb\nc\n"


# --- backups ----------------------------------------------------------------------


def test_backup_keeps_path_relative_to_home(home):
    f = write(home / ".codex" / "AGENTS.md", "x")
    backup = Backup(home, now=STAMP)
    dest = backup.save_home(f)
    assert dest == home / ".agents" / "xa" / "backups" / "20261219-083005" / ".codex" / "AGENTS.md"
    assert dest.read_text() == "x"


def test_backup_puts_project_files_under_projects(home, project):
    f = write(project / ".gitignore", "x")
    dest = Backup(home, now=STAMP).save_project(project, f)
    root = home / ".agents" / "xa" / "backups" / "20261219-083005"
    assert dest == root / "projects" / project.name / ".gitignore"
    assert dest.read_text() == "x"


def test_backup_copies_directories_and_records_nested_links(home, tmp_path):
    outside = _target(tmp_path, "outside")
    skill = home / ".claude" / "skills" / "demo"
    write(skill / "SKILL.md", "body")
    make_link(skill / "shared", outside)
    dest = Backup(home, now=STAMP).save_home(skill)
    assert (dest / "SKILL.md").read_text() == "body"
    marker = dest / "shared.xa-link.txt"
    assert marker.exists()
    assert not os.path.lexists(dest / "shared")


def test_backup_creates_nothing_until_used(home):
    Backup(home, now=STAMP)
    assert not (home / ".agents").exists()


def test_backup_never_reuses_an_existing_folder(home):
    existing = home / ".agents" / "xa" / "backups" / "20261219-083005"
    existing.mkdir(parents=True)
    f = write(home / "x.md", "x")
    dest = Backup(home, now=STAMP).save_home(f)
    assert dest.parent.name == "20261219-083005-2"


def test_backup_keeps_first_copy_of_a_file(home):
    f = write(home / "x.md", "first")
    backup = Backup(home, now=STAMP)
    dest = backup.save_home(f)
    f.write_text("second")
    assert backup.save_home(f) == dest
    assert dest.read_text() == "first"


def test_backup_refuses_paths_outside_home(home, tmp_path):
    outside = write(tmp_path / "elsewhere.md", "x")
    with pytest.raises(fsutil.UnsafePathError):
        Backup(home, now=STAMP).save_home(outside)


# --- scope -------------------------------------------------------------------------


def test_scope_write_backs_up_existing_file(home):
    f = write(home / ".codex" / "AGENTS.md", "old")
    scope = Scope.for_home(home, Backup(home, now=STAMP))
    saved = scope.write(f, b"new")
    assert f.read_bytes() == b"new"
    assert saved is not None and saved.read_text() == "old"
    assert scope.backup.root.name == "20261219-083005"


def test_scope_write_new_file_needs_no_backup(home):
    scope = Scope.for_home(home, Backup(home, now=STAMP))
    assert scope.write(home / ".copilot" / "copilot-instructions.md", b"x") is None
    assert not (home / ".agents").exists()


def test_scope_refuses_writes_outside_root(home, tmp_path):
    scope = Scope.for_home(home, Backup(home, now=STAMP))
    with pytest.raises(fsutil.UnsafePathError):
        scope.write(tmp_path / "evil.md", b"x")
    assert not (tmp_path / "evil.md").exists()


def test_project_scope_refuses_writes_through_links_leaving_project(home, project, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    make_link(project / ".codex", outside)
    scope = Scope.for_project(project, Backup(home, now=STAMP))
    with pytest.raises(fsutil.UnsafePathError):
        scope.write(project / ".codex" / "config.toml", b"x")
    assert not (outside / "config.toml").exists()


def test_scope_delete_backs_up_then_removes(home):
    f = write(home / ".claude" / "rules" / "xa-shared.md", "gen")
    scope = Scope.for_home(home, Backup(home, now=STAMP))
    saved = scope.delete(f)
    assert not f.exists()
    assert saved.read_text() == "gen"


def test_scope_write_goes_through_file_symlinks(home, tmp_path):
    if not symlinks_supported(tmp_path):
        pytest.skip("this machine cannot create symlinks")
    real = write(home / "dotfiles" / "AGENTS.md", "old")
    link = home / ".codex" / "AGENTS.md"
    link.parent.mkdir(parents=True)
    os.symlink(real, link)
    Scope.for_home(home, Backup(home, now=STAMP)).write(link, b"new")
    assert os.path.islink(link)
    assert real.read_bytes() == b"new"


def test_atomic_write_keeps_existing_file_mode(tmp_path):
    path = write(tmp_path / "d" / "x.md", "old")
    os.chmod(path, 0o640)
    before = stat.S_IMODE(os.stat(path).st_mode)
    fsutil.atomic_write(path, b"new")
    assert stat.S_IMODE(os.stat(path).st_mode) == before


def test_atomic_write_new_file_uses_default_mode(tmp_path):
    path = tmp_path / "d" / "new.md"
    fsutil.atomic_write(path, b"x")
    umask = os.umask(0)
    os.umask(umask)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o666 & ~umask


def test_backup_of_file_symlink_copies_content(home, tmp_path):
    if not symlinks_supported(tmp_path):
        pytest.skip("this machine cannot create symlinks")
    real = write(home / "dotfiles" / "AGENTS.md", "content")
    link = home / ".codex" / "AGENTS.md"
    link.parent.mkdir(parents=True)
    os.symlink(real, link)
    dest = Backup(home, now=STAMP).save_home(link)
    assert dest.read_text() == "content"


def test_atomic_write_retries_transient_permission_errors(tmp_path, monkeypatch):
    # Windows virus scanners and indexers briefly lock freshly written files.
    path = write(tmp_path / "d" / "x.md", "old")
    real_replace = os.replace
    failures = [PermissionError(5, "Access is denied")] * 2

    def flaky(src, dst):
        if failures:
            raise failures.pop()
        real_replace(src, dst)

    monkeypatch.setattr(fsutil.os, "replace", flaky)
    monkeypatch.setattr(fsutil.time, "sleep", lambda s: None)
    fsutil.atomic_write(path, b"new")
    assert path.read_bytes() == b"new"


def test_atomic_write_gives_up_on_lasting_permission_errors(tmp_path, monkeypatch):
    path = write(tmp_path / "d" / "x.md", "old")
    calls = []

    def locked(src, dst):
        calls.append(src)
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(fsutil.os, "replace", locked)
    monkeypatch.setattr(fsutil.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        fsutil.atomic_write(path, b"new")
    assert len(calls) == len(fsutil.RETRY_DELAYS) + 1
    assert path.read_bytes() == b"old"
    assert [p.name for p in path.parent.iterdir()] == ["x.md"]


def test_move_dir_retries_transient_permission_errors(tmp_path, monkeypatch):
    src = _target(tmp_path, "src")
    real_rename = os.rename
    failures = [PermissionError(5, "Access is denied")]

    def flaky(a, b):
        if failures:
            raise failures.pop()
        real_rename(a, b)

    monkeypatch.setattr(fsutil.os, "rename", flaky)
    monkeypatch.setattr(fsutil.time, "sleep", lambda s: None)
    fsutil.move_dir(src, tmp_path / "dst")
    assert (tmp_path / "dst" / "f.txt").exists()


def test_tree_differences_uses_given_labels(tmp_path):
    a = write(tmp_path / "a" / "first.md", "1").parent
    b = write(tmp_path / "b" / "second.md", "1").parent
    assert fsutil.tree_differences(a, b, "Claude copy", "shared copy") == [
        "only in Claude copy: first.md",
        "only in shared copy: second.md",
    ]


# --- review round 2 ------------------------------------------------------------------


def test_xa_error_keeps_details_and_has_a_one_line_form():
    exc = XaError("cannot do it", 2, details=["first reason", "second reason"])
    assert str(exc) == "cannot do it"
    assert exc.details == ["first reason", "second reason"]
    assert exc.oneline() == "cannot do it; first reason; second reason"
    assert XaError("plain").oneline() == "plain"


def test_ensure_within_names_the_real_path_and_the_link(tmp_path):
    # Item 14: say where the path really leads and which part is a link.
    root = tmp_path / "root"
    root.mkdir()
    outside = _target(tmp_path, "outside")
    make_link(root / "esc", outside)
    with pytest.raises(fsutil.UnsafePathError) as info:
        fsutil.ensure_within(root / "esc" / "f.txt", root, resolve=True)
    message = str(info.value)
    assert (outside / "f.txt").as_posix() in message
    assert f"{(root / 'esc').as_posix()} is a {fsutil.link_kind(root / 'esc')} to {outside.as_posix()}" in message


def test_ensure_within_message_uses_the_given_verb(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    with pytest.raises(fsutil.UnsafePathError, match="refusing to read"):
        fsutil.ensure_within(tmp_path / "other.txt", root, verb="read")


def test_replace_problem_accepts_a_plain_file(tmp_path):
    assert fsutil.replace_problem(write(tmp_path / "f.md", "x")) is None


def test_replace_problem_refuses_read_only_files(tmp_path):
    path = write(tmp_path / "f.md", "x")
    os.chmod(path, stat.S_IREAD)
    try:
        assert "read-only" in fsutil.replace_problem(path)
    finally:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)


def test_replace_problem_refuses_hard_linked_files(tmp_path):
    path = write(tmp_path / "f.md", "x")
    os.link(path, tmp_path / "twin.md")
    assert "2 hard links" in fsutil.replace_problem(path)


def test_replace_problem_refuses_folders(tmp_path):
    assert "not a regular file" in fsutil.replace_problem(tmp_path)


def test_parent_problem_finds_a_file_in_the_way(tmp_path):
    blocker = write(tmp_path / ".codex", "I am a file")
    assert fsutil.parent_problem(tmp_path / ".codex" / "AGENTS.md") == blocker
    assert fsutil.parent_problem(tmp_path / ".codex" / "deeper" / "AGENTS.md") == blocker
    assert fsutil.parent_problem(tmp_path / "new" / "deeper" / "AGENTS.md") is None


def test_parent_problem_reports_a_broken_link_parent(tmp_path):
    make_broken_link(tmp_path / ".codex", tmp_path / "gone")
    assert fsutil.parent_problem(tmp_path / ".codex" / "AGENTS.md") == tmp_path / ".codex"


def test_atomic_write_never_makes_the_temp_file_read_only(tmp_path, monkeypatch):
    # Item 2: a read-only bit on .xa-tmp would make the temp file hard to clean up.
    path = write(tmp_path / "d" / "x.md", "old")
    os.chmod(path, stat.S_IREAD)
    modes = []
    real_chmod = os.chmod

    def spy(target, mode, *args, **kwargs):
        if str(target).endswith(fsutil.TMP_SUFFIX):
            modes.append(mode)
        real_chmod(target, mode, *args, **kwargs)

    monkeypatch.setattr(fsutil.os, "chmod", spy)
    monkeypatch.setattr(fsutil.time, "sleep", lambda s: None)
    try:
        fsutil.atomic_write(path, b"new")
    except PermissionError:
        pass  # Windows cannot replace a read-only file; that is fine here
    finally:
        real_chmod(path, stat.S_IREAD | stat.S_IWRITE)
    assert modes and all(mode & stat.S_IWUSR for mode in modes)
    assert not [p for p in path.parent.iterdir() if p.name.endswith(fsutil.TMP_SUFFIX)]


def test_atomic_write_removes_a_temp_file_that_became_read_only(tmp_path, monkeypatch):
    path = write(tmp_path / "d" / "x.md", "old")

    def fail(src, dst):
        os.chmod(src, stat.S_IREAD)
        raise OSError("disk full")

    monkeypatch.setattr(fsutil.os, "replace", fail)
    with pytest.raises(OSError):
        fsutil.atomic_write(path, b"new")
    assert [p.name for p in path.parent.iterdir()] == ["x.md"]


def test_atomic_write_uses_the_given_mode(tmp_path, monkeypatch):
    path = tmp_path / "d" / "x.json"
    modes = []
    real_chmod = os.chmod

    def spy(target, mode, *args, **kwargs):
        modes.append(mode)
        real_chmod(target, mode, *args, **kwargs)

    monkeypatch.setattr(fsutil.os, "chmod", spy)
    fsutil.atomic_write(path, b"{}", mode=0o600)
    assert modes == [0o600]


def test_backup_folders_are_private_on_posix(home, monkeypatch):
    # Item 3: backups may hold secrets; on POSIX the folders are 0700.
    calls = []
    real_chmod = os.chmod

    def spy(target, mode, *args, **kwargs):
        calls.append((Path(target), mode))
        real_chmod(target, mode, *args, **kwargs)

    monkeypatch.setattr(fsutil, "POSIX", True)
    monkeypatch.setattr(fsutil.os, "chmod", spy)
    backup = Backup(home, now=STAMP)
    backup.save_home(write(home / "x.md", "x"))
    private = {path for path, mode in calls if mode == 0o700}
    assert backup.root in private
    assert backup.base in private
    assert backup.base.parent in private


def test_backup_folders_keep_default_mode_on_windows(home, monkeypatch):
    calls = []
    monkeypatch.setattr(fsutil, "POSIX", False)
    monkeypatch.setattr(fsutil.os, "chmod", lambda *a, **k: calls.append(a))
    root = Backup(home, now=STAMP).root  # creating the folders is the point
    assert root.is_dir()
    assert calls == []


def test_scope_stash_renames_a_folder_into_the_backup(home):
    # Item 6: one atomic rename instead of copy-then-delete.
    folder = home / ".claude" / "skills" / "demo"
    write(folder / "SKILL.md", "body")
    scope = Scope.for_home(home, Backup(home, now=STAMP))
    dest = scope.stash(folder)
    assert dest == scope.backup.root / ".claude" / "skills" / "demo"
    assert not os.path.lexists(folder)
    assert (dest / "SKILL.md").read_text() == "body"


def test_scope_stash_reports_cross_volume_renames(home, monkeypatch):
    folder = write(home / ".claude" / "skills" / "demo" / "SKILL.md", "body").parent

    def cross(src, dst):
        raise OSError(errno.EXDEV, "cross-device link")

    monkeypatch.setattr(fsutil.os, "rename", cross)
    with pytest.raises(OSError) as info:
        Scope.for_home(home, Backup(home, now=STAMP)).stash(folder)
    assert fsutil.is_cross_volume(info.value)
    assert (folder / "SKILL.md").exists()


def test_scope_save_can_record_the_original_location(home):
    aside = write(home / ".claude" / "skills" / ".demo.xa-old-1234" / "SKILL.md", "body").parent
    scope = Scope.for_home(home, Backup(home, now=STAMP))
    dest = scope.save(aside, as_path=home / ".claude" / "skills" / "demo")
    assert dest == scope.backup.root / ".claude" / "skills" / "demo"
    assert (dest / "SKILL.md").read_text() == "body"


def test_set_aside_renames_within_the_same_folder(tmp_path):
    folder = _target(tmp_path, "demo")
    aside = fsutil.set_aside(folder)
    assert aside.parent == tmp_path
    assert aside.name.startswith(".demo.xa-old-")
    assert (aside / "f.txt").exists()
    assert not os.path.lexists(folder)


def test_same_volume_compares_devices(tmp_path):
    a = _target(tmp_path, "a")
    b = _target(tmp_path, "b")
    assert fsutil.same_volume(a, b)


def test_remove_tree_clears_read_only_folders_and_retries(tmp_path, monkeypatch):
    root = _target(tmp_path, "root")
    sub = root / "sub"
    write(sub / "g.txt", "x")
    os.chmod(sub / "g.txt", stat.S_IREAD)
    real_unlink = os.unlink
    failures = [PermissionError(5, "Access is denied")]

    def flaky(path, *args, **kwargs):
        if failures and str(path).endswith("f.txt"):
            raise failures.pop()
        real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(fsutil.os, "unlink", flaky)
    monkeypatch.setattr(fsutil.time, "sleep", lambda s: None)
    fsutil.remove_tree(root)
    assert not root.exists()


def test_scope_extra_roots_back_up_under_their_label(home, tmp_path):
    # Item 10: CODEX_HOME may live outside home; its files are still backed up.
    codex_home = tmp_path / "codex-home"
    target = write(codex_home / "AGENTS.md", "old")
    scope = Scope.for_home(home, Backup(home, now=STAMP), extra=[(codex_home, "env-CODEX_HOME")])
    saved = scope.write(target, b"new")
    assert target.read_bytes() == b"new"
    assert saved == scope.backup.root / "env-CODEX_HOME" / "AGENTS.md"
    assert saved.read_text() == "old"


def test_scope_with_extra_roots_still_refuses_other_places(home, tmp_path):
    scope = Scope.for_home(home, Backup(home, now=STAMP), extra=[(tmp_path / "codex-home", "env-CODEX_HOME")])
    with pytest.raises(fsutil.UnsafePathError):
        scope.write(tmp_path / "elsewhere" / "x.md", b"x")


def test_link_word_matches_the_platform():
    assert fsutil.LINK_WORD == ("junction" if os.name == "nt" else "symlink")


@pytest.mark.skipif(os.name != "nt", reason="ERROR_NOT_SAME_DEVICE is a Windows error code")
def test_is_cross_volume_understands_the_windows_error():
    # Projects on D: with home on C: hit this on every migrate: winerror 17 maps to EXDEV.
    assert fsutil.is_cross_volume(OSError(None, "not same device", None, 17))
    assert not fsutil.is_cross_volume(OSError(None, "access denied", None, 5))



# --- review round 3 ----------------------------------------------------------------------------


def _read_only(path) -> bool:
    return bool(os.lstat(path).st_file_attributes & stat.FILE_ATTRIBUTE_READONLY)


def test_make_writable_never_changes_a_link_on_posix(tmp_path, monkeypatch):
    # Item 2: on POSIX, chmod follows a symlink and would change the target's mode.
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    make_link(link, target)
    calls = []
    monkeypatch.setattr(fsutil, "POSIX", True)
    monkeypatch.setattr(fsutil.os, "chmod", lambda *a, **k: calls.append(a[0]))
    fsutil._make_writable(link)
    assert calls == []
    fsutil._make_writable(target)
    assert calls == [target]


@pytest.mark.skipif(os.name != "nt", reason="read-only attributes on junctions are a Windows feature")
def test_make_writable_changes_only_the_junction_on_windows(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    make_link(link, target)
    os.chmod(link, stat.S_IREAD)
    assert _read_only(link) and not _read_only(target)
    fsutil._make_writable(link)
    assert not _read_only(link)
    assert not _read_only(target)


@pytest.mark.skipif(os.name != "nt", reason="read-only attributes on junctions are a Windows feature")
def test_remove_link_clears_a_read_only_junction_and_keeps_the_target(tmp_path):
    target = tmp_path / "target"
    write(target / "keep.md", "keep\n")
    link = tmp_path / "link"
    make_link(link, target)
    os.chmod(link, stat.S_IREAD)
    fsutil.remove_link(link)
    assert not os.path.lexists(link)
    assert (target / "keep.md").read_text(encoding="utf-8") == "keep\n"
    assert not _read_only(target)


def test_remove_link_retries_without_touching_links_on_posix(tmp_path, monkeypatch):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    make_link(link, target)
    monkeypatch.setattr(fsutil, "POSIX", True)
    chmods = []
    monkeypatch.setattr(fsutil.os, "chmod", lambda *a, **k: chmods.append(a[0]))
    remover = os.rmdir if fsutil.is_junction(link) else os.unlink
    attempts = []

    def flaky(path, *args, **kwargs):
        attempts.append(path)
        if len(attempts) == 1:
            raise PermissionError(13, "busy")
        return remover(path, *args, **kwargs)

    monkeypatch.setattr(fsutil.os, remover.__name__, flaky)
    fsutil.remove_link(link)
    assert not os.path.lexists(link)
    assert len(attempts) == 2
    assert chmods == []



def _fail_rename(src, dst):
    raise OSError(errno.EXDEV, "cross-device link")


def test_move_in_removes_the_folders_it_made_when_the_rename_fails(tmp_path, monkeypatch):
    # Item 5: a failed stash leaves no empty folders behind in the backup.
    home = tmp_path / "home"
    src = make_skill(home / "p" / ".claude" / "skills", "a").parent
    backup = Backup(home, now=STAMP)
    monkeypatch.setattr(fsutil, "rename_path", _fail_rename)
    with pytest.raises(OSError):
        backup.move_in(src, Path("projects/p/.claude/skills"))
    assert os.listdir(backup.base) == []
    assert (src / "a" / "SKILL.md").is_file()


def test_move_in_keeps_folders_that_hold_other_backups(tmp_path, monkeypatch):
    home = tmp_path / "home"
    backup = Backup(home, now=STAMP)
    saved = backup.copy_in(write(home / "notes.md", "n"), Path("projects/p/notes.md"))
    src = home / "p" / ".claude" / "skills"
    src.mkdir(parents=True)
    monkeypatch.setattr(fsutil, "rename_path", _fail_rename)
    with pytest.raises(OSError):
        backup.move_in(src, Path("projects/p/.claude/skills"))
    assert saved.is_file()
    assert not (backup.root / "projects" / "p" / ".claude").exists()


def test_move_in_refuses_an_existing_destination_with_exit_2(tmp_path):
    home = tmp_path / "home"
    backup = Backup(home, now=STAMP)
    src = home / "a"
    src.mkdir(parents=True)
    (backup.root / "a").mkdir()
    with pytest.raises(XaError) as info:
        backup.move_in(src, Path("a"))
    assert info.value.exit_code == 2
    assert src.is_dir()


def test_remove_set_aside_deletes_every_skill_md_first(tmp_path, monkeypatch):
    # Item 1: a half-deleted copy must never look like a skill.
    aside = tmp_path / ".skills.xa-old-1a2b3c4d"
    for name in ("a", "b"):
        make_skill(aside, name, extra={"ref.md": "r", "sub/deep.md": "d"})
    order = []
    real = fsutil._unlink_file
    monkeypatch.setattr(fsutil, "_unlink_file", lambda path: (order.append(Path(path).name), real(path)))
    fsutil.remove_set_aside(aside)
    assert not os.path.lexists(aside)
    assert order[:2] == ["SKILL.md", "SKILL.md"]
    assert "SKILL.md" not in order[2:]


def test_remove_set_aside_deletes_skill_md_first_in_any_case(tmp_path, monkeypatch):
    # Round 4 addendum 2, S6: on a case-insensitive disk, skill.md is the skill file too.
    aside = tmp_path / ".skills.xa-old-1a2b3c4d"
    write(aside / "a" / "skill.md", "---\nname: a\ndescription: d\n---\n")
    write(aside / "a" / "ref.md", "r")
    write(aside / "b" / "Skill.MD", "---\nname: b\ndescription: d\n---\n")
    order = []
    real = fsutil._unlink_file
    monkeypatch.setattr(fsutil, "_unlink_file", lambda path: (order.append(Path(path).name), real(path)))
    fsutil.remove_set_aside(aside)
    assert not os.path.lexists(aside)
    assert sorted(order[:2]) == ["Skill.MD", "skill.md"]


def test_interrupted_set_aside_removal_leaves_no_skill_md(tmp_path, monkeypatch):
    aside = make_skill(tmp_path, ".demo.xa-old-1a2b3c4d", extra={"ref.md": "r"})
    real = fsutil._unlink_file

    def interrupt_after_skill_md(path):
        if Path(path).name != "SKILL.md":
            raise KeyboardInterrupt
        real(path)

    monkeypatch.setattr(fsutil, "_unlink_file", interrupt_after_skill_md)
    with pytest.raises(KeyboardInterrupt):
        fsutil.remove_set_aside(aside)
    assert list(aside.rglob("SKILL.md")) == []
    assert (aside / "ref.md").is_file()


def test_find_leftovers_lists_only_folders_xa_set_aside(tmp_path):
    (tmp_path / ".skills.xa-old-1a2b3c4d").mkdir()
    (tmp_path / ".demo.xa-old-00ff00ff").mkdir()
    (tmp_path / ".x.xa-old-zz").mkdir()  # not xa's random suffix
    (tmp_path / "skills").mkdir()
    write(tmp_path / ".y.xa-old-00ff00ff", "a file")
    assert fsutil.find_leftovers(tmp_path) == [
        tmp_path / ".demo.xa-old-00ff00ff",
        tmp_path / ".skills.xa-old-1a2b3c4d",
    ]
    assert fsutil.find_leftovers(tmp_path / "missing") == []


def test_leftover_note_lets_xa_delete_a_copy_of_shared_files(tmp_path):
    # Round 4 addendum, item 3: xa finishes the job when every file is also shared.
    shared = make_skill(tmp_path / "agents", "dup", extra={"ref.md": "r"}).parent
    path = tmp_path / ".skills.xa-old-1a2b3c4d"
    make_skill(path, "dup", extra={"ref.md": "r"})
    message, fix, alone = fsutil.leftover_note(
        path, ".claude/.skills.xa-old-1a2b3c4d", shared, ".agents/skills", "xa link", tmp_path, "the project folder"
    )
    assert ".claude/.skills.xa-old-1a2b3c4d" in message and ".agents/skills" in message
    assert fix == "Run `xa link`: it deletes the folder." and alone == ""


def test_leftover_note_never_prints_a_delete_command(tmp_path):
    # Round 4 addendum 2, S1: a folder name could carry shell syntax; show the path on its own.
    path = make_skill(tmp_path / ".skills.xa-old-1a2b3c4d", "dup").parent
    message, fix, alone = fsutil.leftover_note(
        path, "x", tmp_path / "agents", ".agents/skills", "xa link", tmp_path, "the project folder"
    )
    assert "does not delete it" in message
    assert fix == "Check the folder, then delete it yourself. Its path, relative to the project folder:"
    assert alone == ".skills.xa-old-1a2b3c4d"
    assert _no_delete_command(message + fix)


def test_leftover_note_never_shows_the_absolute_path(tmp_path):
    # Batch 4, item G: the project folder's own name can carry shell syntax.
    root = tmp_path / "proj$(touch pwned)"
    path = make_skill(root / ".claude" / ".skills.xa-old-1a2b3c4d", "dup").parent
    message, fix, alone = fsutil.leftover_note(
        path, ".claude/.skills.xa-old-1a2b3c4d", root / "agents", ".agents/skills", "xa link", root, "the project folder"
    )
    assert alone == ".claude/.skills.xa-old-1a2b3c4d"
    assert "$(" not in message + fix + alone


def test_leftover_removable_counts_the_skills_a_move_brings(tmp_path):
    # Batch 4, item G: a dry run judges by the state after the move, as the run does.
    leftover = make_skill(tmp_path / ".skills.xa-old-1a2b3c4d", "dup", extra={"ref.md": "r"}).parent
    coming = make_skill(tmp_path / "claude-skills", "dup", extra={"ref.md": "r"})
    shared = tmp_path / "agents"
    shared.mkdir()
    assert not fsutil.leftover_removable(leftover, shared)
    assert fsutil.leftover_removable(leftover, shared, {"dup": coming})
    write(coming / "ref.md", "changed")
    assert not fsutil.leftover_removable(leftover, shared, {"dup": coming})



@pytest.mark.parametrize(
    ("current", "bound", "expected"),
    [
        (0o644, 0o600, 0o600),  # narrowed to the bound
        (0o600, 0o644, 0o600),  # never widened
        (0o604, 0o640, 0o600),
        (None, 0o640, 0o640),  # a new file takes the bound
        (None, 0o444, 0o644),  # ... and its owner can still write it
        (0o640, None, 0o640),  # no bound: keep the old mode
        (None, None, 0o644),  # no bound, new file: the default
        (None, 0o777, 0o644),  # round 4 addendum 2, S5: a new file never gets more than the default
    ],
)
def test_final_mode_never_widens_permissions(current, bound, expected):
    # Item 8.
    assert fsutil.final_mode(current, bound, default=0o644) == expected


def test_final_mode_applies_the_umask_to_a_new_file_with_a_bound(monkeypatch):
    # Round 4 addendum 2, S5. Windows keeps only the read and write bits of a umask, so fake 022.
    monkeypatch.setattr(fsutil.os, "umask", lambda mask: 0o022)
    assert fsutil.final_mode(None, 0o777) == 0o644


@pytest.mark.skipif(os.name == "nt", reason="the Windows umask has no group or other bits")
def test_final_mode_reads_the_real_umask():
    old = os.umask(0o022)
    try:
        assert fsutil.final_mode(None, 0o777) == 0o644
    finally:
        os.umask(old)


def test_atomic_write_narrows_an_existing_file_to_the_bound(tmp_path, monkeypatch):
    path = write(tmp_path / "config.toml", "old")
    monkeypatch.setattr(fsutil, "_existing_mode", lambda p: 0o604)  # as if a POSIX file had 0o604
    modes = []
    real_chmod = os.chmod
    monkeypatch.setattr(fsutil.os, "chmod", lambda p, m, **k: (modes.append(m), real_chmod(p, m)))
    fsutil.atomic_write(path, b"new", mode=0o640)
    assert modes == [0o600]
    assert path.read_bytes() == b"new"


def _no_delete_command(text: str) -> bool:
    return "rm -rf" not in text and "rmdir" not in text and "Remove-Item" not in text



# --- review round 4 addendum, item 3, and addendum 2, S1 ------------------------------------------


@pytest.mark.parametrize(
    ("name", "original"),
    [
        (".skills.xa-old-1a2b3c4d", "skills"),
        (".demo.xa-old-00ff00ff", "demo"),
        (".skills.xa-old-1a2b3c4", None),  # set_aside always adds 8 hex digits
        (".skills.xa-old-1A2B3C4D", None),
        (".skills.xa-old-1a2b3c4d5", None),
        (".$(echo X).xa-old-1a2b3c4d", None),
        ('.a"b.xa-old-1a2b3c4d', None),
        (".a;rm.xa-old-1a2b3c4d", None),
        ("..xa-old-1a2b3c4d", None),
        (".a/b.xa-old-1a2b3c4d", None),
        ("skills.xa-old-1a2b3c4d", None),
        (".skills.xa-old-1a2b3c4d\n", None),  # batch 4, item G: $ alone accepts a trailing newline
    ],
)
def test_leftover_original_accepts_only_names_set_aside_makes(name, original):
    assert fsutil.leftover_original(name) == original


def test_set_aside_names_are_leftover_names(tmp_path):
    aside = fsutil.set_aside(make_skill(tmp_path, "demo"))
    assert fsutil.leftover_original(aside.name) == "demo"


def test_find_leftovers_skips_crafted_names(tmp_path):
    (tmp_path / ".skills.xa-old-1a2b3c4d").mkdir()
    (tmp_path / ".$(echo X).xa-old-1a2b3c4d").mkdir()
    (tmp_path / ".demo.xa-old-1a2b3c4d").mkdir()
    if os.name != "nt":
        (tmp_path / '.a"b.xa-old-1a2b3c4d').mkdir()
    assert [p.name for p in fsutil.find_leftovers(tmp_path)] == [".demo.xa-old-1a2b3c4d", ".skills.xa-old-1a2b3c4d"]
    assert [p.name for p in fsutil.find_leftovers(tmp_path, "skills")] == [".skills.xa-old-1a2b3c4d"]


def _leftover_and_shared(tmp_path):
    shared = tmp_path / "shared"
    make_skill(shared, "a", extra={"ref.md": "r", "sub/deep.md": "d"})
    make_skill(shared, "b")
    leftover = tmp_path / ".skills.xa-old-1a2b3c4d"
    make_skill(leftover, "a", extra={"ref.md": "r", "sub/deep.md": "d"})
    return leftover, shared


def test_leftover_removable_compares_file_by_file(tmp_path):
    leftover, shared = _leftover_and_shared(tmp_path)
    assert fsutil.leftover_removable(leftover, shared)
    (leftover / "a" / "SKILL.md").unlink()  # half deleted: still a copy
    assert fsutil.leftover_removable(leftover, shared)
    write(leftover / "a" / "ref.md", "changed")
    assert not fsutil.leftover_removable(leftover, shared)


def test_leftover_removable_needs_every_file_in_the_shared_folder(tmp_path):
    leftover, shared = _leftover_and_shared(tmp_path)
    write(leftover / "a" / "extra.md", "only here")
    assert not fsutil.leftover_removable(leftover, shared)


def test_leftover_removable_never_enters_a_link(tmp_path):
    # If xa entered the link, outside/secret.md would match shared/a/lnk/secret.md.
    leftover, shared = _leftover_and_shared(tmp_path)
    write(tmp_path / "outside" / "secret.md", "s")
    write(shared / "a" / "lnk" / "secret.md", "s")
    make_link(leftover / "a" / "lnk", tmp_path / "outside")
    assert not fsutil.leftover_removable(leftover, shared)
    assert (tmp_path / "outside" / "secret.md").read_text() == "s"


def test_leftover_removable_refuses_a_shared_folder_that_is_the_leftover(tmp_path):
    leftover, _ = _leftover_and_shared(tmp_path)
    alias = make_link(tmp_path / "alias", leftover)
    assert not fsutil.leftover_removable(leftover, alias)


def test_leftover_removable_refuses_a_link_and_unreadable_files(tmp_path, monkeypatch):
    leftover, shared = _leftover_and_shared(tmp_path)
    alias = make_link(tmp_path / ".alias.xa-old-1a2b3c4d", leftover)
    assert not fsutil.leftover_removable(alias, shared)

    def unreadable(*args, **kwargs):
        raise PermissionError(13, "locked")

    monkeypatch.setattr(fsutil.filecmp, "cmp", unreadable)
    assert not fsutil.leftover_removable(leftover, shared)


@pytest.mark.parametrize(
    ("value", "command", "alone"),
    [
        ("demo", "xa skills link demo", ""),
        ("a$(echo X)", "xa skills link <the name below>", "a$(echo X)"),
        ("a;b", "xa skills link <the name below>", "a;b"),
        ("a\nb", "xa skills link <the name below>", "a\nb"),
    ],
)
def test_command_with_keeps_unsafe_values_out_of_the_command(value, command, alone):
    assert fsutil.command_with("xa skills link", value) == (command, alone)


@pytest.mark.parametrize("quote", [chr(code) for code in range(0x2018, 0x2020)])
def test_shell_safe_refuses_the_typographic_quotes_powershell_reads_as_quotes(quote):
    # Batch 4, item J: PowerShell takes U+2018 to U+201F for quotes.
    assert not fsutil.shell_safe(f"proj{quote}x")
    assert fsutil.command_with("xa skills link", f"a{quote}b") == ("xa skills link <the name below>", f"a{quote}b")


def test_shell_safe_still_accepts_plain_names():
    assert fsutil.shell_safe("my-skill_2.0") and fsutil.shell_safe("D:/work/demo")


# --- batch 4, L5: on Linux and macOS, links under the same root are relative symlinks -----------------


def _pretend_posix(monkeypatch, aliases: dict | None = None) -> list[tuple[str, str, bool]]:
    """Take the symlink path of create_dir_link and record os.symlink calls instead of making links.

    aliases: folders that are symlinks, mapped to where they really are (what realpath returns).
    """
    made: list[tuple[str, str, bool]] = []
    monkeypatch.setattr(fsutil.sys, "platform", "linux")

    def realpath(path, *args, **kwargs):
        text = os.path.abspath(path)
        for alias, real in (aliases or {}).items():
            alias = os.path.abspath(alias)
            if text == alias or text.startswith(alias + os.sep):
                text = os.path.abspath(real) + text[len(alias) :]
        return text

    monkeypatch.setattr(fsutil.os.path, "realpath", realpath)
    monkeypatch.setattr(
        fsutil.os, "symlink", lambda src, dst, target_is_directory=False: made.append((src, os.fspath(dst), target_is_directory))
    )
    return made


@pytest.mark.parametrize("case", ["plain home", "~/.claude is a link in home", "both in dotfiles", "outside the root"])
def test_create_dir_link_uses_a_relative_path_under_the_root(tmp_path, monkeypatch, case):
    home = tmp_path / "home"
    folder = home / ".claude" / "skills"
    target = home / ".agents" / "skills" / "demo"
    aliases: dict = {}
    expected = os.path.join("..", "..", ".agents", "skills", "demo")
    if case == "~/.claude is a link in home":
        aliases = {home / ".claude": home / "dotfiles" / "claude"}
        expected = os.path.join("..", "..", "..", ".agents", "skills", "demo")
    elif case == "both in dotfiles":
        aliases = {home / ".claude": home / "dotfiles" / "claude", home / ".agents": home / "dotfiles" / "agents"}
        expected = os.path.join("..", "..", "agents", "skills", "demo")
    elif case == "outside the root":
        folder = tmp_path / "claude-config" / "skills"  # CLAUDE_CONFIG_DIR outside home
        expected = os.path.abspath(target)
    made = _pretend_posix(monkeypatch, aliases)
    fsutil.create_dir_link(folder / "demo", target, root=home)
    assert made == [(expected, os.fspath(folder / "demo"), True)]


def test_create_dir_link_in_a_project_is_relative(tmp_path, monkeypatch):
    project = tmp_path / "proj"
    made = _pretend_posix(monkeypatch)
    fsutil.create_dir_link(project / ".claude" / "skills", project / ".agents" / "skills", root=project)
    assert made == [(os.path.join("..", ".agents", "skills"), os.fspath(project / ".claude" / "skills"), True)]


def test_read_link_target_starts_relative_content_at_the_real_folder(tmp_path, monkeypatch):
    home = tmp_path / "home"
    _pretend_posix(monkeypatch, {home / ".claude": home / "dotfiles" / "claude"})
    monkeypatch.setattr(fsutil.os, "readlink", lambda path: os.path.join("..", "..", "..", ".agents", "skills", "demo"))
    found = fsutil.read_link_target(home / ".claude" / "skills" / "demo")
    assert found == Path(os.path.normpath(home / ".agents" / "skills" / "demo"))


def test_tree_walks_handle_a_tree_deeper_than_the_recursion_limit(tmp_path):
    # Batch 4, item H: a crafted .claude/skills can be deeper than Python's recursion limit.
    deep = tmp_path / "deep"
    leaf = deep.joinpath(*["d"] * 60)
    write(leaf / "SKILL.md", "x")
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(len(inspect.stack(0)) + 40)  # far fewer frames than the tree is deep
    try:
        digest = fsutil.tree_hash(deep)
        differences = fsutil.tree_differences(deep, deep)
        fsutil.remove_tree(deep)
    finally:
        sys.setrecursionlimit(limit)
    assert len(digest) == 64 and differences == [] and not deep.exists()


def test_link_text_without_a_root_is_the_absolute_path(tmp_path):
    target = tmp_path / "a" / ".." / "target"
    assert fsutil.link_text(tmp_path / "link", target, None) == os.path.abspath(target)


@windows_only
def test_read_link_target_on_another_drive_keeps_the_real_path(tmp_path, monkeypatch):
    # A relative symlink in a folder that is really on another drive (through a junction).
    link = tmp_path / "skills" / "demo"
    real_parent = "Z:\\elsewhere\\skills"

    def realpath(path, *args, **kwargs):
        text = os.path.abspath(path)
        return real_parent if text == os.path.abspath(link.parent) else text

    monkeypatch.setattr(fsutil.os.path, "realpath", realpath)
    monkeypatch.setattr(fsutil.os, "readlink", lambda path: "..\\shared\\demo")
    assert fsutil.read_link_target(link) == Path("Z:\\elsewhere\\shared\\demo")
