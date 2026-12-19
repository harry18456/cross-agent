"""The test helpers themselves: snapshots must see every kind of change."""

from __future__ import annotations

from xa import fsutil

from .helpers import make_broken_link, make_link, tree_snapshot, write


def test_tree_snapshot_records_dirs_files_and_links_without_following(tmp_path):
    root = tmp_path / "root"
    write(root / "a" / "f.txt", "x")
    (root / "empty").mkdir()
    outside = write(tmp_path / "outside" / "secret.txt", "s").parent
    make_link(root / "link", outside)
    make_broken_link(root / "broken", tmp_path / "gone")
    snap = tree_snapshot(root)
    assert snap["a"] == ("dir",)
    assert snap["a/f.txt"] == ("file", b"x")
    assert snap["empty"] == ("dir",)
    assert snap["link"][0] == "link"
    assert snap["broken"][0] == "link"
    assert not any(key.startswith("link/") for key in snap)


def test_tree_snapshot_sees_empty_folders_and_link_targets_change(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    a = write(tmp_path / "a" / "f", "1").parent
    b = write(tmp_path / "b" / "f", "1").parent
    before = tree_snapshot(root)
    (root / "new-empty").mkdir()
    assert tree_snapshot(root) != before
    make_link(root / "l", a)
    with_a = tree_snapshot(root)
    fsutil.remove_link(root / "l")  # batch 4, L4: rmdir removes only a junction
    make_link(root / "l", b)
    assert tree_snapshot(root) != with_a


def test_tree_snapshot_of_missing_root_is_empty(tmp_path):
    assert tree_snapshot(tmp_path / "missing") == {}
