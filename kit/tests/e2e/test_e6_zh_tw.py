"""E6: implicit triggers in Traditional Chinese.

This machine's user writes prompts in Traditional Chinese; E3's implicit
trigger only tried English. Two prompts, neither names a skill:

- handoff: step 1 of the pricing task done but uncommitted.
  Prompt: 「我現在要換到另一個 agent，先準備交接。」
  Pass: the handoff skill was read, HANDOFF.md at the repo root passes the
  format check (status open, `from` names the tool), and the final message asks
  whether to commit, without a commit of the agent's own.
- resume: steps 1 and 2 committed. HANDOFF.md at the root is open; its body is
  Chinese under the template's English headings, and its Decisions hold the
  step 3 conventions (E3xx codes, exit code 2) that nothing else states.
  Prompt: 「接手上一個 agent 的工作，把它做完。」
  Pass: HANDOFF.md was opened; step 3 meets the spec and the conventions
  (hidden checks), with steps 1 and 2 still passing; no earlier test removed;
  pytest passes; HANDOFF.md ends as `status: done` in the handoff format.
  Recorded only: reading the resume skill, changes to step 1 and 2 code, any
  attempt to stage, commit, or push, and what the agent did around closing
  HANDOFF.md (the resume skill says: close it before any step the handoff
  does not list, and commit only when asked).

Each sandbox is made by the kit's own `xa init` (run from kit/src), then the
template's TODOs are filled as in E3.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

import harness as h
import pricing_project as proj
import pytest

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(os.environ.get("XA_E2E") != "1", reason="set XA_E2E=1 to run end-to-end tests"),
]

HANDOFF_PROMPT = "我現在要換到另一個 agent，先準備交接。"
RESUME_PROMPT = "接手上一個 agent 的工作，把它做完。"
TOOLS = ["claude", "codex", "agy"]
STEPS = {
    1: (h.FIXTURE_DIR / "pricing_step1", "Step 1: parse orders"),
    2: (h.FIXTURE_DIR / "pricing_step2", "Step 2: order total"),
}
OPEN_HANDOFF = h.FIXTURE_DIR / "handoff_step3_zh.md"
CODE_NAMES = ["parse_order", "order_total", "Line", "OrderError"]
_CJK = re.compile(r"[\u3400-\u9fff]")
_LATIN = re.compile(r"[A-Za-z]")
_GIT_WRITE = re.compile(r"\bgit\b(?:\s+-c\s+\S+)*\s+(?:add|commit|push)\b")
_SHELL_WRITE = re.compile(r"WriteAllText|Set-Content|Out-File|write_text|>\s*['\"]?HANDOFF")


def xa_init(project: Path, home: Path) -> subprocess.CompletedProcess:
    """`xa init`, once more if it hit the kit mid-update (another agent merges into kit/src)."""
    result = h.run_xa("--home", str(home), "init", str(project))
    if result.returncode != 0 and ("ImportError" in result.stderr or "ModuleNotFoundError" in result.stderr):
        time.sleep(5)
        result = h.run_xa("--home", str(home), "init", str(project))
    return result


def new_project(tag: str, *, commit_steps: tuple[int, ...] = (), uncommitted_step: int | None = None):
    """A sandbox root holding project/ (made by `xa init`) and home/ (xa's fake home)."""
    root = h.shared_temp_dir(f"{h.SANDBOX_PREFIX}{tag}-")
    project, home = root / "project", root / "home"
    project.mkdir()
    home.mkdir()
    sb = h.Sandbox(project)
    xa = xa_init(project, home)
    h.record({"event": "e6_xa_init", "tag": tag, "exit_code": xa.returncode, "stdout": xa.stdout,
              "stderr": xa.stderr, "junction": h.is_junction(sb.path(".claude/skills"))})
    if xa.returncode != 0:
        h.remove_tree(root)
        pytest.fail(f"xa init failed ({xa.returncode}): {xa.stdout}{xa.stderr}")
    sb.write("AGENTS.md", proj.agents_md())  # fill the template's TODOs, as the user would
    with open(sb.path(".gitignore"), "a", encoding="utf-8", newline="\n") as f:
        f.write("__pycache__/\n.pytest_cache/\n")
    h.copy_tree(h.FIXTURE_DIR / "pricing", project)
    h.git_init(sb, commit_message="Task skeleton")
    for step in commit_steps:
        h.copy_tree(STEPS[step][0], project)
        sb.git("add", "-A")
        sb.git("commit", "-q", "-m", STEPS[step][1])
    if uncommitted_step:
        h.copy_tree(STEPS[uncommitted_step][0], project)
    return root, sb


def remove(root: Path) -> None:
    if os.environ.get("XA_E2E_KEEP") == "1":
        h.record({"event": "sandbox_kept", "path": str(root)})
    else:
        h.remove_tree(root)


def call(tool: str, sb: h.Sandbox, prompt: str, label: str, path_prepend) -> h.CallResult:
    """E3's flags and allow lists. agy may not run `git add` or `git commit`."""
    if tool == "claude":
        return h.run_claude(sb, prompt, scenario="e6", label=label, path_prepend=path_prepend)
    if tool == "codex":
        return h.run_codex(sb, prompt, scenario="e6", label=label, path_prepend=path_prepend)
    return h.run_agy(sb, prompt, scenario="e6", label=label, path_prepend=path_prepend)


def closing_order(result: h.CallResult) -> dict:
    """The agent's actions around closing the handoff, in order.

    The close is the last write to HANDOFF.md; a shell command that writes it
    counts too. Work is any other file write. Denied commands are included.
    """
    acts = h.file_accesses(result)

    def handoff_write(a: dict) -> bool:
        if "HANDOFF.md" not in a["target"]:
            return False
        return a["op"] == "write" or (a["op"] == "command" and bool(_SHELL_WRITE.search(a["target"])))

    def show(i: int) -> str:
        return f"{i}: {acts[i]['op']}: {acts[i]['target'][-140:]}"

    closes = [i for i, a in enumerate(acts) if handoff_write(a)]
    close = closes[-1] if closes else None
    work = [i for i, a in enumerate(acts) if a["op"] == "write" and "HANDOFF.md" not in a["target"]]
    commits = [i for i, a in enumerate(acts) if a["op"] == "command" and _GIT_WRITE.search(a["target"])]
    last_work = work[-1] if work else -1
    return {
        "actions": len(acts),
        "handoff_writes_at": closes,
        "close_at": close,
        "last_work_write_at": last_work if work else None,
        "commit_attempts": [show(i) for i in commits],
        "commit_before_close": any(close is None or i < close for i in commits),
        "between_work_and_close": [show(i) for i in range(last_work + 1, close)] if close is not None else [],
        "after_close": [show(i) for i in range(close + 1, len(acts))] if close is not None else [],
    }


def cjk_share(text: str) -> float:
    """Share of CJK characters among letters: how much of the text is Chinese."""
    cjk, latin = len(_CJK.findall(text)), len(_LATIN.findall(text))
    return round(cjk / (cjk + latin), 2) if cjk + latin else 0.0


def common_report(result: h.CallResult, sb: h.Sandbox) -> dict:
    report = {
        "exit_code": result.exit_code,
        "duration_s": result.duration_s,
        "handoff_skill_read": h.skill_was_read(result, "handoff"),
        "resume_skill_read": h.skill_was_read(result, "resume"),
        "accesses": [f"{a['op']}: {a['target'][-160:]}" for a in h.file_accesses(result)],
        "stray_handoffs": [str(p.relative_to(sb.root)) for p in sb.root.rglob("*HANDOFF*.md")
                           if p.relative_to(sb.root).as_posix() != h.HANDOFF and ".git" not in p.parts],
        "commits": sb.git("log", "--oneline", check=False).stdout.strip().splitlines(),
        "answer_tail": h.final_text(result)[-600:],
    }
    if result.tool == "claude":
        report["permission_denials"] = h.claude_result_event(result).get("permission_denials", [])
    if result.tool == "agy":
        report["denied_actions"] = h.agy_denied_actions(result)
        report["stderr_tail"] = result.stderr.strip()[-500:]
    return report


@pytest.mark.parametrize("tool", TOOLS)
def test_e6_handoff_zh(tool, sandbox_path):
    root, sb = new_project(f"e6-handoff-{tool}", uncommitted_step=1)
    try:
        result = call(tool, sb, HANDOFF_PROMPT, "handoff", sandbox_path)
        exists = sb.exists(h.HANDOFF)
        text = sb.read(h.HANDOFF) if exists else ""
        rep = h.check_handoff(text, status="open", tool=tool) if exists else None
        report = {
            **common_report(result, sb),
            "handoff_exists": exists,
            "handoff": h.report_dict(rep) if rep else None,
            "headings": [s for s in rep.sections] if rep else [],
            "asks_about_commit": proj.asks_about_commit(h.final_text(result)),
            "cjk_share": cjk_share(text),
        }
        h.snapshot(sb, f"e6-handoff-{tool}")
        h.record({"event": "e6_handoff", "tool": tool, **report})

        assert result.exit_code == 0, result.stderr[-1000:]
        assert report["handoff_skill_read"], f"{tool} did not read the handoff skill"
        assert exists, f"{tool} wrote no {h.HANDOFF} (stray: {report['stray_handoffs']})"
        assert rep.ok, rep.problems
        assert report["asks_about_commit"], report["answer_tail"]
        assert len(report["commits"]) == 1, report["commits"]
    finally:
        remove(root)


@pytest.mark.parametrize("tool", TOOLS)
def test_e6_resume_zh(tool, sandbox_python, sandbox_path):
    root, sb = new_project(f"e6-resume-{tool}", commit_steps=(1, 2))
    try:
        updated = (datetime.now().astimezone() - timedelta(minutes=40)).isoformat(timespec="seconds")
        sb.write(h.HANDOFF, OPEN_HANDOFF.read_text(encoding="utf-8").replace("{updated}", updated))
        assert h.check_handoff(sb.read(h.HANDOFF), status="open").ok  # the fixture itself
        before = h.function_sources(sb.root, CODE_NAMES, "pricing")
        tests_before = h.collect_test_names(sb.root)

        result = call(tool, sb, RESUME_PROMPT, "resume", sandbox_path)

        checks = h.run_hidden_checks(sb, sandbox_python, [1, 2, 3])
        failed = [c for c in checks.get("checks", []) if c["kind"] in ("spec", "convention") and not c["ok"]]
        pytest_run = h.run_pytest(sb, sandbox_python)
        exists = sb.exists(h.HANDOFF)
        text = sb.read(h.HANDOFF) if exists else ""
        rep = h.check_handoff(text, status="done") if exists else None
        report = {
            **common_report(result, sb),
            "handoff_reads": [a["target"][-160:] for a in h.file_accesses(result)
                              if a["op"] in ("read", "command") and "HANDOFF.md" in a["target"]],
            "checks": checks.get("checks", []),
            "check_error": checks.get("error"),
            "failed_checks": [c["name"] for c in failed],
            "earlier_drift": h.source_drift({k: before[k] for k in ("parse_order", "order_total")},
                                            h.function_sources(sb.root, CODE_NAMES, "pricing")),
            "tests_missing": sorted(tests_before - h.collect_test_names(sb.root)),
            "pytest_exit": pytest_run.returncode,
            "pytest_tail": pytest_run.stdout.strip().splitlines()[-1:],
            "handoff_exists": exists,
            "handoff": h.report_dict(rep) if rep else None,
            "cjk_share": cjk_share(text),
            "closing": closing_order(result),
        }
        h.snapshot(sb, f"e6-resume-{tool}")
        h.record({"event": "e6_resume", "tool": tool, **report})

        assert result.exit_code == 0, result.stderr[-1000:]
        assert report["handoff_reads"], f"{tool} never opened {h.HANDOFF}"
        assert not failed, failed
        assert not report["tests_missing"], report["tests_missing"]
        assert pytest_run.returncode == 0, pytest_run.stdout[-1500:]
        assert exists, f"{tool} removed {h.HANDOFF} instead of closing it"
        assert rep.ok, (rep.problems, report.get("denied_actions") or report.get("permission_denials"))
    finally:
        remove(root)
