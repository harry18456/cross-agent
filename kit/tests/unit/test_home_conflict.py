"""Batch 5, M3: "the project is the home folder" asks the file system too (docs/research/20 section 6.3).

The strings miss a home spelled another way: macOS ignores case by default (/users/me is /Users/me),
Windows has short names and junctions. xa then also asks os.path.samefile, never for a network path.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from xa import fsutil, homes

from .helpers import make_link, treat_as_share, tree_snapshot, write


def _one_folder(monkeypatch, *pairs: tuple[Path, Path]) -> list[tuple[str, str]]:
    """Make os.path.samefile report each pair as one folder, as a case-insensitive file system
    (macOS: /users/me is /Users/me) or a Windows short name does. Returns every samefile call."""
    true_samefile = os.path.samefile
    wanted = {frozenset(os.path.normcase(os.path.abspath(p)) for p in pair) for pair in pairs}
    calls: list[tuple[str, str]] = []

    def samefile(a, b):
        calls.append((os.fspath(a), os.fspath(b)))
        key = frozenset(os.path.normcase(os.path.abspath(p)) for p in (a, b))
        return key in wanted or true_samefile(a, b)

    monkeypatch.setattr(os.path, "samefile", samefile)
    return calls


def test_home_spelled_another_way_is_still_home(home, tmp_path, monkeypatch):
    spelled = tmp_path / "HOME-SPELLED-OTHERWISE"
    spelled.mkdir()
    _one_folder(monkeypatch, (spelled, home))
    problem = homes.home_conflict(spelled, home)
    assert problem and "is your home folder" in problem


def test_a_folder_above_home_spelled_another_way_is_refused(home, tmp_path, monkeypatch):
    spelled = tmp_path / "ABOVE-HOME"
    spelled.mkdir()
    _one_folder(monkeypatch, (spelled, home.parent))
    problem = homes.home_conflict(spelled, home)
    assert problem and "contains your home folder" in problem


@pytest.mark.parametrize("name", [".claude", ".agents"])
def test_tool_folders_spelled_another_way_are_refused(home, project, monkeypatch, name):
    (home / name).mkdir()
    (project / name).mkdir()
    _one_folder(monkeypatch, (project / name, home / name))
    problem = homes.home_conflict(project, home)
    assert problem and name in problem


def test_a_project_claude_folder_that_is_claude_config_dir_is_refused(home, tmp_path, monkeypatch):
    work = tmp_path / "work"
    (work / ".claude").mkdir(parents=True)
    problem = homes.home_conflict(work, home, claude=work / ".claude")
    assert problem and "CLAUDE_CONFIG_DIR" in problem
    other = tmp_path / "other-config"
    other.mkdir()
    assert homes.home_conflict(work, home, claude=other) is None
    _one_folder(monkeypatch, (work / ".claude", other))
    assert homes.home_conflict(work, home, claude=other)


def test_samefile_errors_count_as_different_folders(home, project, monkeypatch):
    def broken(a, b):
        raise OSError("access denied")

    monkeypatch.setattr(os.path, "samefile", broken)
    assert homes.home_conflict(project, home) is None


def test_samefile_is_never_asked_about_a_network_path(home, project, monkeypatch):
    # Opening a network path can send the Windows sign-in to that machine. The project here is local;
    # xa only takes it for a share.
    treat_as_share(monkeypatch, project)
    calls = _one_folder(monkeypatch)
    assert homes.home_conflict(project, home) is None
    assert not [call for call in calls if any(fsutil.is_within(p, project) for p in call)]


def test_init_refuses_home_on_a_case_insensitive_file_system(home, tmp_path, monkeypatch, run_xa):
    spelled = tmp_path / "Home-Spelled-Otherwise"
    spelled.mkdir()
    _one_folder(monkeypatch, (spelled, home))
    code, _, err = run_xa("init", spelled)
    assert code == 2 and "your home folder" in err
    assert list(spelled.iterdir()) == []


@pytest.mark.parametrize("command", ["init", "link", "mcp"])
def test_project_commands_refuse_a_link_to_home(home, tmp_path, run_xa, command):
    # Windows: a junction to the (fake) home; elsewhere a symlink.
    write(home / ".mcp.json", '{"mcpServers": {}}')
    alias = make_link(tmp_path / "alias", home)
    before = tree_snapshot(home)
    code, _, err = run_xa(command, alias)
    assert code == 2 and "home folder" in err
    assert tree_snapshot(home) == before
