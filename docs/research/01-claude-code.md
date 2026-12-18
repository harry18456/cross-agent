# 01 — Claude Code：知識與脈絡的原生機制

- 研究日期：2026-12-14
- 適用版本：Claude Code `2.1.346`（本機 `claude --version` 輸出 `2.1.346 (Claude Code)`，「本機實測」）
- 主要來源：[code.claude.com/docs](https://code.claude.com/docs/llms.txt)（官方文件）、[anthropics/claude-code CHANGELOG](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md)（release notes）、本機 `claude --help` 與子指令 `--help`（本機實測）
- 範圍：只蒐集事實與取捨，不提出最終方案

---

## 1. 摘要

- **v2.1.277 起原生讀取 `AGENTS.md`，但預設與 `CLAUDE.md` 互斥**：工作目錄或上層只要有 `CLAUDE.md`、`.claude/CLAUDE.md` 或 `CLAUDE.local.md`，就不讀 `AGENTS.md`。這個行為可以用 `/config` 的 **Project instructions** 設定改變。官方也仍建議在 `CLAUDE.md` 寫 `@AGENTS.md` import；Windows 上不建議用 symlink（[memory#agents-md](https://code.claude.com/docs/en/memory#agents-md)）。
- **Skills 遵循 [Agent Skills](https://agentskills.io) 開放標準，但只掃描 `.claude/skills/`**：不讀 `.agents/skills/` 或其他工具的 skill 目錄。官方列出 6 個標準欄位，其餘 frontmatter 欄位都是 Claude Code 擴充（[skills#frontmatter-reference](https://code.claude.com/docs/en/skills#frontmatter-reference)）。
- **官方的跨工具匯入是一次性複製，不會持續同步**：`/import`（或 `claude import`）可從 Codex、Gemini CLI、Cursor 匯入指令檔、MCP、commands、subagents 與 skills。`/init` 會讀 `.cursor/rules` 與 `.github/copilot-instructions.md` 來產生 `CLAUDE.md`。文件完全沒有提到 Antigravity 或 Copilot CLI（[commands](https://code.claude.com/docs/en/commands)、[memory#migrate-instructions-from-other-tools](https://code.claude.com/docs/en/memory#migrate-instructions-from-other-tools)）。
- **MCP 設定格式是 `{"mcpServers": {...}}` JSON**，有 local、project、user 三種 scope 與 managed 設定，`.mcp.json` 支援 `${VAR}` 與 `${VAR:-default}`。也支援「Skills over MCP」擴充（v2.1.331+），可以透過 MCP server 分發 skills（[mcp](https://code.claude.com/docs/en/mcp)）。
- **Auto memory 只存在本機，不跨機器同步**：路徑是 `~/.claude/projects/<project>/memory/`，啟動時載入 `MEMORY.md` 的前 200 行或 25KB。可用 `autoMemoryDirectory` 改到其他位置（[memory#auto-memory](https://code.claude.com/docs/en/memory#auto-memory)）。
- **被其他 agent 呼叫的介面**：`claude -p`（`json` / `stream-json`）、Agent SDK、`claude mcp serve`（stdio）。transcript 是 JSONL，但官方明說格式是內部格式、會隨版本改變。Claude Code 本身不支援 ACP，要透過第三方 adapter（[sessions](https://code.claude.com/docs/en/sessions)、[headless](https://code.claude.com/docs/en/headless)）。

---

## 2. 指令檔（instructions / rules）

### 2.1 `CLAUDE.md` 位置與載入順序

依官方表格，以下由範圍最廣排到最具體；後載入的內容會排在 context 較後面（[memory#choose-where-to-put-claude-md-files](https://code.claude.com/docs/en/memory#choose-where-to-put-claude-md-files)）：

| Scope | 位置 | 何時載入 | 共享方式 |
| :- | :- | :- | :- |
| Managed policy | macOS `/Library/Application Support/ClaudeCode/CLAUDE.md`；Linux/WSL `/etc/claude-code/CLAUDE.md`；Windows `C:\Program Files\ClaudeCode\CLAUDE.md`；也可寫在 managed settings 的 `claudeMd` 鍵 | 啟動時最先載入，`claudeMdExcludes` 無法排除 | 組織派送 |
| User | `~/.claude/CLAUDE.md`、`~/.claude/rules/*.md` | 啟動時 | 只有自己 |
| Project | `./CLAUDE.md` 或 `./.claude/CLAUDE.md`、`./.claude/rules/*.md` | 啟動時 | 進版控 |
| Local | `./CLAUDE.local.md`（需自行加進 `.gitignore`） | 啟動時，同目錄內排在 `CLAUDE.md` 之後 | 只有自己 |
| 上層目錄 | cwd 往上每層的 `CLAUDE.md` / `CLAUDE.local.md`（略過檔案系統根目錄） | 啟動時，由最上層往下串接 | — |
| 子目錄 | cwd 底下子目錄的 `CLAUDE.md` / `CLAUDE.local.md` | **on demand**：Claude 讀、寫或編輯該子目錄的檔案時才載入 | — |
| `--add-dir` 目錄 | 該目錄的 `CLAUDE.md`、`.claude/CLAUDE.md`、`CLAUDE.local.md`、無 `paths` 的 rules | 預設不載入，要設 `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1` | — |

- 所有檔案是**串接**進 context，不會互相覆寫；衝突時「Claude may pick one arbitrarily」（[memory#how-claude-md-files-load](https://code.claude.com/docs/en/memory#how-claude-md-files-load)）。
- `CLAUDE.md` 以 user message 的形式放在 system prompt 之後，不是 system prompt 本身（[memory#claude-isnt-following-my-claudemd](https://code.claude.com/docs/en/memory#troubleshoot-memory-issues)）。
- 區塊層級的 HTML 註解 `<!-- -->` 會先被剝除，再注入 context（同上頁）。
- `/compact` 之後，project-root 的 `CLAUDE.md` 會從磁碟重讀並重新注入。巢狀 `CLAUDE.md` 與 path-scoped rules 則等下次 on demand 觸發才載入（[memory#instructions-seem-lost-after-compact](https://code.claude.com/docs/en/memory#troubleshoot-memory-issues)）。
- `--bare` 會跳過 `CLAUDE.md` 的自動探索；`--safe-mode` 會停用 `CLAUDE.md` 等所有自訂設定（`claude --help`，本機實測）。

### 2.2 `@path` import

- 語法是 `@path/to/file`，可用相對或絕對路徑。相對路徑以**含 import 的那個檔案**為基準，最多遞迴 **4 層**（[memory#import-additional-files](https://code.claude.com/docs/en/memory#import-additional-files)）。
- 路徑中的空白要用 `\ ` 跳脫；加引號的路徑不會被 import；code span 和 fenced code block 裡的 `@` 不會被解析（同上）。
- 被 import 的檔案會和主檔一起載入，**不會節省 context**（同上）。
- project 層的檔案若 import 了工作目錄以外的檔案，算「external import」。第一次互動 session 會跳出核准對話框；若拒絕，之後一律停用。user 層（`~/.claude/`）的 import 不會跳對話框（同上）。

### 2.3 `.claude/rules/*.md` 與 `paths`

- 會遞迴掃描 `.claude/rules/` 下所有 `.md`。沒有 `paths` 的 rule 在啟動時載入，優先級等同 `.claude/CLAUDE.md`（[memory#organize-rules-with-claude/rules/](https://code.claude.com/docs/en/memory#organize-rules-with-claude/rules/)）。
- `paths` 是 rule 唯一會讀的 frontmatter 欄位，接受 YAML list 或逗號分隔字串。Read、Write、Edit 碰到符合 glob 的檔案時才載入，支援 brace expansion，上限 1,000 個展開 pattern 或 4 MiB（同上 #path-specific-rules）。
- user 層 rules 放在 `~/.claude/rules/`，比 project rules 先載入（同上 #user-level-rules）。
- 支援 symlink；但指向工作目錄外的 symlink 會被當成 external import，需要先核准（同上 #share-rules-across-projects-with-symlinks）。
- **這是 Claude Code 專屬格式**；文件沒有提到其他工具會讀它。

### 2.4 大小指引

| 項目 | 規定 | 來源 |
| :- | :- | :- |
| 建議長度 | 每個 `CLAUDE.md` 少於 200 行 | [memory#write-effective-instructions](https://code.claude.com/docs/en/memory#write-effective-instructions) |
| 啟動警告 | 200K context 時，單一檔案超過 40,000 字元就會出現警告；多個檔案加總也有上限 | [memory#my-claudemd-is-too-large](https://code.claude.com/docs/en/memory#troubleshoot-memory-issues) |
| 硬上限 | 超過 4 MiB 的 `CLAUDE.md` 直接跳過 | 同上 |
| on demand 檔案截斷 | 子目錄 `CLAUDE.md` 與 path-scoped rules：200K 時 40,000 字元；1M 時 150,000～200,000 字元（依模型）。超過的部分只給開頭（v2.1.309+） | [memory#claude-ignores-the-end-of-my-subdirectory-claudemd](https://code.claude.com/docs/en/memory#troubleshoot-memory-issues) |

### 2.5 `AGENTS.md`

- **原生讀取**：v2.1.277 起由內建 plugin `cc-plugin-agents-md@builtin` 提供（v2.1.285 以前的 ID 是 `agents-md@builtin`）（[memory#agents-md](https://code.claude.com/docs/en/memory#agents-md)；release notes：[CHANGELOG 2.1.277](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md)「Added AGENTS.md support: in a project with no CLAUDE.md, Claude Code reads AGENTS.md instead」）。
- 預設行為 `claude-md-or-agents-md`：
  - cwd 或上層有 `CLAUDE.md`、`.claude/CLAUDE.md`、`CLAUDE.local.md` 任一個，就**只讀 CLAUDE 系列**。
  - 不影響判斷的檔案：`~/.claude/CLAUDE.md`、managed `CLAUDE.md`、`.claude/rules/`。
  - 都沒有時，啟動會讀 cwd 和上層每一個 `AGENTS.md` 與 `.claude/AGENTS.md`；子目錄的 `AGENTS.md` 在 Read 該處檔案時 on demand 載入。
  - 不讀 `AGENTS.local.md`、`AGENTS.override.md`，也不讀 `.agents/` 下任何東西（同上 #when-claude-code-reads-agentsmd）。
- 陷阱：在只依賴 `AGENTS.md` 的 repo 新增 `CLAUDE.local.md`，會讓 `AGENTS.md` 停止載入（官方 NOTE）。
- 可選值（`/config` → Project instructions，或在 `~/.claude/settings.json` / managed settings 的 `pluginConfigs["cc-plugin-agents-md@builtin"].options.instructionFiles` 設定；project 與 local settings 會忽略這個鍵）：

| 值 | 行為 |
| :- | :- |
| `claude-md-or-agents-md`（預設） | 有 CLAUDE 系列就只讀 CLAUDE，否則讀 AGENTS |
| `claude-md-and-agents-md` | 兩者都讀；同一目錄先 `CLAUDE.md` 後 `AGENTS.md`；已透過 import 或 symlink 載入過的 `AGENTS.md` 不會重複載入 |
| `claude-md` | 只讀 `CLAUDE.md` |
| `managed-only` | 只讀 managed `CLAUDE.md` 與 auto memory |

- 透過設定讀進來的 `AGENTS.md`，與 `CLAUDE.md` 有兩處差異：`--add-dir` 目錄的 `AGENTS.md` 不載入；`AGENTS.md` 內的 external import 不會跳核准框，只有已經核准過才載入（同上 #where-agentsmd-differs-from-claudemd）。
- 不可用的情況：版本低於 v2.1.277；用 `/plugin` 停用了該內建 plugin；剛從 v2.1.276 以下升級後的第一個 session（同上 #when-agentsmd-support-is-unavailable）。
- **官方對既有 `AGENTS.md` repo 的建議**（同上 #share-one-file-with-other-coding-tools）：
  - 如果也有 `CLAUDE.md`，或要相容不支援的 session：在 `CLAUDE.md` 寫 `@AGENTS.md`，下面再加 Claude 專屬內容。
  - 不需要 Claude 專屬內容時可用 `ln -s AGENTS.md CLAUDE.md`。但 Edit/Write 工具會拒絕寫入 symlink。**Windows 上請改用 import**：建立 symlink 需要管理員權限或 Developer Mode；`core.symlinks` 沒開時，Git 會把 symlink checkout 成一行純文字檔。
  - 舊的權宜做法（用 SessionStart hook 印出 `AGENTS.md`）在原生支援後會造成重複，官方建議移除（同上 #remove-an-earlier-agentsmd-workaround）。

### 2.6 其他工具的指令檔

| 檔案 | 每個 session 原生讀取？ | 官方明載的處理方式 |
| :- | :- | :- |
| `GEMINI.md` | 否（文件未列在任何載入位置） | `/import gemini` 會從 Gemini CLI 一次性匯入設定（[commands](https://code.claude.com/docs/en/commands)）；會讀哪些檔案未明載 |
| `.github/copilot-instructions.md` | 否 | `/init` 會讀它並併入產生的 `CLAUDE.md`（[memory#migrate-instructions-from-other-tools](https://code.claude.com/docs/en/memory#migrate-instructions-from-other-tools)） |
| `.cursor/rules/`、`.cursorrules` | 否 | `/init` 會讀；`/import cursor` 也可匯入（v2.1.265+） |
| `.devin/rules/`、`.windsurf/rules/`、`.windsurfrules`、`.clinerules` | 否 | 設 `CLAUDE_CODE_NEW_INIT=1` 後，`/init` 會讀 |

---

## 3. Skills

### 3.1 位置

依官方表格（[skills#choose-where-skills-load](https://code.claude.com/docs/en/skills#choose-where-skills-load)）：

| Location | 路徑 | 生效範圍 |
| :- | :- | :- |
| Enterprise | managed settings 目錄下的 `.claude/skills/<name>/SKILL.md` | 部署到的機器 |
| Personal | `~/.claude/skills/<name>/SKILL.md` | 本機所有專案（Cowork 與雲端 session 除外） |
| Project | `.claude/skills/<name>/SKILL.md` | 本 repo |
| Nested | `<subdir>/.claude/skills/<name>/SKILL.md` | 在該子目錄啟動時；或在上層啟動、Claude 碰到該子目錄檔案後 |
| Additional directory | `--add-dir` 目錄的 `.claude/skills/` | 該 session |
| Plugin | `<plugin>/skills/<name>/SKILL.md` | plugin 啟用處，名稱為 `/plugin-name:skill-name` |
| claude.ai account | 下載到 `~/.claude/skills/synced/`（v2.1.273+，只下載不上傳） | 以 claude.ai 帳號登入的 session |
| MCP server | 透過 Skills over MCP 擴充提供，名稱為 `<server>:<skill>`（v2.1.331+，beta） | 連到該 server 時 |

- 同名時的優先序：Enterprise > Personal > Project；skill 優先於 `.claude/commands/` 的同名檔（[skills#resolve-skills-that-share-a-name](https://code.claude.com/docs/en/skills#resolve-skills-that-share-a-name)）。
- 巢狀與 monorepo：會從啟動目錄往上找每一層的 `.claude/skills/`，直到 repo root。cwd 以下的 skills 不在啟動時載入，等 Claude 讀或編輯該子目錄檔案時才載入。同名的巢狀 skill 會以 `/apps/web:deploy` 這種目錄前綴名稱並存（[skills#load-skills-in-monorepos-and-subdirectories](https://code.claude.com/docs/en/skills#load-skills-in-monorepos-and-subdirectories)）。
- `--add-dir` 或 `/add-dir`：會載入該目錄的 `.claude/skills/`、`.claude/commands/`、`.claude/agents/`；同名時加前綴，例如 `/cli:verify`。`permissions.additionalDirectories` 設定只給檔案存取權，不載入這些（[skills#load-skills-from-a-directory-outside-the-project](https://code.claude.com/docs/en/skills#load-skills-from-a-directory-outside-the-project)）。
- Symlink：enterprise、personal、project 位置的 `<skill-name>` 資料夾可以是 symlink；多個位置指向同一目標時只載入一次（[skills#choose-where-skills-load](https://code.claude.com/docs/en/skills#choose-where-skills-load)）。
  - 彙整階段補充（本機實測，2.1.346）：`.claude/skills/<name>` 是 Windows 的目錄 junction 時也會載入。整個 `.claude/skills` 是指向 `.agents/skills` 的 junction 時，裡面的 skill 也會載入。見 [09-local-verification.md](09-local-verification.md) §4。
- **不讀 `.agents/skills/`、`~/.agents/skills/`，也不讀其他工具的 skill 目錄**：
  - 官方位置表只列出 `.claude/skills`。
  - memory 頁明寫「Not read: … anything under a `.agents/` directory」（[memory#when-claude-code-reads-agentsmd](https://code.claude.com/docs/en/memory#agents-md)）。
  - changelog 中找不到 `.agents/skills` 相關條目（release notes）。
  - 對照：Agent Skills 的 client 實作指南以 `~/.agents/skills/` 為掃描範例（[agentskills.io/client-implementation/adding-skills-support](https://agentskills.io/client-implementation/adding-skills-support)）。

### 3.2 `SKILL.md` 格式與欄位歸屬

- 結構：資料夾內放 `SKILL.md`（YAML frontmatter + Markdown），可附 supporting files。資料夾名稱就是指令名稱（[skills](https://code.claude.com/docs/en/skills)）。
- Claude Code 所有欄位都是 optional；只建議填 `description`；無法辨識的欄位會被靜默忽略（[skills#frontmatter-reference](https://code.claude.com/docs/en/skills#frontmatter-reference)）。
- Agent Skills 規格則要求 `name` 與 `description` 必填，且 `name` 必須等於上層資料夾名（[agentskills.io/specification](https://agentskills.io/specification)）。

| 歸屬 | 欄位 |
| :- | :- |
| **Agent Skills 開放標準**（Claude Code 官方表列） | `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools` |
| **Claude Code 擴充** | `when_to_use`, `argument-hint`, `arguments`, `disable-model-invocation`, `user-invocable`, `disallowed-tools`, `model`, `effort`, `context`（`fork`）, `agent`, `background`, `hooks`, `paths`, `shell` |

- 上傳到 claude.ai、Skills API，或用 `package_skill.py` 打包時，出現非標準欄位會**硬錯誤**：`Unexpected key(s) in SKILL.md frontmatter`（[skills#using-skill-frontmatter-outside-claude-code](https://code.claude.com/docs/en/skills#using-skill-frontmatter-outside-claude-code)）。
- 只在 Claude Code 有效的 body 功能：`` !`command` `` 動態注入、`$ARGUMENTS` 與 `${CLAUDE_SESSION_ID}` 等替換（同上頁）。
- description 加上 `when_to_use` 在列表中最多顯示 1,536 字元（同上 #frontmatter-reference）。

---

## 4. 自訂 agent、指令、hooks、plugins

### 4.1 Subagents

- 格式是 Markdown 加 YAML frontmatter（[sub-agents#choose-the-subagent-scope](https://code.claude.com/docs/en/sub-agents#choose-the-subagent-scope)）。
  - 主要欄位：`name`、`description`、`tools`、`disallowedTools`、`model`、`permissionMode`、`maxTurns`、`skills`、`mcpServers`、`hooks`、`memory`、`background`、`effort`、`isolation`、`initialPrompt`、`omitClaudeMd` 等（[claude-directory#frontmatter-fields-by-file](https://code.claude.com/docs/en/claude-directory#frontmatter-fields-by-file)）。

| 位置 | 優先序 |
| :- | :- |
| Managed settings | 1（最高） |
| `--agents '<json>'`（CLI，只在該 session 有效；`-p` 模式下可給檔案路徑） | 2 |
| `.claude/agents/`（從 cwd 往上到 repo root，遞迴掃描） | 3 |
| `~/.claude/agents/` | 4 |
| Plugin `agents/` | 5 |

- 身分只看 `name` 欄位，子資料夾路徑不影響。plugin 例外：子資料夾會成為名稱的一部分，例如 `my-plugin:review:security`（同上）。
- 文件沒有提到會讀其他工具的 agent 定義（如 `.github/agents`、`.codex/agents`）。

### 4.2 Slash commands

- **已併入 skills**。`.claude/commands/*.md` 與 `~/.claude/commands/` 仍可用，支援與 skill 相同的 frontmatter，但不含 `name` 與 `paths`。同名時 skill 優先（[skills](https://code.claude.com/docs/en/skills)）。

### 4.3 Hooks

- **設定位置**（[hooks#hook-locations](https://code.claude.com/docs/en/hooks#hook-locations)）：
  - `~/.claude/settings.json`、`.claude/settings.json`、`.claude/settings.local.json`、managed policy settings 的 `hooks` 鍵
  - Plugin 的 `hooks/hooks.json`
  - Skill 或 subagent frontmatter 的 `hooks`
  - 各層 hooks 是合併，不是覆蓋；`allowManagedHooksOnly` 可以只允許 managed hooks。
- **Handler 類型**：`command`、`http`、`mcp_tool`、`prompt`、`agent`（experimental）（[hooks#hook-handler-fields](https://code.claude.com/docs/en/hooks#hook-handler-fields)）。
- **事件**（35 個，依 [hooks#hook-events](https://code.claude.com/docs/en/hooks#hook-events) 目錄整理）：`SessionStart`, `Setup`, `InstructionsLoaded`, `UserPromptSubmit`, `UserPromptExpansion`, `PreSkillShellCommand`, `MessageDisplay`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `PostToolUseFailure`, `PostToolBatch`, `PermissionDenied`, `Notification`, `SubagentStart`, `SubagentStop`, `TaskCreated`, `TaskCompleted`, `Stop`, `StopFailure`, `Interrupt`, `TeammateIdle`, `ConfigChange`, `CwdChanged`, `DirectoryAdded`, `FileChanged`, `WorktreeCreate`, `WorktreeRemove`, `PreCompact`, `PostCompact`, `PreModelSwitch`, `PostModelSwitch`, `SessionEnd`, `Elicitation`, `ElicitationResult`。
- 與 context 可攜性相關的事實：
  - 每個 hook 的 stdin 都會收到 `transcript_path`、`session_id`、`cwd`（[hooks#common-input-fields](https://code.claude.com/docs/en/hooks#common-input-fields)）。
  - `SessionStart` 的 matcher 有 `startup`、`resume`、`clear`、`compact`、`fork`。
  - hook 可以用 `additionalContext` 注入最多 10,000 字元的 context（[hooks#sessionstart](https://code.claude.com/docs/en/hooks#sessionstart)、[hooks#json-output](https://code.claude.com/docs/en/hooks#json-output)）。
  - `InstructionsLoaded` 可以記錄哪些 `CLAUDE.md` 或 rules 被載入（[memory](https://code.claude.com/docs/en/memory#troubleshoot-memory-issues)）。

### 4.4 Plugins 與 marketplaces

- **Plugin 結構**：`.claude-plugin/plugin.json` 是 optional 的 manifest。其他元件放在 plugin 根目錄的預設位置（[plugins/manifest-reference#standard-layout](https://code.claude.com/docs/en/plugins/manifest-reference#standard-layout)）：
  - `skills/`、`commands/`、`agents/`
  - `hooks/hooks.json`、`.mcp.json`、`.lsp.json`
  - `output-styles/`、`workflows/`、`themes/`、`monitors/monitors.json`、`bin/`
  - plugin 根目錄的 `CLAUDE.md` **不會**被當成 context 載入。
- **Marketplace**：`.claude-plugin/marketplace.json`（[plugins/marketplace-reference#marketplace-file](https://code.claude.com/docs/en/plugins/marketplace-reference#marketplace-file)）。
  - plugin source 支援：相對路徑、`github`、`url`、`git-subdir`、`npm`、`archive`、`command`。
  - 有大量保留名稱，例如 `agent-skills`、`claude-plugins-official`、`skills-dir`、`builtin`。
- **Skills-dir plugin**：在個人或專案 skill 資料夾加上 `.claude-plugin/plugin.json`，就會以 `<name>@skills-dir` 的 plugin 形式載入，並可帶 agents、hooks、MCP（[skills#choose-where-skills-load](https://code.claude.com/docs/en/skills#choose-where-skills-load)）。
  - `claude plugin init <name>` 會在 `~/.claude/skills/<name>/` 建立這種 plugin（`claude plugin --help`，本機實測）。
- 安裝紀錄在 `~/.claude/plugins/`（含 `installed_plugins.json`）（[claude-directory#whats-not-shown](https://code.claude.com/docs/en/claude-directory)）。
- 單次 session 可用 `--plugin-dir <path|zip>` 或 `--plugin-url <url>` 載入 plugin（`claude --help`，本機實測）。
- **互通**：Claude Code 文件沒有提到其他工具會讀這個 plugin 或 marketplace 格式。反方向倒是有例子：OpenAI 官方發布了 Claude Code plugin `openai/codex-plugin-cc`，見 §8。

---

## 5. 記憶（memory）

### 5.1 Auto memory

| 項目 | 事實 | 來源 |
| :- | :- | :- |
| 預設 | 本機 session 預設開啟；self-hosted 環境預設關閉 | [memory#enable-or-disable-auto-memory](https://code.claude.com/docs/en/memory#auto-memory) |
| 路徑 | `~/.claude/projects/<project>/memory/`。`<project>` 由 **git repo** 推導，同一 repo 的 worktree 與子目錄共用；不在 git repo 時用 project root | [memory#storage-location](https://code.claude.com/docs/en/memory#auto-memory) |
| 結構 | `MEMORY.md` 是索引（一行一筆），另有每個主題一個 `.md` 檔，例如 `user_role.md`、`feedback_testing.md` | 同上 |
| 格式 | 純 Markdown。topic 檔有 YAML frontmatter：`type` 為 `user`、`feedback`、`project`、`reference` 之一；Claude Code 寫入時會加上 `modified`（ISO 8601） | [memory#auto-memory](https://code.claude.com/docs/en/memory#auto-memory)、[memory#how-it-works](https://code.claude.com/docs/en/memory#auto-memory) |
| 啟動載入 | 只載入 `MEMORY.md` 的前 200 行或 25KB（取先到者），topic 檔需要時才用檔案工具讀 | [memory#how-it-works](https://code.claude.com/docs/en/memory#auto-memory) |
| 關閉 | `/memory` 切換開關（寫入 `autoMemoryEnabled`）；project settings 設 `"autoMemoryEnabled": false`；或 `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`；`--bare` 也會跳過 | 同上、`claude --help`（本機實測） |
| 搬移 | `autoMemoryDirectory`（必須是絕對路徑或 `~/` 開頭），任何 settings scope 都能設。寫在 project settings 時需要 workspace trust | [memory#storage-location](https://code.claude.com/docs/en/memory#auto-memory) |
| 共用 | 官方明寫「Auto memory is machine-local… Files are not shared across machines or cloud environments」 | 同上 |
| 保留 | 不受 `cleanupPeriodDays` 清除 | 同上 |
| 本機觀察 | `~/.claude/projects/` 下確實有 `memory/` 子目錄，內含 `MEMORY.md` 與 topic 檔（只列名稱，未開啟） | 本機實測 |

- 自己寫的 `CLAUDE.md` 和 auto memory 是兩回事。說「remember X」會寫進 auto memory；要寫進 `CLAUDE.md` 必須明確要求（[memory#view-and-edit-with-memory](https://code.claude.com/docs/en/memory#view-and-edit-with-%2Fmemory)）。
- 進階：設 `CLAUDE_CODE_PROJECT_DIR_NAME` 並搭配 `CLAUDE_CONFIG_DIR`，可以自訂 `<project>` 名稱（v2.1.234+）（[sessions#name-the-project-directory-yourself](https://code.claude.com/docs/en/sessions#name-the-project-directory-yourself)）。

### 5.2 Subagent persistent memory

- subagent frontmatter 設 `memory: user|project|local` 即可使用（[sub-agents#enable-persistent-memory](https://code.claude.com/docs/en/sub-agents#enable-persistent-memory)）。
- 各 scope 的位置：
  - `user`：`~/.claude/agent-memory/<agent>/`
  - `project`：`.claude/agent-memory/<agent>/`（**可進版控**，官方建議預設用這個）
  - `local`：`.claude/agent-memory-local/<agent>/`
- 同樣使用 `MEMORY.md`，前 200 行或 25KB 注入。關閉 auto memory 時，這個功能也會失效。

---

## 6. MCP

### 6.1 Scope 與檔案

| Scope | 存放位置 | 生效範圍 | 來源 |
| :- | :- | :- | :- |
| Local（`claude mcp add` 預設） | `~/.claude.json` 的 `projects["<path>"].mcpServers` | 當前專案、只有自己 | [mcp#local-scope](https://code.claude.com/docs/en/mcp#mcp-installation-scopes) |
| Project | 專案根目錄的 `.mcp.json`（`{"mcpServers": {...}}`） | 進版控；互動模式第一次使用要核准，`-p` 與 SDK 模式不詢問 | [mcp#project-scope](https://code.claude.com/docs/en/mcp#mcp-installation-scopes) |
| User | `~/.claude.json` | 本機所有專案 | [mcp#user-scope](https://code.claude.com/docs/en/mcp#mcp-installation-scopes) |
| Managed（獨占） | `managed-mcp.json`：macOS `/Library/Application Support/ClaudeCode/`、Linux/WSL `/etc/claude-code/`、Windows `C:\Program Files\ClaudeCode\` | 部署後，使用者自行設定的 server 不再載入 | [managed-mcp](https://code.claude.com/docs/en/managed-mcp) |
| Managed（附加） | managed settings 的 `managedMcpServers` 鍵（v2.1.259+），優先序最高 | 與使用者自設的並存 | [mcp#scope-hierarchy-and-precedence](https://code.claude.com/docs/en/mcp#mcp-installation-scopes) |
| 單次 session | `--mcp-config <file-or-json>`；搭配 `--strict-mcp-config` 可只用這份設定 | 該 session | `claude --help`（本機實測） |

- 同名時的優先序：Local > Project > User > Plugin > claude.ai connectors。整個 entry 以勝出者為準，**不會**逐欄位合併（[mcp#scope-hierarchy-and-precedence](https://code.claude.com/docs/en/mcp#mcp-installation-scopes)）。

### 6.2 JSON 形狀與 env 展開

```json
{
  "mcpServers": {
    "api-server": {
      "type": "http",
      "url": "${API_BASE_URL:-https://api.example.com}/mcp",
      "headers": { "Authorization": "Bearer ${API_KEY}" }
    },
    "local-tool": { "command": "npx", "args": ["-y", "<pkg>"], "env": {} }
  }
}
```

- `type` 可為 `stdio`、`http`、`sse`、`ws`。沒寫 `type` 時一律當成 stdio，所以只寫 `url` 而沒有 `type` 的 entry 會報錯（[mcp#add-a-server-from-an-mcpservers-json-block](https://code.claude.com/docs/en/mcp#add-a-server-from-setup-instructions-written-for-another-client)）。
- `${VAR}` 與 `${VAR:-default}` 可以用在 `command`、`args`、`env`、`url`、`headers`（[mcp#environment-variable-expansion-in-mcpjson](https://code.claude.com/docs/en/mcp#environment-variable-expansion-in-mcpjson)）。
  - 安全限制：remote server 的 `url` 與 `headers` 裡，Claude Code 自身憑證、雲端憑證、`NPM_TOKEN` 等變數一律展開成空字串（同上）。
- 從其他 client（如 Claude Desktop）複製來的 `mcpServers` 區塊，可以直接把內層物件傳給 `claude mcp add-json` 使用（同上）。

### 6.3 CLI

- `claude mcp add [--transport stdio|sse|http] [-s local|user|project] [-e KEY=v] [-H header] <name> <commandOrUrl> [args...]`；加 `--web` 會改成新增 claude.ai connector（`claude mcp add --help`，本機實測）。
- `claude mcp add-json <name> <json>`（也可用 `-` 從 stdin 讀）（本機實測）。
- `claude mcp add-from-claude-desktop`：**只支援 macOS 與 WSL**（`claude mcp --help` 輸出「(Mac and WSL only)」，本機實測；[mcp#import-mcp-servers-from-claude-desktop](https://code.claude.com/docs/en/mcp#import-mcp-servers-from-claude-desktop)）。
- 其他子指令：`list`、`get`、`remove`、`login`、`logout`、`reset-project-choices`、`serve`（本機實測）。

### 6.4 `claude mcp serve`

- 以 **stdio** MCP server 形式啟動，把 **Claude Code 的工具**（Read、Edit、Bash 等）開放給 MCP client（[mcp#use-claude-code-as-an-mcp-server](https://code.claude.com/docs/en/mcp#use-claude-code-as-an-mcp-server)）。
- 官方原文：「This MCP server only exposes Claude Code's tools to your MCP client, so your own client is responsible for implementing user confirmation」（同上）。
- changelog 顯示也會開放 Agent 工具（修正過「Agent tool in `claude mcp serve` always reporting no available agents」），且不提供 fork subagent（release notes：[CHANGELOG](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md)）。**完整工具清單文件未列出**。
- `claude mcp serve --help` 只有 `-d`、`--verbose` 兩個選項（本機實測）。

### 6.5 Skills over MCP

- Claude Code v2.1.331+ 支援 MCP 官方擴充 `io.modelcontextprotocol/skills`（SEP-2640，狀態 Final），server 可以提供 `SKILL.md` 格式的 skills，名稱為 `<server>:<skill>`（[mcp#use-skills-from-mcp-servers](https://code.claude.com/docs/en/mcp)、[modelcontextprotocol.io/extensions/skills/overview](https://modelcontextprotocol.io/extensions/skills/overview)）。
- MCP skill 會忽略以下內容：`allowed-tools`、`hooks`、`model`、`context`、`paths`、`metadata` 等 frontmatter；`!` 指令；`@` 引用（[skills#skills-from-mcp-servers](https://code.claude.com/docs/en/skills#skills-from-mcp-servers)）。

---

## 7. Session 與被其他 agent 呼叫的介面

### 7.1 Transcript

- 預設路徑：`~/.claude/projects/<project>/<session-id>.jsonl`（[sessions#where-transcripts-are-stored](https://code.claude.com/docs/en/sessions#where-transcripts-are-stored)）。
  - `<project>` 是 **cwd 路徑**，非英數字元全換成 `-`；超過 200 字元會截斷並加 hash。
  - 例：`D:\work\my-app` → `D--work-my-app`（本機目錄名稱觀察到相同規則，本機實測）。
- 注意兩者的推導來源不同：transcript 的 `<project>` 來自 cwd，auto memory 的 `<project>` 來自 git repo（見 §5.1）。這是依文件字面整理，未實測從子目錄啟動的情況。
- 格式：每行一個 JSON 物件，可能是 message、tool use 或 result、request 紀錄、metadata。官方原文：「The entry format is internal to Claude Code and changes between versions」，並建議改用 `/export` 或腳本介面（同上）。
- 預設保留 30 天（`cleanupPeriodDays`）。可用 `CLAUDE_CONFIG_DIR` 搬移，`--no-session-persistence`（`-p`）可不寫入；`claude purge` 刪除（同上）。

### 7.2 繼續、分支、壓縮、匯出

| 操作 | 指令 | 來源 |
| :- | :- | :- |
| 繼續最近一次 | `claude --continue` / `-c` | [sessions#resume-a-session](https://code.claude.com/docs/en/sessions#resume-a-session) |
| 指定 session | `claude --resume <id\|name\|transcript.jsonl 絕對路徑>`、`/resume`、`--from-pr` | 同上 |
| 分支 | `--fork-session`（搭配 `--resume` / `--continue`）、`/branch` | [sessions#branch-a-session](https://code.claude.com/docs/en/sessions) |
| 壓縮 | `/compact [instructions]`；`--autocompact <auto\|tokens>` | [sessions#manage-context-within-a-session](https://code.claude.com/docs/en/sessions)、`claude --help` |
| 匯出 | `/export [filename]` → 剪貼簿或純文字檔 | [sessions#export-and-locate-session-data](https://code.claude.com/docs/en/sessions) |
| 指定 ID | `--session-id <uuid>` | `claude --help`（本機實測） |

- `--resume` 可以直接吃 transcript 的絕對路徑。用 session ID 時，在本機任何專案目錄都找得到（[headless#continue-conversations](https://code.claude.com/docs/en/headless#continue-conversations)）。

### 7.3 Headless 與 Agent SDK

- `claude -p "<prompt>"`（[headless](https://code.claude.com/docs/en/headless)）：
  - `--output-format text|json|stream-json`；`json` 回傳 `result`、`session_id`、usage、cost。
  - `--json-schema` 會把結果放在 `structured_output`。
  - `--input-format stream-json` 可做雙向串流。
- `--bare` 跳過 hooks、skills 探索、MCP、auto memory、`CLAUDE.md`。此時要用 `--system-prompt[-file]`、`--append-system-prompt[-file]`、`--add-dir`、`--mcp-config`、`--settings`、`--agents`、`--plugin-dir` 明確提供 context，且只接受 `ANTHROPIC_API_KEY` 或 `apiKeyHelper`（`claude --help`，本機實測；[headless#start-faster-with-bare-mode](https://code.claude.com/docs/en/headless#start-faster-with-bare-mode)）。
- 官方警告：不加 `--bare` 時，`claude -p` 會在未信任的目錄執行 `.claude/settings.json` 的 hooks，也會連 `.mcp.json` 的 server，而且沒有任何提示（同上）。
- **Agent SDK**：TypeScript `@anthropic-ai/claude-agent-sdk`，Python `claude_agent_sdk`（[agent-sdk/overview](https://code.claude.com/docs/en/agent-sdk/overview)、[agent-sdk/claude-code-features](https://code.claude.com/docs/en/agent-sdk/claude-code-features)）。
  - 省略 `settingSources` 時，會讀與 CLI 相同的 `CLAUDE.md`、skills、agents、commands。
  - `SessionStore` 可以把 transcript 鏡像到外部儲存，讓其他 host 接續（[agent-sdk/session-storage](https://code.claude.com/docs/en/agent-sdk/session-storage)）。
- **官方列出的「從腳本存取對話」途徑**（[sessions#access-conversations-from-scripts](https://code.claude.com/docs/en/sessions)）：
  - `claude -p --output-format json`
  - `claude -p --resume <id> "summarize…"`
  - hook 收到的 `transcript_path`
  - Agent SDK
- 其他可把 context 送進 Claude 的途徑：
  - `--append-system-prompt-file <file>`（[cli-reference](https://code.claude.com/docs/en/cli-reference)）
  - **channels**（research preview）：由 MCP server 把事件推進執行中的 session（[channels](https://code.claude.com/docs/en/channels)）

### 7.4 ACP（Agent Client Protocol）

- Claude Code 官方文件搜尋「Agent Client Protocol / ACP」沒有任何相關頁面，changelog 也沒有 ACP 條目，因此判定**沒有原生 ACP 支援**（官方文件搜尋、release notes）。
- 可用途徑是 `agentclientprotocol/claude-agent-acp`（npm `@agentclientprotocol/claude-agent-acp`），它建立在 Claude Agent SDK 上（「第三方／未驗證」，相對於 Anthropic 而言）（[README](https://github.com/agentclientprotocol/claude-agent-acp)）。
  - README 指出：使用既有的 `claude` 時，版本需要 2.1.328 以上。

---

## 8. 與其他三個工具的互通（官方明載）

### 8.1 Anthropic 官方文件明載

| 對象 | 機制 | 性質 | 來源 |
| :- | :- | :- | :- |
| 任何使用 `AGENTS.md` 的工具（含 Codex、Copilot、Antigravity 等） | 原生讀取 `AGENTS.md`（有互斥規則，見 §2.5） | 每個 session | [memory#agents-md](https://code.claude.com/docs/en/memory#agents-md) |
| OpenAI Codex | `/import codex` / `claude import codex [--dry-run] [--yes]` | **一次性**：instruction files（如 `AGENTS.md`）附加到對應的 `CLAUDE.md`，並帶入 MCP servers、commands、subagents、skills | [commands](https://code.claude.com/docs/en/commands)、[cli-reference](https://code.claude.com/docs/en/cli-reference)、[memory#migrate-instructions-from-other-tools](https://code.claude.com/docs/en/memory#migrate-instructions-from-other-tools) |
| Google **Gemini CLI** | `/import gemini` | 同上 | 同上 |
| Cursor | `/import cursor`（v2.1.265+）；`/init` 讀 `.cursor/rules`、`.cursorrules` | 同上 | 同上 |
| GitHub Copilot | `/init` 讀 `.github/copilot-instructions.md` | 一次性，用於產生 `CLAUDE.md` | [memory#migrate-instructions-from-other-tools](https://code.claude.com/docs/en/memory#migrate-instructions-from-other-tools) |
| 任何 Agent Skills 相容工具 | `SKILL.md` 遵循開放標準；只用 6 個標準欄位即可在各處使用 | 格式相容，目錄不相容（只讀 `.claude/skills`） | [skills](https://code.claude.com/docs/en/skills) |
| 任何 MCP client | `claude mcp serve`；可匯入其他 client 的 `mcpServers` JSON | — | [mcp](https://code.claude.com/docs/en/mcp) |

- `/import` 的限制：
  - 需要 v2.1.213+。
  - 在 Bedrock、Google Cloud Agent Platform、Foundry、Claude Platform on AWS、Claude apps gateway 上不可用。
  - 關閉 feature-flag fetching 時也不可用。
  - 在 `-p` 模式下只列出結果，並給出確認用的指令（[commands](https://code.claude.com/docs/en/commands)）。
  - `claude import --help` 列出的來源只有 `codex, gemini, cursor`（本機實測）。
- `/init` 偵測到 Codex 或 Gemini CLI 設定時，會主動提議執行 `/import`（[commands](https://code.claude.com/docs/en/commands)）。
- **沒有官方明載的部分**：
  - Claude Code 文件沒有提到 **Antigravity**、`agy` 或 **Copilot CLI**（文件搜尋「Antigravity」無相關結果）。
  - `/import` 沒有 `copilot` 或 `antigravity` 來源。
  - `/import gemini` 是否涵蓋 Antigravity CLI 的設定，未明載。
  - 沒有官方的雙向同步機制，也沒有「把 Claude session 交給其他工具」的官方功能。

### 8.2 其他廠商針對 Claude Code 發布的官方介面（不屬 Anthropic 文件）

- **OpenAI `openai/codex-plugin-cc`**：裝在 Claude Code 裡的 plugin，透過 `/plugin marketplace add openai/codex-plugin-cc` 安裝，提供 `/codex:review`、`/codex:rescue`、`/codex:transfer` 等（[README](https://github.com/openai/codex-plugin-cc)，OpenAI 官方 repo）。
  - `/codex:transfer` 會讀 `~/.claude/projects/` 下的 Claude Code transcript，再透過「Codex's external-agent session importer」轉成可用 `codex resume <id>` 接續的 Codex thread。這是目前唯一找到、由廠商官方提供的 session 跨工具轉移。
  - 依賴的 transcript 格式被 Anthropic 標為內部格式（見 §7.1）。
- 其他工具（Codex、Copilot CLI、Antigravity）是否讀 `CLAUDE.md`、`.claude/skills/`、`.mcp.json`，屬於各自工具的研究檔範圍，本檔不處理。

---

## 9. 相容性速查表

| 項目 | Claude Code 2.1.346 |
| :- | :- |
| reads `AGENTS.md` | **是**，v2.1.277+。預設只在 cwd 及上層沒有 `CLAUDE.md`、`.claude/CLAUDE.md`、`CLAUDE.local.md` 時讀取；可設 `claude-md-and-agents-md` 讓兩者都讀；不讀 `AGENTS.override.md`、`AGENTS.local.md`（[memory#agents-md](https://code.claude.com/docs/en/memory#agents-md)） |
| reads `CLAUDE.md` | **是**，原生。managed → user → 上層到 cwd → `CLAUDE.local.md`；子目錄 on demand；支援 `@path` import（4 層）（[memory](https://code.claude.com/docs/en/memory#how-claude-md-files-load)） |
| reads `GEMINI.md` | **否**（不在任何載入位置）。`/import gemini` 可一次性匯入 Gemini CLI 設定（[commands](https://code.claude.com/docs/en/commands)） |
| reads `.github/copilot-instructions.md` | **每個 session：否**。`/init` 會讀一次，併入產生的 `CLAUDE.md`（[memory#migrate-instructions-from-other-tools](https://code.claude.com/docs/en/memory#migrate-instructions-from-other-tools)） |
| project skills dirs read | `.claude/skills/<name>/SKILL.md`（cwd 往上到 repo root；cwd 以下 on demand；`--add-dir` 目錄）；`.claude/commands/*.md`；**不讀 `.agents/skills`**（[skills#choose-where-skills-load](https://code.claude.com/docs/en/skills#choose-where-skills-load)） |
| user skills dirs read | `~/.claude/skills/<name>/SKILL.md`、`~/.claude/commands/`、`~/.claude/skills/synced/`（claude.ai 同步）；managed 目錄的 `.claude/skills/`；plugin `skills/`（同上） |
| MCP config file + format | JSON `{"mcpServers":{...}}`：`.mcp.json`（project）、`~/.claude.json`（local/user）、`managed-mcp.json` 或 `managedMcpServers`（managed）、`--mcp-config`；`.mcp.json` 支援 `${VAR}` 與 `${VAR:-default}`（[mcp#mcp-installation-scopes](https://code.claude.com/docs/en/mcp#mcp-installation-scopes)） |
| can run as MCP server | **是**，`claude mcp serve`（stdio），開放 Claude Code 的工具（[mcp#use-claude-code-as-an-mcp-server](https://code.claude.com/docs/en/mcp#use-claude-code-as-an-mcp-server)） |
| supports ACP (Agent Client Protocol) | **原生：否**（官方文件與 changelog 無 ACP）。可用 `@agentclientprotocol/claude-agent-acp` adapter（建立在 Agent SDK 上，第三方）（[claude-agent-acp](https://github.com/agentclientprotocol/claude-agent-acp)） |
| headless command | `claude -p "<prompt>" --output-format text\|json\|stream-json [--input-format stream-json] [--bare] [--resume <id>]`；另有 Agent SDK（TS / Python）（[headless](https://code.claude.com/docs/en/headless)） |
| session transcript path + format | `~/.claude/projects/<cwd 非英數字元換成 ->/<session-id>.jsonl`；JSONL，**內部格式、會隨版本變動**；預設保留 30 天（[sessions#where-transcripts-are-stored](https://code.claude.com/docs/en/sessions#where-transcripts-are-stored)） |
| hooks config path | `hooks` 鍵，位於 `~/.claude/settings.json`、`.claude/settings.json`、`.claude/settings.local.json`、managed settings；plugin `hooks/hooks.json`；skill 與 subagent frontmatter `hooks`（[hooks#hook-locations](https://code.claude.com/docs/en/hooks#hook-locations)） |
| plugin/marketplace format | Plugin：`.claude-plugin/plugin.json`（optional）+ `skills/`、`commands/`、`agents/`、`hooks/hooks.json`、`.mcp.json`、`.lsp.json` 等；Marketplace：`.claude-plugin/marketplace.json`（[plugins/manifest-reference](https://code.claude.com/docs/en/plugins/manifest-reference#standard-layout)、[plugins/marketplace-reference](https://code.claude.com/docs/en/plugins/marketplace-reference#marketplace-file)） |
| persistent memory path + format | `~/.claude/projects/<repo>/memory/MEMORY.md`（索引，前 200 行或 25KB 自動載入）+ topic `.md`（YAML frontmatter：`type`、`modified`）；可用 `autoMemoryDirectory` 搬移；只存在本機。subagent 用：`~/.claude/agent-memory/<agent>/`、`.claude/agent-memory/<agent>/`、`.claude/agent-memory-local/<agent>/`（[memory#auto-memory](https://code.claude.com/docs/en/memory#auto-memory)、[sub-agents#enable-persistent-memory](https://code.claude.com/docs/en/sub-agents#enable-persistent-memory)） |

---

## 10. 未確認／待查

- **`/import codex|gemini|cursor` 實際讀哪些檔案、如何對映**：文件只寫「instruction files such as `AGENTS.md`… MCP servers, commands, subagents, and skills」。
  - 不知道是否讀 `~/.codex/config.toml`、`~/.codex/AGENTS.md`、`~/.gemini/settings.json`、`GEMINI.md`、`.agents/skills`。
  - 沒有執行 `claude import codex --dry-run` 驗證，因為這個指令會啟動互動 session，違反本次限制。
- **`/import gemini` 是否涵蓋 Google Antigravity CLI（`agy`）**：文件只提到「Google Gemini CLI」。
- **`~/.claude.json` 中 user scope MCP 的確切 JSON 鍵**：推測是頂層 `mcpServers`，文件只有 local scope 的範例（`projects["<path>"].mcpServers`）。
- **`claude mcp serve` 開放的完整工具清單**：文件沒有列出；只能從 changelog 推知包含 Bash、PowerShell、Read、Agent 等。
- **auto memory 的 `<project>` 推導**：文件寫「derived from the git repository」，transcript 則是 cwd 編碼。從子目錄啟動時兩者是否落在不同目錄，未實測。
- **auto memory topic 檔 frontmatter 的完整 schema**：文件只提到 `type` 與 `modified`。
- **`claude-agent-acp` 的維護者與相容範圍**：repo 在 `agentclientprotocol` 組織下，Anthropic 文件沒有背書；功能清單取自 README，未實際執行。
- **`openai/codex-plugin-cc` 的 `/codex:transfer`** 依賴 Claude Code 的內部 transcript 格式，轉換的保真度未驗證。
- 本檔沒有實測任何載入行為（例如 `AGENTS.md` 與 `CLAUDE.md` 的互斥），全部依官方文件與 changelog 整理。
  - **已補上（彙整階段，2026-12-14）**：本機實測了 5 種指令檔組合與 skill 的載入，結果和本檔一致。細節見 [09-local-verification.md](09-local-verification.md) §3、§4。
  - 實測另外發現兩件本檔沒有記載的事：Claude Code 不載入 session 暫存目錄（scratchpad）內的指令檔；內建 plugin 也會檢查 `.claude/AGENTS.md` 這個位置（未測它的行為）。見 09 §2.4、§3。

---

## 11. 來源

官方文件（code.claude.com，皆於 2026-12-14 取得）：

- [Documentation index — llms.txt](https://code.claude.com/docs/llms.txt)
- [How Claude remembers your project（memory）](https://code.claude.com/docs/en/memory)
- [Extend Claude with skills](https://code.claude.com/docs/en/skills)
- [Create custom subagents](https://code.claude.com/docs/en/sub-agents)
- [Hooks reference](https://code.claude.com/docs/en/hooks)
- [Plugin manifest reference](https://code.claude.com/docs/en/plugins/manifest-reference)
- [Marketplace reference](https://code.claude.com/docs/en/plugins/marketplace-reference)
- [Connect Claude Code to tools via MCP](https://code.claude.com/docs/en/mcp)
- [Control MCP server access for your organization（managed MCP）](https://code.claude.com/docs/en/managed-mcp)
- [Manage sessions](https://code.claude.com/docs/en/sessions)
- [Run Claude Code programmatically（headless）](https://code.claude.com/docs/en/headless)
- [Settings files and precedence](https://code.claude.com/docs/en/settings)
- [Deploy managed settings](https://code.claude.com/docs/en/managed-settings)
- [Explore the .claude directory](https://code.claude.com/docs/en/claude-directory)
- [Commands](https://code.claude.com/docs/en/commands)
- [CLI reference](https://code.claude.com/docs/en/cli-reference)
- [Push events into a running session with channels](https://code.claude.com/docs/en/channels)
- [Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)、[Use Claude Code features in the SDK](https://code.claude.com/docs/en/agent-sdk/claude-code-features)、[Persist sessions to external storage](https://code.claude.com/docs/en/agent-sdk/session-storage)
- 官方文件搜尋端點 `https://code.claude.com/docs/.well-known/search?q=...`：用於確認 ACP、Antigravity、`.agents/skills` 沒有相關內容

Release notes：

- [anthropics/claude-code CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md)（2.1.277 新增 AGENTS.md 支援、2.1.281 擴大支援範圍、`/import` 與 `claude mcp serve` 相關修正）

規格：

- [Agent Skills specification](https://agentskills.io/specification)
- [Agent Skills — Adding skills support（client 實作）](https://agentskills.io/client-implementation/adding-skills-support)
- [MCP Skills extension（io.modelcontextprotocol/skills）](https://modelcontextprotocol.io/extensions/skills/overview)

其他廠商或第三方 repo：

- [openai/codex-plugin-cc README](https://github.com/openai/codex-plugin-cc)（OpenAI 官方，非 Anthropic）
- [agentclientprotocol/claude-agent-acp README](https://github.com/agentclientprotocol/claude-agent-acp)（第三方／未驗證）

本機實測（Windows 11、Git Bash）：

- `claude --version`、`claude --help`
- `claude import --help`、`claude mcp --help`、`claude mcp add --help`、`claude mcp serve --help`、`claude plugin --help`
- 列出 `~/.claude/` 與 `~/.claude/projects/` 的目錄名稱（未開啟任何檔案）
