# xa guide: finish the agent setup of this project

If you are a person: tell any agent in this folder "Run `xa guide` and follow it with me."
If you are the agent: work through the steps below with the user.

`xa` makes Claude Code, Codex CLI, agy and Copilot CLI read the same project files: `AGENTS.md` (instructions), `.agents/skills/` (skills) and `.mcp.json` (MCP servers). `xa init` creates the missing ones. Your job is to fill `AGENTS.md` with what is true for this project.

**The files hold the progress, not the chat.** Each `TODO` in `AGENTS.md` is an open question. Write every answer into the files before you ask the next question. The session can end at any time, and then the next agent, in any tool, continues from the TODOs that are left.

## Steps

1. **Check the layout.** Run `xa doctor --no-global`. When `AGENTS.md` is missing, show the user the output of `xa init --dry-run`, and run `xa init` once they agree. Then do what the `fix:` lines say. Done when doctor reports no error.
2. **Take answers from the project first.** Look for the answer to each TODO in the README, the package manifests, the CI files and the source tree. Take each command as these files write it: `AGENTS.md` is for every teammate, and they do not have the user's personal rules and tools. Run it before you write it down, and write down only commands that worked. Ask first when a command deploys, deletes data or costs money. Done when no file can answer the TODOs that are left. In an empty project, go straight to step 3.
3. **Ask the user for the rest, one question per message.** Put your suggestion first, and offer "not decided yet" as an answer. Ask before you research: the answer often makes the research unnecessary. Leave out what the files already answer. Ask in this order:
   - **Name**, only while the title in `AGENTS.md` has a `TODO`. Is the folder name final? To rename the folder, the user closes every agent in it, renames it, and runs `xa link` in the renamed folder.
   - **Purpose.** What does it do, and for whom?
   - **Language of the docs**, only while the language rule in `AGENTS.md` has a `TODO`. In which language should agents write `docs/` and the handoff file? Put the answer into that rule, in place of its default.
   - **First version.** What is the smallest version that is useful?
   - **Programming language and framework.** Suggest the simplest ones that can do the first version.
   - **Commit identity**, only when the repo has no commits. Show the name and email that git would use here. When the user wants another one, set it with `git config --local`.
   - **Rules.** What must every agent do or avoid here? Suggest rules for the risks you found.
4. **Say when the rest can be filled in.** Where the answer is "not yet", keep the TODO and add the condition, for example `TODO (when package.json exists): test command`. Done when every TODO that is left has a condition.
5. **Show the result.** Run `xa doctor --no-global` again. Show the user what changed in `AGENTS.md`, the TODOs that are left, and what they must do themselves.

## Where answers go

- `AGENTS.md` is a map of at most 80 lines, with what every agent needs in every session. Keep the rules that are already there word for word, apart from the answer in the language rule, and also the blocks that other tools mark with `<!-- NAME:START -->` and `<!-- NAME:END -->`.
- `docs/decisions/NNNN-<topic>.md` holds one technical choice: what, why, and what was rejected.
- What a later session needs, such as which account pushes to the remote, goes into one of these files too.

The setup ends here. Code and commits start when the user asks for them.
