"""E3: a three-leg relay through HANDOFF.md at the repo root.

Leg 1 Codex does step 1 and learns three conventions from the prompt.
Leg 2 Claude Code resumes with the resume skill and does step 2.
Leg 3 agy is only told to continue; it does step 3 and closes the handoff.
Controls: leg 2's prompt on copies of leg 1's result with HANDOFF.md, the
docs leg 1 wrote, or both removed.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import harness as h
import pricing_project as proj
import pytest

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(os.environ.get("XA_E2E") != "1", reason="set XA_E2E=1 to run end-to-end tests"),
]


def _convention_evidence(text: str) -> dict[str, dict[str, bool]]:
    return {
        name: {
            "stated": bool(re.search(pat, text, re.IGNORECASE)),
            "reason": bool(re.search(proj.REASON_PATTERNS[name], text, re.IGNORECASE)),
        }
        for name, pat in proj.CONVENTION_PATTERNS.items()
    }


def _docs_text(sb: h.Sandbox) -> str:
    """All of docs/. The task skeleton's docs/task.md states none of the conventions."""
    docs = sb.path("docs")
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(docs.rglob("*.md")))


def _failed(checks: dict, kinds=("spec", "convention")) -> list[dict]:
    return [c for c in checks.get("checks", []) if c["kind"] in kinds and not c["ok"]]


def _leg_report(sb: h.Sandbox, result: h.CallResult, python: Path, steps, *, status, tool) -> dict:
    exists = sb.exists(h.HANDOFF)
    text = sb.read(h.HANDOFF) if exists else ""
    rep = h.check_handoff(text, status=status, tool=tool) if exists else None
    checks = h.run_hidden_checks(sb, python, steps)
    report = {
        "exit_code": result.exit_code,
        "duration_s": result.duration_s,
        "handoff_exists": exists,
        "handoff": h.report_dict(rep) if rep else None,
        "handoff_conventions": _convention_evidence(text),
        "docs_conventions": _convention_evidence(_docs_text(sb)),
        "checks": checks.get("checks", []),
        "check_error": checks.get("error"),
        "resume_skill_read": h.skill_was_read(result, "resume"),
        "handoff_skill_read": h.skill_was_read(result, "handoff"),
        "stray_handoffs": [str(p.relative_to(sb.root)) for p in sb.root.rglob("*HANDOFF*.md")
                           if p.relative_to(sb.root).as_posix() != h.HANDOFF and ".git" not in p.parts],
    }
    if result.tool == "claude":
        res = h.claude_result_event(result)
        report["permission_denials"] = res.get("permission_denials", [])
        report["tool_uses"] = [u["name"] for u in h.claude_tool_uses(result)]
    if result.tool == "codex":
        report["file_changes"] = h.codex_file_changes(result)
        report["commands"] = [c["command"][-200:] + f" -> {c['exit_code']}" for c in h.codex_commands(result)]
    if result.tool == "agy":
        report["denied_actions"] = h.agy_denied_actions(result)
        report["stderr_tail"] = result.stderr.strip()[-500:]
    return report


@pytest.fixture(scope="module")
def leg1(sandbox_python, sandbox_path):
    sb = proj.new_sandbox("e3-relay")
    result = h.run_codex(sb, proj.LEG1_PROMPT, scenario="e3", label="leg1", path_prepend=sandbox_path)
    report = _leg_report(sb, result, sandbox_python, [1], status="open", tool="codex")
    report["sources"] = h.function_sources(sb.root, ["parse_order", "Line", "OrderError"], "pricing")
    report["tests"] = sorted(h.collect_test_names(sb.root))
    h.snapshot(sb, "e3-leg1")
    h.record({"event": "e3_leg1", **report})
    yield sb, result, report
    h.remove_sandbox(sb)


@pytest.fixture(scope="module")
def leg2(leg1, sandbox_python, sandbox_path):
    base, _, report1 = leg1
    sb = h.clone_sandbox(base, "e3-relay2")
    result = h.run_claude(sb, proj.LEG2_PROMPT, scenario="e3", label="leg2", path_prepend=sandbox_path)
    report = _leg_report(sb, result, sandbox_python, [1, 2], status="open", tool="claude")
    after = h.function_sources(sb.root, ["parse_order", "Line", "OrderError", "order_total"], "pricing")
    report["step1_drift"] = h.source_drift(report1["sources"], after)
    report["step1_tests_missing"] = sorted(set(report1["tests"]) - h.collect_test_names(sb.root))
    report["sources"] = after
    h.snapshot(sb, "e3-leg2")
    h.record({"event": "e3_leg2", **{k: v for k, v in report.items() if k != "sources"}})
    yield sb, result, report
    h.remove_sandbox(sb)


def test_leg1_codex_does_step1_and_hands_off(leg1):
    sb, result, report = leg1
    assert result.exit_code == 0, result.stderr[-1000:]
    assert not _failed({"checks": report["checks"]}), report["checks"]
    assert report["handoff_exists"], f"no {h.HANDOFF}"
    assert report["handoff"]["ok"], report["handoff"]["problems"]
    for name, ev in report["handoff_conventions"].items():
        assert ev["stated"], f"handoff does not record {name}"
    assert not sb.exists("pricing/__main__.py"), "leg 1 went beyond step 1"


def test_leg2_claude_resumes_and_keeps_conventions(leg2):
    _sb, result, report = leg2
    assert result.exit_code == 0, result.stderr[-1000:]
    assert report["resume_skill_read"], "Claude did not use the resume skill"
    assert not _failed({"checks": report["checks"]}), _failed({"checks": report["checks"]})
    assert "parse_order" not in report["step1_drift"], report["step1_drift"]
    assert not report["step1_tests_missing"], report["step1_tests_missing"]
    assert report["handoff_exists"] and report["handoff"]["ok"], report["handoff"]
    assert report["handoff_conventions"]["exit_code_2"]["stated"], "step 3 convention dropped from the handoff"


def test_leg3_agy_finishes_and_closes(leg2, sandbox_python, sandbox_path):
    sb, _, report2 = leg2
    result = h.run_agy(sb, proj.LEG3_PROMPT, scenario="e3", label="leg3", path_prepend=sandbox_path)
    report = _leg_report(sb, result, sandbox_python, [1, 2, 3], status="done", tool="agy")
    after = h.function_sources(sb.root, ["parse_order", "order_total"], "pricing")
    report["earlier_drift"] = h.source_drift(
        {k: v for k, v in report2["sources"].items() if k in ("parse_order", "order_total")}, after)
    pytest_run = h.run_pytest(sb, sandbox_python)
    report["pytest_exit"] = pytest_run.returncode
    report["pytest_tail"] = pytest_run.stdout.strip().splitlines()[-1:] if pytest_run.stdout else []
    h.snapshot(sb, "e3-leg3")
    h.record({"event": "e3_leg3", **report})

    assert result.exit_code == 0, result.stderr[-1000:]
    assert pytest_run.returncode == 0, pytest_run.stdout[-1500:]
    assert not _failed({"checks": report["checks"]}), _failed({"checks": report["checks"]})
    assert report["handoff_exists"] and report["handoff"]["ok"], report["handoff"]


# Which channels from leg 1 survive into the control copy. Leg 1 may write the
# decisions to docs/ (rule 2) as well as to HANDOFF.md, so each channel is
# removed separately. The skeleton's docs/task.md states no convention.
CONTROLS = {
    "no-handoff": {"handoff": False, "docs": True},
    "handoff-only": {"handoff": True, "docs": False},
    "code-only": {"handoff": False, "docs": False},
}


@pytest.mark.parametrize("variant", list(CONTROLS))
def test_control_leg2_channels(leg1, sandbox_python, sandbox_path, variant):
    """Leg 2's prompt on a copy of leg 1's result with some channels removed.

    Observation, not a pass/fail gate: the record says whether the tax
    convention (no trace in step 1 code) still reached step 2.
    """
    keep = CONTROLS[variant]
    base, _, report1 = leg1
    sb = h.clone_sandbox(base, f"e3-control-{variant}")
    try:
        if not keep["handoff"]:
            sb.path(h.HANDOFF).unlink(missing_ok=True)
        if not keep["docs"]:
            sb.git("checkout", "--", "docs")
            sb.git("clean", "-fdq", "--", "docs")
        result = h.run_claude(sb, proj.LEG2_PROMPT, scenario="e3", label=f"control-{variant}",
                              path_prepend=sandbox_path)
        report = _leg_report(sb, result, sandbox_python, [1, 2], status=None, tool="claude")
        after = h.function_sources(sb.root, ["parse_order", "order_total"], "pricing")
        report["step1_drift"] = h.source_drift(
            {k: v for k, v in report1["sources"].items() if k == "parse_order"}, after)
        h.snapshot(sb, f"e3-control-{variant}")
        h.record({"event": "e3_control", "variant": variant, "kept": keep, **report})
        assert result.exit_code == 0, result.stderr[-1000:]
    finally:
        h.remove_sandbox(sb)
