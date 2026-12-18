# 03 — Google Antigravity（`agy` CLI 為主）的知識與脈絡機制

- 研究日期：2026-12-14
- 適用版本：本機 `agy` **1.5.21**（「本機實測」）。官方文件與 changelog 寫到 CLI v1.5.30（2026-12-12）、App v2.40.0（2026-12-11）、Antigravity IDE v2.10.0（2026-12-04）（[changelog][changelog]）。文件中標示「v1.5.22+」的功能，本機版本可能還沒有。
- 證據標記：沒有標記的連結都指向 `antigravity.google/docs` 官方文件或 Google 官方部落格。「本機實測」指在本機執行 `agy --help`／`agy <sub> --help`，或列出 `~/.gemini/*` 的目錄與檔名，沒有讀任何憑證檔。「本機實測（內建 skill 文件）」指 agy 安裝時附帶、位於 `~/.gemini/antigravity-cli/builtin/skills/` 的 Google 官方 SKILL.md／docs，屬於廠商隨附文件，不是網站文件。

---

## 0. `agy` 是什麼（IDE、CLI、Gemini CLI 的關係）

| 產品 | 是什麼 | 資料目錄（`<app_data_dir>`） |
|---|---|---|
| Antigravity IDE（standalone） | 2025-11-18 以 v1.11.2 首發的 AI IDE，原本內建 Agent Manager（[changelog][changelog]）。2.x 仍在發版（v2.10.0，2026-12-04）。企業登入「不適用於 standalone Antigravity IDE」（[FAQ][faq]） | `~/.gemini/antigravity-ide/`（[hooks][hooks]） |
| Antigravity App | 2.0（2026-05-19）起獨立的桌面程式，「Evolved from the Agent Manager」（[overview][ov]） | `~/.gemini/antigravity/`（[hooks][hooks]） |
| Antigravity CLI（`agy`） | 2026-05-19 對所有人開放，「Built in Go」，用的是跟 Antigravity 2.0 桌面 App「the same agent harness」（[Google Developers Blog][blog]） | `~/.gemini/antigravity-cli/`（[hooks][hooks]） |
| IDE extensions | VS Code、Visual Studio、JetBrains、Zed、Xcode、Eclipse、Android Studio（[llms.txt][llms]、[changelog][changelog]） | —（JetBrains／Zed／Xcode 走 ACP，見 §7） |
| Gemini CLI | 開源的 `gemini`，是另一個產品 | `~/.gemini/settings.json` 等（[README][gcli-readme]） |

**與 Gemini CLI 的關係：消費者端被取代，產品本身沒有合併。**
- 官方部落格（2026-05-19）：自 **2026-06-18** 起，Gemini CLI 不再服務 Google AI Pro／Ultra 與免費 Code Assist 個人用戶。Code Assist Standard／Enterprise 與付費 API key 不受影響。可帶過去的項目有 Agent Skills、Hooks、Subagents、Extensions（改稱 Antigravity plugins），而且「won't be 1:1 feature parity」（[blog][blog]）。
- Gemini CLI README 寫的是「Free individual access and Google AI Pro / Ultra … moved to Antigravity CLI on June 18, 2026」，專案改為「maintained for enterprise Gemini Code Assist workflows on Google Cloud」（[README][gcli-readme]）。
- `agy` 是另一個 Go binary，不是 Gemini CLI 改版。遷移方式是第一次啟動時出現的 checklist，加上 `agy plugin import gemini`（[gcli-migration][gcli-mig]）。官方 Antigravity CLI 原始碼 repo：未找到（未驗證是否閉源）。

**App、CLI、IDE extensions 共用的部分**：官方稱它們是「three front doors to the same assistant」，共用登入，也讀同一組 `.agents/` 與 `~/.gemini/config/`。只有 CLI 的終端偏好、快捷鍵和額外的 CLI skill 目錄不共用（[choosing-a-surface][surface]）。

**`~/.gemini/` 底下的共用矩陣**

| 路徑 | Gemini CLI | agy CLI | App | Antigravity IDE |
|---|---|---|---|---|
| `~/.gemini/GEMINI.md` | 讀（[gcli-ctx][gcli-ctx]） | 讀（[rules][rules]） | 讀 | 讀 |
| `~/.gemini/AGENTS.md` | 預設不讀（要設定 `context.fileName`，[gcli-ctx][gcli-ctx]） | 讀 | 讀 | 讀 |
| `~/.gemini/config/{AGENTS,GEMINI}.md`、`config/rules/` | 不讀 | 讀 | 讀 | 文件列的 IDE 全域清單沒有 `config/AGENTS.md`、`config/GEMINI.md`（[rules][rules]） |
| `~/.gemini/config/skills/`、`agents/`、`plugins/`、`hooks.json`、`mcp_config.json` | 不讀 | 讀 | 讀 | skills／MCP／hooks 讀（[skills][skills]、[mcp][mcp]、[hooks][hooks]） |
| `~/.gemini/skills/` | 讀（[gcli-skills][gcli-skills]） | 讀，而且優先序最高（[disc][disc]） | **不讀** | 未列 |
| `~/.agents/skills/` | 讀（alias，[gcli-skills][gcli-skills]） | 讀（CLI v1.5.16 起，[changelog][changelog]） | 讀 | 未列 |
| `~/.gemini/settings.json`（Gemini CLI 主設定，含 `mcpServers`） | 讀 | **不讀**，MCP 要搬到 `~/.gemini/config/mcp_config.json`（[gcli-mig][gcli-mig]） | — | — |
| `~/.gemini/extensions/` | 讀 | 只當 `agy plugin import gemini` 的來源（[plugins][plugins]） | — | — |

本機觀察（本機實測）：
- `~/.gemini/config/` 有 `.migrated`、`import_manifest.json`、`config.json`、`mcp_config.json`、`plugins/`、`skills/`、`projects/`、`sidecars/`。
- `~/.gemini/antigravity-backup/` 的結構跟 `antigravity-ide/` 一樣，用途沒有官方說明（未驗證，推測和 IDE v2.0.3「import customizations from Antigravity 1.0」有關，見 [changelog][changelog]）。

---

## 1. 摘要

- `agy` 是取代消費者版 Gemini CLI 的另一個 Go CLI。它和 Antigravity App 共用 harness，也共用 `~/.gemini/config/` 與 `.agents/` 這兩個客製化根目錄（[blog][blog]、[surface][surface]）。
- 指令檔原生讀取 **`AGENTS.md` 和 `GEMINI.md`**，兩者沒有優先序，全部累加。範圍是工作目錄往上到 repo root，**不往下讀子目錄**（[rules][rules]、[disc][disc]）。**不讀 `CLAUDE.md`、`.github/copilot-instructions.md`**。
- Skills 宣稱遵循 agentskills.io 開放標準。專案路徑是 `.agents/skills/`。使用者路徑是 `~/.gemini/config/skills/` 和 `~/.agents/skills/`，CLI 另外讀 `~/.gemini/skills/` 與 `~/.gemini/antigravity-cli/skills/`（[skills][skills]）。
- MCP 設定是 `~/.gemini/config/mcp_config.json` 與 `.agents/mcp_config.json`，格式是 JSON `mcpServers`，遠端用 `serverUrl` 或 `url`，**不支援 SSE**。專案的 `.mcp.json` 會被忽略（[mcp][mcp]、[build-plugins][build-plugins]）。
- 2.x 文件**沒有自動的跨 session 記憶**。`/learn` 在使用者核准後，把教訓寫進規則或 skill 的 Markdown（[learn][learn]）。1.x 的 Knowledge Items 官方頁已經 404，只剩 IDE 設定頁還提到（[settings][settings]）。
- 給其他 agent 呼叫的介面：`agy -p`（headless，支援 json／stream-json）、`agy acp`（ACP v1 stdio server）。**沒有 MCP server 模式**。Claude Code 與 Codex 有官方遷移指南，做法是一次性複製成單一 plugin。**沒有 Copilot 的任何官方互通**。

---

## 2. 指令檔（instructions / rules）

### 2.1 讀取位置

| 範圍 | 檔案 | 說明 |
|---|---|---|
| 工作區（含往上到 repo root 的每一層） | `<dir>/AGENTS.md`、`<dir>/GEMINI.md`、`<dir>/.agents/AGENTS.md`、`<dir>/.agents/GEMINI.md`、`<dir>/.agents/rules/*.md`（舊的 `.agent/rules/*.md` 也讀） | [rules][rules] |
| 全域（一律生效） | `~/.gemini/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.gemini/config/AGENTS.md`、`~/.gemini/config/GEMINI.md` | [rules][rules] |
| 全域（模組化，需要 frontmatter） | `~/.gemini/config/rules/*.md` | [rules][rules] |
| Plugin | `~/.gemini/config/plugins/<plugin>/rules/`（建議放 `rules/AGENTS.md`） | [rules][rules]、本機實測（內建 skill 文件 `agy-customizations/docs/plugins.md`） |
| 遠端 agent | 附加的 GitHub repo 和遠端 `~/.gemini` 裡的 `AGENTS.md`／`GEMINI.md` | [rules][rules] |

- 往上走到「含 `.git` 或 non-colocated `.jj` 的資料夾」為止。如果不在 repo 裡，只讀工作資料夾本身。**子資料夾的 `AGENTS.md` 不載入**，例如開 repo root 時不會讀 `src/routes/AGENTS.md`（[disc][disc]）。
- 也認得 `.agent/`、`_agents/`、`_agent/` 這幾個資料夾名稱，新專案建議用 `.agents/`（[disc][disc]）。
- `rules/` 只掃一層。要載入巢狀目錄，得在 `.agents/rules.json` 用 `include_only` 註冊（[rules][rules]）。

### 2.2 格式與啟用模式

- `AGENTS.md`／`GEMINI.md` 不需要 frontmatter，一律視為 `always_on`（[rules][rules]）。
- `rules/*.md` **必須**有 YAML frontmatter `trigger`，否則「silently discarded」。`alwaysOn` 這類 camelCase 寫法無效（[rules][rules]）。

| `trigger` | 行為 |
|---|---|
| `always_on` | 每回合把全文放進 system prompt |
| `model_decision` | 只注入路徑和 `description`，需要時才讀全文（`description` 必填） |
| `glob` | 操作的檔案符合 `globs`（逗號分隔字串，例如 `"*.py, *_test.py"`）時啟用 |
| `manual` | 不自動載入，要用 `@` 提及。**CLI 不支援 rule mention** |

### 2.3 大小限制

- 單檔 **24,000 bytes**，在 `@[label](path)` 展開之後才計算，超過就截斷（[rules][rules]）。
- 全域規則和 `always_on` 規則共用 **20,000 tokens** 預算（`defaultRulesBudget`）。超出時從最大的檔開始降級成 `- <path>: <description>` 指標（[rules][rules]、本機實測（內建 skill 文件 `agy-customizations/docs/rules.md`））。

### 2.4 Include 語法（跨工具差異點）

- `@[label](path)`：在規則檔裡**內嵌**目標檔內容。相對路徑以規則檔所在目錄為基準，`~/` 展開為家目錄（[rules][rules]）。
- `@filename`：**不內嵌**，只改寫成工作區絕對路徑讓 agent 自己去讀（[rules][rules]）。所以 Claude Code 風格的 `@path` import 在 agy 裡不會展開內容。

### 2.5 優先序與其他工具的檔案

- 規則是累加的：「Rules don't replace each other. Every rule found is loaded」，文件沒有定義 `AGENTS.md` 和 `GEMINI.md` 的優先序（[disc][disc]、[rules][rules]）。第三方文章對誰優先說法互相矛盾，以官方的「累加」為準。重複發現的同一檔只套用一次（本機實測（內建 skill 文件 `rules.md`））。
- `CLAUDE.md`：discovery 清單沒有它，**原生不讀**。只能用 `/migrate-agent-settings` 把 `~/.claude/CLAUDE.md` 一次性轉成 plugin 的 `rules/claude.md`（`trigger: always_on`）（[mig-cc][mig-cc]）。
- `.github/copilot-instructions.md`：官方文件、遷移指南、內建 migrate skill 都沒提到，**不讀**（[rules][rules]、[disc][disc]、本機實測（內建 skill 文件 `migrate-agent-settings/SKILL.md`））。
- **`AGENTS.md` 從哪一版開始支援：官方 changelog 沒有對應條目**。App v2.11.0（2026-08-26）才看到「`@path/to/file` references inside AGENTS.md」（[changelog][changelog]）。第三方說法有 IDE 1.20.3（2026-03-05）、v2.2.1、1.21.6 三種（[gradually.ai][3p-cl]，第三方／未驗證）。CLI 端的 `AGENTS.md` 支援寫在 [gcli-migration][gcli-mig] 和 [rules][rules]，起始版本未知。

### 2.6 介面差異

- App：Customizations → Installed → Skills & Rules。CLI：不支援 `manual` 規則的 @-mention。IDE：side panel 的「…」→ Customizations → Rules，用「+ Global」或「+ Workspace」建立（[rules][rules]）。
- 規則和 skill 每回合前會重新讀取（[disc][disc]）。

---

## 3. Skills

### 3.1 位置（依介面）

| 介面 | 工作區 | 使用者／全域 |
|---|---|---|
| agy CLI | `<root>/.agents/skills/<name>/`（舊的 `.agent/skills` 也支援），以及往上每一層到 repo root 的 `.agents/skills/` | `~/.gemini/config/skills/`、`~/.agents/skills/`、`~/.gemini/config/plugins/<p>/skills/`，**另外**還有 `~/.gemini/antigravity-cli/skills/`、`~/.gemini/skills/` |
| App | `.agents/skills/` | `~/.gemini/config/skills/`、`~/.agents/skills/` |
| Antigravity IDE | `.agents/skills/` | `~/.gemini/config/skills/`，以及舊路徑 `~/.gemini/antigravity/skills/` |

來源：[skills][skills]、[disc][disc]。**工作區的 `.gemini/skills/` 不會被 agy 讀**，要搬到 `.agents/skills/`（[gcli-mig][gcli-mig]）。本機內建 skill 在 `~/.gemini/antigravity-cli/builtin/skills/`，例如 `agy-customizations`、`migrate-agent-settings`、`migrate-workflows`、`conversations`、`run-workflow`（本機實測）。

### 3.2 優先序（名稱衝突時）

1. repo 內的個人資料夾（`.gemini/config.json` 的 `personal_customization_dir`，例如 `people/{user}`）
2. 工作區（含 manifest）
3. `~/.gemini/config/`
4. `~/.agents/skills/`
5. 內建

**CLI 例外**：`~/.gemini/antigravity-cli/skills/` 和 `~/.gemini/skills/` 的優先序高於以上全部，而且 manifest 的 `exclude` 也藏不掉它們。Plugin skill 以 `<plugin>:<skill>` 命名，不會衝突（[disc][disc]）。

### 3.3 格式與規格相容性

- 官方明說 skills 是「open standard … agentskills.io」（[skills][skills]）。
- Frontmatter：`name`（選填，預設為資料夾名）、`description`（必填）、`disable-slash-command`（Antigravity 自己的擴充，預設 `false`）（[skills][skills]）。
- 選用子目錄：`references/`、`scripts/`、`examples/`、`resources/`（[skills][skills]）。
- Antigravity 的擴充：版本化套件 `skills/<package>/<version>/SKILL.md`，優先解析 `stable` channel，否則取最高 SemVer（[skills][skills]）。
- 和 Claude Code 的差異：Claude Code 允許 `SKILL.md` 沒有 frontmatter 或 `name`，「Antigravity drops those」。frontmatter 的 `name` 必須和資料夾名一致（本機實測（內建 skill 文件 `migrate-agent-settings/SKILL.md`））。
  - **彙整階段更正（2026-12-14）**：這一句是內建文件在「搬移 Claude Code skill」步驟內的寫法，不是載入規則。本機實測（1.5.30）：`name` 和資料夾名稱不同的 skill 照常列出，名稱取自 frontmatter。官方 [skills][skills] 頁也寫 `name` 是選填。見 [09-local-verification.md](09-local-verification.md) §4。
- **目錄 junction（彙整階段補充，本機實測 1.5.30）**：結果分兩種情況。
  - 整個 `.agents/skills` 是 junction：`agy` 會列出裡面的 skill。
  - `.agents/skills/<name>` 這個單一 skill 資料夾是 junction：`agy` 不會列出它。junction 的目標在專案內或專案外，結果相同。6 次清單執行都相同。原因沒有查明。
  - 官方文件沒有提到 symlink 或 junction 形式的 skill 資料夾。見 09 §4。
- **Claude Code 的擴充欄位（彙整階段補充，本機實測 1.5.30）**：frontmatter 含 `context`、`hooks`、`allowed-tools` 等 Claude Code 欄位的 skill 照常列出。見 09 §4。
- 只掃一層。要載入其他或更深的目錄，用 `.agents/skills.json` 或 `~/.gemini/config/skills.json` 的 `entries`／`inherits`／`include_only`／`exclude`，不支援萬用字元（[disc][disc]）。`entries.path` 可以是 repo 相對路徑，也就是能指向任意已提交的目錄（本機實測（內建 skill 文件 `json_configs.md`））。
  - 彙整階段補充（本機實測 1.5.30）：在 `.agents/skills.json` 寫 `{"entries":[{"path":".claude/skills"}]}` 之後，`agy` 列出了專案 `.claude/skills/` 內的 skill。見 [09-local-verification.md](09-local-verification.md) §4.2。

### 3.4 限制

| 項目 | 數值 |
|---|---|
| 單次讀檔 | 800 行或 46,080 bytes |
| 預載 body | 24,000 bytes（從底部截斷） |
| 客製化總預算 | 20,000 tokens，由 user skills、subagents、workflows、MCP tools 共用，內建不計 |
| 標準建議 | name 64 字元、description 1,024 字元、body 少於 500 行 |

來源：[skills][skills]。

### 3.5 Skill 即 slash command

- CLI 裡 skill 會自動變成 `/<skill-name>`，除非設了 `disable-slash-command: true`。編輯後用 `/skills reload` 重新載入（[skills][skills]）。
- 沒有獨立的「自訂指令」格式，自訂 slash command 一律是 skill（[slash][slash]）。

### 3.6 Workflows（舊機制）

- 已棄用：「Workflows are deprecated, and a new workflows system is on the way」，現有的 workflow 暫時還能用。每檔上限 12,000 字元（[ide/workflows][wf]）。
- 路徑：工作區 `.agents/workflows/<name>.md`，全域 `~/.gemini/config/global_workflows/<name>.md`。遷移工具也會掃 `~/.gemini/config/workflows/`（[wf2sk][wf2sk]）。
- `/migrate-workflows` **只能在 App 2.12.0 以上使用**，CLI 和 IDE 都沒有。它會把原檔改名成 `.bak`（[wf2sk][wf2sk]）。CLI 是否讀舊 workflow：文件沒寫。
- `/run-workflow`（Dynamic Workflows）是另一個功能，不要混淆（[llms.txt][llms]）。

---

## 4. 自訂 agent、指令、hooks、plugins

### 4.1 Custom subagents

| 範圍 | 路徑 |
|---|---|
| 工作區 | `.agents/agents/<name>.md` 或 `.agents/agents/<name>/agent.md` |
| 全域 | `~/.gemini/config/agents/<name>.md` |
| Plugin | `plugins/<plugin>/agents/` |
| Manifest | `.agents/agents.json`、`~/.gemini/config/agents.json` |

- 格式是 Markdown 加 YAML frontmatter，body 是 system prompt（[subagents][subagents]）。
- 主要鍵：`name`、`description`、`tools`、`excludeDefaultComponents`、`mainAgent`（預設 true）、`subagent`（預設 true）、`model`（`inherit`／`flash`／`pro`）、`commandExecutionPolicy`、`mcpServers`、`skills`／`plugins`／`rules`／`agents`／`hooks`（[subagents][subagents]）。
- 工具名稱是 Antigravity 自己的一套：`read_file`、`edit_file`、`write_file`、`run_command`、`manage_task`、`search_web`。Claude Code 的 `Read`／`Edit`／`Bash`… 要對應過來，`model` 和 `color` 會被丟掉（[mig-cc][mig-cc]）。
- 文件警告：tool 名稱寫錯可能讓 subagent hang 住（[subagents][subagents]）。
- 呼叫方式：parent 用 `invoke_subagent`。CLI 用 `/agents` 面板管理，`@name` 傳訊息給 subagent。最多巢狀 10 層。transcript 會留在 JSONL log（[subagents][subagents]）。

### 4.2 Hooks

| 範圍 | 路徑 |
|---|---|
| 工作區 | `.agents/hooks.json` |
| 全域 | `~/.gemini/config/hooks.json` |
| Plugin | plugin 根目錄的 `hooks.json` |

- App、CLI、IDE、ACP 都用同一組位置。CLI **不會**載入寫在 `~/.gemini/antigravity-cli/settings.json` 裡的 hooks（[hooks][hooks]、[ide-acp][ide-acp]）。
- 結構：最外層是「hook 名稱 → 事件設定」，每組可以設 `enabled`。`PreToolUse`／`PostToolUse` 用 `matcher`（regex）包住 `hooks` 陣列，其他事件直接列 handler（[hooks][hooks]）。
- 事件：`SessionStart`、`PreToolUse`、`PostToolUse`、`PreInvocation`、`PostInvocation`、`Stop`（[hooks][hooks]）。
- 協定：stdin 傳 camelCase JSON，欄位有 `conversationId`、`workspacePaths`、`transcriptPath`、`artifactDirectoryPath` 等。stdout 回 JSON，例如 `decision`：`allow`／`auto_approve`／`deny`／`ask`／`force_ask`／`deny_unless_prior_grant`。exit 0 才採用輸出。user 和 workspace hooks 失敗時 **fail open**（[hooks][hooks]）。
- 和 Claude Code 的差異：事件名有部分重疊，但頂層結構（具名 hook group）、camelCase payload、工具名稱都不同。Claude Code 的 hooks 和 permissions **不會被遷移**（[mig-cc][mig-cc]）。
- Plugin 另外支援「portable hooks」spec 1.1.0：`$schema` 為 `https://agent-plugins.org/schemas/1.1.0/hooks.schema.json`，payload 是 snake_case，有 `UserPromptSubmit` 事件（[build-plugins][build-plugins]）。

### 4.3 Plugins 與 Marketplace

- 結構：`plugin.json`（或 `.antigravity-plugin/plugin.json`，後者優先），加上選用的 `skills/`、`agents/`、`rules/`、`hooks.json`、`mcp_config.json`（[plugins][plugins]、[build-plugins][build-plugins]）。
- 安裝位置：全域 `~/.gemini/config/plugins/`，工作區 `.agents/plugins/`。從 App 或 CLI 的 Marketplace 安裝後兩邊都看得到（[plugins][plugins]）。
- 啟用狀態記在 `config.json` 的 `plugins` map（本機實測（內建 skill 文件 `plugins.md`））。
- Marketplace：catalog 有 `antigravity-plugins-official` 和 `antigravity-plugins-partners`，用 `agy plugin install <name>[@catalog]` 安裝，也可以給 GitHub URL 或本機目錄（[plugins][plugins]）。
- `agy plugin validate` 可以檢查 marketplace.json（檔案或 URL）裡列的每個 plugin。另外有 `agy plugin link <mp> <target>`（本機實測 `--help`），語意未查證。
- 匯入其他工具的 plugin：`agy plugin import [gemini|claude]` 分別讀 `~/.gemini/extensions/` 和 `~/.claude/plugins/`（[plugins][plugins]）。`agy plugin install` 遇到 Gemini CLI 的 `gemini-extension.json` 或 Claude Code 的 `.claude-plugin/plugin.json` 時，會把 `hooks/hooks.json` staging 成 plugin 根目錄的 `hooks.json`（本機實測（內建 skill 文件 `plugins.md`））。
- 多工具 repo 的行為：`.mcp.json` 被忽略；`mcp.json` 只有在 `plugin.json` 宣告 Agent Plugins `$schema` 時才載入；plugin 根目錄的 `AGENTS.md` 被忽略，規則只從 `rules/` 讀（[build-plugins][build-plugins]）。
- Agent Plugins：vendor-neutral 標準，1.0.0 版，TSC 成員來自 Amazon、Cursor、Microsoft、OpenAI、Vercel。頁面沒有列出 Google（[agent-plugins.org][ap]）。Antigravity 透過 `$schema` 部分相容。

### 4.4 團隊共享機制（官方明載的事實）

- 把 `.agents/` 加上根目錄的 `AGENTS.md`／`GEMINI.md` 提交到 repo（[disc][disc]）。
- 用 manifest 的 `inherits` 指向共享的 `*.json`，或用 `entries` 指向 repo 內的目錄，例如 `tools/agents/skills`（本機實測（內建 skill 文件 `json_configs.md`））。
- 個人覆寫：在 repo 根的 `.gemini/config.json` 設 `personal_customization_dir: "people/{user}"`（[disc][disc]）。
- 工作區 plugin 放在 `.agents/plugins/`，或發佈到 Marketplace（[plugins][plugins]）。

---

## 5. 記憶（memory）

| 機制 | 介面 | 儲存 | 可讀檔？ | 來源 |
|---|---|---|---|---|
| `/learn` | App、CLI、IDE extensions | 規則：`AGENTS.md`／`GEMINI.md`／`.agents/rules/<name>.md`，或全域的 `~/.gemini/{AGENTS,GEMINI}.md`、`~/.gemini/config/{AGENTS,GEMINI}.md`、`~/.gemini/config/rules/<name>.md`。Skill：`.agents/skills/<name>/SKILL.md` 或 `~/.gemini/config/skills/<name>/SKILL.md` | 是（Markdown） | [learn][learn] |
| Knowledge Items | 1.x IDE 的功能 | IDE：`~/.gemini/antigravity-ide/` 存放「artifacts, knowledge items, and configuration files」 | 格式沒有官方文件 | [settings][settings] |
| Artifacts | 全部介面 | `<app_data_dir>/brain/<conversation-id>/`（見下） | 是（Markdown 加 JSON） | 本機實測、[hooks][hooks] |

- `/learn` 不是自動記憶。它先產出 `learning_proposal.md` artifact，要使用者明確核准才會寫檔。官方說法是 agent 不保留對話內容，知識只有寫成規則或 skill 才能延續（[learn][learn]）。
- **Knowledge Items 的現況**：
  - 1.x IDE 首發時有「knowledge management」（[changelog][changelog]）。原本的官方頁 `antigravity.google/docs/knowledge` 現在是 **HTTP 404**（[ki-old][ki-old]），2.x 的 llms.txt 索引也沒有 Knowledge 頁（[llms.txt][llms]）。
  - 舊頁鏡像的描述是：從對話自動萃取，每個 item 有 title、summary 和 artifacts，摘要會提供給 agent，在 Agent Manager 檢視（[鏡像][ki-mirror]，第三方／未驗證）。
  - 本機實測：App、CLI、IDE 三個資料目錄的 `knowledge/` 裡都只有 `knowledge.lock`，沒有任何 item。CLI 的 Knowledge Items 沒有任何官方文件。社群回報 Knowledge 常常是空的（[forum][ki-forum]，第三方／未驗證）。
  - 結論：**不能把 Knowledge Items 當成 CLI 可依賴的記憶層**。
- **Artifacts 的實際檔案**（本機實測，只看檔名）：
  - CLI 的 `~/.gemini/antigravity-cli/brain/<id>/`：`plan.md`、`todo.md`／`todos.md`，每個 `.md` 旁邊有 `*.md.metadata.json`。
  - IDE 和 App 的 `brain/<id>/`：`task.md`、`implementation_plan.md`、`walkthrough.md`，加上 `*.md.resolved`、`*.md.resolved.N`（版本）、`*.md.metadata.json`。
  - Hook payload 的 `artifactDirectoryPath` 會指向這個目錄（[hooks][hooks]）。
  - `agy conversations clean` 刪對話時會保留 plan、walkthrough 這類 artifact（[conv][conv]）。
  - CLI 用 `/artifacts` 或 Ctrl+R 開 Artifact Picker 審閱和留言（[cli-artifacts][cli-art]、[artifacts][artifacts]）。
- 跨工具副作用（推論，未驗證）：Gemini CLI 的記憶會寫進 `GEMINI.md`，其中包括全域的 `~/.gemini/GEMINI.md`（[gcli-mem][gcli-mem]）。agy 也讀這個檔，所以 Gemini CLI 存的記憶會成為 agy 的全域 always-on 規則。

---

## 6. MCP

| 範圍 | CLI | IDE | App |
|---|---|---|---|
| 全域 | `~/.gemini/config/mcp_config.json` | `~/.gemini/config/mcp_config.json`（View raw config） | 用 UI（Customizations → Installed → MCP Servers），有「Copy Config File Path」 |
| 工作區 | `<workspace>/.agents/mcp_config.json` | `.agents/mcp_config.json` | — |
| Plugin | `<plugin-root>/mcp_config.json`，server 命名為 `<plugin>_<server>` | — | 同左 |

來源：[mcp][mcp]、[plugins][plugins]。

- 格式：
  ```json
  { "mcpServers": { "<name>": { "command": "...", "args": [], "env": {}, "cwd": "..." } } }
  ```
  遠端 server 改用 `serverUrl`（或 `url`）加 `headers`（[mcp][mcp]）。
- 其他鍵：`authProviderType: "google_credentials"`、`oauth`、`disabled`、`enabledTools`、`disabledTools`、`tools.<name>.eager`／`background`、`timeoutSeconds`。`httpUrl` 和 `sseUrl` 不支援（[mcp][mcp]）。
- CLI v1.1.24 起允許註解和 trailing comma（[changelog][changelog]）。
- 傳輸：支援 stdio 和 Streamable HTTP，**不支援 legacy HTTP+SSE**（[mcp][mcp]）。
- OAuth：OAuth 2.0 + PKCE。token 存在 `~/.gemini/antigravity/mcp_oauth_tokens.json`。CLI 在 `/mcp` 裡選 Authenticate（[mcp][mcp]）。
- Lazy loading（預設）：tool schema 寫到 `<app-data-dir>/mcp/<serverName>/`，透過 `call_mcp_tool` 呼叫（[mcp][mcp]）。本機有 `~/.gemini/antigravity-cli/mcp/<server>/`（本機實測）。
- CLI 指令：`agy mcp add [-t stdio|http] [-e K=V] [-H "K: V"] <name> <commandOrUrl> [args...]`，以及 `remove`、`list`、`enable`、`disable`（本機實測 `--help`、[mcp][mcp]）。
- MCP Store：IDE 在 side panel 的「…」→ MCP Servers。App 用 Add MCP Server 清單。CLI 沒有 store，改用 Marketplace plugin，例如 `agy plugin install google-developer-knowledge`（[mcp][mcp]）。
- 和其他工具的差異：專案的 `.mcp.json`（Claude Code 慣例）**被忽略**（[build-plugins][build-plugins]）。Gemini CLI 的 `~/.gemini/settings.json` `mcpServers` 不讀，要遷移（[gcli-mig][gcli-mig]）。
- 本機觀察：`~/.gemini/antigravity-ide/mcp_config.json` 也存在，但官方文件寫 IDE 用 `~/.gemini/config/mcp_config.json`。IDE 是否還讀舊位置：未驗證。

---

## 7. Session 與被其他 agent 呼叫的介面

### 7.1 儲存

| 項目 | 路徑 | 格式 | 證據 |
|---|---|---|---|
| CLI 對話 | `~/.gemini/antigravity-cli/conversations/<id>.db`（另有少量 `.pb`） | SQLite | 文件說是 SQLite（[conv][conv]），CLI v1.0.4 起「SQLite conversation store」（[changelog][changelog]）；路徑為本機實測 |
| CLI transcript | `~/.gemini/antigravity-cli/brain/<id>/.system_generated/logs/transcript.jsonl`、`transcript_full.jsonl` | JSONL | 本機實測；內建 `run-workflow` skill 提到這兩個檔名；hook payload 有 `transcriptPath`（[hooks][hooks]） |
| 壓縮前備份 | `<app data dir>/conversations_precompact/` | — | [conv][conv] |
| CLI 輸入歷史、摘要 | `~/.gemini/antigravity-cli/history.jsonl`、`conversation_summaries.db` | JSONL、DB | 本機實測，用途未驗證 |
| IDE、App 對話 | `~/.gemini/antigravity-ide/conversations/<id>.pb`、`~/.gemini/antigravity/conversations/<id>.pb` | `.pb`（推測是 protobuf） | 本機實測（只看副檔名） |
| CLI 設定 | `~/.gemini/antigravity-cli/settings.json`（schema：`https://antigravity.google/schemas/v1/settings.json`）、`keybindings.json` | JSON | [settings][settings]、[cli-using][cli-using] |

### 7.2 Resume、fork、compact、export

- `agy -c`／`--continue` 接續這個工作區最近一次對話。`agy -r <id>`／`--conversation <id>`／`--resume <id>` 依 ID 接續。互動模式用 `/resume`、`/fork`、`/rewind`、`/compact`。歷史紀錄以「啟動 agy 的目錄」為範圍（[conv][conv]、本機實測 `--help`）。
- `agy conversations list|clean|compact` 是離線管理工具（[conv][conv]）。
- **沒有官方的匯出功能**（Markdown 或 JSON 都沒有）（[conv][conv]）。
- CLI 能不能 resume App 的對話：文件沒有明說（[conv][conv]）。

### 7.3 Headless（`agy -p`）

- `-p`／`--print`／`--prompt` 執行一次就結束。其他參數：`--output-format text|json|stream-json`、`--input-format stream-json`（每行一則 NDJSON user 訊息，可以多回合）、`--json-schema`、`--print-timeout`、`--mode`、`--model`、`--effort`、`--agent`、`--sandbox`、`--dangerously-skip-permissions`、`--settings`（只套用這次 session、不存檔的設定 JSON）（[headless][headless]、本機實測 `--help`）。
- JSON 輸出欄位：`conversation_id`、`status`、`response`、`error`、`duration_seconds`、`num_turns`、`structured_output`、`usage`。stream-json 的事件有 `init`、`step_update`、`result`（[headless][headless]）。
- 權限：沒有設 `agentMode` 時，`-p` 預設跑 `auto` 模式（v1.5.7 起）。拿不到核准的動作會被「soft-denied」，但 exit code 仍是 0。預先核准寫在 `~/.gemini/antigravity-cli/settings.json` 的 `permissions.allow`，例如 `"command(git)"`（[headless][headless]）。

### 7.4 ACP

- `agy acp` 是 stdio JSON-RPC 的 ACP server，CLI v1.5.0 起提供。它「speaks ACP protocol version 1」，支援 `session/load`、`session/fork`、`session/prompt`、`session/set_model`、`session/set_mode`、`session/set_config_option`（[ide-acp][ide-acp]、[changelog][changelog]）。
- 官方列出的 client：JetBrains、Android Studio、Zed（都從 ACP Registry 安裝）、Xcode，以及 VS Code 的社群擴充「ACP Client」（[ide-acp][ide-acp]）。
- 在 ACP 模式下會跑 `.agents/hooks.json` 和 `~/.gemini/config/hooks.json`。rules、skills、MCP 在 ACP 模式下怎麼載入，文件沒寫（[ide-acp][ide-acp]）。
- `--ide-mcp-port` 會把編輯器的 MCP server 開給 agent 使用（[ide-acp][ide-acp]）。

### 7.5 其他介面

- **MCP server 模式：沒有**。`agy mcp` 只有 add、remove、list、enable、disable，官方文件也只描述 client 端（本機實測 `--help`、[mcp][mcp]）。
- Conversations API：執行中的 language server 透過 Connect HTTP+JSON 提供 `ConversationService`（`CreateConversation`、`ListConversations`、`GetConversation`、`UpdateConversation`、`DeleteConversation`）。位址在環境變數 `ANTIGRAVITY_LS_ADDRESS`，搭配 `ANTIGRAVITY_CSRF_TOKEN` 使用，提供給 agent 執行的 shell 指令（本機實測（內建 skill 文件 `conversations/SKILL.md`））。
- `agy remote-control start|status|stop` 是背景 daemon，`--remote-agent` 讓對話改在雲端 Remote Agents 執行（本機實測 `--help`）。
- Python SDK（`google-antigravity`）是程式化介面，不會讀使用者或工作區的 MCP 檔（[mcp][mcp]、[surface][surface]）。

---

## 8. 與其他三個工具的互通（官方明載）

| 對象 | 官方機制 | 會轉換的內容 | 不轉換、未涵蓋 |
|---|---|---|---|
| Claude Code | [遷移指南][mig-cc]：App 用 `/migrate-agent-settings` 或 Home 按鈕；CLI 用 `agy plugin import claude`（只匯入 enabled 的 user-scope plugin）或 `agy plugin import <dir>` | `~/.claude.json` `mcpServers` 和 `<ws>/.mcp.json` → `mcp_config.json`；`~/.claude/skills/*` 整個複製；`~/.claude/commands/*.md` → skills（`$ARGUMENTS` 會改寫）；`~/.claude/agents/*.md` → `agents/`（工具名稱對應過去）；`~/.claude/CLAUDE.md` → `rules/claude.md` | `settings.json` 裡的 hooks 和 permissions；專案層的 `.claude/{rules,skills,agents,commands}`；memory。超過 24 KB 的 `CLAUDE.md` 只回報、不截斷 |
| Codex CLI | [遷移指南][mig-codex]：同一個 skill，或用自然語言要求匯入 | `~/.codex/config.toml` `[mcp_servers.*]` → `mcp_config.json`；`~/.codex/skills/*` 整個複製；`~/.codex/prompts/*.md` → skills；`~/.codex/AGENTS.md` → `rules/codex.md` | 工作區的 `AGENTS.md` 不用遷移，「natively discovers and loads」。Codex 的 hooks、plugins、`.agents/skills` 沒有涵蓋 |
| Copilot CLI | **沒有任何官方文件**。內建 migrate skill 的來源表只有 Claude Code、Codex、Cursor、Gemini CLI（本機實測（內建 skill 文件）） | — | `.github/copilot-instructions.md`、Copilot 的 skills、MCP 都不讀也不匯入 |
| Gemini CLI | [gcli-migration][gcli-mig]：第一次啟動時的 checklist，加上 `agy plugin import gemini` | extensions → plugins；commands（`*.toml`）→ skills；`mcpServers` → `mcp_config.json`；`GEMINI.md` 直接讀 | 部分主題和視覺功能（「Partial parity」） |

共通特性（[mig-cc][mig-cc]、[mig-codex][mig-codex]）：
- 遷移是**一次性複製**，不是同步，也不用 symlink。
- 全部寫進同一個 plugin `~/.gemini/config/plugins/<name>/`（預設名稱 `migrated-settings`）。
- 「Reversible and non-destructive」：不修改 `~/.claude/`、`~/.codex/`，要撤回就停用或移除 plugin。
- 名稱衝突時加上 `claude-` 或 `codex-` 前綴。
- 含 `${VAR}` 的 MCP 設定會讓 plugin 預設停用，等使用者填值。
- 內建 migrate skill 的檔案也在 CLI 的 builtin 目錄裡（本機實測）。但官方文件只說 App 可以用 `/migrate-agent-settings`（[gcli-mig][gcli-mig]），CLI 能不能叫用未驗證。

---

## 9. 相容性速查表

| 項目 | agy CLI | Antigravity IDE（與 CLI 不同時才填） |
|---|---|---|
| reads `AGENTS.md` | **是**。工作區的 `AGENTS.md` 和 `.agents/AGENTS.md`，往上到 repo root；全域 `~/.gemini/AGENTS.md`、`~/.gemini/config/AGENTS.md`；always_on，和 GEMINI.md 累加（[rules][rules]） | 是，但全域清單沒有 `~/.gemini/config/AGENTS.md`（[rules][rules]） |
| reads `CLAUDE.md` | **否**。只能透過 `/migrate-agent-settings` 一次性轉成 `rules/claude.md`（[mig-cc][mig-cc]、[rules][rules]） | 同左 |
| reads `GEMINI.md` | **是**，位置同 AGENTS.md（[rules][rules]） | 是，全域只有 `~/.gemini/GEMINI.md`（[rules][rules]） |
| reads `.github/copilot-instructions.md` | **否**，任何官方文件都沒提到（[rules][rules]、[disc][disc]） | 同左 |
| project skills dirs read | `.agents/skills/`（舊的 `.agent/skills/`、`_agents/`、`_agent/` 也讀），往上到 repo root，另加 `.agents/skills.json` 的 entries。**不讀 `.gemini/skills/`**（[skills][skills]、[disc][disc]、[gcli-mig][gcli-mig]） | `.agents/skills/`（[skills][skills]） |
| user skills dirs read | `~/.gemini/antigravity-cli/skills/`、`~/.gemini/skills/`（這兩個最優先）、`~/.gemini/config/skills/`、`~/.agents/skills/`、`~/.gemini/config/plugins/*/skills/`（[skills][skills]、[disc][disc]） | `~/.gemini/config/skills/`、舊的 `~/.gemini/antigravity/skills/`（[skills][skills]） |
| MCP config file + format | `~/.gemini/config/mcp_config.json`、`.agents/mcp_config.json`、plugin 的 `mcp_config.json`。JSON `{"mcpServers":{name:{command,args,env,cwd \| serverUrl/url,headers,…}}}`，不支援 SSE（[mcp][mcp]） | 相同路徑，用 UI 的 View raw config 編輯（[mcp][mcp]） |
| can run as MCP server | **否**（`agy mcp --help` 本機實測；[mcp][mcp] 只講 client） | 否（文件沒有） |
| supports ACP | **是**。`agy acp`，ACP protocol v1，CLI v1.5.0 起（[ide-acp][ide-acp]、[changelog][changelog]） | IDE 本身不是 ACP server。JetBrains、Zed、Xcode 的整合透過 `agy acp`（[ide-acp][ide-acp]） |
| headless command | `agy -p "<prompt>" [--output-format json\|stream-json] [--json-schema …] [-c \| --conversation <id>]`（[headless][headless]） | 無 |
| session transcript path + format | `~/.gemini/antigravity-cli/conversations/<id>.db`（SQLite，[conv][conv]）；`~/.gemini/antigravity-cli/brain/<id>/.system_generated/logs/transcript.jsonl`（JSONL，本機實測） | `~/.gemini/antigravity-ide/conversations/<id>.pb`（本機實測，格式未公開） |
| hooks config path | `~/.gemini/config/hooks.json`、`.agents/hooks.json`、plugin 根目錄的 `hooks.json`。不讀 `antigravity-cli/settings.json` 裡的 hooks（[hooks][hooks]） | 相同（[hooks][hooks]） |
| plugin/marketplace format | `plugin.json` 或 `.antigravity-plugin/plugin.json`，加 `skills/`、`agents/`、`rules/`、`hooks.json`、`mcp_config.json`；catalog `antigravity-plugins-official`／`-partners`，用 `name@catalog` 安裝；可匯入 Claude、Gemini 的 plugin；部分相容 Agent Plugins `$schema`（[plugins][plugins]、[build-plugins][build-plugins]） | 用 UI 管理，plugin 位置相同（[plugins][plugins]） |
| persistent memory path + format | 沒有自動記憶。`/learn` 經核准後寫入規則或 skill 的 Markdown，例如 `.agents/rules/<name>.md`、`~/.gemini/config/rules/<name>.md`、`*/skills/<name>/SKILL.md`（[learn][learn]） | 另有 Knowledge Items，位於 `~/.gemini/antigravity-ide/`，格式沒有文件，官方頁已 404（[settings][settings]、[ki-old][ki-old]） |

---

## 10. 未確認／待查

1. **`AGENTS.md` 從哪一版開始支援**：官方 changelog 沒有條目。第三方說法有 1.20.3、2.2.1、1.21.6 三種。CLI 的起始版本也未知。
2. **Knowledge Items 在 2.x 的狀態**：只剩 IDE 設定頁還提到。App 和 CLI 是否還會產生、檔案格式、能不能手動編輯，都未驗證。本機三個目錄都是空的。
3. `conversations/<id>.db` 的 schema、`.pb` 的格式、`transcript.jsonl` 的欄位定義都沒有官方文件。CLI 能否 resume App 的對話未確認。
4. `~/.gemini/antigravity-backup/` 的來源，以及 IDE 是否還讀 `~/.gemini/antigravity-ide/mcp_config.json` 這個舊位置。
5. CLI 能否叫用 `/migrate-agent-settings`：檔案在 CLI 的 builtin 目錄裡，但文件只寫 App。本次沒有實際執行。
6. CLI 是否讀舊的 `.agents/workflows/`。
7. ACP 模式下 rules、skills、MCP 怎麼載入，client 能不能傳入自己的 MCP server。
8. `agy plugin install <plugin>@<marketplace>` 能不能直接用 Claude Code 的 marketplace（`.claude-plugin/marketplace.json`），以及 `agy plugin link` 的語意。
9. agy 是否閉源：官方沒有說明，也找不到原始碼 repo。
10. 版本落差：本機是 1.5.21，文件最新是 1.5.30。v1.5.22 之後的功能（例如 hook 的 `rootConversationId`）本機沒有驗證。`agy changelog` 這次沒跑，因為授權範圍只到 `--help`。
    - **已解決（彙整階段，2026-12-14）**：`agy changelog` 已執行。本機的 `agy` 在測試過程中自動更新到 1.5.30，舊執行檔留在 `%LOCALAPPDATA%/agy/bin/`。本檔內「本機 1.5.21」的說法是更新之前的狀態。見 [09-local-verification.md](09-local-verification.md) §1。
11. 沒有實際執行 headless 或 ACP。§7 的行為全部來自文件。
    - **部分解決（彙整階段）**：headless 已實際執行。`agy -p` 在輸出導向檔案與 pipe 兩種情況都有輸出；headless 模式會執行 slash command（例如 `agy -p "/skills"`）。ACP 仍然沒有執行。見 09 §2.3、§5.1。

---

## 11. 來源

官方文件（antigravity.google）
- [llms.txt][llms]：https://antigravity.google/llms.txt
- [Choose your Antigravity][ov]：https://antigravity.google/docs/overview/
- [Choosing a surface][surface]：https://antigravity.google/docs/learn/choosing-a-surface/
- [Customization discovery][disc]：https://antigravity.google/docs/customization-discovery/
- [Rules][rules]：https://antigravity.google/docs/rules/
- [Agent skills][skills]：https://antigravity.google/docs/skills/
- [MCP][mcp]：https://antigravity.google/docs/mcp/
- [Plugins][plugins]：https://antigravity.google/docs/plugins/
- [Build plugins][build-plugins]：https://antigravity.google/docs/build-plugins/
- [Hooks][hooks]：https://antigravity.google/docs/hooks/
- [Custom subagents][subagents]：https://antigravity.google/docs/subagents/
- [Slash commands][slash]：https://antigravity.google/docs/slash-commands/
- [/learn][learn]：https://antigravity.google/docs/commands/learn/
- [Workflows (IDE)][wf]：https://antigravity.google/docs/ide/workflows/
- [Workflows → skills][wf2sk]：https://antigravity.google/docs/migration/workflows-to-skills/
- [Artifacts][artifacts]：https://antigravity.google/docs/artifacts/
- [CLI artifacts][cli-art]：https://antigravity.google/docs/cli/artifacts/
- [CLI headless][headless]：https://antigravity.google/docs/cli/headless/
- [CLI ACP][cli-acp]：https://antigravity.google/docs/cli/acp/
- [ACP (IDE extensions)][ide-acp]：https://antigravity.google/docs/ide/extensions/acp/
- [CLI conversations][conv]：https://antigravity.google/docs/cli/conversations/
- [CLI using][cli-using]：https://antigravity.google/docs/cli/using/
- [Settings][settings]：https://antigravity.google/docs/settings/
- [FAQ][faq]：https://antigravity.google/docs/faq/
- [Gemini CLI migration][gcli-mig]：https://antigravity.google/docs/cli/gcli-migration/
- [Migrate from Claude Code][mig-cc]：https://antigravity.google/docs/migration/claude-code/
- [Migrate from Codex][mig-codex]：https://antigravity.google/docs/migration/codex/
- [Changelog（release notes）][changelog]：https://antigravity.google/docs/changelog/（同 https://antigravity.google/changelog）
- [舊 Knowledge 頁（現 404）][ki-old]：https://antigravity.google/docs/knowledge

Google 官方部落格
- [An important update: Transitioning Gemini CLI to Antigravity CLI（2026-05-19）][blog]

Gemini CLI repo（原始碼 repo 文件）
- [README][gcli-readme]、[docs/cli/skills.md][gcli-skills]、[docs/cli/gemini-md.md][gcli-ctx]、[docs/tools/memory.md][gcli-mem]

規格
- [Agent Plugins][ap]：https://agent-plugins.org/

第三方（僅供線索，未驗證）
- [gradually.ai Antigravity changelog 彙整][3p-cl]
- [antigravity-doc.pages.dev Knowledge 鏡像][ki-mirror]
- [Google AI Developers Forum：Knowledge 討論串][ki-forum]

本機實測（2026-12-14，`agy` 1.5.21）
- `agy --help`；`agy {acp,agent,conversations,mcp,plugin,install,remote-control,changelog,models} --help`；`agy plugin validate --help`；`agy mcp add --help`；`agy conversations {list,compact,clean} --help`；`agy remote-control start --help`
- 列出 `~/.gemini/{antigravity,antigravity-cli,antigravity-ide,antigravity-backup,config,skills}/`、`~/.agents/skills/` 的目錄與檔名，以及 `brain/` 的 artifact、transcript 檔名統計
- 讀取 agy 隨附的內建 skill 文件：`~/.gemini/antigravity-cli/builtin/skills/{migrate-agent-settings/SKILL.md, conversations/SKILL.md, agy-customizations/docs/{rules,json_configs,plugins}.md}`，另外用 grep 查 `run-workflow/SKILL.md`

[llms]: https://antigravity.google/llms.txt
[ov]: https://antigravity.google/docs/overview/
[surface]: https://antigravity.google/docs/learn/choosing-a-surface/
[disc]: https://antigravity.google/docs/customization-discovery/
[rules]: https://antigravity.google/docs/rules/
[skills]: https://antigravity.google/docs/skills/
[mcp]: https://antigravity.google/docs/mcp/
[plugins]: https://antigravity.google/docs/plugins/
[build-plugins]: https://antigravity.google/docs/build-plugins/
[hooks]: https://antigravity.google/docs/hooks/
[subagents]: https://antigravity.google/docs/subagents/
[slash]: https://antigravity.google/docs/slash-commands/
[learn]: https://antigravity.google/docs/commands/learn/
[wf]: https://antigravity.google/docs/ide/workflows/
[wf2sk]: https://antigravity.google/docs/migration/workflows-to-skills/
[artifacts]: https://antigravity.google/docs/artifacts/
[cli-art]: https://antigravity.google/docs/cli/artifacts/
[headless]: https://antigravity.google/docs/cli/headless/
[cli-acp]: https://antigravity.google/docs/cli/acp/
[ide-acp]: https://antigravity.google/docs/ide/extensions/acp/
[conv]: https://antigravity.google/docs/cli/conversations/
[cli-using]: https://antigravity.google/docs/cli/using/
[settings]: https://antigravity.google/docs/settings/
[faq]: https://antigravity.google/docs/faq/
[gcli-mig]: https://antigravity.google/docs/cli/gcli-migration/
[mig-cc]: https://antigravity.google/docs/migration/claude-code/
[mig-codex]: https://antigravity.google/docs/migration/codex/
[changelog]: https://antigravity.google/docs/changelog/
[ki-old]: https://antigravity.google/docs/knowledge
[blog]: https://developers.googleblog.com/en/an-important-update-transitioning-gemini-cli-to-antigravity-cli/
[gcli-readme]: https://github.com/google-gemini/gemini-cli/blob/main/README.md
[gcli-skills]: https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/skills.md
[gcli-ctx]: https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/gemini-md.md
[gcli-mem]: https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/memory.md
[ap]: https://agent-plugins.org/
[3p-cl]: https://www.gradually.ai/en/changelogs/antigravity/
[ki-mirror]: https://antigravity-doc.pages.dev/en/artifacts/knowledge
[ki-forum]: https://discuss.ai.google.dev/t/knowledge-how-to-make-it-works/115505
