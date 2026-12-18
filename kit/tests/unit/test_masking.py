"""Item 3: env and headers values never appear in printed diffs."""

from __future__ import annotations

import json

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
    text = "\n".join(
        [
            'mcp_servers.dotted.env.K = "v2"',
            '[mcp_servers."fs"]',
            'command = "npx"',
            'env = { "TOKEN" = "abc", "N" = "1" }',
            "",
            "[mcp_servers.r]",
            'url = "https://u"',
            'http_headers = { "Authorization" = "Bearer x" }',
            "",
            "[mcp_servers.mine.env]",
            'SECRET = "s3"',
            "OTHER = 'lit'",
            "",
            "[profiles.x]",
            'env = "not a server"',
        ]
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
