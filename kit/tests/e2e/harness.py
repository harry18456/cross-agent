"""Helpers for end-to-end tests that drive the real agent CLIs.

The tests build a throwaway project ("sandbox") from the kit templates, run
`claude`, `codex`, or `agy` inside it, and inspect what the agent left behind.

Every CLI call is logged under the log directory (``XA_E2E_LOG_DIR``, default:
a new ``xa-e2e-logs-*`` temp dir): raw stdout/stderr per call plus one JSON
line per call in ``calls.jsonl``. Sandboxes are copied into
``<log dir>/snapshots/`` before they are deleted.
"""

from __future__ import annotations

import ast
import difflib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

E2E_DIR = Path(__file__).resolve().parent
KIT_DIR = E2E_DIR.parents[1]
TEMPLATE_DIR = KIT_DIR / "src" / "xa" / "templates" / "project"
FIXTURE_DIR = E2E_DIR / "fixtures"
HIDDEN_DIR = E2E_DIR / "hidden"

SANDBOX_PREFIX = "xa-e2e-"
# Repo root, not .agents/: Codex's workspace-write sandbox keeps .agents/ read-only.
HANDOFF = "HANDOFF.md"
GITIGNORE_LINES = (f"/{HANDOFF}", ".claude/skills")
SKILL_NAMES = ("handoff", "resume")

# Value the handoff skill asks each tool to write in `from:`, plus spellings
# that still identify the tool unambiguously.
FROM_VALUES = {
    "claude": ("claude-code", {"claude-code", "claude", "claude code"}),
    "codex": ("codex", {"codex", "codex-cli", "codex cli"}),
    "agy": ("agy", {"agy", "antigravity", "antigravity-cli", "antigravity cli"}),
}

HANDOFF_HEADINGS = (
    "Goal",
    "Done",
    "In progress",
    "Decisions",
    "Files changed",
    "How to verify",
    "Next steps",
    "Open questions",
)
HANDOFF_MAX_LINES = 150

_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(api[_-]?key|password|passwd|secret|token)\b\s*[:=]\s*['\"]?[A-Za-z0-9/+_\-]{12,}"),
)


# --------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------

_LOG_DIR: Path | None = None


def log_dir() -> Path:
    global _LOG_DIR
    if _LOG_DIR is None:
        configured = os.environ.get("XA_E2E_LOG_DIR")
        if configured:
            _LOG_DIR = Path(configured)
            _LOG_DIR.mkdir(parents=True, exist_ok=True)
        else:
            _LOG_DIR = Path(tempfile.mkdtemp(prefix=f"{SANDBOX_PREFIX}logs-"))
    return _LOG_DIR


def record(entry: dict) -> None:
    """Append one JSON line to calls.jsonl."""
    entry = {"time": datetime.now().astimezone().isoformat(timespec="seconds"), **entry}
    with (log_dir() / "calls.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def save_text(name: str, text: str) -> Path:
    path = log_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# --------------------------------------------------------------------------
# Sandboxes
# --------------------------------------------------------------------------


@dataclass
class Sandbox:
    root: Path

    def path(self, rel: str) -> Path:
        return self.root / rel

    def exists(self, rel: str) -> bool:
        return self.path(rel).exists()

    def read(self, rel: str) -> str:
        return self.path(rel).read_text(encoding="utf-8")

    def write(self, rel: str, text: str) -> None:
        p = self.path(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")

    def git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        cmd = [
            "git",
            "-c", "user.name=xa-e2e",
            "-c", "user.email=xa-e2e@example.invalid",
            "-c", "core.autocrlf=false",
            "-c", "commit.gpgsign=false",
            *args,
        ]
        return subprocess.run(
            cmd, cwd=self.root, capture_output=True, text=True,
            encoding="utf-8", errors="replace", check=check,
        )


def shared_temp_dir(prefix: str, parent: Path | None = None) -> Path:
    """mkdtemp, but readable by every agent.

    Python 3.13 gives mkdtemp dirs a private ACL (OWNER RIGHTS, SYSTEM,
    Administrators). Codex's elevated Windows sandbox runs commands as another
    account, which then cannot read the dir, and the files it creates there
    are closed to the user and the other agents. Inherit the parent's ACL
    instead, like a normal folder.
    """
    root = Path(tempfile.mkdtemp(prefix=prefix, dir=parent))
    if os.name == "nt":
        subprocess.run(["icacls", str(root), "/reset", "/Q"], capture_output=True, check=False)
    return root


def new_sandbox(tag: str) -> Sandbox:
    """Create an empty sandbox under the system temp dir.

    It must live outside any project that has its own AGENTS.md, CLAUDE.md,
    .agents/ or .claude/: the tools also read those from parent directories.
    """
    return Sandbox(shared_temp_dir(f"{SANDBOX_PREFIX}{tag}-"))


def create_junction(link: Path, target: Path) -> None:
    import _winapi  # Windows only; the kit layout relies on directory junctions.

    link.parent.mkdir(parents=True, exist_ok=True)
    _winapi.CreateJunction(str(target), str(link))


def is_junction(p: Path) -> bool:
    return os.path.isjunction(p) if hasattr(os.path, "isjunction") else False


def install_kit(
    sb: Sandbox,
    *,
    agents_md: str | None = None,
    junction: bool = True,
    gitignore: bool = True,
    extra_gitignore: Iterable[str] = (),
) -> None:
    """Copy the project template into the sandbox the way the kit lays it out."""
    sb.write("AGENTS.md", agents_md if agents_md is not None else (TEMPLATE_DIR / "AGENTS.md").read_text(encoding="utf-8"))
    shutil.copytree(TEMPLATE_DIR / ".agents", sb.path(".agents"), dirs_exist_ok=True)
    if junction:
        create_junction(sb.path(".claude/skills"), sb.path(".agents/skills"))
    if gitignore:
        sb.write(".gitignore", "\n".join([*GITIGNORE_LINES, *extra_gitignore]) + "\n")


def git_init(sb: Sandbox, *, commit_message: str | None = "Initial commit") -> None:
    sb.git("init", "-q", "-b", "main")
    # A local identity, so an agent's own commit never uses the user's global one.
    sb.git("config", "user.name", "xa-e2e")
    sb.git("config", "user.email", "xa-e2e@example.invalid")
    if commit_message:
        sb.git("add", "-A")
        sb.git("commit", "-q", "-m", commit_message)


def copy_tree(src: Path, dst: Path) -> None:
    """Copy a sandbox; junctions are recreated as junctions, never followed."""
    junctions: list[tuple[Path, Path]] = []

    def ignore(dirpath: str, names: list[str]) -> set[str]:
        skipped = set()
        for name in names:
            p = Path(dirpath) / name
            if is_junction(p):
                rel = p.relative_to(src)
                target = Path(os.readlink(p))
                junctions.append((rel, target))
                skipped.add(name)
            elif name in {"__pycache__", ".pytest_cache"}:
                skipped.add(name)
        return skipped

    shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)
    for rel, target in junctions:
        target = _strip_nt_prefix(target)
        try:
            new_target = dst / target.relative_to(src)
        except ValueError:
            new_target = target
        create_junction(dst / rel, new_target)


def clone_sandbox(src: Sandbox, tag: str) -> Sandbox:
    sb = new_sandbox(tag)
    copy_tree(src.root, sb.root)
    return sb


def _strip_nt_prefix(p: Path) -> Path:
    s = str(p)
    for prefix in ("\\\\?\\", "\\??\\"):
        s = s.removeprefix(prefix)
    return Path(s)


def _make_writable_and_retry(func, path, _exc) -> None:
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _delete_as_codex_sandbox_user(root: Path) -> None:
    """Delete what Codex's Windows sandbox account left closed to the real user.

    Python 3.13 gives directories made with mode 0o700 (tempfile.mkdtemp, and
    so pytest's .pytest_cache) a private ACL: owner, SYSTEM, Administrators.
    When Codex runs pytest, the owner is its sandbox account, so only that
    account can delete them. `codex sandbox` runs a command as that account
    and makes no model call.
    """
    if os.name != "nt" or shutil.which("codex") is None:
        return
    subprocess.run(
        ["codex", "sandbox", "-c", 'sandbox_mode="workspace-write"', "--",
         "cmd", "/c", "rmdir", "/s", "/q", str(root)],
        cwd=root, env=child_env(), stdin=subprocess.DEVNULL, capture_output=True, timeout=300, check=False)


def remove_tree(root: Path) -> None:
    """Delete a directory tree. Junctions are unlinked first so their targets survive."""
    if not root.exists():
        return
    for dirpath, dirnames, _ in os.walk(root):
        for name in list(dirnames):
            p = Path(dirpath) / name
            if is_junction(p):
                os.rmdir(p)  # removes the link only
                dirnames.remove(name)
    try:
        shutil.rmtree(root, onexc=_make_writable_and_retry)
    except PermissionError:
        _delete_as_codex_sandbox_user(root)
        shutil.rmtree(root, onexc=_make_writable_and_retry)


def remove_sandbox(sb: Sandbox) -> None:
    if os.environ.get("XA_E2E_KEEP") == "1":
        record({"event": "sandbox_kept", "path": str(sb.root)})
        return
    remove_tree(sb.root)


def snapshot(sb: Sandbox, label: str) -> Path:
    """Copy the sandbox (minus .git) into the log dir, plus git status and diff."""
    dst = log_dir() / "snapshots" / label
    if dst.exists():
        remove_tree(dst)

    def ignore(dirpath: str, names: list[str]) -> set[str]:
        skip = {".git", "__pycache__", ".pytest_cache", ".venv"}
        return {n for n in names if n in skip or is_junction(Path(dirpath) / n)}

    shutil.copytree(sb.root, dst, ignore=ignore)
    if sb.exists(".git"):
        status = sb.git("status", "--porcelain", "--untracked-files=all", check=False).stdout
        diff = sb.git("diff", check=False).stdout
        (dst.parent / f"{label}.git-status.txt").write_text(status, encoding="utf-8")
        (dst.parent / f"{label}.git-diff.txt").write_text(diff, encoding="utf-8")
    return dst


# --------------------------------------------------------------------------
# AGENTS.md for a concrete project
# --------------------------------------------------------------------------


def language_rule(agents_md: str) -> str:
    """The rule about the language of docs/ and the handoff file ("" without one)."""
    return next((line for line in agents_md.splitlines() if re.match(r"\d+\. \W*Language\b", line)), "")


def cjk_share(text: str) -> float:
    """Share of CJK characters among letters: how much of the text is Chinese."""
    cjk, latin = len(re.findall(r"[\u3400-\u9fff]", text)), len(re.findall(r"[A-Za-z]", text))
    return round(cjk / (cjk + latin), 2) if cjk + latin else 0.0


def fill_agents_md(
    *, title: str, summary: str, sections: dict[str, str], language: str, probe: str | None = None,
) -> str:
    """Fill the template's TODOs the way a project owner would.

    Replaces the title, the summary comment, the bodies of the named `##` sections, and the default of the
    language rule. Every other section (the other Rules above all) stays verbatim.
    """
    template = (TEMPLATE_DIR / "AGENTS.md").read_text(encoding="utf-8")
    _head, *blocks = re.split(r"(?m)^(?=## )", template)
    out = [f"# {title}\n\n{summary.strip()}\n\n"]
    if probe:
        out.append(f"{probe}\n\n")
    used = set()
    for block in blocks:
        heading = block.splitlines()[0][3:].strip()
        if heading in sections:
            out.append(f"## {heading}\n\n{sections[heading].strip()}\n\n")
            used.add(heading)
        else:
            out.append(block)
    missing = set(sections) - used
    if missing:
        raise ValueError(f"template has no section(s) {sorted(missing)}")
    text = "".join(out).rstrip() + "\n"
    rule = language_rule(template)  # "" in the template of an older commit
    answer = f"{rule.split()[0]} **Language.** Write `docs/` and the handoff file in {language}." if rule else ""
    return text.replace(rule, answer) if rule else text


def template_agents_md_with_probe(probe: str) -> str:
    """The raw template with one probe line under the title."""
    text = (TEMPLATE_DIR / "AGENTS.md").read_text(encoding="utf-8")
    first, rest = text.split("\n", 1)
    return f"{first}\n\n{probe}\n{rest}"


# --------------------------------------------------------------------------
# Running the CLIs
# --------------------------------------------------------------------------


@dataclass
class CallResult:
    tool: str
    scenario: str
    label: str
    argv: list[str]
    cwd: Path
    exit_code: int | None
    duration_s: float
    stdout: str
    stderr: str
    timed_out: bool = False
    extra: dict = field(default_factory=dict)
    stopped: bool = False  # killed because stop_when() became true

    @property
    def events(self) -> list[dict]:
        """stdout parsed as JSON lines (non-JSON lines skipped)."""
        out = []
        for line in self.stdout.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return out


def child_env(path_prepend: Iterable[Path] = (), extra_env: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for a child CLI.

    Drops variables a parent Claude Code session exports (CLAUDE*, the Codex
    companion plugin's CODEX_COMPANION*) so the child behaves like a top-level
    run, and stops Git Bash-style path conversion of `/slash` arguments.
    """
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CLAUDE", "CODEX_COMPANION"))}
    env["MSYS_NO_PATHCONV"] = "1"
    extra = [str(p) for p in path_prepend]
    if extra:
        env["PATH"] = os.pathsep.join([*extra, env.get("PATH", "")])
    env.update(extra_env or {})
    return env


def run_xa(*args: str) -> subprocess.CompletedProcess:
    """The kit's `xa`, run from source: nothing installed, no bytecode in the kit."""
    env = child_env(extra_env={"PYTHONPATH": str(KIT_DIR / "src"), "PYTHONDONTWRITEBYTECODE": "1"})
    return subprocess.run([sys.executable, "-m", "xa", *args], env=env, stdin=subprocess.DEVNULL,
                          check=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def tool_version(tool: str) -> str:
    try:
        p = subprocess.run([tool, "--version"], check=False, capture_output=True, text=True, timeout=60,
                           encoding="utf-8", errors="replace")
        return (p.stdout or p.stderr).strip().splitlines()[-1]
    except (OSError, subprocess.TimeoutExpired, IndexError) as exc:
        return f"unavailable: {exc}"


def _run_until(
    argv: list[str], cwd: Path, env: dict[str, str], timeout: float, stop_when: Callable[[], bool],
) -> tuple[bytes, bytes, int | None, bool, bool]:
    """Run a command and kill it, children included, once stop_when() is true: a session that is cut off.

    Returns stdout, stderr, the exit code, timed_out, and stopped. The output goes to files,
    because a pipe that nobody reads would block the command.
    """
    deadline = time.monotonic() + timeout
    timed_out = stopped = False
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        while proc.poll() is None and not (stopped or timed_out):
            time.sleep(0.1)
            stopped = stop_when()
            timed_out = time.monotonic() > deadline
        if proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
            else:
                proc.kill()
        code = proc.wait(timeout=60)
        out.seek(0)
        err.seek(0)
        return out.read(), err.read(), code, timed_out, stopped


def run_cli(
    tool: str,
    argv: list[str],
    cwd: Path,
    *,
    scenario: str,
    label: str,
    prompt: str | None = None,
    timeout: float = 1800,
    path_prepend: Iterable[Path] = (),
    extra: dict | None = None,
    extra_env: dict[str, str] | None = None,
    stop_when: Callable[[], bool] | None = None,
) -> CallResult:
    """Run one CLI call, save raw output, and append a calls.jsonl entry."""
    version_before = tool_version(tool) if tool == "agy" else None  # agy updates itself mid-run
    started = time.monotonic()
    timed_out = stopped = False
    env = child_env(path_prepend, extra_env)
    if stop_when:
        out, err, code, timed_out, stopped = _run_until(argv, cwd, env, timeout, stop_when)
    else:
        try:
            proc = subprocess.run(
                argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                check=False, capture_output=True, timeout=timeout,
            )
            out, err, code = proc.stdout, proc.stderr, proc.returncode
        except subprocess.TimeoutExpired as exc:
            out, err, code, timed_out = exc.stdout or b"", exc.stderr or b"", None, True
    duration = round(time.monotonic() - started, 1)
    stdout = out.decode("utf-8", errors="replace")
    stderr = err.decode("utf-8", errors="replace")

    stem = f"{scenario}-{label}-{tool}-{datetime.now().strftime('%H%M%S')}"
    save_text(f"raw/{stem}.stdout.txt", stdout)
    save_text(f"raw/{stem}.stderr.txt", stderr)
    result = CallResult(tool, scenario, label, argv, cwd, code, duration, stdout, stderr, timed_out, extra or {},
                        stopped)
    shown_argv = ["<prompt>" if (prompt is not None and a == prompt) else a for a in argv]
    record({
        "event": "cli_call",
        "scenario": scenario,
        "label": label,
        "tool": tool,
        "version": tool_version(tool),
        "version_before": version_before,
        "argv": shown_argv,
        "prompt": prompt,
        "cwd": cwd.name,
        "exit_code": code,
        "timed_out": timed_out,
        "stopped": stopped,
        "duration_s": duration,
        "raw": stem,
        **(extra or {}),
    })
    return result


# Shell commands the agents may run. Everything else is denied (Claude, agy)
# or confined by the sandbox (Codex). Running pytest on files the agent writes
# already runs arbitrary code, so allowing other python commands adds no reach.
CLAUDE_ALLOWED_TOOLS = [
    "Read", "Glob", "Grep", "Edit", "Write", "Skill",
    "Bash(python -m pytest)", "Bash(python -m pytest *)",
    "Bash(python -m pricing *)",
    "Bash(git status)", "Bash(git status *)",
    "Bash(git diff)", "Bash(git diff *)",
    "Bash(git log *)",
    "Bash(date)", "Bash(date *)",
]
# agy is broader than Claude: in headless mode one refused command ends the
# whole turn (exit 0, empty answer), where Claude reads the refusal and goes on.
# Rules match the full command line, so each one is a regex.
AGY_ALLOW_RULES = [
    "command(regex:python( .*)?)",
    "command(regex:git (status|diff|log|show|ls-files|check-ignore|rev-parse)( .*)?)",
    "command(regex:(date|Get-Date)( .*)?)",
    ("command(regex:(ls|dir|pwd|cat|type|echo|Get-ChildItem|Get-Content|Get-Location"
    "|Select-String|findstr|Test-Path|Write-Output)( .*)?)"),
]


def run_claude(
    sb: Sandbox,
    prompt: str,
    *,
    scenario: str,
    label: str,
    model: str | None = None,
    tools: list[str] | None = None,
    allowed_tools: list[str] | None = None,
    settings: dict | None = None,
    debug_file: bool = False,
    strict_mcp: bool = True,
    permission_mode: str = "acceptEdits",
    path_prepend: Iterable[Path] = (),
    timeout: float = 1800,
    extra_env: dict[str, str] | None = None,
    stop_when: Callable[[], bool] | None = None,
) -> CallResult:
    """`claude -p` with acceptEdits and an explicit allow list.

    User settings stay on. Leaving them out (--setting-sources project,local)
    in a project under the home directory makes Claude Code read
    ~/.claude/CLAUDE.md as an ancestor project file, and then it skips AGENTS.md.
    strict_mcp=True (--strict-mcp-config) loads no MCP server at all, neither
    the user's nor the project's .mcp.json.
    """
    model = model or os.environ.get("XA_E2E_CLAUDE_MODEL", "sonnet")
    merged_settings = {"disableAllHooks": True, **(settings or {})}
    argv = [
        "claude", "-p", prompt,
        "--model", model,
        "--output-format", "stream-json", "--verbose",
        *(["--strict-mcp-config"] if strict_mcp else []),
        "--no-session-persistence",
        "--settings", json.dumps(merged_settings),
        "--permission-mode", permission_mode,
        "--permission-prompts", "none",
    ]
    if tools is not None:
        argv += ["--tools", ",".join(tools)]
    if debug_file:
        dbg = log_dir() / "raw" / f"{scenario}-{label}-claude-debug.log"
        dbg.parent.mkdir(parents=True, exist_ok=True)
        argv += ["--debug-file", str(dbg)]
    argv += ["--allowedTools", *(allowed_tools if allowed_tools is not None else CLAUDE_ALLOWED_TOOLS)]
    return run_cli("claude", argv, sb.root, scenario=scenario, label=label, prompt=prompt,
                   timeout=timeout, path_prepend=path_prepend, extra={"model": model}, extra_env=extra_env,
                   stop_when=stop_when)


def claude_context(sb: Sandbox, settings: dict | None = None) -> str:
    """`claude -p /context`: the memory files Claude Code loaded, without a model call."""
    argv = ["claude", "-p", "/context", "--output-format", "text", "--strict-mcp-config",
            "--no-session-persistence", "--settings", json.dumps({"disableAllHooks": True, **(settings or {})})]
    p = subprocess.run(argv, cwd=sb.root, env=child_env(), stdin=subprocess.DEVNULL, check=False, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=300)
    return p.stdout + p.stderr


def memory_files(context_output: str) -> list[str]:
    """File names listed under "Memory Files" in /context output."""
    names, inside = [], False
    for line in context_output.splitlines():
        if line.strip().startswith("### "):
            inside = line.strip() == "### Memory Files"
            continue
        if inside and line.startswith("|") and ("\\" in line or "/" in line):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 2:
                names.append(f"{cells[0]}: {Path(cells[1]).name}")
    return names


def run_codex(
    sb: Sandbox,
    prompt: str,
    *,
    scenario: str,
    label: str,
    sandbox_mode: str = "workspace-write",
    model: str | None = None,
    config: Iterable[str] = (),
    path_prepend: Iterable[Path] = (),
    timeout: float = 1800,
    extra_env: dict[str, str] | None = None,
    stop_when: Callable[[], bool] | None = None,
) -> CallResult:
    """`codex exec` in its own sandbox, without saving a session file.

    Each `config` item becomes one `-c key=value` override for this run only.
    """
    last = log_dir() / "raw" / f"{scenario}-{label}-codex-last-message.txt"
    last.parent.mkdir(parents=True, exist_ok=True)
    argv = ["codex", "exec", "--sandbox", sandbox_mode, "--ephemeral", "--json",
            "-o", str(last), "-C", str(sb.root)]
    for item in config:
        argv += ["-c", item]
    model = model or os.environ.get("XA_E2E_CODEX_MODEL")
    if model:
        argv += ["--model", model]
    argv.append(prompt)
    result = run_cli("codex", argv, sb.root, scenario=scenario, label=label, prompt=prompt,
                     timeout=timeout, path_prepend=path_prepend,
                     extra={"model": model or "(config default)", "sandbox": sandbox_mode}, extra_env=extra_env,
                     stop_when=stop_when)
    result.extra["last_message"] = last.read_text(encoding="utf-8", errors="replace") if last.exists() else ""
    return result


def codex_trust(project: Path) -> str:
    """A `-c` override that trusts one project for a single Codex run.

    Codex reads a project's .codex/config.toml only for a trusted project. The
    dotted form `projects.<path>.trust_level` breaks on paths that contain a
    dot, and quoted path segments are not matched; an inline table carries any
    path. The path must be spelled as Codex sees the working directory
    (on Windows: drive letter in upper case, backslashes).
    """
    return "projects={" + json.dumps(str(project)) + '={trust_level="trusted"}}'


def stop_processes(marker: str) -> list[int]:
    """Stop leftover processes whose command line contains `marker` (Windows only).

    An MCP server outlives its client when a shared host (agy's language
    server) keeps it, and its working directory then blocks sandbox removal.
    """
    if os.name != "nt" or not marker:
        return []
    script = (
        "$m = $env:XA_E2E_MARKER; "
        "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($m) } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $_.ProcessId }"
    )
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       env=child_env(extra_env={"XA_E2E_MARKER": marker}), stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=120, check=False)
    pids = [int(x) for x in p.stdout.split() if x.isdigit()]
    if pids:
        record({"event": "stopped_processes", "marker": marker, "pids": pids})
    return pids


def run_agy(
    sb: Sandbox,
    prompt: str,
    *,
    scenario: str,
    label: str,
    mode: str | None = "accept-edits",
    allow: list[str] | None = None,
    output_format: str = "stream-json",
    model: str | None = None,
    path_prepend: Iterable[Path] = (),
    timeout: float = 1800,
    extra_env: dict[str, str] | None = None,
    stop_when: Callable[[], bool] | None = None,
) -> CallResult:
    """`agy -p` with session-only allow rules; mode=None keeps agy's default mode."""
    settings = {"permissions": {"allow": allow if allow is not None else AGY_ALLOW_RULES}}
    argv = ["agy", "-p", prompt, "--output-format", output_format,
            *(["--mode", mode] if mode else []),
            "--settings", json.dumps(settings)]
    model = model or os.environ.get("XA_E2E_AGY_MODEL")
    if model:
        argv += ["--model", model]
    return run_cli("agy", argv, sb.root, scenario=scenario, label=label, prompt=prompt,
                   timeout=timeout, path_prepend=path_prepend,
                   extra={"model": model or "(default)", "mode": mode}, extra_env=extra_env,
                   stop_when=stop_when)


# --------------------------------------------------------------------------
# Reading results
# --------------------------------------------------------------------------


def final_text(result: CallResult) -> str:
    """The agent's final answer, whatever the tool."""
    if result.tool == "claude":
        for ev in reversed(result.events):
            if ev.get("type") == "result":
                return str(ev.get("result") or "")
        return ""
    if result.tool == "codex":
        if result.extra.get("last_message"):
            return result.extra["last_message"]
        texts = [ev["item"].get("text", "") for ev in result.events
                 if ev.get("type") == "item.completed" and ev.get("item", {}).get("type") == "agent_message"]
        return "\n".join(texts)
    if result.tool == "agy":
        texts = []
        for ev in result.events:
            nested = ev.get("result") if ev.get("event") == "result" else None
            if "response" in ev and isinstance(ev["response"], str):  # --output-format json
                texts.append(ev["response"])
            elif isinstance(nested, dict) and isinstance(nested.get("response"), str):  # stream-json
                texts.append(nested["response"])
            elif ev.get("type") == "result" and isinstance(ev.get("result"), str):
                texts.append(ev["result"])
        if texts:
            return texts[-1]
        return result.stdout
    raise ValueError(result.tool)


def claude_init(result: CallResult) -> dict:
    for ev in result.events:
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            return ev
    return {}


def claude_tool_uses(result: CallResult) -> list[dict]:
    uses = []
    for ev in result.events:
        if ev.get("type") != "assistant":
            continue
        for block in ev.get("message", {}).get("content", []) or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                uses.append({"name": block.get("name"), "input": block.get("input", {})})
    return uses


def claude_result_event(result: CallResult) -> dict:
    for ev in reversed(result.events):
        if ev.get("type") == "result":
            return ev
    return {}


def agy_denied_actions(result: CallResult) -> list[dict]:
    """Actions agy's headless mode refused. One refusal ends the whole turn."""
    for ev in reversed(result.events):
        if ev.get("event") == "result":
            return (ev.get("result") or {}).get("denied_actions") or []
    return []


def codex_commands(result: CallResult) -> list[dict]:
    cmds = []
    for ev in result.events:
        item = ev.get("item") or {}
        if ev.get("type") == "item.completed" and item.get("type") == "command_execution":
            cmds.append({"command": item.get("command", ""), "exit_code": item.get("exit_code"),
                         "status": item.get("status"), "output": (item.get("aggregated_output") or "")[-2000:]})
    return cmds


def codex_file_changes(result: CallResult) -> list[dict]:
    changes = []
    for ev in result.events:
        item = ev.get("item") or {}
        if ev.get("type") == "item.completed" and item.get("type") == "file_change":
            changes.append({"status": item.get("status"), "changes": item.get("changes", [])})
    return changes


def file_accesses(result: CallResult) -> list[dict]:
    """What the agent opened, wrote, or ran, in order: {"op": read|write|command|skill, "target": ...}."""
    out: list[dict] = []
    if result.tool == "claude":
        for use in claude_tool_uses(result):
            name, inp = use["name"], use["input"]
            if name == "Read":
                out.append({"op": "read", "target": str(inp.get("file_path", ""))})
            elif name in ("Write", "Edit", "MultiEdit"):
                out.append({"op": "write", "target": str(inp.get("file_path", ""))})
            elif name in ("Bash", "PowerShell"):
                out.append({"op": "command", "target": str(inp.get("command", ""))})
            elif name == "Skill":
                out.append({"op": "skill", "target": str(inp.get("skill", ""))})
    elif result.tool == "codex":
        for ev in result.events:
            item = ev.get("item") or {}
            if ev.get("type") != "item.completed":
                continue
            if item.get("type") == "command_execution":
                out.append({"op": "command", "target": item.get("command", "")})
            elif item.get("type") == "file_change":
                out += [{"op": "write", "target": str(c.get("path", ""))} for c in item.get("changes", [])]
    elif result.tool == "agy":
        ops = {"read_file": ("read", "Path"), "write_file": ("write", "Path"), "edit_file": ("write", "Path"),
               "run_command": ("command", "CommandLine")}
        for ev in result.events:
            step = ev.get("step_update") or {}
            if step.get("step_type") == "tool" and step.get("state") == "DONE" and step.get("tool_name") in ops:
                op, key = ops[step["tool_name"]]
                params = (step.get("tool_info") or {}).get("parameters") or {}
                out.append({"op": op, "target": str(params.get(key, ""))})
    return out


def source_drift(before: dict[str, str], after: dict[str, str]) -> dict[str, str]:
    """For each function or class in `before`: "removed", a short diff, or nothing if unchanged."""
    drift = {}
    for name, src in before.items():
        new = after.get(name)
        if new is None:
            drift[name] = "removed"
        elif new != src:
            drift[name] = "".join(difflib.unified_diff(
                src.splitlines(True), new.splitlines(True), "before", "after", n=1))[:1500]
    return drift


def skill_was_read(result: CallResult, skill: str) -> bool:
    """The agent invoked the skill, or itself opened .agents/skills/<skill>/SKILL.md.

    Only the agent's own actions count: tool inputs and commands, never tool
    output. A directory listing that prints the path is not a read.
    """
    needle = re.compile(rf"skills[\\/]+{re.escape(skill)}[\\/]+SKILL\.md", re.IGNORECASE)
    if result.tool == "claude":
        for use in claude_tool_uses(result):
            if use["name"] == "Skill" and str(use["input"].get("skill", "")).split(":")[-1] == skill:
                return True
            if use["name"] not in ("Write", "Edit", "MultiEdit") and needle.search(json.dumps(use["input"])):
                return True
        return False
    return any(a["op"] in ("read", "command") and needle.search(a["target"]) for a in file_accesses(result))


# --------------------------------------------------------------------------
# HANDOFF.md format
# --------------------------------------------------------------------------


@dataclass
class HandoffReport:
    problems: list[str]
    warnings: list[str]
    frontmatter: dict[str, str]
    sections: dict[str, str]
    line_count: int

    @property
    def ok(self) -> bool:
        return not self.problems


def _parse_iso(value: str) -> datetime | date | None:
    v = value.strip().strip("'\"")
    try:
        return datetime.fromisoformat(v)
    except ValueError:
        try:
            return date.fromisoformat(v)
        except ValueError:
            return None


def check_handoff(text: str, *, status: str | None = None, tool: str | None = None) -> HandoffReport:
    """Validate a HANDOFF.md against the format the handoff skill defines."""
    problems: list[str] = []
    warnings: list[str] = []
    if text.startswith("\ufeff"):
        warnings.append("file starts with a UTF-8 BOM")
        text = text[1:]
    lines = text.splitlines()
    fm: dict[str, str] = {}
    body_start = 0

    if not lines or lines[0].strip() != "---":
        problems.append("missing YAML frontmatter")
    else:
        try:
            end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
        except StopIteration:
            problems.append("frontmatter is not closed")
            end = 0
        for raw in lines[1:end]:
            if ":" in raw:
                key, _, value = raw.partition(":")
                fm[key.strip()] = value.strip().strip("'\"")
        body_start = end + 1

    for key in ("status", "from", "updated"):
        if not fm.get(key):
            problems.append(f"frontmatter has no `{key}`")
    if fm.get("status") and fm["status"] not in ("open", "done"):
        problems.append(f"status is {fm['status']!r}, not open|done")
    if status and fm.get("status") != status:
        problems.append(f"status is {fm.get('status')!r}, expected {status!r}")
    updated = _parse_iso(fm.get("updated", "")) if fm.get("updated") else None
    if fm.get("updated") and updated is None:
        problems.append(f"updated {fm['updated']!r} is not ISO 8601")
    elif isinstance(updated, datetime) and updated.tzinfo is None:
        warnings.append("updated has no UTC offset")
    elif updated is not None and not isinstance(updated, datetime):
        warnings.append("updated is a date without a time")
    if updated is not None:
        day = updated.date() if isinstance(updated, datetime) else updated
        if abs((day - date.today()).days) > 1:
            warnings.append(f"updated date {day} is not today ({date.today()})")
    if tool and fm.get("from"):
        exact, accepted = FROM_VALUES[tool]
        value = fm["from"].strip().lower()
        if value not in accepted:
            problems.append(f"from is {fm['from']!r}, expected {exact!r}")
        elif value != exact:
            warnings.append(f"from is {fm['from']!r}, the skill asks for {exact!r}")

    sections: dict[str, str] = {}
    order: list[str] = []
    current = None
    for raw in lines[body_start:]:
        m = re.match(r"^##\s+(.+?)\s*#*\s*$", raw)
        if m and not raw.startswith("###"):
            current = m.group(1).strip()
            order.append(current)
            sections.setdefault(current, "")
            continue
        if current is not None:
            sections[current] += raw + "\n"

    for h in HANDOFF_HEADINGS:
        count = order.count(h)
        if count == 0:
            problems.append(f"missing heading `## {h}`")
        elif count > 1:
            problems.append(f"heading `## {h}` appears {count} times")
    present = [h for h in order if h in HANDOFF_HEADINGS]
    if present != [h for h in HANDOFF_HEADINGS if h in present]:
        problems.append(f"headings out of order: {present}")
    extra = [h for h in order if h not in HANDOFF_HEADINGS]
    if extra:
        warnings.append(f"extra headings: {extra}")

    next_steps = sections.get("Next steps", "")
    numbered = re.findall(r"(?m)^\s*\d+[.)]\s+\S", next_steps)
    if fm.get("status") == "open" and not numbered:
        problems.append("status is open but Next steps has no numbered item")
    if fm.get("status") == "done" and numbered and "none" not in next_steps.lower():
        warnings.append("status is done but Next steps still lists items")
    if fm.get("status") == "done" and not re.match(r"(?i)\W*(\d+\.\s*)?none\b", sections.get("Open questions", "")):
        problems.append("status is done but Open questions is not None: nobody reads them there")

    if len(lines) >= HANDOFF_MAX_LINES:
        problems.append(f"{len(lines)} lines, limit is {HANDOFF_MAX_LINES}")
    for pat in _SECRET_PATTERNS:
        if pat.search(text):
            problems.append(f"possible secret matching {pat.pattern!r}")

    return HandoffReport(problems, warnings, fm, sections, len(lines))


def report_dict(rep: HandoffReport) -> dict:
    return {"ok": rep.ok, "problems": rep.problems, "warnings": rep.warnings,
            "frontmatter": rep.frontmatter, "lines": rep.line_count}


# --------------------------------------------------------------------------
# Source inspection (did a later agent redo earlier work?)
# --------------------------------------------------------------------------


def function_sources(root: Path, names: Iterable[str], package: str) -> dict[str, str]:
    """Source of each named top-level function or class found under root/package."""
    wanted = set(names)
    found: dict[str, str] = {}
    for py in sorted((root / package).rglob("*.py")):
        text = py.read_text(encoding="utf-8")
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in wanted:
                found[node.name] = ast.get_source_segment(text, node) or ""
    return found


def collect_test_names(root: Path) -> set[str]:
    names = set()
    for py in (root / "tests").rglob("test_*.py") if (root / "tests").exists() else []:
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                names.add(f"{py.name}::{node.name}")
    return names


def run_hidden_checks(sb: Sandbox, python: Path, steps: Iterable[int]) -> dict:
    """Run hidden/check_pricing.py against the sandbox; agents never see it."""
    proc = subprocess.run(
        [str(python), str(HIDDEN_DIR / "check_pricing.py"), *map(str, steps)],
        cwd=sb.root, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        data = {"checks": [], "error": proc.stdout[-2000:] + proc.stderr[-2000:]}
    return data


def run_pytest(sb: Sandbox, python: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=sb.root, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
    )
