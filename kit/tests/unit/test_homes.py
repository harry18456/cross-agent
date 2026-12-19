"""Item 1 (home folder is not a project) and item 10 (CODEX_HOME, COPILOT_HOME)."""

from __future__ import annotations

from pathlib import Path

import pytest

from xa import homes
from xa.fsutil import XaError

from .helpers import make_link


def test_user_dirs_default_to_folders_in_home(home, tmp_path):
    env = {"CODEX_HOME": str(tmp_path / "c"), "COPILOT_HOME": str(tmp_path / "p")}
    dirs = homes.user_dirs(home, explicit=True, environ=env)
    assert dirs.codex == home / ".codex"
    assert dirs.copilot == home / ".copilot"
    assert dirs.explicit is True


def test_user_dirs_follow_tool_homes_when_home_is_implicit(home, tmp_path):
    (tmp_path / "c").mkdir()  # batch 5, M4: each must name an existing folder (more in test_tool_dirs.py)
    (tmp_path / "p").mkdir()
    env = {"CODEX_HOME": str(tmp_path / "c"), "COPILOT_HOME": str(tmp_path / "p")}
    dirs = homes.user_dirs(home, explicit=False, environ=env)
    assert dirs.codex == tmp_path / "c"
    assert dirs.copilot == tmp_path / "p"
    assert dirs.explicit is False


def test_user_dirs_ignore_empty_variables(home):
    dirs = homes.user_dirs(home, explicit=False, environ={"CODEX_HOME": "", "COPILOT_HOME": ""})
    assert dirs.codex == home / ".codex"
    assert dirs.copilot == home / ".copilot"


def test_user_dirs_for_home_is_explicit(home):
    dirs = homes.UserDirs.for_home(home)
    assert (dirs.home, dirs.claude, dirs.codex, dirs.copilot, dirs.explicit) == (
        home,
        home / ".claude",
        home / ".codex",
        home / ".copilot",
        True,
    )


def test_home_and_its_parents_are_not_projects(home):
    assert homes.home_conflict(home, home)
    assert homes.home_conflict(home.parent, home)
    assert homes.home_conflict(Path(home.anchor), home)
    assert homes.home_conflict(home / "code" / "proj", home) is None


def test_path_home_counts_even_when_home_option_differs(split_homes):
    assert homes.home_conflict(split_homes.user, split_homes.home)
    assert homes.home_conflict(split_homes.user.parent, split_homes.home)
    assert homes.home_conflict(split_homes.project, split_homes.home) is None


def test_a_link_to_home_is_not_a_project(home, tmp_path):
    alias = make_link(tmp_path / "alias", home)
    assert homes.home_conflict(alias, home)


@pytest.mark.parametrize("name", [".claude", ".agents"])
def test_project_sharing_the_home_tool_folder_is_refused(home, project, name):
    (home / name).mkdir()
    make_link(project / name, home / name)
    problem = homes.home_conflict(project, home)
    assert problem and name in problem


def test_refuse_home_project_points_to_skills_commands(home):
    with pytest.raises(XaError) as info:
        homes.refuse_home_project(home, home, "link")
    assert info.value.exit_code == 2
    text = info.value.oneline()
    assert "xa link" in text
    assert "xa skills share" in text and "xa skills link" in text


def test_real_home_survives_a_missing_home(monkeypatch):
    def broken():
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(homes.Path, "home", staticmethod(broken))
    assert homes.real_home() is None
