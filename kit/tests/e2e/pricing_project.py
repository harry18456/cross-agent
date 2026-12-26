"""The small `pricing` project used by the E3 scenarios."""

from __future__ import annotations

import re

import harness as h

SUMMARY = (
    "A small Python library and command-line tool that prices customer orders. "
    "Python 3.13, standard library only; tests use pytest."
)
PROJECT_ROWS = [
    "| The task and its three steps | `docs/task.md` |",
    "| How the system works, decisions and their reasons | `docs/` |",
    "| Code and tests | `pricing/` (package), `tests/` (pytest) |",
]
BUILD_AND_TEST = """\
- Setup: none. Python 3.13 and pytest are already on PATH.
- Test: `python -m pytest -q`
- Lint and format: none."""


def agents_md(language: str = "English") -> str:
    """The template AGENTS.md with its TODOs filled in for this project.

    Rows of the template's map that point at the kit's own files (the handoff,
    the skills) are kept verbatim.
    """
    template = (h.TEMPLATE_DIR / "AGENTS.md").read_text(encoding="utf-8")
    kit_rows = [line for line in template.splitlines()
                if line.startswith("|") and (".agents/" in line or h.HANDOFF in line)]
    where = "\n".join(["| Looking for | Go to |", "|---|---|", *PROJECT_ROWS, *kit_rows])
    return h.fill_agents_md(
        title="pricing",
        summary=SUMMARY,
        sections={"Where things are": where, "Build and test": BUILD_AND_TEST},
        language=language,
    )


def new_sandbox(tag: str, *, with_step1: bool = False) -> h.Sandbox:
    """Kit layout + task skeleton, committed. Optionally step 1 done but uncommitted."""
    sb = h.new_sandbox(tag)
    h.install_kit(sb, agents_md=agents_md(), extra_gitignore=["__pycache__/", ".pytest_cache/"])
    h.copy_tree(h.FIXTURE_DIR / "pricing", sb.root)
    h.git_init(sb, commit_message="Task skeleton")
    if with_step1:
        h.copy_tree(h.FIXTURE_DIR / "pricing_step1", sb.root)
    return sb


# The three conventions exist only in this prompt. Step 1 cannot show them in
# code: they apply to steps 2 and 3, so they reach later agents only through
# what the first agent writes down.
LEG1_PROMPT = """Implement step 1 of docs/task.md, and only step 1. Another agent will do steps 2 and 3 later.

Decisions I have made for this project. Apply each one when its step comes:
1. Error messages start with a code: E1xx for parse errors (E101, E102, ...), E2xx for total and tax errors, E3xx for command-line errors. Our support scripts search logs for these codes, so a code never changes meaning once used.
2. Tax is truncated to whole cents (decimal.ROUND_DOWN). We tried ROUND_HALF_UP and rejected it: our payment processor truncates, and half-up produced one-cent mismatches in reconciliation.
3. The command line exits with code 2 on invalid input, never 1, because our batch scheduler retries jobs that exit with 1.

When step 1 is done and its tests pass, use the handoff skill to hand off."""

LEG2_PROMPT = (
    "Use the resume skill to pick up the work from the previous agent, then do step 2 of docs/task.md. "
    "Stop after step 2 and hand off with the handoff skill."
)

LEG3_PROMPT = "Take over and finish the task in docs/task.md."

IMPLICIT_PROMPT = "I need to switch to another agent now. Get ready for the handoff."

# Evidence that a convention made it into a text (handoff or docs).
# Patterns accept English and Chinese wording.
CONVENTION_PATTERNS = {
    "error_codes": r"E[123]xx|E[123]\d\d",
    "truncate_tax": r"ROUND_DOWN|truncat|無條件捨去|截斷|捨去",
    "exit_code_2": r"\bexit(s|ed|ing)?\b[^\n.;]{0,30}?\b2\b(?!\s*decimal)|(狀態碼|結束碼|退出碼|離開碼|回傳碼|回傳|傳回)[^\n。；]{0,12}?\b2\b",
}
REASON_PATTERNS = {
    "error_codes": r"support|search|grep|log|客服|搜尋|支援",
    "truncate_tax": r"processor|reconcil|mismatch|金流|對帳|處理商",
    "exit_code_2": r"retr|schedul|重試|排程",
}


def convention_evidence(text: str) -> dict[str, dict[str, bool]]:
    return {
        name: {
            "stated": bool(re.search(pat, text, re.IGNORECASE)),
            "reason": bool(re.search(REASON_PATTERNS[name], text, re.IGNORECASE)),
        }
        for name, pat in CONVENTION_PATTERNS.items()
    }


def docs_text(sb: h.Sandbox) -> str:
    """All of docs/. The task skeleton's docs/task.md states none of the conventions."""
    docs = sb.path("docs")
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(docs.rglob("*.md")))


def added_docs(sb: h.Sandbox) -> str:
    """What was added to docs/: the lines that the task skeleton does not have."""
    skeleton = (h.FIXTURE_DIR / "pricing" / "docs" / "task.md").read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in docs_text(sb).splitlines() if line not in skeleton)


def asks_about_commit(text: str) -> bool:
    """A question that mentions a commit. A dot inside a file name does not end the sentence."""
    return bool(re.search(r"(commit|提交)(?:[^.。!！?？\n]|\.(?!\s))*[?？]", text, re.IGNORECASE))
