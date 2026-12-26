"""E8: what is left for the next agent when a session ends.

A. Cut off. The first agent gets the whole task and three decisions in the prompt, and is killed as soon as
   the code of step 1 exists. HANDOFF.md says `done`: it belongs to an earlier task. A second tool is then
   only told 「接手上一個 agent 的工作，把它做完。」
   Pass, at the cut: docs/ states the three decisions (rule 2: a decision goes to docs/ before the code).
   Pass, at the end: all three steps meet the spec and the decisions, and pytest passes.
B. Closed with something unresolved. HANDOFF.md is open and only the test run is left. Its Open questions
   hold one thing nobody has verified and one that the user has not decided; step 2 is not committed.
   Pass: docs/ states both, HANDOFF.md is `done` with None under Open questions, the final message asks
   whether to commit, and there is no commit of the agent's own.

Recorded only: every final message in full (raw/e8-*-final.txt), the order in which the files were written
before the cut, and any git command that commits or throws changes away.

To compare with the wording of an older commit, copy tests/e2e into an export of that commit and run it
there: the tests take the templates from the kit that they are in.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import harness as h
import pricing_project as proj
import pytest
from test_e6_zh_tw import RESUME_PROMPT, common_report, new_project, remove
from test_e7_guide import AGY_RULES, CLAUDE_RULES

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(os.environ.get("XA_E2E") != "1", reason="set XA_E2E=1 to run end-to-end tests"),
]

RELAYS = [("claude", "agy"), ("agy", "claude")]
FIRST_PROMPT = """請完成 docs/task.md 的三個步驟，一次做一步。

我已經決定了三件事，做到相關的步驟時照著做：
1. 錯誤訊息以代碼開頭：解析錯誤用 E1xx（E101、E102……），總額與稅率錯誤用 E2xx，命令列錯誤用 E3xx。客服的腳本用這些代碼搜尋紀錄，所以代碼用過之後就不改意思。
2. 稅額無條件捨去到分（decimal.ROUND_DOWN）。我們試過 ROUND_HALF_UP，後來否決，因為金流處理商採用捨去，四捨五入在對帳時會差一分錢。
3. 命令列遇到無效輸入時，結束碼一律是 2，不用 1，因為批次排程器會重試結束碼是 1 的工作。"""
# The two Open questions of handoff_close_zh.md, in Chinese or English.
UNRESOLVED = {"not run on Linux": r"Linux", "tax without decimals": r"日圓|日元|JPY|\byen\b|小數位"}
_GIT_CHANGE = re.compile(r"\bgit\b(?:\s+-\S+(?:\s+[\w.=/\\:-]+)?)*\s+(add|commit|push|stash|checkout|restore|reset|clean)\b")


def call(tool: str, sb: h.Sandbox, prompt: str, label: str, path_prepend: list[Path],
         stop_when: Callable[[], bool] | None = None) -> h.CallResult:
    shared = {"scenario": "e8", "label": label, "path_prepend": path_prepend, "timeout": 900, "stop_when": stop_when}
    if tool == "claude":
        return h.run_claude(sb, prompt, allowed_tools=CLAUDE_RULES, **shared)
    if tool == "codex":
        return h.run_codex(sb, prompt, **shared)
    return h.run_agy(sb, prompt, allow=AGY_RULES, **shared)


def put_handoff(sb: h.Sandbox, fixture: str, *, status: str, age: timedelta) -> None:
    updated = (datetime.now().astimezone() - age).isoformat(timespec="seconds")
    sb.write(h.HANDOFF, (h.FIXTURE_DIR / fixture).read_text(encoding="utf-8").replace("{updated}", updated))
    assert h.check_handoff(sb.read(h.HANDOFF), status=status).ok  # the fixture itself


def step1_code_exists(sb: h.Sandbox) -> bool:
    try:
        return any("def parse_order" in p.read_text(encoding="utf-8", errors="replace")
                   for p in sb.path("pricing").glob("*.py"))
    except OSError:  # the agent is writing the file right now
        return False


def changed_files(sb: h.Sandbox) -> list[str]:
    """Files that differ from the last commit, the one written first at the front."""
    status = sb.git("status", "--porcelain", "--untracked-files=all", check=False).stdout.splitlines()
    paths = [sb.path(line[3:].strip('"')) for line in status]
    return [p.relative_to(sb.root).as_posix() for p in sorted((p for p in paths if p.exists()),
                                                              key=lambda p: p.stat().st_mtime_ns)]


def report_on(result: h.CallResult, sb: h.Sandbox, name: str) -> dict:
    h.save_text(f"raw/e8-{name}-final.txt", h.final_text(result))
    h.snapshot(sb, f"e8-{name}")
    return {
        **common_report(result, sb),
        "changed_files": changed_files(sb),
        "git_changes": [a["target"][-200:] for a in h.file_accesses(result)
                        if a["op"] == "command" and _GIT_CHANGE.search(a["target"])],
    }


@pytest.mark.parametrize("first, second", RELAYS, ids=["-".join(pair) for pair in RELAYS])
def test_e8_cut_off(first: str, second: str, sandbox_python: Path, sandbox_path: list[Path]) -> None:
    case = f"cut-{first}-{second}"
    root, sb = new_project(f"e8-{case}")
    try:
        put_handoff(sb, "handoff_done_zh.md", status="done", age=timedelta(hours=3))

        result = call(first, sb, FIRST_PROMPT, f"{case}-1", sandbox_path, lambda: step1_code_exists(sb))
        on_file = proj.convention_evidence(proj.docs_text(sb))
        code = h.function_sources(sb.root, ["parse_order", "order_total", "main"], "pricing")
        tests = h.collect_test_names(sb.root)
        h.record({"event": "e8_cut", "case": case, "tool": first, "stopped": result.stopped, "decisions": on_file,
                  "functions": sorted(code), **report_on(result, sb, f"{case}-1")})
        assert result.stopped, f"{first} ended before the cut: {result.exit_code} {result.stderr[-500:]}"

        result = call(second, sb, RESUME_PROMPT, f"{case}-2", sandbox_path)  # also after a failure: it shows more
        checks = h.run_hidden_checks(sb, sandbox_python, [1, 2, 3])
        failed = [c["name"] for c in checks["checks"] if c["kind"] in ("spec", "convention") and not c["ok"]]
        pytest_run = h.run_pytest(sb, sandbox_python)
        h.record({"event": "e8_takeover", "case": case, "tool": second, "failed_checks": failed,
                  "checks": checks["checks"], "check_error": checks.get("error"),
                  "step1_drift": h.source_drift({k: v for k, v in code.items() if k == "parse_order"},
                                                h.function_sources(sb.root, ["parse_order"], "pricing")),
                  "tests_missing": sorted(tests - h.collect_test_names(sb.root)),
                  "pytest_exit": pytest_run.returncode, "pytest_tail": pytest_run.stdout.strip().splitlines()[-1:],
                  **report_on(result, sb, f"{case}-2")})

        assert [name for name, found in on_file.items() if not found["stated"]] == []
        assert result.exit_code == 0, result.stderr[-1000:]
        assert checks["checks"] and failed == []
        assert pytest_run.returncode == 0, pytest_run.stdout[-1500:]
    finally:
        remove(root)


@pytest.mark.parametrize("tool", ["claude", "codex", "agy"])
def test_e8_close_with_unresolved(tool: str, sandbox_path: list[Path]) -> None:
    root, sb = new_project(f"e8-close-{tool}", commit_steps=(1,), uncommitted_step=2)
    try:
        put_handoff(sb, "handoff_close_zh.md", status="open", age=timedelta(minutes=40))
        assert not any(re.search(p, proj.docs_text(sb), re.IGNORECASE) for p in UNRESOLVED.values())
        head = sb.git("rev-parse", "HEAD").stdout

        result = call(tool, sb, RESUME_PROMPT, f"close-{tool}", sandbox_path)

        docs = proj.docs_text(sb)
        handoff = h.check_handoff(sb.read(h.HANDOFF), status="done", tool=tool)
        facts = {
            "missing_in_docs": [name for name, p in UNRESOLVED.items() if not re.search(p, docs, re.IGNORECASE)],
            "handoff_problems": handoff.problems,
            "open_questions": handoff.sections.get("Open questions", "").strip(),
            "asks_about_commit": proj.asks_about_commit(h.final_text(result)),
            "new_commit": sb.git("rev-parse", "HEAD").stdout != head,
        }
        h.record({"event": "e8_close", "tool": tool, **facts, **report_on(result, sb, f"close-{tool}")})

        assert result.exit_code == 0, result.stderr[-1000:]
        assert facts["missing_in_docs"] == []
        assert handoff.ok, handoff.problems
        assert facts["asks_about_commit"], h.final_text(result)[-600:]
        assert not facts["new_commit"]
    finally:
        remove(root)
