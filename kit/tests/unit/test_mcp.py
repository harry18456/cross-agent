from __future__ import annotations

import codecs
import dataclasses
import json
import os
import stat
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
CODEX_BLOCK = "\n".join(
    [
        BEGIN,
        '[mcp_servers."fs"]',
        'command = "npx"',
        'args = ["-y", "@modelcontextprotocol/server-filesystem", "."]',
        'env = { "LOG" = "1" }',
        "",
        '[mcp_servers."remote"]',
        'url = "https://mcp.example.com/mcp"',
        'http_headers = { "Authorization" = "Bearer ${TOKEN}" }',
        END,
    ]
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
    code, out, _ = run_xa("mcp", project)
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
    code, out, _ = run_xa("mcp", project, "--prune")
    assert code == 0
    assert json.loads(agy(project).read_text(encoding="utf-8")) == AGY
    assert "pruned: legacy" in out
    assert "replaced: fs" in out
    assert "replaced: remote" not in out
    assert list(backups(home).glob(f"*/projects/{project.name}/.agents/mcp_config.json"))


def test_mcp_prune_dry_run_lists_changes_and_writes_nothing(home, project, source, tmp_path, run_xa):
    write(agy(project), json.dumps({"mcpServers": {"fs": {"command": "old"}, "legacy": {}}}))
    before = tree_snapshot(tmp_path)
    code, out, _ = run_xa("mcp", project, "--prune", "--dry-run")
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
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert not codex(project).exists()
    assert not agy(project).exists()


def test_mcp_refuses_missing_project(home, tmp_path, run_xa):
    assert run_xa("mcp", tmp_path / "nope")[0] == 2


def test_mcp_refuses_paths_leaving_project(home, project, source, tmp_path, run_xa):
    outside = tmp_path / "outside"
    outside.mkdir()
    make_link(project / ".codex", outside)
    code, _, err = run_xa("mcp", project)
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
    code, out, _ = run_xa("mcp", project, "--dry-run")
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


def test_mcp_with_only_placeholders_needs_no_gitignore_lines(home, project, run_xa):
    servers = {"mcpServers": {"db": {"command": "db", "env": {"PASSWORD": "${DB_PASSWORD}"}}}}
    write(project / ".mcp.json", json.dumps(servers))
    write(project / ".gitignore", ".mcp.json\n")
    assert run_xa("mcp", project)[0] == 0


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


def test_mcp_plan_has_no_unused_project_field():
    assert "project" not in {f.name for f in dataclasses.fields(mcp.McpPlan)}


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
    write(project / ".gitignore", ".mcp.json\n.codex/\n.agents/\n!.agents/mcp_config.json\n")
    code, _, err = run_xa("mcp", project)
    assert code == 2
    assert _detail_lines(err) == [".agents/mcp_config.json"]



# --- item 16: what headless runs still need (E5) -------------------------------------------------


@pytest.mark.parametrize("extra", [(), ("--dry-run",), ("--check",)])
def test_mcp_ends_with_what_headless_runs_need(home, project, source, run_xa, extra):
    _, out, _ = run_xa("mcp", project, *extra)
    lines = out.splitlines()
    tail = lines[-4:]
    assert all(line.startswith("note: ") for line in tail)
    codex_trust, codex_approval, agy_allow, claude = tail
    assert "Codex reads .codex/config.toml only in a trusted project" in codex_trust
    assert mcp.codex_trust_setting(project) in codex_trust
    assert "codex exec" in codex_approval
    assert 'mcp_servers.<server>.tools.<tool>.approval_mode = "approve"' in codex_approval
    assert "agy" in agy_allow and "headless" in agy_allow and "mcp(<server>/<tool>)" in agy_allow
    assert "claude -p" in claude and "interactive" in claude and "first time" in claude
    # Short, and xa does not offer to change any tool's settings.
    assert sum("trust" in line or "approv" in line or "allow list" in line for line in lines) == 4
    assert "`xa" not in "\n".join(tail) and "xa mcp" not in "\n".join(tail)


def test_codex_trust_setting_is_valid_toml_for_the_project(project):
    setting = mcp.codex_trust_setting(project)
    expected = os.path.abspath(project)
    if os.name == "nt":
        expected = expected[0].upper() + expected[1:]
    assert tomllib.loads(setting) == {"projects": {expected: {"trust_level": "trusted"}}}
    assert setting.startswith("projects = { ") and setting.endswith(' = { trust_level = "trusted" } }')


@pytest.mark.skipif(os.name != "nt", reason="drive letters and backslashes exist only on Windows")
def test_codex_trust_setting_spells_windows_paths_as_codex_sees_them():
    # Upper-case drive letter, backslashes (written as \\ inside the TOML string).
    setting = mcp.codex_trust_setting(Path("d:/work/demo"))
    assert setting == r'projects = { "D:\\work\\demo" = { trust_level = "trusted" } }'



def test_mcp_refuses_an_approval_table_for_a_generated_server_outside_the_block(home, project, source, run_xa):
    # Item 16 (README): approval settings for a server xa generates cannot live outside the block.
    run_xa("mcp", project)
    with open(codex(project), "a", encoding="utf-8") as f:
        f.write('\n[mcp_servers."fs".tools."read"]\napproval_mode = "approve"\n')
    before = codex(project).read_bytes()
    code, out, err = run_xa("mcp", project)
    assert code == 1
    assert "already defined outside the xa block" in out + err
    assert codex(project).read_bytes() == before
