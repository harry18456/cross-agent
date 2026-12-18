# OpenAI Codex CLI：知識與 context 的原生機制

- 研究日期：2026-12-14
- 適用版本：`codex-cli 0.177.4`（本機實測 `codex --version`；也是 2026-12-12 發布的最新 stable，見 [release rust-v0.177.4](https://github.com/openai/codex/releases/tag/rust-v0.177.4)）
- 文件位置變更：`https://developers.openai.com/codex/llms.txt` 會 308 轉址到 `https://learn.chatgpt.com/docs/llms.txt`。本文的官方文件連結都指向 `learn.chatgpt.com/docs/...`，每頁加 `.md` 可取得 Markdown 版。
- 標記：沒有標記的連結是官方文件。其他證據會註明「原始碼」（`openai/codex` main branch）、「release notes」、「本機實測」或「第三方／未驗證」。

---

## 1. 摘要

- **指令檔只認 `AGENTS.md` 系列。** 讀取順序：全域 `~/.codex/AGENTS.override.md` 或 `AGENTS.md`，再從專案根目錄一路到 cwd，每層選一個檔。預設**不讀** `CLAUDE.md`／`GEMINI.md`，因為 `project_doc_fallback_filenames` 預設是 `[]`。fallback 只接受「檔名」，原始碼會略過含 `/` 的項目，所以 `.github/copilot-instructions.md` 無法透過這個設定讀入（[文件](https://learn.chatgpt.com/docs/agent-configuration/agents-md)、[原始碼](https://github.com/openai/codex/blob/main/codex-rs/core/src/agents_md.rs)）。
- **Skills 採 open Agent Skills 標準。** 標準位置是 `.agents/skills`（從 cwd 往上到 repo root）和 `~/.agents/skills`。`~/.codex/skills` 已列為 deprecated，但仍會讀。Codex **不讀** `.claude/skills`，只能用 `/import` 複製過來（[文件](https://learn.chatgpt.com/docs/build-skills)、[原始碼](https://github.com/openai/codex/blob/main/codex-rs/ext/skills/src/host_roots.rs)）。
- **官方有從 Claude Code（與 Cursor）一次性遷移的功能。** CLI 的 `/import` 和 app-server 的 `externalAgentConfig/*` 可以轉入以下項目：`CLAUDE.md` 轉成 `AGENTS.md`、`settings.json` 轉成 `config.toml`、skills、plugins、MCP、hooks、slash commands（轉成 skills）、subagents、Claude Code 專案記憶，以及最多 50 個 30 天內的對話（[文件](https://learn.chatgpt.com/docs/import)）。這是複製加轉換，不會持續同步。只有桌面 app 有 auto-sync。
- **Plugin 格式對 Claude 生態相容。** 除了自家的 `.codex-plugin/plugin.json`，Codex 也辨識 Agent Plugins 1.0 的根目錄 `plugin.json`、`.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json` 和 `.cursor-plugin/*`。plugin hook 執行時會設定 `CLAUDE_PLUGIN_ROOT`（[文件](https://developers.openai.com/plugins/build/plugins)、[原始碼](https://github.com/openai/codex/blob/main/codex-rs/core-plugins/src/marketplace.rs)）。
- **`codex mcp-server` 已移除。** Codex 不能再當 MCP server。讓其他程式驅動 Codex 的介面剩下 `codex exec`（JSONL 事件流）、Codex SDK 和 `codex app-server`（自有 JSON-RPC，不是 MCP）。Codex 沒有原生 ACP，要透過社群的 `agentclientprotocol/codex-acp` adapter（[文件](https://learn.chatgpt.com/docs/mcp-server)）。
- **Memories 預設關閉。** 記憶由背景 pipeline 從過往 rollout 萃取，產出 Markdown 檔（`memory_summary.md` 等），並搭配 SQLite 狀態庫，存在 `~/.codex/memories/` 或 `memories_v2/`。官方定位是「generated state」，不建議手改。要讓規則一定生效，請寫進 `AGENTS.md`（[文件](https://learn.chatgpt.com/docs/customization/memories)）。

---

## 2. 指令檔（instructions / rules）

### 2.1 `AGENTS.md` 探索與合併

| 層級 | 位置 | 規則 | 來源 |
|---|---|---|---|
| 全域 | `$CODEX_HOME/AGENTS.override.md`，否則 `$CODEX_HOME/AGENTS.md`（預設 `~/.codex`） | 只取第一個非空檔 | [agents-md](https://learn.chatgpt.com/docs/agent-configuration/agents-md) |
| 專案 | 從 project root（預設以 `.git` 判定，可用 `project_root_markers` 改）走到 cwd，每層依序找 `AGENTS.override.md` → `AGENTS.md` → `project_doc_fallback_filenames` | 每個目錄最多一個檔；找不到 root 時只看 cwd；不會往 root 以上走 | [agents-md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)、[config-advanced#project-root-detection](https://learn.chatgpt.com/docs/config-file/config-advanced) |
| 合併 | 由 root 往下串接，越接近 cwd 的檔越晚出現，因此優先 | 原始碼中，全域與專案之間的分隔字串是 `\n\n--- project-doc ---\n\n` | [agents-md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)、[原始碼 agents_md.rs](https://github.com/openai/codex/blob/main/codex-rs/core/src/agents_md.rs) |
| 上限 | `project_doc_max_bytes`，預設 32768（32 KiB），超過的部分截斷 | 設成 `0` 等於停用專案指令 | [config-reference](https://learn.chatgpt.com/docs/config-file/config-reference)、[原始碼 defaults.toml](https://github.com/openai/codex/blob/main/codex-rs/config/defaults.toml) |
| 信任 | 原始碼中，專案被標為 untrusted 時不載入專案 `AGENTS.md` | 文件只寫到 untrusted 會略過 `.codex/` 層 | [原始碼 agents_md.rs](https://github.com/openai/codex/blob/main/codex-rs/core/src/agents_md.rs) |

- 指令鏈在每次執行（或每個 TUI session 開始）時重建，沒有快取（[agents-md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)）。
- `/init` 會在 cwd 產生 `AGENTS.md` scaffold（[slash commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli)）。
- **引用語法（彙整階段補充，2026-12-14）**：官方的 [agents-md](https://learn.chatgpt.com/docs/agent-configuration/agents-md) 頁面沒有記載任何 import 或 include 語法。本機實測（0.177.4）：`AGENTS.md` 內的 `@path` 與 `@[label](path)` 兩種寫法都以原文出現在送給模型的輸入中，被引用的檔案內容沒有被內嵌。全域的 `~/.codex/AGENTS.md` 也一樣。見 [09-local-verification.md](09-local-verification.md) §3、§5.2。

### 2.2 讀其他工具的指令檔嗎？

| 檔案 | 預設 | 能否透過 fallback 讀入 | 證據 |
|---|---|---|---|
| `CLAUDE.md` | 否 | 可以：`project_doc_fallback_filenames = ["CLAUDE.md"]`。只作用在專案鏈，全域層只看 `AGENTS(.override).md`。同一目錄若已有 `AGENTS.md`，fallback 不會被讀（每目錄一檔） | [原始碼 defaults.toml](https://github.com/openai/codex/blob/main/codex-rs/config/defaults.toml) `project_doc_fallback_filenames = []`；[agents-md](https://learn.chatgpt.com/docs/agent-configuration/agents-md) |
| `GEMINI.md` | 否 | 可以，作法同上 | 同上 |
| `.github/copilot-instructions.md` | 否 | **不行**：fallback 項目只要含 `/`（Windows 上含 `\` 或 `:`）就會被略過，並記錄 warning `ignoring project_doc_fallback_filenames entry that is not a filename` | [原始碼 agents_md.rs `candidate_filenames`](https://github.com/openai/codex/blob/main/codex-rs/core/src/agents_md.rs) |

- 一次性轉換：`/import` 會把 `CLAUDE.md` 匯入成 `AGENTS.md`。目標 `AGENTS.md` 已存在且非空時，會跳過（[app-server externalAgentConfig](https://learn.chatgpt.com/docs/app-server)）。

### 2.3 其他與指令相關的 `config.toml` 鍵

| 鍵 | 作用 | 來源 |
|---|---|---|
| `developer_instructions` | 額外注入的 developer instructions | [config-reference](https://learn.chatgpt.com/docs/config-file/config-reference) |
| `model_instructions_file` | 取代內建 instructions（文件原文：「instead of `AGENTS.md`」） | 同上 |
| `instructions` | 保留未用 | 同上 |
| `compact_prompt`, `experimental_compact_prompt_file` | 自訂 compaction prompt | 同上 |
| `project_root_markers` | 決定 project root | [config-advanced](https://learn.chatgpt.com/docs/config-file/config-advanced) |

另外有 execpolicy 的 `.rules` 檔（user／project），用來控制哪些指令可以在 sandbox 外執行，屬於權限控制，不是知識。`codex exec --ignore-rules` 可以跳過它們（本機實測 `codex exec --help`；[rules](https://learn.chatgpt.com/docs/agent-configuration/rules)）。

### 2.4 `config.toml` 位置與優先序（高到低）

| 順位 | 來源 | 備註 |
|---|---|---|
| 1 | CLI flags、`-c/--config`（`-c` 在 0.177.4 help 中標為 Deprecated） | 本機實測 `codex --help` |
| 2 | 專案 `.codex/config.toml`（root 到 cwd，越近越優先；**僅 trusted project**） | 會忽略 `model_provider(s)`、`profile(s)`、`notify`、`otel`、`openai_base_url` 等鍵 |
| 3 | Profile：`--profile <name>` 疊加 `$CODEX_HOME/<name>.config.toml` | **0.134.0 起不再讀 `[profiles.<name>]` table** |
| 4 | User：`~/.codex/config.toml` | |
| 5 | Cloud-managed `config.toml` defaults | |
| 6 | System：`/etc/codex/config.toml`（Unix） | |
| 7 | 內建 defaults | |
| 約束 | `requirements.toml`（`/etc/codex/requirements.toml`；Windows 為 `%ProgramData%\OpenAI\Codex\requirements.toml`）、`managed_config.toml`（Unix 為 `/etc/codex/managed_config.toml`，Windows 為 `~/.codex/managed_config.toml`）、MDM | [managed-configuration](https://learn.chatgpt.com/docs/enterprise/managed-configuration) |

來源：[config-basic#configuration-precedence](https://learn.chatgpt.com/docs/config-file/config-basic)、[config-advanced#profiles](https://learn.chatgpt.com/docs/config-file/config-advanced)、[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference)。設定 schema 在 `https://developers.openai.com/codex/config-schema.json`（[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference)）。

---

## 3. Skills

### 3.1 格式

- 一個 skill 是一個目錄，必備 `SKILL.md`。YAML frontmatter 必填 `name` 與 `description`。可選子目錄 `scripts/`、`references/`、`assets/`。文件寫明以 [open agent skills standard](https://agentskills.io) 為基礎（[build-skills](https://learn.chatgpt.com/docs/build-skills)）。
- Codex 專屬擴充：`agents/openai.yaml`。內容包括 UI 用的 `interface.*`、`policy.allow_implicit_invocation`（預設 `true`），以及 `dependencies.tools`（例如宣告所需的 MCP server）（[build-skills](https://learn.chatgpt.com/docs/build-skills)）。其他工具會忽略這個檔，不影響可攜性。
- Progressive disclosure：模型一開始只看到 name、description 和路徑，預設預算是 context window 的 2%（未知時為 8,000 字元），可用 `skills.max_context_tokens` 調整，上限 10,000（[build-skills](https://learn.chatgpt.com/docs/build-skills)）。

### 3.2 讀取位置

| Scope | 位置 | 證據 |
|---|---|---|
| REPO | `$CWD/.agents/skills`，以及 cwd 到 repo root 之間每一層的 `.agents/skills` | [build-skills](https://learn.chatgpt.com/docs/build-skills)；[原始碼 host_roots.rs](https://github.com/openai/codex/blob/main/codex-rs/ext/skills/src/host_roots.rs) |
| REPO | 專案 config layer 的 `.codex/skills`，也就是 `<project>/.codex/skills`，需 trusted。文件表格**沒有列出**，只見於原始碼 | [原始碼 host_roots.rs](https://github.com/openai/codex/blob/main/codex-rs/ext/skills/src/host_roots.rs)（`ConfigLayerSource::Project` → `config_folder.join("skills")`） |
| USER | `$HOME/.agents/skills` | [build-skills](https://learn.chatgpt.com/docs/build-skills) |
| USER | `$CODEX_HOME/skills`（`~/.codex/skills`），原始碼註解為 deprecated、為相容保留 | [原始碼 host_roots.rs](https://github.com/openai/codex/blob/main/codex-rs/ext/skills/src/host_roots.rs) |
| SYSTEM | 隨 Codex 內建（`skill-creator`、`skill-installer` 等）。本機觀察實際快取在 `~/.codex/skills/.system/` | [build-skills](https://learn.chatgpt.com/docs/build-skills)；本機實測 |
| ADMIN | `/etc/codex/skills` | [build-skills](https://learn.chatgpt.com/docs/build-skills) |
| Plugin | plugin 內的 `skills/` | [plugins build](https://developers.openai.com/plugins/build/plugins) |

- 支援 symlink 的 skill 目錄（[build-skills](https://learn.chatgpt.com/docs/build-skills)）。所以可以讓 `~/.agents/skills` 和其他工具的 skills 目錄互相 symlink。
  - 彙整階段補充（本機實測，0.177.4）：專案的 `.agents/skills/<name>` 是 Windows 的目錄 junction 時，Codex 也會列出它。目標在專案內或專案外都可以。整個 `.agents/skills` 是 junction 時也會列出，清單顯示的是 junction 的目標路徑。frontmatter 含 Claude Code 擴充欄位的 skill、`name` 和資料夾名稱不同的 skill，也都照常列出。見 [09-local-verification.md](09-local-verification.md) §4。
  - 設定參考中沒有「新增 skills 目錄」的鍵。`skills.*` 只有 `bundled.enabled`、`include_instructions`、`max_context_tokens`、`config`（[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference)，2026-12-14 重新抓取）。
- **不讀 `.claude/skills` 或 `~/.claude/skills`**：文件表格沒有列，原始碼的 root 解析也沒有。唯一路徑是 `/import`，會把 `~/.claude/skills` 複製到 `~/.agents/skills`，而且不覆蓋已存在的目錄（[app-server externalAgentConfig 範例](https://learn.chatgpt.com/docs/app-server)；[原始碼 detect](https://github.com/openai/codex/blob/main/codex-rs/external-agent-migration/src/detect/mod.rs)）。
- 同名 skill 不合併，兩個都會出現（[build-skills](https://learn.chatgpt.com/docs/build-skills)）。

### 3.3 呼叫與開關

- 顯式呼叫：`$skill-name`，或從 `/skills` 選取。隱式呼叫：依 `description` 自動匹配（[build-skills](https://learn.chatgpt.com/docs/build-skills)）。
- 停用：`[[skills.config]]` 搭配 `path = ".../SKILL.md"` 或 `name = "..."`，再加 `enabled = false`。關閉內建 skills 用 `[skills.bundled] enabled = false`。`skills.include_instructions` 控制是否注入 skills 說明區塊（[build-skills](https://learn.chatgpt.com/docs/build-skills)、[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference)）。

---

## 4. 自訂 agent、指令、hooks、plugins

### 4.1 Custom prompts（`~/.codex/prompts`）

- 文件標示 **Deprecated**，改用 skills（[custom-prompts](https://learn.chatgpt.com/docs/custom-prompts)）。舊格式是 `~/.codex/prompts/*.md`，用 `/prompts:<name>` 呼叫，支援 `$1..$9`、`$ARGUMENTS` 與具名參數。
- 原始碼層面**已移除**：PR [#16115「Remove remaining custom prompt support」](https://github.com/openai/codex/pull/16115) 在 2026-03-28 合併，移除 discovery、listing 和 TUI 流程（原始碼／PR）。0.177.4 的 slash command 清單裡沒有 `/prompts:`（[slash commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli)）。
- 替代方案：`/presets` 可以把常用的 prompt 或 slash command 存到編號槽（[slash commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli)）。Claude Code 的 `.claude/commands/` 經 `/import` 會轉成 skills（[import](https://learn.chatgpt.com/docs/import)）。

### 4.2 Slash commands（與 context 相關者）

`/init`、`/compact`、`/recap`、`/export`（輸出 Markdown）、`/fork`、`/resume`、`/new`、`/clear`、`/memories`、`/skills`、`/import`、`/hooks`、`/plugins`、`/mcp`、`/agents`、`/subagents`、`/goal`、`/plan`、`/side`（`/btw`）、`/status`、`/debug-config`。完整清單見 [slash commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli)。使用者無法自訂 slash command，custom prompts 已移除。

### 4.3 Subagents／自訂 agent

- 內建 agent：`default`、`worker`、`explorer`。多代理工具有 `spawn_agent`、`send_input`、`resume_agent`、`wait_agent`、`close_agent`，由 `features.multi_agent` 控制（stable，預設開）（[subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)、[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference)）。
- 自訂 agent 是**一個 TOML 檔定義一個 agent**：個人放 `~/.codex/agents/*.toml`，專案放 `.codex/agents/*.toml`。必填 `name`、`description`、`developer_instructions`，可選 `model`、`model_reasoning_effort` 等。MCP、sandbox、approval 一律繼承 parent，agent 檔不能覆寫（[subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)）。
- 這個格式和 Claude Code 的 `.claude/agents/*.md`（Markdown 加 frontmatter）**不同**。`/import` 會把 `.claude/agents` 轉到 `.codex/agents` 或 `~/.codex/agents`（[原始碼 detect](https://github.com/openai/codex/blob/main/codex-rs/external-agent-migration/src/detect/mod.rs)）。
- 全域設定在 `[agents]`：`enabled`、`max_concurrent_threads_per_session`、`default_subagent_model`、`default_subagent_reasoning_effort`、`interrupt_message`，另有 `agents.<name>.config_file`（[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference)）。

### 4.4 Hooks

| 項目 | 內容 | 來源 |
|---|---|---|
| 位置 | System：`/etc/codex/hooks.json`，Windows 為 `%ProgramData%\OpenAI\Codex\hooks.json`。User：`$CODEX_HOME/hooks.json`。Trusted project：`.codex/hooks.json`（root 到 cwd）。同層可在 `config.toml` 用 inline `[hooks]`。另有 `requirements.toml` 的 managed hooks，以及 plugin 的 `hooks/hooks.json` | [hooks](https://learn.chatgpt.com/docs/hooks) |
| 事件 | `SessionStart`、`SessionEnd`、`UserPromptSubmit`、`PreToolUse`、`PermissionRequest`、`PostToolUse`、`PreCompact`、`PostCompact`、`SubagentStart`、`SubagentStop`、`Stop`、`Interrupt`、`PreModelRequest`、`PostModelRequest` | [hooks](https://learn.chatgpt.com/docs/hooks) |
| 格式 | `{"hooks": {"<Event>": [{"matcher": "...", "hooks": [{"type": "command", "command": "...", "timeout": 600}]}]}}`。handler 支援 `command` 與 `mcp_tool`；`prompt` 與 `agent` 會被解析但跳過。另有 `async`、`statusMessage`、`additionalContextLimit`、`commandWindows` | [hooks](https://learn.chatgpt.com/docs/hooks) |
| stdin 欄位 | `session_id`、`transcript_path`、`cwd`、`hook_event_name`、`model`、`turn_id`；`permission_mode` 的值是 `default`、`acceptEdits`、`plan`、`dontAsk`、`bypassPermissions` | [hooks](https://learn.chatgpt.com/docs/hooks) |
| 信任 | 非 managed 的 hook 要先在 `/hooks` review 並 trust，trust 以 hash 記錄。`--dangerously-bypass-hook-trust` 可略過 | [hooks](https://learn.chatgpt.com/docs/hooks)；本機實測 `codex --help` |
| 開關 | `[features] hooks = false`（舊鍵 `codex_hooks` 仍可用） | [hooks](https://learn.chatgpt.com/docs/hooks) |
| 與 Claude Code 的關係 | 文件沒有聲稱「相容 Claude Code hooks」。可查證的事實如下：(1) 事件名稱、三層結構（event → matcher group → handlers）、`matcher: "Bash"`、stdin 欄位名稱、`permission_mode` 的值，都和 Claude Code 的命名一致；(2) plugin hook 會設定 `CLAUDE_PLUGIN_ROOT`、`CLAUDE_PLUGIN_DATA`，文件原文寫「for compatibility with existing plugin hooks」；(3) `/import` 會把 Claude hooks 轉到 `.codex/hooks.json` 或 `~/.codex/hooks.json`，並提醒「Hooks whose behavior may differ after import」 | [hooks](https://learn.chatgpt.com/docs/hooks)、[import](https://learn.chatgpt.com/docs/import)、[原始碼 detect](https://github.com/openai/codex/blob/main/codex-rs/external-agent-migration/src/detect/mod.rs) |

### 4.5 Plugins 與 marketplaces

| 項目 | 內容 | 來源 |
|---|---|---|
| Plugin 內容 | skills、MCP servers（`mcp.json`／`.mcp.json`）、apps（connectors）、hooks、presentation assets | [plugins build](https://developers.openai.com/plugins/build/plugins) |
| Manifest（偏好順序） | 1. 根目錄 `plugin.json`，須帶 `$schema: https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`，屬 **Agent Plugins 1.0** 開放規格；OpenAI 專屬設定放 `extensions.com.openai`。2. `.codex-plugin/plugin.json`。3. `.claude-plugin/plugin.json`。4. `.cursor-plugin/plugin.json` | [plugins build](https://developers.openai.com/plugins/build/plugins)；[原始碼 plugin_namespace.rs](https://github.com/openai/codex/blob/main/codex-rs/utils/plugins/src/plugin_namespace.rs)、[原始碼 protocol.rs `DISCOVERABLE_PLUGIN_MANIFEST_PATHS`](https://github.com/openai/codex/blob/main/codex-rs/exec-server-protocol/src/protocol.rs)；規格見 [agentplugins/agent-plugins-spec](https://github.com/agentplugins/agent-plugins-spec)（1.0.0 已發布，1.1.0 草案加入 portable hooks） |
| Marketplace 檔 | `$REPO_ROOT/.agents/plugins/marketplace.json`、`~/.agents/plugins/marketplace.json`；另外也認 `.agents/plugins/api_marketplace.json`、`.claude-plugin/marketplace.json`、`.cursor-plugin/marketplace.json` | [plugins build](https://developers.openai.com/plugins/build/plugins)（文件寫「legacy-compatible marketplace at `.claude-plugin/marketplace.json`」）；[原始碼 marketplace.rs](https://github.com/openai/codex/blob/main/codex-rs/core-plugins/src/marketplace.rs) |
| Marketplace 格式 | `{ "name", "interface": {"displayName"}, "plugins": [{ "name", "source": {"source": "local"\|"url"\|"git-subdir"\|"npm", ...}, "policy": {"installation", "authentication"}, "category" }] }`。Claude 相容 marketplace 允許 `"source": "./plugins/x"` 這種字串形式 | [plugins build](https://developers.openai.com/plugins/build/plugins)、[plugin-management](https://learn.chatgpt.com/docs/enterprise/plugin-management) |
| CLI | `codex plugin add/list/remove`、`codex plugin marketplace add <path\|owner/repo[@ref]\|git URL> [--ref] [--sparse]`、`list`、`upgrade`、`remove`；TUI 用 `/plugins` | 本機實測 `codex plugin --help`；[plugins build](https://developers.openai.com/plugins/build/plugins) |
| 安裝位置 | `~/.codex/plugins/cache/<marketplace>/<plugin>/<version>/`（本地 plugin 的 version 為 `local`）；啟用狀態存在 `config.toml` 的 `plugins."<plugin>@<marketplace>".enabled`。marketplace 來源存在 `marketplaces.<name>.*` | [plugins build](https://developers.openai.com/plugins/build/plugins)、[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference) |
| 載入 Claude Code plugin 的程度 | 會讀 manifest。原始碼的 manifest 欄位有 `skills`、`mcp_servers`、`apps`、`hooks`、`interface`、`extensions`；`commands` 由獨立的 materialization 流程處理。manifest 結構裡**沒有 `agents` 欄位**（原始碼推論：Claude plugin 的 subagents 不會被載入）。workspace 匯入的官方說明是：「entries can reference native plugins…, Claude-compatible plugins, Agent Plugins 1.0 packages」 | [原始碼 manifest.rs](https://github.com/openai/codex/blob/main/codex-rs/plugin-materialization/src/manifest.rs)、[plugin-management](https://learn.chatgpt.com/docs/enterprise/plugin-management) |
| `/import` 推斷 | 匯入時讀 `.claude/settings.json` 的 `extraKnownMarketplaces`。若 `enabledPlugins` 有 `claude-plugins-official`，會推定來源為 `anthropics/claude-plugins-official` | [app-server](https://learn.chatgpt.com/docs/app-server) |

---

## 5. 記憶（memory）

| 項目 | 內容 | 來源 |
|---|---|---|
| 是什麼 | 本地 memory store。把過往合格對話的有用 context 整理成記憶檔，之後注入新 session | [memories](https://learn.chatgpt.com/docs/customization/memories) |
| 預設 | **關閉**。開啟方式：`[features] memories = true`，或在 TUI 用 `/memories` 逐對話控制 | [memories](https://learn.chatgpt.com/docs/customization/memories) |
| 生成方式 | 背景兩階段。Phase 1：從 state DB 挑出閒置夠久、非 subagent、非 ephemeral 的 rollout，交給模型萃取 `raw_memory` 和 `rollout_summary`，遮蔽 secrets 後存回 DB。Phase 2：全域 consolidation，把結果同步到 memories root，由內部 sub-agent（無網路、無 approvals）整合 | [原始碼 memories/README.md](https://github.com/openai/codex/blob/main/codex-rs/memories/README.md) |
| 儲存位置 | v1 在 `$CODEX_HOME/memories/`；v2 在 `$CODEX_HOME/memories_v2/`（全新 home 預設 v2；已有 `memories/` 時沿用 v1），可用 `memories.version` 指定 | [memories](https://learn.chatgpt.com/docs/customization/memories)、[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference) |
| 檔案格式 | Markdown 檔：`memory_summary.md`（每個新 session 開頭注入）、`MEMORY.md`、`raw_memories.md`、`rollout_summaries/`、`skills/`。memories root 本身是一個 git baseline（`~/.codex/memories/.git`）。中繼資料在 SQLite：`memories_1.sqlite`、`memories_v2_1.sqlite` 和 state DB | [原始碼 memories/README.md](https://github.com/openai/codex/blob/main/codex-rs/memories/README.md)、[原始碼 state/sqlite.rs](https://github.com/openai/codex/blob/main/codex-rs/state/src/sqlite.rs) |
| 主要設定 | `memories.generate_memories`、`memories.use_memories`、`memories.disable_on_external_context`（舊名 `no_memories_if_mcp_or_web_search`）、`memories.min_rate_limit_remaining_percent`、`memories.extract_model`、`memories.consolidation_model`、`memories.max_unused_days`、`memories.max_rollout_age_days`、`memories.min_rollout_idle_hours` 等 | [config-reference](https://learn.chatgpt.com/docs/config-file/config-reference) |
| 可攜性 | 輸出是純 Markdown，其他 agent 技術上可讀；但官方定位為「generated state」，不建議以手改作為主要控制方式。必須遵守的規則應寫進 `AGENTS.md` | [memories](https://learn.chatgpt.com/docs/customization/memories) |
| 從 Claude Code 匯入 | `/import` 可匯入「Project memories from Claude Code」 | [import](https://learn.chatgpt.com/docs/import) |
| 本機觀察 | `~/.codex/memories/` 目前是空的，`memories_1.sqlite` 存在 | 本機實測 |

**Goals**：用 `/goal <objective>` 為對話設定持久目標（最多 4,000 字元），可 pause、resume、clear，並自動續跑。由 `features.goals` 控制（stable，預設開）。狀態存在 `goals_1.sqlite`。app-server 提供 `thread/goal/*`（[slash commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli)、[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference)、[app-server](https://learn.chatgpt.com/docs/app-server)、[原始碼 sqlite.rs](https://github.com/openai/codex/blob/main/codex-rs/state/src/sqlite.rs)）。

**Automations**：指 ChatGPT 的「Scheduled tasks」，也就是排程執行的背景任務。文件說明「Codex CLI doesn't provide the Scheduled management interface」，要在 ChatGPT web 或桌面 app 管理（[automations](https://learn.chatgpt.com/docs/automations)）。`~/.codex/automations/` 的檔案格式沒有文件說明（本機觀察到該目錄存在）。

---

## 6. MCP

| 項目 | 內容 | 來源 |
|---|---|---|
| 設定檔 | `~/.codex/config.toml` 或 trusted project 的 `.codex/config.toml`，格式為 `[mcp_servers.<name>]` TOML | [mcp](https://learn.chatgpt.com/docs/extend/mcp) |
| stdio | `command`（必填）、`args`、`env`、`env_vars`、`cwd` | [mcp](https://learn.chatgpt.com/docs/extend/mcp) |
| Streamable HTTP | `url`、`bearer_token_env_var`、`http_headers`、`http_headers_helper`、`auth`（`oauth`\|`chatgpt`）、`[mcp_servers.<id>.oauth]`（`client_id`、`client_secret`、`callback_url`、`callback_port`）、`oauth_resource`。OAuth 支援 CIMD 與 DCR | [mcp](https://learn.chatgpt.com/docs/extend/mcp)、[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference) |
| 其他鍵 | `enabled`、`enabled_tools`、`environment_id`、`startup_readiness`；`features.mcp_lazy_stdio_startup` | [mcp](https://learn.chatgpt.com/docs/extend/mcp)、[config-reference](https://learn.chatgpt.com/docs/config-file/config-reference) |
| CLI | `codex mcp add <name> [--env K=V] -- <cmd...>`、`codex mcp add <name> --url <URL> [--bearer-token-env-var] [--oauth-client-id] [--oauth-client-secret] [--oauth-client-registration auto\|cimd\|dcr] [--oauth-resource]`、`codex mcp list/get/remove/login/logout` | 本機實測 `codex mcp add --help`；[mcp](https://learn.chatgpt.com/docs/extend/mcp) |
| 專案 `.mcp.json` | 文件只描述 `config.toml`，沒有寫到 Codex 會讀專案根目錄的 `.mcp.json`；`.mcp.json` 只出現在 plugin 套件內 | [mcp](https://learn.chatgpt.com/docs/extend/mcp)、[plugins build](https://developers.openai.com/plugins/build/plugins) |
| Server instructions | 會讀 MCP initialize 回傳的 `instructions` 欄位，前 512 字元建議自足 | [mcp](https://learn.chatgpt.com/docs/extend/mcp) |
| Codex 作為 MCP server | **已移除**：`codex mcp-server` 和獨立的 `codex-mcp-server` binary 都移除了，官方建議改用 app-server。app-server「isn't an MCP server or a drop-in replacement」。0.177.4 的 `codex --help` 子命令清單裡沒有 `mcp-server` | [mcp-server removal](https://learn.chatgpt.com/docs/mcp-server)；本機實測 |
| `codex app-server` | 自有 JSON-RPC 2.0（線上省略 `jsonrpc` header）。傳輸方式：`stdio://`（預設，JSONL）、`unix://`、`ws://`（實驗性）。功能涵蓋 threads（start、resume、fork、list、turns 分頁）、goals、config 讀寫、MCP 狀態、`externalAgentConfig/*`、auth。可用 `generate-ts`／`generate-json-schema` 產生 schema。標示 experimental，不支援 production | [app-server](https://learn.chatgpt.com/docs/app-server)；本機實測 `codex app-server --help` |

---

## 7. Session 與被其他 agent 呼叫的介面

### 7.1 儲存

| 檔案 | 用途 | 來源 |
|---|---|---|
| `~/.codex/sessions/YYYY/MM/DD/rollout-<YYYY-MM-DDThh-mm-ss>-<uuid>.jsonl` | 每個 session 的 rollout。JSONL，每行是 `RolloutLine { timestamp, ordinal?, <item> }`，item 種類包括 `SessionMeta`、`ResponseItem`、`EventMsg`、`TurnContext`、`Compacted`、`TokenUsageRecord`、`InterAgentCommunication` 等 | 本機實測（例：`sessions/2026/12/03/rollout-2026-12-03T16-39-28-<uuid>.jsonl`）；[原始碼 history/src/lib.rs](https://github.com/openai/codex/blob/main/codex-rs/history/src/lib.rs) |
| `~/.codex/archived_sessions/` | `codex archive` 或 `/archive` 後的 session | [原始碼 rollout](https://github.com/openai/codex/blob/main/codex-rs/core/src/rollout.rs)；[slash commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli) |
| `~/.codex/session_index.jsonl` | session 名稱的 append-only 索引，給 `/rename` 和用名稱 resume 使用 | [原始碼 session_index.rs](https://github.com/openai/codex/blob/main/codex-rs/rollout/src/session_index.rs) |
| `~/.codex/history.jsonl` | 由 `history.persistence = "save-all"\|"none"` 控制；文件描述為「session transcripts to history.jsonl」 | [config-reference](https://learn.chatgpt.com/docs/config-file/config-reference) |
| `state_5.sqlite`、`thread_history_1.sqlite` | thread 索引與「paginated thread history」。`codex migrate-rollouts [--apply]` 會把 legacy local sessions 遷移到 paginated thread history | [原始碼 state/sqlite.rs](https://github.com/openai/codex/blob/main/codex-rs/state/src/sqlite.rs)；本機實測 `codex migrate-rollouts --help` |

- 穩定性：hooks 文件明說「the transcript format isn't a stable interface」（[hooks](https://learn.chatgpt.com/docs/hooks)）。外部工具若直接解析 rollout JSONL，要自行承擔版本變動。

### 7.2 CLI 與 headless 介面

| 介面 | 重點 | 來源 |
|---|---|---|
| `codex resume [SESSION_ID\|name] [--last] [--all] [--include-non-interactive]` | 續接互動 session | 本機實測 |
| `codex fork [SESSION_ID] [--last]`、`/fork` | 分支 session | 本機實測；[slash commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli) |
| `codex exec [PROMPT\|-]` | 非互動模式。`--json` 輸出 JSONL 事件（`thread.started`、`turn.*`、`item.*`、`error`）；`--output-schema <file>`；`-o/--output-last-message <file>`；`--ephemeral` 不寫 rollout；`--skip-git-repo-check`；`--ignore-user-config`；`--ignore-rules`；`--trust` | [non-interactive-mode](https://learn.chatgpt.com/docs/non-interactive-mode)；本機實測 |
| `codex exec resume [--last\|<id>] [PROMPT]`、`codex exec fork` | 多階段 pipeline 續接 | [non-interactive-mode](https://learn.chatgpt.com/docs/non-interactive-mode)；本機實測 |
| `codex queue --thread <id> --message <text> [--resume]` | 把訊息排入既有 session | 本機實測 |
| `/compact`、`/recap`、`/export [file.md]` | 壓縮 context、產生摘要（不壓縮）、把整段對話匯出成 Markdown | [slash commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli) |
| Codex SDK | TypeScript `@openai/codex-sdk`（`startThread()`、`resumeThread(id)`）；文件也提供 Python 範例 | [codex-sdk](https://learn.chatgpt.com/docs/codex-sdk) |
| `codex app-server` | 見 §6；`codex --remote ws://...` 讓 TUI 連到遠端 app-server | [app-server](https://learn.chatgpt.com/docs/app-server) |
| ACP | Codex 本體沒有 ACP。社群 adapter [`agentclientprotocol/codex-acp`](https://github.com/agentclientprotocol/codex-acp)（npm `@agentclientprotocol/codex-acp`）是 stdio ACP agent server，內部啟動 Codex App Server。舊的 `zed-industries/codex-acp` 已 archived 並指向新 repo | 第三方 repo README；以 `gh search code` 在 `openai/codex` 搜尋 `agent-client-protocol`／`agentclientprotocol` 沒有結果 |

### 7.3 匯入與遷移

- CLI `/import` 可選 Claude Code 或 Cursor，匯入 setup、專案檔和最近對話（≤50 個、30 天內）。連到 daemon 或遠端 server 時，讀取的是該機器上的檔案（[import](https://learn.chatgpt.com/docs/import)、[slash commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli)）。
- app-server 的 `externalAgentConfig/detect` 與 `externalAgentConfig/import`（`source: "claude-code"`），`itemType` 有 `AGENTS_MD`、`CONFIG`、`SKILLS`、`PLUGINS`、`MCP_SERVER_CONFIG`、`SUBAGENTS`、`HOOKS`、`COMMANDS`、`SESSIONS`。detect 只回傳還沒做過的項目，不覆蓋既有檔案（[app-server](https://learn.chatgpt.com/docs/app-server)）。
- **`vendor_imports/`**：官方文件與 `openai/codex` 原始碼搜尋都沒有找到這個名稱。本機觀察：內含 `skills/`（裡面有 `README.md`、`contributing.md`、`skills/`）和 `skills-curated-cache.json`。推測是 curated skills（例如 `openai/skills`）的本地快取，可能由桌面 app 或 `$skill-installer` 產生。**未驗證**，與「從其他 agent 匯入」無直接關係的證據也不足。

---

## 8. 與其他三個工具的互通（官方明載）

| 對象 | 官方明載的互通 | 來源 |
|---|---|---|
| Claude Code | (1) `/import` 與 `externalAgentConfig/*` 一次性遷移（內容見 §7.3）。(2) Plugin 與 marketplace 接受 `.claude-plugin/plugin.json`、`.claude-plugin/marketplace.json`，workspace 也可從 GitHub 匯入 Claude 相容 marketplace。(3) plugin hooks 會設定 `CLAUDE_PLUGIN_ROOT`、`CLAUDE_PLUGIN_DATA`。(4) OpenAI 官方的 Claude Code plugin [`openai/codex-plugin-cc`](https://github.com/openai/codex-plugin-cc) 提供 `/codex:review`、`/codex:rescue` 等指令；其中 `/codex:transfer` 用 Codex 的 external-agent session importer，把 `~/.claude/projects/...jsonl` 轉成一個 Codex thread，並印出 `codex resume <id>` | [import](https://learn.chatgpt.com/docs/import)、[app-server](https://learn.chatgpt.com/docs/app-server)、[plugins build](https://developers.openai.com/plugins/build/plugins)、[plugin-management](https://learn.chatgpt.com/docs/enterprise/plugin-management)、[hooks](https://learn.chatgpt.com/docs/hooks)、codex-plugin-cc README（OpenAI 官方 repo） |
| Google Antigravity CLI（`agy`）／Gemini | **無**。在 `llms-full.txt`（約 2.9 MB 的完整文件匯出）中搜尋 `gemini`、`antigravity`、`GEMINI.md`，結果為 0 | [llms-full.txt](https://learn.chatgpt.com/docs/llms-full.txt)（本機 grep） |
| GitHub Copilot CLI | **無**。在 `llms-full.txt` 中搜尋 `copilot`、`copilot-instructions` 也是 0 筆。GitHub 整合（`@codex review`）屬於 Codex Cloud 的 PR review，和 Copilot CLI 無關 | 同上；[third-party/github](https://learn.chatgpt.com/docs/third-party/github) |
| （附帶）Cursor | `/import` 支援 Cursor；plugin 與 marketplace 接受 `.cursor-plugin/*` | [import](https://learn.chatgpt.com/docs/import)、[原始碼 marketplace.rs](https://github.com/openai/codex/blob/main/codex-rs/core-plugins/src/marketplace.rs) |
| 開放標準 | `AGENTS.md`（[agents.md](https://agents.md)）、Agent Skills（[agentskills.io](https://agentskills.io)）、Agent Plugins 1.0（[agent-plugins-spec](https://github.com/agentplugins/agent-plugins-spec)）、MCP（client 端） | 各連結 |

---

## 9. 相容性速查表

| 項目 | Codex CLI 0.177.4 |
|---|---|
| reads `AGENTS.md` | 是。全域 `~/.codex/AGENTS.override.md` 或 `AGENTS.md`，加上 project root 到 cwd 每層一檔，合計上限 32 KiB（[agents-md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)） |
| reads `CLAUDE.md` | 預設否（`project_doc_fallback_filenames = []`）。可加入 fallback，只作用於專案鏈；或用 `/import` 轉成 `AGENTS.md`（[defaults.toml 原始碼](https://github.com/openai/codex/blob/main/codex-rs/config/defaults.toml)、[import](https://learn.chatgpt.com/docs/import)） |
| reads `GEMINI.md` | 預設否；可加入 fallback；沒有官方匯入（[agents-md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)） |
| reads `.github/copilot-instructions.md` | 否，而且 fallback 會略過含 `/` 的項目，所以無法設定（[agents_md.rs 原始碼](https://github.com/openai/codex/blob/main/codex-rs/core/src/agents_md.rs)） |
| project skills dirs read | `.agents/skills`（cwd 到 repo root 各層）、`<project>/.codex/skills`（trusted；僅見於原始碼）、plugin `skills/`。不讀 `.claude/skills`（[build-skills](https://learn.chatgpt.com/docs/build-skills)、[host_roots.rs 原始碼](https://github.com/openai/codex/blob/main/codex-rs/ext/skills/src/host_roots.rs)） |
| user skills dirs read | `~/.agents/skills`、`~/.codex/skills`（deprecated 但仍讀）、`~/.codex/skills/.system`（內建）、`/etc/codex/skills`（admin）。不讀 `~/.claude/skills`（[build-skills](https://learn.chatgpt.com/docs/build-skills)、[host_roots.rs 原始碼](https://github.com/openai/codex/blob/main/codex-rs/ext/skills/src/host_roots.rs)） |
| MCP config file + format | `~/.codex/config.toml`、`.codex/config.toml`（trusted），TOML `[mcp_servers.<name>]`；支援 stdio 與 Streamable HTTP（bearer、OAuth CIMD/DCR）（[mcp](https://learn.chatgpt.com/docs/extend/mcp)） |
| can run as MCP server | 否，`codex mcp-server` 已移除；改用 `codex app-server`（JSON-RPC，非 MCP）（[mcp-server removal](https://learn.chatgpt.com/docs/mcp-server)） |
| supports ACP (Agent Client Protocol) | 原生不支援；可透過第三方 adapter `agentclientprotocol/codex-acp`（建在 app-server 上）（[codex-acp](https://github.com/agentclientprotocol/codex-acp)，第三方） |
| headless command | `codex exec`（`--json` JSONL 事件、`--output-schema`、`-o`、`--ephemeral`、`exec resume`、`exec fork`）；另有 Codex SDK、`codex app-server`（[non-interactive-mode](https://learn.chatgpt.com/docs/non-interactive-mode)） |
| session transcript path + format | `~/.codex/sessions/YYYY/MM/DD/rollout-<ts>-<uuid>.jsonl`，JSONL `RolloutLine`，官方明說非穩定介面；索引在 `session_index.jsonl` 與 SQLite（`state_5.sqlite`、`thread_history_1.sqlite`）；`/export` 輸出 Markdown（本機實測；[history/lib.rs 原始碼](https://github.com/openai/codex/blob/main/codex-rs/history/src/lib.rs)、[hooks](https://learn.chatgpt.com/docs/hooks)） |
| hooks config path | `~/.codex/hooks.json`、`.codex/hooks.json`（trusted）、`/etc/codex/hooks.json` 或 `%ProgramData%\OpenAI\Codex\hooks.json`、各層 `config.toml` 的 `[hooks]`、`requirements.toml`、plugin `hooks/hooks.json`（[hooks](https://learn.chatgpt.com/docs/hooks)） |
| plugin/marketplace format | Plugin：根目錄 `plugin.json`（Agent Plugins 1.0），或 `.codex-plugin/`、`.claude-plugin/`、`.cursor-plugin/` 下的 `plugin.json`。Marketplace：`.agents/plugins/marketplace.json`、`~/.agents/plugins/marketplace.json`、`.claude-plugin/marketplace.json`、`.cursor-plugin/marketplace.json`（JSON）（[plugins build](https://developers.openai.com/plugins/build/plugins)、[marketplace.rs 原始碼](https://github.com/openai/codex/blob/main/codex-rs/core-plugins/src/marketplace.rs)） |
| persistent memory path + format | 預設關閉。`~/.codex/memories/`（v1）或 `~/.codex/memories_v2/`（v2），Markdown（`memory_summary.md`、`MEMORY.md`、`raw_memories.md`、`rollout_summaries/`）加上 SQLite（`memories_1.sqlite`、`memories_v2_1.sqlite`）（[memories](https://learn.chatgpt.com/docs/customization/memories)、[memories README 原始碼](https://github.com/openai/codex/blob/main/codex-rs/memories/README.md)） |

---

## 10. 未確認／待查

- **`vendor_imports/` 的用途**：文件和原始碼搜尋都沒有命中，§7.3 的說法是推測。可能來自不開源的桌面 app。
- **`~/.codex/automations/` 的檔案格式**：沒有文件。只知道它對應桌面 app 的 Scheduled tasks。
- **`codex mcp-server` 在哪個版本移除**：文件只寫「has been removed」，PR 和 release notes 搜尋沒有找到確切版本（最近 50 個 release 的 notes 都沒提到）。
- **rollout JSONL 與 `thread_history_1.sqlite` 的關係**：`codex migrate-rollouts` 指出有「legacy local sessions」轉「paginated thread history」的遷移。本機 `sessions/` 到 2026-12 仍持續產生 rollout JSONL，但未確認新版是否仍以 JSONL 為主要的真實來源，也未確認遷移後 JSONL 是否保留。
- **未實測 `/import` 對 Claude Code 各項目的轉換品質**：例如 `settings.json` 的權限如何轉成 `config.toml`、hooks 語意差異、commands 參數轉 skills。依任務規則，沒有啟動互動 session。
- **專案 `.codex/skills` 支援**：原始碼有，官方文件表格沒有列出，不清楚是否會被視為 deprecated。
- **使用者層 `~/.codex/skills` 的實際行為（彙整階段新增，本機實測 0.177.4）**：本機的 `~/.codex/skills/` 有 2 個 skill，frontmatter 都有 `name` 與 `description`。`codex debug prompt-input` 的輸出沒有這 2 個 skill，「Skill roots」表也沒有 `~/.codex/skills`（只有 `~/.codex/skills/.system`）。這和 §3.2 依 `main` 分支原始碼寫的「deprecated、為相容保留」不一致。原因沒有查明。見 [09-local-verification.md](09-local-verification.md) §4.4。
- **Claude Code plugin 內 `commands/` 的 materialization 細節**，以及 `agents/` 是否完全被忽略：目前只有原始碼結構推論。
- **untrusted 專案是否載入 `AGENTS.md`**：原始碼 `active_project.is_untrusted()` 為真時不載入，但「未決定信任」與「明確 untrusted」的差異沒有驗證。
  - 部分解決（彙整階段，本機實測）：在一個沒有任何信任設定的專案執行 `codex debug prompt-input`，輸出仍然含專案的 `AGENTS.md` 與 `.agents/skills/`。這是除錯指令的輸出，互動 session 的信任流程沒有測。見 [09-local-verification.md](09-local-verification.md) §5.4。
- **Antigravity／Copilot 方向**：本文只確認 Codex 官方文件沒有提到它們。反方向（它們是否讀 Codex 的檔案）屬於其他研究員的範圍。

---

## 11. 來源

官方文件（learn.chatgpt.com，舊網域 developers.openai.com/codex 會轉址到這裡）：
- [llms.txt](https://learn.chatgpt.com/docs/llms.txt)、[llms-full.txt](https://learn.chatgpt.com/docs/llms-full.txt)
- [Custom instructions with AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
- [Config basics](https://learn.chatgpt.com/docs/config-file/config-basic)、[Advanced Configuration](https://learn.chatgpt.com/docs/config-file/config-advanced)、[Configuration Reference](https://learn.chatgpt.com/docs/config-file/config-reference)、[Managed configuration](https://learn.chatgpt.com/docs/enterprise/managed-configuration)
- [Build skills](https://learn.chatgpt.com/docs/build-skills)、[Skill controls](https://learn.chatgpt.com/docs/enterprise/skills)
- [Custom Prompts (deprecated)](https://learn.chatgpt.com/docs/custom-prompts)
- [Slash commands in Codex CLI](https://learn.chatgpt.com/docs/developer-commands?surface=cli)
- [Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)、[Rules](https://learn.chatgpt.com/docs/agent-configuration/rules)
- [Hooks](https://learn.chatgpt.com/docs/hooks)
- [Plugins](https://learn.chatgpt.com/docs/plugins)、[Package your plugin](https://developers.openai.com/plugins/build/plugins)、[Import and sync plugins from GitHub](https://learn.chatgpt.com/docs/enterprise/plugin-management)
- [Memories](https://learn.chatgpt.com/docs/customization/memories)
- [Model Context Protocol](https://learn.chatgpt.com/docs/extend/mcp)、[Codex MCP server removal](https://learn.chatgpt.com/docs/mcp-server)
- [Codex App Server](https://learn.chatgpt.com/docs/app-server)、[Codex SDK](https://learn.chatgpt.com/docs/codex-sdk)、[Non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
- [Import from another agent](https://learn.chatgpt.com/docs/import)
- [Scheduled tasks](https://learn.chatgpt.com/docs/automations)、[Long-running work](https://learn.chatgpt.com/docs/long-running-work)
- [Review GitHub pull requests with Codex](https://learn.chatgpt.com/docs/third-party/github)

原始碼（[openai/codex](https://github.com/openai/codex) main）：
- [codex-rs/core/src/agents_md.rs](https://github.com/openai/codex/blob/main/codex-rs/core/src/agents_md.rs)、[codex-rs/config/defaults.toml](https://github.com/openai/codex/blob/main/codex-rs/config/defaults.toml)
- [codex-rs/ext/skills/src/host_roots.rs](https://github.com/openai/codex/blob/main/codex-rs/ext/skills/src/host_roots.rs)
- [codex-rs/external-agent-migration/src/detect/mod.rs](https://github.com/openai/codex/blob/main/codex-rs/external-agent-migration/src/detect/mod.rs)
- [codex-rs/core-plugins/src/marketplace.rs](https://github.com/openai/codex/blob/main/codex-rs/core-plugins/src/marketplace.rs)、[codex-rs/utils/plugins/src/plugin_namespace.rs](https://github.com/openai/codex/blob/main/codex-rs/utils/plugins/src/plugin_namespace.rs)、[codex-rs/exec-server-protocol/src/protocol.rs](https://github.com/openai/codex/blob/main/codex-rs/exec-server-protocol/src/protocol.rs)、[codex-rs/plugin-materialization/src/manifest.rs](https://github.com/openai/codex/blob/main/codex-rs/plugin-materialization/src/manifest.rs)
- [codex-rs/memories/README.md](https://github.com/openai/codex/blob/main/codex-rs/memories/README.md)、[codex-rs/state/src/sqlite.rs](https://github.com/openai/codex/blob/main/codex-rs/state/src/sqlite.rs)
- [codex-rs/history/src/lib.rs](https://github.com/openai/codex/blob/main/codex-rs/history/src/lib.rs)、[codex-rs/rollout/src/session_index.rs](https://github.com/openai/codex/blob/main/codex-rs/rollout/src/session_index.rs)
- PR [#16115 Remove remaining custom prompt support](https://github.com/openai/codex/pull/16115)（2026-03-28 合併）
- Release [rust-v0.177.4](https://github.com/openai/codex/releases/tag/rust-v0.177.4)（2026-12-12）

其他：
- [openai/codex-plugin-cc](https://github.com/openai/codex-plugin-cc)（OpenAI 官方的 Claude Code plugin）
- [agentplugins/agent-plugins-spec](https://github.com/agentplugins/agent-plugins-spec)（Agent Plugins 規格）、[agentskills.io](https://agentskills.io)、[agents.md](https://agents.md)
- [agentclientprotocol/codex-acp](https://github.com/agentclientprotocol/codex-acp)（第三方 ACP adapter）；[zed-industries/codex-acp](https://github.com/zed-industries/codex-acp)（已 archived）

本機實測（Windows 11、Git Bash）：`codex --version`、`codex --help`，以及 `exec`、`resume`、`fork`、`mcp`、`mcp add`、`plugin`、`plugin marketplace add`、`app-server`、`features`、`agents`、`migrate-rollouts`、`queue`、`archive` 的 `--help`；另外列出 `~/.codex/` 子目錄名稱（沒有開啟任何設定檔或憑證檔）。
