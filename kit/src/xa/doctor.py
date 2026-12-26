"""xa doctor: check a project (and the user setup) against the shared layout."""

from __future__ import annotations

import os
from pathlib import Path

from xa import gitignore, guide, homes, instructions, mcp, skills, sync
from xa import project as project_mod
from xa.fsutil import (
    REMOVE_LINK_COMMAND,
    UnsafePathError,
    XaError,
    decode_for_display,
    entry_state,
    find_leftovers,
    home_display,
    is_link,
    is_within,
    link_kind,
    link_target_display,
    rel_display,
    same_folder,
    same_path,
    shell_safe,
    split_lines,
)
from xa.homes import UserDirs
from xa.markdown import (
    SPEC_FIELDS,
    find_references,
    import_path,
    inline_references,
    network_reference,
    parse_frontmatter,
    todo_lines,
)
from xa.output import emit_json, say
from xa.report import (
    Finding,
    ascii_lower,
    format_findings,
    has_errors,
    spelling_findings,
    summarize,
)

AGY_MAX_BYTES = 24_000
AGENTS_MD_MAX_LINES = 80  # decision 0001: AGENTS.md is a map, not the knowledge itself
CLAUDE_FILES = ("CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md")
# Skills folder as shown: (start of its finding codes, who reads it).
SKILL_FOLDERS = {
    project_mod.AGENTS_SKILLS: ("agents-skills", "Codex, agy and Copilot read project skills from it"),
    project_mod.CLAUDE_SKILLS: ("claude-skills", "Claude Code reads project skills only from it"),
}
SKILLS_FIX_AT_HOME = (
    "Share user-level skills one at a time: `xa skills share NAME` (a Claude skill) or "
    "`xa skills link NAME` (a skill already in ~/.agents/skills)."
)


def _all_ancestors(path: Path) -> list[Path]:
    """path itself, then every parent up to the filesystem root."""
    return [path, *path.parents]


ancestors = _all_ancestors  # tests bound this walk to their temp folder


def _show(path: Path, project: Path, home: Path) -> str:
    """Project-relative inside the project, ~/... or absolute elsewhere."""
    if is_within(path, project):
        return rel_display(path, project)
    return home_display(path, home)


# --- project checks ------------------------------------------------------------------------


def _init_changes(project: Path) -> set[str]:
    """The instruction files that xa init would write: none when it would stop."""
    try:
        template = project_mod.default_template_dir().joinpath(instructions.AGENTS).read_bytes()
        return {change.rel for change in instructions.plan(project, template).changes}
    except (OSError, XaError):
        return set()


def _check_agents_md(project: Path, home: Path, at_home: bool, init_changes: set[str]) -> list[Finding]:
    path = project / "AGENTS.md"
    if not path.is_file():
        return [
            Finding(
                "error",
                "agents-md-missing",
                "AGENTS.md not found. Codex, agy and Copilot read it; Claude Code reads it when there is no CLAUDE.md.",
                "Run xa doctor in a project folder; the home folder is not a project."
                if at_home
                else "Run `xa init`, or create AGENTS.md.",
            )
        ]
    data = path.read_bytes()
    text = decode_for_display(data)
    out = []
    if len(data) > AGY_MAX_BYTES:
        out.append(
            Finding(
                "error",
                "agents-md-too-large",
                f"AGENTS.md is {len(data):,} bytes; agy truncates files over 24,000 bytes.",
                "Shorten it; move details into docs/ or skills.",
            )
        )
    lines = len(split_lines(text))
    if lines > AGENTS_MD_MAX_LINES:
        out.append(
            Finding(
                "warning",
                "agents-md-too-long",
                f"AGENTS.md has {lines} lines; keep it to {AGENTS_MD_MAX_LINES} or fewer, as a map that points "
                f"to docs/ and skills.",
                "Move details into docs/ or skills and link to them in plain text.",
            )
        )
    for number, line in find_references(text):
        out.append(
            Finding(
                "warning",
                "agents-md-imports",
                f"AGENTS.md line {number} looks like an import ({line}); Codex never expands imports, "
                f"and Claude (@path) and agy (@[label](path)) use different syntax.",
                "Inline the content, or mention the file path in plain text.",
            )
        )
    for number, target in inline_references(text):
        found = import_path(target, project, home)
        if network_reference(target, home):  # never open it: see is_network_path
            out.append(
                Finding(
                    "warning",
                    "agents-md-network-path",
                    f"AGENTS.md line {number} mentions @{target}, a network location. xa did not check it: "
                    f"opening it can send your Windows sign-in to that machine. Claude Code may try to import it.",
                    "Remove the @ (or the path) unless you trust that location.",
                )
            )
        elif os.path.isfile(found):  # Claude Code imports files, not folders
            out.append(
                Finding(
                    "warning",
                    "agents-md-imports",
                    f"AGENTS.md line {number} mentions @{target}, and that file exists, so Claude Code imports "
                    f"it; Codex and agy do not.",
                    "Write the path without @, or put it in backticks.",
                )
            )
    if not at_home and instructions.HANDOFF not in text:
        out.append(
            Finding(
                "info",
                "agents-md-no-handoff-rules",
                "AGENTS.md does not mention HANDOFF.md, so an agent may miss the notes that the last one left.",
                "Run `xa init`: it adds the two handoff rules at the end."
                if instructions.AGENTS in init_changes
                else "Add a rule about it yourself: `xa init` does not change AGENTS.md here.",
            )
        )
    todos = [] if at_home else todo_lines(text)
    if todos:
        message = f"{guide.todo_note(len(todos))}: {', '.join(map(str, todos))}."
        out.append(Finding("info", "agents-md-todo", message, guide.ASK_AN_AGENT))
    return out


def _is_user_claude_dir(folder: Path, home: Path) -> bool:
    """~/.claude/CLAUDE.md is Claude's user-level file; it does not stop AGENTS.md."""
    if same_path(folder, home):
        return True
    real = homes.real_home()
    return real is not None and same_path(folder, real)


def _fix_for_claude_md(project: Path, path: Path, init_changes: set[str]) -> str:
    """What to do about the project's own CLAUDE.md when it hides AGENTS.md."""
    if instructions.CLAUDE in init_changes:
        return f"Run `xa init`: CLAUDE.md becomes the line {instructions.POINTER}, and its content is in AGENTS.md."
    link = instructions.link_as_text(instructions.CLAUDE, decode_for_display(path.read_bytes()))
    if link is not None:
        return link
    try:
        if instructions.is_private(project, instructions.CLAUDE):
            return f"git ignores it, so its text may be private: {instructions.FOR_CLAUDE_ONLY}."
    except XaError:
        pass  # xa cannot read .gitignore: that has a finding of its own
    return f"Merge it into AGENTS.md, then make CLAUDE.md a single line: {instructions.POINTER}"


def _check_claude_md(project: Path, home: Path, claude: Path | None, init_changes: set[str]) -> list[Finding]:
    """CLAUDE.md files that stop Claude Code from reading AGENTS.md.

    claude: Claude Code's settings folder (UserDirs.claude). Its CLAUDE.md is the
    user-level file, like ~/.claude/CLAUDE.md, so it does not count.
    """
    if instructions.claude_reads_agents(project):
        return []  # AGENTS.md is loaded through it, whatever other CLAUDE.md files there are
    out = []
    for folder in ancestors(project):
        for rel in CLAUDE_FILES:
            path = folder / rel
            if not path.is_file():
                continue
            if rel == ".claude/CLAUDE.md" and (
                _is_user_claude_dir(folder, home) or (claude is not None and same_folder(folder / ".claude", claude))
            ):
                continue
            fix = "Move its content into AGENTS.md (or .claude/rules/), then delete it."
            if folder == project and rel == instructions.CLAUDE:
                fix = _fix_for_claude_md(project, path, init_changes)
            out.append(
                Finding(
                    "error",
                    "claude-md-shadows-agents-md",
                    f"{_show(path, project, home)} exists, so Claude Code does not read AGENTS.md.",
                    fix,
                )
            )
    return out


def _check_other_instructions(project: Path) -> list[Finding]:
    out = []
    if (project / "GEMINI.md").is_file():
        out.append(
            Finding(
                "warning",
                "gemini-md-present",
                "GEMINI.md exists; agy also reads it, so the rules may be split or repeated.",
                "Merge it into AGENTS.md and delete it.",
            )
        )
    if (project / ".github" / "copilot-instructions.md").is_file():
        out.append(
            Finding(
                "warning",
                "copilot-instructions-present",
                ".github/copilot-instructions.md exists; Copilot reads it in addition to AGENTS.md.",
                "Merge it into AGENTS.md and delete it.",
            )
        )
    if (project / ".github" / "instructions").is_dir():
        out.append(
            Finding(
                "warning",
                "copilot-instructions-dir-present",
                ".github/instructions/ exists; Copilot applies its files in addition to AGENTS.md.",
                "Move rules every tool should follow into AGENTS.md.",
            )
        )
    return out


def _check_skill_dirs(project: Path, at_home: bool) -> list[Finding]:
    """One folder holds the skills and the other is a link to it, or both have their own (project.skills_layout)."""
    layout = "agents" if at_home else project_mod.skills_layout(project)
    if layout == "both":
        counts, _names = project_mod.compare_skills(project)
        return [
            Finding(
                "info",
                "claude-skills-not-linked",
                f".claude/skills and .agents/skills are both real folders: {counts}. Different copies are normal when "
                "another tool generates one version per agent.",
                "Nothing to do in that case. `xa link` lists the names.",
            )
        ]
    real, link = project_mod.skill_sides(project, layout)
    state = entry_state(link, real)
    out = []
    for folder, missing in ((real, not os.path.isdir(real)), (link, state == "missing")):
        shown = rel_display(folder, project)
        if missing:
            out.append(
                Finding(
                    "warning",
                    f"{SKILL_FOLDERS[shown][0]}-missing",
                    f"{shown} not found; {SKILL_FOLDERS[shown][1]}.",
                    SKILLS_FIX_AT_HOME if at_home else "Run `xa link`.",
                )
            )
    shown = rel_display(link, project)
    other = rel_display(real, project)
    code = SKILL_FOLDERS[shown][0]
    if state in ("dir", "file"):
        fix = "Run `xa link`: it replaces the empty folder." if state == "dir" else "Move it away, then run `xa link`."
        out.append(
            Finding(
                "warning",
                f"{code}-not-linked",
                f"{shown} is a real {'folder' if state == 'dir' else 'file'}, not a link to {other}, so Claude Code "
                "sees different skills than the other tools.",
                SKILLS_FIX_AT_HOME if at_home else fix,
            )
        )
    elif state in ("wrong", "broken"):
        target = link_target_display(link, project)
        detail = "which does not exist" if state == "broken" else f"not {other}"
        if not at_home and project_mod.left_by_a_move(link, real) is not None:
            fix = "Run `xa link`: it replaces the link."
        else:
            fix = f"Remove the link ({REMOVE_LINK_COMMAND} {shown})" + (
                ", then share skills one at a time with `xa skills share NAME`." if at_home else ", then run `xa link`."
            )
        message = f"{shown} is a {link_kind(link)} to {target}, {detail}."
        out.append(Finding("error", f"{code}-link-{state}", message, fix))
    return out


def _check_skill_name_case(root: Path, names: list[str]) -> list[Finding]:
    """Skill folders whose names differ only in case (names as os.listdir gives them).

    Linux keeps them apart; Windows and macOS have one folder for both names.
    """
    groups: dict[str, list[str]] = {}
    for name in names:
        if not name.startswith(".") and os.path.isdir(root / name):
            groups.setdefault(ascii_lower(name), []).append(name)
    out = []
    for _key, group in sorted(groups.items()):
        if len(group) > 1:
            where = " and ".join(f".agents/skills/{name}" for name in sorted(group))
            out.append(
                Finding(
                    "warning",
                    "skill-name-case",
                    f"{where} differ only in case: Linux keeps them apart, but on Windows and macOS they clash "
                    "(one folder for both names), so a checkout there gets only one of them.",
                    "Rename them so the names differ by more than case, or merge them into one skill.",
                )
            )
    return out


def _check_skills(project: Path) -> list[Finding]:
    root = project / ".agents" / "skills"
    if not os.path.isdir(root):
        return []
    names = sorted(os.listdir(root))
    out = _check_skill_name_case(root, names)
    for name in names:
        if name.startswith("."):
            continue
        folder = root / name
        shown = f".agents/skills/{name}"
        if is_link(folder):
            out.append(
                Finding(
                    "warning",
                    "skill-folder-is-link",
                    f"{shown} is a {link_kind(folder)}; agy does not list skills whose own folder is a link "
                    "(tested on Windows).",
                    "Make it a real folder (the whole .agents/skills may be a link).",
                )
            )
        out.extend(spelling_findings("skill-md-case", folder, shown, skills.SKILL_FILE, "the tools do not see this skill"))
        skill_md = folder / skills.SKILL_FILE
        if os.path.islink(skill_md):  # never followed: its target may be a network path
            if not is_link(folder):
                out.append(skills.skill_md_symlink(f"{shown}/{skills.SKILL_FILE}"))
            continue
        if not skills.has_skill_file(folder):
            continue
        out.extend(_check_skill_md(shown, name, decode_for_display(skill_md.read_bytes())))
    return out


def _check_skill_md(shown: str, folder_name: str, text: str) -> list[Finding]:
    fm = parse_frontmatter(text)
    if fm is None:
        return [
            Finding(
                "error",
                "skill-frontmatter-missing",
                f"{shown}/SKILL.md has no frontmatter.",
                "Add name and description between --- lines at the top.",
            )
        ]
    out = []
    for key in ("name", "description"):
        if not (fm.fields.get(key) or "").strip():
            out.append(
                Finding(
                    "error",
                    f"skill-{key}-missing",
                    f"{shown}/SKILL.md has no {key} in its frontmatter.",
                    f"Add a {key}: line to the frontmatter.",
                )
            )
    name = (fm.fields.get("name") or "").strip()
    if name and name != folder_name:
        out.append(
            Finding(
                "warning",
                "skill-name-mismatch",
                f"{shown}/SKILL.md has name {name!r}, but the folder is {folder_name!r}.",
                "Rename the folder or the name so they match.",
            )
        )
    extra = [k for k in fm.keys if k not in SPEC_FIELDS]
    if extra:
        out.append(
            Finding(
                "info",
                "skill-unknown-fields",
                f"{shown}/SKILL.md uses fields outside the Agent Skills spec: {', '.join(extra)}.",
                "Fine for tools that know them; other tools ignore them.",
            )
        )
    return out


def _check_gitignore(project: Path, at_home: bool) -> list[Finding]:
    try:
        lines = gitignore.read_lines(project) or []
    except UnsafePathError as exc:
        return [
            Finding(
                "warning",
                "gitignore-unreadable",
                f"Cannot read .gitignore: {exc}",
                "Make .gitignore a regular file inside the project.",
            )
        ]
    except XaError as exc:
        return [
            Finding(
                "warning",
                "gitignore-unreadable",
                f"Cannot read .gitignore: {exc}.",
                "Save .gitignore as UTF-8 (keep its lines), then run `xa doctor` again.",
            )
        ]
    out = []
    for entry, repo in project_mod.gitignore_states(project, lines).items():
        path = entry.removeprefix("/")
        state = repo.state
        # A tracked path stays in git after the line is added: say both steps at once.
        untrack = (
            f" Then run `{gitignore.untrack_command(project, path)}`: git tracks {path} now (the files on disk stay)."
            if state != gitignore.IGNORED and gitignore.is_tracked(project, path)
            else ""
        )
        if state == gitignore.MISSING:
            folder_only = any(line in (f"{path}/", f"/{path}/") for line in lines)
            hint = f" A line that ends in / matches folders only, and {path} is a link." if folder_only else ""
            if repo.bang is not None:
                hint += f" Line {repo.bang.line} of {repo.bang.file} ({repo.bang.pattern}) un-ignores it."
            out.append(
                Finding(
                    "warning",
                    "gitignore-missing-entry",
                    f"The repository's .gitignore does not ignore {path}, so `git add -A` would commit it.{hint} "
                    f"Rules in .git/info/exclude or a global excludes file do not count: clones do not have them.",
                    (
                        f"Add the line {entry} at the end of .gitignore."
                        if at_home
                        else f"Run `xa init`, or add the line {entry} at the end of .gitignore."
                    )
                    + untrack,
                )
            )
        elif state == gitignore.IGNORED and gitignore.is_tracked_despite_rule(project, path):
            out.append(
                Finding(
                    "warning",
                    "gitignore-entry-tracked",
                    f"git tracks {path}, so its .gitignore rule has no effect: git keeps committing its changes.",
                    f"Run `{gitignore.untrack_command(project, path)}`. git stops tracking it; the files on disk stay.",
                )
            )
        elif state == gitignore.UNIGNORED and repo.bang is not None:
            problem, fix = project_mod.unignored_text(entry, repo.bang)
            out.append(Finding("warning", "gitignore-entry-unignored", problem[:1].upper() + problem[1:], fix + untrack))
    out.extend(
        Finding(
            "info",
            "gitignore-ignores-skills",
            f".gitignore lists {folder}, the folder that holds the skills, so `git add -A` skips new files in it.",
            f"Remove the line for {folder} if the skills belong in the repo.",
        )
        for folder in ([] if at_home else project_mod.ignored_real_folders(project, lines))
    )
    if gitignore.has_entry(lines, project_mod.OLD_HANDOFF_LINE):
        out.append(
            Finding(
                "info",
                "gitignore-old-handoff-entry",
                ".gitignore still lists .agents/HANDOFF.md; the handoff file is now HANDOFF.md at the repo root.",
                "Remove the old line; keep /HANDOFF.md.",
            )
        )
    return out


def _check_leftovers(project: Path) -> list[Finding]:
    """Folders a `xa link --migrate` set aside and did not finish deleting. Report only."""
    out = []
    for leftover in find_leftovers(project / ".claude", "skills"):
        message, fix, alone = project_mod.leftover_note_for(project, leftover)
        out.append(Finding("warning", "xa-old-leftover", message, fix, alone))
    return out


def _check_handoff(project: Path) -> list[Finding]:
    path = project / "HANDOFF.md"
    if not path.is_file():
        return []
    fm = parse_frontmatter(decode_for_display(path.read_bytes()))
    if fm is None or (fm.fields.get("status") or "").strip().lower() != "open":
        return []
    return [
        Finding(
            "info",
            "handoff-open",
            "HANDOFF.md at the repo root has status: open; a previous session left work to pick up.",
            "Read it before starting, or use the resume skill.",
        )
    ]


def _check_mcp(project: Path, at_home: bool) -> list[Finding]:
    if not os.path.lexists(project / mcp.SOURCE_NAME):
        names = mcp.servers_without_source(project)
        if at_home or not names:  # at home these are the user's own settings
            return []
        message = f"no .mcp.json, so Claude Code and Copilot CLI do not have these MCP servers: {', '.join(names)}"
        return [Finding("info", "mcp-json-missing", message, "Run `xa mcp` to give them to every tool.")]
    return [
        Finding("warning", "mcp-out-of-date", f"xa mcp --check fails: {problem}", "Run `xa mcp`.")
        for problem in mcp.check_problems(project)
    ]


def check_project(project: Path, home: Path, dirs: UserDirs | None = None) -> list[Finding]:
    claude = dirs.claude if dirs is not None else None
    conflict = homes.home_conflict(project, home, claude)
    findings = []
    if conflict is not None:
        findings.append(
            Finding(
                "warning",
                "project-is-home",
                f"{conflict}; xa init, xa link and xa mcp refuse to run here.",
                f"Run xa doctor in a project folder. {SKILLS_FIX_AT_HOME}",
            )
        )
    at_home = conflict is not None
    init_changes = set() if at_home else _init_changes(project)
    return [
        *findings,
        *_check_agents_md(project, home, at_home, init_changes),
        *([] if at_home else spelling_findings("agents-md-case", project, "", "AGENTS.md", "the tools do not read it")),
        *_check_claude_md(project, home, claude, init_changes),
        *_check_other_instructions(project),
        *_check_skill_dirs(project, at_home),
        *_check_skills(project),
        *_check_leftovers(project),
        *_check_gitignore(project, at_home),
        *_check_handoff(project),
        *_check_mcp(project, at_home),
    ]


# --- user-level checks -------------------------------------------------------------------------


def _check_environment(dirs: UserDirs) -> list[Finding]:
    """Variables (and Claude Code settings) that move the tools' folders. See homes.

    With --home or XA_HOME xa follows none of them; it only notes a settings file it does not follow.
    """
    home = dirs.home
    lookup = dirs.lookup
    if dirs.explicit:
        if lookup.ignored is None:
            return []
        return [
            Finding(
                "info",
                "claude-config-dir-not-followed",
                f"{home_display(lookup.ignored, home)} sets env.CLAUDE_CONFIG_DIR, which moves Claude Code's "
                "settings folder. With --home or XA_HOME, xa does not follow it: it uses ~/.claude.",
                "Run xa without --home and XA_HOME to follow it.",
            )
        ]
    out = homes.problem_findings(dirs)
    out.extend(
        Finding(
            "info",
            "claude-settings-unreadable",
            f"{home_display(path, home)} is not a JSON object xa can read, so xa takes it as setting no "
            "CLAUDE_CONFIG_DIR.",
            "Check the file: Claude Code reads env.CLAUDE_CONFIG_DIR from it.",
        )
        for path in lookup.unreadable
    )
    if lookup.chained is not None and dirs.claude is not None:
        out.append(
            Finding(
                "info",
                "claude-config-dir-chained",
                f"{home_display(lookup.chained, home)} names yet another folder in env.CLAUDE_CONFIG_DIR "
                f'("{lookup.chained_to}"). xa follows one step only and uses {home_display(dirs.claude, home)}; '
                "whether Claude Code moves on again is not tested.",
                "Run `claude auth status`: its configDirectory is the folder Claude Code uses. If it differs, set "
                "CLAUDE_CONFIG_DIR to that folder.",
            )
        )
    if dirs.copilot is not None and not same_path(dirs.copilot, dirs.home / ".copilot"):
        shown = home_display(dirs.copilot, dirs.home)
        out.append(
            Finding(
                "warning",
                "copilot-home-set",
                f"COPILOT_HOME is set ({shown}); Copilot CLI then does not read ~/.agents/skills, so shared "
                "skills are not visible to it.",
                f"Unset COPILOT_HOME, or link (or copy) each skill Copilot CLI needs into {shown}/skills "
                "yourself; xa does not manage that folder.",
            )
        )
    return out


TOOL_NAMES = {"claude": "Claude Code", "codex": "Codex", "agy": "agy", "copilot": "Copilot CLI"}
_UNSAFE_PATH_NOTE = " The source path has characters a shell would act on, so it is shown on its own; quote it."


def _sync_command(source: Path | None, home: Path, only: list[str] | None = None) -> tuple[str, str]:
    """(the xa sync command that regenerates targets from source, a path to show on its own).

    A source path with characters a shell acts on never goes into the command
    the user copies; the command then says where the path goes.
    """
    words = "xa sync" + (f" --only {','.join(only)}" if only else "")
    if source is None or same_path(source, home / sync.SOURCE_REL):
        return words, ""
    path = Path(os.path.abspath(source)).as_posix()
    if shell_safe(path):
        return f'{words} --source "{path}"', ""
    return f"{words} --source <the path below>", path


def _note(path: str) -> str:
    return _UNSAFE_PATH_NOTE if path else ""


def _check_sync(dirs: UserDirs) -> list[Finding]:
    home = dirs.home
    out = []
    recorded = sync.recorded_sources(dirs)
    displays = sorted(set(recorded.values()))
    source = None
    if len(displays) > 1:
        out.append(
            Finding(
                "warning",
                "sync-mixed-sources",
                f"xa sync targets were generated from different sources: {', '.join(displays)}.",
                "Run `xa sync --source FILE` with the source you keep.",
            )
        )
    elif displays:
        source = sync.source_from_display(displays[0], home)
        if network_reference(displays[0], home):  # never open it: see is_network_path
            out.append(
                Finding(
                    "info",
                    "sync-source-network",
                    f"{', '.join(sorted(recorded))} were generated from {displays[0]}, a network location. xa did "
                    "not check them: it does not open network paths it reads from files.",
                    "To check them, run `xa sync --check` with --source set to that path.",
                )
            )
            return out
    try:
        plan = sync.plan_sync(home, source, dirs=dirs)
    except sync.SourceMissing:
        if not recorded:
            return [
                Finding(
                    "info",
                    "sync-not-configured",
                    f"~/{sync.SOURCE_REL.as_posix()} not found; xa sync is not in use.",
                    "Write shared instructions there, then run `xa sync`.",
                )
            ]
        if source is None:  # the targets name different sources; the default is missing too
            named = ", ".join(f"{name} from {shown}" for name, shown in sorted(recorded.items()))
            out.append(
                Finding(
                    "warning",
                    "sync-source-missing",
                    f"The default source ~/{sync.SOURCE_REL.as_posix()} does not exist, and the targets name "
                    f"different sources: {named}.",
                    "Run `xa sync --source FILE` with the source you keep, or run `xa sync --remove`.",
                )
            )
            return out
        command, path = _sync_command(source, home)
        out.append(
            Finding(
                "warning",
                "sync-source-missing",
                f"{', '.join(sorted(recorded))} were generated from {home_display(source, home)}, which does "
                "not exist.",
                f"Restore the source and run `{command}`, or run `xa sync --remove`.{_note(path)}",
                path,
            )
        )
        return out
    except XaError as exc:
        return [*out, Finding("warning", "sync-source-invalid", exc.oneline(), "Fix the source, then run `xa sync`.")]
    # A block-mode target that exists without an xa block was never synced: the user's own
    # file, which they may have left out on purpose (xa sync --only).
    unsynced = {
        tp.name
        for tp in plan.targets
        if tp.action == "update" and tp.name not in sync.FILE_MODE_TARGETS and not sync.has_block(tp.old)
    }
    # Plain `xa sync` also creates missing targets and adds blocks to unsynced ones; suggest only what
    # updates the targets xa wrote.
    others = unsynced or any(tp.action == "create" for tp in plan.targets)
    stale = [tp.name for tp in plan.targets if tp.action not in ("create", "unchanged", "refused")]
    stale = [name for name in stale if name not in unsynced]
    for tp in plan.targets:
        if sync.target_problem(dirs, tp.name) is not None:
            continue  # said once, by the *-invalid warning (_check_environment)
        shown = home_display(tp.path, home)
        if tp.action == "refused":
            out.append(Finding("warning", "sync-refused", f"{shown}: {tp.refused}", "See `xa sync --dry-run`."))
        elif tp.name in unsynced:
            tool = TOOL_NAMES[tp.name]
            command, path = _sync_command(source, home, [tp.name])
            out.append(
                Finding(
                    "info",
                    "sync-target-unsynced",
                    f"{shown} has no xa block: xa sync has not written to it, so {tool} does not get the "
                    "shared instructions.",
                    f"Run `{command}` if you want them there.{_note(path)}",
                    path,
                )
            )
        elif tp.action == "create":
            # Not a stale copy: the user may not use this tool at all.
            tool = TOOL_NAMES[tp.name]
            command, path = _sync_command(source, home, [tp.name])
            out.append(
                Finding(
                    "info",
                    "sync-target-missing",
                    f"{shown} does not exist, so {tool} does not get the shared instructions.",
                    f"Run `{command}` if you use {tool}.{_note(path)}",
                    path,
                )
            )
        elif tp.action != "unchanged":
            command, path = _sync_command(source, home, stale if others else None)
            out.append(
                Finding(
                    "warning",
                    "sync-out-of-date",
                    f"{shown} is out of date with {plan.source_display}.",
                    f"Run `{command}`.{_note(path)}",
                    path,
                )
            )
        out.extend(Finding("warning", "sync-notice", w, "Shorten the shared source.") for w in tp.warnings)
    override = sync.codex_override_warning(dirs)
    if override and dirs.codex is not None:
        out.append(
            Finding(
                "warning",
                "codex-override-present",
                override + ".",
                f"Move its rules into the shared source (or {home_display(dirs.codex / 'AGENTS.md', home)}) "
                "and delete it.",
            )
        )
    old_rule = sync.stale_claude_target(dirs)
    if old_rule is not None:
        now = sync.claude_rules(dirs)
        where = f"it reads {home_display(now, home)} instead" if now else "CLAUDE_CONFIG_DIR moves its settings folder"
        out.append(
            Finding(
                "info",
                "sync-stale-claude-target",
                f"{home_display(old_rule, home)} was written by xa sync, but Claude Code no longer reads it: {where}.",
                "Delete it yourself if you no longer need it; xa does not delete it.",
            )
        )
    return out


def check_global(home: Path, dirs: UserDirs | None = None) -> list[Finding]:
    dirs = dirs or UserDirs.for_home(home)
    return [*_check_environment(dirs), *_check_sync(dirs), *skills.scan(dirs).findings]


def run_doctor(
    home: Path,
    project: Path,
    no_global: bool = False,
    as_json: bool = False,
    dirs: UserDirs | None = None,
) -> int:
    if not project.is_dir():
        raise XaError(f"project folder {project.as_posix()} not found")
    findings = check_project(project, home, dirs)
    if not no_global:
        findings.extend(check_global(home, dirs))
    if as_json:
        emit_json([f.to_dict() for f in findings])
    else:
        say(f"xa doctor: {home_display(project, home)}", *format_findings(findings), summarize(findings))
    return 1 if has_errors(findings) else 0
