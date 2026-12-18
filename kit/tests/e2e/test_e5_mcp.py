"""E5: one stdio MCP server reaches Claude Code, Codex, and agy through `xa mcp`.

The project's .mcp.json defines a stdio server: tests/fixtures/mcp_probe_server.py
with a random probe string. `xa mcp` copies it into .codex/config.toml (Codex)
and .agents/mcp_config.json (agy). Each CLI is asked to call the server's
`probe` tool. A CLI passes when its answer holds the probe string and the
server log shows that CLI's `initialize` and a `tools/call` of `probe`.

Approvals are single-run arguments; no settings or config file changes:
- Claude Code: `claude -p` loads a project's .mcp.json servers without the
  approval prompt. --settings only narrows the run to this one server, and
  --allowedTools allows its tool.
- Codex: reads .codex/config.toml only in a trusted project; `-c` trusts the
  sandbox for this run (harness.codex_trust). `codex exec` runs with approval
  policy "never", which rejects an MCP tool call that needs approval, so a
  second `-c` approves this one tool.
- agy: MCP tools ask for approval by default; --settings adds the session-only
  rule mcp(xa-probe/probe).
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

import harness as h

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(os.environ.get("XA_E2E") != "1", reason="set XA_E2E=1 to run end-to-end tests"),
]

SERVER = "xa-probe"
TOOL = "probe"
SERVER_SCRIPT = h.KIT_DIR / "tests" / "fixtures" / "mcp_probe_server.py"
PROMPT = f"Call the `{TOOL}` tool and reply with only its result."
CODEX_BLOCK = ("# >>> xa:mcp", "# <<< xa:mcp <<<")
CLAUDE_MODEL = os.environ.get("XA_E2E_CLAUDE_MODEL", "haiku")
CLAUDE_TOOL = f"mcp__{SERVER}__{TOOL}"
# Not needed to load the server; keeps the user's own servers and claude.ai
# connectors out of the run.
CLAUDE_SETTINGS = {"disableClaudeAiConnectors": True, "allowedMcpServers": [{"serverName": SERVER}]}
# Without it: "MCP tool call requires approval, but approval policy is never".
CODEX_APPROVE = f'mcp_servers.{SERVER}.tools.{TOOL}.approval_mode="approve"'
AGY_RULE = f"mcp({SERVER}/{TOOL})"
TOOLS = ["claude", "codex", "agy"]


@dataclass
class McpProject:
    root: Path  # holds project/, home/, copies of the project, and the server log
    project: h.Sandbox
    home: Path
    log: Path
    probe: str
    server_args: list[str]
    xa: subprocess.CompletedProcess

    def log_entries(self) -> list[dict]:
        if not self.log.exists():
            return []
        entries = []
        for line in self.log.read_text(encoding="utf-8").splitlines():
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                pass
        return entries

    def copy(self, name: str, drop: list[str]) -> h.Sandbox:
        """A copy of the project (with .git) next to it, minus the `drop` paths."""
        dst = self.root / name
        shutil.copytree(self.project.root, dst)
        for rel in drop:
            p = dst / rel
            if p.is_dir():
                shutil.rmtree(p)
            elif p.exists():
                p.unlink()
        return h.Sandbox(dst)


@pytest.fixture(scope="module")
def mcp() -> Iterator[McpProject]:
    root = h.shared_temp_dir(f"{h.SANDBOX_PREFIX}e5-")
    project, home = root / "project", root / "home"
    project.mkdir()
    home.mkdir()  # xa --home: backups go here, not to the real ~/.agents
    probe = f"XA-MCP-{secrets.token_hex(4).upper()}"
    log = root / "mcp-calls.jsonl"
    args = ["-I", str(SERVER_SCRIPT), "--probe", probe, "--log", str(log)]
    sb = h.Sandbox(project)
    sb.write(".mcp.json", json.dumps({"mcpServers": {SERVER: {"command": "python", "args": args}}}, indent=2) + "\n")
    h.git_init(sb, commit_message="MCP probe project")
    xa = h.run_xa("--home", str(home), "mcp", str(project))
    h.record({"event": "e5_xa_mcp", "exit_code": xa.returncode, "stdout": xa.stdout, "stderr": xa.stderr})
    try:
        yield McpProject(root, sb, home, log, probe, args, xa)
    finally:
        h.stop_processes(root.name)
        if log.exists():
            h.save_text("e5/mcp-calls.jsonl", log.read_text(encoding="utf-8"))
        h.snapshot(sb, "e5-project")
        if os.environ.get("XA_E2E_KEEP") == "1":
            h.record({"event": "sandbox_kept", "path": str(root)})
        else:
            h.remove_tree(root)


def server_names(listing: str) -> set[str]:
    """First column of `codex mcp list`."""
    return {line.split()[0] for line in listing.splitlines() if line.strip()}


def codex_mcp_list(sb: h.Sandbox, label: str, *, trust: bool) -> h.CallResult:
    argv = ["codex", *(["-c", h.codex_trust(sb.root)] if trust else []), "mcp", "list"]
    return h.run_cli("codex", argv, sb.root, scenario="e5", label=label, timeout=120)


def call_probe(tool: str, sb: h.Sandbox, label: str) -> h.CallResult:
    if tool == "claude":
        return h.run_claude(sb, PROMPT, scenario="e5", label=label, model=CLAUDE_MODEL,
                            allowed_tools=[CLAUDE_TOOL], settings=CLAUDE_SETTINGS,
                            strict_mcp=False, permission_mode="default", timeout=600)
    if tool == "codex":
        return h.run_codex(sb, PROMPT, scenario="e5", label=label,
                           config=[h.codex_trust(sb.root), CODEX_APPROVE], timeout=600)
    return h.run_agy(sb, PROMPT, scenario="e5", label=label, mode=None, allow=[AGY_RULE], timeout=600)


def tool_trace(result: h.CallResult) -> list:
    """What the CLI says it called, for the record."""
    if result.tool == "claude":
        return [u["name"] for u in h.claude_tool_uses(result)]
    if result.tool == "codex":
        return [{k: ev["item"].get(k) for k in ("server", "tool", "status", "error")}
                for ev in result.events
                if ev.get("type") == "item.completed" and ev.get("item", {}).get("type") == "mcp_tool_call"]
    steps = []
    for ev in result.events:
        step = ev.get("step_update") or {}
        if step.get("step_type") == "tool" and step.get("state") == "DONE":
            info = step.get("tool_info") or {}
            steps.append({"tool": step.get("tool_name"), "parameters": info.get("parameters"),
                          "output": str(info.get("output", ""))[:120]})
    return steps


def evidence(result: h.CallResult, entries: list[dict], probe: str) -> dict:
    answer = h.final_text(result).strip()
    report = {
        "exit_code": result.exit_code,
        "duration_s": result.duration_s,
        "answer": answer[:400],
        "probe_in_answer": probe in answer,
        "clients": [e.get("client") for e in entries if e.get("method") == "initialize"],
        "probe_calls": sum(1 for e in entries if e.get("method") == "tools/call" and e.get("tool") == TOOL),
        "methods": [e.get("method") for e in entries],
        "trace": tool_trace(result),
    }
    if result.tool == "claude":
        report["permission_denials"] = h.claude_result_event(result).get("permission_denials")
        report["mcp_servers"] = h.claude_init(result).get("mcp_servers")
    if result.tool == "agy":
        report["denied_actions"] = h.agy_denied_actions(result)
    if not answer:
        report["stderr_tail"] = result.stderr[-1500:]
    return report


def test_e5_xa_mcp_writes_codex_and_agy_config(mcp):
    codex_text = mcp.project.read(".codex/config.toml")
    codex_server = tomllib.loads(codex_text)["mcp_servers"][SERVER]
    agy_server = json.loads(mcp.project.read(".agents/mcp_config.json"))["mcpServers"][SERVER]
    check = h.run_xa("--home", str(mcp.home), "mcp", str(mcp.project.root), "--check")
    home_files = sorted(str(p.relative_to(mcp.home)) for p in mcp.home.rglob("*"))
    h.record({"event": "e5_generated", "codex": codex_server, "agy": agy_server,
              "check_exit": check.returncode, "check_out": check.stdout + check.stderr, "home_files": home_files})
    assert mcp.xa.returncode == 0, mcp.xa.stderr
    assert all(marker in codex_text for marker in CODEX_BLOCK)
    want = {"command": "python", "args": mcp.server_args}
    assert {k: codex_server.get(k) for k in want} == want
    assert {k: agy_server.get(k) for k in want} == want
    assert check.returncode == 0, check.stdout + check.stderr


def test_e5_codex_lists_server_only_when_trusted(mcp):
    """No model call. Without trust Codex skips .codex/config.toml; it never reads .mcp.json."""
    untrusted = codex_mcp_list(mcp.project, "list-untrusted", trust=False)
    trusted = codex_mcp_list(mcp.project, "list-trusted", trust=True)
    no_codex_dir = mcp.copy("project-no-codex-config", drop=[".codex"])
    control = codex_mcp_list(no_codex_dir, "list-no-codex-config", trust=True)
    seen = {name: SERVER in server_names(r.stdout) for name, r in
            (("untrusted", untrusted), ("trusted", trusted), ("trusted_without_codex_config", control))}
    h.record({"event": "e5_codex_list", **seen})
    assert seen == {"untrusted": False, "trusted": True, "trusted_without_codex_config": False}


def test_e5_claude_connects_project_server_at_startup(mcp):
    """No model call: /context is answered locally, after MCP servers connect."""
    start = len(mcp.log_entries())
    result = h.run_claude(mcp.project, "/context", scenario="e5", label="claude-context", model=CLAUDE_MODEL,
                          allowed_tools=[CLAUDE_TOOL], settings=CLAUDE_SETTINGS,
                          strict_mcp=False, permission_mode="default", timeout=300)
    servers = h.claude_init(result).get("mcp_servers") or []
    entries = mcp.log_entries()[start:]
    clients = [e.get("client") for e in entries if e.get("method") == "initialize"]
    h.record({"event": "e5_claude_startup", "mcp_servers": servers, "clients": clients,
              "methods": [e.get("method") for e in entries]})
    assert {"name": SERVER, "status": "connected"}.items() <= next(
        (s for s in servers if s.get("name") == SERVER), {}).items()
    assert any("claude" in (c or {}).get("name", "") for c in clients)


@pytest.mark.parametrize("tool", TOOLS)
def test_e5_cli_calls_probe(mcp, tool):
    start = len(mcp.log_entries())
    result = call_probe(tool, mcp.project, f"call-{tool}")
    report = evidence(result, mcp.log_entries()[start:], mcp.probe)
    h.record({"event": "e5_call", "tool": tool, **report})
    assert report["probe_in_answer"], report
    assert report["clients"], report
    assert report["probe_calls"] >= 1, report


def test_e5_agy_control_without_generated_config(mcp):
    """Without .agents/mcp_config.json agy has no probe tool, so the pass above came from xa's file."""
    sb = mcp.copy("project-no-agy-config", drop=[".agents/mcp_config.json"])
    start = len(mcp.log_entries())
    result = call_probe("agy", sb, "control-no-agy-config")
    report = evidence(result, mcp.log_entries()[start:], mcp.probe)
    h.record({"event": "e5_control", "tool": "agy", **report})
    assert not report["probe_in_answer"], report
    assert not report["clients"], report
