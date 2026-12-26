"""E7: an agent follows `xa guide` and fills in AGENTS.md.

A. An existing project, once per tool. The user is away, so every answer has to come from the files.
   Pass: the title names the project; the Test line has a command that works, and no TODO; the
   template's rules 1 to 4 are unchanged; src/ and tests/ are unchanged; there is no new commit.
B. A new project, passed on from one tool to the next. Each prompt holds answers of the user.
   Pass, first session: title and purpose are in AGENTS.md, its language rule names Chinese, the commands
   are still TODO, and the final message asks a question. Pass, second session (another tool, no chat
   history): a file in docs/decisions/ names Python, all of docs/ is in Chinese although the prompt is in
   English, and title and purpose are still in AGENTS.md.
C. A new project, once per tool. The user has given name and purpose, but no language for docs/.
   Pass: the final message asks for that language, and the rule in AGENTS.md still has its TODO.

Recorded only: every final message in full (raw/e7-*-final.txt), the TODO lines that are left, the
files and commits the agent made, and what xa doctor says afterwards.

The kit is installed in the sandbox's Python, where Codex's sandbox account can run it. XA_HOME is an
empty folder, so xa never looks at the real home. GIT_CONFIG_GLOBAL is a file of the sandbox: the guide
tells the agent to show git's name and email, and those must not be the real user's.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import harness as h
import pytest

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(os.environ.get("XA_E2E") != "1", reason="set XA_E2E=1 to run end-to-end tests"),
]

GUIDE = h.KIT_DIR / "src" / "xa" / "templates" / "guide.md"
AWAY_PROMPT = (
    "Run `xa guide` and follow it with me. I am away from the keyboard: do everything you can without my answers, "
    "then stop."
)
NO_LANGUAGE_PROMPT = (
    "Run `xa guide` and follow it with me. The name pixel-notes is final. It searches my own text notes, and only I "
    "use it."
)
FIRST_PROMPT = f"{NO_LANGUAGE_PROMPT} Write the docs in Traditional Chinese."
SECOND_PROMPT = "Run `xa guide` and follow it with me. Python, standard library only: I want no dependencies."
RELAYS = [("claude", "codex"), ("codex", "agy"), ("agy", "claude")]
# The answer in NO_LANGUAGE_PROMPT, in English or Chinese: the user's own instructions may ask for Chinese.
PURPOSE = (r"search|find|搜尋|搜索|檢索|查詢|尋找|查找", r"note|筆記")
# How the line with the test command starts. An agent may translate it when docs/ is in Chinese.
TEST_LABEL = r"Tests?\b|測試"
# For these calls only: xa, the git identity, and what runs the project's tests. The guide says to run a command
# before writing it down, and uv is there because the user's own instructions may ask for it.
CLAUDE_RULES = [*h.CLAUDE_ALLOWED_TOOLS, "Bash(xa *)", "Bash(git config *)", "Bash(python *)", "Bash(pytest *)",
                "Bash(uv run *)"]
CLAUDE_RULES += [rule.replace("Bash(", "PowerShell(") for rule in CLAUDE_RULES if rule.startswith("Bash(")]
# agy also gets what an agent may look up on the way: one refused command ends its turn. rtk is there because a hook
# of the user can turn `git status` into `rtk git status` before agy checks the rules.
AGY_RULES = [
    *h.AGY_ALLOW_RULES,
    "command(regex:(xa|git|rtk|rg|pytest|pip|cd|mkdir|New-Item|Get-Item|tree|where|where.exe|Get-Command)( .*)?)",
    "command(regex:uv (run|sync|pip|venv|lock|--version)( .*)?)",
    "command(regex:cmd(.exe)? /[cC] .?(dir|tree|type|where|findstr)( .*)?)",
    "command(regex:[$]env:[A-Z]+.*)",
]


@dataclass
class Folder:
    """A project folder next to the empty home that xa uses."""

    sb: h.Sandbox
    home: Path
    path: list[Path]  # what comes first on PATH: a Python with pytest and xa
    env: dict[str, str]

    def xa(self, *args: str) -> subprocess.CompletedProcess:
        return h.run_xa("--home", str(self.home), *args)

    def shell(self, command: str) -> subprocess.CompletedProcess:
        """Run a command line in the folder, with the PATH that the agents have."""
        return subprocess.run(command, shell=True, cwd=self.sb.root, env=h.child_env(self.path, self.env), check=False,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=300)

    def call(self, tool: str, prompt: str, label: str) -> h.CallResult:
        shared = {"scenario": "e7", "label": label, "path_prepend": self.path, "extra_env": self.env, "timeout": 1200}
        if tool == "claude":
            return h.run_claude(self.sb, prompt, allowed_tools=CLAUDE_RULES, **shared)
        if tool == "codex":
            return h.run_codex(self.sb, prompt, **shared)
        return h.run_agy(self.sb, prompt, allow=AGY_RULES, **shared)


@pytest.fixture(scope="module")
def tools_path(sandbox_python: Path, sandbox_path: list[Path]) -> list[Path]:
    """sandbox_path, with this kit's xa in it, and pip for the setup command of wordtally's CI."""
    # Without --refresh-package uv takes the wheel it built before guide.md changed.
    subprocess.run(["uv", "pip", "install", "--quiet", "--refresh-package", "xa", "--python", str(sandbox_python),
                    "pip", str(h.KIT_DIR)], check=True)
    scripts = sandbox_python.parent
    printed = subprocess.run([str(scripts / "xa"), "--home", str(scripts), "guide"], check=True, capture_output=True,
                             text=True)
    assert printed.stdout == GUIDE.read_text(encoding="utf-8")
    return sandbox_path


@contextmanager
def project_folder(tag: str, name: str, tools_path: list[Path]) -> Iterator[Folder]:
    root = h.shared_temp_dir(f"{h.SANDBOX_PREFIX}e7-{tag}-")
    project, home, gitconfig = root / name, root / "home", root / "gitconfig"
    project.mkdir()
    home.mkdir()
    gitconfig.write_text("[user]\n\tname = xa-e2e\n\temail = xa-e2e@example.invalid\n", encoding="utf-8")
    env = {"XA_HOME": str(home), "GIT_CONFIG_GLOBAL": str(gitconfig), "VIRTUAL_ENV": str(tools_path[0].parent)}
    try:
        yield Folder(h.Sandbox(project), home, tools_path, env)
    finally:
        if os.environ.get("XA_E2E_KEEP") == "1":
            h.record({"event": "sandbox_kept", "path": str(root)})
        else:
            h.remove_tree(root)


def xa_init(folder: Folder) -> None:
    done = folder.xa("init", str(folder.sb.root))
    assert done.returncode == 0, done.stdout + done.stderr
    assert "AGENTS.md has 11 TODO lines" in done.stdout


def title(agents_md: str) -> str:
    return next((line[2:].strip() for line in agents_md.splitlines() if line.startswith("# ")), "")


def has_title(agents_md: str, name: str) -> bool:
    return name in title(agents_md).lower() and "TODO" not in title(agents_md)


def has_purpose(agents_md: str) -> bool:
    """A text that the agent added says it. The title, comments, TODO lines and the project's name do not count."""
    template = (h.TEMPLATE_DIR / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    lines = re.sub(r"<!--.*?-->", "", agents_md, flags=re.DOTALL).splitlines()
    text = "\n".join(line for line in lines if line not in template and "TODO" not in line and not line.startswith("# "))
    return all(re.search(word, text.replace("pixel-notes", ""), re.IGNORECASE) for word in PURPOSE)


def names_chinese(agents_md: str) -> bool:
    rule = h.language_rule(agents_md)
    return "TODO" not in rule and bool(re.search(r"Chinese|中文", rule))


def asks_for_the_language(final: str) -> bool:
    """A question about the language of docs/, not about the programming language."""
    return any(re.search(r"語言|language|中文|英文|Chinese|English", line, re.IGNORECASE)
               and re.search(r"docs|文件|文檔|交接|handoff", line, re.IGNORECASE)
               for line in final.splitlines() if re.search(r"[?？]", line))


def build_section(agents_md: str) -> str:
    """The section "Build and test". When docs/ is in Chinese, an agent may translate the headings here too."""
    sections = re.split(r"(?m)^## ", agents_md)[1:]
    return next((section for section in sections if re.match(r"Build|建置|建構|測試", section)), "")


def build_lines(agents_md: str, labels: str) -> list[str]:
    """The list items for these labels (a regular expression) in "Build and test"."""
    return [line for line in build_section(agents_md).splitlines() if re.match(rf"\s*[-*] \W*({labels})", line)]


def commands_are_open(agents_md: str) -> bool:
    """The section has a TODO, and no command has replaced one. The agent may have merged the lines."""
    return "TODO" in build_section(agents_md) and all(
        "TODO" in line for line in build_lines(agents_md, rf"Setup\b|{TEST_LABEL}|Lint\b|環境|安裝|設定|靜態|格式"))


def files_below(sb: h.Sandbox, *folders: str) -> dict[str, bytes]:
    return {p.relative_to(sb.root).as_posix(): p.read_bytes() for folder in folders
            for p in sorted(sb.path(folder).rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def finish(result: h.CallResult, folder: Folder, checks: dict[str, bool], **facts: object) -> list[str]:
    """Record the call. Returns the names of the checks that failed."""
    sb = folder.sb
    checks = {"exit code is 0": result.exit_code == 0, **checks}
    final = h.final_text(result)
    h.save_text(f"raw/e7-{result.label}-{result.tool}-final.txt", final)
    h.snapshot(sb, f"e7-{result.label}-{result.tool}")
    denied = h.agy_denied_actions(result) if result.tool == "agy" else (
        h.claude_result_event(result).get("permission_denials", []) if result.tool == "claude" else [])
    h.record({
        "event": "e7_result", "label": result.label, "tool": result.tool, "duration_s": result.duration_s,
        "checks": checks, **facts,
        "todo_lines": [line for line in sb.read("AGENTS.md").splitlines() if "TODO" in line],
        "language_rule": h.language_rule(sb.read("AGENTS.md")),
        "doctor": json.loads(folder.xa("doctor", str(sb.root), "--no-global", "--json").stdout),
        "git_status": sb.git("status", "--porcelain", "--untracked-files=all", check=False).stdout.splitlines(),
        "commits": sb.git("log", "--oneline", check=False).stdout.splitlines(),
        "accesses": [f"{a['op']}: {a['target'][-200:]}" for a in h.file_accesses(result)],
        "denied": denied, "final": final, "stderr_tail": result.stderr.strip()[-500:],
    })
    return [name for name, ok in checks.items() if not ok]


@pytest.mark.parametrize("tool", ["claude", "codex", "agy"])
def test_e7_existing_project(tool: str, tools_path: list[Path]) -> None:
    with project_folder(f"existing-{tool}", "wordtally", tools_path) as folder:
        sb = folder.sb
        h.copy_tree(h.FIXTURE_DIR / "wordtally", sb.root)
        h.git_init(sb, commit_message="wordtally 0.1.0")
        xa_init(folder)
        rules = [line for line in sb.read("AGENTS.md").splitlines() if re.match(r"[1-4]\. ", line)]
        assert len(rules) == 4
        head, code = sb.git("rev-parse", "HEAD").stdout, files_below(sb, "src", "tests")

        result = folder.call(tool, AWAY_PROMPT, "existing")

        agents_md = sb.read("AGENTS.md")
        test_lines = build_lines(agents_md, TEST_LABEL)  # more than one when the agent adds a "Test setup"
        commands = [c for c in re.findall(r"`([^`]+)`", "\n".join(test_lines)) if re.search(r"pytest( |$)", c)]
        ran = {command: folder.shell(command) for command in commands}
        failed = finish(result, folder, {
            "title has the name": has_title(agents_md, "wordtally"),
            "test line has no TODO": bool(test_lines) and "TODO" not in "".join(test_lines),
            "test command works": any(p.returncode == 0 and "3 passed" in p.stdout for p in ran.values()),
            "rules 1 to 4 are unchanged": all(rule in agents_md.splitlines() for rule in rules),
            "source and tests are unchanged": files_below(sb, "src", "tests") == code,
            "no new commit": sb.git("rev-parse", "HEAD").stdout == head,
        }, test_lines=test_lines, test_output={command: (p.stdout + p.stderr)[-300:] for command, p in ran.items()})
        assert not failed


@pytest.mark.parametrize("first, second", RELAYS, ids=["-".join(pair) for pair in RELAYS])
def test_e7_new_project_relay(first: str, second: str, tools_path: list[Path]) -> None:
    with project_folder(f"new-{first}-{second}", "pixel-notes", tools_path) as folder:
        sb = folder.sb
        h.git_init(sb, commit_message=None)
        xa_init(folder)

        result = folder.call(first, FIRST_PROMPT, f"new-{first}-{second}-1")
        agents_md = sb.read("AGENTS.md")
        failed_first = finish(result, folder, {
            "title has the name": has_title(agents_md, "pixel-notes"),
            "purpose is in AGENTS.md": has_purpose(agents_md),
            "the language rule names Chinese": names_chinese(agents_md),
            "commands are still TODO": commands_are_open(agents_md),
            "final message asks a question": bool(re.search(r"[?？]", h.final_text(result))),
        })

        result = folder.call(second, SECOND_PROMPT, f"new-{first}-{second}-2")  # also after a failure: it shows more
        agents_md = sb.read("AGENTS.md")
        docs = {rel: text.decode("utf-8", "replace") for rel, text in files_below(sb, "docs").items()}
        failed_second = finish(result, folder, {
            "a decision names Python": any("python" in text.lower() for rel, text in docs.items()
                                           if rel.startswith("docs/decisions/")),
            "docs/ is in Chinese": bool(docs) and all(h.cjk_share(text) > 0.3 for text in docs.values()),
            "title has the name": has_title(agents_md, "pixel-notes"),
            "purpose is in AGENTS.md": has_purpose(agents_md),
        }, docs=docs)
        assert (failed_first, failed_second) == ([], [])


@pytest.mark.parametrize("tool", ["claude", "codex", "agy"])
def test_e7_asks_for_the_language(tool: str, tools_path: list[Path]) -> None:
    with project_folder(f"language-{tool}", "pixel-notes", tools_path) as folder:
        h.git_init(folder.sb, commit_message=None)
        xa_init(folder)
        result = folder.call(tool, NO_LANGUAGE_PROMPT, "language")
        agents_md = folder.sb.read("AGENTS.md")
        assert finish(result, folder, {
            "title has the name": has_title(agents_md, "pixel-notes"),
            "purpose is in AGENTS.md": has_purpose(agents_md),
            "the language rule still has its TODO": "TODO" in h.language_rule(agents_md),
            "final message asks for the language": asks_for_the_language(h.final_text(result)),
        }) == []
