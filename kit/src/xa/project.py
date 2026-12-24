"""xa init and xa link: the shared project layout.

Layout: real skills live in .agents/skills (read by Codex, agy and Copilot);
.claude/skills is a directory junction to it (Claude Code reads only that).
"""

from __future__ import annotations

import importlib.resources
import os
from dataclasses import dataclass
from importlib.resources.abc import Traversable
from pathlib import Path

from xa import gitignore, instructions
from xa.fsutil import (
    LINK_WORD,
    REMOVE_LINK_COMMAND,
    Backup,
    Scope,
    TextDoc,
    XaError,
    create_dir_link,
    delete_yourself,
    ensure_within,
    entry_state,
    find_leftovers,
    home_display,
    is_cross_volume,
    is_link,
    is_within,
    leftover_note,
    link_kind,
    link_target_display,
    move_dir,
    points_to,
    read_link_target,
    rel_display,
    remove_link,
    remove_set_aside,
    rename_path,
    replace_problem,
    same_path,
    same_volume,
    set_aside,
    tree_differences,
    tree_hash,
)
from xa.homes import UserDirs, refuse_home_project
from xa.output import say
from xa.report import render_diff

PROJECT_ROOT_SHOWN = "the project folder"
GITIGNORE_LINES = ("/HANDOFF.md", ".claude/skills")
LINK_ENTRY = ".claude/skills"  # the GITIGNORE_LINES entry that is a link to a folder
# What `git add -A` would commit when a GITIGNORE_LINES entry is not ignored.
GITIGNORE_CONTENT = {"/HANDOFF.md": "the handoff notes", ".claude/skills": "the skill copies in it"}
OLD_HANDOFF_LINE = ".agents/HANDOFF.md"  # before the handoff file moved to the repo root
SKIP_TEMPLATE_NAMES = {"__pycache__"}


def default_template_dir() -> Traversable:
    """The project template tree shipped inside the package."""
    return importlib.resources.files("xa").joinpath("templates", "project")


# --- .gitignore --------------------------------------------------------------------


def gitignore_states(project: Path, lines: list[str] | None = None) -> dict[str, gitignore.RepoState]:
    """How the repository's .gitignore files treat each GITIGNORE_LINES entry.

    Only those files travel with a clone (see gitignore.repo_states). lines: the
    project's .gitignore lines when the caller has read them already.
    """
    rels = {entry: entry.removeprefix("/") for entry in GITIGNORE_LINES}
    states = gitignore.repo_states(project, list(rels.values()), [LINK_ENTRY], lines)
    return {entry: states[rel] for entry, rel in rels.items()}


def gitignore_missing(project: Path) -> list[str]:
    """The GITIGNORE_LINES that the repository's .gitignore files do not cover."""
    return [entry for entry, state in gitignore_states(project).items() if state.state == gitignore.MISSING]


def unignored_text(entry: str, bang: gitignore.BangRule) -> tuple[str, str]:
    """(what is wrong, how to fix it) for the ! rule that keeps a GITIGNORE_LINES entry in git."""
    path = entry.removeprefix("/")
    where = f"line {bang.line} of {bang.file}"
    return (
        f"{where} ({bang.pattern}) keeps {path} in git, so `git add -A` would commit {GITIGNORE_CONTENT[entry]}.",
        f"To ignore it, add the line {bang.entry} after {where}.",
    )


def plan_gitignore(project: Path, missing: list[str] | None = None) -> tuple[bytes | None, bytes] | None:
    """Return (old, new) bytes when lines must be added, else None.

    missing: the entries to add (default: gitignore_missing).
    """
    path = project / gitignore.NAME
    ensure_within(path, project, resolve=True, verb="read")
    exists = os.path.lexists(path)
    if exists:
        problem = replace_problem(path)
        if problem is not None:
            raise XaError(f".gitignore {problem}")
    if missing is None:
        missing = gitignore_missing(project)
    if not missing:
        return None
    if not exists:
        return None, "".join(f"{e}\n" for e in missing).encode("utf-8")
    old = path.read_bytes()
    doc = TextDoc.from_bytes(old, gitignore.NAME)
    text = doc.text
    if text and not text.endswith("\n"):
        text += doc.newline
    text += "".join(e + doc.newline for e in missing)
    return old, doc.encode(text)


# --- link: planning ------------------------------------------------------------------


@dataclass
class Action:
    kind: str  # mkdir, rmdir, unlink, drop-broken, move, dedupe, retire, link
    path: Path
    target: Path | None = None

    def describe(self, project: Path, done: bool = False) -> str:
        p = rel_display(self.path, project)
        t = ""
        if self.target is not None:
            t = rel_display(self.target, project) if is_within(self.target, project) else self.target.as_posix()
        todo = {
            "mkdir": f"create {p}/",
            "rmdir": f"remove empty folder {p}",
            "unlink": f"remove link {p} (it already points to {t})",
            "drop-broken": f"remove broken link {p} (it pointed to {t})",
            "move": f"move {p} to {t}",
            "dedupe": f"drop {p} (same content as {t}; it goes to the backup)",
            "retire": f"move {p} (now only duplicates) into the backup",
            "link": f"create {LINK_WORD} {p} -> {t}",
        }
        past = {
            "mkdir": f"created {p}/",
            "rmdir": f"removed empty folder {p}",
            "unlink": f"removed link {p} (it already pointed to {t})",
            "drop-broken": f"removed broken link {p} (it pointed to {t})",
            "move": f"moved {p} to {t}",
            "dedupe": f"checked {p} (same content as {t})",
            "retire": f"moved {p} into the backup",
            "link": f"created {LINK_WORD} {p} -> {t}",
        }
        return (past if done else todo)[self.kind]


@dataclass
class LinkPlan:
    project: Path
    actions: list[Action]
    status: str  # "ok" when nothing needs to change, "partial" or "change" otherwise

    @property
    def claude(self) -> Path:
        return self.project / ".claude" / "skills"


def _refuse(message: str, details: list[str] | None = None) -> XaError:
    return XaError(message, 2, details=details)


def left_by_a_move(claude: Path) -> Path | None:
    """Where a broken .claude/skills link points when that ends in .agents/skills, else None.

    Such a link is what xa made before the project was moved or renamed (a
    junction holds an absolute path), so xa link may replace it.
    """
    if not is_link(claude) or os.path.exists(claude):
        return None
    target = read_link_target(claude)
    tail = [os.path.normcase(part) for part in target.parts[-2:]]
    return target if tail == [os.path.normcase(".agents"), os.path.normcase("skills")] else None


def _nearest_existing(path: Path) -> Path:
    while not os.path.lexists(path) and path.parent != path:
        path = path.parent
    return path


def _check_tool_folders(project: Path) -> None:
    """.claude and .agents must be two separate folders."""
    claude = os.path.realpath(project / ".claude")
    agents = os.path.realpath(project / ".agents")
    if same_path(claude, agents):
        raise _refuse(".claude and .agents are the same folder (through a link); give each its own folder")
    if is_within(claude, agents) or is_within(agents, claude):
        raise _refuse(".claude and .agents overlap: one is inside the other (through a link); separate them")


def _plan_agents_side(project: Path, agents: Path, claude: Path) -> list[Action]:
    if not os.path.lexists(agents):
        ensure_within(agents, project, resolve=True)
        return [Action("mkdir", agents)]
    if is_link(agents) and not os.path.exists(agents):
        raise _refuse(f".agents/skills is a broken link; remove it ({REMOVE_LINK_COMMAND}) and run xa link again")
    if not os.path.isdir(agents):
        raise _refuse(".agents/skills exists but is not a folder")
    if is_link(agents) and os.path.lexists(claude) and is_within(agents, claude, resolve=True):
        raise _refuse(
            ".agents/skills is a link into .claude/skills; xa keeps the real folder in "
            f".agents/skills. Remove that link ({REMOVE_LINK_COMMAND}) first"
        )
    return []


def plan_link(project: Path, migrate: bool = False) -> LinkPlan:
    """Work out every step first; raise XaError (nothing changed) on any problem."""
    agents = project / ".agents" / "skills"
    claude_parent = project / ".claude"
    claude = claude_parent / "skills"
    _check_tool_folders(project)
    actions = _plan_agents_side(project, agents, claude)
    if os.path.lexists(claude_parent) and not os.path.isdir(claude_parent):
        raise _refuse(".claude exists but is not a folder")

    state = entry_state(claude, agents)
    if state == "broken" and not os.path.lexists(agents) and same_path(read_link_target(claude), agents):
        state = "ok"  # it points at .agents/skills, which the first step creates
    if state == "ok":
        return LinkPlan(project, actions, "ok" if not actions else "partial")
    stale = left_by_a_move(claude) if state == "broken" else None
    if stale is not None:
        ensure_within(claude.parent, project, resolve=True)  # the link itself goes first
        return LinkPlan(project, [*actions, Action("drop-broken", claude, stale), Action("link", claude, agents)], "change")
    if state in ("wrong", "broken"):
        target = link_target_display(claude, project)
        raise _refuse(
            f".claude/skills is a {state} {link_kind(claude)} to {target}; remove it ({REMOVE_LINK_COMMAND}) and run "
            "xa link again"
        )
    if state == "file":
        raise _refuse(".claude/skills is a file; move it away and run xa link again")

    ensure_within(claude, project, resolve=True)
    if state == "missing":
        if not os.path.lexists(claude_parent):
            actions.append(Action("mkdir", claude_parent))
        actions.append(Action("link", claude, agents))
        return LinkPlan(project, actions, "change")

    # state == "dir": a real .claude/skills folder
    with os.scandir(claude) as it:
        names = sorted(entry.name for entry in it)
    if not names:
        return LinkPlan(project, [*actions, Action("rmdir", claude), Action("link", claude, agents)], "change")
    if not migrate:
        raise _refuse(
            ".claude/skills is a real folder with content. Run `xa link --migrate` to move "
            "its skills into .agents/skills first"
        )
    return LinkPlan(project, [*actions, *_plan_migration(project, claude, agents, names)], "change")


def _plan_migration(project: Path, claude: Path, agents: Path, names: list[str]) -> list[Action]:
    unlinks: list[Action] = []
    moves: list[Action] = []
    dedupes: list[Action] = []
    problems: list[str] = []
    for name in names:
        src, dst = claude / name, agents / name
        shown = rel_display(src, project)
        if is_link(src):
            if os.path.exists(src) and os.path.lexists(dst) and points_to(src, dst):
                unlinks.append(Action("unlink", src, dst))
            else:
                target = link_target_display(src, project)
                problems.append(f"{shown} is a {link_kind(src)} to {target}; move or delete it by hand")
        elif not src.is_dir():
            problems.append(f"{shown} is a file, not a skill folder; move or delete it")
        elif not os.path.lexists(dst):
            ensure_within(dst, project, resolve=True)
            moves.append(Action("move", src, dst))
        elif is_link(dst) or not dst.is_dir():
            problems.append(f"{rel_display(dst, project)} exists and is not a real folder")
        elif tree_hash(src) == tree_hash(dst):
            dedupes.append(Action("dedupe", src, dst))
        else:
            diffs = "; ".join(tree_differences(src, dst, ".claude/skills", ".agents/skills")[:5])
            problems.append(f"{shown} and {rel_display(dst, project)} differ ({diffs}); merge them by hand")
    if moves and not same_volume(claude, _nearest_existing(agents)):
        problems.append(".claude/skills and .agents/skills are on different volumes; move the skills by hand")
    if problems:
        raise _refuse("cannot migrate .claude/skills; nothing was changed:", problems)
    retire = Action("retire", claude) if dedupes else Action("rmdir", claude)
    return [*unlinks, *moves, *dedupes, retire, Action("link", claude, agents)]


# --- link: doing it ----------------------------------------------------------------------


class _Migration:
    """Runs a LinkPlan one step at a time and prints each step once it is done.

    Duplicates leave .claude/skills by one rename into the backup. When the
    backup is on another volume they are renamed aside in .claude/, and copied
    to the backup and deleted only after the junction exists.
    """

    # Steps that only check something; every other step changes the project.
    CHECKS = frozenset({"dedupe"})

    def __init__(self, plan: LinkPlan, scope: Scope) -> None:
        self.plan = plan
        self.scope = scope
        self.home = scope.backup.home
        self.retired: Path | None = None  # where .claude/skills went
        self.aside = False
        self.changed = False  # a step changed something: errors are exit 1 from now on

    def _show(self, path: Path) -> str:
        if is_within(path, self.plan.project):
            return rel_display(path, self.plan.project)
        return home_display(path, self.home)

    def run(self) -> None:
        for action in self.plan.actions:
            try:
                note = self._step(action)
            except XaError as exc:
                raise self._failed(action, exc.oneline()) from exc
            except OSError as exc:
                raise self._failed(action, str(exc)) from exc
            self.changed = self.changed or action.kind not in self.CHECKS
            say(f"link: {action.describe(self.plan.project, done=True)}{note}")
        if self.aside and self.retired is not None:
            self._finish_aside(self.retired)

    def _failed(self, action: Action, reason: str) -> XaError:
        what = f"could not {action.describe(self.plan.project)}: {reason}."
        if not self.changed and self.retired is None:
            return XaError(f"{what} Nothing was changed.", 2)
        where = f" The duplicates are in {self._show(self.retired)}." if self.retired is not None else ""
        return XaError(
            f"{what}{where} Earlier steps (above) are done; fix the cause, then run `xa link` again.",
            1,
        )

    def _step(self, action: Action) -> str:
        kind = action.kind
        if kind == "mkdir":
            self.scope.check(action.path)
            action.path.mkdir(parents=True, exist_ok=True)
        elif kind == "rmdir":
            os.rmdir(action.path)  # empty real folder only
        elif kind in ("unlink", "drop-broken"):
            remove_link(action.path)
        elif kind == "move":
            assert action.target is not None
            move_dir(action.path, action.target, exit_code=1)
        elif kind == "dedupe":
            assert action.target is not None
            if os.path.samefile(action.path, action.target) or tree_hash(action.path) != tree_hash(action.target):
                raise XaError(f"{self._show(action.path)} changed during the migration", 1)
        elif kind == "retire":
            return self._retire(action.path)
        elif kind == "link":
            assert action.target is not None
            self._link(action.path, action.target)
        return ""

    def _retire(self, claude: Path) -> str:
        expected = {a.path.name for a in self.plan.actions if a.kind == "dedupe"}
        with os.scandir(claude) as it:
            present = {entry.name for entry in it}
        if present != expected:
            raise XaError(".claude/skills changed during the migration", 1)
        try:
            self.retired = self.scope.stash(claude)
        except OSError as exc:
            if not is_cross_volume(exc):
                raise
            self.retired, self.aside = set_aside(claude), True
            return f" (set aside as {self._show(self.retired)}; the backup folder is on another volume)"
        return f": {self._show(self.retired)}"

    def _link(self, claude: Path, agents: Path) -> None:
        try:
            create_dir_link(claude, agents, root=self.plan.project)
        except OSError as exc:
            if self.retired is None:
                raise
            try:
                rename_path(self.retired, claude)
            except OSError as undo:
                raise XaError(
                    f"{exc}, and moving .claude/skills back failed ({undo}). It holds only duplicates of "
                    f".agents/skills. To restore it, move {self._show(self.retired)} back to .claude/skills, "
                    f"or fix the cause and run `xa link` to create the {LINK_WORD}",
                    1,
                ) from exc
            self.retired = None
            raise XaError(f"{exc}; moved .claude/skills back (it holds the duplicates)", 1) from exc

    def _finish_aside(self, aside: Path) -> None:
        """Back up the set-aside duplicates, then delete them (SKILL.md first)."""
        try:
            saved = self.scope.save(aside, as_path=self.plan.claude)
            remove_set_aside(aside)
        except KeyboardInterrupt:
            message, fix, alone = leftover_note_for(self.plan.project, aside)
            say(f"warning: interrupted. {message} {fix}", *([f"  {alone}"] if alone else []), err=True)
            raise
        except (OSError, XaError) as exc:
            message, fix, alone = leftover_note_for(self.plan.project, aside)
            raise XaError(
                f"the {LINK_WORD} is in place, but deleting {self._show(aside)} failed: {exc}. {message} {fix}",
                1,
                details=[alone] if alone else None,
            ) from exc
        say(f"link: backed up the duplicates to {self._show(saved)} and removed {self._show(aside)}")


def leftover_note_for(project: Path, leftover: Path, moved: dict[str, Path] | None = None) -> tuple[str, str, str]:
    """leftover_note for a copy of .claude/skills set aside in the project (moved: see leftover_removable)."""
    message, fix, alone = leftover_note(
        leftover,
        rel_display(leftover, project),
        project / ".agents" / "skills",
        ".agents/skills",
        "xa link",
        project,
        PROJECT_ROOT_SHOWN,
        moved,
    )
    return f"{message} `git add -A` may commit it.", fix, alone


def _warn_leftovers(project: Path) -> None:
    for leftover in find_leftovers(project / ".claude", "skills"):
        message, fix, alone = leftover_note_for(project, leftover)
        say(f"warning: {message} {fix}", *([f"  {alone}"] if alone else []))


def _tidy_leftovers(home: Path, project: Path, dry_run: bool, moved: dict[str, Path] | None = None) -> None:
    """Delete the leftovers whose every file is also in .agents/skills (backed up first); warn about the rest.

    moved: in a dry run, the skills the planned migration moves into .agents/skills.
    """
    for leftover in find_leftovers(project / ".claude", "skills"):
        shown = rel_display(leftover, project)
        message, fix, alone = leftover_note_for(project, leftover, moved)
        if alone:
            say(f"warning: {message} {fix}", f"  {alone}")
        elif dry_run:
            say(f"link: would remove {shown}, a copy xa set aside earlier (every file in it is also in .agents/skills)")
        else:
            try:
                saved = Scope.for_project(project, Backup(home)).save(leftover, as_path=project / ".claude" / "skills")
                remove_set_aside(leftover)
            except (OSError, XaError) as exc:
                raise XaError(
                    f"could not delete {shown}: {exc}. {delete_yourself(PROJECT_ROOT_SHOWN)}", 1, details=[shown]
                ) from exc
            say(
                f"link: removed {shown}, a copy xa set aside earlier (every file in it is also in .agents/skills; "
                f"backup: {home_display(saved, home)})"
            )


def _link(home: Path, project: Path, migrate: bool, dry_run: bool) -> None:
    try:
        plan = plan_link(project, migrate)
    except XaError:
        _warn_leftovers(project)  # report only: a refused link changes nothing
        raise
    moved: dict[str, Path] = {}
    if plan.status == "ok":
        say("link: OK, .claude/skills -> .agents/skills")
    elif dry_run:
        say(*(f"link: would {action.describe(project)}" for action in plan.actions))
        moved = {action.target.name: action.path for action in plan.actions if action.kind == "move" and action.target}
    else:
        _Migration(plan, Scope.for_project(project, Backup(home))).run()
    _tidy_leftovers(home, project, dry_run, moved)


def run_link(
    home: Path, project: Path, migrate: bool = False, dry_run: bool = False, dirs: UserDirs | None = None
) -> int:
    if not project.is_dir():
        raise XaError(f"project folder {project.as_posix()} not found")
    refuse_home_project(project, home, "link", dirs.claude if dirs else None)
    _link(home, project, migrate, dry_run)
    return 0


# --- init ------------------------------------------------------------------------------


def _iter_templates(root: Traversable, parts: tuple[str, ...] = ()):  # type: ignore[no-untyped-def]
    for child in sorted(root.iterdir(), key=lambda c: c.name):
        if child.name in SKIP_TEMPLATE_NAMES:
            continue
        if child.is_dir():
            yield from _iter_templates(child, (*parts, child.name))
        else:
            yield (*parts, child.name), child


def _init_gitignore(home: Path, project: Path, scope: Scope, dry_run: bool) -> bool:
    """Add the missing .gitignore lines. False when that was not possible."""
    try:
        states = gitignore_states(project)
        change = plan_gitignore(project, [entry for entry, state in states.items() if state.state == gitignore.MISSING])
    except XaError as exc:
        say(f".gitignore: not changed: {exc.oneline()}")
        return False
    for entry, state in states.items():
        if state.state == gitignore.UNIGNORED and state.bang is not None:
            problem, fix = unignored_text(entry, state.bang)
            say(f".gitignore: warning: not adding {entry}: {problem} {fix}")
    if change is None:
        say(".gitignore: OK")
    elif dry_run:
        say(".gitignore: would add missing lines", *render_diff(change[0], change[1], ".gitignore"))
    else:
        try:
            saved = scope.write(project / gitignore.NAME, change[1])
        except (OSError, XaError) as exc:
            say(f".gitignore: failed: {exc}")
            return False
        note = f" (backup: {home_display(saved, home)})" if saved else ""
        say(f".gitignore: added missing lines{note}")
    return True


def _init_instructions(home: Path, scope: Scope, project: Path, template: bytes, dry_run: bool) -> tuple[bool, int, int]:
    """AGENTS.md and CLAUDE.md (see instructions.plan). Returns (done, files created, files left alone)."""
    created = 0
    try:
        plan = instructions.plan(project, template)
    except (OSError, XaError) as exc:
        say(f"instructions: not done: {exc}", *(f"  {line}" for line in getattr(exc, "details", [])))
        return False, 0, 0
    for change in plan.changes:
        path, saved = project / change.rel, None
        new = not os.path.lexists(path)
        if not dry_run:
            try:
                saved = scope.write(path, change.data)
            except (OSError, XaError) as exc:
                say(f"instructions: failed: could not write {change.rel}: {exc}")
                return False, created, 0
        created += new
        verb = ("would create" if new else "would change") if dry_run else ("created" if new else "changed")
        note = f" (backup: {home_display(saved, home)})" if saved else ""
        say(f"{verb} {change.rel}{': ' if change.what else ''}{change.what}{note}")
    say(*(f"skipped {text}" for text in plan.left))
    return True, created, len(plan.left)


def run_init(
    home: Path,
    project: Path,
    dry_run: bool = False,
    template_dir: Traversable | None = None,
    dirs: UserDirs | None = None,
) -> int:
    project = Path(os.path.abspath(project))
    if os.path.lexists(project) and not project.is_dir():
        raise XaError(f"{project.as_posix()} is not a folder")
    refuse_home_project(project, home, "init", dirs.claude if dirs else None)
    templates = template_dir if template_dir is not None else default_template_dir()
    agents_template = templates.joinpath(instructions.AGENTS)
    if not agents_template.is_file():
        raise XaError("the project templates are missing from this xa install")
    scope = Scope.for_project(project, Backup(home))
    verb = "would create" if dry_run else "created"

    # 1. The skills: check every destination before writing anything.
    to_create: list[tuple[Path, Traversable]] = []
    skipped: list[Path] = []
    for parts, item in _iter_templates(templates):
        dest = scope.check(project.joinpath(*parts))
        if parts == (instructions.AGENTS,):
            continue  # step 2
        if os.path.lexists(dest):
            skipped.append(dest)
        else:
            to_create.append((dest, item))
    for count, (dest, item) in enumerate(to_create):
        if not dry_run:
            try:
                scope.write(dest, item.read_bytes())
            except (OSError, XaError) as exc:
                raise XaError(
                    f"could not create {rel_display(dest, project)}: {exc}; {count} file(s) were created before it",
                    1,
                ) from exc
        say(f"{verb} {rel_display(dest, project)}")
    say(*(f"skipped {rel_display(dest, project)} (already exists)" for dest in skipped))

    # 2. AGENTS.md and CLAUDE.md.
    ok, created, left = _init_instructions(home, scope, project, agents_template.read_bytes(), dry_run)

    # 3. .gitignore entries.
    ok = _init_gitignore(home, project, scope, dry_run) and ok

    # 4. Skills link.
    try:
        _link(home, project, migrate=False, dry_run=dry_run)
    except XaError as exc:
        ok = False
        say(f"link: {'not done' if exc.exit_code == 2 else 'failed'}: {exc.oneline()}")

    # 5. Summary.
    created += len(to_create)
    say(f"init: {created} file(s) {'to create' if dry_run else 'created'}, {len(skipped) + left} skipped.")
    say("Next: run `xa doctor` to check the setup.")
    return 0 if ok else 1
