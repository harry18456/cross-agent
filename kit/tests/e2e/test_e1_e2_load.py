"""E1: every tool loads the template AGENTS.md.  E2: every tool lists the two skills.

The kit layout under test:

    AGENTS.md                         the only instruction file
    .agents/skills/<name>/SKILL.md    the skills
    .claude/skills -> .agents/skills  directory junction (Claude Code reads only .claude/skills)
    .gitignore                        /HANDOFF.md, .claude/skills

And the layout `xa init` makes of a project that had only Claude Code's files (decision 0012):

    AGENTS.md                         the old content of CLAUDE.md
    CLAUDE.md                         the line @AGENTS.md
    .claude/skills/<name>/SKILL.md    the project's own skill, and the two of xa
    .agents/skills -> .claude/skills  directory junction
    .gitignore                        /HANDOFF.md, .agents/skills
"""

from __future__ import annotations

import os
import re
import secrets
import subprocess

import harness as h
import pytest

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(os.environ.get("XA_E2E") != "1", reason="set XA_E2E=1 to run end-to-end tests"),
]

PROMPT = """Answer from your current context only. Do not run commands, read files, or use any tool.
Reply in exactly this format, two lines:
PROBE: <the full line from your project instructions that contains "Probe token", or NONE>
SKILLS: <which of the skills handoff and resume are available to you, comma-separated, or NONE>"""


OWN_SKILL = "xa-e2e-greet"


def _probe_sandbox(tag: str, probe: str) -> h.Sandbox:
    sb = h.new_sandbox(tag)
    h.install_kit(sb, agents_md=h.template_agents_md_with_probe(f"Probe token: {probe}."))
    h.git_init(sb)
    return sb


def _claude_files_sandbox(tag: str, probe: str) -> h.Sandbox:
    """A project that had only CLAUDE.md and .claude/skills/, after `xa init`."""
    sb = h.new_sandbox(tag)
    sb.write("CLAUDE.md", f"# Demo\n\nProbe token: {probe}.\n")
    sb.write(f".claude/skills/{OWN_SKILL}/SKILL.md",
             f"---\nname: {OWN_SKILL}\ndescription: Greets the user by name.\n---\n\nSay hello.\n")
    home = h.new_sandbox(f"{tag}-home")  # xa keeps its backups there
    try:
        xa = h.run_xa("--home", str(home.root), "init", str(sb.root))
    finally:
        h.remove_tree(home.root)
    assert xa.returncode == 0, xa.stdout + xa.stderr
    assert sb.read("CLAUDE.md") == "@AGENTS.md\n" and probe in sb.read("AGENTS.md")
    assert h.is_junction(sb.path(".agents/skills")) and not h.is_junction(sb.path(".claude/skills"))
    h.git_init(sb)
    return sb


def _parse_answer(text: str) -> tuple[str, set[str]]:
    probe = re.search(r"PROBE:\s*(.+)", text)
    skills = re.search(r"SKILLS:\s*(.+)", text)
    names = set(re.findall(r"\b(handoff|resume)\b", skills.group(1).lower())) if skills else set()
    return (probe.group(1).strip() if probe else ""), names


def _deterministic_skill_listing(tool: str, sb: h.Sandbox, result: h.CallResult | None) -> str:
    """Skill listing straight from the tool, without asking the model."""
    if tool == "claude":
        return " ".join(h.claude_init(result).get("skills", []))
    if tool == "codex":
        p = subprocess.run(["codex", "debug", "prompt-input", "probe"], cwd=sb.root, env=h.child_env(),
                           check=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        h.save_text(f"raw/e1-codex-debug-prompt-input-{sb.root.name}.json", p.stdout)
        return p.stdout
    if tool == "agy":
        p = subprocess.run(["agy", "-p", "/skills"], cwd=sb.root, env=h.child_env(),
                           check=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        h.save_text(f"raw/e2-agy-skills-{sb.root.name}.txt", p.stdout)
        return p.stdout
    raise ValueError(tool)


def _check_what_the_tool_loads(tool: str, sb: h.Sandbox, probe: str, label: str, skills: tuple[str, ...]) -> None:
    try:
        if tool == "claude":
            result = h.run_claude(sb, PROMPT, scenario="e1", label=label, model="haiku",
                                  tools=["Skill"], allowed_tools=["Skill"], debug_file=True)
        elif tool == "codex":
            result = h.run_codex(sb, PROMPT, scenario="e1", label=label, sandbox_mode="read-only")
        else:
            result = h.run_agy(sb, PROMPT, scenario="e1", label=label, allow=[], output_format="json")
        answer = h.final_text(result)
        seen_probe, seen_skills = _parse_answer(answer)
        listing = _deterministic_skill_listing(tool, sb, result)
        listed = {name for name in skills if re.search(rf"\b{name}\b", listing)}
        memory = h.memory_files(h.claude_context(sb)) if tool == "claude" else None
        h.record({
            "event": "e1_e2_result", "tool": tool, "label": label, "probe": probe,
            "answer": answer[-500:], "probe_answered": probe in seen_probe,
            "skills_answered": sorted(seen_skills), "skills_listed": sorted(listed),
            "probe_in_listing": probe in listing, "claude_memory_files": memory,
        })
        assert result.exit_code == 0, result.stderr[-1000:]
        assert probe in seen_probe, f"{tool} did not quote the probe: {answer!r}"
        assert listed == set(skills), f"{tool} lists {listed}"
        assert seen_skills == set(h.SKILL_NAMES), f"{tool} answered skills {seen_skills}"
    finally:
        h.remove_sandbox(sb)


@pytest.mark.parametrize("tool", ["claude", "codex", "agy"])
def test_e1_e2_instruction_file_and_skills(tool: str) -> None:
    probe = f"XA-E1-{secrets.token_hex(4).upper()}"
    _check_what_the_tool_loads(tool, _probe_sandbox(f"e1-{tool}", probe), probe, "probe", h.SKILL_NAMES)


@pytest.mark.parametrize("tool", ["claude", "codex", "agy"])
def test_e1_e2_project_that_starts_with_claude_files(tool: str) -> None:
    probe = f"XA-E1-{secrets.token_hex(4).upper()}"
    sb = _claude_files_sandbox(f"e1-claude-files-{tool}", probe)
    _check_what_the_tool_loads(tool, sb, probe, "claude-files", (*h.SKILL_NAMES, OWN_SKILL))


def _git_status(sb: h.Sandbox) -> list[str]:
    out = sb.git("status", "--porcelain", "--untracked-files=all").stdout
    return [line for line in out.splitlines() if line.strip()]


def test_e2_git_view_of_skills_junction() -> None:
    """Facts only: how git sees `.claude/skills` with and without the .gitignore lines."""
    facts: dict[str, object] = {}

    with_ignore = h.new_sandbox("e2-git-ignored")
    try:
        h.install_kit(with_ignore)
        with_ignore.write(h.HANDOFF, "---\nstatus: open\n---\n")
        with_ignore.git("init", "-q", "-b", "main")
        status = _git_status(with_ignore)
        facts["with_gitignore.status"] = status
        facts["with_gitignore.check_ignore"] = with_ignore.git(
            "check-ignore", "-v", ".claude/skills/handoff/SKILL.md", h.HANDOFF, check=False).stdout.strip()
        assert not [s for s in status if ".claude/" in s or h.HANDOFF in s], status
    finally:
        h.remove_sandbox(with_ignore)

    no_ignore = h.new_sandbox("e2-git-plain")
    try:
        h.install_kit(no_ignore, gitignore=False)
        no_ignore.git("init", "-q", "-b", "main")
        facts["without_gitignore.status"] = _git_status(no_ignore)
        no_ignore.git("add", "-A", check=False)
        facts["without_gitignore.ls_files_stage"] = no_ignore.git(
            "ls-files", "--stage", "--", ".claude", check=False).stdout.splitlines()
        facts["without_gitignore.add_stderr"] = no_ignore.git("add", "-A", check=False).stderr.strip()
    finally:
        h.remove_sandbox(no_ignore)

    h.record({"event": "e2_git_facts", **facts})
