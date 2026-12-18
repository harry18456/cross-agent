# GitHub Copilot CLI：知識與 context 的原生機制

- 研究日期：2026-12-14
- 適用版本：Copilot CLI **1.0.125**（2026-12-11 發佈；[changelog.md](https://github.com/github/copilot-cli/blob/main/changelog.md) 最新一節，且 [npm `@github/copilot`](https://www.npmjs.com/package/@github/copilot) 的 `latest` dist-tag 也是 `1.0.125`；`prerelease` 為 `1.0.126-4`）
- 研究對象：獨立的終端 agent `copilot`（[github/copilot-cli](https://github.com/github/copilot-cli)）。不含已退役的 `gh copilot` extension，也不含 IDE 內的 Copilot Chat。
- 本機狀態：這台機器沒有安裝 standalone CLI（PATH 上的 `copilot` 只是 VS Code 的 shim），所以下面每一項都來自文件、repo 或 changelog，沒有在本機驗證。
- 標示方式：沒有另外標示的條目都來自 docs.github.com 官方文件。「release notes」指 repo 的 `changelog.md`，「第三方／未驗證」表示來源不是官方。

---

## 1. 摘要

- **指令檔全部合併，沒有優先序。** CLI 會同時載入 `AGENTS.md`、`CLAUDE.md`（含 `.claude/CLAUDE.md`）、`GEMINI.md`、`.github/copilot-instructions.md`、`.github/instructions/**/*.instructions.md`、`.claude/rules/**/*.md` 和使用者層級檔案。內容完全相同的檔案會去重，但文件明說「沒有定義一般性的優先順序」（[add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions#how-multiple-instruction-files-interact)）。
- **Skills 共用目錄已到位。** 專案層讀 `.github/skills`、`.agents/skills`、`.claude/skills`；個人層讀 `~/.copilot/skills`、`~/.agents/skills`。**`~/.claude/skills` 不讀**：1.0.36 起已移除 `~/.claude/` 的載入（[command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#skill-locations)；[release notes 1.0.36](https://github.com/github/copilot-cli/blob/main/changelog.md)）。
- **對 Claude Code 專案層設定的相容面很廣**：`.claude/rules`、`.claude/agents`、`.claude/commands`、`.claude/settings.json` 的 hooks／plugins 子集、Claude 格式的 hook matcher、`.claude-plugin/` 的 plugin 與 marketplace、Claude 式 `.mcp.json`。官方文件直接用 `copilot plugin marketplace add anthropics/claude-code` 當範例。**使用者層 `~/.claude/` 一律不讀。**
- **記憶在伺服器端，不能以檔案形式攜帶。** Copilot Memory 存在 GitHub：repository facts 綁定單一 repo，user preferences 綁定使用者（或其 billing entity），預設 90 天沒被強化就過期。CLI 可以用 `copilot memories import` 匯入 JSONL，但文件沒有給一般使用者的匯出功能（[copilot-memory](https://docs.github.com/en/copilot/concepts/prompting-and-context/copilot-memory)）。
- **單一工具就能跑多家模型**：Claude（預設 `claude-sonnet-5.5`）、GPT（含 `gpt-5.3-codex`）、Gemini，另外支援 BYOK（OpenAI 相容、Azure、Anthropic、Ollama）（[supported models](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#supported-models)；[about](https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli#using-your-own-model-provider)）。
- **讓其他程式呼叫的介面**：`copilot -p`（可加 `--output-format json` 輸出 JSONL）、`--acp` ACP server（public preview）、Copilot SDK（JSON-RPC）。**沒有原生 MCP server 模式**，只有第三方包裝。Session 存在 `~/.copilot/session-state/<id>/events.jsonl`，預設會同步到 GitHub 帳號。

---

## 2. 指令檔（instructions / rules）

### 2.1 讀取位置

| 位置 | 範圍與行為 | 來源 |
|---|---|---|
| `AGENTS.md` | Git root 與 cwd。how-to 頁說「standard locations」還包括兩者之間的中間目錄，以及正在處理的檔案路徑上的目錄（兩頁說法不一致，見 §10） | [add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions#types-of-custom-instructions)、[command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-instructions-locations) |
| `CLAUDE.md`、`.claude/CLAUDE.md` | 同上 | 同上；[release notes 1.0.115](https://github.com/github/copilot-cli/blob/main/changelog.md)（「Read project instructions from .claude/CLAUDE.md」） |
| `GEMINI.md` | 同上，但**不展開 `@` 引用** | [add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions#referencing-other-files) |
| `.github/copilot-instructions.md` | 全 repo 適用；Git root 與 cwd | 同上 |
| `.github/instructions/**/*.instructions.md` | 依路徑套用（frontmatter `applyTo`，可用字串或陣列），**不在中間目錄搜尋** | 同上 |
| `.claude/rules/**/*.md` | 讀法同 `*.instructions.md`，以 frontmatter `paths`（或 `applyTo`）限定範圍 | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-instructions-locations)；[release notes 1.0.89](https://github.com/github/copilot-cli/blob/main/changelog.md) |
| `$HOME/.copilot/copilot-instructions.md` | 使用者層，套用到所有 repo | [add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions) |
| `$HOME/.copilot/instructions/**/*.instructions.md` | 使用者層，模組化 | 同上 |
| `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` | 以逗號分隔的額外目錄，從中讀 `AGENTS.md` 與 `*.instructions.md`；1.0.107 起支援 `~/` | 同上；[release notes 1.0.107](https://github.com/github/copilot-cli/blob/main/changelog.md) |
| `COPILOT_HOME` | 設定後取代上面兩個 `$HOME/.copilot` 位置 | 同上 |

**沒有讀的位置：**
- **組織層 instructions**：[custom-instructions-support](https://docs.github.com/en/copilot/reference/custom-instructions-support#copilot-cli) 的 Copilot CLI 段只列 repository-wide、path-specific、agent 與 personal 四類。組織層 instructions 只出現在 GitHub.com 上的 Copilot Chat、cloud agent 和 code review。
- **使用者層的 `~/.claude/CLAUDE.md`、`~/.codex/AGENTS.md`、`~/.gemini/GEMINI.md`**：所有官方位置表都沒列，代表不讀（依文件未列推論）。

### 2.2 優先序與合併

- 所有檔案**合併**載入，「不使用以優先序為基礎的 fallback」（[about](https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli#customizing-github-copilot-cli)）。
- 重複的 `copilot-instructions.md`、repository-wide 與 agent instructions，只有**內容完全相同**時才會去重。文件沒有定義一般性的優先序，並建議「避免互相衝突的指令」（[add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions#how-multiple-instruction-files-interact)）。1.0.26 起，內容相同的 `copilot-instructions.md` 與 `CLAUDE.md` 只送一份（[release notes 1.0.26](https://github.com/github/copilot-cli/blob/main/changelog.md)）。
- 有 `applyTo` 的檔案，只在處理到符合的檔案時才注入；1.0.26 起改用表格摘要，不再整份內嵌（[release notes 1.0.26、1.0.35](https://github.com/github/copilot-cli/blob/main/changelog.md)）。
- 帶 `excludeAgent: "cloud-agent"` 的 path-specific 檔案，CLI 也會忽略（[add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)）。

### 2.3 `@` 引用

- `AGENTS.md`、`CLAUDE.md`、`.github/copilot-instructions.md` 支援 `@相對路徑`，而且可以遞迴。引用目標必須留在 repo（或本地 instructions 目錄）內；絕對路徑和 `~/` 開頭的路徑都不載入（[add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions#referencing-other-files)）。
- command reference 的寫法是「Paths can be relative ... or absolute」，和 how-to 頁衝突（見 §10）。

### 2.4 相關指令

| 指令 | 作用 | 來源 |
|---|---|---|
| `/instructions` | 檢視並逐檔啟用或停用本 session 找到的 instruction 檔 | [add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions) |
| `copilot instruction list [--json]` | 非互動列出 instruction 來源 | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#using-copilot-instruction) |
| `/init`、`copilot init` | 產生或更新 **`.github/copilot-instructions.md`**（不是 `AGENTS.md`） | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#project-initialization-for-copilot) |
| `--no-custom-instructions` | 停用從 `AGENTS.md` 等檔案載入的 instructions | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#command-line-options) |

另外兩點：
- 修改 instruction 檔不會影響進行中的 session，要 resume 或開新 session 才生效（[add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions#custom-instructions-in-use)）。
- 以 subagent 身分執行的自訂 agent，預設**不會**收到 repo instructions，要設 `include-custom-instructions: true` 才會；而且即使設了，也不繼承 `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 的內容（[command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#repository-custom-instructions-for-subagents)）。

### 2.5 與 VS Code、cloud agent 共用的檔案

- Copilot cloud agent 讀 `.github/copilot-instructions.md`、`.github/instructions/**`、`AGENTS.md`、`CLAUDE.md`、`GEMINI.md`，再加上組織層 instructions（[custom-instructions-support](https://docs.github.com/en/copilot/reference/custom-instructions-support#githubcom)）。repo 內的這些檔案與 CLI 共用。

---

## 3. Skills

### 3.1 目錄與優先序（同名時先找到者勝）

| 順序 | 位置 | 範圍 |
|---|---|---|
| 1 | `.github/skills/` | Project |
| 2 | `.agents/skills/` | Project |
| 3 | `.claude/skills/` | Project（文件稱「Claude-compatible location」） |
| 4 | 上層目錄的 `.github/skills/` 等 | Inherited（monorepo） |
| 5 | `~/.copilot/skills/` | Personal |
| 6 | `~/.agents/skills/` | Personal |
| 7 | plugin 的 `skills/` | Plugin |
| 8 | `COPILOT_SKILLS_DIRS`（逗號分隔）與設定 `skillDirectories` | Custom |
| — | `--add-dir`／`/add-dir` 加入目錄下的 `.github/`、`.agents/`、`.claude/` skills | Added root |
| 最低 | CLI 內建 skills | Built-in |
| — | 組織／企業託管的 skills（經「AHP relay」投射） | Remote |

來源：[command reference › Skill locations](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#skill-locations)、[plugin reference › Loading order](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference#loading-order-and-precedence)、[config-dir reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#configuration-file-settings)

注意事項：
- **`~/.claude/skills` 不讀。** release notes 1.0.36 寫「Custom agents, skills, and commands from ~/.claude/ are no longer loaded by the Copilot CLI」（[changelog](https://github.com/github/copilot-cli/blob/main/changelog.md)）。
- 設了 `COPILOT_HOME` 或 `--config-dir` 之後，不再從 `~/.agents/skills` 載入（[release notes 1.0.66](https://github.com/github/copilot-cli/blob/main/changelog.md)）。
- `~/.agents/skills` 是 1.0.11 加入的，用意是對齊 VS Code GHCP4A extension 的預設值（[release notes 1.0.11](https://github.com/github/copilot-cli/blob/main/changelog.md)），可見 VS Code 端也用同一路徑。
- 雲端 sandbox session 要用個人 skills，必須放在 dotfiles repo 的 `.copilot/skills`（[about-agent-skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills#finding-and-storing-skills)）。
- 可用設定 `ignoredSkillsLocations`、`disabledSkills` 排除或停用（[config-dir reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#configuration-file-settings)）。

### 3.2 是否符合 Agent Skills 開放規格

GitHub 文件明說 skills 採用開放標準 [agentskills/agentskills](https://github.com/agentskills/agentskills)，並推薦 `anthropics/skills` 作為來源（[about-agent-skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills)）。frontmatter 的逐欄比較如下：

| 欄位 | [Agent Skills 規格](https://agentskills.io/specification) | Copilot CLI（[skill frontmatter](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#skill-frontmatter-fields)） |
|---|---|---|
| `name` | 必填；1–64 字元；只能 `a-z0-9-`；不可 `--`；須等於目錄名 | 必填；最多 64 字元；允許字母（含大寫）、數字、`-`、`_`、`.`、`:`、空白（`:` 用於命名空間）。**比規格寬鬆**，文件未要求等於目錄名 |
| `description` | 必填，最多 1024 字元 | 必填，最多 1024 字元 |
| `license` | 選填 | 選填（[add-skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills)） |
| `compatibility`、`metadata` | 選填 | CLI 欄位表未列（處理方式未確認） |
| `allowed-tools` | 實驗性，**以空白分隔**的字串 | **以逗號分隔**的字串或 YAML 陣列，`"*"` 代表全部 |
| `argument-hint`、`user-invocable`、`disable-model-invocation` | 規格沒有 | Copilot 的擴充欄位 |

結論：符合規格的 skill 可以直接放進 Copilot。反過來，用 Copilot 寬鬆命名規則寫的 skill，在其他工具上可能無法通過規格驗證。`allowed-tools` 的分隔符號也不同。

另外，skill 目錄內所有檔案都會提供給 agent（[add-skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills#enabling-a-skill-to-run-a-script)）。Plugin 內兩個同名 skill 可以並存，用 `/plugin-name/skill` 區分（[command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#skill-locations)）。

### 3.3 管理指令

| 指令 | 來源 |
|---|---|
| `/skills [list\|info\|add [--project]\|remove\|reload]` | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#slash-commands-in-the-interactive-interface) |
| `copilot skill list [--json]` | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#managing-skills-non-interactively) |
| `copilot skill add <source> [--project]`：加目錄時只登記來源、不複製；加檔案或 URL 時複製內容 | 同上 |
| `copilot skill enable\|disable\|remove` | 同上 |
| 以 `/SKILL-NAME` 明確呼叫 skill | 同上 |
| GitHub CLI 的 `gh skill` 也能搜尋與安裝 skills | [about-agent-skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills) |

---

## 4. 自訂 agent、指令、hooks、plugins

### 4.1 自訂 agent

**位置與優先序**（以 ID 去重，先載入者勝；ID 由檔名去掉 `.agent.md` 或 `.md`，子目錄以 `--` 相接）：

| 順序 | 位置 |
|---|---|
| 1 | `~/.copilot/agents/`（User） |
| 2 | `.github/agents/`，從 cwd 往上找到 Git root |
| 3 | `.claude/agents/`，從 cwd 往上找到 Git root |
| 4 | `--add-dir` 加入目錄的 `.github/agents/`、`.claude/agents/` |
| 5 | plugin 的 `agents/` |
| 6 | 組織或企業層 |

組織層放在 org 的 `.github` 或 `.github-private` repo 的 `/agents`。企業層放在企業指定 org 的 `.github-private` repo 的 `/agents`。

來源：[command reference › Custom agent locations](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-agent-locations)、[invoke-custom-agents](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/invoke-custom-agents)

**Frontmatter 欄位：**
- `description`（唯一必填）
- `name`、`tools`（預設 `["*"]`）、`model`、`models`、`modelPolicy`、`reasoningEffort`
- `mcp-servers`（schema 同 `mcp-config.json`）
- `infer`、`include-custom-instructions`
- `hooks`（只在該 agent 被選用時執行，僅 CLI 支援）

來源：[command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-agent-frontmatter-fields)、[hooks reference › Agent-scoped hooks](https://docs.github.com/en/copilot/reference/hooks-reference#agent-scoped-hooks)

**使用方式：** 互動模式用 `/agent`，命令列用 `--agent=AGENT`。可設定 `customAgents.defaultLocalOnly`，只用本地 agent。

### 4.2 Subagent 與平行執行

- **內建 agents**：`explore`、`task`、`general-purpose`、`code-review`、`security-review`、`research`、`rubber-duck`。各自有預設模型，例如 `explore` 用 `gpt-5.6-luna`，`code-review` 用 `claude-sonnet-4.6`（[command reference › Built-in agents](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#built-in-agents)）。
- **`/fleet [PROMPT]`（或 `--fleet`）**：把任務拆給多個 subagent 平行執行，可在 prompt 指名自訂 agent；用 `/tasks` 監看。`--fleet` 不支援 ACP 模式（[speed-up-task-completion](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/speed-up-task-completion)、[programmatic reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference)）。
- **上限**：巢狀深度預設 6（最大 256）；同時執行數依方案而定（Free 2、Pro 4、Business 16、Enterprise 32）（[command reference › Subagent limits](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#subagent-limits)）。
- **Agent 間通訊**：工具 `list_agents`、`write_agent`（sibling／children 範圍）。另有「Sidekick agents」，會在背景依事件發佈 context（同上）。

### 4.3 Slash commands 與 prompt files

- **Prompt files（`.github/prompts/*.prompt.md`）：Copilot CLI 不支援**（cheat sheet 對照表標 ✗；VS Code 支援）（[customization cheat sheet](https://docs.github.com/en/copilot/reference/customization-cheat-sheet#ide-and-surface-support)）。
- **`.claude/commands/*.md`：支援**，作為 skill 的替代格式，指令名取自檔名。可用欄位 `argument-hint`、`description`、`allowed-tools`、`disable-model-invocation`；與同名 skill 衝突時 skill 優先（[command reference › Commands](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#commands-alternative-skill-format)；[release notes 0.0.399](https://github.com/github/copilot-cli/blob/main/changelog.md)）。
- **Extensions**（`~/.copilot/extensions/`）：Copilot 專屬機制，由 `extensions.enabled` 控制（[config-dir reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#extensions)）。

### 4.4 Hooks

**載入來源**（依下列順序全部合併；同一事件的所有 entry 都會執行）：

| 來源 | 路徑 |
|---|---|
| Policy | 平台的 policy 目錄；不受 `disableAllHooks` 影響 |
| Repository | `.github/hooks/*.json`（repo root） |
| User | `~/.copilot/hooks/*.json`（Windows 為 `%USERPROFILE%\.copilot\hooks\`） |
| Repo settings inline | `.github/copilot/settings.json`、`.github/copilot/settings.local.json` 的 `hooks` 欄位；**也讀 `.claude/settings.json`、`.claude/settings.local.json`** |
| User settings inline | `~/.copilot/settings.json` 的 `hooks`（不再讀 `config.json`） |
| Plugin | plugin 內的 `hooks.json` 或 `hooks/hooks.json` |

來源：[hooks reference › Hooks locations](https://docs.github.com/en/copilot/reference/hooks-reference#hooks-locations)

**格式：** `{ "version": 1, "hooks": { "<event>": [ ... ] } }`。
- Hook 類型：`command`（欄位 `bash`、`powershell`、`command`，CLI 另支援 `exec`+`args`）、`http`、`prompt`（[hooks reference › Hook configuration format](https://docs.github.com/en/copilot/reference/hooks-reference#hook-configuration-format)）。

**事件：**
- `sessionStart`、`sessionEnd`
- `userPromptSubmitted`、`userPromptTransformed`
- `preToolUse`、`postToolUse`、`postToolUseFailure`
- `permissionRequest`、`notification`
- `agentStop`、`subagentStart`、`subagentStop`
- `errorOccurred`、`preCompact`

來源：[hooks reference › Hook events](https://docs.github.com/en/copilot/reference/hooks-reference#hook-events)

**與 Claude Code 的相容性（官方明載）：**
- 事件名可用 camelCase（例如 `preToolUse`，payload 欄位也是 camelCase），或 PascalCase（例如 `PreToolUse`，payload 為 snake_case，文件稱「VS Code compatible format」）。
- PascalCase 的 `PreToolUse` 與 `PermissionRequest` 採用 **Claude 的 matcher 語意**：payload 的 `tool_name` 回報 Claude 工具名。文件附對照表，例如 `bash`/`powershell`→`Bash`、`view`→`Read`、`create`→`Write`、`edit`/`apply_patch`→`Edit`、`task`→`Agent`（[hooks reference › Claude-format matchers](https://docs.github.com/en/copilot/reference/hooks-reference#claude-format-matchers-pascalcase-pretooluse)）。
- release notes 1.0.6：「Hook configuration files now work across VS Code, Claude Code, and the CLI without modification by accepting PascalCase event names」，並支援「Claude Code's nested matcher/hooks structure」（[changelog 1.0.6](https://github.com/github/copilot-cli/blob/main/changelog.md)）。
- Cloud agent 只讀 repo 內的 `.github/hooks/*.json`，只觸發部分事件，而且只執行 `bash`/`command`（[hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference#cloud-agent-execution-environment)）。

### 4.5 Plugins 與 marketplaces

**兩種 manifest 格式**（[plugin reference › plugin.json](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference#pluginjson)）：

1. **Agent Plugins 1.0／1.1（開放標準）**
   - plugin root 放 `plugin.json`，`$schema` 必須是 `https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`（或 1.1.0）。
   - 可攜元件只有兩種：`skills/` 與根目錄的 `mcp.json`。
   - Copilot 專屬元件放在 `com.github.copilot/`：`agents/`、`commands/`、`rules/`、`hooks/hooks.json`、`lsp.json`。
   - 規格：[agent-plugins-spec 1.0.0](https://github.com/agentplugins/agent-plugins-spec/blob/main/spec/1.0.0.md)。
   - GitHub Changelog（2026-08-12）：VS Code、Copilot CLI、Copilot SDK、Copilot app 已 GA；標準由 AWS、Anysphere、Microsoft、OpenAI、Vercel 共同發佈，Google 成為 core maintainer。**名單中沒有 Anthropic**（[changelog](https://github.blog/changelog/2026-08-12-agent-plugins-1-0-in-vs-code-copilot-cli-and-the-copilot-app)）。
2. **Legacy 格式**
   - manifest 依序找 `.plugin/plugin.json`、`plugin.json`、`.github/plugin/plugin.json`、**`.claude-plugin/plugin.json`**。
   - 元件預設位置：`agents/`、`skills/`（找不到時退回根目錄的 `SKILL.md`）、`hooks.json` 或 `hooks/hooks.json`、`.mcp.json` 或 `.github/mcp.json` 或 manifest 的 `mcpServers`。

**Marketplace：**
- `marketplace.json` 依序找 `marketplace.json`、`.plugin/marketplace.json`、`.github/plugin/marketplace.json`、**`.claude-plugin/marketplace.json`**（[plugin reference › File locations](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference#file-locations)）。
- 官方 how-to 以 `copilot plugin marketplace add anthropics/claude-code` 為範例（[plugins-finding-installing](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/plugins-finding-installing#add-a-marketplace)）。
- 預設內建 marketplace 是 `awesome-copilot`。`github/copilot-plugins` 已改為需要自行加入。

**指令：** `copilot plugin install|uninstall|list|update|enable|disable`、`copilot plugin marketplace add|remove|list|browse|update`、`/plugin`、`--plugin-dir`（[plugin reference › CLI commands](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference#cli-commands)）。

**安裝位置：** `~/.copilot/installed-plugins/<marketplace>/<plugin>/`；直接安裝的放在 `_direct/`。Plugin 資料目錄為 `${PLUGIN_DATA}`，另有別名 `${CLAUDE_PLUGIN_DATA}`、`${COPILOT_PLUGIN_DATA}`；`${CLAUDE_PLUGIN_ROOT}` 也可用（同上）。

**在設定裡宣告：** `enabledPlugins` 與 `extraKnownMarketplaces` 可寫在 `~/.copilot/settings.json`、`.github/copilot/settings.json`，**也會從 `.claude/settings.json` 讀取**（[config-dir reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#configuration-file-settings)；[release notes 0.0.421](https://github.com/github/copilot-cli/blob/main/changelog.md)）。

**同名衝突：** agents 與 skills 先找到者勝，所以 plugin 不能覆蓋專案或個人設定；MCP server 則是後載入者勝（[plugin reference › Loading order](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference#loading-order-and-precedence)）。

---

## 5. 記憶（memory）

### 5.1 Copilot Memory（伺服器端）

| 項目 | 內容 | 來源 |
|---|---|---|
| 性質 | Copilot 工作時自行萃取、保存，並用投票機制強化或淘汰的記憶 | [copilot-memory](https://docs.github.com/en/copilot/concepts/prompting-and-context/copilot-memory) |
| 兩種類型 | **Repository-level facts**：只用於同一 repo，與有權限的協作者共享，fork 不會複製。**User-level preferences**：跟著使用者跨 repo；Business／Enterprise 方案歸屬 billing entity（組織或企業），管理員可匯出或刪除 | 同上 |
| 儲存位置 | GitHub 伺服器端：repo facts 在 repo 設定頁可看，user preferences 在 `github.com/settings/copilot/memory`。**沒有本機檔案** | 同上 |
| 過期 | 預設 90 天沒被 upvote 就過期；組織或企業可把 repo facts 的期限設為 7–180 天 | 同上 |
| 跨表面共用 | CLI、VS Code、cloud agent、code review、Copilot app、Mobile、Slack、Teams 之間互相共用 | 同上 |
| CLI 互動模式 | 預設開啟、跟隨 GitHub 設定；`/memory on\|off\|show`；可能要求你核准寫入 | 同上；[manage-for-yourself](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/copilot-memory/manage-for-yourself#copilot-memory-in-github-copilot-cli) |
| CLI `-p` 模式 | 預設**關閉**，每次執行要加 `--enable-memory` | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#command-line-options) |
| 工具 | 只有 root agent 能 `store_memory`／`vote_memory`；subagent 只能 `read_memories` | [command reference › Built-in agents](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#built-in-agents) |
| 匯入 | `copilot memories import FILE [--dry-run] [--on-conflict skip\|error] [--output json]`。JSONL 每行一筆，例如 `{"type":"memory","version":1,"scope":{"type":"user"} 或 {"type":"repository","repository":{host,owner,name}},"subject":...,"fact":...,"reason":...,"citations":[...]}` | [create-memories](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/copilot-memory/create-memories#importing-memories-with-copilot-cli) |
| 匯出 | 文件只提到**組織或企業管理員**能匯出 user preferences；沒有寫到 CLI 或一般使用者的匯出指令 | [copilot-memory](https://docs.github.com/en/copilot/concepts/prompting-and-context/copilot-memory#copilot-business-and-copilot-enterprise-plans) |
| 不存的內容 | 偵測到 secret 的記憶會被拒絕；也不存短期或任務專屬的指示 | 同上 |
| SDK | 可用 `memory: { enabled: true }` 啟用，但沒有列出、編輯、刪除記憶的 API | [SDK compatibility](https://docs.github.com/en/copilot/how-tos/copilot-sdk/troubleshooting/compatibility) |

### 5.2 與檔案型記憶的差異

- **Copilot CLI 沒有檔案型自動記憶。** `~/.copilot/` 的目錄表裡沒有任何記憶檔（[config-dir reference › Directory overview](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#directory-overview)）。官方的建議分工是：重要規則寫在 custom instructions，累積性的細節交給 Memory（[copilot-memory › Using custom instructions alongside](https://docs.github.com/en/copilot/concepts/prompting-and-context/copilot-memory#using-custom-instructions-alongside-copilot-memory)）。
- VS Code 另有一個「本地記憶檔」的 memory tool，和 Copilot Memory 無關（[manage-for-yourself](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/copilot-memory/manage-for-yourself)）。Copilot app 裡專案的「Memory」設定也是另一個功能（[copilot-memory](https://docs.github.com/en/copilot/concepts/prompting-and-context/copilot-memory#where-copilot-memory-is-available)）。
- 與記憶相近、但存在本機的資料：
  - `~/.copilot/session-store.db`：跨 session 的 SQLite，用來搜尋，供 `/chronicle` 使用。
  - 每個 session 工作區裡的 plans 與 checkpoints（[config-dir reference › session-state](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#session-state)）。
  - `/chronicle improve` 會根據 session 歷史，建議如何修改 `.github/copilot-instructions.md`（[chronicle](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/chronicle)）。

---

## 6. MCP

### 6.1 設定檔與優先序

同名時高優先者勝：

| 優先序 | 來源 | 說明 |
|---|---|---|
| 1（最高） | `--additional-mcp-config=JSON` 或 `@檔案` | 只對單次 session 有效 |
| 2 | Plugin 提供的 servers | — |
| 3 | Workspace：`.mcp.json` 與 `.github/mcp.json`，從 cwd 往上找到 Git root | **資料夾須先被信任**。同一目錄同時有兩者時，忽略 `.github/mcp.json`（release notes 1.0.108）。可寫註解與尾逗號 |
| 4（最低） | `~/.copilot/mcp-config.json` | 使用者層 |

來源：[command reference › MCP server loading priority](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#mcp-server-loading-priority)；[config-dir reference › mcp-config.json](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#mcp-configjson)；[changelog](https://github.com/github/copilot-cli/blob/main/changelog.md)

- **`.vscode/mcp.json` 已不再讀取。** 1.0.22 移除了 `.vscode/mcp.json` 與 `devcontainer.json` 這兩個來源（[release notes 1.0.22](https://github.com/github/copilot-cli/blob/main/changelog.md)）。官方提供轉換方式：把 `servers` 改名為 `mcpServers`，例如 `jq '{mcpServers: .servers}' .vscode/mcp.json > .mcp.json`（[command reference › Migrating from .vscode/mcp.json](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#migrating-from-vscodemcpjson)）。
- 0.0.401 起支援沒有 `mcpServers` 外層包裝的「Claude-style `.mcp.json`」（[release notes 0.0.401](https://github.com/github/copilot-cli/blob/main/changelog.md)）。
- `-p` 模式預設**不載入** workspace MCP，需要 `GITHUB_COPILOT_PROMPT_MODE_WORKSPACE_MCP=true` 或 `--trust-folder`（[command reference › Environment variables](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#environment-variables)）。

### 6.2 格式

```json
{ "mcpServers": { "name": { "type": "local|stdio|http|sse", "command": "...", "args": [], "env": {}, "cwd": "...", "tools": ["*"], "timeout": 30000 } } }
```

- 頂層是 `mcpServers` 物件。本地 server 的必填欄位是 `command`、`args`、`tools`；遠端 server 用 `url`、`headers`。`env` 支援 `$VAR`、`${VAR}`、`${VAR:-default}` 展開（[command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#local-server-configuration-fields)；[add-mcp-servers](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers)）。
- **與 Claude Code `.mcp.json` 的差異：** Copilot 把 `tools` 列為必填。Claude 格式沒有這個欄位的 entry 能否載入，見 §10。

### 6.3 指令

| 指令 | 來源 |
|---|---|
| `/mcp [config\|list\|show\|add\|edit\|delete\|disable\|enable\|auth\|reload\|search]` | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#slash-commands-in-the-interactive-interface) |
| `copilot mcp list\|get\|add\|remove\|enable\|disable`；`add` 寫入 `~/.copilot/mcp-config.json`；workspace servers 要直接改檔 | [command reference › copilot mcp](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#copilot-mcp-subcommand) |
| `--disable-mcp-server`、`--enable-mcp-server`、`--disable-builtin-mcps` | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#command-line-options) |

### 6.4 內建 servers

| Server | 預設狀態 | 備註 |
|---|---|---|
| `github-mcp-server` | 有認證時預設啟用 | 預設只開 CLI 子集；用 `--add-github-mcp-tool`、`--add-github-mcp-toolset`、`--enable-all-github-mcp-tools` 擴充 |
| `WorkIQ` | 預設停用 | 使用 Microsoft Entra 帳號時才出現 |
| `browser-use` | 預設停用 | — |
| `computer-use` | 預設停用 | — |

來源：[command reference › Built-in MCP servers](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#built-in-mcp-servers)

---

## 7. Session 與被其他 agent 呼叫的介面

### 7.1 Session 儲存

| 項目 | 內容 | 來源 |
|---|---|---|
| 路徑 | `~/.copilot/session-state/<session-id>/`，裡面有事件日誌 `events.jsonl` 與工作區產物（plans、checkpoints、tracked files） | [config-dir reference › session-state](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#session-state) |
| 索引 | `~/.copilot/session-store.db`（SQLite）；可用 `/chronicle reindex` 從 session 檔重建 | [chronicle](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/chronicle#reindexing-the-session-store) |
| 雲端同步 | 預設把對話歷史同步到 GitHub 帳號（設定 `remoteExport: true`；單次用 `--sync-session=on\|off`）；Business／Enterprise 受「Store local sessions in the Cloud」policy 控制 | [session-data](https://docs.github.com/en/copilot/concepts/security-governance-and-network-settings/session-data) |
| 搬遷 | 把 session 檔移到另一台機器後，執行 `/chronicle reindex` 就能重建索引 | [chronicle](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/chronicle#reindexing-the-session-store) |

### 7.2 Resume、分支、壓縮、匯出

| 功能 | 指令 | 來源 |
|---|---|---|
| 續接 | `copilot --continue`：優先找同 repo 同 branch 的 session，其次同 repo，再其次同目錄，最後是全域最近一次；`copilot --resume[=ID\|ID前綴\|名稱]`；`/resume`；`--session-id`；`-n/--name` | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#command-line-options)；[chronicle](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/chronicle#resuming-a-previous-session) |
| 分支、回捲 | `/fork`（別名 `/branch`，「matching Claude Code's command naming」）；`/rewind`、`/undo` 可選只回捲對話，或連檔案一起回捲 | [chronicle](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/chronicle#forking-a-session)；[release notes 1.0.64](https://github.com/github/copilot-cli/blob/main/changelog.md) |
| 壓縮 | 自動壓縮；`/compact [FOCUS]`；`/context` 看用量 | [about](https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli#automatic-context-management) |
| 匯出、分享 | `/share file [PATH]`（Markdown）、`/share html`、`/share gist`、`/share link`（GitHub 連結）；`-p` 模式用 `--share=PATH`、`--share-gist` | [chronicle › Sharing](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/chronicle#sharing-a-session) |
| 匯入其他 agent 的 transcript | 文件沒有提到 | — |

### 7.3 程式化與被呼叫的介面

| 介面 | 內容 | 來源 |
|---|---|---|
| Headless | `copilot -p "PROMPT"`，也可用 stdin 管線輸入；`-s` 只輸出回應；`--output-format=json` 輸出 JSONL；權限用 `--allow-all-tools`、`--allow-tool`、`--deny-tool`、`--yolo`、`--assisted-approval`；`--autopilot`；`--agent`；`--model`；結束時會提示 `copilot --resume=SESSION-ID` | [programmatic reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference#command-line-options) |
| ACP server | `copilot --acp [--stdio \| --port N]`，傳輸格式為 NDJSON；工具過濾與 effort 只能在啟動 server 時指定；可用 BYOK 免登入；**public preview** | [acp-server](https://docs.github.com/en/copilot/reference/copilot-cli-reference/acp-server) |
| Copilot SDK | SDK 透過 JSON-RPC 與 CLI 溝通（TypeScript、Python、Go、.NET、Java、Rust）。`--share`、`/chronicle` 等是 CLI 專屬；SDK 有 `fleet.start()`、`sessions.fork()` | [SDK compatibility](https://docs.github.com/en/copilot/how-tos/copilot-sdk/troubleshooting/compatibility)；[Copilot SDK](https://docs.github.com/en/copilot/how-tos/copilot-sdk) |
| Server 模式 | 容器映像 `ghcr.io/github/copilot-cli` 以 headless server 形式供 SDK client 連線（`COPILOT_CONNECTION_TOKEN`）；`--server`／`--headless` 是未公開的隱藏選項 | [README](https://github.com/github/copilot-cli/blob/main/README.md#container-image)；[release notes 1.0.108](https://github.com/github/copilot-cli/blob/main/changelog.md) |
| MCP server 模式 | **官方沒有提供。** 只有第三方包裝，例如 npm `@trishchuk/copilot-mcp-server`、`@aykahshi/copilot-mcp-server`（第三方／未驗證） | [socket.dev 列表](https://socket.dev/npm/package/@trishchuk/copilot-mcp-server)（第三方／未驗證） |
| 委派到雲端 | `/delegate [--base BRANCH] PROMPT`，或在 prompt 前加 `&`：交給 Copilot cloud agent 開 draft PR | [delegate-tasks-to-cca](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/delegate-tasks-to-cca) |
| 雲端與遠端 | `copilot --cloud`（雲端 sandbox session，可從其他 client 操控）；`/remote on`；`--connect` | [about](https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli#cloud-sandboxing)；[command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#command-line-options) |
| VS Code | `/ide` 連線後可共享選取範圍與 diff；VS Code 的 Sessions 檢視能讀 CLI transcript，並用「Resume in Terminal」接續 | [connecting-vs-code](https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/connecting-vs-code) |

---

## 8. 與其他三個工具的互通（官方明載）

### 8.1 Claude Code

| Copilot CLI 讀取的 Claude Code 產物 | 來源 |
|---|---|
| `CLAUDE.md`、`.claude/CLAUDE.md`（含 `@` 引用） | [add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions) |
| `.claude/rules/**/*.md`（frontmatter `paths`） | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-instructions-locations) |
| `.claude/skills/`、`.claude/agents/`、`.claude/commands/` | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#skill-locations) |
| `.claude/settings.json`、`.claude/settings.local.json` 的子集：`companyAnnouncements`、`disableAllHooks`、`enabledPlugins`、`extraKnownMarketplaces`、`hooks` | [config-dir reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#configuration-file-settings) |
| Claude 格式的 hooks（PascalCase 事件名、巢狀 matcher、Claude 工具名） | [hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference#claude-format-matchers-pascalcase-pretooluse) |
| `.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json`，以及 `${CLAUDE_PLUGIN_ROOT}`、`${CLAUDE_PLUGIN_DATA}` | [plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference#file-locations) |
| 不帶 `mcpServers` 包裝的 Claude-style `.mcp.json` | [release notes 0.0.401](https://github.com/github/copilot-cli/blob/main/changelog.md) |

- **不讀的部分：** `~/.claude/` 下的 agents、skills、commands 都不讀（1.0.36）。`.claude/settings.json` 的 `permissions` 不在上述子集內（依文件未列推論）。
- **Claude 模型：** CLI 本身就能跑 Claude，例如 `claude-sonnet-5.5`（預設）、`claude-opus-5.5`、`claude-haiku-5.5`（[supported models](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#supported-models)）。BYOK 也支援 `COPILOT_PROVIDER_TYPE=anthropic`（[about](https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli#using-your-own-model-provider)）。

### 8.2 OpenAI Codex CLI

- 讀 `AGENTS.md`，連結到 agentsmd 規格（[add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)）。
- 讀 `.agents/skills`、`~/.agents/skills`（[add-skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills)）。
- 可用 GPT 模型，包括 `gpt-5.3-codex`、`gpt-5.4`、`gpt-6.x` 系列（[supported models](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#supported-models)）。
- OpenAI 是 Agent Plugins 1.0 的共同發佈者之一（[GitHub Changelog](https://github.blog/changelog/2026-08-12-agent-plugins-1-0-in-vs-code-copilot-cli-and-the-copilot-app)）。
- **沒有文件提到**讀取 `~/.codex/`、`.codex/` 或 Codex 的 session 檔。

### 8.3 Google Antigravity（`agy`）

- 讀 `GEMINI.md`，但不展開 `@` 引用（[add-custom-instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)）。
- 可用 Gemini 模型：`gemini-3.7-flash`、`gemini-3.8-flash`、`gemini-4-hydrogen`（[supported models](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#supported-models)）。
- Google 是 Agent Plugins 的 core maintainer（[GitHub Changelog](https://github.blog/changelog/2026-08-12-agent-plugins-1-0-in-vs-code-copilot-cli-and-the-copilot-app)）。
- **沒有任何文件或 release notes 提到 Antigravity 或 `agy`**；也沒有提到 `.gemini/` 或 `~/.gemini/`。

### 8.4 共通標準

| 標準 | Copilot CLI 的支援 |
|---|---|
| Agent Skills | 採用開放規格，有寬鬆差異（見 §3.2） |
| Agent Plugins 1.0／1.1 | 支援 |
| ACP | 可作為 ACP server（agent 端） |
| MCP | 只作為 client |
| AGENTS.md | 讀取 |

---

## 9. 相容性速查表

| 項目 | Copilot CLI 1.0.125 |
|---|---|
| reads `AGENTS.md` | **是**。Git root 與 cwd（how-to 頁另稱含中間目錄與工作檔路徑上的目錄），與其他指令檔合併、沒有優先序。[來源](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions#types-of-custom-instructions) |
| reads `CLAUDE.md` | **是**。`CLAUDE.md` 與 `.claude/CLAUDE.md`（root 與 cwd），也讀 `.claude/rules/**/*.md`；**不讀 `~/.claude/`**。[來源](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-instructions-locations) |
| reads `GEMINI.md` | **是**。root 與 cwd；不展開 `@` 引用。[來源](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions#referencing-other-files) |
| reads `.github/copilot-instructions.md` | **是**，這是原生檔；`/init` 也寫這個檔。[來源](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#project-initialization-for-copilot) |
| project skills dirs read | `.github/skills/`、`.agents/skills/`、`.claude/skills/`，以及上層目錄的對應目錄（monorepo）。[來源](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#skill-locations) |
| user skills dirs read | `~/.copilot/skills/`、`~/.agents/skills/`（設了 `COPILOT_HOME` 時不讀後者）、`COPILOT_SKILLS_DIRS`；**不讀 `~/.claude/skills`**。[來源](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#skill-locations)、[release notes 1.0.36／1.0.66](https://github.com/github/copilot-cli/blob/main/changelog.md) |
| MCP config file + format | 使用者層 `~/.copilot/mcp-config.json`；workspace 層 `.mcp.json`、`.github/mcp.json`。JSON(C)，頂層 `mcpServers`，欄位 `type`、`command`、`args`、`tools`、`env`、`url`、`headers`；不讀 `.vscode/mcp.json`。[來源](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#mcp-server-loading-priority) |
| can run as MCP server | **否**（官方沒有）；只有第三方包裝。[來源（第三方／未驗證）](https://socket.dev/npm/package/@trishchuk/copilot-mcp-server) |
| supports ACP (Agent Client Protocol) | **是**，作為 agent 端：`copilot --acp [--stdio\|--port N]`，public preview。[來源](https://docs.github.com/en/copilot/reference/copilot-cli-reference/acp-server) |
| headless command | `copilot -p "…" [-s] [--output-format=json] [--allow-all-tools\|--yolo] [--autopilot] [--share=PATH]`；也可用 stdin 管線輸入。[來源](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference) |
| session transcript path + format | `~/.copilot/session-state/<session-id>/events.jsonl`（JSONL 事件日誌）加上 plans 與 checkpoints；索引在 `~/.copilot/session-store.db`（SQLite）；預設同步到 GitHub。[來源](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference#session-state) |
| hooks config path | `.github/hooks/*.json`、`~/.copilot/hooks/*.json`、`settings.json` 的 `hooks`（含 `.github/copilot/`、`.claude/settings*.json`）、plugin 的 `hooks.json`；格式為 `{"version":1,"hooks":{…}}`，可用 camelCase 或 Claude 式 PascalCase。[來源](https://docs.github.com/en/copilot/reference/hooks-reference#hooks-locations) |
| plugin/marketplace format | Agent Plugins 1.0／1.1（root `plugin.json` + `skills/` + `mcp.json` + `com.github.copilot/`），或 legacy（`.plugin/`、`.github/plugin/`、**`.claude-plugin/`**）；`marketplace.json` 也找 `.claude-plugin/`。[來源](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference#file-locations) |
| persistent memory path + format | **沒有本機檔案**。Copilot Memory 存在 GitHub 伺服器端（repo facts 與 user preferences），預設 90 天過期；可用 `copilot memories import` 匯入 JSONL（`{"type":"memory","version":1,…}`）。[來源](https://docs.github.com/en/copilot/concepts/prompting-and-context/copilot-memory)、[匯入格式](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/copilot-memory/create-memories#importing-memories-with-copilot-cli) |

---

## 10. 未確認／待查

> 彙整階段註記（2026-12-14）：重新抓取了 add-custom-instructions、add-skills、CLI command reference 三頁。本檔 §2（指令檔、去重、`@` 引用）、§3（skill 位置與 frontmatter）、§6（MCP 傳輸類型）的說法和現行頁面一致。下面列出的兩處官方不一致仍然存在。這台機器沒有安裝 Copilot CLI，所以本檔仍然沒有任何本機實測。官方頁面沒有記載的兩件事：skill 資料夾是 symlink 或 junction 時的行為；不認得的 frontmatter 欄位怎麼處理。見 [09-local-verification.md](09-local-verification.md) §7.2。

- **`AGENTS.md` 的搜尋深度，官方兩頁不一致。** how-to 頁說包含 root、cwd、兩者之間的中間目錄，以及工作檔路徑上的巢狀目錄；command reference 只寫「In Git root and cwd」。沒有安裝 CLI，無法實測。
- **`@` 引用能不能用絕對路徑，官方兩頁也不一致。** how-to 說絕對路徑與 `~/` 不載入；command reference 說「relative ... or absolute」。
- **`events.jsonl` 的事件 schema。** docs.github.com 沒有公開定義；SDK 的 `SessionEvent` 型別可能是權威來源，但沒有查。
- **Claude 格式 `.mcp.json` 的 entry 缺少 `tools` 時是否可載入。** reference 把 `tools` 列為必填，release notes 0.0.401 則說支援「Claude-style `.mcp.json`」，實際行為未驗證。
- **Skill frontmatter 的 `compatibility`、`metadata` 會被忽略還是報錯？以空白分隔的 `allowed-tools`（規格寫法）在 Copilot 怎麼解析？** 都未確認。
- **`.claude/agents/*.md` 的 `tools` 欄位用 Claude 工具名（`Read`、`Bash`）時是否會被對應。** hooks 有對照表，agents 沒有文件說明。
- **Claude Code plugin 裝進 Copilot 後，哪些元件能運作。** 文件只確認 manifest 與 marketplace 的位置、`${CLAUDE_PLUGIN_*}` 別名和 Claude hooks 格式；commands、agents 等元件的完整相容性未查。
- **Copilot Memory 是否有一般使用者的匯出路徑**（UI 或 API）。文件只寫管理員可匯出。
- **AHP（`--ahp-host`、`/ahp sessions`、「AHP relay」）。** release notes 與 skills 表有出現，但公開文件沒有說明。
- **`--server`／`--headless` 與 SDK 協定（v2–v3）的細節**，沒有深入查。
- **VS Code agent mode 讀取的 skills、agents、hooks 確切路徑。** VS Code 官方頁沒有直接列出；本文件只依 GitHub 文件與 CLI release notes（例如 `~/.agents/skills` 對齊 VS Code）推論兩邊共用。
- **README 與 reference 的預設模型不一致。** README 仍寫「By default, `copilot` utilizes Claude Sonnet 4.5」，command reference 寫 `claude-sonnet-5.5`（default）。以 reference 為準，README 疑似過時。

---

## 11. 來源

**官方文件（docs.github.com）**
- About Copilot CLI：https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli
- CLI command reference：https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference
- CLI configuration directory：https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference
- CLI programmatic reference：https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference
- CLI plugin reference：https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference
- ACP server：https://docs.github.com/en/copilot/reference/copilot-cli-reference/acp-server
- Hooks reference：https://docs.github.com/en/copilot/reference/hooks-reference
- Hooks concept：https://docs.github.com/en/copilot/concepts/agents/hooks
- Adding custom instructions (CLI)：https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions
- Custom instructions support：https://docs.github.com/en/copilot/reference/custom-instructions-support
- Agent skills concept：https://docs.github.com/en/copilot/concepts/agents/about-agent-skills
- Adding skills (CLI)：https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills
- Custom agents (CLI)：https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/create-custom-agents-for-cli
- Invoking custom agents：https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/invoke-custom-agents
- /fleet：https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/speed-up-task-completion
- Plugins finding/installing：https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/plugins-finding-installing
- Adding MCP servers (CLI)：https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers
- Copilot Memory：https://docs.github.com/en/copilot/concepts/prompting-and-context/copilot-memory
- Creating memories：https://docs.github.com/en/copilot/how-tos/use-copilot-agents/copilot-memory/create-memories
- Managing memory for yourself：https://docs.github.com/en/copilot/how-tos/use-copilot-agents/copilot-memory/manage-for-yourself
- Session data (CLI how-to)：https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/chronicle
- Session data (concept)：https://docs.github.com/en/copilot/concepts/security-governance-and-network-settings/session-data
- Delegating tasks：https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/delegate-tasks-to-cca
- Connecting to VS Code：https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/connecting-vs-code
- SDK and CLI compatibility：https://docs.github.com/en/copilot/how-tos/copilot-sdk/troubleshooting/compatibility
- Customization cheat sheet：https://docs.github.com/en/copilot/reference/customization-cheat-sheet

**官方 repo、release notes 與套件**
- README：https://github.com/github/copilot-cli/blob/main/README.md
- changelog.md（release notes）：https://github.com/github/copilot-cli/blob/main/changelog.md
- npm `@github/copilot`（dist-tags）：https://www.npmjs.com/package/@github/copilot

**GitHub Changelog**
- Agent Plugins 1.0（2026-08-12）：https://github.blog/changelog/2026-08-12-agent-plugins-1-0-in-vs-code-copilot-cli-and-the-copilot-app

**規格**
- Agent Skills specification：https://agentskills.io/specification
- Agent Plugins spec 1.0.0：https://github.com/agentplugins/agent-plugins-spec/blob/main/spec/1.0.0.md
- Agent Client Protocol：https://agentclientprotocol.com/get-started/introduction

**第三方（僅供發現線索，未驗證）**
- copilot-mcp-server 包裝（npm）：https://socket.dev/npm/package/@trishchuk/copilot-mcp-server、https://socket.dev/npm/package/@aykahshi/copilot-mcp-server
