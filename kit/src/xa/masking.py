"""Hide values that may be secrets when xa prints MCP config diffs.

Hidden: every env and headers value; in a URL (url, serverUrl, and any args
value with ://), the user name, password, every query and fragment value and
path parts that look like tokens; and in args, the value after a secret flag
(see secret_flag) or after -H and --header, and the value of NAME=VALUE.
This is best effort; keeping the files out of git is the real protection.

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
_SECRET_WORDS = re.compile(
    r"key|token|secret|password|passwd|passphrase|auth|bearer|cred|cookie|session|conn", re.IGNORECASE
)
_SECRET_PARTS = frozenset({"pat", "pwd", "dsn", "jwt", "pass"})  # whole parts only: --path stays
_HEADER_FLAGS = frozenset({"-H", "--header"})
_TOKEN_PART = re.compile(r"[A-Za-z0-9_-]{20,}")
_ENV_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def secret_flag(name: str) -> bool:
    """A flag name (without its dashes) that may come with a secret.

    It has key, token, secret, password, passwd, passphrase, auth, bearer,
    cred, cookie, session or conn in it, or a part (split at characters other
    than letters and digits) that is pat, pwd, dsn, jwt or pass. Any case.
    """
    if _SECRET_WORDS.search(name):
        return True
    return any(part.lower() in _SECRET_PARTS for part in re.split(r"[^A-Za-z0-9]+", name))


def _token_like(part: str) -> bool:
    """20 or more letters, digits, _ and -, with at least one letter and one digit."""
    return bool(_TOKEN_PART.fullmatch(part)) and any(c.isalpha() for c in part) and any(c.isdigit() for c in part)


def _mask_pairs(text: str) -> str:
    items = (item.partition("=") for item in text.split("&"))
    return "&".join(f"{name}={HIDDEN}" if eq else HIDDEN for name, eq, _value in items)


def mask_url(url: str) -> str:
    """url with its user name, password, query and fragment values, and token-like path parts hidden."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return HIDDEN
    netloc = parts.netloc
    if "@" in netloc:
        userinfo, _, host = netloc.rpartition("@")
        netloc = f"{HIDDEN}:{HIDDEN}@{host}" if ":" in userinfo else f"{HIDDEN}@{host}"
    path = "/".join(HIDDEN if _token_like(part) else part for part in parts.path.split("/"))
    query = _mask_pairs(parts.query) if parts.query else parts.query
    fragment = _mask_pairs(parts.fragment) if parts.fragment else parts.fragment
    if (netloc, path, query, fragment) == (parts.netloc, parts.path, parts.query, parts.fragment):
        return url
    return urlunsplit((parts.scheme, netloc, path, query, fragment))


def _mask_arg(value: object, after_flag: bool) -> tuple[object, bool]:
    """(value to show, whether the next value follows a secret flag)."""
    if after_flag:
        return HIDDEN, False
    if not isinstance(value, str):
        return value, False
    if value.startswith("-"):
        if value in _HEADER_FLAGS or value.lower() == "--header":
            return value, True
        name, eq, rest = value.lstrip("-").partition("=")
        if secret_flag(name) or (eq and name.lower() == "header"):
            return (value[: value.index("=") + 1] + HIDDEN, False) if eq else (value, True)
        if eq and "://" in rest:
            return value[: value.index("=") + 1] + mask_url(rest), False
        return value, False
    if _ENV_ASSIGN.match(value):  # NAME=VALUE, as in docker run -e NAME=VALUE
        return value[: value.index("=") + 1] + HIDDEN, False
    if "://" in value:
        return mask_url(value), False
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
        return _toml_value_or_raise(name, value)
    except (ValueError, RecursionError):
        return MASK  # not what xa writes (or nested too deeply to read): hide it all


def _toml_value_or_raise(name: str, value: str) -> str | None:
    data = json.loads(value.strip())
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
