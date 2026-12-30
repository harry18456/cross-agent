"""Command-line entry point: argument parsing and dispatch only."""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
from pathlib import Path

from xa import __version__
from xa.fsutil import XaError, expand_home
from xa.homes import UserDirs, user_dirs
from xa.output import say

HOME_HELP = "home directory to use (default: $XA_HOME, then your real home)"


def build_parser() -> argparse.ArgumentParser:
    # --home is accepted before or after the command name.
    home_opt = argparse.ArgumentParser(add_help=False)
    home_opt.add_argument("--home", metavar="DIR", default=argparse.SUPPRESS, help=HOME_HELP)

    parser = argparse.ArgumentParser(
        prog="xa",
        description="Share instructions, skills and MCP settings across Claude Code, "
        "Codex CLI, agy and Copilot CLI.",
    )
    parser.add_argument("--version", action="version", version=f"xa {__version__}")
    parser.add_argument("--home", metavar="DIR", default=None, help=HOME_HELP)
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    commands.required = True

    p = commands.add_parser("init", parents=[home_opt], help="add the shared project layout")
    p.add_argument("path", nargs="?", default=".", metavar="PATH")
    p.add_argument("--dry-run", action="store_true", help="show what would change; write nothing")

    commands.add_parser("guide", parents=[home_opt], help="print the steps for an agent to fill in AGENTS.md with you")

    p = commands.add_parser("link", parents=[home_opt], help="make .claude/skills and .agents/skills one folder")
    p.add_argument("path", nargs="?", default=".", metavar="PATH")
    p.add_argument("--migrate", action="store_true", help="move existing .claude/skills content first")
    p.add_argument("--dry-run", action="store_true", help="show what would change; write nothing")

    p = commands.add_parser("doctor", parents=[home_opt], help="check the project and user setup")
    p.add_argument("path", nargs="?", default=".", metavar="PATH")
    p.add_argument("--no-global", action="store_true", help="skip user-level checks")
    p.add_argument("--json", action="store_true", help="print findings as a JSON array")

    p = commands.add_parser("sync", parents=[home_opt], help="copy shared instructions to every tool")
    p.add_argument("--source", metavar="FILE", help="default: ~/.agents/instructions/shared.md")
    p.add_argument("--only", metavar="LIST", help="comma list of: claude,codex,agy,copilot")
    p.add_argument("--dry-run", action="store_true", help="print diffs; write nothing")
    p.add_argument("--check", action="store_true", help="exit 1 if any target is out of date")
    p.add_argument("--remove", action="store_true", help="remove what xa sync generated")

    p = commands.add_parser("skills", parents=[home_opt], help="user-level skills across tools")
    actions = p.add_subparsers(dest="skills_command", metavar="ACTION")
    actions.required = True
    s = actions.add_parser("status", parents=[home_opt], help="list skills in every tool directory")
    s.add_argument("--json", action="store_true", help="print JSON")
    for name, text in (
        ("share", "move a Claude skill to ~/.agents/skills and link it back"),
        ("unshare", "undo share: move the skill back to ~/.claude/skills (or $CLAUDE_CONFIG_DIR/skills)"),
        ("link", "link a ~/.agents/skills skill into ~/.claude/skills (or $CLAUDE_CONFIG_DIR/skills)"),
    ):
        s = actions.add_parser(name, parents=[home_opt], help=text)
        s.add_argument("name", metavar="NAME")
        s.add_argument("--dry-run", action="store_true", help="show what would change; write nothing")

    p = commands.add_parser("mcp", parents=[home_opt], help="give every tool the same project MCP servers")
    p.add_argument("path", nargs="?", default=".", metavar="PATH")
    one = p.add_mutually_exclusive_group()
    one.add_argument("--check", action="store_true", help="exit 1 if generated files are out of date")
    one.add_argument(
        "--from",
        dest="winner",
        choices=("claude", "codex", "agy"),
        help="whose definition wins where they differ; codex and agy also add their servers to .mcp.json",
    )
    p.add_argument("--dry-run", action="store_true", help="print diffs; write nothing")
    p.add_argument(
        "--prune", action="store_true", help="delete servers in .agents/mcp_config.json that .mcp.json does not have"
    )
    p.add_argument("--show-secrets", action="store_true", help="show env and headers values in diffs")

    p = commands.add_parser("hook", parents=[home_opt], help="commands for a tool's hooks to run")
    actions = p.add_subparsers(dest="hook_command", metavar="ACTION")
    actions.required = True
    s = actions.add_parser(
        "session-start", parents=[home_opt], help="print a line for an open handoff and for skills not linked yet"
    )
    s.add_argument("path", nargs="?", default=".", metavar="PATH")
    s.add_argument("--agent", choices=("claude",), help="also check that this tool can see the project skills")
    s.add_argument("--resume-skill", metavar="NAME", help="skill the user can type to continue an open handoff")
    return parser


def resolve_home(value: str | None) -> Path:
    raw = value or os.environ.get("XA_HOME") or str(Path.home())
    home = Path(os.path.abspath(os.path.expanduser(raw)))
    if not home.is_dir():
        raise XaError(f"home directory {raw} does not exist")
    return home


def home_is_explicit(value: str | None) -> bool:
    """--home or XA_HOME: then CLAUDE_CONFIG_DIR (in the environment or in settings.json), CODEX_HOME
    and COPILOT_HOME are ignored."""
    return bool(value or os.environ.get("XA_HOME"))


def _project(args: argparse.Namespace) -> Path:
    return Path(os.path.abspath(args.path))


def _dispatch(args: argparse.Namespace, dirs: UserDirs) -> int:
    home = dirs.home
    if args.command == "init":
        from xa.project import run_init

        return run_init(home, _project(args), dry_run=args.dry_run, dirs=dirs)
    if args.command == "guide":
        from xa.guide import run_guide

        return run_guide()
    if args.command == "link":
        from xa.project import run_link

        return run_link(home, _project(args), migrate=args.migrate, dry_run=args.dry_run, dirs=dirs)
    if args.command == "doctor":
        from xa.doctor import run_doctor

        return run_doctor(home, _project(args), no_global=args.no_global, as_json=args.json, dirs=dirs)
    if args.command == "sync":
        from xa.sync import run_sync

        source = expand_home(args.source, home) if args.source else None
        return run_sync(
            home, source, args.only, dry_run=args.dry_run, check=args.check, remove=args.remove, dirs=dirs
        )
    if args.command == "skills":
        from xa import skills

        if args.skills_command == "status":
            return skills.run_status(dirs, as_json=args.json)
        handler = {"share": skills.share, "unshare": skills.unshare, "link": skills.link}
        return handler[args.skills_command](dirs, args.name, dry_run=args.dry_run)
    from xa.mcp import run_mcp

    return run_mcp(
        home,
        _project(args),
        check=args.check,
        dry_run=args.dry_run,
        prune=args.prune,
        show_secrets=args.show_secrets,
        dirs=dirs,
        winner=args.winner,
    )


def _safe_streams() -> None:
    """Never crash on characters the console encoding cannot show."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            with contextlib.suppress(ValueError, OSError):
                reconfigure(errors="backslashreplace")


def main(argv: list[str] | None = None) -> int:
    _safe_streams()
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # --help, --version and usage errors
        return exc.code if isinstance(exc.code, int) else 0
    try:
        if args.command == "hook":  # before anything reads the home folder or user settings, which can fail
            from xa.hook import run_session_start

            return run_session_start(args.path, agent=args.agent, resume_skill=args.resume_skill)
        home = resolve_home(args.home)
        return _dispatch(args, user_dirs(home, home_is_explicit(args.home)))
    except XaError as exc:
        say(f"xa: error: {exc}", *(f"  {line}" for line in exc.details), err=True)
        return exc.exit_code
    except OSError as exc:
        say(f"xa: error: {exc}", err=True)
        return 1
    except RecursionError:  # a last guard: a file or folder nested more deeply than xa can follow
        say("xa: error: something xa read is nested too deeply to follow (the lines above show what was done)", err=True)
        return 1
    except KeyboardInterrupt:
        say("xa: interrupted (the lines above show what was done)", err=True)
        return 130
