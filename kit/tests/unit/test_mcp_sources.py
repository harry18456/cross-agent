"""xa mcp: every row of the third table in docs/decisions/0012 (any MCP file can be the start)."""

from __future__ import annotations

import codecs
import json
import os
import stat
import tomllib
from pathlib import Path

import pytest

from xa import doctor, fsutil, mcp

from .helpers import tree_snapshot, write
from .test_mcp import AGY, BEGIN, CODEX_BLOCK, END, SERVERS

EMPTY_BLOCK = f"{BEGIN}\n{END}\n"
FS = {"command": "npx", "args": ["-y", "fs-mcp"], "env": {"LOG": "1"}}
FS_TOML = '[mcp_servers.fs]\ncommand = "npx"\nargs = ["-y", "fs-mcp"]\nenv = { LOG = "1" }\n'
WEB = {"type": "http", "url": "https://mcp.example.com/mcp", "headers": {"X-Team": "${TEAM}"}}
WEB_TOML = '[mcp_servers.web]\nurl = "https://mcp.example.com/mcp"\nhttp_headers = { "X-Team" = "${TEAM}" }\n'
WEB_AGY = {"serverUrl": "https://mcp.example.com/mcp", "headers": {"X-Team": "${TEAM}"}}
OTHER = {"command": "other", "args": ["PRIVATE-ARG"]}
STARTS_FROM = {"claude": ".mcp.json", "codex": ".codex/config.toml", "agy": ".agents/mcp_config.json"}


@pytest.fixture(autouse=True)
def bounded_ancestors(monkeypatch, tmp_path):
    """Keep doctor's walk to the parent folders inside tmp_path."""
    real = doctor.ancestors
    monkeypatch.setattr(doctor, "ancestors", lambda path: [p for p in real(path) if fsutil.is_within(p, tmp_path)])


def codex(p: Path) -> Path:
    return p / ".codex" / "config.toml"


def agy(p: Path) -> Path:
    return p / ".agents" / "mcp_config.json"


def write_servers(path: Path, **servers) -> Path:
    return write(path, json.dumps({"mcpServers": servers}, indent=2) + "\n")


def servers_in(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))["mcpServers"]


def codex_servers(p: Path) -> dict:
    return tomllib.loads(codex(p).read_text(encoding="utf-8")).get("mcp_servers", {})


def in_sync(run_xa, project: Path) -> str:
    """A second run and --check find nothing to do. Returns what the second run printed."""
    before = tree_snapshot(project)
    code, out, _ = run_xa("mcp", project)
    assert code == 0 and tree_snapshot(project) == before
    assert run_xa("mcp", project, "--check")[0] == 0
    return out


# --- no .mcp.json ---------------------------------------------------------------------------


def test_codex_servers_start_a_mcp_json(home, project, run_xa):
    config = f'model = "o3"\n\n{FS_TOML}startup_timeout_sec = 20\n\n{WEB_TOML}'
    write(codex(project), config)
    code, out, _ = run_xa("mcp", project)
    assert code == 0
    expected = json.dumps({"mcpServers": {"fs": FS, "web": WEB}}, indent=2) + "\n"
    assert (project / ".mcp.json").read_text(encoding="utf-8") == expected
    # The user's tables stay, Codex-only keys included, and xa does not repeat them in its block.
    assert codex(project).read_text(encoding="utf-8") == f"{config}\n{EMPTY_BLOCK}"
    assert servers_in(agy(project)) == {"fs": FS, "web": WEB_AGY}
    assert "warning: server fs: not converted: startup_timeout_sec" in out.splitlines()
    assert "claude   .mcp.json: created" in out.splitlines() and "  added: fs" in out.splitlines()
    assert "not converted" not in in_sync(run_xa, project)


def test_agy_servers_start_a_mcp_json(home, project, run_xa):
    write_servers(agy(project), web=WEB_AGY, fs=FS, old={"url": "https://old.example.com/mcp"})
    assert run_xa("mcp", project)[0] == 0
    remote = {"type": "http", "url": "https://old.example.com/mcp"}  # Claude Code needs the type
    assert servers_in(project / ".mcp.json") == {"web": WEB, "fs": FS, "old": remote}
    assert list(servers_in(project / ".mcp.json")) == ["web", "fs", "old"]
    assert set(codex_servers(project)) == {"web", "fs", "old"}
    in_sync(run_xa, project)


def test_servers_of_both_files_are_joined(home, project, run_xa):
    write(codex(project), FS_TOML)
    write_servers(agy(project), fs={**FS, "headers": {}}, web=WEB_AGY)  # an empty value is no difference
    assert run_xa("mcp", project)[0] == 0
    assert servers_in(project / ".mcp.json") == {"fs": FS, "web": WEB}
    in_sync(run_xa, project)


def test_a_different_definition_in_both_files_stops(home, project, run_xa):
    write(codex(project), FS_TOML + WEB_TOML)
    write_servers(agy(project), fs=OTHER)
    before = tree_snapshot(project)
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert tree_snapshot(project) == before
    assert "different" in err and "fs" in err and "web" not in err and "PRIVATE-ARG" not in err
    assert "`xa mcp --from codex`" in err and "`xa mcp --from agy`" in err


def test_from_picks_the_definition_and_keeps_the_other_servers(home, project, run_xa):
    write(codex(project), FS_TOML + WEB_TOML)
    write_servers(agy(project), fs=OTHER, more=OTHER)
    assert run_xa("mcp", project, "--from", "codex")[0] == 0
    assert servers_in(project / ".mcp.json") == {"fs": FS, "web": WEB, "more": OTHER}
    assert servers_in(agy(project)) == {"fs": FS, "web": WEB_AGY, "more": OTHER}
    in_sync(run_xa, project)


def test_from_agy_leaves_a_different_hand_written_codex_table_to_the_user(home, project, run_xa):
    write(codex(project), FS_TOML)
    write_servers(agy(project), fs=OTHER)
    code, out, _ = run_xa("mcp", project, "--from", "agy")
    assert code == 1  # xa never edits text outside its block
    assert servers_in(project / ".mcp.json") == {"fs": OTHER}
    assert codex(project).read_text(encoding="utf-8") == FS_TOML
    assert "delete that table by hand" in out.lower()


@pytest.mark.parametrize("winner", [None, "claude", "codex", "agy"])
def test_nothing_to_start_from(home, project, run_xa, winner):
    write(codex(project), 'model = "o3"\n\n[mcp_servers.user.tools.t]\nenabled = true\n')  # no definition
    code, _, err = run_xa("mcp", project, *(["--from", winner] if winner else []))
    assert code == 2
    assert STARTS_FROM[winner or "claude"] in err
    assert not (project / ".mcp.json").exists() and not agy(project).exists()


def test_the_servers_in_the_xa_block_can_bring_mcp_json_back(home, project, run_xa):
    write(project / ".mcp.json", json.dumps(SERVERS))
    run_xa("mcp", project)
    (project / ".mcp.json").unlink()
    assert run_xa("mcp", project)[0] == 0
    assert set(servers_in(project / ".mcp.json")) == {"fs", "remote"}
    assert codex(project).read_text(encoding="utf-8") == CODEX_BLOCK + "\n"


@pytest.mark.parametrize(
    ("rel", "text"),
    [
        (".codex/config.toml", "this is = = not toml\n"),
        (".codex/config.toml", f"{BEGIN}\nno end marker\n"),
        (".codex/config.toml", '[mcp_servers.fs]\ncommand = "npx"\nargs = "PRIVATE-ARG"\n'),
        (".codex/config.toml", f"{FS_TOML}\n{BEGIN}\n[mcp_servers.web\n{END}\n"),  # xa would write over that block
        (".agents/mcp_config.json", "not json"),
        (".agents/mcp_config.json", '{"mcpServers": {"fs": {"command": "npx", "env": {"A": 1}}}}'),
    ],
)
def test_a_file_xa_cannot_read_is_no_start(home, project, run_xa, rel, text):
    write(project / rel, text)
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert rel in err and "PRIVATE-ARG" not in err
    assert not (project / ".mcp.json").exists()


# --- a server that .mcp.json does not have -----------------------------------------------------


def test_a_server_only_agy_has_stops_and_the_user_chooses(home, project, run_xa):
    write_servers(project / ".mcp.json", fs=FS)
    run_xa("mcp", project)
    write_servers(agy(project), fs=FS, web=WEB_AGY)
    before = tree_snapshot(project)
    code, _, err = run_xa("mcp", project)
    assert code == 2 and tree_snapshot(project) == before
    assert "web" in err and "`xa mcp --from agy`" in err and "`xa mcp --prune`" in err

    code, out, _ = run_xa("mcp", project, "--from", "agy")
    assert code == 0 and "  added: web" in out.splitlines()
    assert servers_in(project / ".mcp.json") == {"fs": FS, "web": WEB}
    in_sync(run_xa, project)


def test_a_server_only_a_codex_table_has_is_a_hint(home, project, run_xa):
    write_servers(project / ".mcp.json", fs=FS)
    write(codex(project), WEB_TOML)
    code, out, _ = run_xa("mcp", project)
    assert code == 0
    hints = [line for line in out.splitlines() if "`xa mcp --from codex`" in line]
    assert len(hints) == 1 and "web" in hints[0]
    assert set(servers_in(project / ".mcp.json")) == {"fs"}
    assert codex(project).read_text(encoding="utf-8").startswith(WEB_TOML)

    assert run_xa("mcp", project, "--from", "codex")[0] == 0
    assert servers_in(project / ".mcp.json") == {"fs": FS, "web": WEB}
    assert "--from codex" not in in_sync(run_xa, project)


def test_a_server_removed_from_mcp_json_leaves_the_xa_block_without_a_hint(home, project, run_xa):
    write_servers(project / ".mcp.json", fs=FS, web=WEB)
    run_xa("mcp", project)
    write_servers(project / ".mcp.json", fs=FS)
    code, out, _ = run_xa("mcp", project, "--prune")
    assert code == 0 and "--from codex" not in out
    assert set(codex_servers(project)) == {"fs"}


# --- the same name, another definition -----------------------------------------------------------


def test_mcp_json_wins_once_xa_has_synced_the_project(home, project, run_xa):
    write_servers(project / ".mcp.json", fs=FS)
    run_xa("mcp", project)
    write_servers(agy(project), fs=OTHER)
    code, out, _ = run_xa("mcp", project)
    assert code == 0 and "  replaced: fs" in out.splitlines()
    assert servers_in(agy(project)) == {"fs": FS}


def test_a_project_xa_never_synced_stops_and_the_user_chooses(home, project, run_xa):
    write_servers(project / ".mcp.json", fs=FS)
    write_servers(agy(project), fs=OTHER)
    before = tree_snapshot(project)
    for extra in ([], ["--check"], ["--prune"], ["--dry-run"]):
        code, out, err = run_xa("mcp", project, *extra)
        assert code == 2 and tree_snapshot(project) == before
        assert "fs" in err and "PRIVATE-ARG" not in out + err
        assert "`xa mcp --from claude`" in err and "`xa mcp --from agy`" in err


@pytest.mark.parametrize(("winner", "result"), [("claude", FS), ("agy", OTHER)])
def test_from_decides_between_mcp_json_and_agy(home, project, run_xa, winner, result):
    write_servers(project / ".mcp.json", fs=FS, more=OTHER)
    write_servers(agy(project), fs=OTHER)
    code, out, _ = run_xa("mcp", project, "--from", winner)
    assert code == 0 and "  replaced: fs" in out.splitlines()
    for path in (project / ".mcp.json", agy(project)):
        assert servers_in(path) == {"fs": result, "more": OTHER}  # --from never deletes
    assert codex_servers(project)["fs"] == result
    in_sync(run_xa, project)


def test_from_codex_does_not_decide_about_a_server_codex_does_not_have(home, project, run_xa):
    write_servers(project / ".mcp.json", fs=FS)
    write(codex(project), WEB_TOML)
    write_servers(agy(project), fs=OTHER)
    code, _, err = run_xa("mcp", project, "--from", "codex")
    assert code == 2 and "`xa mcp --from claude`" in err
    assert servers_in(project / ".mcp.json") == {"fs": FS}


@pytest.mark.parametrize("synced", [False, True])
def test_a_different_hand_written_codex_table_is_refused(home, project, run_xa, synced):
    write_servers(project / ".mcp.json", fs=OTHER)
    if synced:
        run_xa("mcp", project)
        write(codex(project), FS_TOML + "\n" + codex(project).read_text(encoding="utf-8"))
    else:
        write(codex(project), FS_TOML)
    before = codex(project).read_bytes()
    code, out, _ = run_xa("mcp", project)
    assert code == 1 and codex(project).read_bytes() == before
    refused = next(line for line in out.splitlines() if line.startswith("codex") and "refused" in line)
    assert "`xa mcp --from codex`" in refused and "delete that table by hand" in refused.lower()

    assert run_xa("mcp", project, "--from", "codex")[0] == 0
    assert servers_in(project / ".mcp.json") == {"fs": FS} == servers_in(agy(project))
    assert codex(project).read_text(encoding="utf-8").startswith(FS_TOML)
    assert codex_servers(project) == {"fs": FS}  # one definition: the file is valid TOML again
    in_sync(run_xa, project)


@pytest.mark.parametrize("line", ["enabled = false", 'cwd = "/srv"'])
def test_a_refused_codex_table_names_only_what_helps(home, project, run_xa, line):
    # --from does not take a disabled server, so that is no way out for it.
    write_servers(project / ".mcp.json", fs=OTHER)
    write(codex(project), f"{FS_TOML}{line}\n")
    out = run_xa("mcp", project)[1]
    refused = next(line for line in out.splitlines() if line.startswith("codex") and "refused" in line)
    assert ("--from codex" in refused) == (line != "enabled = false")
    assert "delete that table by hand" in refused.lower()


def test_a_read_only_codex_file_still_shows_that_xa_synced_the_project(home, project, run_xa):
    write_servers(project / ".mcp.json", fs=FS)
    run_xa("mcp", project)
    write_servers(project / ".mcp.json", fs=OTHER)
    os.chmod(codex(project), stat.S_IREAD)
    try:
        code, out, _ = run_xa("mcp", project)
    finally:
        os.chmod(codex(project), stat.S_IREAD | stat.S_IWRITE)
    assert code == 1 and "refused: is read-only" in out
    assert servers_in(agy(project)) == {"fs": OTHER}


def test_an_equal_hand_written_codex_table_stays_with_its_own_keys(home, project, run_xa):
    table = f'{FS_TOML}startup_timeout_sec = 20\n\n[mcp_servers.fs.tools.read]\napproval_mode = "approve"\n'
    write(codex(project), table)
    write_servers(project / ".mcp.json", fs={**FS, "timeout": 5}, web={**WEB, "headers": WEB["headers"]})
    assert run_xa("mcp", project)[0] == 0
    text = codex(project).read_text(encoding="utf-8")
    assert text.startswith(table)
    assert "fs" not in text[text.index(BEGIN) :] and "web" in text[text.index(BEGIN) :]
    in_sync(run_xa, project)


def test_an_equal_agy_entry_stays_with_its_own_keys(home, project, run_xa):
    write_servers(project / ".mcp.json", fs=FS, web=WEB)
    entries = {"web": {"url": WEB["url"], "headers": WEB["headers"]}, "fs": {**FS, "disabledTools": ["rm"]}}
    before = write_servers(agy(project), **entries).read_bytes()
    assert run_xa("mcp", project)[0] == 0
    assert agy(project).read_bytes() == before
    write_servers(project / ".mcp.json", fs=OTHER, web=WEB)
    assert run_xa("mcp", project)[0] == 0
    assert servers_in(agy(project)) == {"fs": OTHER, "web": entries["web"]}


@pytest.mark.parametrize("rel", [".mcp.json", ".codex/config.toml", ".agents/mcp_config.json"])
def test_a_number_too_long_to_read_is_a_message_not_a_traceback(home, project, run_xa, rel):
    # Python refuses to convert an integer of 5000 digits (ValueError).
    write_servers(project / ".mcp.json", fs=FS)
    number = "1" * 5000
    write(project / rel, f"x = {number}\n" if rel.endswith("toml") else f'{{"mcpServers": {{"x": {number}}}}}')
    code, out, err = run_xa("mcp", project)
    assert code == (2 if rel == ".mcp.json" else 1) and "is not valid" in out + err
    assert run_xa("init", project)[1].splitlines()[-1].startswith(HINT)
    assert "mcp-out-of-date" in run_xa("doctor", project, "--no-global")[1]


# --- --from and .mcp.json --------------------------------------------------------------------------


def test_from_keeps_everything_else_in_mcp_json(home, project, run_xa):
    text = '{\r\n\t"note": "規則",\r\n\t"mcpServers": {\r\n\t\t"b": {"command": "b", "timeout": 5},\r\n\t\t"a": {"command": "a"}\r\n\t},\r\n\t"z": 1\r\n}\r\n'
    write(project / ".mcp.json", codecs.BOM_UTF8 + text.encode("utf-8"))
    write_servers(agy(project), a=OTHER, c=FS, b={"command": "b"})
    assert run_xa("mcp", project, "--from", "agy")[0] == 0
    data = (project / ".mcp.json").read_bytes()
    assert data.startswith(codecs.BOM_UTF8 + b'{\r\n\t"note": "\xe8\xa6\x8f')
    assert data.count(b"\r\n") == data.count(b"\n") and data.endswith(b"}\r\n")
    parsed = json.loads(data.decode("utf-8-sig"))
    assert list(parsed) == ["note", "mcpServers", "z"]
    # b is the same on the keys both files have, so it keeps its own timeout.
    assert list(parsed["mcpServers"].items()) == [("b", {"command": "b", "timeout": 5}), ("a", OTHER), ("c", FS)]
    saved = list((home / ".agents" / "xa" / "backups").glob(f"*/projects/{project.name}/.mcp.json"))
    assert [path.read_bytes() for path in saved] == [codecs.BOM_UTF8 + text.encode("utf-8")]


def test_from_cannot_be_combined_with_check(home, project, run_xa):
    write_servers(project / ".mcp.json", fs=FS)
    code, _, err = run_xa("mcp", project, "--check", "--from", "agy")
    assert code == 2 and "not allowed with" in err
    assert run_xa("mcp", project, "--from", "copilot")[0] == 2


@pytest.mark.parametrize("winner", ["codex", "agy"])
def test_from_a_file_that_is_not_there(home, project, run_xa, winner):
    write_servers(project / ".mcp.json", fs=FS)
    code, _, err = run_xa("mcp", project, "--from", winner)
    assert code == 2 and STARTS_FROM[winner] in err
    assert not codex(project).exists() and not agy(project).exists()


def test_from_can_replace_a_server_xa_skips(home, project, run_xa):
    write_servers(project / ".mcp.json", web={"type": "sse", "url": "https://mcp.example.com/mcp"})
    write_servers(agy(project), web=WEB_AGY)
    assert run_xa("mcp", project)[0] == 2
    assert run_xa("mcp", project, "--from", "agy")[0] == 0
    assert servers_in(project / ".mcp.json") == {"web": WEB}


@pytest.mark.parametrize("state", ["folder", "read-only"])
def test_a_mcp_json_xa_cannot_write_stops_before_any_change(home, project, run_xa, state):
    write(codex(project), WEB_TOML)
    target = project / ".mcp.json"
    if state == "folder":
        target.mkdir()
    else:
        os.chmod(write_servers(target, fs=FS), stat.S_IREAD)
    before = tree_snapshot(project)
    try:
        code, _, err = run_xa("mcp", project, "--from", "codex")
        assert tree_snapshot(project) == before
    finally:
        os.chmod(target, stat.S_IRWXU)
    assert code == 2 and ("not a regular file" if state == "folder" else "read-only") in err


def test_dry_run_shows_the_mcp_json_change_without_secrets(home, project, tmp_path, run_xa):
    write(codex(project), '[mcp_servers.db]\ncommand = "db"\nenv = { PASSWORD = "s3cret-1" }\n')
    before = tree_snapshot(tmp_path)
    code, out, _ = run_xa("mcp", project, "--dry-run")
    assert code == 0 and tree_snapshot(tmp_path) == before
    lines = out.splitlines()
    assert "claude   .mcp.json: would create" in lines and "  would add: db" in lines
    assert "+++ b/.mcp.json" in lines and '+      "command": "db",' in lines
    assert "s3cret-1" not in out


def test_check_reports_a_missing_mcp_json_and_writes_nothing(home, project, run_xa):
    write(codex(project), FS_TOML)
    before = tree_snapshot(project)
    code, out, _ = run_xa("mcp", project, "--check")
    assert code == 1 and tree_snapshot(project) == before
    assert "claude   .mcp.json: out of date, would create" in out.splitlines()


def test_the_other_files_wait_when_mcp_json_cannot_be_written(home, project, run_xa, monkeypatch):
    write(codex(project), FS_TOML)
    real = fsutil.Scope.write

    def full(self, path, data, mode=None):
        if path.name == ".mcp.json":
            raise OSError(28, "No space left on device")
        return real(self, path, data, mode)

    monkeypatch.setattr(fsutil.Scope, "write", full)
    before = tree_snapshot(project)
    code, out, _ = run_xa("mcp", project)
    assert code == 1 and "No space left on device" in out
    assert tree_snapshot(project) == before


# --- disabled servers ------------------------------------------------------------------------------


def test_disabled_servers_are_not_added(home, project, run_xa):
    write(codex(project), f"{FS_TOML}enabled = false\n\n{WEB_TOML}")
    web = {**WEB_AGY, "disabled": False}
    before = write_servers(agy(project), off={**OTHER, "disabled": True}, web=web).read_bytes()
    code, out, _ = run_xa("mcp", project)
    assert code == 0
    assert servers_in(project / ".mcp.json") == {"web": WEB}
    for name, rel in (("fs", ".codex/config.toml"), ("off", ".agents/mcp_config.json")):
        assert len([line for line in out.splitlines() if f"server {name} is disabled in {rel}" in line]) == 1
    assert agy(project).read_bytes() == before  # agy does not start it, so it may stay there
    in_sync(run_xa, project)
    assert run_xa("mcp", project, "--prune")[0] == 0
    assert servers_in(agy(project)) == {"web": web}


# --- secrets ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("ignored", ["", ".mcp.json\n", ".agents/\n", ".mcp.json\n.agents/mcp_config.json\n"])
def test_literal_values_of_an_ignored_file_stay_out_of_git(home, project, tmp_path, run_xa, ignored):
    write(codex(project), '[mcp_servers.db]\ncommand = "db"\nenv = { PASSWORD = "s3cret-1" }\n')
    write(project / ".gitignore", ".codex/config.toml\n" + ignored)
    before = tree_snapshot(tmp_path)
    code, out, err = run_xa("mcp", project)
    missing = [rel for rel in (".mcp.json", ".agents/mcp_config.json") if rel.split("/")[0] not in ignored]
    assert code == (2 if missing else 0)
    assert "s3cret-1" not in out + err
    if missing:
        assert "git ignores .codex/config.toml" in err and "into .mcp.json and from there into" in err
        assert [line.strip() for line in err.splitlines()[1:]] == missing
        assert tree_snapshot(tmp_path) == before


def test_an_ignored_file_without_literal_values_may_start_a_mcp_json(home, project, run_xa):
    write(codex(project), WEB_TOML)
    write(project / ".gitignore", ".codex/config.toml\n")
    assert run_xa("mcp", project)[0] == 0


def test_an_ignored_file_that_adds_nothing_does_not_matter(home, project, run_xa):
    write_servers(project / ".mcp.json", fs=FS)
    write(codex(project), FS_TOML)
    write(project / ".gitignore", ".codex/config.toml\n")
    assert run_xa("mcp", project)[0] == 0


def test_literal_values_are_named_with_every_file_they_go_to(home, project, run_xa):
    write(codex(project), FS_TOML)
    out = run_xa("mcp", project)[1]
    line = next(line for line in out.splitlines() if "copied as written" in line)
    assert "(LOG)" in line and ".mcp.json" in line and ".agents/mcp_config.json" in line


def test_a_new_mcp_json_is_no_easier_to_read_than_its_source(home, project, monkeypatch):
    write(codex(project), FS_TOML)
    os.chmod(codex(project), 0o600)
    monkeypatch.setattr(fsutil, "POSIX", True)
    plan = mcp.plan_mcp(project)
    expected = 0o666 if os.name == "nt" else 0o600  # Windows shows every writable file as rw-rw-rw-
    assert [(tp.name, tp.file_mode) for tp in plan.targets] == [(name, expected) for name in ("claude", "codex", "agy")]


# --- xa init and xa doctor ----------------------------------------------------------------------------

HINT = "MCP: run `xa mcp` to "


def test_init_ends_with_a_hint_when_xa_mcp_has_work(home, project, run_xa):
    assert HINT not in run_xa("init", project)[1]
    write(codex(project), FS_TOML)
    lines = run_xa("init", project)[1].splitlines()
    assert len([line for line in lines if line.startswith(HINT)]) == 1 and lines[-1].startswith(HINT)
    assert not (project / ".mcp.json").exists()  # init does not run it
    run_xa("mcp", project)
    assert HINT not in run_xa("init", project)[1]
    write_servers(project / ".mcp.json", fs=OTHER)
    assert HINT in run_xa("init", project)[1]


def test_doctor_names_servers_without_a_mcp_json(home, project, run_xa):
    def found() -> list[dict]:
        out = run_xa("doctor", project, "--no-global", "--json")[1]
        return [f for f in json.loads(out) if f["code"].startswith("mcp-")]

    assert found() == []
    write(codex(project), WEB_TOML)
    write_servers(agy(project), fs=FS, web=WEB_AGY)
    (finding,) = found()
    assert (finding["level"], finding["code"]) == ("info", "mcp-json-missing")
    assert finding["message"].endswith("Claude Code and Copilot CLI do not have these MCP servers: fs, web")
    assert "Run `xa mcp`" in finding["fix"]
    run_xa("mcp", project)
    assert found() == []


def test_doctor_leaves_the_users_own_codex_servers_alone_at_home(home, run_xa):
    write(codex(home), FS_TOML)
    assert "mcp-json-missing" not in run_xa("doctor", home, "--no-global")[1]


def test_the_files_agree_after_every_start(home, tmp_path, run_xa):
    # The three files end up the same, whichever of them came first.
    wanted = {name: SERVERS["mcpServers"][name] for name in ("fs", "remote")}
    starts = {
        ".mcp.json": json.dumps({"mcpServers": wanted}),
        ".codex/config.toml": CODEX_BLOCK.replace(f"{BEGIN}\n", "").replace(END, ""),
        ".agents/mcp_config.json": json.dumps(AGY),
    }
    for number, (rel, content) in enumerate(starts.items()):
        project = tmp_path / f"start{number}"
        write(project / rel, content)
        assert run_xa("mcp", project)[0] == 0
        assert servers_in(project / ".mcp.json") == wanted
        assert servers_in(agy(project)) == AGY["mcpServers"]
        assert set(codex_servers(project)) == {"fs", "remote"}
        in_sync(run_xa, project)
