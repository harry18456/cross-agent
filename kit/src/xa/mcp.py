"""xa mcp: turn the project's .mcp.json into Codex and agy MCP settings.

Claude Code and Copilot CLI read .mcp.json directly. Codex reads
.codex/config.toml (only in trusted projects); agy reads .agents/mcp_config.json.

Ownership: xa owns the marked block in .codex/config.toml and the whole of
.agents/mcp_config.json. Every entry there comes from .mcp.json; an entry that
.mcp.json does not produce stops the run unless --prune is given.
"""

from __future__ import annotations

import json
import os
import stat
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from xa import fsutil, gitignore
from xa.blocks import MarkerError, append_block, find_block, replace_block, strip_block
from xa.fsutil import (
    Backup,
    Scope,
    TextDoc,
    XaError,
    ensure_within,
    home_display,
    rel_display,
    same_path,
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


@dataclass
class Source:
    servers: list[Server]
    warnings: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # servers xa does not write (SSE and others)
    literal: bool = False  # some env or headers value has no ${...}
    mode: int | None = None  # .mcp.json permissions, copied to the outputs on POSIX


@dataclass
class McpPlan:
    targets: list[TargetPlan]
    warnings: list[str]
    approvals: list[str] = field(default_factory=list)  # see _approvals


# --- source ----------------------------------------------------------------------------


def _check_str_list(name: str, key: str, value: object) -> None:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise XaError(f"{SOURCE_NAME}: server {name!r}: {key} must be a list of strings")


def _check_str_map(name: str, key: str, value: object) -> None:
    if not isinstance(value, dict) or not all(isinstance(v, str) for v in value.values()):
        raise XaError(f"{SOURCE_NAME}: server {name!r}: {key} must map names to strings")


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


def _parse_source(path: Path) -> dict[str, Any]:
    too_deep = f"{SOURCE_NAME} is nested too deeply to read"
    try:
        data = json.loads(TextDoc.read(path, SOURCE_NAME).text)
    except json.JSONDecodeError as exc:
        raise XaError(f"{SOURCE_NAME} is not valid JSON: {exc}") from exc
    except RecursionError as exc:
        raise XaError(too_deep) from exc
    if nested_too_deeply(data):
        raise XaError(too_deep)
    for text in _all_strings(data):
        try:
            text.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise XaError(
                f"{SOURCE_NAME} has a string that is not valid Unicode text (an unpaired \\u escape such as "
                f"\\ud800); fix it in {SOURCE_NAME}"
            ) from exc
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        raise XaError(f'{SOURCE_NAME} has no "mcpServers" object')
    return servers


def load_source(project: Path) -> Source:
    """Read and check PROJECT/.mcp.json."""
    path = project / SOURCE_NAME
    ensure_within(path, project, resolve=True, verb="read")
    if not path.is_file():
        raise XaError(f"{SOURCE_NAME} not found in {project.as_posix()}; nothing to convert")
    servers = _parse_source(path)
    source = Source(servers=[], mode=stat.S_IMODE(os.stat(path).st_mode) if fsutil.POSIX else None)
    for name, cfg in servers.items():
        if not isinstance(cfg, dict):
            raise XaError(f"{SOURCE_NAME}: server {name!r} must be an object")
        kind_type = cfg.get("type")
        if kind_type == "sse":
            source.warnings.append(f"server {name}: SSE is not supported by Codex or agy; skipped")
            source.skipped.append(name)
            continue
        if kind_type not in (None, "stdio", "local", "http"):
            source.warnings.append(f"server {name}: type {kind_type!r} is not supported by Codex or agy; skipped")
            source.skipped.append(name)
            continue
        if "url" in cfg or kind_type == "http":
            kind, keys = "remote", REMOTE_KEYS
            if not isinstance(cfg.get("url"), str) or not cfg["url"]:
                raise XaError(f"{SOURCE_NAME}: server {name!r}: a remote server needs a url string")
            if "headers" in cfg:
                _check_str_map(name, "headers", cfg["headers"])
        else:
            kind, keys = "stdio", STDIO_KEYS
            if not isinstance(cfg.get("command"), str) or not cfg["command"]:
                raise XaError(f"{SOURCE_NAME}: server {name!r} needs a command (stdio) or a url (remote)")
            if "args" in cfg:
                _check_str_list(name, "args", cfg["args"])
            if "env" in cfg:
                _check_str_map(name, "env", cfg["env"])
        fields = [(k, v) for k, v in cfg.items() if k in keys]
        ignored = [k for k in cfg if k not in keys and k != "type"]
        if ignored:
            source.warnings.append(f"server {name}: not converted: {', '.join(ignored)}")
        placeholders = [k for k, v in fields if any("${" in s for s in _strings(v))]
        if placeholders:
            source.warnings.append(
                f"server {name}: {', '.join(placeholders)} contain '${{'; each tool expands "
                f"environment variables differently, so the value is written as is"
            )
        for key, value in fields:
            if key in SECRET_KEYS and isinstance(value, dict):
                literal = [k for k, v in value.items() if "${" not in v]
                if literal:
                    source.literal = True
                    source.warnings.append(
                        f"server {name}: {key} values without ${{...}} ({', '.join(literal)}) are copied as "
                        f"written into {OUTPUT_NAMES}; if one is a secret, keep those files out of git"
                    )
        source.servers.append(Server(name, kind, fields))
    return source


def _check_gitignore(project: Path) -> None:
    """A .mcp.json that git ignores may hold secrets anywhere; its copies must be ignored too.

    Whatever the values: a secret can sit in env, headers, args or url, and the
    outputs copy every value.
    """
    if not gitignore.is_ignored(project, SOURCE_NAME):
        return
    exposed = [rel.as_posix() for rel in OUTPUTS if not gitignore.is_ignored(project, rel.as_posix())]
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
    raise XaError(
        f"git ignores {SOURCE_NAME}, so it may hold secrets, and xa copies every value of it (env, headers, "
        f"args, url) into {OUTPUT_NAMES}. To keep the copies out of git too, {' and '.join(steps)}, "
        f"then run xa mcp again:",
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


def render_agy(servers: list[Server]) -> str:
    data = {"mcpServers": {s.name: _agy_entry(s) for s in servers}}
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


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


def _block_servers(text: str) -> set[str]:
    """The servers in an existing xa block (empty when it cannot be read)."""
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError):
        return set()
    servers = data.get("mcp_servers")
    return set(servers) if isinstance(servers, dict) else set()


def _check_outside(
    outside: dict[str, Any], source: Source, before: set[str]
) -> tuple[dict[str, dict[str, Any]], str | None]:
    """Check what the rest of config.toml sets for MCP servers.

    For a server xa writes, only [mcp_servers.<server>.tools.<tool>] tables are
    allowed there (tool approvals). A server xa wrote before (in the existing
    block) and no longer writes must not keep such tables: Codex fails to load
    a server that has tools and no command or url (tested with Codex 0.178).
    Returns (the tools settings per server, None) or ({}, why the file is refused).
    """
    taken = outside.get("mcp_servers")
    if not isinstance(taken, dict):
        return {}, None
    writes = {server.name for server in source.servers}
    tools: dict[str, dict[str, Any]] = {}
    for name, value in taken.items():
        if name in writes:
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
        elif name in before and isinstance(value, dict) and TOOLS in value and not {"command", "url"} & set(value):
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


def _approvals(outside: dict[str, Any]) -> list[str]:
    """Every approval_mode in [mcp_servers.<server>.tools.<tool>] tables outside the xa block.

    xa never writes those tables. A cloned repository can bring them, and they
    take effect as soon as xa adds the server they name, so xa lists them.
    """
    servers = outside.get("mcp_servers")
    found: list[str] = []
    if not isinstance(servers, dict):
        return found
    for name, server in servers.items():
        tools = server.get(TOOLS) if isinstance(server, dict) else None
        if not isinstance(tools, dict):
            continue
        for tool, settings in tools.items():
            if isinstance(settings, dict) and "approval_mode" in settings:
                found.append(f"{name}/{tool} (approval_mode = {_toml_scalar(settings['approval_mode'])})")
    return found


def _plan_codex(project: Path, source: Source) -> tuple[TargetPlan, list[str]]:
    """The codex target, and the approvals outside the xa block (see _approvals)."""
    # xa changes only its own block: a diff without context lines shows nothing else.
    tp = TargetPlan("codex", project / CODEX_REL, mask=mask_codex, file_mode=source.mode, diff_context=0)
    doc = read_target(tp, lambda p: rel_display(p, project), project)
    if tp.refused:
        return tp, []
    servers = source.servers
    block = render_codex_block(servers)
    outside_data: dict[str, Any] = {}
    tools: dict[str, dict[str, Any]] = {}
    approvals: list[str] = []
    if doc is None:
        text = block + "\n"
    else:
        try:
            span = find_block(doc.text, _is_begin, _is_end, "xa:mcp")
        except MarkerError as exc:
            tp.refused = f"{exc}; fix or delete the markers by hand"
            return tp, []
        outside = doc.text if span is None else strip_block(doc.text, span)
        try:
            outside_data = tomllib.loads(outside)
        except tomllib.TOMLDecodeError as exc:
            tp.refused = f"the existing file is not valid TOML ({exc})"
            return tp, []
        except RecursionError:
            tp.refused = "the existing file is nested too deeply to read"
            return tp, []
        if nested_too_deeply(outside_data):
            tp.refused = "the existing file is nested too deeply to read"
            return tp, []
        approvals = _approvals(outside_data)
        before = set() if span is None else _block_servers(doc.text[span.start : span.end])
        tools, problem = _check_outside(outside_data, source, before)
        if problem is not None:
            tp.refused = problem
            return tp, approvals
        block = to_newline(block, doc.newline)
        text = append_block(doc.text, block, doc.newline) if span is None else replace_block(doc.text, span, block)
    try:
        parsed = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError) as exc:
        tp.refused = f"the result would not be valid TOML ({exc})"
        taken = outside_data.get("mcp_servers")
        written = [s.name for s in servers if isinstance(taken, dict) and s.name in taken]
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


def _plan_agy(project: Path, source: Source, prune: bool) -> TargetPlan:
    tp = TargetPlan("agy", project / AGY_REL, mask=mask_json, file_mode=source.mode)
    doc = read_target(tp, lambda p: rel_display(p, project), project)
    if tp.refused:
        return tp
    content = render_agy(source.servers)
    if doc is None:
        tp.new = content.encode("utf-8")
        return tp
    try:
        data = json.loads(doc.text)
    except (json.JSONDecodeError, RecursionError):
        data = None
    if data is None or nested_too_deeply(data):
        tp.refused = "the existing file is not valid JSON (or is nested too deeply); fix or delete it"
        return tp
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        tp.refused = 'the existing file is not a {"mcpServers": {...}} object'
        return tp
    other_keys = [k for k in data if k != "mcpServers"]
    if other_keys:
        tp.refused = f"the existing file has keys xa does not generate: {', '.join(other_keys)}"
        return tp
    existing = data.get("mcpServers", {})
    written = {s.name: _agy_entry(s) for s in source.servers}
    extra = [name for name in existing if name not in written]
    if extra and not prune:
        raise XaError(
            f"{AGY_REL.as_posix()} has servers that xa does not write from {SOURCE_NAME}: {', '.join(extra)}. "
            f"xa owns that whole file. Choose one:",
            details=[
                f"add them to {SOURCE_NAME} (SSE servers cannot be converted), then run xa mcp again;",
                f"delete them from {AGY_REL.as_posix()} by hand;",
                "or run `xa mcp --prune` to delete them (a backup is kept).",
            ],
        )
    tp.details = [("prune", name) for name in extra]
    tp.details += [("replace", name) for name, entry in written.items() if name in existing and existing[name] != entry]
    tp.new = doc.encode(to_newline(content, doc.newline))
    return tp


def plan_mcp(project: Path, prune: bool = False) -> McpPlan:
    # Check where the targets really lead before reading them: a link such as
    # .codex -> ~/.codex in a cloned repo must not expose or change user files.
    for rel in OUTPUTS:
        ensure_within(project / rel, project, resolve=True)
    source = load_source(project)
    _check_gitignore(project)
    codex, approvals = _plan_codex(project, source)
    targets = [codex, _plan_agy(project, source, prune)]
    return McpPlan(targets=targets, warnings=source.warnings, approvals=approvals)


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
) -> int:
    if not project.is_dir():
        raise XaError(f"project folder {project.as_posix()} not found")
    dirs = dirs or UserDirs.for_home(home)
    refuse_home_project(project, home, "mcp", dirs.claude)
    plan = plan_mcp(project, prune)
    scope = Scope.for_project(project, Backup(home))
    say(*(f"warning: {warning}" for warning in plan.warnings))

    def show(path: Path) -> str:
        return rel_display(path, project)

    def show_backup(path: Path) -> str:
        return home_display(path, home)

    failed = process_targets(
        plan.targets, scope, show, show_backup, dry_run=dry_run, check=check, show_secrets=show_secrets
    )
    if plan.approvals:
        say(APPROVALS_WARNING, *(f"  {line}" for line in plan.approvals))
    say(*headless_notes(project, dirs))
    return 1 if failed else 0
