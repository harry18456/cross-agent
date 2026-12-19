"""Batch 5, M1 and M4: the folders that CLAUDE_CONFIG_DIR, CODEX_HOME and COPILOT_HOME name.

Rules (docs/research/22 and 23, tested with Claude Code 2.1.353, Codex 0.178/0.179, Copilot CLI 1.0.128/1.0.129):
- R1: with --home or XA_HOME, xa follows no variable and no settings file.
- R2: no ~ expansion; an empty value is unset; otherwise the value must be an existing absolute folder.
- R3: a value that breaks R2 leaves that tool's user files alone (no fallback to the default folder).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from xa import doctor, fsutil, homes, sync

from .helpers import (
    guard_network,
    make_link,
    make_skill,
    symlinks_supported,
    tree_snapshot,
    write,
)

SOURCE = "# Shared rules\n\nUse small commits.\n"
SECRET = "xa-test-secret-value-7f3c"  # a value from settings.json env that xa must never show or copy
RULE = Path("rules") / "xa-shared.md"


@pytest.fixture(autouse=True)
def bounded_ancestors(monkeypatch, tmp_path):
    """Keep doctor's CLAUDE.md ancestor walk inside tmp_path (never the real filesystem)."""
    real = doctor.ancestors
    monkeypatch.setattr(doctor, "ancestors", lambda path: [p for p in real(path) if fsutil.is_within(p, tmp_path)])


@pytest.fixture
def source(home) -> Path:
    return write(home / ".agents" / "instructions" / "shared.md", SOURCE)


@pytest.fixture
def implicit(monkeypatch, tmp_path):
    """No --home and no XA_HOME: xa follows the variables. The working folder is tmp_path."""
    monkeypatch.delenv("XA_HOME", raising=False)
    monkeypatch.chdir(tmp_path)


def settings_file(folder: Path, value: object = None, extra: dict | None = None) -> Path:
    env = dict(extra or {})
    if value is not None:
        env["CLAUDE_CONFIG_DIR"] = str(value) if isinstance(value, Path) else value
    return write(folder / "settings.json", json.dumps({"env": env}))


def folder(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def doctor_json(run_xa, project: Path, *extra: str) -> list[dict]:
    _code, out, _ = run_xa("doctor", project, "--json", *extra)
    return json.loads(out)


def find(findings: list[dict], code: str) -> dict:
    return next(f for f in findings if f["code"] == code)


def codes(findings: list[dict]) -> list[str]:
    return [f["code"] for f in findings]


def good_project(project: Path) -> Path:
    write(project / "AGENTS.md", "# Rules\n")
    make_skill(project / ".agents" / "skills", "demo")
    make_link(project / ".claude" / "skills", project / ".agents" / "skills")
    write(project / ".gitignore", "/HANDOFF.md\n.claude/skills\n")
    return project


def bad_value(kind: str, tmp_path: Path) -> str:
    """A CLAUDE_CONFIG_DIR, CODEX_HOME or COPILOT_HOME value that breaks rule R2."""
    if kind == "tilde":
        return "~/cfg"
    if kind == "relative":
        return "cfg"
    if kind == "missing":
        return str(tmp_path / "no-such-folder")
    if kind == "file":
        return str(write(tmp_path / "a-file", "x"))
    assert kind == "blank"
    return "  "


REASONS = {
    "tilde": "~",
    "relative": "not an absolute path",
    "missing": "does not exist",
    "file": "not a folder",
    "blank": "not an absolute path",
}


def test_the_developers_own_variables_never_reach_a_test(home):
    # conftest removes them; every notion of home is the test's temp folder.
    assert not {"CLAUDE_CONFIG_DIR", "CODEX_HOME", "COPILOT_HOME"} & set(os.environ)
    assert Path.home() == home
    dirs = homes.user_dirs(home, explicit=False)
    assert (dirs.claude, dirs.codex, dirs.copilot) == (home / ".claude", home / ".codex", home / ".copilot")


# --- M1: where Claude Code's settings folder is -------------------------------------------------------


def test_claude_folder_is_home_dot_claude_by_default(home):
    dirs = homes.user_dirs(home, explicit=False, environ={})
    assert dirs.claude == home / ".claude"
    assert dirs.problems == ()
    assert dirs.lookup == homes.ClaudeLookup()


def test_claude_folder_follows_the_variable_in_the_environment(home, tmp_path):
    cfg = folder(tmp_path / "cfg")
    dirs = homes.user_dirs(home, explicit=False, environ={"CLAUDE_CONFIG_DIR": str(cfg)})
    assert dirs.claude == cfg
    assert dirs.problems == ()


def test_claude_folder_follows_the_settings_file_in_home(home, tmp_path):
    cfg = folder(tmp_path / "cfg")
    settings_file(home / ".claude", cfg)
    assert homes.user_dirs(home, explicit=False, environ={}).claude == cfg


def test_the_environment_wins_and_the_settings_file_in_home_is_not_read(home, tmp_path):
    a, b = folder(tmp_path / "a"), folder(tmp_path / "b")
    settings_file(home / ".claude", b)
    dirs = homes.user_dirs(home, explicit=False, environ={"CLAUDE_CONFIG_DIR": str(a)})
    assert dirs.claude == a
    # Not even parsed: a broken file there goes unnoticed.
    write(home / ".claude" / "settings.json", "{ not json")
    dirs = homes.user_dirs(home, explicit=False, environ={"CLAUDE_CONFIG_DIR": str(a)})
    assert dirs.claude == a and dirs.lookup.unreadable == ()


def test_the_settings_file_in_the_named_folder_moves_it_once_more(home, tmp_path):
    a, b = folder(tmp_path / "a"), folder(tmp_path / "b")
    settings_file(a, b)
    dirs = homes.user_dirs(home, explicit=False, environ={"CLAUDE_CONFIG_DIR": str(a)})
    assert dirs.claude == b
    assert dirs.lookup.chained is None


@pytest.mark.parametrize("start", ["environment", "home settings"])
def test_xa_follows_one_step_only_and_records_the_next(home, tmp_path, start):
    a, b, c = folder(tmp_path / "a"), folder(tmp_path / "b"), folder(tmp_path / "c")
    environ = {"CLAUDE_CONFIG_DIR": str(a)} if start == "environment" else {}
    settings_file(a if start == "environment" else home / ".claude", b)
    settings_file(b, c)
    dirs = homes.user_dirs(home, explicit=False, environ=environ)
    assert dirs.claude == b
    assert dirs.lookup.chained == b / "settings.json"
    assert dirs.lookup.chained_to == str(c)


def test_a_settings_file_that_names_its_own_folder_is_not_another_step(home, tmp_path):
    a = folder(tmp_path / "a")
    settings_file(a, a)
    dirs = homes.user_dirs(home, explicit=False, environ={"CLAUDE_CONFIG_DIR": str(a)})
    assert dirs.claude == a and dirs.lookup.chained is None


@pytest.mark.parametrize("kind", ["tilde", "relative", "missing", "file", "blank"])
@pytest.mark.parametrize("origin", ["environment", "home settings", "named folder settings"])
def test_an_unusable_claude_config_dir_leaves_claude_without_a_folder(home, tmp_path, monkeypatch, kind, origin):
    monkeypatch.chdir(tmp_path)
    value = bad_value(kind, tmp_path)
    environ: dict[str, str] = {}
    if origin == "environment":
        environ["CLAUDE_CONFIG_DIR"] = value
        where = None
    elif origin == "home settings":
        settings_file(home / ".claude", value)
        where = "~/.claude/settings.json"
    else:
        a = folder(tmp_path / "a")
        environ["CLAUDE_CONFIG_DIR"] = str(a)
        settings_file(a, value)
        where = (a / "settings.json").as_posix()
    before = tree_snapshot(tmp_path)
    dirs = homes.user_dirs(home, explicit=False, environ=environ)
    assert dirs.claude is None
    problem = dirs.problem("claude")
    assert problem is not None
    assert (problem.variable, problem.origin, problem.value) == ("CLAUDE_CONFIG_DIR", where, value)
    assert REASONS[kind] in problem.reason
    assert value in problem.message() and "CLAUDE_CONFIG_DIR" in problem.fix()
    assert tree_snapshot(tmp_path) == before  # xa creates no folder, not even ./~/cfg


def test_an_empty_claude_config_dir_is_unset(home):
    settings_file(home / ".claude", "")
    dirs = homes.user_dirs(home, explicit=False, environ={"CLAUDE_CONFIG_DIR": ""})
    assert dirs.claude == home / ".claude"
    assert dirs.problems == () and dirs.lookup == homes.ClaudeLookup()


def test_an_explicit_home_follows_no_variable_and_no_settings_file(home, tmp_path):
    a, b = folder(tmp_path / "a"), folder(tmp_path / "b")
    settings_file(home / ".claude", b)
    environ = {"CLAUDE_CONFIG_DIR": str(a), "CODEX_HOME": str(a), "COPILOT_HOME": str(a)}
    dirs = homes.user_dirs(home, explicit=True, environ=environ)
    assert (dirs.claude, dirs.codex, dirs.copilot) == (home / ".claude", home / ".codex", home / ".copilot")
    assert dirs.problems == ()
    assert dirs.lookup.ignored == home / ".claude" / "settings.json"


@pytest.mark.parametrize(
    "content",
    [
        b"{ not json",
        b'["a list"]',
        b'{"env": "not an object"}',
        b'{"env": {"CLAUDE_CONFIG_DIR": 5}}',
        b"\xff\xfe not utf-8",
        b"[" * 100_000,
    ],
)
def test_a_settings_file_xa_cannot_parse_counts_as_unset(home, content):
    path = write(home / ".claude" / "settings.json", content)
    dirs = homes.user_dirs(home, explicit=False, environ={})
    assert dirs.claude == home / ".claude"
    assert dirs.problems == ()
    assert dirs.lookup.unreadable == (path,)


def test_a_settings_file_may_start_with_a_bom(home, tmp_path):
    cfg = folder(tmp_path / "cfg")
    write(home / ".claude" / "settings.json", b"\xef\xbb\xbf" + json.dumps({"env": {"CLAUDE_CONFIG_DIR": str(cfg)}}).encode())
    assert homes.user_dirs(home, explicit=False, environ={}).claude == cfg


def test_a_network_path_in_a_settings_file_is_never_opened(home, monkeypatch):
    settings_file(home / ".claude", "\\\\attacker\\share\\cfg")
    seen = guard_network(monkeypatch)
    dirs = homes.user_dirs(home, explicit=False, environ={})
    assert dirs.claude is None
    assert seen == []
    assert dirs.problem("claude") is not None


# --- M4: CODEX_HOME and COPILOT_HOME follow the same rules -------------------------------------------


@pytest.mark.parametrize("variable, tool", [("CODEX_HOME", "codex"), ("COPILOT_HOME", "copilot")])
@pytest.mark.parametrize("kind", ["tilde", "relative", "missing", "file", "blank"])
def test_an_unusable_tool_home_leaves_that_tool_without_a_folder(home, tmp_path, monkeypatch, variable, tool, kind):
    monkeypatch.chdir(tmp_path)
    value = bad_value(kind, tmp_path)
    before = tree_snapshot(tmp_path)
    dirs = homes.user_dirs(home, explicit=False, environ={variable: value})
    assert getattr(dirs, tool) is None
    problem = dirs.problem(tool)
    assert problem is not None and (problem.variable, problem.origin, problem.value) == (variable, None, value)
    assert REASONS[kind] in problem.reason
    assert tree_snapshot(tmp_path) == before


@pytest.mark.parametrize("variable, tool", [("CODEX_HOME", "codex"), ("COPILOT_HOME", "copilot")])
def test_a_tool_home_naming_an_existing_absolute_folder_moves_that_tool(home, tmp_path, variable, tool):
    target = folder(tmp_path / "tool-home")
    dirs = homes.user_dirs(home, explicit=False, environ={variable: str(target)})
    assert getattr(dirs, tool) == target and dirs.problems == ()


def test_empty_tool_homes_are_unset(home):
    # docs/research/23 section 4.4: CODEX_HOME='' is the same as unset (Codex falls back to ~/.codex).
    dirs = homes.user_dirs(home, explicit=False, environ={"CODEX_HOME": "", "COPILOT_HOME": ""})
    assert (dirs.codex, dirs.copilot, dirs.problems) == (home / ".codex", home / ".copilot", ())


# --- M1 and M4 in xa sync ----------------------------------------------------------------------------


def test_sync_writes_the_claude_rule_into_claude_config_dir(home, source, tmp_path, monkeypatch, implicit, run_xa):
    cfg = folder(tmp_path / "cfg")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    code, out, _ = run_xa("sync")
    assert code == 0
    assert (cfg / RULE).read_text(encoding="utf-8").endswith(SOURCE)
    assert not (home / ".claude").exists()
    assert (cfg / RULE).as_posix() in out
    assert run_xa("sync")[1].count("unchanged") == 4


def test_sync_follows_claude_config_dir_in_the_settings_file(home, source, tmp_path, implicit, run_xa):
    cfg = folder(tmp_path / "cfg")
    settings_file(home / ".claude", cfg)
    assert run_xa("sync", "--only", "claude")[0] == 0
    assert (cfg / RULE).is_file()
    assert not (home / ".claude" / "rules").exists()


@pytest.mark.parametrize("mode", [(), ("--dry-run",), ("--check",), ("--remove",)])
def test_sync_refuses_only_the_claude_target_when_claude_config_dir_is_unusable(
    home, source, tmp_path, monkeypatch, implicit, run_xa, mode
):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "~/cfg")
    code, out, _ = run_xa("sync", *mode)
    assert code == 1
    line = next(line for line in out.splitlines() if line.startswith("claude "))
    assert "$CLAUDE_CONFIG_DIR/rules/xa-shared.md: refused:" in line
    assert '"~/cfg"' in line and "does not expand ~" in line
    assert not (home / ".claude").exists() and not (tmp_path / "~").exists()
    if not mode:
        assert (home / ".codex" / "AGENTS.md").is_file()  # the other targets go on


@pytest.mark.parametrize("variable, name, default", [("CODEX_HOME", "codex", ".codex"), ("COPILOT_HOME", "copilot", ".copilot")])
def test_sync_refuses_a_target_whose_tool_home_is_unusable(
    home, source, tmp_path, monkeypatch, implicit, run_xa, variable, name, default
):
    missing = tmp_path / "missing-home"
    monkeypatch.setenv(variable, str(missing))
    code, out, _ = run_xa("sync")
    assert code == 1
    line = next(line for line in out.splitlines() if line.startswith(f"{name} "))
    assert f"${variable}/" in line and "refused:" in line and "does not exist" in line
    assert not missing.exists() and not (home / default).exists()  # neither the named folder nor the default
    assert (home / ".claude" / RULE).is_file()


def test_sync_writes_through_a_rules_folder_linked_to_home(home, source, tmp_path, monkeypatch, implicit, run_xa):
    # The documented way to keep ~/.claude/rules after setting CLAUDE_CONFIG_DIR: link the rules folder.
    cfg = folder(tmp_path / "cfg")
    shared_rules = folder(home / ".claude" / "rules")
    make_link(cfg / "rules", shared_rules)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    code, out, _ = run_xa("sync", "--only", "claude")
    assert code == 0 and f"{(cfg / RULE).as_posix()}: created" in out
    assert (shared_rules / "xa-shared.md").read_text(encoding="utf-8").endswith(SOURCE)
    assert fsutil.is_link(cfg / "rules")
    assert "unchanged" in run_xa("sync", "--only", "claude")[1]
    assert run_xa("sync", "--only", "claude", "--remove")[0] == 0
    assert not (shared_rules / "xa-shared.md").exists() and fsutil.is_link(cfg / "rules")


def test_sync_backs_up_a_claude_rule_outside_home_under_its_label(home, source, tmp_path, monkeypatch, implicit, run_xa):
    cfg = folder(tmp_path / "cfg")
    write(cfg / RULE, f"{sync.header_line('~/old.md')}\n\nold\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    assert run_xa("sync", "--only", "claude")[0] == 0
    saved = list((home / ".agents" / "xa" / "backups").glob("*/env-CLAUDE_CONFIG_DIR/rules/xa-shared.md"))
    assert len(saved) == 1 and saved[0].read_text(encoding="utf-8").endswith("old\n")


def test_sync_checks_inline_imports_from_claude_config_dir(home, tmp_path, monkeypatch, implicit, run_xa):
    # Claude Code reads <claude>/rules/xa-shared.md, so @notes.md means <claude>/rules/notes.md.
    write(home / ".agents" / "instructions" / "shared.md", "Read @notes.md first.\n")
    cfg = folder(tmp_path / "cfg")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    write(home / ".claude" / "rules" / "notes.md", "not read: Claude Code looks in cfg")
    assert run_xa("sync", "--only", "claude")[0] == 0
    write(cfg / "rules" / "notes.md", "read")
    code, _, err = run_xa("sync", "--only", "claude")
    assert code == 2 and "@notes.md" in err


# --- M1 in xa skills ----------------------------------------------------------------------------------


def test_skills_link_puts_the_link_into_claude_config_dir(home, tmp_path, monkeypatch, implicit, run_xa):
    cfg = folder(tmp_path / "cfg")
    real = make_skill(home / ".agents" / "skills", "demo")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    code, _out, _ = run_xa("skills", "link", "demo")
    assert code == 0
    link = cfg / "skills" / "demo"
    assert fsutil.is_link(link) and fsutil.points_to(link, real)
    assert not (home / ".claude").exists()
    if os.name != "nt":  # <claude> is outside home: the symlink holds the absolute real path
        assert os.readlink(link) == os.path.realpath(real)
    assert "already links" in run_xa("skills", "link", "demo")[1]


def test_skills_share_and_unshare_use_claude_config_dir(home, tmp_path, monkeypatch, implicit, run_xa):
    cfg = folder(tmp_path / "cfg")
    make_skill(cfg / "skills", "demo")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    assert run_xa("skills", "share", "demo")[0] == 0
    shared = home / ".agents" / "skills" / "demo"
    assert (shared / "SKILL.md").is_file() and not fsutil.is_link(shared)
    assert fsutil.is_link(cfg / "skills" / "demo")
    assert list((home / ".agents" / "xa" / "backups").glob("*/env-CLAUDE_CONFIG_DIR/skills/demo/SKILL.md"))
    assert run_xa("skills", "unshare", "demo")[0] == 0
    assert not fsutil.is_link(cfg / "skills" / "demo") and (cfg / "skills" / "demo" / "SKILL.md").is_file()
    assert not shared.exists()


@pytest.mark.parametrize("command", ["share", "link", "unshare"])
def test_skills_commands_refuse_an_unusable_claude_config_dir(home, tmp_path, monkeypatch, implicit, run_xa, command):
    make_skill(home / ".agents" / "skills", "demo")
    make_skill(home / ".claude" / "skills", "demo")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "relative/cfg")
    before = tree_snapshot(tmp_path)
    code, _, err = run_xa("skills", command, "demo")
    assert code == 2
    assert "CLAUDE_CONFIG_DIR" in err and "not an absolute path" in err
    assert tree_snapshot(tmp_path) == before


def test_skills_status_scans_claude_config_dir_instead_of_home(home, tmp_path, monkeypatch, implicit, run_xa):
    cfg = folder(tmp_path / "cfg")
    make_skill(cfg / "skills", "moved")
    make_skill(home / ".claude" / "skills", "unread")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    code, out, _ = run_xa("skills", "status", "--json")
    data = json.loads(out)
    assert code == 0
    assert [s["name"] for s in data["skills"]] == ["moved"]
    assert data["skills"][0]["locations"][0]["dir"] == (cfg / "skills").as_posix()


def test_skills_status_names_claude_config_dir_in_its_hints(home, tmp_path, monkeypatch, implicit, run_xa):
    cfg = folder(tmp_path / "cfg")
    make_skill(home / ".agents" / "skills", "demo")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    data = json.loads(run_xa("skills", "status", "--json")[1])
    hint = find(data["findings"], "skill-not-in-claude")
    assert (cfg / "skills").as_posix() in hint["message"] and "~/.claude" not in hint["message"]


def test_skills_status_warns_and_never_scans_a_guessed_folder(home, tmp_path, monkeypatch, implicit, run_xa):
    make_skill(home / ".claude" / "skills", "guessed")
    make_skill(home / ".codex" / "skills", "guessed-codex")
    make_skill(home / ".agents" / "skills", "shared")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "~/cfg")
    monkeypatch.setenv("CODEX_HOME", "~/codex")
    code, out, _ = run_xa("skills", "status", "--json")
    data = json.loads(out)
    assert code == 0
    assert [s["name"] for s in data["skills"]] == ["shared"]
    assert find(data["findings"], "claude-config-dir-invalid")["level"] == "warning"
    assert find(data["findings"], "codex-home-invalid")["level"] == "warning"
    assert "skill-not-in-claude" not in codes(data["findings"])  # xa skills link would be refused
    text = run_xa("skills", "status")[1]
    assert "claude-config-dir-invalid" in text and "~/cfg" in text


# --- M1 and M4 in xa doctor ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "variable, code",
    [("CLAUDE_CONFIG_DIR", "claude-config-dir-invalid"), ("CODEX_HOME", "codex-home-invalid"), ("COPILOT_HOME", "copilot-home-invalid")],
)
def test_doctor_warns_about_an_unusable_folder_variable(home, project, source, monkeypatch, implicit, run_xa, variable, code):
    good_project(project)
    monkeypatch.setenv(variable, "~/somewhere")
    findings = doctor_json(run_xa, project)
    found = find(findings, code)
    assert found["level"] == "warning"
    assert variable in found["message"] and "~/somewhere" in found["message"] and variable in found["fix"]
    assert "sync-refused" not in codes(findings)  # said once, by the warning above
    assert "claude-config-dir-set" not in codes(findings)


def test_doctor_has_nothing_to_say_about_a_usable_claude_config_dir(home, project, source, tmp_path, monkeypatch, implicit, run_xa):
    good_project(project)
    cfg = folder(tmp_path / "cfg")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    assert run_xa("sync")[0] == 0
    findings = doctor_json(run_xa, project)
    assert not [code for code in codes(findings) if code.startswith(("claude-config-dir", "claude-settings", "sync-"))]


def test_doctor_notes_a_settings_file_it_cannot_parse_without_quoting_it(home, project, implicit, run_xa):
    good_project(project)
    write(home / ".claude" / "settings.json", '{"env": {"XA_TEST": "' + SECRET + '"')
    _code, out, _ = run_xa("doctor", project, "--json")
    found = find(json.loads(out), "claude-settings-unreadable")
    assert found["level"] == "info" and "~/.claude/settings.json" in found["message"]
    assert SECRET not in out and SECRET not in run_xa("doctor", project)[1]


def test_doctor_notes_the_step_xa_does_not_follow(home, project, tmp_path, monkeypatch, implicit, run_xa):
    good_project(project)
    a, b, c = folder(tmp_path / "a"), folder(tmp_path / "b"), folder(tmp_path / "c")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(a))
    settings_file(a, b)
    settings_file(b, c)
    found = find(doctor_json(run_xa, project), "claude-config-dir-chained")
    assert found["level"] == "info"
    assert (b / "settings.json").as_posix() in found["message"] and b.as_posix() in found["message"]
    assert "claude auth status" in found["fix"] and "configDirectory" in found["fix"]


def test_doctor_notes_that_an_explicit_home_does_not_follow_the_settings_file(home, project, tmp_path, run_xa):
    good_project(project)
    settings_file(home / ".claude", folder(tmp_path / "cfg"))
    found = find(doctor_json(run_xa, project), "claude-config-dir-not-followed")
    assert found["level"] == "info" and "--home" in found["message"]


def test_doctor_notes_a_claude_rule_that_claude_code_no_longer_reads(home, project, source, tmp_path, monkeypatch, run_xa):
    good_project(project)
    assert run_xa("sync", "--only", "claude")[0] == 0  # XA_HOME is set: written to ~/.claude/rules
    old = home / ".claude" / RULE
    monkeypatch.delenv("XA_HOME")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder(tmp_path / "cfg")))
    found = find(doctor_json(run_xa, project), "sync-stale-claude-target")
    assert found["level"] == "info"
    assert "~/.claude/rules/xa-shared.md" in found["message"] and "delete" in found["fix"].lower()
    assert old.is_file()  # xa never deletes it


def test_doctor_does_not_call_a_linked_rules_folder_stale(home, project, source, tmp_path, monkeypatch, implicit, run_xa):
    good_project(project)
    cfg = folder(tmp_path / "cfg")
    make_link(cfg / "rules", folder(home / ".claude" / "rules"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    assert run_xa("sync", "--only", "claude")[0] == 0
    assert "sync-stale-claude-target" not in codes(doctor_json(run_xa, project))


def test_doctor_takes_claude_md_in_claude_config_dir_for_the_user_file(home, tmp_path, monkeypatch, implicit, run_xa):
    work = tmp_path / "work"
    project = good_project(work / "proj")
    write(work / ".claude" / "CLAUDE.md", "# my user-level rules\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(work / ".claude"))
    assert "claude-md-shadows-agents-md" not in codes(doctor_json(run_xa, project, "--no-global"))


# --- M1, item 9: a project whose .claude is Claude Code's settings folder ---------------------------------


@pytest.mark.parametrize("command", ["init", "link", "mcp"])
def test_project_commands_refuse_a_project_whose_claude_folder_is_claude_config_dir(
    home, tmp_path, monkeypatch, implicit, run_xa, command
):
    work = tmp_path / "work"
    folder(work / ".claude")
    write(work / ".mcp.json", '{"mcpServers": {}}')
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(work / ".claude"))
    before = tree_snapshot(work)
    code, _, err = run_xa(command, work)
    assert code == 2
    assert "CLAUDE_CONFIG_DIR" in err and "xa skills" in err
    assert tree_snapshot(work) == before


def test_doctor_says_a_project_whose_claude_folder_is_claude_config_dir_is_not_a_project(home, tmp_path, monkeypatch, implicit, run_xa):
    work = good_project(tmp_path / "work")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(work / ".claude"))
    found = find(doctor_json(run_xa, work, "--no-global"), "project-is-home")
    assert "CLAUDE_CONFIG_DIR" in found["message"]


# --- M1, item 2: other settings values never leave the file -------------------------------------------------


@pytest.mark.parametrize("case", ["usable", "unusable", "broken"])
def test_other_settings_values_never_reach_output_or_files(home, project, source, tmp_path, monkeypatch, implicit, run_xa, case):
    good_project(project)
    make_skill(home / ".agents" / "skills", "demo")
    cfg = folder(tmp_path / "cfg")
    if case == "broken":
        write(home / ".claude" / "settings.json", '{"env": {"ANTHROPIC_API_KEY": "' + SECRET + '", ')
    else:
        settings_file(home / ".claude", cfg if case == "usable" else "~/cfg", extra={"ANTHROPIC_API_KEY": SECRET})
    seen = []
    for args in (
        ("sync",),
        ("sync", "--dry-run"),
        ("doctor", project),
        ("doctor", project, "--json"),
        ("skills", "status"),
        ("skills", "status", "--json"),
        ("skills", "link", "demo"),
        ("mcp", project, "--dry-run"),
    ):
        _code, out, err = run_xa(*args)
        seen.append(out + err)
    assert all(SECRET not in text for text in seen)
    for path in tmp_path.rglob("*"):
        if path.is_file() and path.name != "settings.json":
            assert SECRET.encode() not in path.read_bytes(), path


def test_a_symlinked_home_settings_file_is_followed(home, tmp_path, monkeypatch):
    # dotfiles keep settings.json elsewhere; reading through the link is fine (it is the user's file).
    if not symlinks_supported(tmp_path):
        pytest.skip("this machine cannot create symlinks")
    cfg = folder(tmp_path / "cfg")
    real = settings_file(tmp_path / "dotfiles", cfg)
    folder(home / ".claude")
    os.symlink(real, home / ".claude" / "settings.json")
    assert homes.user_dirs(home, explicit=False, environ={}).claude == cfg
