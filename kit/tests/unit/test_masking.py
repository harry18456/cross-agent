"""Item 3: env and headers values never appear in printed diffs."""

from __future__ import annotations

import json

import pytest

from xa import masking


def test_mask_json_hides_env_and_header_values_only():
    data = {
        "mcpServers": {
            "fs": {"command": "npx", "args": ["-y", "pkg"], "env": {"TOKEN": "abc", "N": "1"}},
            "r": {"serverUrl": "https://u", "headers": {"Authorization": "Bearer x"}},
        }
    }
    text = json.dumps(data, indent=2)
    masked = masking.mask_json(text)
    assert "abc" not in masked and "Bearer x" not in masked
    assert '"TOKEN": "***"' in masked and '"Authorization": "***"' in masked
    assert '"command": "npx"' in masked and '"pkg"' in masked and '"https://u"' in masked
    assert masked.count("\n") == text.count("\n")


def test_mask_json_handles_any_layout_escapes_and_non_strings():
    text = '{"mcpServers":{"a":{"env":{"K":"q\\"uote","L":1,"M":null},"command":"c"}}}'
    masked = masking.mask_json(text)
    assert 'q\\"uote' not in masked
    assert '"L":"***"' in masked and '"M":"***"' in masked
    assert '"command":"c"' in masked


def test_mask_json_leaves_other_places_alone():
    text = '{"other": {"x": {"env": {"K": "v"}}}, "mcpServers": {"a": {"args": ["env"]}}}'
    assert masking.mask_json(text) == text


def test_mask_json_survives_broken_json():
    masked = masking.mask_json('{"mcpServers": {"a": {"env": {"K": "v')
    assert '"v' not in masked


def test_mask_toml_hides_inline_tables_sub_tables_and_dotted_keys():
    text = (
        'mcp_servers.dotted.env.K = "v2"\n'
        '[mcp_servers."fs"]\n'
        'command = "npx"\n'
        'env = { "TOKEN" = "abc", "N" = "1" }\n'
        "\n"
        "[mcp_servers.r]\n"
        'url = "https://u"\n'
        'http_headers = { "Authorization" = "Bearer x" }\n'
        "\n"
        "[mcp_servers.mine.env]\n"
        'SECRET = "s3"\n'
        "OTHER = 'lit'\n"
        "\n"
        "[profiles.x]\n"
        'env = "not a server"'
    )
    masked = masking.mask_toml(text)
    for secret in ("v2", "abc", '"1"', "Bearer x", "s3", "lit"):
        assert secret not in masked
    assert 'command = "npx"' in masked and 'url = "https://u"' in masked
    assert 'env = "not a server"' in masked
    assert '"TOKEN" = "***"' in masked
    assert masked.count("\n") == text.count("\n")


def test_mask_toml_hides_multiline_values():
    text = '[mcp_servers.a.env]\nK = """line1\nline2"""\n[x]\ny = 1\n'
    masked = masking.mask_toml(text)
    assert "line1" not in masked and "line2" not in masked
    assert "y = 1" in masked


def test_mask_toml_keeps_crlf_and_other_tables():
    text = '[mcp_servers.a]\r\nenv = { "K" = "v" }\r\n[tui]\r\ntheme = "dark"\r\n'
    assert masking.mask_toml(text) == '[mcp_servers.a]\r\nenv = { "K" = "***" }\r\n[tui]\r\ntheme = "dark"\r\n'



# --- review round 4 addendum 2, S3: tokens in args and URLs ---------------------------------------


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        ("https://user:pw@mcp.example.com/m?token=abc&x=1", "https://***:***@mcp.example.com/m?token=***&x=***"),
        ("https://tok@mcp.example.com/m", "https://***@mcp.example.com/m"),
        ("https://mcp.example.com/m?sk-123", "https://mcp.example.com/m?***"),
        ("https://mcp.example.com/mcp", "https://mcp.example.com/mcp"),
        ("${MCP_URL}", "${MCP_URL}"),
    ],
)
def test_mask_url_hides_credentials_and_every_query_value(url, shown):
    assert masking.mask_url(url) == shown


@pytest.mark.parametrize(
    ("args", "shown"),
    [
        (["--api-key", "sk-1", "-y", "pkg"], ["--api-key", "***", "-y", "pkg"]),
        (["--token=abc", "--x=1"], ["--token=***", "--x=1"]),
        (["--API_KEY", "a", "--Client-Secret", "b", "--password=", "--auth", "c"], ["--API_KEY", "***", "--Client-Secret", "***", "--password=***", "--auth", "***"]),
        (["--bearer", "t", "--authorization=Bearer t"], ["--bearer", "***", "--authorization=***"]),
        (["--accessToken", "t", "last-key"], ["--accessToken", "***", "last-key"]),
        (["--verbose", "--keyfile"], ["--verbose", "--keyfile"]),
        (["--port", "8080"], ["--port", "8080"]),
    ],
)
def test_mask_args_hides_values_after_secret_flags(args, shown):
    assert masking.mask_args(args) == shown


def test_mask_toml_hides_tokens_in_url_and_args():
    text = (
        '[mcp_servers."gh"]\n'
        'command = "gh-mcp"\n'
        'args = ["--api-key", "sk-1", "--token=t-2", "-v"]\n'
        "\n"
        '[mcp_servers."r"]\n'
        'url = "https://u:p@h/m?key=k-3"\n'
    )
    masked = masking.mask_toml(text)
    for secret in ("sk-1", "t-2", "k-3", "u:p@"):
        assert secret not in masked
    assert 'args = ["--api-key", "***", "--token=***", "-v"]' in masked
    assert 'url = "https://***:***@h/m?key=***"' in masked
    assert len(masked.splitlines()) == len(text.splitlines())


def test_mask_json_hides_tokens_in_server_url_and_args():
    data = {
        "mcpServers": {
            "gh": {"command": "gh-mcp", "args": ["--api-key", "sk-1", "--token=t-2", "-v", 3]},
            "r": {"serverUrl": "https://u:p@h/m?key=k-3"},
        }
    }
    masked = masking.mask_json(json.dumps(data, indent=2))
    for secret in ("sk-1", "t-2", "k-3", "u:p@"):
        assert secret not in masked
    assert json.loads(masked)["mcpServers"]["gh"]["args"] == ["--api-key", "***", "--token=***", "-v", 3]


def test_mask_toml_hides_url_and_args_it_cannot_read():
    text = "[mcp_servers.r]\nurl = 'https://u:p@h/m?key=k'\nargs = 3\n"
    masked = masking.mask_toml(text)
    assert "url = \"***\"" in masked and "args = \"***\"" in masked
