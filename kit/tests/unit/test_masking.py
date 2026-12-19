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


# --- batch 4, item F: more ways to pass a secret in args and URLs -----------------------------------


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        ("https://mcp.example.com/m#access_token=abc&x=1", "https://mcp.example.com/m#access_token=***&x=***"),
        ("https://mcp.example.com/m#frag", "https://mcp.example.com/m#***"),
        (
            "https://hooks.example.com/services/T0123ABCD/abcdefghij1234567890XY",
            "https://hooks.example.com/services/T0123ABCD/***",
        ),
        ("https://mcp.example.com/v1/2b7e151628aed2a6abf7158809cf4f3c/mcp", "https://mcp.example.com/v1/***/mcp"),
        ("https://mcp.example.com/u/tok_1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f", "https://mcp.example.com/u/***"),
        ("https://mcp.example.com/server-filesystem-for-everyone/mcp", None),  # no digit
        ("https://mcp.example.com/12345678901234567890123/mcp", None),  # no letter
        ("https://mcp.example.com/abc123def456ghi789j/mcp", None),  # 19 characters
        ("https://mcp.example.com/abc123def456ghi789j.json", None),  # a dot: not a token
    ],
)
def test_mask_url_hides_fragment_values_and_path_parts_that_look_like_tokens(url, shown):
    assert masking.mask_url(url) == (url if shown is None else shown)


@pytest.mark.parametrize(
    ("args", "shown"),
    [
        # docker run -e NAME=VALUE: the value after NAME=
        (
            ["run", "-e", "GITHUB_TOKEN=ghp_x", "-e", "DEBUG=1", "a=b=c", "image"],
            ["run", "-e", "GITHUB_TOKEN=***", "-e", "DEBUG=***", "a=***", "image"],
        ),
        (["not an id=1", "1A=2", "-x=1"], ["not an id=1", "1A=2", "-x=1"]),
        # any value with :// is a URL
        (["--url", "https://u:p@h/m?k=v"], ["--url", "https://***:***@h/m?k=***"]),
        (["https://h/m#token=t"], ["https://h/m#token=***"]),
        (["--endpoint=https://u:p@h/m"], ["--endpoint=https://***:***@h/m"]),
        # headers
        (
            ["-H", "Authorization: Bearer t", "--header", "X-Key: k", "--header=Cookie: c", "--HEADER", "h"],
            ["-H", "***", "--header", "***", "--header=***", "--HEADER", "***"],
        ),
        # more secret flag names
        (
            ["--passwd", "a", "--passphrase", "b", "--client-cred", "c", "--cookie", "d", "--session-id", "e"],
            ["--passwd", "***", "--passphrase", "***", "--client-cred", "***", "--cookie", "***", "--session-id", "***"],
        ),
        (["--conn-str", "f", "--ConnectionString=g"], ["--conn-str", "***", "--ConnectionString=***"]),
        (
            ["--pat", "p", "--db-pwd", "w", "--dsn=d", "--jwt", "j", "--pass", "x", "--gh_PAT", "y"],
            ["--pat", "***", "--db-pwd", "***", "--dsn=***", "--jwt", "***", "--pass", "***", "--gh_PAT", "***"],
        ),
        # ... but not names that only contain those letters
        (
            ["--path", "/tmp", "--pattern", "*.md", "--passive", "x", "--compat", "y", "--jwtish", "z"],
            ["--path", "/tmp", "--pattern", "*.md", "--passive", "x", "--compat", "y", "--jwtish", "z"],
        ),
    ],
)
def test_mask_args_hides_more_kinds_of_secrets(args, shown):
    assert masking.mask_args(args) == shown


def test_secret_note_says_masking_is_best_effort():
    from xa import targets

    assert "best effort" in targets.SECRET_NOTE and "out of git" in targets.SECRET_NOTE
    assert "--show-secrets" in targets.SECRET_NOTE


def test_mask_args_keeps_values_that_are_not_strings():
    assert masking.mask_args(["--port", 8080, None, True]) == ["--port", 8080, None, True]
