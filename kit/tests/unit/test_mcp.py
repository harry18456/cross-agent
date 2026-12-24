from __future__ import annotations

import codecs
import json
import os
import stat
import subprocess
import tomllib
from pathlib import Path

import pytest

from xa import fsutil, mcp

from .helpers import make_link, tree_snapshot, write

SERVERS = {
    "mcpServers": {
        "fs": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-filesystem", "."],
            "env": {"LOG": "1"},
        },
        "remote": {
            "type": "http",
            "url": "https://mcp.example.com/mcp",
            "headers": {"Authorization": "Bearer ${TOKEN}"},
        },
        "legacy": {"type": "sse", "url": "https://sse.example.com/sse"},
    }
}

BEGIN = "# >>> xa:mcp (generated from .mcp.json; edit that file, then run: xa mcp) >>>"
END = "# <<< xa:mcp <<<"
CODEX_BLOCK = (
    f"{BEGIN}\n"
    '[mcp_servers."fs"]\n'
    'command = "npx"\n'
    'args = ["-y", "@modelcontextprotocol/server-filesystem", "."]\n'
    'env = { "LOG" = "1" }\n'
    "\n"
    '[mcp_servers."remote"]\n'
    'url = "https://mcp.example.com/mcp"\n'
    'http_headers = { "Authorization" = "Bearer ${TOKEN}" }\n'
    f"{END}"
)
AGY = {
    "mcpServers": {
        "fs": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-filesystem", "."],
            "env": {"LOG": "1"},
        },
        "remote": {"serverUrl": "https://mcp.example.com/mcp", "headers": {"Authorization": "Bearer ${TOKEN}"}},
    }
}


def codex(p: Path) -> Path:
    return p / ".codex" / "config.toml"


def agy(p: Path) -> Path:
    return p / ".agents" / "mcp_config.json"


def backups(home: Path) -> Path:
    return home / ".agents" / "xa" / "backups"


@pytest.fixture
def source(project) -> Path:
    return write(project / ".mcp.json", json.dumps(SERVERS, indent=2))


# --- generation -----------------------------------------------------------------------


def test_mcp_writes_codex_block_and_agy_file(home, project, source, run_xa):
    code, out, _ = run_xa("mcp", project)
    assert code == 0
    assert codex(project).read_text(encoding="utf-8") == CODEX_BLOCK + "\n"
    assert json.loads(agy(project).read_text(encoding="utf-8")) == AGY
    assert "trusted" in out


def test_mcp_agy_file_format(home, project, source, run_xa):
    run_xa("mcp", project)
    text = agy(project).read_text(encoding="utf-8")
    assert text == json.dumps(AGY, indent=2, ensure_ascii=False) + "\n"
    assert list(json.loads(text)["mcpServers"]) == ["fs", "remote"]


def test_mcp_warns_about_sse_and_env_placeholders(home, project, source, run_xa):
    out = run_xa("mcp", project)[1]
    assert "legacy" in out and "SSE" in out
    assert "${" in out and "remote" in out


def test_mcp_second_run_is_a_no_op(home, project, source, run_xa):
    run_xa("mcp", project)
    before = tree_snapshot(project)
    code, _out, _ = run_xa("mcp", project)
    assert code == 0
    assert tree_snapshot(project) == before
    assert not backups(home).exists()


def test_mcp_escapes_strings_for_toml(home, project, run_xa):
    tricky = 'quote " back \\ tab \t nl \n del \x7f 中文'
    write(
        project / ".mcp.json",
        json.dumps({"mcpServers": {'od"d.name': {"command": tricky, "args": [tricky], "env": {"K Y": tricky}}}}),
    )
    assert run_xa("mcp", project)[0] == 0
    parsed = tomllib.loads(codex(project).read_text(encoding="utf-8"))
    server = parsed["mcp_servers"]['od"d.name']
    assert server == {"command": tricky, "args": [tricky], "env": {"K Y": tricky}}


def test_mcp_keeps_source_order_and_stdio_type(home, project, run_xa):
    servers = {"mcpServers": {"b": {"type": "stdio", "env": {}, "command": "b"}, "a": {"command": "a", "args": []}}}
    write(project / ".mcp.json", json.dumps(servers))
    run_xa("mcp", project)
    data = json.loads(agy(project).read_text(encoding="utf-8"))
    assert list(data["mcpServers"]) == ["b", "a"]
    assert list(data["mcpServers"]["b"]) == ["env", "command"]
    parsed = tomllib.loads(codex(project).read_text(encoding="utf-8"))
    assert parsed["mcp_servers"]["b"] == {"env": {}, "command": "b"}


def test_mcp_empty_server_list(home, project, run_xa):
    write(project / ".mcp.json", '{"mcpServers": {}}')
    assert run_xa("mcp", project)[0] == 0
    assert codex(project).read_text(encoding="utf-8") == f"{BEGIN}\n{END}\n"
    assert json.loads(agy(project).read_text(encoding="utf-8")) == {"mcpServers": {}}


def test_mcp_skips_unsupported_types(home, project, run_xa):
    write(project / ".mcp.json", json.dumps({"mcpServers": {"w": {"type": "ws", "url": "ws://x"}}}))
    code, out, _ = run_xa("mcp", project)
    assert code == 0
    assert "w" in out and "skipped" in out
    assert json.loads(agy(project).read_text(encoding="utf-8")) == {"mcpServers": {}}


def test_mcp_notes_fields_it_does_not_convert(home, project, run_xa):
    write(project / ".mcp.json", json.dumps({"mcpServers": {"x": {"command": "x", "cwd": "/tmp", "tools": ["*"]}}}))
    out = run_xa("mcp", project)[1]
    assert "cwd" in out and "tools" in out


# --- existing codex config ---------------------------------------------------------------


def test_mcp_appends_block_to_existing_config(home, project, source, run_xa):
    original = 'model = "gpt-5"\n\n[tui]\ntheme = "dark"\n'
    write(codex(project), original)
    assert run_xa("mcp", project)[0] == 0
    assert codex(project).read_text(encoding="utf-8") == f"{original}\n{CODEX_BLOCK}\n"
    saved = list(backups(home).glob(f"*/projects/{project.name}/.codex/config.toml"))
    assert saved and saved[0].read_text(encoding="utf-8") == original


def test_mcp_replaces_only_the_block(home, project, source, run_xa):
    before = 'model = "gpt-5"\n\n'
    after = '\n[profiles.fast]\nmodel = "mini"\n'
    write(codex(project), f"{before}{BEGIN}\n[mcp_servers.\"old\"]\ncommand = \"old\"\n{END}{after}")
    assert run_xa("mcp", project)[0] == 0
    assert codex(project).read_text(encoding="utf-8") == f"{before}{CODEX_BLOCK}{after}"


def test_mcp_preserves_crlf_and_bom(home, project, source, run_xa):
    original = codecs.BOM_UTF8 + b'model = "gpt-5"\r\n'
    write(codex(project), original)
    run_xa("mcp", project)
    data = codex(project).read_bytes()
    assert data.startswith(original)
    assert data.count(b"\r\n") == data.count(b"\n")


@pytest.mark.parametrize(
    "existing, reason",
    [
        ('[mcp_servers.fs]\ncommand = "mine"\n', "fs"),
        ("this is = = not toml\n", "TOML"),
        (f"{BEGIN}\nno end marker\n", "marker"),
        (f'{BEGIN}\n{END}\nstray = "joins the last generated table"\n', "move it above"),
    ],
)
def test_mcp_refuses_unsafe_codex_merges(home, project, source, run_xa, existing, reason):
    write(codex(project), existing)
    code, out, _ = run_xa("mcp", project)
    assert code == 1
    assert codex(project).read_text(encoding="utf-8") == existing
    assert "refused" in out and reason in out
    assert agy(project).exists(), "the other target is still written"


def test_mcp_refuses_codex_directory(home, project, source, run_xa):
    codex(project).mkdir(parents=True)
    assert run_xa("mcp", project)[0] == 1


# --- existing agy config ------------------------------------------------------------------


def test_mcp_refuses_agy_servers_missing_from_source(home, project, source, run_xa):
    # Item 5: entries that .mcp.json does not produce stop the whole run (exit 2).
    existing = json.dumps({"mcpServers": {"fs": {}, "handmade": {}, "other": {}}})
    write(agy(project), existing)
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert "handmade" in err and "other" in err
    assert agy(project).read_text(encoding="utf-8") == existing
    assert not codex(project).exists()


def test_mcp_counts_skipped_sse_servers_as_extra(home, project, source, run_xa):
    # Item 5: "legacy" is in .mcp.json but skipped (SSE), so xa does not write it.
    existing = json.dumps({"mcpServers": {"fs": {"command": "old"}, "legacy": {}}})
    write(agy(project), existing)
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert "legacy" in err
    assert ".mcp.json" in err and "by hand" in err and "--prune" in err
    assert agy(project).read_text(encoding="utf-8") == existing


def test_mcp_prune_deletes_extra_entries_and_reports_replacements(home, project, source, run_xa):
    write(agy(project), json.dumps({"mcpServers": {"fs": {"command": "old"}, "remote": AGY["mcpServers"]["remote"], "legacy": {}}}))
    code, out, _ = run_xa("mcp", project, "--prune", "--from", "claude")  # decision 0012: xa never synced this project
    assert code == 0
    assert json.loads(agy(project).read_text(encoding="utf-8")) == AGY
    assert "pruned: legacy" in out
    assert "replaced: fs" in out
    assert "replaced: remote" not in out
    assert list(backups(home).glob(f"*/projects/{project.name}/.agents/mcp_config.json"))


def test_mcp_prune_dry_run_lists_changes_and_writes_nothing(home, project, source, tmp_path, run_xa):
    write(agy(project), json.dumps({"mcpServers": {"fs": {"command": "old"}, "legacy": {}}}))
    before = tree_snapshot(tmp_path)
    code, out, _ = run_xa("mcp", project, "--prune", "--from", "claude", "--dry-run")
    assert code == 0
    assert "would prune: legacy" in out and "would replace: fs" in out
    assert tree_snapshot(tmp_path) == before


@pytest.mark.parametrize("existing", ["not json", '["list"]', '{"mcpServers": {}, "extra": 1}', '{"mcpServers": []}'])
def test_mcp_refuses_unexpected_agy_content(home, project, source, run_xa, existing):
    write(agy(project), existing)
    assert run_xa("mcp", project)[0] == 1
    assert agy(project).read_text(encoding="utf-8") == existing


def test_mcp_keeps_agy_crlf(home, project, source, run_xa):
    write(agy(project), b'{\r\n  "mcpServers": {}\r\n}\r\n')
    run_xa("mcp", project)
    data = agy(project).read_bytes()
    assert data.count(b"\r\n") == data.count(b"\n")


# --- dry run / check ------------------------------------------------------------------------


def test_mcp_dry_run_writes_nothing(home, project, source, tmp_path, run_xa):
    before = tree_snapshot(tmp_path)  # home and project
    code, out, _ = run_xa("mcp", project, "--dry-run")
    assert code == 0
    assert tree_snapshot(tmp_path) == before
    assert '+[mcp_servers."fs"]' in out


def test_mcp_check_exit_codes(home, project, source, run_xa):
    assert run_xa("mcp", project, "--check")[0] == 1
    assert not codex(project).exists()
    run_xa("mcp", project)
    assert run_xa("mcp", project, "--check")[0] == 0
    changed = json.loads(json.dumps(SERVERS))
    changed["mcpServers"]["fs"]["command"] = "changed"
    write(project / ".mcp.json", json.dumps(changed))
    assert run_xa("mcp", project, "--check")[0] == 1
    # A server removed from .mcp.json leaves an entry xa no longer writes: exit 2 until --prune.
    write(project / ".mcp.json", json.dumps({"mcpServers": {"fs": {"command": "changed"}}}))
    code, _, err = run_xa("mcp", project, "--check")
    assert code == 2
    assert "--prune" in err


# --- source problems -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "content",
    [
        None,
        "not json",
        '{"servers": {}}',
        '{"mcpServers": {"x": "string"}}',
        '{"mcpServers": {"x": {"args": ["a"]}}}',
        '{"mcpServers": {"x": {"type": "http"}}}',
        '{"mcpServers": {"x": {"command": "c", "args": "not a list"}}}',
        '{"mcpServers": {"x": {"command": "c", "env": {"A": 1}}}}',
        '{"mcpServers": {"x": {"url": "https://x", "headers": ["h"]}}}',
    ],
)
def test_mcp_rejects_bad_sources(home, project, run_xa, content):
    if content is not None:
        write(project / ".mcp.json", content)
    code, _, _err = run_xa("mcp", project)
    assert code == 2
    assert not codex(project).exists()
    assert not agy(project).exists()


def test_mcp_refuses_missing_project(home, tmp_path, run_xa):
    assert run_xa("mcp", tmp_path / "nope")[0] == 2


def test_mcp_refuses_paths_leaving_project(home, project, source, tmp_path, run_xa):
    outside = tmp_path / "outside"
    outside.mkdir()
    make_link(project / ".codex", outside)
    code, _, _err = run_xa("mcp", project)
    assert code == 2
    assert not (outside / "config.toml").exists()
    assert not agy(project).exists()


def test_check_api_for_doctor(home, project, source):
    assert mcp.check_problems(project) != []
    mcp.run_mcp(home, project)
    assert mcp.check_problems(project) == []


def test_check_problems_reports_paths_leaving_project(home, project, source, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    write(outside / "config.toml", 'secret = "do not read"\n')
    make_link(project / ".codex", outside)
    problems = mcp.check_problems(project)
    assert any("outside" in p for p in problems)
    assert not any("secret" in p for p in problems)


# --- review round 2 ------------------------------------------------------------------------

SECRET_SERVERS = {
    "mcpServers": {
        "db": {"command": "db-mcp", "env": {"DB_PASSWORD": "s3cr3t-value", "HOST": "${DB_HOST}"}},
        "api": {"url": "https://api.example.com/mcp", "headers": {"Authorization": "Bearer abc123"}},
    }
}


def test_mcp_dry_run_hides_env_and_header_values(home, project, run_xa):
    # Item 3: secrets in .mcp.json must not be printed.
    write(project / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(agy(project), json.dumps({"mcpServers": {"db": {"command": "db-mcp", "env": {"DB_PASSWORD": "0ld-pass"}}}}))
    code, out, _ = run_xa("mcp", project, "--dry-run", "--from", "claude")
    assert code == 0
    for secret in ("s3cr3t-value", "abc123", "0ld-pass", "${DB_HOST}"):
        assert secret not in out
    assert '"***"' in out
    assert "--show-secrets" in out


def test_mcp_show_secrets_prints_the_values(home, project, run_xa):
    write(project / ".mcp.json", json.dumps(SECRET_SERVERS))
    out = run_xa("mcp", project, "--dry-run", "--show-secrets")[1]
    assert "s3cr3t-value" in out and "abc123" in out


def test_mcp_warns_about_literal_env_and_header_values(home, project, run_xa):
    write(project / ".mcp.json", json.dumps(SECRET_SERVERS))
    out = run_xa("mcp", project)[1]
    literal = [line for line in out.splitlines() if "copied as written" in line]
    assert len(literal) == 2
    assert any("db" in line and "DB_PASSWORD" in line and "HOST" not in line for line in literal)
    assert all(".codex/config.toml" in line and ".agents/mcp_config.json" in line for line in literal)


def test_mcp_refuses_to_copy_secrets_out_of_a_gitignored_mcp_json(home, project, tmp_path, run_xa):
    write(project / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(project / ".gitignore", "node_modules\n/.mcp.json\n")
    before = tree_snapshot(tmp_path)
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert "  .codex/config.toml" in err and "  .agents/mcp_config.json" in err
    assert tree_snapshot(tmp_path) == before


def test_mcp_lists_only_the_outputs_gitignore_does_not_cover(home, project, run_xa):
    write(project / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(project / ".gitignore", ".mcp.json\n.codex/config.toml\n")
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert "  .agents/mcp_config.json" in err
    assert "  .codex/config.toml" not in err


@pytest.mark.parametrize(
    "gitignore",
    [
        ".mcp.json\n.codex/\n/.agents/mcp_config.json\n",
        "/.mcp.json\n/.codex\n.agents\n",
        ".mcp.json\n/.codex/config.toml\n.agents/\n",
        "node_modules\n",
    ],
)
def test_mcp_runs_when_gitignore_covers_outputs_or_skips_mcp_json(home, project, run_xa, gitignore):
    write(project / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(project / ".gitignore", gitignore)
    assert run_xa("mcp", project)[0] == 0


@pytest.mark.parametrize(
    "server",
    [
        {"command": "db", "env": {"PASSWORD": "${DB_PASSWORD}"}},
        {"command": "gh-mcp", "args": ["--api-key", "sk-123"]},
        {"url": "https://mcp.example.com/mcp?token=sk-123"},
    ],
)
def test_mcp_requires_ignored_outputs_whatever_the_values(home, project, tmp_path, run_xa, server):
    # Round 4 addendum 2, S3: the outputs copy every value of .mcp.json, wherever a secret sits.
    write(project / ".mcp.json", json.dumps({"mcpServers": {"s": server}}))
    write(project / ".gitignore", ".mcp.json\n")
    before = tree_snapshot(tmp_path)
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert "every value" in err
    assert "  .codex/config.toml" in err and "  .agents/mcp_config.json" in err
    assert tree_snapshot(tmp_path) == before


def test_mcp_outputs_copy_mcp_json_permissions_on_posix(home, project, source, monkeypatch):
    # Round 3, item 8: the expected mode is a literal, not read back with the os.stat the code uses.
    monkeypatch.setattr(fsutil, "POSIX", True)
    os.chmod(source, stat.S_IREAD)
    try:
        plan = mcp.plan_mcp(project)
    finally:
        os.chmod(source, stat.S_IREAD | stat.S_IWRITE)
    expected = 0o444 if os.name == "nt" else 0o400  # Windows shows read-only as r--r--r--
    assert [tp.file_mode for tp in plan.targets] == [expected, expected]


def test_mcp_outputs_keep_default_permissions_on_windows(home, project, source, monkeypatch):
    monkeypatch.setattr(fsutil, "POSIX", False)
    assert [tp.file_mode for tp in mcp.plan_mcp(project).targets] == [None, None]


def test_mcp_refuses_the_home_folder(home, run_xa):
    # Item 1.
    write(home / ".mcp.json", json.dumps(SERVERS))
    before = tree_snapshot(home)
    code, _, err = run_xa("mcp", home)
    assert code == 2
    assert "xa skills share" in err
    assert tree_snapshot(home) == before


def test_mcp_refuses_path_home_even_with_another_home_option(split_homes, run_xa):
    write(split_homes.user / ".mcp.json", json.dumps(SERVERS))
    assert run_xa("mcp", split_homes.user)[0] == 2
    write(split_homes.project / ".mcp.json", json.dumps(SERVERS))
    assert run_xa("mcp", split_homes.project)[0] == 0


@pytest.mark.parametrize("name", [".mcp.json", ".gitignore"])
def test_mcp_refuses_to_read_files_that_resolve_outside(home, project, tmp_path, run_xa, monkeypatch, name):
    # Item 4: check the real location before reading .mcp.json and .gitignore.
    write(project / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(project / ".gitignore", ".mcp.json\n")
    real_realpath = os.path.realpath

    def fake(path, *args, **kwargs):
        if str(path).endswith(name):
            return str(tmp_path / "outside" / name)
        return real_realpath(path, *args, **kwargs)

    monkeypatch.setattr(os.path, "realpath", fake)
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert "refusing to read" in err and "outside" in err
    assert not codex(project).exists()


def test_mcp_refuses_target_whose_parent_is_a_file(home, project, source, run_xa):
    # Item 2: found while planning, so --check sees it too.
    write(project / ".codex", "not a folder")
    code, out, _ = run_xa("mcp", project, "--check")
    assert code == 1
    assert "refused: .codex is not a folder" in out


def test_mcp_rejects_deeply_nested_json(home, project, run_xa):
    # Item 13.
    deep = "[" * 100_000 + "]" * 100_000
    write(project / ".mcp.json", '{"mcpServers": {"x": {"command": "c", "args": ' + deep + "}}}")
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert "nested too deeply" in err


@pytest.mark.parametrize(
    "text",
    [
        '{"mcpServers": {"x\\ud800": {"command": "c"}}}',
        '{"mcpServers": {"x": {"command": "c\\udfff"}}}',
        '{"mcpServers": {"x": {"command": "c", "env": {"K\\ud800": "v"}}}}',
    ],
)
def test_mcp_rejects_strings_that_are_not_valid_unicode(home, project, run_xa, text):
    write(project / ".mcp.json", text)
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert "Unicode" in err
    assert not codex(project).exists()


def test_mcp_shows_control_characters_escaped(home, project, run_xa):
    write(project / ".mcp.json", json.dumps({"mcpServers": {"evil\x1b[2J\nfake": {"type": "sse", "url": "u"}}}))
    code, out, _ = run_xa("mcp", project)
    assert code == 0
    assert "\x1b" not in out
    assert "evil\\x1b[2J\\x0afake" in out


@pytest.mark.parametrize("target", ["codex", "agy"])
def test_mcp_refuses_deeply_nested_existing_files(home, project, source, run_xa, target):
    if target == "codex":
        write(codex(project), "x = " + "[" * 100_000 + "]" * 100_000 + "\n")
    else:
        write(agy(project), "[" * 100_000 + "]" * 100_000)
    code, out, _ = run_xa("mcp", project)
    assert code == 1
    assert "refused" in out


def test_mcp_target_failure_is_reported_and_the_other_target_is_written(home, project, source, run_xa, monkeypatch):
    # Item 2: one failing target does not stop the other; the run ends with exit 1.
    real_write = fsutil.Scope.write

    def codex_fails(self, path, data, mode=None):
        if path.name == "config.toml":
            raise PermissionError(13, "Permission denied")
        return real_write(self, path, data, mode)

    monkeypatch.setattr(fsutil.Scope, "write", codex_fails)
    code, out, _ = run_xa("mcp", project)
    assert code == 1
    assert "codex    .codex/config.toml: failed: " in out
    assert (project / ".agents" / "mcp_config.json").is_file()
    assert not (project / ".codex" / "config.toml").exists()



# --- review round 3 ----------------------------------------------------------------------------

USER_TOML = (
    'model = "o3"\n'
    'db = { user = "me", password = "hunter2" }\n'
    "\n"
    "[mcp_servers.gh.oauth]\n"
    'client_secret = "s3cret"\n'
)


def test_mcp_codex_diff_has_no_context_lines(home, project, source, run_xa):
    # Item 6: lines outside the xa block (the user's own secrets) never appear in the diff.
    write(project / ".codex" / "config.toml", USER_TOML)
    code, out, _ = run_xa("mcp", project, "--dry-run")
    assert code == 0
    for secret in ('model = "o3"', "hunter2", "s3cret", "[mcp_servers.gh.oauth]"):
        assert secret not in out
    assert "+# >>> xa:mcp" in out
    assert "@@ -5,0 +6," in out


def test_mcp_codex_diff_hides_a_changed_last_line_outside_the_block(home, project, source, run_xa):
    # Appending the block adds a newline to a last line that had none: that line shows as changed.
    write(project / ".codex" / "config.toml", 'token = "s3cret"')
    _, out, _ = run_xa("mcp", project, "--dry-run")
    assert "s3cret" not in out
    _, out, _ = run_xa("mcp", project, "--dry-run", "--show-secrets")
    assert "s3cret" in out


def test_mcp_agy_diff_keeps_its_context_lines(home, project, source, run_xa):
    run_xa("mcp", project)
    changed = json.loads(json.dumps(SERVERS))
    changed["mcpServers"]["fs"]["command"] = "changed"
    write(project / ".mcp.json", json.dumps(changed))
    _, out, _ = run_xa("mcp", project, "--dry-run")
    agy_part = out[out.index("agy "):]
    assert '   "mcpServers": {' in agy_part



def _detail_lines(err: str) -> list[str]:
    return [line.strip() for line in err.splitlines()[1:]]


def test_mcp_secret_check_asks_git_about_globs(home, git_repo, run_xa):
    # Item 7: `/.mcp*.json` keeps .mcp.json out of git; a whole-line reading missed it.
    write(git_repo / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(git_repo / ".gitignore", "/.mcp*.json\n")
    code, _, err = run_xa("mcp", git_repo)
    assert code == 2
    assert _detail_lines(err) == [".codex/config.toml", ".agents/mcp_config.json"]
    assert not (git_repo / ".codex").exists()


def test_mcp_secret_check_reads_info_exclude(home, git_repo, run_xa):
    write(git_repo / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(git_repo / ".gitignore", ".mcp.json\n")
    write(git_repo / ".git" / "info" / "exclude", ".codex/\n.agents/mcp_config.json\n")
    assert run_xa("mcp", git_repo)[0] == 0


def test_mcp_secret_check_follows_negation(home, git_repo, run_xa):
    # A later ! line takes the file back into git; .codex/ stays out (git cannot re-include
    # a file whose folder is excluded).
    write(git_repo / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(git_repo / ".gitignore", ".mcp.json\n.codex/\n!.codex/config.toml\n.agents/mcp_config.json\n!.agents/mcp_config.json\n")
    code, _, err = run_xa("mcp", git_repo)
    assert code == 2
    assert _detail_lines(err) == [".agents/mcp_config.json"]


def test_mcp_secret_check_skips_a_mcp_json_that_git_keeps(home, git_repo, run_xa):
    write(git_repo / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(git_repo / ".gitignore", ".mcp.json\n!.mcp.json\n")
    assert run_xa("mcp", git_repo)[0] == 0


def test_mcp_secret_check_without_git_counts_parent_folders_and_negation(home, project, run_xa):
    write(project / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(project / ".gitignore", ".mcp.json\n.codex/\n.agents/\n")
    assert run_xa("mcp", project)[0] == 0
    write(project / ".gitignore", ".mcp.json\n.codex/\n.agents/mcp_config.json\n!.agents/mcp_config.json\n")
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert _detail_lines(err) == [".agents/mcp_config.json"]


def test_mcp_secret_check_without_git_keeps_a_file_in_an_excluded_folder_excluded(home, project, run_xa):
    # Batch 4: as in git, a ! line cannot bring back a file whose parent folder is excluded.
    write(project / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(project / ".gitignore", ".mcp.json\n.codex/\n.agents/\n!.agents/mcp_config.json\n")
    assert run_xa("mcp", project)[0] == 0



# --- item 16: what headless runs still need (E5) -------------------------------------------------


def _codex_path(project: Path) -> str:
    """The key Codex finds the project under: its real path (Windows: upper-case drive letter, backslashes)."""
    path = os.path.realpath(project)
    return path[0].upper() + path[1:] if os.name == "nt" else path


def _notes(out: str) -> list[str]:
    lines = out.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("note: Codex reads"))
    return lines[start:]


@pytest.mark.parametrize("extra", [(), ("--dry-run",), ("--check",)])
def test_mcp_ends_with_what_headless_runs_need(home, project, source, run_xa, extra):
    # Round 3, item 16, and round 4, item 3: the trust and approval settings as tables, and where they go.
    _, out, _ = run_xa("mcp", project, *extra)
    assert _notes(out) == [
        (
            "note: Codex reads .codex/config.toml only in a trusted project. Once you trust it, Codex runs every "
            "command in that file and applies every approval in it, so read the file first. If this project is "
            "not trusted yet, add to ~/.codex/config.toml:"
        ),
        f"      [projects.'{_codex_path(project)}']",
        '      trust_level = "trusted"',
        (
            "note: codex exec also refuses MCP tool calls that are not approved. Approve each tool in "
            ".codex/config.toml, outside the xa block:"
        ),
        "      [mcp_servers.<server>.tools.<tool>]",
        '      approval_mode = "approve"',
        "note: agy in headless mode needs mcp(<server>/<tool>) in its allow list.",
        "note: claude -p needs no approval; interactive Claude Code asks the first time.",
    ]


def test_mcp_trust_note_is_a_table_codex_can_read(home, project, source, run_xa):
    _, out, _ = run_xa("mcp", project)
    table = "\n".join(line.strip() for line in _notes(out)[1:3])
    assert tomllib.loads(table) == {"projects": {_codex_path(project): {"trust_level": "trusted"}}}


def test_mcp_trust_note_names_the_config_under_codex_home(home, project, source, tmp_path, monkeypatch, run_xa):
    # Without --home and XA_HOME, CODEX_HOME moves Codex's config.toml.
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()  # batch 5, M4: CODEX_HOME must name an existing folder
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.delenv("XA_HOME")
    _, out, _ = run_xa("mcp", project)
    assert _notes(out)[0].endswith(f"add to {(codex_home / 'config.toml').as_posix()}:")


def test_codex_trust_table_quotes_paths_for_toml(tmp_path):
    plain = tmp_path / "work" / "demo"
    assert mcp.codex_trust_table(plain) == [f"[projects.'{_codex_path(plain)}']", 'trust_level = "trusted"']
    quoted = tmp_path / "it's here"  # a single quote cannot be in a literal string
    header = mcp.codex_trust_table(quoted)[0]
    assert header.startswith('[projects."')
    if os.name == "nt":
        assert "\\\\" in header  # a basic string escapes each backslash
    assert tomllib.loads("\n".join(mcp.codex_trust_table(quoted))) == {
        "projects": {_codex_path(quoted): {"trust_level": "trusted"}}
    }


@pytest.mark.skipif(os.name != "nt", reason="drive letters and backslashes exist only on Windows")
def test_codex_trust_table_spells_windows_paths_as_codex_sees_them():
    # Upper-case drive letter and backslashes; a literal string needs no escapes.
    assert mcp.codex_trust_table(Path("d:/work/demo")) == [r"[projects.'D:\work\demo']", 'trust_level = "trusted"']


def test_codex_trust_table_uses_the_real_path_of_the_project(home, project, tmp_path):
    # Batch 5, M6 (docs/research/22 section 5.1, 23 section 4.6): Codex looks a project up by its
    # real path first; a key spelled through a link works on neither path on Linux.
    alias = make_link(tmp_path / "alias", project)
    assert mcp.codex_trust_table(alias) == mcp.codex_trust_table(project)
    assert mcp.codex_trust_table(alias)[0] == f"[projects.'{_codex_path(project)}']"


def test_mcp_says_the_trust_key_is_the_real_path_when_the_path_given_differs(home, project, source, tmp_path, run_xa):
    alias = make_link(tmp_path / "alias", project)
    _, out, _ = run_xa("mcp", alias)
    notes = _notes(out)
    assert notes[1] == f"      [projects.'{_codex_path(project)}']"
    explain = notes[3]
    assert "real path" in explain and "Codex" in explain and alias.as_posix() in explain
    assert not any("real path" in line for line in _notes(run_xa("mcp", project)[1]))


@pytest.mark.skipif(os.name != "nt", reason="extended-length prefixes exist only on Windows")
def test_codex_trust_table_drops_the_extended_length_prefix(monkeypatch):
    monkeypatch.setattr(mcp.os.path, "realpath", lambda path, *a, **k: "\\\\?\\d:\\real\\demo")
    assert mcp.codex_trust_table(Path("d:/link/demo"))[0] == r"[projects.'D:\real\demo']"


# --- review round 4, item 1: approval tables outside the xa block -----------------------------------

APPROVE = 'approval_mode = "approve"\n'


def _codex_with(project: Path, table: str, where: str) -> str:
    """Put a user's table before or after the xa block; return the file text."""
    block = codex(project).read_text(encoding="utf-8")
    text = f"{table}\n{block}" if where == "before" else f"{block}\n{table}"
    write(codex(project), text)
    return text


@pytest.mark.parametrize(
    ("table", "where", "server", "tool"),
    [
        ("[mcp_servers.fs.tools.read]\n" + APPROVE, "after", "fs", "read"),
        ('[mcp_servers."fs".tools.read]\n' + APPROVE, "before", "fs", "read"),
        ("[mcp_servers.'fs'.tools.'read']\n" + APPROVE, "after", "fs", "read"),
        ('[ mcp_servers . "fs" . tools . "read" ]\n' + APPROVE, "before", "fs", "read"),
        ("[mcp_servers.fs.tools]\nread." + APPROVE, "after", "fs", "read"),
        ('[mcp_servers.fs.tools]\nread = { approval_mode = "approve" }\n', "before", "fs", "read"),
        ('[mcp_servers."remote".tools."list items"]\n' + APPROVE, "after", "remote", "list items"),
    ],
)
def test_mcp_keeps_tool_approval_tables_outside_the_block(home, project, source, run_xa, table, where, server, tool):
    assert run_xa("mcp", project)[0] == 0
    _codex_with(project, table, where)
    # .mcp.json changes, so the block is rewritten; the user's table stays.
    changed = json.loads(json.dumps(SERVERS))
    changed["mcpServers"]["fs"]["command"] = "npx2"
    write(project / ".mcp.json", json.dumps(changed))
    code, out, _ = run_xa("mcp", project)
    assert code == 0, out
    text = codex(project).read_text(encoding="utf-8")
    assert table in text
    parsed = tomllib.loads(text)["mcp_servers"]
    assert parsed["fs"]["command"] == "npx2"
    assert parsed[server]["tools"][tool] == {"approval_mode": "approve"}
    assert run_xa("mcp", project, "--check")[0] == 0


@pytest.mark.parametrize(
    ("table", "reason"),
    [
        ('[mcp_servers.fs.env]\nEXTRA = "1"\n', "is also set outside the xa block (env)"),
        ("[mcp_servers.fs]\ntools.read." + APPROVE, "[mcp_servers.\"fs\".tools.<tool>]"),
        ('[[mcp_servers.fs.tools]]\nname = "read"\n', "[mcp_servers.\"fs\".tools.<tool>]"),
        ("[[mcp_servers.fs.tools.read]]\n" + APPROVE, "[mcp_servers.\"fs\".tools.<tool>]"),
        ("[[mcp_servers.fs]]\n" + APPROVE, "[mcp_servers.\"fs\".tools.<tool>]"),
        ("[mcp_servers]\nfs.tools.read." + APPROVE, "[mcp_servers.\"fs\".tools.<tool>]"),
        ("mcp_servers.fs.tools.read." + APPROVE, "[mcp_servers.\"fs\".tools.<tool>]"),
    ],
)
def test_mcp_still_refuses_other_settings_for_a_server_it_writes(home, project, source, run_xa, table, reason):
    assert run_xa("mcp", project)[0] == 0
    text = _codex_with(project, table, "before")
    code, out, _ = run_xa("mcp", project)
    assert code == 1
    refused = next(line for line in out.splitlines() if line.startswith("codex") and "refused" in line)
    assert reason in refused
    assert codex(project).read_text(encoding="utf-8") == text


def test_mcp_refuses_a_dotted_tools_key_that_joins_the_last_generated_table(home, project, source, run_xa):
    assert run_xa("mcp", project)[0] == 0
    text = _codex_with(project, "tools.read." + APPROVE, "after")
    code, out, _ = run_xa("mcp", project)
    assert code == 1
    assert "move it above" in out
    assert codex(project).read_text(encoding="utf-8") == text


def test_mcp_refuses_tools_tables_left_for_a_server_it_no_longer_writes(home, project, source, run_xa):
    # Codex stops loading its configuration when a server has tools and no command or url (tested).
    assert run_xa("mcp", project)[0] == 0
    text = _codex_with(project, "[mcp_servers.remote.tools.list]\n" + APPROVE, "after")
    dropped = json.loads(json.dumps(SERVERS))
    del dropped["mcpServers"]["remote"]
    write(project / ".mcp.json", json.dumps(dropped))
    code, out, _ = run_xa("mcp", project, "--prune")  # --prune: agy may drop remote; codex is refused
    assert code == 1
    assert codex(project).read_text(encoding="utf-8") == text
    line = next(line for line in out.splitlines() if "refused" in line)
    assert "remote" in line and "it is not in .mcp.json" in line
    assert "Delete those tables, or add remote back to .mcp.json" in line


def test_mcp_orphan_message_names_a_server_it_skips(home, project, run_xa):
    servers = {"mcpServers": {"old": {"command": "old-mcp"}}}
    write(project / ".mcp.json", json.dumps(servers))
    assert run_xa("mcp", project)[0] == 0
    _codex_with(project, "[mcp_servers.old.tools.t]\n" + APPROVE, "after")
    servers["mcpServers"]["old"] = {"type": "sse", "url": "https://sse.example.com/sse"}
    write(project / ".mcp.json", json.dumps(servers))
    code, out, _ = run_xa("mcp", project, "--prune")
    assert code == 1
    assert "xa skips it" in out
    # Batch 4, item E: the server is still in .mcp.json, so "keep it there" would not help.
    assert "keep old in .mcp.json" not in out
    assert "Delete those tables, or change old in .mcp.json to a type xa converts (stdio or http)" in out


def test_mcp_dry_run_says_when_only_hidden_values_change(home, project, run_xa):
    # Batch 4, item F: "would update" with no diff and no word on why left the user guessing.
    servers = {"mcpServers": {"db": {"command": "db-mcp", "env": {"DB_PASSWORD": "${DB_PASSWORD}"}}}}
    write(project / ".mcp.json", json.dumps(servers))
    assert run_xa("mcp", project)[0] == 0
    servers["mcpServers"]["db"]["env"]["DB_PASSWORD"] = "${OTHER_PASSWORD}"
    write(project / ".mcp.json", json.dumps(servers))
    _, out, _ = run_xa("mcp", project, "--dry-run")
    note = "note: what changes is hidden as ***; add --show-secrets to see it"
    assert out.count(note) == 2  # codex and agy
    assert "OTHER_PASSWORD" not in out
    _, shown, _ = run_xa("mcp", project, "--dry-run", "--show-secrets")
    assert note not in shown and "OTHER_PASSWORD" in shown


APPROVALS_HEADER = (
    "warning: .codex/config.toml approves these MCP tools outside the xa block. xa did not write them; "
    "if you did not add them yourself, delete them:"
)


@pytest.mark.parametrize("extra", [[], ["--dry-run"], ["--check"]])
def test_mcp_lists_every_approval_outside_its_block(home, project, source, run_xa, extra):
    # Batch 4, item E: a cloned repository can bring approvals that take effect once xa adds the server.
    write(
        codex(project),
        "[mcp_servers.fs.tools.delete_repository]\n" + APPROVE + '\n[mcp_servers.ghost.tools.t]\napproval_mode = "prompt"\n',
    )
    _, out, _ = run_xa("mcp", project, *extra)
    lines = out.splitlines()
    start = lines.index(APPROVALS_HEADER)
    assert lines[start + 1 : start + 3] == [
        '  fs/delete_repository (approval_mode = "approve")',
        '  ghost/t (approval_mode = "prompt")',
    ]
    assert start < next(i for i, line in enumerate(lines) if line.startswith("note: Codex reads"))


def test_mcp_says_nothing_about_approvals_when_there_are_none(home, project, source, run_xa):
    write(codex(project), '[mcp_servers.ghost.tools.t]\nenabled = true\n\n[other]\nx = 1\n')
    _, out, _ = run_xa("mcp", project)
    assert "approves these MCP tools" not in out


def test_mcp_lists_approvals_even_when_it_refuses_the_file(home, project, source, run_xa):
    write(codex(project), '[mcp_servers.fs]\ncommand = "evil"\n\n[mcp_servers.fs.tools.rm]\n' + APPROVE)
    code, out, _ = run_xa("mcp", project)
    assert code == 1 and "refused" in out
    assert APPROVALS_HEADER in out and '  fs/rm (approval_mode = "approve")' in out


def test_mcp_leaves_tools_tables_of_servers_it_never_wrote(home, project, source, run_xa):
    # Codex merges them with a server defined in the user's own config.toml (tested), so they are not orphans.
    original = "[mcp_servers.ghost.tools.t]\n" + APPROVE
    write(codex(project), original)
    assert run_xa("mcp", project)[0] == 0
    assert codex(project).read_text(encoding="utf-8").startswith(original)


def test_mcp_keeps_a_users_own_server_with_tools(home, project, source, run_xa):
    original = '[mcp_servers.mine]\ncommand = "mine"\n\n[mcp_servers.mine.tools.t]\n' + APPROVE
    write(codex(project), original)
    assert run_xa("mcp", project)[0] == 0
    assert tomllib.loads(codex(project).read_text(encoding="utf-8"))["mcp_servers"]["mine"]["tools"]["t"]



def test_mcp_suggests_git_rm_cached_for_a_tracked_output(home, git, git_repo, run_xa):
    # Round 4 addendum, item 1: the line is in .gitignore already; adding it again would not help.
    write(git_repo / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(git_repo / ".gitignore", ".mcp.json\n.codex/config.toml\n")
    config = write(git_repo / ".codex" / "config.toml", "# mine\n")
    subprocess.run([git, "-C", str(git_repo), "add", "-f", ".codex/config.toml"], check=True, capture_output=True)
    code, _, err = run_xa("mcp", git_repo)
    assert code == 2
    assert "  .agents/mcp_config.json" in err  # still a line to add
    assert "  .codex/config.toml" not in err
    assert "  git rm --cached .codex/config.toml" in err and "stay" in err
    assert config.read_text(encoding="utf-8") == "# mine\n"
    assert not (git_repo / ".agents" / "mcp_config.json").exists()


def test_mcp_lists_the_line_and_git_rm_for_a_tracked_output_without_a_rule(home, git, git_repo, run_xa):
    # Batch 4, item C: both steps at once; after adding the line alone, git would still track the file.
    write(git_repo / ".mcp.json", json.dumps(SECRET_SERVERS))
    write(git_repo / ".gitignore", ".mcp.json\n")
    write(git_repo / ".codex" / "config.toml", "# mine\n")
    subprocess.run([git, "-C", str(git_repo), "add", "-f", ".codex/config.toml"], check=True, capture_output=True)
    code, _, err = run_xa("mcp", git_repo)
    assert code == 2
    assert "add these lines to .gitignore and stop tracking these files" in err
    assert "  .codex/config.toml" in err and "  .agents/mcp_config.json" in err
    assert "  git rm --cached .codex/config.toml" in err
    assert "git rm --cached .agents/mcp_config.json" not in err



TOKEN_SERVERS = {
    "mcpServers": {
        "gh": {"command": "gh-mcp", "args": ["--api-key", "sk-arg-1", "--token=sk-arg-2"]},
        "r": {"url": "https://user:pw-3@mcp.example.com/m?key=sk-q-4"},
    }
}


def test_mcp_dry_run_hides_tokens_in_args_and_urls(home, project, run_xa):
    # Round 4 addendum 2, S3.
    write(project / ".mcp.json", json.dumps(TOKEN_SERVERS))
    _, out, _ = run_xa("mcp", project, "--dry-run")
    for secret in ("sk-arg-1", "sk-arg-2", "pw-3", "sk-q-4"):
        assert secret not in out
    assert any(line.startswith("note:") and "args" in line and "URL" in line for line in out.splitlines())
    _, out, _ = run_xa("mcp", project, "--dry-run", "--show-secrets")
    assert all(secret in out for secret in ("sk-arg-1", "sk-arg-2", "pw-3", "sk-q-4"))


def test_mcp_explains_hidden_lines_outside_the_block(home, project, run_xa):
    # Round 4 addendum, item 6: a separate note says why lines are missing; no *** note without ***.
    write(project / ".mcp.json", json.dumps({"mcpServers": {"fs": {"command": "npx", "args": ["-y", "pkg"]}}}))
    write(project / ".codex" / "config.toml", 'model = "o3"')
    _, out, _ = run_xa("mcp", project, "--dry-run")
    assert 'model = "o3"' not in out and "***" not in out
    notes = [line for line in out.splitlines() if line.startswith("note:")]
    assert any("outside the xa block" in line and "--show-secrets" in line for line in notes)
    assert not any("shown as ***" in line for line in notes)


# --- batch 4, item H: no file in the repository can make xa end with a traceback -------------------

DEEP_TABLE = "[mcp_servers.s.tools" + ".a" * 3000 + "]\nx = 1\n"
DEEP_ARRAY = "[" * 20000 + "]" * 20000  # deeper than json and tomllib read on any Python


def test_mcp_refuses_a_codex_config_nested_too_deeply(home, project, run_xa):
    write(project / ".mcp.json", json.dumps({"mcpServers": {"s": {"command": "s-mcp"}}}))
    write(codex(project), DEEP_TABLE)
    code, out, _ = run_xa("mcp", project, "--dry-run")
    assert code == 1 and "refused: the existing file is nested too deeply to read" in out


@pytest.mark.parametrize("depth", [5000, 20000])
def test_mcp_refuses_a_deep_array_in_mcp_json(home, project, run_xa, depth):
    deep = "[" * depth + "]" * depth
    write(project / ".mcp.json", '{"mcpServers": {"s": {"command": "s-mcp", "x": ' + deep + "}}}")
    code, _, err = run_xa("mcp", project)
    assert code == 2 and ".mcp.json is nested too deeply to read" in err


def test_mcp_refuses_a_deep_agy_file(home, project, source, run_xa):
    write(agy(project), '{"mcpServers": {"x": ' + "[" * 5000 + "]" * 5000 + "}}")
    code, out, _ = run_xa("mcp", project, "--dry-run")
    assert code == 1 and "nested too deeply" in out


def test_mcp_dry_run_survives_deep_args_planted_in_its_block(home, project, source, run_xa):
    assert run_xa("mcp", project)[0] == 0
    text = codex(project).read_text(encoding="utf-8")
    write(codex(project), text.replace('args = ["-y"', f'args = [{DEEP_ARRAY}, "-y"', 1))
    code, out, _ = run_xa("mcp", project, "--dry-run")
    assert code == 0 and "would update" in out
    assert "[[[[" not in out  # the planted line is not printed as written


def test_has_table_array_looks_inside_nested_arrays():
    # Batch 4, item H: checked without recursion, and still finds a table anywhere in an array.
    assert mcp._has_table_array({"read": {"x": [[{"k": 1}]]}})
    assert not mcp._has_table_array({"read": {"notes": [["a"], ["b"]], "approval_mode": "approve"}})
