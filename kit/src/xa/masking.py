"""Hide values that may be secrets when xa prints MCP config diffs.

Hidden: every env and headers value; the user name, password and every query
value of a URL (url, serverUrl); and in args, the value after a flag whose
name has key, token, secret, password, auth or bearer in it. This is best
effort; keeping the files out of git is the real protection.

Both maskers keep the line structure, so a diff of masked texts lines up with
the real one. They over-mask rather than under-mask, and never fail on
malformed input (the text is only displayed).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

MASK = '"***"'
HIDDEN = "***"
SECRET_KEYS = frozenset({"env", "headers", "http_headers"})
URL_KEYS = frozenset({"url", "serverUrl"})
_SECRET_FLAG = re.compile(r"key|token|secret|password|auth|bearer", re.IGNORECASE)


def mask_url(url: str) -> str:
    """url with its user name, password and every query value hidden."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return HIDDEN
    netloc = parts.netloc
    if "@" in netloc:
        userinfo, _, host = netloc.rpartition("@")
        netloc = f"{HIDDEN}:{HIDDEN}@{host}" if ":" in userinfo else f"{HIDDEN}@{host}"
    query = parts.query
    if query:
        items = (item.partition("=") for item in query.split("&"))
        query = "&".join(f"{name}={HIDDEN}" if eq else HIDDEN for name, eq, _value in items)
    if (netloc, query) == (parts.netloc, parts.query):
        return url
    return urlunsplit((parts.scheme, netloc, parts.path, query, parts.fragment))


def _mask_arg(value: object, after_flag: bool) -> tuple[object, bool]:
    """(value to show, whether the next value follows a secret flag)."""
    if after_flag:
        return HIDDEN, False
    if isinstance(value, str) and value.startswith("-"):
        name, eq, _rest = value.lstrip("-").partition("=")
        if _SECRET_FLAG.search(name):
            return (value[: value.index("=") + 1] + HIDDEN, False) if eq else (value, True)
    return value, False


def mask_args(args: list[object]) -> list[object]:
    """args with the value after each secret flag hidden (--flag value and --flag=value)."""
    out, after_flag = [], False
    for value in args:
        shown, after_flag = _mask_arg(value, after_flag)
        out.append(shown)
    return out

# --- JSON (.agents/mcp_config.json) ------------------------------------------------------


def _string_end(text: str, start: int) -> int:
    """Index just after the JSON string that starts at text[start] == '"'."""
    i = start + 1
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == '"':
            return i + 1
        i += 1
    return len(text)


def _unquote(token: str) -> str:
    try:
        value = json.loads(token)
    except ValueError:
        return token.strip('"')
    return value if isinstance(value, str) else token


@dataclass
class _Frame:
    """One open JSON object or array while scanning."""

    is_obj: bool
    key: str | None = None  # the key of the value being read (objects only)
    want_key: bool = False  # the next string is a key
    after_flag: bool = False  # args arrays: the previous value was a secret flag


def _json_secret(stack: list[_Frame]) -> bool:
    """A value under mcpServers.<name>.<env|headers> (at any depth)."""
    keys = [frame.key if frame.is_obj else "[]" for frame in stack]
    return len(keys) >= 3 and keys[0] == "mcpServers" and keys[2] in SECRET_KEYS


def _json_value(stack: list[_Frame], token: str) -> str:
    """How to show one JSON value token (a string, number or literal)."""
    if _json_secret(stack):
        return MASK
    keys = [frame.key if frame.is_obj else "[]" for frame in stack]
    if len(keys) < 3 or keys[0] != "mcpServers":
        return token
    if len(keys) == 3 and keys[2] in URL_KEYS and token.startswith('"'):
        url = _unquote(token)
        masked_url = mask_url(url)
        return token if masked_url == url else json.dumps(masked_url, ensure_ascii=False)
    if len(keys) == 4 and keys[2:] == ["args", "[]"]:
        arg = _unquote(token) if token.startswith('"') else token
        shown, stack[-1].after_flag = _mask_arg(arg, stack[-1].after_flag)
        return token if shown == arg else json.dumps(shown, ensure_ascii=False)
    return token


def mask_json(text: str) -> str:
    out: list[str] = []
    stack: list[_Frame] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == '"':
            end = _string_end(text, i)
            token = text[i:end]
            frame = stack[-1] if stack else None
            if frame is not None and frame.is_obj and frame.want_key:
                frame.key = _unquote(token)
                out.append(token)
            else:
                out.append(_json_value(stack, token))
            i = end
        elif ch in "{[":
            stack.append(_Frame(is_obj=ch == "{", want_key=ch == "{"))
            out.append(ch)
            i += 1
        elif ch in "}]":
            if stack:
                stack.pop()
            out.append(ch)
            i += 1
        elif ch == ":":
            if stack and stack[-1].is_obj:
                stack[-1].want_key = False
            out.append(ch)
            i += 1
        elif ch == ",":
            if stack and stack[-1].is_obj:
                stack[-1].key, stack[-1].want_key = None, True
            out.append(ch)
            i += 1
        elif ch.isspace():
            out.append(ch)
            i += 1
        else:  # number, true, false, null, or junk
            end = i + 1
            while end < len(text) and text[end] not in ',:{}[]" \t\r\n':
                end += 1
            out.append(_json_value(stack, text[i:end]))
            i = end
    return "".join(out)


# --- TOML (.codex/config.toml) ------------------------------------------------------------

_KEY_PART = r"""(?:"(?:[^"\\]|\\.)*"|'[^']*'|[A-Za-z0-9_-]+)"""
_DOTTED_KEY = rf"{_KEY_PART}(?:\s*\.\s*{_KEY_PART})*"
_HEADER = re.compile(rf"^\s*\[\[?\s*(?P<key>{_DOTTED_KEY})\s*\]\]?\s*(?:#.*)?$")
_ASSIGN = re.compile(rf"^(?P<lead>\s*)(?P<key>{_DOTTED_KEY})(?P<eq>\s*=\s*)(?P<value>.*)$")
_INLINE_VALUE = re.compile(r"""(=\s*)("(?:[^"\\]|\\.)*"|'[^']*'|[^,}\s]+)""")


def _split_key(key: str) -> list[str]:
    parts = []
    for match in re.finditer(_KEY_PART, key):
        token = match.group()
        if token.startswith('"'):
            parts.append(_unquote(token))
        elif token.startswith("'"):
            parts.append(token[1:-1])
        else:
            parts.append(token)
    return parts


def _opens_multiline(value: str) -> str | None:
    """The delimiter when value starts a multi-line string that does not close on this line."""
    for delim in ('"""', "'''"):
        if value.startswith(delim) and delim not in value[3:]:
            return delim
    return None


def _toml_value(name: str, value: str) -> str | None:
    """url or args written the way xa writes them (JSON-compatible TOML), masked; None when unchanged."""
    try:
        data = json.loads(value.strip())
    except ValueError:
        return MASK  # not what xa writes: hide it all
    if name in URL_KEYS and isinstance(data, str):
        shown: object = mask_url(data)
    elif name == "args" and isinstance(data, list):
        shown = mask_args(data)
    else:
        return MASK
    if shown == data:
        return None
    if isinstance(shown, list):
        return "[" + ", ".join(json.dumps(item, ensure_ascii=False) for item in shown) + "]"
    return json.dumps(shown, ensure_ascii=False)


def mask_toml(text: str) -> str:
    out: list[str] = []
    table: list[str] = []
    multiline: tuple[str, bool] | None = None  # (delimiter, secret)
    for raw in text.split("\n"):
        line, cr = (raw[:-1], "\r") if raw.endswith("\r") else (raw, "")
        if multiline is not None:
            open_delim, open_secret = multiline
            closed = open_delim in line
            out.append(("***" + (open_delim if closed else "") + cr) if open_secret else raw)
            if closed:
                multiline = None
            continue
        header = _HEADER.match(line)
        if header:
            table = _split_key(header["key"])
            out.append(raw)
            continue
        assign = _ASSIGN.match(line)
        if not assign:
            out.append(raw)
            continue
        path = table + _split_key(assign["key"])
        value = assign["value"]
        delim = _opens_multiline(value.strip())
        secret = len(path) >= 3 and path[0] == "mcp_servers" and path[2] in SECRET_KEYS
        if delim is not None:
            multiline = (delim, secret)
        if not secret and len(path) == 3 and path[0] == "mcp_servers" and path[2] in {*URL_KEYS, "args"}:
            shown = _toml_value(path[2], value) if delim is None else MASK
            out.append(raw if shown is None else assign["lead"] + assign["key"] + assign["eq"] + shown + cr)
            continue
        if not secret:
            out.append(raw)
            continue
        if len(path) == 3 and value.lstrip().startswith("{"):
            masked = _INLINE_VALUE.sub(lambda m: m.group(1) + MASK, value)
        else:
            masked = MASK
        out.append(assign["lead"] + assign["key"] + assign["eq"] + masked + cr)
    return "\n".join(out)
