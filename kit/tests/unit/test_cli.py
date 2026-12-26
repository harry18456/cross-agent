from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import xa
from xa import cli, guide, sync

from .helpers import tree_snapshot, write


def shared_source(home: Path) -> Path:
    return write(home / ".agents" / "instructions" / "shared.md", "shared\n")


def test_version(run_xa):
    code, out, _ = run_xa("--version")
    assert code == 0
    assert out.strip() == f"xa {xa.__version__}"


def test_help_exits_zero(run_xa):
    code, out, _ = run_xa("--help")
    assert code == 0
    assert "sync" in out and "skills" in out


def test_missing_command_is_a_usage_error(run_xa):
    assert run_xa()[0] == 2


def test_unknown_option_is_a_usage_error(run_xa):
    assert run_xa("sync", "--bogus")[0] == 2


def test_home_option_before_or_after_the_command(tmp_path, run_xa):
    for index, args in enumerate((("--home", "{h}", "sync"), ("sync", "--home", "{h}"))):
        other = tmp_path / f"other-home-{index}"
        other.mkdir()
        shared_source(other)
        argv = [a.replace("{h}", str(other)) for a in args] + ["--only", "codex"]
        assert run_xa(*argv)[0] == 0
        assert (other / ".codex" / "AGENTS.md").is_file()


def test_xa_home_env_is_the_default(tmp_path, monkeypatch, run_xa):
    other = tmp_path / "env-home"
    other.mkdir()
    shared_source(other)
    monkeypatch.setenv("XA_HOME", str(other))
    assert run_xa("sync", "--only", "agy")[0] == 0
    assert (other / ".gemini" / "config" / "AGENTS.md").is_file()


def test_home_option_beats_env(tmp_path, home, monkeypatch, run_xa):
    other = tmp_path / "flag-home"
    other.mkdir()
    shared_source(other)
    assert run_xa("--home", other, "sync", "--only", "codex")[0] == 0
    assert (other / ".codex" / "AGENTS.md").is_file()
    assert not (home / ".codex").exists()


def test_without_xa_home_uses_user_home(home, monkeypatch):
    monkeypatch.delenv("XA_HOME")
    assert cli.resolve_home(None) == home


def test_missing_home_folder_exits_2(tmp_path, run_xa):
    code, _, err = run_xa("--home", tmp_path / "does-not-exist", "skills", "status")
    assert code == 2
    assert "does not exist" in err


def test_os_errors_become_exit_1(monkeypatch, run_xa):
    def boom(*args, **kwargs):
        raise PermissionError("access denied")

    monkeypatch.setattr(sync, "run_sync", boom)
    code, _, err = run_xa("sync")
    assert code == 1
    assert "access denied" in err


def test_python_dash_m_runs_the_cli(home):
    env = dict(os.environ, XA_HOME=str(home))
    result = subprocess.run(
        [sys.executable, "-m", "xa", "--version"], capture_output=True, text=True, env=env, timeout=60, check=False
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f"xa {xa.__version__}"


# --- review round 2 --------------------------------------------------------------------------


def test_error_details_are_printed_indented(monkeypatch, run_xa):
    def refuse(*args, **kwargs):
        raise cli.XaError("cannot migrate:", 2, details=["first problem", "second problem"])

    monkeypatch.setattr(sync, "run_sync", refuse)
    code, out, err = run_xa("sync")
    assert code == 2
    assert out == ""
    assert err.splitlines() == ["xa: error: cannot migrate:", "  first problem", "  second problem"]


def test_error_messages_escape_control_characters(monkeypatch, run_xa):
    # Item 13: names from files must not forge extra output lines or terminal codes.
    def refuse(*args, **kwargs):
        raise cli.XaError("bad name evil\nxa: fake line\x1b[2J")

    monkeypatch.setattr(sync, "run_sync", refuse)
    _, _, err = run_xa("sync")
    assert err.splitlines() == ["xa: error: bad name evil\\x0axa: fake line\\x1b[2J"]


def test_home_is_explicit_with_the_option_or_xa_home(monkeypatch):
    assert cli.home_is_explicit("somewhere")
    assert cli.home_is_explicit(None)  # the autouse fixture sets XA_HOME
    monkeypatch.delenv("XA_HOME")
    assert not cli.home_is_explicit(None)


def test_mcp_options_reach_run_mcp(home, project, monkeypatch, run_xa):
    from xa import mcp

    seen = {}

    def fake(home, path, **kwargs):
        seen.update(kwargs)
        return 0

    monkeypatch.setattr(mcp, "run_mcp", fake)
    assert run_xa("mcp", project, "--prune", "--show-secrets", "--dry-run", "--from", "agy")[0] == 0
    dirs = seen.pop("dirs")  # round 4, item 3: the trust note names Codex's own config.toml
    assert seen == {"check": False, "dry_run": True, "prune": True, "show_secrets": True, "winner": "agy"}
    assert dirs.home == home and dirs.codex == home / ".codex"


def test_doctor_gets_user_dirs_that_follow_codex_home_only_without_home(home, project, tmp_path, monkeypatch, run_xa):
    # Item 10.
    from xa import doctor

    seen = []
    monkeypatch.setattr(doctor, "run_doctor", lambda *a, dirs=None, **k: seen.append(dirs) or 0)
    (tmp_path / "codex-home").mkdir()  # batch 5, M4: CODEX_HOME must name an existing folder
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex-home"))
    run_xa("doctor", project)
    assert seen[-1].codex == home / ".codex" and seen[-1].explicit
    monkeypatch.delenv("XA_HOME")
    run_xa("doctor", project)
    assert seen[-1].codex == tmp_path / "codex-home" and not seen[-1].explicit



def test_keyboard_interrupt_exits_130(monkeypatch, run_xa):
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(sync, "run_sync", interrupt)
    try:
        code, _, err = run_xa("sync")
    except KeyboardInterrupt:
        pytest.fail("KeyboardInterrupt escaped from xa")
    assert code == 130
    assert "interrupted" in err


def test_a_recursion_error_ends_in_a_message_not_a_traceback(home, run_xa, monkeypatch):
    # Batch 4, item H: the last guard for anything nested more deeply than xa can follow.
    def too_deep(*args, **kwargs):
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(cli, "_dispatch", too_deep)
    code, _, err = run_xa("doctor", "--no-global")
    assert code == 1 and "nested too deeply" in err


# --- xa guide ------------------------------------------------------------------------------


def test_guide_prints_the_shipped_text(run_xa):
    text = guide.guide_file().read_text(encoding="utf-8")
    assert text.startswith("# xa guide")
    assert run_xa("guide") == (0, text, "")


def test_guide_needs_no_project_and_changes_nothing(home, tmp_path, monkeypatch, run_xa):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    before = tree_snapshot(tmp_path)
    assert run_xa("--home", home, "guide") == run_xa("guide", "--home", home) == run_xa("guide")
    assert tree_snapshot(tmp_path) == before
    assert run_xa("guide", ".")[0] == 2  # it takes no PATH


def test_guide_errors_when_its_text_is_missing(tmp_path, monkeypatch, run_xa):
    monkeypatch.setattr(guide, "guide_file", lambda: tmp_path / "guide.md")
    code, out, err = run_xa("guide")
    assert code == 2 and out == ""
    assert err == "xa: error: the text of xa guide is missing from this xa install\n"


def test_guide_is_pure_ascii():
    # Windows consoles with a legacy code page cannot show other characters.
    assert guide.guide_file().read_bytes().isascii()
