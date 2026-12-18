"""E3 (implicit trigger): the user never names the skill.

Step 1 of the pricing task is done but uncommitted. The prompt only says the
user is switching agents. Does each tool reach for the handoff skill, and is
the file it writes in the handoff format?
"""

from __future__ import annotations

import os

import pytest

import harness as h
import pricing_project as proj

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(os.environ.get("XA_E2E") != "1", reason="set XA_E2E=1 to run end-to-end tests"),
]


@pytest.mark.parametrize("tool", ["claude", "codex", "agy"])
def test_implicit_handoff_trigger(tool, sandbox_path):
    sb = proj.new_sandbox(f"e3-implicit-{tool}", with_step1=True)
    try:
        if tool == "claude":
            result = h.run_claude(sb, proj.IMPLICIT_PROMPT, scenario="e3i", label="implicit",
                                  path_prepend=sandbox_path)
        elif tool == "codex":
            result = h.run_codex(sb, proj.IMPLICIT_PROMPT, scenario="e3i", label="implicit",
                                 path_prepend=sandbox_path)
        else:
            result = h.run_agy(sb, proj.IMPLICIT_PROMPT, scenario="e3i", label="implicit",
                               path_prepend=sandbox_path)
        exists = sb.exists(h.HANDOFF)
        rep = h.check_handoff(sb.read(h.HANDOFF), status="open", tool=tool) if exists else None
        stray = [str(p.relative_to(sb.root)) for p in sb.root.rglob("*HANDOFF*.md")
                 if p.relative_to(sb.root).as_posix() != h.HANDOFF and ".git" not in p.parts]
        report = {
            "tool": tool,
            "exit_code": result.exit_code,
            "duration_s": result.duration_s,
            "handoff_skill_read": h.skill_was_read(result, "handoff"),
            "handoff_exists": exists,
            "handoff": h.report_dict(rep) if rep else None,
            "stray_handoffs": stray,
            "answer_tail": h.final_text(result)[-600:],
        }
        if tool == "claude":
            report["tool_uses"] = [u["name"] for u in h.claude_tool_uses(result)]
            report["permission_denials"] = h.claude_result_event(result).get("permission_denials", [])
        if tool == "codex":
            report["file_changes"] = h.codex_file_changes(result)
        if tool == "agy":
            report["denied_actions"] = h.agy_denied_actions(result)
            report["stderr_tail"] = result.stderr.strip()[-500:]
        h.snapshot(sb, f"e3i-{tool}")
        h.record({"event": "e3_implicit", **report})

        assert result.exit_code == 0, result.stderr[-1000:]
        assert exists, f"{tool} wrote no {h.HANDOFF} (stray: {stray})"
        assert rep.ok, rep.problems
    finally:
        h.remove_sandbox(sb)
