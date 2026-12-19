"""Batch 5, M2: Scope.write compares real paths on both sides (docs/research/20 section 6.3).

home itself may be reached through a link (macOS /tmp and /var, Fedora Silverblue /home). A file symlink
there used to be refused: the root was compared as written, the file's target as resolved.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest

from xa import fsutil
from xa.fsutil import Backup, Scope

from .helpers import make_link, symlinks_supported, write

windows_only = pytest.mark.skipif(os.name != "nt", reason="junctions exist only on Windows")
STAMP = datetime(2026, 12, 19, 8, 30, 5)


def _fake_realpath(monkeypatch, aliases: dict[Path, Path]) -> None:
    """os.path.realpath reports each alias (a path, or a folder and what is under it) as its real path.

    The longest alias wins, so a file inside an aliased folder can point somewhere else again.
    """
    true_realpath = os.path.realpath
    pairs = sorted(((os.path.abspath(a), os.path.abspath(r)) for a, r in aliases.items()), key=lambda p: -len(p[0]))

    def realpath(path, *args, **kwargs):
        text = os.path.abspath(path)
        for alias, real in pairs:
            if text == alias or text.startswith(alias + os.sep):
                return true_realpath(real + text[len(alias) :], *args, **kwargs)
        return true_realpath(path, *args, **kwargs)

    monkeypatch.setattr(os.path, "realpath", realpath)


def _pretend_file_symlinks(monkeypatch, *links: Path) -> None:
    """os.path.islink is true for these paths (file symlinks need privileges on Windows)."""
    true_islink = os.path.islink
    wanted = {os.path.normcase(os.path.abspath(p)) for p in links}
    monkeypatch.setattr(os.path, "islink", lambda p: os.path.normcase(os.path.abspath(p)) in wanted or true_islink(p))


def test_scope_write_follows_a_file_symlink_when_home_is_reached_through_a_link(tmp_path, monkeypatch):
    # Every platform. home's own path goes through a link (macOS /tmp and /var, Fedora Silverblue /home);
    # the target file is a symlink to a file inside home.
    real_home = tmp_path / "real-home"
    target = write(real_home / "dotfiles" / "AGENTS.md", "old")
    home = tmp_path / "home-alias"
    link = home / ".codex" / "AGENTS.md"
    _fake_realpath(monkeypatch, {home: real_home, link: target})
    _pretend_file_symlinks(monkeypatch, link)
    Scope.for_home(home, Backup(home, now=STAMP)).write(link, b"new")
    assert target.read_bytes() == b"new"


def test_scope_write_refuses_a_file_symlink_that_leaves_every_root(tmp_path, monkeypatch):
    real_home = tmp_path / "real-home"
    (real_home / ".codex").mkdir(parents=True)
    outside = write(tmp_path / "outside" / "AGENTS.md", "keep")
    home = tmp_path / "home-alias"
    link = home / ".codex" / "AGENTS.md"
    _fake_realpath(monkeypatch, {home: real_home, link: outside})
    _pretend_file_symlinks(monkeypatch, link)
    scope = Scope.for_home(home, Backup(home, now=STAMP), extra=[(tmp_path / "codex-home", "env-CODEX_HOME")])
    with pytest.raises(fsutil.UnsafePathError) as info:
        scope.write(link, b"new")
    assert "symlink" in str(info.value) and outside.as_posix() in str(info.value)
    assert outside.read_bytes() == b"keep"


def test_scope_write_follows_a_file_symlink_into_another_allowed_root(tmp_path, monkeypatch):
    # <claude>/rules/xa-shared.md may link to ~/.claude/rules/xa-shared.md: both are places xa may write.
    home = tmp_path / "home"
    target = write(home / ".claude" / "rules" / "xa-shared.md", "old")
    claude = tmp_path / "claude-config"
    link = write(claude / "rules" / "xa-shared.md", "old")
    _fake_realpath(monkeypatch, {link: target})
    _pretend_file_symlinks(monkeypatch, link)
    Scope.for_home(home, Backup(home, now=STAMP), extra=[(claude, "env-CLAUDE_CONFIG_DIR")]).write(link, b"new")
    assert target.read_bytes() == b"new"


def test_scope_write_through_a_symlinked_home_and_a_file_symlink(tmp_path):
    if not symlinks_supported(tmp_path):
        pytest.skip("this machine cannot create symlinks")
    real_home = tmp_path / "real-home"
    target = write(real_home / "dotfiles" / "AGENTS.md", "old")
    home = tmp_path / "home-link"
    os.symlink(real_home, home, target_is_directory=True)
    link = home / ".codex" / "AGENTS.md"
    link.parent.mkdir(parents=True)
    os.symlink(home / "dotfiles" / "AGENTS.md", link)
    scope = Scope.for_home(home, Backup(home, now=STAMP))
    scope.write(link, b"new")
    assert os.path.islink(link) and target.read_bytes() == b"new"
    outside = write(tmp_path / "outside" / "AGENTS.md", "keep")
    os.unlink(link)
    os.symlink(outside, link)
    with pytest.raises(fsutil.UnsafePathError):
        scope.write(link, b"new")
    assert outside.read_bytes() == b"keep"


@windows_only
def test_scope_write_through_a_home_reached_by_a_junction(tmp_path, monkeypatch):
    real_home = tmp_path / "real-home"
    target = write(real_home / ".codex" / "AGENTS.md", "old")
    home = make_link(tmp_path / "home-junction", real_home)
    link = home / ".codex" / "AGENTS.md"
    # The junction is real; os.path.realpath resolves it. Only the file symlink is pretended.
    _pretend_file_symlinks(monkeypatch, link)
    Scope.for_home(home, Backup(home, now=STAMP)).write(link, b"new")
    assert target.read_bytes() == b"new"
    outside = write(tmp_path / "outside" / "AGENTS.md", "keep")
    _fake_realpath(monkeypatch, {link: outside})
    with pytest.raises(fsutil.UnsafePathError):
        Scope.for_home(home, Backup(home, now=STAMP)).write(link, b"new")
    assert outside.read_bytes() == b"keep"


def test_same_folder_asks_the_file_system_only_for_local_paths(tmp_path, monkeypatch):
    a = tmp_path / "a"
    a.mkdir()
    assert fsutil.same_folder(a, tmp_path / "x" / ".." / "a")
    assert not fsutil.same_folder(a, tmp_path / "missing")
    calls = []
    monkeypatch.setattr(os.path, "samefile", lambda x, y: calls.append((x, y)) or True)
    assert not fsutil.same_folder(a, "\\\\attacker\\share\\a")
    assert calls == []
