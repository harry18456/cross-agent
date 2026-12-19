"""xa skills: user-level skills across Claude Code, Codex, agy and Copilot.

Claude Code reads only ~/.claude/skills; the other tools read ~/.agents/skills.
Sharing a skill keeps the real folder in ~/.agents/skills and puts a junction
in ~/.claude/skills (agy ignores single-skill junctions, Claude follows them).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from xa.fsutil import (
    LINK_WORD,
    REMOVE_LINK_COMMAND,
    UNSAFE_NAME_NOTE,
    Backup,
    Scope,
    XaError,
    command_with,
    create_dir_link,
    delete_yourself,
    ensure_within,
    entry_state,
    find_leftovers,
    home_display,
    is_cross_volume,
    is_link,
    leftover_note,
    leftover_original,
    link_kind,
    move_dir,
    points_to,
    read_link_target,
    remove_link,
    remove_set_aside,
    rename_path,
    same_volume,
    set_aside,
    tree_differences,
    tree_hash,
    validate_name,
)
from xa.homes import UserDirs
from xa.output import emit_json, say
from xa.report import Finding, format_findings, has_errors, spelling_findings, summarize

CLAUDE_DIR = ".claude/skills"
AGENTS_DIR = ".agents/skills"
SCAN_DIRS = (
    CLAUDE_DIR,
    AGENTS_DIR,
    ".codex/skills",
    ".gemini/skills",
    ".gemini/config/skills",
    ".gemini/antigravity-cli/skills",
    ".copilot/skills",
)
# CODEX_HOME and COPILOT_HOME move these two (see homes.user_dirs).
CODEX_DIR = ".codex/skills"
COPILOT_DIR = ".copilot/skills"
# agy prefers these over ~/.agents/skills when names collide.
AGY_FIRST = (".gemini/skills", ".gemini/antigravity-cli/skills", ".gemini/config/skills")


@dataclass
class Instance:
    name: str
    dir: str  # which scan folder: its SCAN_DIRS entry, e.g. ".claude/skills"
    shown_dir: str  # that folder as shown: ~/.claude/skills, or an absolute path outside home
    path: Path
    kind: str  # dir, junction or symlink
    target: Path | None
    broken: bool
    hash: str | None


@dataclass
class Scan:
    roots: list[str]  # the scanned folders, as shown
    instances: list[Instance]
    dir_links: dict[str, dict[str, str]]  # scanned folder (as shown) -> {"kind": ..., "target": "~/..."}
    findings: list[Finding]


def scan_dirs(dirs: UserDirs) -> list[tuple[str, Path]]:
    """(SCAN_DIRS entry, folder) for every folder the tools read user skills from."""
    moved = {CODEX_DIR: dirs.codex / "skills", COPILOT_DIR: dirs.copilot / "skills"}
    return [(rel, moved.get(rel, dirs.home / rel)) for rel in SCAN_DIRS]


def _same_dir(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _group_key(name: str) -> str:
    """Skill names that are one folder on this system (Windows ignores case)."""
    return os.path.normcase(name)


def scan(dirs: UserDirs) -> Scan:
    home = dirs.home
    roots: list[str] = []
    instances: list[Instance] = []
    dir_links: dict[str, dict[str, str]] = {}
    findings: list[Finding] = []
    for rel, root in scan_dirs(dirs):
        shown_root = home_display(root, home)
        roots.append(shown_root)
        if is_link(root):
            root_target = home_display(read_link_target(root), home)
            kind = link_kind(root) or "link"
            dir_links[shown_root] = {"kind": kind, "target": root_target}
            if not os.path.exists(root):
                findings.append(
                    Finding(
                        "error",
                        "skills-dir-link-broken",
                        f"{shown_root} is a {kind} to {root_target}, which does not exist.",
                        f"Remove the link ({REMOVE_LINK_COMMAND}) or restore {root_target}.",
                    )
                )
                continue
            if rel == CLAUDE_DIR:
                findings.append(
                    Finding(
                        "warning",
                        "claude-skills-dir-is-link",
                        f"{shown_root} is a {kind} to {root_target}. xa keeps ~/.claude/skills a real folder, with "
                        f"one {LINK_WORD} per shared skill, so Claude-only skills stay out of the other tools.",
                        f"Replace the link with a real folder ({REMOVE_LINK_COMMAND} ~/.claude/skills, then create it), then run "
                        "`xa skills link NAME` for each skill in ~/.agents/skills.",
                    )
                )
        if not root.is_dir():
            continue
        # Only `xa skills share` sets folders aside, and only in ~/.claude/skills.
        for leftover in find_leftovers(root) if rel == CLAUDE_DIR else []:
            message, fix, alone = _leftover_note(home, leftover, leftover_original(leftover.name) or "")
            findings.append(Finding("warning", "xa-old-leftover", message, fix, alone))
        with os.scandir(root) as it:
            names = sorted(e.name for e in it)
        for name in names:
            if name.startswith("."):
                continue
            path = root / name
            kind = link_kind(path) or "dir"
            target = read_link_target(path) if kind != "dir" else None
            if kind != "dir" and not os.path.exists(path):
                instances.append(Instance(name, rel, shown_root, path, kind, target, True, None))
                continue
            if kind == "dir":  # a link is reported where its folder is
                findings.extend(
                    spelling_findings(
                        "skill-md-case", path, f"{shown_root}/{name}", "SKILL.md", "the tools do not see this skill"
                    )
                )
            if not path.is_dir() or not (path / "SKILL.md").is_file():
                continue
            instances.append(Instance(name, rel, shown_root, path, kind, target, False, tree_hash(path)))
    findings.extend(_findings(home, instances))
    return Scan(roots, instances, dir_links, findings)


def _case_clashes(instances: list[Instance]) -> tuple[set[str], list[Finding]]:
    """Skill names that differ only in case: one name on Windows and macOS, so share and link refuse them.

    Returns their casefolded names and a warning for each.
    """
    spellings: dict[str, list[Instance]] = {}
    for inst in instances:
        spellings.setdefault(inst.name.casefold(), []).append(inst)
    clashing = {key for key, group in spellings.items() if len({i.name for i in group}) > 1}
    out = []
    for key in sorted(clashing):
        where = ", ".join(sorted(f"{i.shown_dir}/{i.name}" for i in spellings[key]))
        out.append(
            Finding(
                "warning",
                "skill-name-case",
                f"These skills differ only in case: {where}. Windows and macOS treat them as one name, so "
                "xa skills share and xa skills link refuse them.",
                "Rename them so the names match exactly (or differ by more than case), then run xa skills status "
                "again.",
            )
        )
    return clashing, out


def _findings(home: Path, instances: list[Instance]) -> list[Finding]:
    clashing, out = _case_clashes(instances)
    by_name: dict[str, list[Instance]] = {}
    for inst in instances:
        by_name.setdefault(_group_key(inst.name), []).append(inst)
        if inst.broken:
            assert inst.target is not None  # only links can be broken
            shown = home_display(inst.path, home)
            target = home_display(inst.target, home)
            out.append(
                Finding(
                    "error",
                    "skill-link-broken",
                    f"{shown} is a {inst.kind} to {target}, which does not exist.",
                    f"Remove the link ({REMOVE_LINK_COMMAND}) or restore {target}.",
                )
            )
    for _key, group in sorted(by_name.items()):
        name = group[0].name
        live = [i for i in group if not i.broken]
        by_hash: dict[str, list[str]] = {}
        for inst in live:
            by_hash.setdefault(inst.hash or "", []).append(inst.shown_dir)
        if len(by_hash) > 1:
            where = "; ".join(f"{digest[:12]} in {', '.join(dirs)}" for digest, dirs in by_hash.items())
            out.append(
                Finding(
                    "warning",
                    "skill-diverged",
                    f"Skill {name} has different contents: {where}.",
                    "Keep one copy and update or delete the others "
                    "(`xa skills share` moves a Claude copy into ~/.agents/skills).",
                )
            )
        dirs = {i.dir: i for i in live}
        clash = name.casefold() in clashing  # xa skills link would refuse it
        if AGENTS_DIR in dirs and not clash and not any(i.dir == CLAUDE_DIR for i in group):
            out.append(
                Finding(
                    "info",
                    "skill-not-in-claude",
                    f"Skill {name} is in ~/.agents/skills, but Claude Code reads only ~/.claude/skills.",
                    *_fix("xa skills link", name),
                )
            )
        if AGENTS_DIR in dirs:
            for rel in AGY_FIRST:
                if rel in dirs and dirs[rel].hash != dirs[AGENTS_DIR].hash:
                    out.append(
                        Finding(
                            "warning",
                            "skill-agy-shadowed",
                            f"agy uses {dirs[rel].shown_dir}/{name}, not ~/.agents/skills/{name}; their contents "
                            "differ.",
                            f"Update or delete {dirs[rel].shown_dir}/{name} if ~/.agents/skills/{name} is the copy "
                            "you keep.",
                        )
                    )
    return out


def _instance_dict(inst: Instance, home: Path) -> dict[str, object]:
    return {
        "dir": inst.shown_dir,
        "path": home_display(inst.path, home),
        "kind": inst.kind,
        "target": home_display(inst.target, home) if inst.target else None,
        "broken": inst.broken,
        "hash": inst.hash,
    }


def run_status(dirs: UserDirs, as_json: bool = False) -> int:
    home = dirs.home
    result = scan(dirs)
    by_name: dict[str, list[Instance]] = {}
    for inst in result.instances:
        by_name.setdefault(_group_key(inst.name), []).append(inst)
    groups = [group for _key, group in sorted(by_name.items())]
    if as_json:
        emit_json(
            {
                "skills": [
                    {"name": group[0].name, "locations": [_instance_dict(i, home) for i in group]} for group in groups
                ],
                "directory_links": result.dir_links,
                "findings": [f.to_dict() for f in result.findings],
            }
        )
        return 1 if has_errors(result.findings) else 0

    say(*(f"{shown} -> {desc['target']} ({desc['kind']})" for shown, desc in result.dir_links.items()))
    if not groups:
        say("No skills found in: " + ", ".join(result.roots))
    else:
        width = max(len("SKILL"), *(len(group[0].name) for group in groups)) + 2
        where = max(34, max(len(inst.shown_dir) for inst in result.instances) + 2)
        say(f"{'SKILL':<{width}}{'WHERE':<{where}}{'KIND':<10}HASH")
        for group in groups:
            for idx, inst in enumerate(group):
                label = inst.name if idx == 0 else ""
                digest = "-" if inst.hash is None else inst.hash[:12]
                line = f"{label:<{width}}{inst.shown_dir:<{where}}{inst.kind:<10}{digest}"
                if inst.target is not None:
                    line += f"  -> {home_display(inst.target, home)}"
                    if inst.broken:
                        line += " (missing)"
                say(line)
    say("")
    say(*format_findings(result.findings))
    count = len(groups)
    say(f"{count} skill{'' if count == 1 else 's'}; {summarize(result.findings)}")
    return 1 if has_errors(result.findings) else 0


# --- share / unshare / link --------------------------------------------------------


def _same_but_case(folder: Path, name: str) -> list[str]:
    """Entries of folder whose names equal name when case is ignored."""
    try:
        with os.scandir(folder) as it:
            return sorted(entry.name for entry in it if entry.name.casefold() == name.casefold())
    except OSError:
        return []


def _check_case(home: Path, name: str, command: str) -> None:
    """Refuse a name that matches a folder on disk only when case is ignored."""
    found = {rel: _same_but_case(home / rel, name) for rel in (CLAUDE_DIR, AGENTS_DIR)}
    in_claude, in_agents = found[CLAUDE_DIR], found[AGENTS_DIR]
    if in_claude and in_agents and not set(in_claude) & set(in_agents):
        # Whichever name is typed, one side would not match: say how to get out.
        raise XaError(
            f"~/{CLAUDE_DIR}/{in_claude[0]} and ~/{AGENTS_DIR}/{in_agents[0]} differ only in case. Rename one "
            f"of them so both names match exactly, then run `xa skills {command} NAME` with that name."
        )
    for rel, names in found.items():
        if names and name not in names:
            raise XaError(
                f"~/{rel} has {names[0]}, not {name}; skill names must match exactly. did you mean {names[0]}?"
            )


def _paths(home: Path, name: str, command: str) -> tuple[Path, Path]:
    validate_name(name)
    _check_case(home, name, command)
    claude = ensure_within(home / CLAUDE_DIR / name, home / CLAUDE_DIR)
    agents = ensure_within(home / AGENTS_DIR / name, home / AGENTS_DIR)
    return claude, agents


def _nearest_existing(path: Path) -> Path:
    while not os.path.lexists(path) and path.parent != path:
        path = path.parent
    return path


def _print_plan(steps: list[str]) -> None:
    say(*(f"would {step}" for step in steps))


def _suggest(command: str, name: str) -> tuple[str, str, list[str]]:
    """(`command name` for a message, a note to end it with, detail lines).

    A name with characters a shell acts on goes on its own line, not into the command.
    """
    text, alone = command_with(command, name)
    return f"`{text}`", (f" {UNSAFE_NAME_NOTE}" if alone else ""), ([alone] if alone else [])


def _fix(command: str, name: str) -> tuple[str, str]:
    """(fix, path) for a Finding that suggests `command name`."""
    text, alone = command_with(command, name)
    return f"Run `{text}`." + (f" {UNSAFE_NAME_NOTE}" if alone else ""), alone


def _reason(exc: Exception) -> str:
    return exc.oneline() if isinstance(exc, XaError) else str(exc)


def share(home: Path, name: str, dry_run: bool = False) -> int:
    src, dst = _paths(home, name, "share")
    s_src, s_dst = home_display(src, home), home_display(dst, home)
    if not os.path.lexists(src):
        raise XaError(f"{s_src} not found")
    if is_link(src):
        target = home_display(read_link_target(src), home)
        raise XaError(f"{s_src} is already a {link_kind(src)} to {target}; nothing to share")
    if not src.is_dir() or not (src / "SKILL.md").is_file():
        raise XaError(f"{s_src} is not a skill folder with SKILL.md")
    if os.path.lexists(dst) and _same_dir(src, dst):
        raise XaError(f"{s_src} and {s_dst} are already the same folder (a directory link)")
    if os.path.lexists(dst):
        if is_link(dst):
            raise XaError(
                f"{s_dst} is a {link_kind(dst)}; agy does not list single-skill links. "
                f"Make it a real folder first."
            )
        if not dst.is_dir():
            raise XaError(f"{s_dst} exists and is not a folder")
        diffs = tree_differences(src, dst, "the Claude copy", "the shared copy")
        if diffs:
            raise XaError(
                f"{s_src} and {s_dst} differ:",
                details=[*diffs[:20], "Merge them by hand, then run share again."],
            )
        mode = "dedupe"
    else:
        mode = "move"
        if not same_volume(src, _nearest_existing(dst.parent)):
            run, note, alone = _suggest("xa skills link", name)
            raise XaError(
                f"{s_src} and {s_dst} are on different volumes; xa moves folders only within one volume. "
                f"Move it by hand, then run {run}.{note}",
                details=alone,
            )

    if mode == "move":
        steps = [f"back up {s_src}", f"move {s_src} to {s_dst}"]
    else:
        steps = [f"move {s_src} into the backup (same content as {s_dst})"]
    steps.append(f"create {LINK_WORD} {s_src} -> {s_dst}")
    if dry_run:
        _print_plan(steps)
        _tidy_leftovers(home, name, dry_run, src if mode == "move" else None)
        return 0

    scope = Scope.for_home(home, Backup(home))
    if mode == "move":
        saved = _share_move(scope, home, name, src, dst)
    else:
        saved = _share_dedupe(scope, home, name, src, dst)
    if not (src / "SKILL.md").is_file():
        raise XaError(f"created {s_src}, but SKILL.md is not readable through it; backup: {saved}", 1)
    say(f"shared {name}: {s_dst} is the real folder; {s_src} is a {LINK_WORD} to it")
    _tidy_leftovers(home, name, dry_run)
    return 0


def _share_move(scope: Scope, home: Path, name: str, src: Path, dst: Path) -> str:
    s_src, s_dst = home_display(src, home), home_display(dst, home)
    saved = home_display(scope.save(src), home)
    say(f"backed up {s_src} to {saved}")
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        move_dir(src, dst, exit_code=1)
    except (OSError, XaError) as exc:
        raise XaError(f"could not move {s_src} to {s_dst} ({_reason(exc)}); backup: {saved}", 1) from exc
    say(f"moved {s_src} to {s_dst}")
    try:
        create_dir_link(src, dst, root=home)
    except OSError as exc:
        try:
            move_dir(dst, src, exit_code=1)
        except (OSError, XaError) as undo:
            run, note, alone = _suggest("xa skills link", name)
            raise XaError(
                f"could not create the {LINK_WORD} {s_src} -> {s_dst} ({exc}), and moving the skill back failed "
                f"({_reason(undo)}). The skill is now in {s_dst}; {s_src} is gone. To restore it, move {s_dst} "
                f"back to {s_src}, or run {run} to finish sharing it. A copy is in {saved}.{note}",
                1,
                details=alone,
            ) from exc
        raise XaError(
            f"could not create the {LINK_WORD} ({exc}); moved {s_dst} back to {s_src} (backup: {saved})", 1
        ) from exc
    say(f"created {LINK_WORD} {s_src} -> {s_dst}")
    return saved


def _move_out_of_the_way(scope: Scope, home: Path, src: Path, s_dst: str) -> tuple[Path, bool]:
    """Rename the Claude copy into the backup (or aside, across volumes). Nothing changes on failure."""
    s_src = home_display(src, home)
    try:
        where = scope.stash(src)
    except XaError as exc:
        raise XaError(f"could not move {s_src} into the backup ({exc.oneline()}); nothing was changed") from exc
    except OSError as exc:
        if not is_cross_volume(exc):
            raise XaError(f"could not move {s_src} into the backup ({exc}); nothing was changed") from exc
    else:
        say(f"moved {s_src} into the backup {home_display(where, home)} (same content as {s_dst})")
        return where, False
    try:
        where = set_aside(src)
    except OSError as exc:
        raise XaError(f"could not move {s_src} aside ({exc}); nothing was changed") from exc
    say(f"moved {s_src} aside to {home_display(where, home)} (the backup folder is on another volume)")
    return where, True


def _share_dedupe(scope: Scope, home: Path, name: str, src: Path, dst: Path) -> str:
    """The Claude copy equals the shared one: rename it into the backup, then link."""
    s_src, s_dst = home_display(src, home), home_display(dst, home)
    if tree_hash(src) != tree_hash(dst):
        raise XaError(f"{s_src} changed since it was compared with {s_dst}; nothing was changed")
    where, aside = _move_out_of_the_way(scope, home, src, s_dst)
    s_where = home_display(where, home)
    try:
        create_dir_link(src, dst, root=home)
    except OSError as exc:
        try:
            rename_path(where, src)
        except OSError as undo:
            run, note, alone = _suggest("xa skills link", name)
            raise XaError(
                f"could not create the {LINK_WORD} {s_src} -> {s_dst} ({exc}), and moving the Claude copy back "
                f"failed ({undo}). The Claude copy is now in {s_where}; {s_src} is gone. To restore it, move "
                f"{s_where} back to {s_src}, or run {run} ({s_dst} has the same content).{note}",
                1,
                details=alone,
            ) from exc
        raise XaError(f"could not create the {LINK_WORD} {s_src} -> {s_dst} ({exc}); moved {s_src} back", 1) from exc
    say(f"created {LINK_WORD} {s_src} -> {s_dst}")
    if not aside:
        return s_where
    return _delete_aside(scope, home, where, src, s_dst)


def _leftover_note(home: Path, leftover: Path, name: str, coming: Path | None = None) -> tuple[str, str, str]:
    """leftover_note for a Claude copy of skill name set aside in ~/.claude/skills.

    coming: in a dry run of share, the folder that the move turns into ~/.agents/skills/<name>.
    """
    shared = home / AGENTS_DIR / name
    return leftover_note(
        leftover,
        home_display(leftover, home),
        coming or shared,
        home_display(shared, home),
        f"xa skills link {name}",
        home / CLAUDE_DIR,
        home_display(home / CLAUDE_DIR, home),
    )


def _tidy_leftovers(home: Path, name: str, dry_run: bool, coming: Path | None = None) -> None:
    """Delete name's leftovers whose every file is also in ~/.agents/skills (backed up first); warn about the rest.

    coming: see _leftover_note.
    """
    for leftover in find_leftovers(home / CLAUDE_DIR, name):
        shown, s_shared = home_display(leftover, home), home_display(home / AGENTS_DIR / name, home)
        message, fix, alone = _leftover_note(home, leftover, name, coming)
        if alone:
            say(f"warning: {message} {fix}", f"  {alone}")
        elif dry_run:
            say(f"would remove {shown}, a copy xa set aside earlier (every file in it is also in {s_shared})")
        else:
            try:
                saved = Scope.for_home(home, Backup(home)).save(leftover, as_path=home / CLAUDE_DIR / name)
                remove_set_aside(leftover)
            except (OSError, XaError) as exc:
                raise XaError(
                    f"could not delete {shown} ({_reason(exc)}). "
                    f"{delete_yourself(home_display(home / CLAUDE_DIR, home))}",
                    1,
                    details=[leftover.name],
                ) from exc
            say(
                f"removed {shown}, a copy xa set aside earlier (every file in it is also in {s_shared}; "
                f"backup: {home_display(saved, home)})"
            )


def _delete_aside(scope: Scope, home: Path, aside: Path, src: Path, s_dst: str) -> str:
    """Back up the set-aside copy, then delete it (SKILL.md first)."""
    s_aside = home_display(aside, home)
    try:
        saved = home_display(scope.save(aside, as_path=src), home)
        remove_set_aside(aside)
    except KeyboardInterrupt:
        message, fix, alone = _leftover_note(home, aside, src.name)
        say(f"warning: interrupted. {message} {fix}", *([f"  {alone}"] if alone else []), err=True)
        raise
    except (OSError, XaError) as exc:
        message, fix, alone = _leftover_note(home, aside, src.name)
        raise XaError(
            f"the {LINK_WORD} is in place, but deleting {s_aside} failed ({_reason(exc)}). {message} {fix}",
            1,
            details=[alone] if alone else None,
        ) from exc
    say(f"backed up the Claude copy to {saved} and removed {s_aside}")
    return saved


def unshare(home: Path, name: str, dry_run: bool = False) -> int:
    link_path, real = _paths(home, name, "unshare")
    s_link, s_real = home_display(link_path, home), home_display(real, home)
    if not os.path.lexists(link_path):
        raise XaError(f"{s_link} not found")
    if not is_link(link_path):
        raise XaError(f"{s_link} is a real folder, not a link; nothing to unshare")
    if not os.path.exists(link_path) or not points_to(link_path, real):
        target = home_display(read_link_target(link_path), home)
        raise XaError(f"{s_link} points to {target}, not {s_real}; fix it by hand")
    if is_link(real) or not real.is_dir():
        raise XaError(f"{s_real} is not a real folder")
    if not same_volume(real, link_path.parent):
        raise XaError(f"{s_real} and {s_link} are on different volumes; move it back by hand")
    steps = [f"back up {s_real}", f"remove {LINK_WORD} {s_link}", f"move {s_real} to {s_link}"]
    if dry_run:
        _print_plan(steps)
        return 0
    scope = Scope.for_home(home, Backup(home))
    saved = home_display(scope.save(real), home)
    say(f"backed up {s_real} to {saved}")
    try:
        remove_link(link_path)
    except (OSError, XaError) as exc:
        raise XaError(f"could not remove {s_link} ({_reason(exc)}); backup: {saved}", 1) from exc
    say(f"removed {LINK_WORD} {s_link}")
    try:
        move_dir(real, link_path, exit_code=1)
    except (OSError, XaError) as exc:
        try:
            create_dir_link(link_path, real, root=home)
        except OSError as undo:
            run, note, alone = _suggest("xa skills link", name)
            raise XaError(
                f"could not move {s_real} to {s_link} ({_reason(exc)}), and re-creating the {LINK_WORD} failed "
                f"({undo}). The skill is still in {s_real}, but Claude Code does not see it now. To restore that, "
                f"run {run} (backup: {saved}).{note}",
                1,
                details=alone,
            ) from exc
        raise XaError(
            f"could not move {s_real} back ({_reason(exc)}); the {LINK_WORD} was restored (backup: {saved})", 1
        ) from exc
    say(f"moved {s_real} to {s_link}")
    say(f"unshared {name}: {s_link} is a real folder again. Codex, agy and Copilot no longer see this skill.")
    return 0


def link(home: Path, name: str, dry_run: bool = False) -> int:
    code = _link(home, name, dry_run)
    _tidy_leftovers(home, name, dry_run)  # the link is in place; a refusal raised before this
    return code


def _link(home: Path, name: str, dry_run: bool) -> int:
    link_path, real = _paths(home, name, "link")
    s_link, s_real = home_display(link_path, home), home_display(real, home)
    if is_link(real) or not real.is_dir() or not (real / "SKILL.md").is_file():
        raise XaError(f"{s_real} is not a real skill folder with SKILL.md")
    state = entry_state(link_path, real)
    if state == "ok":
        say(f"{s_link} already links to {s_real}")
        return 0
    if state == "dir":
        if _same_dir(link_path, real):
            say(f"{s_link} is already the same folder as {s_real} (directory link)")
            return 0
        run, note, alone = _suggest("xa skills share", name)
        raise XaError(f"{s_link} is a real folder; run {run} to merge it.{note}", details=alone)
    if state in ("wrong", "broken"):
        target = home_display(read_link_target(link_path), home)
        raise XaError(f"{s_link} is a {state} link to {target}; remove it ({REMOVE_LINK_COMMAND}) first")
    if state == "file":
        raise XaError(f"{s_link} is a file; move it away first")
    if dry_run:
        _print_plan([f"create {LINK_WORD} {s_link} -> {s_real}"])
        return 0
    parent = link_path.parent
    if os.path.lexists(parent) and not parent.is_dir():
        raise XaError(f"{home_display(parent, home)} is not a usable folder")
    parent.mkdir(parents=True, exist_ok=True)
    create_dir_link(link_path, real, root=home)
    say(f"linked {s_link} -> {s_real}")
    return 0
