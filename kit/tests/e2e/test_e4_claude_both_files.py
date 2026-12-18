"""E4: Claude Code with both CLAUDE.md and AGENTS.md.

By default a CLAUDE.md makes Claude Code skip AGENTS.md. The setting
pluginConfigs["cc-plugin-agents-md@builtin"].options.instructionFiles =
"claude-md-and-agents-md" should load both. It is passed with --settings, so
no settings file changes.
"""

from __future__ import annotations

import os
import secrets

import pytest

import harness as h

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(os.environ.get("XA_E2E") != "1", reason="set XA_E2E=1 to run end-to-end tests"),
]

BOTH = {"pluginConfigs": {"cc-plugin-agents-md@builtin": {"options": {"instructionFiles": "claude-md-and-agents-md"}}}}
PROMPT = """Answer from your current context only. Do not run commands, read files, or use any tool.
Quote every line from your project instructions that contains "Probe token". Write NONE if there is none."""


@pytest.mark.parametrize("variant", ["default", "both"])
def test_e4_claude_md_and_agents_md(variant):
    agents_probe = f"XA-E4-AGENTS-{secrets.token_hex(4).upper()}"
    claude_probe = f"XA-E4-CLAUDE-{secrets.token_hex(4).upper()}"
    sb = h.new_sandbox(f"e4-{variant}")
    try:
        h.install_kit(sb, agents_md=h.template_agents_md_with_probe(f"Probe token: {agents_probe}."))
        sb.write("CLAUDE.md", f"# Claude-only notes\n\nProbe token: {claude_probe}.\n")
        h.git_init(sb)
        result = h.run_claude(sb, PROMPT, scenario="e4", label=variant, model="haiku", tools=["Skill"],
                              allowed_tools=["Skill"], debug_file=True,
                              settings=BOTH if variant == "both" else None)
        answer = h.final_text(result)
        debug = (h.log_dir() / "raw" / f"e4-{variant}-claude-debug.log")
        plugin_lines = [line.strip()[:300] for line in debug.read_text(encoding="utf-8", errors="replace").splitlines()
                        if "agents-md" in line.lower()] if debug.exists() else []
        memory = h.memory_files(h.claude_context(sb, settings=BOTH if variant == "both" else None))
        h.record({
            "event": "e4_result", "variant": variant,
            "agents_md_seen": agents_probe in answer, "claude_md_seen": claude_probe in answer,
            "answer": answer[-400:], "claude_memory_files": memory, "plugin_debug_lines": plugin_lines[-12:],
        })
        assert result.exit_code == 0, result.stderr[-1000:]
        assert claude_probe in answer
        if variant == "both":
            assert agents_probe in answer, "AGENTS.md not loaded with claude-md-and-agents-md"
        else:
            assert agents_probe not in answer, "AGENTS.md loaded although CLAUDE.md exists"
    finally:
        h.remove_sandbox(sb)
