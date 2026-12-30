# cross-agent

English | [繁體中文](README.zh-TW.md)

Research and tools that let engineers share knowledge and context when they switch between Claude Code, Codex CLI, Antigravity CLI (`agy`) and GitHub Copilot CLI.

| Looking for | Go to |
|---|---|
| The research | [docs/README.md](docs/README.md) |
| What was decided, and why | [docs/decisions/README.md](docs/decisions/README.md) |
| How to use it in your own project | [kit/README.md](kit/README.md) |

These three pages are in Traditional Chinese.

## How it works

The project layer comes first: everything a teammate needs after cloning the repo lives in the project itself (decision [0010](docs/decisions/0010-project-layer-first.md)).

1. `AGENTS.md` at the repo root holds the project's rules and a map of its knowledge. All four tools read it. An existing `CLAUDE.md` becomes one line, `@AGENTS.md`.
2. Project knowledge lives in `docs/` and is reviewed together with the code.
3. Before you switch agents, the `handoff` skill writes `HANDOFF.md` at the repo root. The next agent picks up the work with the `resume` skill.
4. Skills live in `.agents/skills/`. Claude Code sees them through a link, `.claude/skills`. If a project only has `.claude/skills/`, the link points the other way and no files move.
5. The project's MCP servers are listed in `.mcp.json`. `xa mcp` generates the settings for Codex and `agy` from it.

If a project already has one of these files, xa starts from it and adds the missing side. If the two sides differ, xa does not guess: you choose (decision [0012](docs/decisions/0012-any-existing-file-as-start.md)).

After you run `xa init` in a project, tell any agent: "Run `xa guide` and follow it with me." The agent looks for answers in the project's files, asks you about the rest one question at a time, and fills in `AGENTS.md` (decision [0013](docs/decisions/0013-guide-command-for-setup.md)).

The global layer is optional and holds only personal preferences. You write your personal rules once, and `xa sync` copies them to where each of the four tools reads them. `xa skills` shares your personal skills.

`xa` is the small command-line tool in this repo. It sets up the structure above, checks it for drift, and syncs personal rules and skills.

Claude Code users can get `xa` as a plugin: the repo `cc-xa`, under the same GitHub account as this one, bundles a copy of the tool, four skills, and one line at session start when a handoff is open (decision [0014](docs/decisions/0014-claude-code-plugin.md)).

## License

MIT. The full text is in [LICENSE](LICENSE).
