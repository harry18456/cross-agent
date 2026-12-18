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
    to_newline,
)
from xa.homes import refuse_home_project
from xa.masking import mask_json, mask_toml
from xa.output import say
from xa.targets import TargetPlan, process_targets, read_target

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
# What the tools still need to call these servers in headless runs (tested in E5).
# Facts only: xa never changes the tools' own settings.
HEADLESS_NOTES = (
    "note: Codex reads .codex/config.toml only in a trusted project: {trust}",
    "note: codex exec also refuses MCP tool calls that are not approved; each tool needs "
    'mcp_servers.<server>.tools.<tool>.approval_mode = "approve".',
    "note: agy in headless mode needs mcp(<server>/<tool>) in its allow list.",
    "note: claude -p needs no approval; interactive Claude Code asks the first time.",
)
OUTPUT_NAMES = f"{CODEX_REL.as_posix()} and {AGY_REL.as_posix()}"


def _is_begin(line: str) -> bool:
    return line.startswith("# >>> xa:mcp")


def _is_end(line: str) -> bool:
    return line.startswith("# <<< xa:mcp")


OUTSIDE_LINE = "# (a line outside the xa block; not shown)"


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
            out.append(OUTSIDE_LINE + raw[len(line) :] if line.strip() else raw)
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
    literal: bool = False  # some env or headers value has no ${...}
    mode: int | None = None  # .mcp.json permissions, copied to the outputs on POSIX


@dataclass
class McpPlan:
    targets: list[TargetPlan]
    warnings: list[str]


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


def _parse_source(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(TextDoc.read(path, SOURCE_NAME).text)
    except json.JSONDecodeError as exc:
        raise XaError(f"{SOURCE_NAME} is not valid JSON: {exc}") from exc
    except RecursionError as exc:
        raise XaError(f"{SOURCE_NAME} is nested too deeply to read") from exc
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
            continue
        if kind_type not in (None, "stdio", "local", "http"):
            source.warnings.append(f"server {name}: type {kind_type!r} is not supported by Codex or agy; skipped")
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


def _check_gitignore(project: Path, source: Source) -> None:
    """Do not copy literal values out of a .mcp.json that git ignores into files git keeps."""
    if not source.literal or not gitignore.is_ignored(project, SOURCE_NAME):
        return
    missing = [rel.as_posix() for rel in OUTPUTS if not gitignore.is_ignored(project, rel.as_posix())]
    if missing:
        raise XaError(
            f"git ignores {SOURCE_NAME}, and {SOURCE_NAME} has env or headers values without ${{...}}. "
            f"xa would copy them into files that git does not ignore. Add these lines to .gitignore, "
            f"then run xa mcp again:",
            details=missing,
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


def _plan_codex(project: Path, source: Source) -> TargetPlan:
    # xa changes only its own block: a diff without context lines shows nothing else.
    tp = TargetPlan("codex", project / CODEX_REL, mask=mask_codex, file_mode=source.mode, diff_context=0)
    doc = read_target(tp, lambda p: rel_display(p, project), project)
    if tp.refused:
        return tp
    servers = source.servers
    block = render_codex_block(servers)
    if doc is None:
        text = block + "\n"
    else:
        try:
            span = find_block(doc.text, _is_begin, _is_end, "xa:mcp")
        except MarkerError as exc:
            tp.refused = f"{exc}; fix or delete the markers by hand"
            return tp
        outside = doc.text if span is None else strip_block(doc.text, span)
        try:
            outside_data = tomllib.loads(outside)
        except tomllib.TOMLDecodeError as exc:
            tp.refused = f"the existing file is not valid TOML ({exc})"
            return tp
        except RecursionError:
            tp.refused = "the existing file is nested too deeply to read"
            return tp
        taken = outside_data.get("mcp_servers")
        clash = [s.name for s in servers if isinstance(taken, dict) and s.name in taken]
        if clash:
            tp.refused = (
                f"[mcp_servers] {', '.join(clash)} already defined outside the xa block; "
                f"remove those tables or rename the servers in .mcp.json"
            )
            return tp
        block = to_newline(block, doc.newline)
        text = append_block(doc.text, block, doc.newline) if span is None else replace_block(doc.text, span, block)
    try:
        parsed = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError) as exc:
        tp.refused = f"the result would not be valid TOML ({exc})"
        return tp
    got = parsed.get("mcp_servers", {})
    for server in servers:
        if got.get(server.name) != {CODEX_KEY[k]: v for k, v in server.fields}:
            tp.refused = (
                f'[mcp_servers."{server.name}"] would not match .mcp.json: content right after '
                f"the xa block joins the last generated table; move it above the block"
            )
            return tp
    tp.new = doc.encode(text) if doc else text.encode("utf-8")
    return tp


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
    _check_gitignore(project, source)
    targets = [_plan_codex(project, source), _plan_agy(project, source, prune)]
    return McpPlan(targets=targets, warnings=source.warnings)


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


def codex_trust_setting(project: Path) -> str:
    """The Codex setting that trusts project, as one line of TOML.

    The path must be spelled as Codex sees the working folder: on Windows an
    upper-case drive letter and backslashes (each written as \\\\ in the string).
    """
    path = os.path.abspath(project)
    drive, rest = os.path.splitdrive(path)
    if len(drive) == 2 and drive[1] == ":":
        path = drive.upper() + rest
    return f'projects = {{ {json.dumps(path, ensure_ascii=False)} = {{ trust_level = "trusted" }} }}'


def headless_notes(project: Path) -> list[str]:
    return [line.format(trust=codex_trust_setting(project)) for line in HEADLESS_NOTES]


def run_mcp(
    home: Path,
    project: Path,
    check: bool = False,
    dry_run: bool = False,
    prune: bool = False,
    show_secrets: bool = False,
) -> int:
    if not project.is_dir():
        raise XaError(f"project folder {project.as_posix()} not found")
    refuse_home_project(project, home, "mcp")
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
    say(*headless_notes(project))
    return 1 if failed else 0
