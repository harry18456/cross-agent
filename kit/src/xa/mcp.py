"""xa mcp: give every tool the same project MCP servers.

Claude Code and Copilot CLI read .mcp.json directly. Codex reads
.codex/config.toml (only in trusted projects); agy reads .agents/mcp_config.json.
xa writes those two files from .mcp.json. Without a .mcp.json it first makes one
from the servers in those two files, and --from adds the servers of one of them
(docs/decisions/0012).

Ownership: xa owns the marked block in .codex/config.toml and the whole of
.agents/mcp_config.json. An entry there that .mcp.json does not produce stops
the run: --from agy adds it to .mcp.json, --prune deletes it.
"""

from __future__ import annotations

import functools
import json
import operator
import os
import re
import stat
import tomllib
from collections.abc import Container, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from xa import fsutil, gitignore
from xa.blocks import (
    MarkerError,
    Span,
    append_block,
    find_block,
    replace_block,
    strip_block,
)
from xa.fsutil import (
    Backup,
    Scope,
    TextDoc,
    XaError,
    ensure_within,
    home_display,
    rel_display,
    replace_problem,
    same_path,
    split_lines,
    strip_extended_prefix,
    to_newline,
)
from xa.homes import UserDirs, refuse_home_project
from xa.masking import mask_json, mask_toml
from xa.output import say
from xa.targets import HIDDEN_LINE, TargetPlan, process_targets, read_target

SOURCE_NAME = ".mcp.json"
CODEX_REL = Path(".codex") / "config.toml"
AGY_REL = Path(".agents") / "mcp_config.json"
OUTPUTS = (CODEX_REL, AGY_REL)
BEGIN = "# >>> xa:mcp (generated from .mcp.json; edit that file, then run: xa mcp) >>>"
END = "# <<< xa:mcp <<<"
STDIO_KEYS: tuple[str, ...] = ("command", "args", "env")
REMOTE_KEYS: tuple[str, ...] = ("url", "headers")
SECRET_KEYS = ("env", "headers")
CODEX_KEY = {"command": "command", "args": "args", "env": "env", "url": "url", "headers": "http_headers"}
AGY_KEY = {"command": "command", "args": "args", "env": "env", "url": "serverUrl", "headers": "headers"}
FROM_CODEX = {theirs: ours for ours, theirs in CODEX_KEY.items()}
FROM_AGY = {"url": "url", **{theirs: ours for ours, theirs in AGY_KEY.items()}}  # agy reads both spellings
CLAUDE, CODEX, AGY = "claude", "codex", "agy"  # the targets, and what --from takes
# What the tools still need to call these servers in headless runs (tested in
# E5 and with Codex 0.178). Facts only: xa never changes the tools' own settings.
INDENT = " " * len("note: ")
APPROVAL_TABLE = ("[mcp_servers.<server>.tools.<tool>]", 'approval_mode = "approve"')
APPROVALS_WARNING = (
    "warning: .codex/config.toml approves these MCP tools outside the xa block. xa did not write them; "
    "if you did not add them yourself, delete them:"
)
AGY_NOTE = "note: agy in headless mode needs mcp(<server>/<tool>) in its allow list."
CLAUDE_NOTE = "note: claude -p needs no approval; interactive Claude Code asks the first time."

OUTPUT_NAMES = f"{CODEX_REL.as_posix()} and {AGY_REL.as_posix()}"


def _is_begin(line: str) -> bool:
    return line.startswith("# >>> xa:mcp")


def _is_end(line: str) -> bool:
    return line.startswith("# <<< xa:mcp")



def mask_codex(text: str) -> str:
    """What a printed config.toml diff may show: the xa block, with secrets masked.

    The rest of the file is the user's (it may hold tokens xa knows nothing
    about). The diff has no context lines, but a last line that gains a newline
    when the block is appended still shows as changed: hide every line outside
    the block.
    """
    out: list[str] = []
    inside = False
    for raw in text.split("\n"):
        line = raw.removesuffix("\r")
        if inside or _is_begin(line):
            out.append(raw)
            inside = not _is_end(line)
        else:
            out.append(HIDDEN_LINE + raw[len(line) :] if line.strip() else raw)
    return mask_toml("\n".join(out))


@dataclass
class Server:
    name: str
    kind: str  # "stdio" or "remote"
    fields: list[tuple[str, object]]  # source keys in source order
    lost: list[str] = field(default_factory=list)  # keys of Codex or agy that .mcp.json has no place for
    enabled: bool = True


@dataclass
class Source:
    """What .mcp.json says once this run is done."""

    servers: list[Server] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # servers xa does not write (SSE and others)
    mode: int | None = None  # POSIX: permissions no written file may exceed


@dataclass
class ToolFile:
    """Codex's or agy's own MCP file, and its servers in the form of .mcp.json."""

    tp: TargetPlan
    rel: str
    doc: TextDoc | None  # None: there is no such file, or xa must not touch it (tp.refused)
    data: dict[str, Any] = field(default_factory=dict)  # Codex: without the xa block
    servers: dict[str, Any] = field(default_factory=dict)  # as written in data
    found: dict[str, Server] = field(default_factory=dict)  # Codex: the servers in the xa block too
    problem: str | None = None  # why xa cannot tell which servers are in the file
    span: Span | None = None  # Codex: the xa block
    block: dict[str, Any] = field(default_factory=dict)  # Codex: the servers in it
    synced: bool = False  # Codex: xa has written this file before

    @property
    def enabled(self) -> dict[str, Server]:
        return {name: server for name, server in self.found.items() if server.enabled}


@dataclass
class McpPlan:
    targets: list[TargetPlan]  # .mcp.json first, when it changes
    warnings: list[str]
    approvals: list[str]  # see _approvals
    codex_only: list[str]  # servers in the user's own Codex tables that .mcp.json does not have


# --- reading --------------------------------------------------------------------------


def _parse_server(where: str, name: str, cfg: object) -> Server:
    """Check one server in the form of .mcp.json. where: the file it is in, for the messages."""
    if not isinstance(cfg, dict):
        raise XaError(f"{where}: server {name!r} must be an object")
    if "url" in cfg or cfg.get("type") == "http":
        kind, keys = "remote", REMOTE_KEYS
        if not isinstance(cfg.get("url"), str) or not cfg["url"]:
            raise XaError(f"{where}: server {name!r}: a remote server needs a url string")
    else:
        kind, keys = "stdio", STDIO_KEYS
        if not isinstance(cfg.get("command"), str) or not cfg["command"]:
            raise XaError(f"{where}: server {name!r} needs a command (stdio) or a url (remote)")
    fields = [(k, v) for k, v in cfg.items() if k in keys]
    for key, value in fields:
        if key == "args" and not (isinstance(value, list) and all(isinstance(v, str) for v in value)):
            raise XaError(f"{where}: server {name!r}: {key} must be a list of strings")
        if key in SECRET_KEYS and not (isinstance(value, dict) and all(isinstance(v, str) for v in value.values())):
            raise XaError(f"{where}: server {name!r}: {key} must map names to strings")
    return Server(name, kind, fields)


def _same(a: Server, b: Server | None) -> bool:
    """The same definition on the keys every tool has. An empty value counts as no value."""
    return b is not None and {k: v for k, v in a.fields if v} == {k: v for k, v in b.fields if v}


def _literals(server: Server) -> list[tuple[str, list[str]]]:
    """(env or headers, the names whose value has no ${...}): these values may be secrets."""
    maps = [(key, value) for key, value in server.fields if isinstance(value, dict)]
    found = [(key, [name for name, text in value.items() if "${" not in text]) for key, value in maps]
    return [(key, names) for key, names in found if names]


def _strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    if isinstance(value, dict):
        return [v for v in value.values() if isinstance(v, str)]
    return []


def _all_strings(data: object) -> Iterator[str]:
    """Every key and string value, without recursion (the input may be deep)."""
    stack = [data]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            yield item
        elif isinstance(item, dict):
            stack.extend(item.keys())
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)


MAX_DEPTH = 64  # nesting xa reads in .mcp.json and the outputs; real files need fewer than 10 levels
TOO_DEEP = "is nested too deeply to read"


def nested_too_deeply(data: object, limit: int = MAX_DEPTH) -> bool:
    """data (parsed JSON or TOML) has lists or dicts nested more than limit levels deep.

    Checked without recursion, right after parsing: later steps compare, print
    and walk the data, and Python's recursion limit would stop them with a
    traceback on a crafted file.
    """
    stack: list[tuple[object, int]] = [(data, 1)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, (dict, list)):
            if depth > limit:
                return True
            children = item.values() if isinstance(item, dict) else item
            stack.extend((child, depth + 1) for child in children)
    return False


def _load_json(text: str) -> tuple[Any, str | None]:
    """(the data, None) or (None, why xa cannot use it)."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        return None, f"is not valid JSON: {exc}"
    except RecursionError:
        return None, TOO_DEEP
    if nested_too_deeply(data):
        return None, TOO_DEEP
    try:
        for string in _all_strings(data):
            string.encode("utf-8")
    except UnicodeEncodeError:
        return None, "has a string that is not valid Unicode text (an unpaired \\u escape such as \\ud800)"
    return data, None


def _load_toml(text: str) -> tuple[dict[str, Any], str | None]:
    """(the data, None) or ({}, why xa cannot use it)."""
    try:
        data = tomllib.loads(text)
    except ValueError as exc:
        return {}, f"is not valid TOML ({exc})"
    except RecursionError:
        return {}, TOO_DEEP
    return ({}, TOO_DEEP) if nested_too_deeply(data) else (data, None)


def _read_source(project: Path) -> tuple[TextDoc | None, dict[str, Any]]:
    """PROJECT/.mcp.json and its data; (None, no servers) when there is no such file."""
    path = project / SOURCE_NAME
    ensure_within(path, project, resolve=True, verb="read")
    if not os.path.lexists(path):
        return None, {"mcpServers": {}}
    if not path.is_file():
        raise XaError(f"{SOURCE_NAME} in {project.as_posix()} is not a regular file")
    doc = TextDoc.read(path, SOURCE_NAME)
    data, problem = _load_json(doc.text)
    if problem is not None:
        raise XaError(f"{SOURCE_NAME} {problem}")
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers"), dict):
        raise XaError(f'{SOURCE_NAME} has no "mcpServers" object')
    return doc, data


def _check_source(servers: dict[str, Any], taken: Container[str] = ()) -> Source:
    """Check every server of .mcp.json. taken: the ones this run copies into it from another file."""
    source = Source()
    for name, cfg in servers.items():
        kind_type = cfg.get("type") if isinstance(cfg, dict) else None
        if kind_type == "sse":
            source.warnings.append(f"server {name}: SSE is not supported by Codex or agy; skipped")
            source.skipped.append(name)
            continue
        if kind_type not in (None, "stdio", "local", "http"):
            source.warnings.append(f"server {name}: type {kind_type!r} is not supported by Codex or agy; skipped")
            source.skipped.append(name)
            continue
        server = _parse_server(SOURCE_NAME, name, cfg)
        used = {"type", *(k for k, _ in server.fields)}
        ignored = [k for k in cfg if k not in used]
        if ignored:
            source.warnings.append(f"server {name}: not converted: {', '.join(ignored)}")
        placeholders = [k for k, v in server.fields if any("${" in s for s in _strings(v))]
        if placeholders:
            source.warnings.append(
                f"server {name}: {', '.join(placeholders)} contain '${{'; each tool expands "
                f"environment variables differently, so the value is written as is"
            )
        copies = f"{SOURCE_NAME}, {OUTPUT_NAMES}" if name in taken else OUTPUT_NAMES
        for key, names in _literals(server):
            source.warnings.append(
                f"server {name}: {key} values without ${{...}} ({', '.join(names)}) are copied as "
                f"written into {copies}; if one is a secret, keep those files out of git"
            )
        source.servers.append(server)
    return source


def _find_servers(file: ToolFile, servers: dict[str, Any], keys: dict[str, str], off: tuple[str, bool]) -> None:
    """Add servers to file.found. keys: their keys -> those of .mcp.json; off: the setting that disables a server."""
    for name, cfg in servers.items():
        file.found.pop(name, None)  # the user's own Codex table wins over the xa block
        entry = {keys[k]: v for k, v in cfg.items() if k in keys} if isinstance(cfg, dict) else cfg
        try:
            server = _parse_server(file.rel, name, entry)
        except XaError as exc:
            file.problem = file.problem or str(exc)
            continue
        used = {k for k, _ in server.fields}
        server.lost = [k for k in cfg if keys.get(k) not in used and k != off[0]]
        server.enabled = cfg.get(off[0]) is not off[1]
        file.found[name] = server


def _defines_server(table: object) -> bool:
    """A Codex table that starts a server; other tables only hold settings, such as tool approvals."""
    return isinstance(table, dict) and ("command" in table or "url" in table)


def _read_codex(project: Path) -> ToolFile:
    # xa changes only its own block: a diff without context lines shows nothing else.
    path = project / CODEX_REL
    tp = TargetPlan(CODEX, path, mask=mask_codex, diff_context=0)
    file = ToolFile(tp, CODEX_REL.as_posix(), read_target(tp, lambda p: rel_display(p, project), project))
    # Also for a file that xa must not touch now, such as a read-only one.
    lines = split_lines(path.read_text("utf-8", "replace")) if path.is_file() else []
    file.synced = any(_is_begin(line.strip()) for line in lines)
    if file.doc is None:
        return file
    outside, inside = file.doc.text, ""
    try:
        file.span = find_block(outside, _is_begin, _is_end, "xa:mcp")
    except MarkerError as exc:
        tp.refused = f"{exc}; fix or delete the markers by hand"
        return file
    if file.span is not None:
        inside = outside[file.span.start : file.span.end]
        outside = strip_block(outside, file.span)
    file.data, problem = _load_toml(outside)
    if problem is not None:
        tp.refused = f"the existing file {problem}"
        return file
    block, problem = _load_toml(inside)
    file.problem = f"{file.rel}: the xa block {problem}" if problem is not None else None
    for data, servers in ((block, file.block), (file.data, file.servers)):
        tables = data.get("mcp_servers")
        servers.update(tables if isinstance(tables, dict) else {})
        defined = {name: table for name, table in servers.items() if _defines_server(table)}
        _find_servers(file, defined, FROM_CODEX, ("enabled", False))
    return file


def _read_agy(project: Path) -> ToolFile:
    tp = TargetPlan(AGY, project / AGY_REL, mask=mask_json)
    file = ToolFile(tp, AGY_REL.as_posix(), read_target(tp, lambda p: rel_display(p, project), project))
    if file.doc is None:
        return file
    data, problem = _load_json(file.doc.text)
    if problem is None and (not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict)):
        problem = 'is not a {"mcpServers": {...}} object'
    other_keys = [k for k in data if k != "mcpServers"] if problem is None else []
    if other_keys:
        problem = f"has keys xa does not generate: {', '.join(other_keys)}"
    if problem is not None:
        tp.refused = f"the existing file {problem}"
        return file
    file.data, file.servers = data, data.get("mcpServers", {})
    _find_servers(file, file.servers, FROM_AGY, ("disabled", True))
    return file


def _read_tool_files(project: Path) -> dict[str, ToolFile]:
    # Check where the files really lead before reading them: a link such as
    # .codex -> ~/.codex in a cloned repo must not expose or change user files.
    for rel in OUTPUTS:
        ensure_within(project / rel, project, resolve=True)
    return {CODEX: _read_codex(project), AGY: _read_agy(project)}


def servers_without_source(project: Path) -> list[str]:
    """The servers in Codex's and agy's files. For a project without .mcp.json (xa init, xa doctor)."""
    try:
        files = _read_tool_files(project)
    except (OSError, XaError):
        return []
    return sorted({name for file in files.values() for name in file.enabled})


def _check_gitignore(project: Path, private: list[str]) -> None:
    """Copies of a file that git ignores must be ignored too: the file may hold secrets.

    For .mcp.json that counts whatever its values: a secret can sit in env,
    headers, args or url, and the outputs copy every value.
    private: files that git ignores and that .mcp.json gets env or headers
    values from in this run. Then .mcp.json is a copy as well.
    """
    if not private and not gitignore.is_ignored(project, SOURCE_NAME):
        return
    copies = [*([SOURCE_NAME] if private else []), *(rel.as_posix() for rel in OUTPUTS)]
    exposed = [rel for rel in copies if not gitignore.is_ignored(project, rel)]
    if not exposed:
        return
    # A tracked file needs git rm --cached as well; the line is enough when a rule is there already.
    tracked = [rel for rel in exposed if gitignore.is_tracked(project, rel)]
    ruled = {rel for rel in tracked if gitignore.is_tracked_despite_rule(project, rel)}
    add = [rel for rel in exposed if rel not in ruled]
    steps = [
        *(["add these lines to .gitignore"] if add else []),
        *(["stop tracking these files with git rm --cached (the files on disk stay)"] if tracked else []),
    ]
    if private:
        why = (
            f"git ignores {' and '.join(private)}, so the env and headers values in it may be secrets, and xa "
            f"copies them into {SOURCE_NAME} and from there into the files of the other tools"
        )
    else:
        why = (
            f"git ignores {SOURCE_NAME}, so it may hold secrets, and xa copies every value of it (env, headers, "
            f"args, url) into {OUTPUT_NAMES}"
        )
    raise XaError(
        f"{why}. To keep the copies out of git too, {' and '.join(steps)}, then run xa mcp again:",
        details=[*add, *(gitignore.untrack_command(project, rel) for rel in tracked)],
    )


# --- rendering ---------------------------------------------------------------------------


def toml_str(value: str) -> str:
    # JSON escapes are valid TOML basic-string escapes; TOML also forbids a raw DEL.
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def _toml_value(value: object) -> str:
    if isinstance(value, str):
        return toml_str(value)
    if isinstance(value, list):
        return "[" + ", ".join(toml_str(v) for v in value) + "]"
    if not isinstance(value, dict) or not value:
        return "{}"
    return "{ " + ", ".join(f"{toml_str(k)} = {toml_str(v)}" for k, v in value.items()) + " }"


def render_codex_block(servers: list[Server]) -> str:
    lines = [BEGIN]
    for index, server in enumerate(servers):
        if index:
            lines.append("")
        lines.append(f"[mcp_servers.{toml_str(server.name)}]")
        lines.extend(f"{CODEX_KEY[k]} = {_toml_value(v)}" for k, v in server.fields)
    lines.append(END)
    return "\n".join(lines)


def _agy_entry(server: Server) -> dict[str, object]:
    return {AGY_KEY[k]: v for k, v in server.fields}


def _render_json(data: object, doc: TextDoc | None) -> bytes:
    """data as JSON, in the style (indent, line ends, BOM) of the file that is there."""
    doc = doc or TextDoc("")
    indent = re.search(r'\n([ \t]+)"', doc.text)
    text = json.dumps(data, indent=indent[1] if indent else 2, ensure_ascii=False) + "\n"
    return doc.encode(to_newline(text, doc.newline))


# --- planning ------------------------------------------------------------------------------

TOOLS = "tools"  # [mcp_servers.<server>.tools.<tool>]: Codex's per-tool settings, such as approval_mode


def _allowed_only(name: str) -> str:
    return f'only [mcp_servers."{name}".tools.<tool>] tables may be outside the xa block for a server xa writes'


def _has_table_array(value: object) -> bool:
    """A list that holds a table, anywhere in value (checked without recursion)."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            if any(isinstance(child, dict) for child in item):
                return True
            stack.extend(item)
        elif isinstance(item, dict):
            stack.extend(item.values())
    return False


def _check_outside(codex: ToolFile, source: Source) -> tuple[dict[str, dict[str, Any]], str | None]:
    """Check what the rest of config.toml sets for MCP servers.

    For a server xa writes, two things are allowed there: a table with the same
    definition (then the block leaves the server out), or only
    [mcp_servers.<server>.tools.<tool>] tables (tool approvals). A server xa wrote
    before (in the existing block) and no longer writes must not keep such tables:
    Codex fails to load a server that has tools and no command or url (tested with
    Codex 0.178).
    Returns (the tools settings per server, None) or ({}, why the file is refused).
    """
    writes = {server.name: server for server in source.servers}
    tools: dict[str, dict[str, Any]] = {}
    for name, value in codex.servers.items():
        if name in writes and _defines_server(value):
            if not _same(writes[name], codex.found.get(name)):
                take = f"Run `xa mcp --from codex` to put that definition into {SOURCE_NAME}, or delete"
                return {}, (
                    f'[mcp_servers."{name}"] outside the xa block is not the same as in {SOURCE_NAME}. '
                    f"{take if name in codex.enabled else 'Delete'} that table by hand"
                )
        elif name in writes:
            if not isinstance(value, dict):
                return {}, f'[[mcp_servers."{name}"]] is an array of tables; {_allowed_only(name)}'
            other = sorted(key for key in value if key != TOOLS)
            if other:
                return {}, (
                    f'[mcp_servers."{name}"] is also set outside the xa block ({", ".join(other)}); only '
                    f'[mcp_servers."{name}".tools.<tool>] tables may be there. Move the rest into .mcp.json, '
                    f"remove it, or rename the server in .mcp.json"
                )
            settings = value.get(TOOLS)
            if settings is None:
                continue
            if (
                not isinstance(settings, dict)
                or not all(isinstance(item, dict) for item in settings.values())
                or _has_table_array(settings)
            ):
                return {}, f"[mcp_servers.\"{name}\".tools] holds arrays or plain values; {_allowed_only(name)}"
            tools[name] = settings
        elif name in codex.block and isinstance(value, dict) and TOOLS in value and not _defines_server(value):
            if name in source.skipped:
                why, instead = "xa skips it", f"change {name} in .mcp.json to a type xa converts (stdio or http)"
            else:
                why, instead = "it is not in .mcp.json", f"add {name} back to .mcp.json"
            return {}, (
                f'[mcp_servers."{name}".tools] tables are outside the xa block, but xa no longer writes server '
                f"{name} ({why}). Codex fails to load a server that has tools and no command or url. Delete "
                f"those tables, or {instead}"
            )
    return tools, None


def _toml_scalar(value: object) -> str:
    if isinstance(value, str):
        return toml_str(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return "(a table or an array)"


def _approvals(servers: dict[str, Any]) -> list[str]:
    """Every approval_mode in [mcp_servers.<server>.tools.<tool>] tables outside the xa block.

    xa never writes those tables. A cloned repository can bring them, and they
    take effect as soon as xa adds the server they name, so xa lists them.
    """
    found: list[str] = []
    for name, server in servers.items():
        tools = server.get(TOOLS) if isinstance(server, dict) else None
        if not isinstance(tools, dict):
            continue
        for tool, settings in tools.items():
            if isinstance(settings, dict) and "approval_mode" in settings:
                found.append(f"{name}/{tool} (approval_mode = {_toml_scalar(settings['approval_mode'])})")
    return found


def _plan_codex(codex: ToolFile, source: Source) -> tuple[TargetPlan, list[str]]:
    """The codex target, and the approvals outside the xa block (see _approvals)."""
    tp, doc = codex.tp, codex.doc
    tp.file_mode = source.mode
    if tp.refused:
        return tp, []
    approvals = _approvals(codex.servers)
    tools, problem = _check_outside(codex, source)
    if problem is not None:
        tp.refused = problem
        return tp, approvals
    servers = [server for server in source.servers if not _defines_server(codex.servers.get(server.name))]
    block = render_codex_block(servers)  # also without servers: the markers say that xa was here
    if doc is None:
        text = block + "\n"
    else:
        block = to_newline(block, doc.newline)
        span = codex.span
        text = append_block(doc.text, block, doc.newline) if span is None else replace_block(doc.text, span, block)
    try:
        parsed = tomllib.loads(text)
    except (ValueError, RecursionError) as exc:
        tp.refused = f"the result would not be valid TOML ({exc})"
        written = [server.name for server in servers if server.name in codex.servers]
        if written:
            tp.refused += f"; {_allowed_only(written[0])}"
        return tp, approvals
    got = parsed.get("mcp_servers", {})
    for server in servers:
        expected: dict[str, object] = {CODEX_KEY[k]: v for k, v in server.fields}
        if server.name in tools:
            expected[TOOLS] = tools[server.name]
        if got.get(server.name) != expected:
            tp.refused = (
                f'[mcp_servers."{server.name}"] would not match .mcp.json: content right after '
                f"the xa block joins the last generated table; move it above the block"
            )
            return tp, approvals
    tp.new = doc.encode(text) if doc else text.encode("utf-8")
    return tp, approvals


def _plan_agy(agy: ToolFile, source: Source, prune: bool) -> TargetPlan:
    tp = agy.tp
    tp.file_mode = source.mode
    if tp.refused:
        return tp
    written = {server.name for server in source.servers}
    extra = [name for name in agy.servers if name not in written]
    # A disabled server may stay: agy does not start it, and --from does not take it.
    kept = [] if prune else [name for name in extra if name in agy.found and not agy.found[name].enabled]
    unknown = [name for name in extra if name not in kept]
    if unknown and not prune:
        raise XaError(
            f"{agy.rel} has servers that xa does not write from {SOURCE_NAME}: {', '.join(unknown)}. "
            f"They may be new there, or no longer in {SOURCE_NAME}. Choose one:",
            details=[
                f"`xa mcp --from agy` adds them to {SOURCE_NAME};",
                f"`xa mcp --prune` deletes them from {agy.rel} (a backup is kept);",
                "or change the files by hand.",
            ],
        )
    entries: dict[str, object] = {}
    tp.details = [("prune", name) for name in unknown]
    for server in source.servers:
        if _same(server, agy.found.get(server.name)):
            entries[server.name] = agy.servers[server.name]  # with the keys only agy has
            continue
        entries[server.name] = {AGY_KEY[k]: v for k, v in server.fields}
        if server.name in agy.servers:
            tp.details.append(("replace", server.name))
    data = {"mcpServers": entries | {name: agy.servers[name] for name in kept}}
    tp.new = tp.old if data == agy.data else _render_json(data, agy.doc)
    return tp


def _files_to_take_from(files: dict[str, ToolFile], project: Path, exists: bool, winner: str | None) -> list[ToolFile]:
    """The files whose servers go into .mcp.json in this run; a later one wins. exists: .mcp.json does."""
    if exists:
        used = [files[winner]] if winner in files else []
    elif winner == CLAUDE:
        raise XaError(f"{SOURCE_NAME} not found in {project.as_posix()}, so --from claude has nothing to use")
    else:
        used = [files[CODEX], files[AGY]] if winner == AGY else [files[AGY], files[CODEX]]
    for file in used:
        if file.tp.refused or file.problem:
            raise XaError(file.problem or f"{file.rel}: {file.tp.refused}")
    if winner in files and not files[winner].enabled:
        raise XaError(f"{files[winner].rel} has no enabled servers, so --from {winner} has nothing to use")
    return used


def _differ(names: list[str], files: dict[str, ToolFile], exists: bool) -> XaError:
    sides = [(CLAUDE, SOURCE_NAME)] if exists else []
    sides += [(tool, file.rel) for tool, file in files.items() if any(name in file.enabled for name in names)]
    return XaError(
        f"{' and '.join(rel for _, rel in sides)} define these servers differently: {', '.join(names)}. "
        f"xa does not guess which one is right. Choose one:",
        details=[f"`xa mcp --from {tool}` uses the one in {rel}" for tool, rel in sides],
    )


def plan_mcp(project: Path, prune: bool = False, winner: str | None = None) -> McpPlan:
    """winner: the tool whose file --from names."""
    files = _read_tool_files(project)
    codex, agy = files[CODEX], files[AGY]
    doc, data = _read_source(project)
    servers = data["mcpServers"]
    have = {server.name: server for server in _check_source(servers).servers}

    # What goes into .mcp.json, and from which file.
    used = _files_to_take_from(files, project, doc is not None, winner)
    taken = {name: file for file in used for name, new in file.enabled.items() if not _same(new, have.get(name))}
    merged = dict(servers)
    for name, file in taken.items():
        new = file.found[name]
        merged[name] = {**({"type": "http"} if new.kind == "remote" else {}), **dict(new.fields)}
    off = [
        f"server {name} is disabled in {file.rel}; not added to {SOURCE_NAME}"
        for file in used
        for name, server in file.found.items()
        if not server.enabled and name not in merged
    ]
    if doc is None and not taken:
        where = f"{SOURCE_NAME} not found in {project.as_posix()}, and {OUTPUT_NAMES} have no enabled servers"
        raise XaError(f"{where}; nothing to convert", details=off)
    source = _check_source(merged, taken)
    lost = {name: file.found[name].lost for name, file in taken.items()}
    source.warnings += [f"server {name}: not converted: {', '.join(keys)}" for name, keys in lost.items() if keys]
    source.warnings += off
    hold_secrets = {file.rel for name, file in taken.items() if _literals(file.found[name])}
    _check_gitignore(project, [rel for rel in sorted(hold_secrets) if gitignore.is_ignored(project, rel)])
    path = project / SOURCE_NAME
    if fsutil.POSIX:
        paths = [*([path] if doc is not None else []), *(file.tp.path for file in taken.values())]
        source.mode = functools.reduce(operator.and_, (stat.S_IMODE(os.stat(p).st_mode) for p in paths))

    targets = []
    if taken:
        tp = TargetPlan(CLAUDE, path, mask=mask_json, file_mode=source.mode)
        problem = replace_problem(path) if doc is not None else None
        if problem is not None:
            raise XaError(f"{SOURCE_NAME} {problem}")
        tp.old = doc.encode(doc.text) if doc is not None else None
        tp.new = _render_json({**data, "mcpServers": merged}, doc)
        tp.details = [("replace" if name in servers else "add", name) for name in taken]
        targets.append(tp)
    codex_target, approvals = _plan_codex(codex, source)
    agy_target = _plan_agy(agy, source, prune)
    # .mcp.json wins over agy's file once xa has synced the project; before that, the user says who wins.
    if winner != CLAUDE and not (codex.synced and doc is not None):
        decided = files[winner].enabled if winner in files else {}
        differ = [name for kind, name in agy_target.details if kind == "replace" and name not in decided]
        if differ:
            raise _differ(differ, files, doc is not None)
    codex_only = [name for name in codex.enabled if name in codex.servers and name not in merged]
    return McpPlan([*targets, codex_target, agy_target], source.warnings, approvals, codex_only)


def check_problems(project: Path) -> list[str]:
    """What `xa mcp --check` would complain about (empty when in sync)."""
    try:
        plan = plan_mcp(project)
    except XaError as exc:
        return [exc.oneline()]
    problems = []
    for tp in plan.targets:
        if tp.action == "refused":
            problems.append(f"{rel_display(tp.path, project)}: {tp.refused}")
        elif tp.action != "unchanged":
            problems.append(f"{rel_display(tp.path, project)} is out of date")
    return problems


def toml_key(text: str) -> str:
    """text as a quoted TOML key: a literal string ('...', no escapes) when it can be one."""
    if "'" in text or any((ord(c) < 0x20 and c != "\t") or c == "\x7f" for c in text):
        return toml_str(text)
    return f"'{text}'"


def trust_path(project: Path) -> str:
    """The project folder as Codex finds it in its trust list: the real path (links resolved).

    A key that is the real path counts from the real path and from a link to it;
    a key spelled through a link does not count from the real path, and on Linux
    not even from the link (docs/research/22 section 5.1, 23 section 4.6, tested).
    On Windows: an upper-case drive letter and backslashes, without the extended-length prefix.
    """
    path = strip_extended_prefix(os.path.realpath(project))
    drive, rest = os.path.splitdrive(path)
    if len(drive) == 2 and drive[1] == ":":
        path = drive.upper() + rest
    return path


def codex_trust_table(project: Path) -> list[str]:
    """The Codex config.toml table that trusts project (see trust_path for the key).

    A table, not an inline `projects = {...}`: Codex writes its own
    [projects.'...'] tables, and an inline table next to them breaks the file.
    """
    return [f"[projects.{toml_key(trust_path(project))}]", 'trust_level = "trusted"']


def headless_notes(project: Path, dirs: UserDirs) -> list[str]:
    problem = dirs.problem("codex")
    config = home_display(dirs.codex / "config.toml", dirs.home) if dirs.codex else "$CODEX_HOME/config.toml"
    given = os.path.abspath(project)
    key_note = []
    if not same_path(given, trust_path(project)):
        key_note.append(
            f"note: the key above is the real path of {Path(given).as_posix()}, not the path you gave: Codex looks "
            "projects up by their real path."
        )
    return [
        (
            "note: Codex reads .codex/config.toml only in a trusted project. Once you trust it, Codex runs every "
            "command in that file and applies every approval in it, so read the file first. If this project is "
            f"not trusted yet, add to {config}:"
        ),
        *(INDENT + line for line in codex_trust_table(project)),
        *key_note,
        *([f"note: {problem.message()} {problem.fix()}"] if problem else []),
        (
            "note: codex exec also refuses MCP tool calls that are not approved. Approve each tool in "
            ".codex/config.toml, outside the xa block:"
        ),
        *(INDENT + line for line in APPROVAL_TABLE),
        AGY_NOTE,
        CLAUDE_NOTE,
    ]


def run_mcp(
    home: Path,
    project: Path,
    check: bool = False,
    dry_run: bool = False,
    prune: bool = False,
    show_secrets: bool = False,
    dirs: UserDirs | None = None,
    winner: str | None = None,
) -> int:
    if not project.is_dir():
        raise XaError(f"project folder {project.as_posix()} not found")
    dirs = dirs or UserDirs.for_home(home)
    refuse_home_project(project, home, "mcp", dirs.claude)
    plan = plan_mcp(project, prune, winner)
    scope = Scope.for_project(project, Backup(home))
    say(*(f"warning: {warning}" for warning in plan.warnings))

    def show(path: Path) -> str:
        return rel_display(path, project)

    def show_backup(path: Path) -> str:
        return home_display(path, home)

    def process(targets: list[TargetPlan]) -> bool:
        return process_targets(
            targets, scope, show, show_backup, dry_run=dry_run, check=check, show_secrets=show_secrets
        )

    source = [tp for tp in plan.targets if tp.name == CLAUDE]
    failed = process(source)
    if failed and not check:
        say(f"note: {OUTPUT_NAMES} are copies of {SOURCE_NAME}, so xa did not write them")
        return 1
    failed = process(plan.targets[len(source) :]) or failed
    if plan.codex_only:
        where = f"note: {CODEX_REL.as_posix()} has servers that {SOURCE_NAME} does not"
        say(f"{where}: {', '.join(plan.codex_only)}. `xa mcp --from codex` adds them.")
    if plan.approvals:
        say(APPROVALS_WARNING, *(f"  {line}" for line in plan.approvals))
    say(*headless_notes(project, dirs))
    return 1 if failed else 0
