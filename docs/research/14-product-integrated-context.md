# 14 — 整合在產品裡的共用 context

- 日期：2026-12-14 收集。標「12-17 補查」的項目在 2026-12-17 查證。其餘事實的觀察日都是 2026-12-14。
- 範圍：這份文件只看「產品本身內建的共用 context」。對象有兩類：
  - 一個 app 同時跑多個 agent CLI（終端機、桌面 app、工作區）。
  - 平台廠商在自家各個表面之間搬運 context（例如 claude.ai 與 Claude Code）。
- 不在範圍：LLM 維護的 wiki 見 `10-llm-wiki-knowledge-layer.md`。知識庫 SaaS、記憶產品、MCP gateway 見 `13-knowledge-saas-context-products.md`。MCP 上的 code graph（`11`）與廣度掃描（`15`）也不在本檔。編排與 session 交接的基本介紹在 `08` Part D、E，本檔不重複。
- 標記的意思：
  - 「原始碼」：repo 內的 README、原始碼、release、commit。
  - 「文件沒有記載」：讀過的官方頁面沒有提到這件事。
  - 「推論」：由兩個以上的一手事實推出，沒有實測。
  - 「第三方／未驗證」：只來自第三方文章、目錄站或搜尋摘要。
- 成熟度數據：星數、最後 push、最新 release 來自 GitHub API 的公開鏡像 [ungh.cc](https://ungh.cc)，取得日 2026-12-14。
- 本檔沒有安裝、登入或執行任何產品。所有事實來自文件與原始碼。

## 0. 重點

1. **「BAT」就是 Better Agent Terminal。** 它的 README 自稱 BAT，例如 `BAT_DATA_DIR`、`bat-server`。作者是 TonyQ（`tony1223`），MIT 授權，支援 Windows（§1.1）。
2. **BAT 原始碼裡有一個 README 沒寫的功能：Claude → Codex 的 transcript 交接。** 它把 Claude 對話去敏後存成 JSONL，再開一個 Codex thread 去讀（§1.1）。
3. **「render」是 Herdr（`herdrdev/herdr`）。** 使用者在 2026-12-17 確認。它和 BAT 同類，是給 coding agent 用的終端機工具，明列四個目標工具（§1.2、§2.14）。
4. **多數多 agent 工作區不共用 agent 的設定。** 它們共用的是檔案、worktree、diff 和自己的任務狀態。會改寫各 agent 原生設定的是少數。改寫範圍最大的是 Paradev：它把 plugin 的 MCP 寫進 `~/.claude.json` 與 `~/.codex/config.toml`，把 skills 寫進 `~/.claude/skills/` 與 `~/.agents/skills/`（§2.7）。
5. **真正把 context 在 agent 之間搬動的產品，做法都是「注入一段 prompt」或「交給 agent 一個檔案路徑」。** 例如 BAT 與 Paradev 的交接、Rove 的 handoff brief、Maestro 的 cross-agent mention、Tutti 的 `reference` skill（§2）。Paradev 的交接明說不遮蔽 secret。
6. **列出全部四個目標工具的產品有 Herdr、Warp、Paradev、Emdash（emdash.com 文件）、AionUi、agent-deck、Rove。** 但它們對 `agy` 與 Copilot CLI 的支援多半只有「啟動、讀畫面判斷狀態」這一層。設定共用通常只做到 Claude Code 與 Codex（§4）。
7. **平台廠商的跨表面 context 都停在自家邊界。** 跨廠商而且持續同步的官方路徑只找到一條：ChatGPT 桌面 app 從 Claude Code 匯入，並開啟自動更新（§3.3）。Anthropic 新版 Projects 的 cloud thread 也明說不讀本機設定（§3.2）。GitHub 的 Copilot Spaces 可以經由 GitHub MCP server 被任何 MCP client 讀取（§3.1，推論）。
8. **這個類別的產品改名、轉型很快。** Superset 改名 Paradev，Emdash 原版改稱 Emdash Classic，Omnara 改做 managed agent 平台。Cursor 的文件網址轉址到 Grok 的文件，Windsurf 的轉址到 Devin（§2.13、§3.5）。

## 1. 使用者提到的兩個產品

### 1.1 「BAT」：Better Agent Terminal

**身分。**

- Repo：[`tony1223/better-agent-terminal`](https://github.com/tony1223/better-agent-terminal)（原始碼）。描述是 "Multi-workspace terminal aggregator with Claude Code AI integration"。
- 作者：TonyQ（`@tony1223`），個人維護，另有 7 位具名貢獻者（[README › Author](https://github.com/tony1223/better-agent-terminal#author)）。
- 縮寫：README 自稱 BAT。例如 "toggle the option in BAT settings"、環境變數 `BAT_DATA_DIR`、`BAT_PORT`，以及 headless 模式 `bat-server`（[README › Headless Mode](https://github.com/tony1223/better-agent-terminal#headless-mode-bat-server)）。
- 成熟度：523★、129 forks。建立於 2025-12-17。最新 release `v3.2.21`，2026-12-13 發布（[releases](https://github.com/tony1223/better-agent-terminal/releases)）。
- 授權：MIT。
- 平台：Windows（NSIS 安裝檔、`.zip`，x86_64）、macOS（`.dmg`）、Linux（AppImage）。Chocolatey 套件「pending review」（[README › Quick Start](https://github.com/tony1223/better-agent-terminal#quick-start)）。另有 iOS TestFlight 與 Android app，需要 v3.1.3 以上。
- 架構：v3.0 起只用 Tauri。Electron 已移除，改成 Rust host、React renderer，加上一個小的 Node sidecar（README 開頭）。

**它跑哪些 agent。**

- Claude Code：經由 `@anthropic-ai/claude-agent-sdk`，附帶平台 CLI binary。安裝時不必另裝 Claude Code（[README › Tech Stack](https://github.com/tony1223/better-agent-terminal#tech-stack)）。
- Codex：經由 Codex app-server，使用隨附的 `@openai/codex` runtime（[README › Codex Agent](https://github.com/tony1223/better-agent-terminal#codex-agent)）。
- 一般終端機：preset 有「plain terminal」。
- Gemini、`agy`、Copilot CLI：README 沒有對應的 preset。它們只能在一般終端機分頁裡執行（推論）。

**它在 agent 之間共用什麼。** 逐項如下。

| 項目 | 共用嗎 | 怎麼做 | 來源 |
|---|---|---|---|
| 指令檔 | 否 | BAT 不寫指令檔。Claude SDK 自己讀 user、project、local 三層設定 | [`claude-mcp.mjs`](https://github.com/tony1223/better-agent-terminal/blob/main/node-sidecar/src/handlers/claude-mcp.mjs)（原始碼） |
| 附加的 system prompt | 部分 | 開啟 `cx` 語意導覽時，BAT「appends a short system-prompt section」 | [README › cx](https://github.com/tony1223/better-agent-terminal#semantic-code-navigation-cx) |
| Skills | 否 | Skills 面板只掃描 `.claude/skills` 與 `~/.claude/skills`，用途是瀏覽與插入指令 | [`skills.mjs`](https://github.com/tony1223/better-agent-terminal/blob/main/node-sidecar/src/lib/skills.mjs)（原始碼） |
| MCP 設定 | 部分，只限 Claude | 偵測專案的 `.mcp.json`。按下後在 `<cwd>/.claude/settings.json` 寫入 `enableAllProjectMcpServers: true` | `claude-mcp.mjs`（原始碼） |
| 記憶或筆記 | 部分 | Snippet 管理器。`/snippet` 把 snippets 顯示給 Claude | README › Terminal、Slash Commands |
| Session 歷史 | 部分 | Claude session 可 resume、fork。Codex 會索引 `~/.codex/sessions/` 的 JSONL | README › Codex Agent |
| 跨 agent 交接 | 是，單向 Claude → Codex | 見下方 | 原始碼 |
| 任務狀態 | 否 | 沒有任務追蹤。Git 分頁可瀏覽 GitHub 的 PR 與 issue | README › Terminal |
| Diff | 是 | Git 分頁的 diff viewer，所有 agent 看同一個工作樹 | README › Terminal |
| Prompt 庫 | 部分 | 每個終端機的 prompt 歷史，加上 snippets | README › Terminal |

**README 沒寫的交接功能（原始碼）。**

- 對話面板有一個「Transfer to Codex」按鈕（[`ClaudeAgentPanel.tsx`](https://github.com/tony1223/better-agent-terminal/blob/main/renderer/src/components/ClaudeAgentPanel.tsx)）。
- 顯示條件：本機 Tauri app、沒有連到遠端、目前是 Claude session、已有對話。原始碼沒有 debug 模式的限制。
- 流程：
  1. host 從 Claude 的 transcript 匯出一份快照。
  2. 快照存在 `<資料目錄>/transcript-handoffs/claude-*/transcript.jsonl`，旁邊有 `manifest.json`，權限 `0600`（[`transcript-transfer.mjs`](https://github.com/tony1223/better-agent-terminal/blob/main/node-sidecar/src/lib/transcript-transfer.mjs)）。
  3. 快照保留 user、assistant、`tool_use`、`tool_result`。它排除 thinking、圖片與 runtime 專用內容。常見的 key 與 token 會被遮蔽（[`transfer-redaction.mjs`](https://github.com/tony1223/better-agent-terminal/blob/main/shared/transfer-redaction.mjs)）。
  4. BAT 開一個新的 Codex thread。第一個 prompt 只放快照的 metadata 與路徑，要求 Codex 自己讀檔（[`agent-context-transfer.ts`](https://github.com/tony1223/better-agent-terminal/blob/main/renderer/src/utils/agent-context-transfer.ts)）。
  5. Prompt 要求第一輪只做驗證，不改檔。它也說明「Workspace state is authoritative」。
- 權限對應：Claude 是 `bypassPermissions` 時，Codex 用 `danger-full-access` 加 `never`。其他情況用 `workspace-write` 加 `on-request`。
- 同一個檔案另有一個舊函式。它把最近 30 則訊息、`git status`、`git diff` 組成 Markdown，總長上限 64,000 字元。
- 時間線（commit 紀錄）：2026-08-28 "add debug-only Claude to Codex handoff"；2026-09-05 "add transcript handoff"；2026-09-07 修正 bypass 權限。
- 反方向（Codex → Claude）在原始碼裡沒有找到。

**其他相關功能。**

- 遠端：內建 WebSocket server，預設 port 9876。README 警告「Any device with the token can fully control BAT」（[README › Security Notice](https://github.com/tony1223/better-agent-terminal#security-notice)）。
- 資料位置：Windows 是 `%APPDATA%/better-agent-terminal/`（[README › Configuration](https://github.com/tony1223/better-agent-terminal#configuration)）。
- README 有一處不一致：Snippet 寫「SQLite-backed」，Architecture 寫「Rust-managed JSON files for app state and snippets」。

### 1.2 「render」：Herdr

**使用者在 2026-12-17 確認：「render」指的是 Herdr。** 它的內容見 §2.14。

下表是確認之前的候選清單，留作紀錄。

| 候選 | 名稱相似度 | 支持的證據 | 反對的證據 |
|---|---|---|---|
| **Herdr**（`herdrdev/herdr`；彙整階段補充，12-17 查證） | 拼法接近：h-e-r-d-r 與 r-e-n-d-e-r | 和 BAT 同類：在終端機裡同時跑多個 coding agent。自我描述是「the runtime your coding agents live on」。55,727★，是這一類中星數很高的專案。明列 Claude Code、Codex、GitHub Copilot CLI、Antigravity CLI（[Agents](https://herdr.dev/docs/agents/)）。原生支援 Windows（[Windows](https://herdr.dev/docs/windows-beta/)） | 拼法不完全相同 |
| **Render**（render.com） | 拼法完全相同 | 有「Coding Agents + Render」頁面，涵蓋 Claude Code、Cursor、Codex CLI、OpenCode、Pi、Claude Desktop、Codex Desktop（[render.com/agents](https://render.com/agents)）。提供 hosted MCP server `https://mcp.render.com/mcp`。提供 22 個 skills，手動安裝路徑列出 `~/.claude/skills/`、`~/.codex/skills/`、`~/.config/opencode/skills/`、`~/.cursor/skills/`（[render-oss/skills](https://github.com/render-oss/skills)，MIT）。這符合「產品內建、跨多家 agent 的 context」 | 它是雲端部署平台，不是 agent 終端機或工作區。它的 skills 與 MCP 只教 agent 操作 Render。頁面沒有列 Gemini、`agy`、Copilot。頁面沒有提到 Windows |
| **Rove**（`Sma1lboy/rove`） | 字形相近 | 終端機 ADE，和 BAT 同一類。換 engine 時，新 agent 會收到 brief，內容是「your last request, recent conversation and the transcript path」（[docs/ENGINES.md](https://github.com/Sma1lboy/rove/blob/main/docs/ENGINES.md)）。四個目標工具都在 engine 表內。支援原生 Windows | 名稱不同。規模小：201★，MIT，個人維護 |
| **Rover**（Endor，`endorhq/rover`） | 字音相近；公司名 Endor 也接近 | 多 agent 管理器。v2.1（2026-02-09）的 `--context` 可以把 GitHub issue、PR、本機檔案、網路資源附到任務，「fetched, stored alongside the task, and passed directly to the agent」。同篇說支援 7 個 agent，含 GitHub Copilot（[Rover v2.1](https://endor.dev/blog/rover-2-1)，12-17 補查）。Apache-2.0 | 最後 push 是 2026-03-27，最新 release `cli/v2.3.2` 是 2026-02-27。275★。沒有 `agy` |
| **ruler**（`intellectronica/ruler`） | 字形相近（R…er） | 把同一份規則套到多個 agent | 它是同步用的 CLI，不是內建 context 的產品。`06` §3.8 已經研究過 |
| **rendr**（`Krishpraj/rendr`） | 拼法接近 | — | 搜尋摘要說它把英文描述轉成 3D 模型，和 coding agent 無關（第三方／未驗證，沒有開 repo） |

結論：

- Herdr 是唯一同時符合「名稱像 render」與「像 BAT 的多 agent 產品」的候選。使用者已確認。
- Render 的拼法完全相同，但它是雲端部署平台，它的 context 只和部署有關。
- Rove 內建 context 交接，但名稱不符。
- Herdr 這一列與 §2.14 是彙整階段加上的。原本的研究只在搜尋結果看到它的名字，沒有打開 repo。

## 2. 多 agent 終端機、桌面 app、工作區

### 2.1 共用方式的四種機制

產品把 context 交給 agent 的方法只有四種。後面各節用這四個詞描述。

| 機制 | 意思 | 例子 |
|---|---|---|
| 寫入原生設定 | 產品改寫 agent 自己的設定檔，例如 `.mcp.json`、`.claude/skills/` | Paradev（MCP、skills）、agent-deck、Warp 雲端執行（skills）、BAT（只限 Claude 的 MCP 核准）、Emdash Classic（hooks） |
| 注入 prompt | 產品把一段文字放進 prompt 或 system prompt | BAT 交接、Paradev 交接、Rove handoff、Maestro mention |
| 自己的 MCP server 或 CLI | 產品提供工具，agent 呼叫後取得產品內的資料 | Tutti、Paradev、Nimbalyst、AionUi Team MCP |
| 自己的 store | 資料存在產品的資料庫，只有產品的 UI 讀 | Emdash、AionUi 的 SQLite；BAT 的 snippets；Nimbalyst 的 tracker 資料庫（`nim` 也能讀） |

### 2.2 Tutti（`tutti-os/tutti`）

- 定位："Tutti is not a replacement for your coding agent. It's a real-time shared workspace for your agents."（[README](https://github.com/tutti-os/tutti)）
- 支援的 agent："Currently Claude Code, Codex, and Hermes; OpenClaw is in development."（README）架構文件說 Gemini 經由標準 ACP extension 接入（[agent-extensions.md](https://github.com/tutti-os/tutti/blob/main/docs/architecture/agent-extensions.md)）。
- 共用的內容：
  - **Session 與任務**：在 Codex 裡可以 `@` Claude Code 的過去對話、檔案、app 呼叫與任務（README › Big @）。
  - 機制：`@` 產生一個 `mention://workspace-reference/...` URI。Agent 透過 Tutti 注入的 `reference` skill 執行 `tutti reference list`，由 daemon 回傳檔案清單（[agent-reference-mention-resolution.md](https://github.com/tutti-os/tutti/blob/main/docs/architecture/agent-reference-mention-resolution.md)）。這是「自己的 CLI」加「注入 skill」。
  - **Skills**：Tutti 只把自己管理的 skills 放進 agent 的 skill 目錄，不覆蓋使用者同名的目錄（agent-extensions.md）。
  - **MCP**：不共用。"The current Tutti session-create contract supplies an empty MCP array and does not manage an agent's private MCP configuration."（agent-extensions.md）
  - **指令檔、記憶**：文件沒有記載。
- 資料位置：`~/.tutti`，使用 SQLite（[local-state-storage.md](https://github.com/tutti-os/tutti/blob/main/docs/conventions/local-state-storage.md)）。
- 雲端版 Tutti · VM：agent 在本機的受管 VM 執行。工作狀態放在雲端的 Room。目前要邀請碼（README）。
- 平台與授權：macOS、Windows x64 下載。Apache-2.0。
- 成熟度：4,003★。建立於 2026-06-12。最後 push 2026-11-24。最新 GitHub release `v0.2.33`（2026-09-05）。

### 2.3 Warp

- 支援的第三方 CLI agent：功能表列出 Claude Code、Codex、OpenCode、Amp、Auggie、Copilot CLI、Cursor、Gemini CLI、Droid、Pi。表外另有 Goose、Hermes、Mistral Vibe、Grok Build、Kiro CLI，以及 Antigravity（`agy` 或 `antigravity`）（[Third-Party CLI Agents](https://docs.warp.dev/agent-platform/cli-agents/overview/)）。
- 給第三方 agent 的功能：Ctrl+G 編輯輸入、code review comments、把程式碼附成 context、vertical tabs、Tab Configs、Remote Control。通知只支援 Claude Code、Codex、OpenCode（同頁）。
- **規則**：全域規則存在 Warp Drive 的 Personal › Rules，也可以寫在 `~/.agents/AGENTS.md`。專案規則讀 `AGENTS.md` 與 `WARP.md`（[Rules](https://docs.warp.dev/agents/capabilities/rules.md)）。規則是否套用到第三方 agent：文件沒有記載。
- **Skills**（12-17 補查）：Warp 掃描約十幾種目錄名稱，包括 `.agents/skills/`、`.warp/skills/`、`.claude/skills/`，以及家目錄下的同名目錄（[Skills](https://docs.warp.dev/agents/capabilities/skills.md)）。
  - 用 `WARP_SKILL_DIRS` 的雲端執行中，「Claude Code and Codex runs publish the skills into their native skill directories before launch」。
  - 一般本機 session 是否也這樣做：文件沒有記載。
- **MCP**：方向是反過來的。Warp 讀取第三方 agent 的 MCP 定義，例如 `~/.claude.json`、`~/.codex/config.toml`，給 Warp 自己的 agent 用。第三方的全域 server 要開啟「Auto-spawn servers from third-party agents」才自動啟動（[MCP](https://docs.warp.dev/agents/capabilities/mcp.md)）。Warp 是否寫入 Claude 或 Codex 的設定：文件沒有記載。
- 團隊分享 MCP 時，`env` 的敏感值會被替換成變數（同頁）。
- 平台：MCP 文件給出 Windows 的 log 路徑 `$env:LOCALAPPDATA\warp\...`（同頁）。
- 價格（12-17 補查）：Free $0、Build $20／月、Max $200／月、Business 每人 $50 起、Enterprise 另議。Free 方案的 Warp Drive 有上限，例如 3 個 notebooks（[pricing](https://www.warp.dev/pricing)）。
- 成熟度：`warpdotdev/warp` 66,313★，最後 push 2026-12-13。授權沒有查。

### 2.4 Zed（ACP host）

- 外部 agent：Claude Agent、Codex、Gemini CLI、OpenCode、Copilot、Cursor、Pi、Poolside。其他經由 ACP Registry（[External Agents](https://zed.dev/docs/ai/external-agents)）。
- 共用的內容：
  - **MCP**：Zed 設定的 MCP server「may be forwarded to External Agents over ACP」。Agent 也可能讀自己的原生 MCP 設定。
  - **Session**：可以把外部 agent 的既有 thread 匯入 Zed 的 Thread History。匯入後是封存狀態。
  - **Skills、profiles**：Zed Skills「Do not apply as Zed Skills」。Zed Agent profiles「Do not apply unless the integration says otherwise」。
  - **指令檔**：Claude Agent 可能直接讀 `CLAUDE.md`。其餘「Depends on the agent」。
- `agy`：這頁沒有列出。`03` §7.4 記載 Google 官方把 Zed 列為 `agy acp` 的 client。
- 成熟度：`zed-industries/zed` 96,790★，最後 push 2026-12-14。

### 2.5 Conductor

- 支援的 agent：Claude Code、Codex、Cursor、OpenCode、Muse Code、Antigravity（[docs](https://www.conductor.build/docs/)）。沒有 Copilot 與 Gemini。
- 隔離："Conductor creates these separate checkouts with Git worktrees."（[Workspaces and branches](https://www.conductor.build/docs/concepts/workspaces-and-branches)）
- **共用筆記**："Notes and handoffs can live in the workspace's `.context` folder without being committed."（同頁）這是純檔案，所有 agent 都能讀。
- 同一個 workspace 內的多個 agent「should share the same files and context」（[Parallel agents](https://www.conductor.build/docs/concepts/parallel-agents)）。
- 指令檔、MCP、skills、記憶：讀過的頁面都沒有記載。
- 平台：首頁寫「Run parallel coding agents on your Mac」，沒有提到 Windows 或 Linux。價格、授權、公司名稱：首頁也沒有記載（[conductor.build](https://www.conductor.build/)，12-17 補查）。

### 2.6 Nimbalyst（前身 Crystal）

- 支援的 agent：Codex、Claude Code。OpenCode 與 GitHub Copilot 是 alpha。另有 Gemini provider（[README](https://github.com/Nimbalyst/nimbalyst)）。
- **任務狀態**："Plans, bugs, features, and todos in trackers your agents read and update alongside you."（README）設定裡的「AI Agent Access」關掉後，agent 就沒有「the tracker tools」（[AI Integration](https://nimbalyst.com/docs/task-management/ai-integration/)）。工具的傳遞方式：文件沒有記載。
- **`nim` CLI**（12-17 補查）：可以讀、建立、更新 tracker 項目，讀取指令都支援 `--json`。「When the app is closed, `nim` reads your local tracker database directly」。`nim mcp` 把本機 wiki 開給「any MCP agent」，tracker 不在其中（[nim CLI](https://nimbalyst.com/docs/task-management/nim-cli/)）。
- 不一致：README 說「Plain files on disk」，`nim` 文件說 tracker 在本機資料庫。
- **MCP**：分 Application 與 Project 兩層，在 Nimbalyst 的設定裡管理。Nimbalyst 也提供自己的工具給「any agent」，例如 `AskUserQuestion`、`capture_editor_screenshot`（[MCP](https://nimbalyst.com/docs/setup-nimbalyst/mcp/)）。是否寫入各 agent 的原生設定：文件沒有記載。
- **Session**：session kanban，可以搜尋、resume，並連到它改過的檔案。有「Import Claude Code Sessions」頁面（[docs 索引](https://nimbalyst.com/docs/)）。
- **資料格式**："Plain files on disk... No proprietary store to migrate out of."（README）
- Nimbalyst 的 Wiki 屬於 `10-llm-wiki-knowledge-layer.md` 的主題，本檔不展開。
- 平台：macOS、Windows 10+、Linux。MIT。Teams 功能「Paid, free during beta」，同步經過 `wss://sync.nimbalyst.com`。
- 成熟度：2,180★，最後 push 2026-12-13。

### 2.7 Paradev（前身 Superset）

- 改名："Paradev was previously named Superset, so `superset` still works as an alias."（[README](https://github.com/superset-sh/superset)）
- 支援的 agent：22 個，含 Claude Code、Codex、Gemini CLI（要手動加入）、Copilot、Antigravity、OpenCode、Cursor Agent（[AI Agents](https://docs.paradev.com/agent-integration)，12-17 補查）。
- **自己的 MCP server、CLI、skills**："Our CLI, MCP server, and skills let agents drive the entire app and orchestrate other agents." Agent 可以建立 workspace、啟動 agent、讀其他 agent 的終端機輸出（README › CLI, SDK, and MCP server）。
- **寫入原生設定**（12-17 補查，[Plugins overview](https://docs.paradev.com/plugins/overview)）：
  - 安裝 plugin 時，Paradev 把它的 MCP server 寫進各 agent 自己的設定檔。
  - Claude Code：寫入 `~/.claude.json` 的使用者層 `mcpServers`，並記錄在 `~/.paradev/plugins/mcp-ledger.json`。
  - Codex：寫入 `~/.codex/config.toml`，放在 `# >>> superset managed mcp servers >>>` 標記區塊內。
  - Skills：寫入 `~/.claude/skills/paradev/`（Claude Code）與 `~/.agents/skills/`（Codex、Kimi、Vibe、Grok）。
  - 支援表：MCP 只給 Claude Code 與 Codex。Skills 另給 Kimi、Vibe、Grok。「Other agents」兩者都沒有。
  - 同名時使用者自己的設定優先。移除 plugin 時刪掉 Paradev 寫的項目。OAuth token 不寫入這些檔，設定指向 Paradev 的 proxy。
- **交接**（12-17 補查，[Agent Sessions & Forking](https://docs.paradev.com/agent-sessions)）：
  - 「Continue with another agent」開一個新 agent 的 session，prompt 含原終端機最後 36,000 字元的 context，標成唯讀歷史。
  - Prompt 要求先看 `git status` 與檔案，因為「the workspace, not the transcript, is the source of truth」。
  - 對 Claude Code 與 Codex，Paradev 盡量讀 agent 自己存的對話。其他 agent 讀終端機的輸出串流。
  - 文件警告：Paradev 只移除終端機控制碼，「does not redact anything」。
  - `paradev agents read` 可讀 Claude Code 與 Codex 存的 transcript，其他 agent 會失敗。
- **Diff 回饋**：在 diff viewer 選取行，把意見送給 agent。
- 指令檔、記憶：文件沒有記載。
- 平台：macOS、Linux（experimental）、iOS、Android。**Windows："not yet available"**。
- 價格：Automations 需要 Pro。Cloud workspaces 包含在 Team 與 Ultra（README）。
- 授權與成熟度：MIT。17,406★，最後 push 2026-12-14。

### 2.8 Emdash Classic（`generalaction/emdash`）

- 改名：README 標題是「Emdash Classic」。結尾指向另一個面向團隊的產品 Emdash（[README](https://github.com/generalaction/emdash)）。
- 支援的 agent：README 列出 Claude Code、Codex、Cursor、OpenCode、Amp、Devin、Qwen Code、Droid、GitHub Copilot。
- emdash.com 的 Providers 文件列出 35 個 CLI，含 Antigravity（`agy`）與 GitHub Copilot（`copilot`），沒有 Gemini CLI（[Providers](https://emdash.com/docs/providers)，12-17 補查）。這份文件對應 Classic 還是新版 Emdash，本檔無法判斷。
- Providers 文件沒有描述跨 agent 共用或交接。Resume 只回到同一個 agent 的 session（同頁）。
- **寫入原生設定**："For agents that support lifecycle hooks, the app adds marked entries to the agent's user config." 用途是狀態、通知、resume。
- **任務狀態**：可以把 Linear、GitHub、Jira、GitLab、Asana 等的 issue 送進 agent。
- **資料位置**："It stores app state in a local SQLite database and does not send your code or chats to Emdash servers."
- 指令檔、skills、MCP、記憶：README 沒有記載。
- 平台與授權：macOS、Windows、Linux。Apache-2.0。YC W26。6,371★。

### 2.9 AionUi（`iOfficeAI/AionUi`）

- 支援的 agent：內建 agent，加上 Claude Code、Codex、Qwen Code、Gemini CLI、GitHub Copilot、Antigravity 等 20 多個（[README](https://github.com/iOfficeAI/AionUi)）。外部 agent 經由 ACP 連接。
- **MCP**："MCP Unified Management — manage MCP tools in one place; AionUi injects or syncs compatible transports according to each agent's capabilities."
  - 刪除 server 時會「cleans up compatible synchronized configurations」，但「Agents that manage MCP independently may still require cleanup in their own configuration」（[MCP Configuration Guide](https://github.com/iOfficeAI/AionUi/wiki/MCP-Configuration-Guide)，12-17 補查）。
  - 可以一鍵從 Claude Code、Qwen Code、Codex、Gemini CLI、Cursor 的 MCP 設定匯入（同頁）。
  - 寫入哪些檔、或經由 ACP 傳遞：文件沒有記載。
- **Team Mode**：Leader agent 經由內建的 Team MCP Server 把子任務派給 Teammate。Teammate 用 async mailbox 回報，寫入共用的 task board。所有 agent 讀寫同一個資料夾。Team Mode 的後端是 Claude Code、Codex、Gemini、Snow CLI、Aion CLI，以及支援 `mcpCapabilities.stdio` 的 ACP agent。
- **Skills**：三層（內建、自訂、extension），每個對話可開關。是否傳給外部 CLI：README 沒有記載。
- **資料位置**："All data is stored locally in a SQLite database. Nothing is uploaded to any server."
- 平台與授權：Windows 10+、macOS、Linux。Apache-2.0。
- 成熟度：34,841★。最後 push 2026-11-05。最新 release `v2.2.2`（2026-09-09）。

### 2.10 agent-deck（補充 `08` D1）

- `08` D1 已經記錄 session send、handoff、conductor。本節只補 context 共用的細節。
- **MCP**：在 `~/.config/agent-deck/config.toml` 定義一次，再逐 session 開關（[sessions guide](https://github.com/asheshgoplani/agent-deck/blob/main/docs/guide/sessions.md)）。宣告式的 `mcps` 會附加到 session 的本機 `.mcp.json`（[config reference](https://github.com/asheshgoplani/agent-deck/blob/main/skills/agent-deck/references/config-reference.md)）。OAuth 表「applies to Claude sessions only; Codex, Cursor and OpenCode MCP configs ignore it」（同頁）。所以 agent-deck 也會為這三個工具產生 MCP 設定（推論）。
- **MCP 程序共用**：`[mcp_pool]` 用 Unix socket 讓多個 session 共用同一個 MCP 程序。
- **Skills**：只限 Claude。從 `~/.config/agent-deck/skills/pool` 挑選，寫入 `.agent-deck/skills.toml`，再複製到 `.claude/skills`（sessions guide）。
- **Session 搜尋**：`G` 開啟「Recall search across every conversation on this machine」。
- 四個目標工具都列出。Copilot CLI 重啟後不能 resume。Windows 只能用 WSL（[README](https://github.com/asheshgoplani/agent-deck)）。

### 2.11 Maestro（`RunMaestro/Maestro`）

- 支援的 agent：Claude Code、OpenAI Codex、OpenCode、Factory Droid、Copilot-CLI（beta）、Qwen3 Coder（beta）、Oh My Pi（beta）。Gemini CLI 是「may be added in future releases」（[README](https://github.com/RunMaestro/Maestro)）。
- **設定不共用**："Maestro is a pass-through to your AI provider. Whatever MCP tools, skills, permissions, or authentication you have configured in Claude Code, Codex, or OpenCode works identically in Maestro."
- **注入 prompt**：Cross-Agent Mentions。在對話中 `@another-agent`，Maestro「forwards the relevant slice of your conversation」給另一個 agent，再把回覆串流回來。
- **Group Chat**：指定一個 agent 當 moderator，由它把問題轉給其他 agent，多輪後產生總結。
- **任務狀態**：Auto Run 依 Markdown checklist 逐項執行，每項一個新 session。
- 平台與授權：跨平台桌面 app。AGPL-3.0。3,682★。

### 2.12 Rove（`Sma1lboy/rove`）

- 定位："an agentic development environment (ADE) for your terminal"（[README](https://github.com/Sma1lboy/rove)）。終端機、桌面 app、瀏覽器、手機連到同一個本機 Rove。
- 支援的 engine：Claude Code、Codex、GitHub Copilot、Antigravity、Gemini CLI、Cursor Agent、OpenCode 等。Claude Code、Codex、Copilot 有「History」欄；Antigravity 與 Gemini CLI 是「Binary only」，狀態靠讀畫面（[ENGINES.md](https://github.com/Sma1lboy/rove/blob/main/docs/ENGINES.md)）。
- **交接**：手動換 engine，或在用量用完時自動換。新 engine 收到的 brief 含「your last request, recent conversation and the transcript path」。文件提醒「Only list engines you trust with that content」。
- **Agent 互相派工**：`rove api add` 把工作交給另一個 agent，報告回到原本的分頁。
- **Skills**：同一個 engine 的不同帳號 profile 之間，會 symlink 預設設定目錄的 `skills/`、`plugins/`（ENGINES.md）。這不是跨 engine 共用。
- **任務狀態**：Kanban 模組，agent 可以用 `rove api issue-*` 建立與移動卡片。
- 平台：macOS、Linux、Windows。原生 Windows 需要 Node.js 與 Git for Windows 的 Git Bash（README › Install）。
- 授權與成熟度：MIT。201★，最後 push 2026-12-13。

### 2.13 其他產品（簡述）

| 產品 | 狀態（2026-12-14） | 和 context 共用有關的事實 | 來源 |
|---|---|---|---|
| cmux（`manaflow-ai/cmux`） | 29,176★；GPL；**只有 macOS** | 有 session restore。hooks 的 session 對照存在 `~/.cmuxterm/`，供 agent resume。沒有記載跨 agent 的 context 共用 | [README](https://github.com/manaflow-ai/cmux) |
| Wave Terminal | 22,824★；Apache-2.0；含 Windows | 主打自己的 Wave AI（自備 API key）。`wsh` 可在終端機 session 之間分享資料。沒有記載對 agent CLI 的整合 | [README](https://github.com/wavetermdev/waveterm) |
| Cherry Studio | 54,402★；AGPL-3.0，另有商業授權；含 Windows | 自己的 agents 可用 Skills 與 MCP，知識庫在本機。README 沒有提到代管 Claude Code、Codex 等 CLI | [README](https://github.com/CherryHQ/cherry-studio) |
| Happy（`slopus/happy`） | 25,072★；MIT；桌面版含 Windows | 支援 Claude、Codex、Grok。Gemini 經由 Antigravity。ACP agent 可接入。手機端端對端加密 | [README](https://github.com/slopus/happy) |
| Sculptor（Imbue） | 290★ | 內建 Claude Code 與 Pi harness，也能跑任意終端機 agent。內建一組 workflow skills | [README](https://github.com/imbue-ai/sculptor) |
| Omnara | 3,492★；Apache-2.0 | **已轉型**：現在是「open-source managed agent platform」，自稱 Claude Managed Agents 的替代品。有自己的 memory stores、skills、MCP | [README](https://github.com/omnara-ai/omnara) |
| opcode（前身 Claudia） | 22,498★；最後 push 2026-11-06 | 描述只提到 Claude Code | [repo](https://github.com/winfunc/opcode) |
| vibe-kanban | 母公司 2026-04 結束營運，社群維護 | 見 `08` D6 | `08` |
| Microsoft Intelligent Terminal | 實驗性，Windows Terminal 的開源 fork | 安裝後 Copilot CLI 與 Claude 自動出現在新分頁選單。支援任何 ACP agent。側欄可搜尋最近的 agent session。跨 agent 共用：文件沒有記載 | [產品頁](https://developer.microsoft.com/en-us/windows/intelligent-terminal) |

搜尋時還看到 Tessera、T3 Code、CoDes、1Code、RunJam、Clay Studio 等同類產品。本檔沒有打開它們的 repo（第三方／未驗證）。

### 2.14 Herdr（`herdrdev/herdr`）

這一節是彙整階段補充，資料都在 2026-12-17 查證。

**身分。**

- 給 coding agent 用的終端機工具。背景 server 持有終端機，關掉視窗後 agent 繼續跑（[README](https://github.com/herdrdev/herdr)）。
- 55,727★、4,491 forks。Apache-2.0。Rust。建立於 2026-03-27。最新 release 是 `v0.9.5`（2026-10-14）。
- Windows 原生支援，官方寫「generally available」（[Windows](https://herdr.dev/docs/windows-beta/)）。
- 同組織另有桌面 app `herdrdev/herdr-app`（4,206★）。

**它跑哪些 agent。** 四個目標工具都在官方清單內：Claude Code、Codex、GitHub Copilot CLI、Antigravity CLI（[Agents](https://herdr.dev/docs/agents/)）。官方說它不包裝也不取代 agent，它只持有 agent 的終端機。

**它在 agent 之間共用什麼。**

| 項目 | 共用嗎 | 怎麼做 |
|---|---|---|
| 終端機輸出 | 是 | 一個 agent 可以用 `herdr` CLI 讀另一個 agent 的畫面輸出（[Agent automation](https://herdr.dev/docs/agent-automation/)） |
| 互相下指令 | 是 | agent 可以開新的 pane、啟動另一個 agent、送 prompt、等它完成或卡住 |
| Skills | 部分 | 只提供一個自家 skill，教 agent 操作 Herdr。安裝指令是 `npx skills add herdrdev/herdr --skill herdr -g`（[Agent skill](https://herdr.dev/docs/agent-skill/)） |
| Session 歷史 | 部分 | server 重啟後，讓每個 agent 接回自己原本的 session。沒有跨 agent 搬移（[Session state](https://herdr.dev/docs/session-state/)） |
| 指令檔、MCP 設定、記憶 | 文件沒有記載 | 讀過的頁面用關鍵字搜尋，沒有找到 |

**它寫進各 agent 設定的東西。** `herdr integration install <agent>` 會安裝一個 hook。用途是回報 session 編號，不是共用 context（[Integrations](https://herdr.dev/docs/integrations/)）。

| agent | 寫入的位置 |
|---|---|
| Claude Code | `~/.claude/hooks/`、`~/.claude/settings.json` |
| Codex | `~/.codex/herdr-agent-state.sh`、`hooks.json`，並在 `config.toml` 開啟 `[features] hooks = true` |
| Copilot CLI | `~/.copilot/hooks/`、`~/.copilot/settings.json` |
| `agy` | `~/.gemini/config/hooks/`、`~/.gemini/config/hooks.json` |

注意：文件中的「live handoff」指的是替換 Herdr server 時不中斷程序。它不是 agent 之間的 context 交接。

## 3. 平台廠商自己的跨表面 context

### 3.1 GitHub

**第三方 coding agent（Claude、Codex 在 GitHub 上執行）。**

- 支援的 agent：Anthropic Claude（使用 Claude Agent SDK）與 OpenAI Codex（使用 Codex SDK）。狀態是 public preview（[About third-party coding agents](https://docs.github.com/en/copilot/concepts/agent-capabilities/about-agents/about-third-party-coding-agents)）。
- 使用位置：repo 的 Agents 分頁（`github.com/OWNER/REPO/agents`）、指派 issue、在 PR 留言 `@AGENT_NAME`、GitHub Mobile、VS Code。
- 它們收到哪些 context：這頁沒有提到 `AGENTS.md`、`copilot-instructions.md`、組織指令、Copilot Memory、Spaces、MCP。**文件沒有記載。**
- 管理位置（12-17 補查）：文件稱為「agents panel」與 repo 的「Agents」分頁。「Agent HQ」「mission control」這兩個名稱沒有出現。文件寫「Steering is not available for third-party coding agents」（[Manage and track agents](https://docs.github.com/en/copilot/how-tos/copilot-on-github/use-copilot-agents/manage-and-track-agents)）。

**Copilot Memory。**

- 使用的表面：GitHub Copilot app、Copilot CLI、Copilot Chat、VS Code、code review、cloud agent、Agentic Autofix、Mobile、Slack、Microsoft Teams（[Copilot Memory](https://docs.github.com/en/copilot/concepts/prompting-and-context/copilot-memory)）。
- 第三方 agent 是否讀寫 Copilot Memory：文件沒有記載。
- Copilot app 專案裡的「Memory」設定是另一個功能，和 Copilot Memory 無關（同頁）。
- 記憶的儲存與 CLI 指令見 `04` §5.1。

**自訂指令。**

- Copilot CLI 支援 repo 全域、路徑指定、agent 指令（`AGENTS.md`、`CLAUDE.md`、`GEMINI.md`）、個人指令。**不支援組織指令**（[custom instructions support](https://docs.github.com/en/copilot/reference/custom-instructions-support)）。
- Copilot cloud agent 支援 repo 全域、路徑指定、agent 指令、組織指令。不支援個人指令（同頁）。
- 這頁沒有第三方 agent 的欄位。

**Copilot Spaces。**

- 內容：repo、程式碼、PR、issue、筆記、圖片、上傳檔案（[Spaces](https://docs.github.com/en/copilot/concepts/context/spaces)）。
- 使用位置：github.com 的 Copilot Chat；IDE 經由 GitHub MCP server。Copilot CLI：文件沒有記載。
- GitHub MCP server 有 `copilot_spaces` toolset，提供 `get_copilot_space`、`list_copilot_spaces`。它**不在**預設 toolset（`context`、`repos`、`issues`、`pull_requests`、`users`）內（[github-mcp-server README](https://github.com/github/github-mcp-server)）。
- 推論：任何 MCP client（Claude Code、Codex、`agy`）只要執行 GitHub MCP server 並開啟這個 toolset，就能唯讀 Spaces。Copilot CLI 也能用 `--add-github-mcp-toolset` 開啟（`04` §6.4）。都沒有實測。

### 3.2 Anthropic

| 項目 | 共用範圍 | 來源 |
|---|---|---|
| Connectors（遠端 MCP） | 在 claude.ai 加的 connector，會自動出現在用 claude.ai 帳號登入的 Claude Code。用 API key、Bedrock 等登入時不載入 | [Claude Code MCP › Use MCP servers from claude.ai](https://code.claude.com/docs/en/mcp#use-mcp-servers-from-claude-ai) |
| Connectors（反向） | `claude mcp add --web` 把 server 加到 claude.ai 帳號，不改 Claude Code 的設定 | 同上 |
| Anthropic 代管的 connector | Microsoft 365、Gmail、Google Calendar 不支援從 Claude Code 做本機 OAuth，因為上游只接受 claude.ai 的 redirect URL | 同上 |
| Skills（平台文件） | 「Custom Skills do not sync across surfaces」。claude.ai、API、Claude Code 各自上傳。API 的 skills 是 workspace 共用 | [Agent Skills overview › Cross-surface availability](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview) |
| Skills（Claude Code 文件） | 用 claude.ai 帳號登入時，Claude Code 會載入該帳號啟用的 skills，下載到 `~/.claude/skills/synced/` | [Claude Code skills](https://code.claude.com/docs/en/skills)；`01` §3.1 |
| Desktop 的 Code 分頁與 CLI | 本機 session 讀同一組檔案：`CLAUDE.md`、`~/.claude.json` 與 `.mcp.json` 的 MCP、hooks、skills、settings | [Desktop › Shared configuration](https://code.claude.com/docs/en/desktop) |
| Desktop 聊天 app 的 MCP | `claude_desktop_config.json` 的 server 也會載入 Code 分頁的本機 session | 同上 |
| Auto memory | "Auto memory is machine-local... Files are not shared across machines or cloud environments." | [Claude Code memory](https://code.claude.com/docs/en/memory) |
| Projects（新版，public beta） | 一個 project 內的多個 cloud thread「share repositories, instructions, and memory」。入口在 claude.ai/code、Desktop 的 Code 分頁、手機 app | [Projects](https://code.claude.com/docs/en/claude-projects)（12-17 補查） |
| Projects 讀什麼 | 每個 repo 的 `CLAUDE.md`、claude.ai 帳號的 connectors。不讀 repo 的 `.mcp.json` 與 `.claude/settings.json` 的 hooks、權限、`env` | 同上 |
| Projects 與本機 | 「Cloud threads don't pick up anything from the Claude Code setup on your own machine.」 | 同上 |
| claude.ai 聊天 → Projects | 可以把 claude.ai 的聊天或 cloud session「Move to project」，以 thread 繼續。舊版 claude.ai 與 Cowork 的 project 稱為「Classic projects」 | 同上 |
| claude.ai 的聊天記憶 → 本機 Claude Code | 讀過的頁面沒有記載 | — |
| 其他廠商的 agent | 都沒有讀取上述任何一項的官方路徑 | 文件沒有記載 |

- 上表兩列 Skills 的說法互相矛盾。平台文件說不同步，Claude Code 文件說會下載。差別可能在「上傳」與「啟用」的定義，文件沒有說明。

### 3.3 OpenAI

| 項目 | 共用範圍 | 來源 |
|---|---|---|
| Memories | "ChatGPT web uses ChatGPT memory, while local Codex clients use a separate local memory store and controls." IDE 擴充用所連 Codex host 的本機記憶 | [Memories](https://learn.chatgpt.com/docs/customization/memories) |
| Computer History | macOS 桌面功能。把允許的 app 與網站活動變成記憶，ChatGPT 與 Codex 都能參考 | 同上 |
| Skills | 獨立的 skills 可用於 ChatGPT 桌面 app、Codex CLI、IDE 擴充。包在 plugin 裡的 skills 也可用於 ChatGPT 網頁、桌面、手機 | [Build skills](https://learn.chatgpt.com/docs/build-skills) |
| Plugins 與 connectors | "Plugins distribute reusable skills and connectors through the universal plugin directory shared by ChatGPT and Codex." 範圍含 Codex CLI | 同上 |
| 匯入（跨廠商） | 桌面 app 可從 Claude Code、Claude Cowork、Cursor 匯入。可開啟自動更新，「keep imported work in sync with the original agent」 | [Import](https://learn.chatgpt.com/docs/import) |
| 匯入（CLI） | Codex CLI 可從 Claude Code 或 Cursor 匯入，最多 50 個 30 天內的對話。CLI 頁面沒有自動更新 | 同上；`02` §7.3 |
| Cloud environments | 可以發布可重用的環境。Enterprise workspace 的成員選用已發布的環境 | [Codex Cloud](https://learn.chatgpt.com/docs/cloud) |

- OpenAI 的 Codex 文件已搬到 `learn.chatgpt.com/docs`。文件把桌面產品稱為「ChatGPT desktop app」，Codex 在其中執行（同上各頁）。

### 3.4 Google

- Antigravity App、`agy` CLI、IDE extensions 共用登入，也讀同一組 `.agents/` 與 `~/.gemini/config/`。只有 CLI 的終端機偏好與額外的 CLI skill 目錄不共用（`03` §0，來源是 Google 的 choosing-a-surface 頁）。
- Gemini CLI 不讀 `~/.gemini/config/` 的規則。消費者版 Gemini CLI 在 2026-06-18 移到 Antigravity CLI（`03` §0）。
- 自動記憶：沒有。`/learn` 經使用者核准後寫入 Markdown 規則或 skill（`03` §1、§5）。
- Jules：「automatically looks for a file named AGENTS.md in the root of your repository」。另有環境設定 script。Jules 是「experimental coding agent」（[Jules docs](https://jules.google/docs/)）。記憶、MCP、skills：該頁沒有記載。
- Gemini app 與 Antigravity 之間的共用：本次沒有查到官方文件。

### 3.5 對照：Cursor 與 Windsurf

- **Cursor**：`cursor.com/docs/context/rules` 在 2026-12-14 以 HTTP 308 轉址到 `docs.grok.com/build/agents-window/rules`。
  - 該頁的產品名稱是「Grok Build」，但仍使用 `.cursor/rules` 路徑。Team Rules 由「Grok Dashboard」管理，限 Team 與 Enterprise 方案，優先序是 Team、Project、User（[Rules](https://docs.grok.com/build/agents-window/rules)）。
  - 終端機介面另讀 `.grok/rules/`、`.cursor/rules/`、`.claude/rules/` 與 `AGENTS.md`。這頁沒有提到 Memories。
- **Windsurf**：`docs.windsurf.com/windsurf/cascade/memories` 轉址到 `docs.devin.ai/desktop/cascade/memories`。
  - 該頁描述「Devin Desktop」。它讀 `AGENTS.md`、`AGENT.md`、`AGENTS.local.md`、`.devin/global_rules.md`、`.devin/rules/*.md`。預設匯入舊的 `.windsurf/rules/*.md` 與 `.windsurfrules`（[Devin Desktop memories 頁](https://docs.devin.ai/desktop/cascade/memories)）。
  - 企業管理員在團隊設定的「MCP & ACP」管理 MCP registry。這頁沒有描述 Memories 本身。
- 兩家的收購或合併關係，本檔沒有查證，只記錄觀察到的轉址。

## 4. 矩陣

- 欄位意思：是＝官方文件或原始碼明確支援；部分＝只限某些 agent 或某個方向；否＝明確不做；文件沒有記載＝讀過的頁面沒提。
- 「四個目標工具」欄列出產品明確支援的目標工具。
- 每一格的依據在 §1–§3 對應的段落。

| 產品 | 指令檔 | Skills | MCP 設定 | 記憶或筆記 | Session 歷史 | 任務狀態 | 四個目標工具 | Windows |
|---|---|---|---|---|---|---|---|---|
| Better Agent Terminal | 否 | 否 | 部分（只核准 Claude 的 `.mcp.json`） | 部分（snippets） | 部分（Claude → Codex 交接） | 否 | Claude Code、Codex | 是 |
| Herdr（12-17 補充） | 文件沒有記載 | 部分（只有自家的操作 skill） | 文件沒有記載 | 文件沒有記載 | 部分（同一 agent 接回自己的 session；可讀其他 agent 的畫面輸出） | 否（只顯示 working、blocked、idle 狀態） | 四個都列出 | 是 |
| Tutti | 文件沒有記載 | 部分（注入自己的 skill） | 否 | 文件沒有記載 | 是（`@` 其他 agent 的對話） | 是 | Claude Code、Codex | 是 |
| Warp | 文件沒有記載 | 部分（雲端執行時寫入 Claude、Codex 目錄） | 否（反向讀取給自家 agent） | 否 | 否 | 否 | 四個都列出 | 是 |
| Zed | 文件沒有記載 | 否 | 部分（可能經 ACP 轉送） | 否 | 部分（匯入 thread） | 否 | Claude、Codex、Copilot；`agy` 見 `03` | 文件沒有記載 |
| Conductor | 文件沒有記載 | 文件沒有記載 | 文件沒有記載 | 部分（`.context` 資料夾） | 文件沒有記載 | 部分（每任務一個 workspace） | Claude Code、Codex、Antigravity | 文件沒有記載 |
| Nimbalyst | 文件沒有記載 | 文件沒有記載 | 部分（自家設定與工具） | 部分（Markdown 檔；tracker 在本機資料庫） | 部分（kanban、匯入 Claude） | 是 | Claude Code、Codex、Copilot（alpha） | 是 |
| Paradev | 文件沒有記載 | 部分（寫入 Claude 與 `~/.agents/skills/`） | 部分（寫入 Claude、Codex 原生設定） | 文件沒有記載 | 是（交接給任一 agent；讀 Claude、Codex transcript） | 部分 | 四個都列出 | 否 |
| Emdash Classic | 文件沒有記載 | 文件沒有記載 | 文件沒有記載 | 否 | 部分（hooks 支援同一 agent 的 resume） | 是（外部 issue 送入） | README：Claude Code、Codex、Copilot；emdash.com 文件另列 `agy` | 是 |
| AionUi | 文件沒有記載 | 部分（只在自家對話） | 部分（注入或同步；寫入位置文件沒有記載） | 文件沒有記載 | 否 | 部分（Team Mode） | 四個都列出 | 是 |
| agent-deck | 否 | 部分（只限 Claude） | 部分（Claude、Codex 等） | 否 | 部分（Claude → Codex prompt） | 否 | 四個都列出 | 部分（WSL） |
| Maestro | 否 | 否 | 否 | 否 | 部分（mention 轉送片段） | 部分（Auto Run） | Claude Code、Codex、Copilot（beta） | 是 |
| Rove | 文件沒有記載 | 部分（同 engine 內） | 文件沒有記載 | 否 | 是（handoff brief） | 部分（Kanban） | 四個都列出 | 是 |
| GitHub（Copilot 與第三方 agent） | 部分（組織指令只給 cloud agent） | 文件沒有記載 | 部分（Spaces 經 MCP，推論） | 是（Copilot 表面之間） | 文件沒有記載 | 部分（issue 指派給 agent） | Copilot CLI；Claude、Codex 只在 GitHub 上 | 文件沒有記載 |
| Anthropic 各表面 | 部分（Desktop 與 CLI；Projects 的指令） | 部分（claude.ai → Claude Code） | 是（connectors） | 部分（只在 Projects 的 cloud thread 之間） | 部分（聊天可移入 Project） | 否 | Claude Code | 是（Desktop 有 WSL 文件） |
| OpenAI 各表面 | 文件沒有記載 | 是 | 部分（經 plugins） | 部分（本機表面共用，網頁分開） | 部分（從 Claude Code 匯入並同步） | 文件沒有記載 | Codex CLI | 是（有 Windows 桌面 app 文件） |
| Google 各表面 | 是（`03` §0） | 是（`03` §0） | 部分（見 `03` §6） | 否 | 文件沒有記載 | 文件沒有記載 | `agy` | 文件沒有記載 |

## 5. 取捨（事實）

### 5.1 Context 存成產品自己的格式

| 產品 | 存放位置與格式 | 來源 |
|---|---|---|
| Better Agent Terminal | Windows：`%APPDATA%/better-agent-terminal/`。app 狀態與 snippets 是 Rust 管理的 JSON。session 用各 agent 自己的 transcript | §1.1 |
| Tutti | `~/.tutti`，SQLite。VM 版的工作狀態在雲端 Room | §2.2 |
| Emdash Classic、AionUi | 本機 SQLite | §2.8、§2.9 |
| Nimbalyst | README 說是磁碟上的一般檔案。`nim` 文件說 tracker 在本機資料庫。Teams 經由 `wss://sync.nimbalyst.com` 同步 | §2.6 |
| Paradev | Plugin 的 MCP 與 skills 寫進 Claude、Codex 的原生設定。紀錄在 `~/.paradev/plugins/` | §2.7 |
| Conductor | `.context` 資料夾，在 workspace 內，不 commit | §2.5 |
| Warp、agent-deck | Warp Drive 或 `~/.agents/AGENTS.md`；`~/.config/agent-deck/` | §2.3、§2.10 |

### 5.2 停用產品後 context 會怎樣

- 留在 repo 或一般檔案的 context 仍然可用。例如 Nimbalyst 的 Markdown、Conductor 的 `.context`、BAT 的交接快照 JSONL（§2.6、§2.5、§1.1）。
- 留在產品資料庫的 context 只有產品的 UI 讀得到。例如 Emdash 與 AionUi 的 SQLite、Tutti 的 `~/.tutti`（§2.8、§2.9、§2.2）。
- Tutti 的 `@` 引用要透過 `tutti` CLI 與 daemon 解析。文件規定「Resolution goes through daemon services」，呼叫端不得自行重組路徑（[agent-reference-mention-resolution.md](https://github.com/tutti-os/tutti/blob/main/docs/architecture/agent-reference-mention-resolution.md)）。推論：離開 Tutti 後，舊對話裡的引用無法解析。
- 前例：vibe-kanban 的母公司結束營運，雲端的 issues 與 comments 在 30 天後下線，本機 workspace 繼續可用（`08` D6）。
- 前例：改名與轉型。Superset 改名 Paradev，保留 `superset` 別名（§2.7）。Crystal 被 Nimbalyst 取代（`08` D5）。Omnara 從 agent 遠端介面改成 managed agent 平台（§2.13）。

### 5.3 產品外的 agent 讀不讀得到

- 寫入原生設定的產品，留下的設定在產品外仍然生效。例如 BAT 寫的 `enableAllProjectMcpServers: true`、agent-deck 寫的 `.mcp.json` 與 `.claude/skills`、Emdash 寫的 hooks（§1.1、§2.10、§2.8）。
- Paradev 寫進 Claude Code、Codex 的 MCP 項目指向 Paradev 的 proxy，OAuth token 留在 Paradev（§2.7）。推論：停用 Paradev 後，這些項目還在設定檔裡，但連不上。移除 plugin 時 Paradev 會刪掉自己寫的項目。
- Paradev 在 Codex 設定裡的標記區塊仍寫「superset」，是改名前的名稱（§2.7）。
- Emdash 的 hooks「do nothing outside sessions started in the app」（§2.8）。
- 注入 prompt 的產品，內容只存在於那一次對話。之後在產品外啟動的 agent 不會再收到（推論）。
- GitHub 上的 Claude、Codex agent 是否讀 repo 的指令檔：文件沒有記載（§3.1）。

### 5.4 隱私與資料位置

- Emdash：不把程式碼或對話送到 Emdash 的伺服器。遙測可以用 `TELEMETRY_ENABLED=false` 關閉（§2.8）。
- AionUi：「Nothing is uploaded to any server.」（§2.9）
- Tutti · VM：Room 的工作狀態在雲端。README 說分享範圍只限同一個 Room（§2.2）。
- Rove：自動交接會把最近對話與 transcript 路徑交給下一個 engine。文件要求只列出信任的 engine（§2.12）。
- Paradev：交接把最多 36,000 字元的終端機內容送到目標 agent 的供應商，而且不遮蔽 secret（§2.7）。
- BAT：遠端 server 的 token 可以完全控制 host，包括執行指令與讀檔（§1.1）。
- BAT 的交接快照會遮蔽常見的 secret 欄位。遮蔽靠規則比對，不保證完整（[`transfer-redaction.mjs`](https://github.com/tony1223/better-agent-terminal/blob/main/shared/transfer-redaction.mjs)）。
- Warp：團隊分享 MCP 時會把 `env` 的敏感值換成變數（§2.3）。
- Copilot Memory 存在 GitHub 伺服器，沒有本機檔（`04` §5.1）。

### 5.5 Agent CLI 改版時的破壞風險

- BAT 隨附固定版本的 Claude Agent SDK 與 Codex runtime。release 會跟著升級，例如 `v3.2.20` 把隨附的 Codex CLI 升到 0.177.3。遠端模式需要同步更新 `bat-server`（[release v3.2.20](https://github.com/tony1223/better-agent-terminal/releases/tag/v3.2.20)、[v3.2.19-pre.1](https://github.com/tony1223/better-agent-terminal/releases/tag/v3.2.19-pre.1)）。
- BAT 的交接依賴 Claude transcript 的 JSONL 欄位，例如 `uuid`、`parentUuid`、`message.content`。Anthropic 說 transcript 是會改變的內部格式（`01` §7.1）。
- Tutti 有一份 ADR 處理 Codex 協定釘版與來源漂移（[ADR 0002](https://github.com/tutti-os/tutti/blob/main/docs/adr/0002-codexproto-pinning-source-drift.md)，只看到標題）。
- 沒有 hooks 的 agent 只能靠讀畫面判斷狀態。agent-deck 對 `agy` 與 Copilot CLI、Rove 對 Antigravity 與 Gemini CLI 都是這種情況（§2.10、§2.12）。
- `agy` 會在執行時自動更新，呼叫它的工具無法假設版本固定（README「Session 與互相呼叫」）。

## 對既有研究檔的更正

1. **`README.md`「Session 與互相呼叫」的第一個條列**寫「官方匯入全部是一次性複製。沒有任何一個會持續同步。」
   - OpenAI 文件說 ChatGPT 桌面 app 的匯入可以開啟自動更新，「keep imported work in sync with the original agent」（[Import](https://learn.chatgpt.com/docs/import)）。
   - `02` §1 已經寫了「只有桌面 app 有 auto-sync」。README 的彙整和 `02` 不一致。
   - Codex CLI 的 `/import` 仍是一次性複製。
2. **`08` D3 Conductor** 寫「隔離是否靠 git worktree … docs 首頁都沒寫（未確認）」。
   - 現在的文件寫「Conductor creates these separate checkouts with Git worktrees」（[Workspaces and branches](https://www.conductor.build/docs/concepts/workspaces-and-branches)）。
3. **`08` D1 agent-deck** 寫「每個 session 可設定 git worktree、MCP、skills」。
   - 補充：skills manager 只支援 Claude session，寫入 `.claude/skills`（§2.10）。

## 未確認／待查

1. （已解決）「render」指 Herdr，使用者在 2026-12-17 確認。
2. BAT 的「Transfer to Codex」按鈕在 `v3.2.21` 安裝版中是否可見。本檔只讀了 `main` 分支的原始碼。相關 commit 在 2026-09，早於之後的 release（推論會包含）。
3. Warp 的授權、Warp Rules 是否送給第三方 agent，以及本機 session 是否也把 skills 寫進 Claude、Codex 的目錄。
4. Conductor 的價格、授權、是否開源、Windows 支援。官網與文件都沒寫。
5. Zed 的 rules 文件頁（`zed.dev/docs/ai/rules` 與 `.html` 都回傳 404），以及 Zed 在 Windows 的官方支援狀態。
6. Nimbalyst 的 tracker 工具是經由 MCP 還是其他方式交給各 agent。
7. GitHub 上的 Claude、Codex agent 讀不讀 repo 與組織的指令檔、Copilot Memory。
8. Copilot CLI 開啟 `copilot_spaces` toolset 後能否讀 Spaces。沒有實測。
9. claude.ai 的聊天記憶是否進入本機 Claude Code。Anthropic 兩份 skills 文件說法不一致的原因。
10. Gemini app 與 Antigravity 之間是否共用任何 context。本次沒有查。
11. Cursor 文件轉址到 `docs.grok.com`、Windsurf 文件轉址到 `docs.devin.ai` 的原因（收購、合併或改名）。
12. Tutti、AionUi、Maestro、Rove、Paradev 寫入原生設定的實際行為。全部沒有實測，也沒有在 Windows 上試。
13. AionUi 的 MCP 同步寫入哪些檔，或經由 ACP 傳遞。emdash.com 的 Providers 文件是否適用 Emdash Classic。
14. 搜尋時看到的 Tessera、T3 Code、CoDes、1Code、RunJam、Clay Studio 沒有逐一查證。Herdr 的 plugin 市集內容也沒有查。
15. 2026-12-14 起本 session 的網路搜尋額度用完。12-17 補查只抓取已知網址，沒有再做搜尋。

## 來源

**使用者提到的產品**

- Better Agent Terminal：https://github.com/tony1223/better-agent-terminal （README、releases、commit 紀錄）
- BAT 原始碼：`renderer/src/utils/agent-context-transfer.ts`、`renderer/src/components/ClaudeAgentPanel.tsx`、`node-sidecar/src/lib/transcript-transfer.mjs`、`node-sidecar/src/handlers/claude-mcp.mjs`、`node-sidecar/src/lib/skills.mjs`、`shared/transfer-redaction.mjs`
- Herdr（12-17）：https://github.com/herdrdev/herdr 、https://herdr.dev/docs/agents/ 、https://herdr.dev/docs/agent-skill/ 、https://herdr.dev/docs/agent-automation/ 、https://herdr.dev/docs/integrations/ 、https://herdr.dev/docs/session-state/ 、https://herdr.dev/docs/windows-beta/
- Render：https://render.com/agents 、https://github.com/render-oss/skills
- Rove：https://github.com/Sma1lboy/rove 、https://github.com/Sma1lboy/rove/blob/main/docs/ENGINES.md
- Rover：https://github.com/endorhq/rover 、https://endor.dev/blog/rover-2-1 （12-17 補查；2026-12-14 先讀到鏡像 https://endor.pages.dev/blog/rover-2-1）
- ruler：https://github.com/intellectronica/ruler （詳見 `06` §3.8）

**多 agent 產品（官方文件與 repo）**

- Tutti：https://github.com/tutti-os/tutti 、`docs/architecture/agent-reference-mention-resolution.md`、`docs/architecture/agent-extensions.md`、`docs/conventions/local-state-storage.md`、`docs/adr/0002-codexproto-pinning-source-drift.md`
- Warp：https://docs.warp.dev/agent-platform/cli-agents/overview/ 、https://docs.warp.dev/agents/capabilities/rules.md 、https://docs.warp.dev/agents/capabilities/mcp.md 、https://docs.warp.dev/agents/capabilities/skills.md （12-17）、https://www.warp.dev/pricing （12-17）、https://docs.warp.dev/guides/agent-workflows/how-to-run-multiple-ai-coding-agents/ 、https://github.com/warpdotdev/warp
- Zed：https://zed.dev/docs/ai/external-agents
- Conductor：https://www.conductor.build/ （12-17）、https://www.conductor.build/docs/ 、https://www.conductor.build/docs/concepts/workspaces-and-branches 、https://www.conductor.build/docs/concepts/parallel-agents
- Nimbalyst：https://github.com/Nimbalyst/nimbalyst 、https://nimbalyst.com/docs/ 、https://nimbalyst.com/docs/task-management/ai-integration/ 、https://nimbalyst.com/docs/task-management/nim-cli/ （12-17）、https://nimbalyst.com/docs/setup-nimbalyst/mcp/
- Paradev（前身 Superset）：https://github.com/superset-sh/superset 、https://docs.paradev.com/agent-integration 、https://docs.paradev.com/plugins/overview 、https://docs.paradev.com/agent-sessions 、https://docs.paradev.com/llms.txt （皆 12-17）
- Emdash Classic：https://github.com/generalaction/emdash 、https://emdash.com/docs/providers （12-17）
- AionUi：https://github.com/iOfficeAI/AionUi 、https://github.com/iOfficeAI/AionUi/wiki/MCP-Configuration-Guide （12-17）
- agent-deck：https://github.com/asheshgoplani/agent-deck 、`docs/guide/sessions.md`、`skills/agent-deck/references/config-reference.md`
- Maestro：https://github.com/RunMaestro/Maestro
- §2.13 表內的 cmux、Wave、Cherry Studio、Happy、Sculptor、Omnara、opcode、Microsoft Intelligent Terminal：連結見該表「來源」欄。
- 成熟度數據：https://ungh.cc （GitHub API 公開鏡像，2026-12-14）

**平台廠商**

- GitHub：https://docs.github.com/en/copilot/concepts/agent-capabilities/about-agents/about-third-party-coding-agents 、https://docs.github.com/en/copilot/how-tos/copilot-on-github/use-copilot-agents/manage-and-track-agents （12-17）、https://docs.github.com/en/copilot/concepts/prompting-and-context/copilot-memory 、https://docs.github.com/en/copilot/reference/custom-instructions-support 、https://docs.github.com/en/copilot/concepts/context/spaces 、https://github.com/github/github-mcp-server
- Anthropic：https://code.claude.com/docs/en/claude-projects （12-17）、https://code.claude.com/docs/en/mcp 、https://code.claude.com/docs/en/skills 、https://code.claude.com/docs/en/desktop 、https://code.claude.com/docs/en/memory 、https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview
- OpenAI：https://learn.chatgpt.com/docs/customization/memories 、https://learn.chatgpt.com/docs/build-skills 、https://learn.chatgpt.com/docs/import 、https://learn.chatgpt.com/docs/cloud 、https://learn.chatgpt.com/docs/llms.txt
- Google：https://jules.google/docs/ ；Antigravity 的來源見 `03`
- Cursor（轉址後）：https://docs.grok.com/build/agents-window/rules
- Windsurf（轉址後）：https://docs.devin.ai/desktop/cascade/memories

**第三方／未驗證（只用來找線索）**

- 搜尋結果中的目錄站：awesome.ecosyste.ms、sourcepulse.org、skillsllm.com、relatedrepos.com（BAT 的早期描述與星數）
- dev.to、sitepoint、besthub.dev 的產品介紹（Tutti、Nimbalyst 等）
- `Krishpraj/rendr` 的描述只來自搜尋摘要
