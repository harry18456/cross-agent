# <!-- TODO: project name -->

<!-- TODO: Two or three sentences: what this project does, who uses it, main languages and frameworks. -->

## Where things are

| Looking for | Go to |
|---|---|
| How the system works | `docs/` <!-- TODO: e.g. docs/architecture.md --> |
| Decisions and their reasons | `docs/` <!-- TODO: e.g. docs/decisions/ --> |
| Unfinished work from the last agent or session | `HANDOFF.md` at the repo root (exists only while work is in flight) |
| Agent skills for this project | `.agents/skills/` |

<!-- TODO: Add rows for other places an agent needs: source layout, config, scripts. -->

## Build and test

<!-- TODO: Replace with the exact commands. Agents run them as written. -->

- Setup: `TODO`
- Test: `TODO`
- Lint and format: `TODO`

## Rules

1. **Existing code wins.** When this file or anything in `docs/` disagrees with the code, follow the code and tell the user what disagrees and where.
2. **Knowledge lives in `docs/`.** Write lasting project knowledge, such as how things work and decisions with their reasons, in `docs/`. Write a decision down as soon as you or the user makes it, before the code that depends on it: a session can end without warning. When you change behavior, update the docs that describe it in the same change.
3. **Check for a handoff first.** Before starting work, open `HANDOFF.md` at the repo root by its path (it is gitignored, so file search may skip it). If its frontmatter says `status: open`, continue from its Next steps with the `resume` skill (`.agents/skills/resume/SKILL.md`).
4. **Hand off when you stop.** When you stop with work unfinished, or the user wants to switch to another agent, write `HANDOFF.md` at the repo root with the `handoff` skill (`.agents/skills/handoff/SKILL.md`). When the work it describes is finished, use the same skill to set `status: done`.
5. **Language.** Write `docs/` and the handoff file in the language that `docs/` already uses, or in the user's language while `docs/` is empty. <!-- TODO: Replace with one language, e.g. Traditional Chinese. -->

<!-- TODO: Add project rules: code style, naming, commands to avoid, review process. -->
