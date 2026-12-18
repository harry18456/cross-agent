# 08 — 進行中任務的交接與 Agent 互相呼叫（Session Handoff & Orchestration）

- 研究日期：2026-12-14
- 範圍：這份文件整理兩件事。一是把進行中的任務從一個 coding agent 移到另一個的做法，二是讓 agent 互相呼叫的機制。目標工具有四個：Claude Code、OpenAI Codex CLI、Google Antigravity CLI（`agy`）、GitHub Copilot CLI。各工具的原生設定、開放標準、設定同步、共享記憶庫由其他研究檔負責，本檔只在交接依賴它們時才提到。
- 標記：「原始碼」指 repo 內的 README、原始碼或 release；「issue」指 GitHub issue；「第三方／未驗證」指部落格、聚合站，或沒能回溯到擁有者的說法。沒有標記的連結是官方文件或廠商工程文章。
- 成熟度數據：GitHub REST API 在抓取當下被限流（未驗證身分的請求超過上限），所以星數、最後 push、最新 release 是透過 GitHub API 的公開鏡像 [ungh.cc](https://ungh.cc) 在 2026-12-14 取得。授權條款則直接讀各 repo 的 `LICENSE` 原檔。

---

## 0. 結論先讀（事實摘要，不含建議）

1. **四個工具都有 headless 模式，指令有對應關係**，而且都會回傳 session／conversation id 供後續接續：`claude -p`、`codex exec`、`copilot -p`、`agy -p`。這是目前唯一同時涵蓋四個工具的「agent 呼叫 agent」介面。不過 `agy -p` 在非 TTY 環境有輸出被吞或卡住的 issue 回報（§C1）。彙整階段補充（2026-12-14）：這兩個 issue 都已關閉，本機實測（1.5.30）沒有重現，見 [09-local-verification.md](09-local-verification.md) §5.1。
2. **`codex mcp-server` 已被移除**，[官方文件](https://learn.chatgpt.com/docs/mcp-server)寫明了。取代它的 Codex app-server 使用自有的 JSON-RPC 協定，不是 MCP。`claude mcp serve` 還在，但它只暴露 Claude Code 的工具，不暴露 Claude agent 本身（§C2、§C3）。
3. **跨廠商的「真 session 轉移」只有少數單向通道**：Codex `/import` 可從 Claude Code 匯入最近 30 天內最多 50 個 chat（§B4）；OpenAI 官方 plugin `/codex:transfer` 走 Claude Code → Codex；Sendbird 社群 plugin `$cc:transfer` 走 Codex → Claude Code。**沒有找到任何把 session 匯入 `agy` 或 Copilot CLI 的官方通道。**
4. **其餘跨工具接續都是「讀 transcript → 產生 markdown 交接文 → 當成新 session 的第一個 prompt」**，例如 `continues` 和 `agent-deck session handoff`。這類工具都會做截斷，`continues` 的預設 preset 只帶最近 10 則訊息。
5. **兩家廠商對長任務的官方建議都是「repo 內的檔案」，不是 transcript**。Anthropic 用 `claude-progress.txt`、feature list JSON、`init.sh` 加 git commit，並直說 "compaction isn't sufficient"；OpenAI 用 `PLANS.md`（ExecPlan），或 `Prompt.md`／`Plan.md`／`Implement.md`／`Documentation.md` 這組檔案。Amp 在 2025-10 拿掉 compaction，改成 `/handoff`。
6. **同時支援四個目標工具的多工具工作區很少。** `agent-deck` 四個都列出，但 Copilot CLI 重啟後無法 resume，而且 Windows 要用 WSL。Conductor 列出 Antigravity，但沒有列 Copilot。gastown、ccmanager、vibe-kanban 有 Copilot、沒有 agy。Vibe Kanban 的母公司已經結束營運。
7. **共享協調狀態類（beads、spec-kit、Agent Mail）對 agent 的要求最低**，因為它們是 CLI、檔案或 MCP。spec-kit 明確有 `agy` 的 integration key。

---

## 1. 分類（Taxonomy）

| 類別 | 定義 | 代表 |
|---|---|---|
| **A. 交接文件（handoff document）** | 由 agent 或人寫進 repo 的 markdown/JSON，下一個 session（不論哪個工具）讀了接手 | `HANDOFF.md`、`claude-progress.txt`、`PLANS.md`、社群 `/handoff` skill、Amp Handoff |
| **A'. 工具內壓縮／檢查點**（對照組） | 在同一工具、同一 session 內縮減 context 或回復檔案，不可攜 | `/compact`、Claude Code `/rewind`、Copilot `/session checkpoints` |
| **B. Transcript 轉換（transcript conversion）** | 解析某工具的 session 檔，轉成另一工具能吃的內容（prompt 或原生 session） | `continues`、Codex `/import`、`/codex:transfer`、`$cc:transfer`、`agent-deck session handoff` |
| **B'. Transcript 檢索／瀏覽** | 跨工具索引、搜尋、瀏覽 session，不負責移轉 | `cass`、`agent-sessions` |
| **C. Agent 當工具（agent-as-tool）** | 一個 agent 以子程序、MCP、ACP 或 plugin 呼叫另一個 agent | headless CLI、`codex-plugin-cc`、`cc-plugin-codex`、PAL `clink`、ACP、`claude mcp serve`、Codex app-server |
| **D. 協作器／工作區（orchestrator）** | 一個 UI 或 TUI 並排管理多家 CLI（多半用 tmux + git worktree） | `agent-deck`、`ccmanager`、`claude-squad`、Conductor、Nimbalyst、vibe-kanban、gastown |
| **D'. 一個 harness 多個模型**（對照組） | 不換 agent，只換底層模型 | opencode |
| **E. 共享協調狀態** | 多個 agent 共讀共寫的任務帳本、規格、信箱、檔案租約 | beads、spec-kit、MCP Agent Mail、gastown mail |

---

## 2. Part A — 交接文件與廠商建議

### A1. Anthropic：初始化 agent + 進度檔 + git（2025-11-26）

- **機制**：[Effective harnesses for long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)把工作拆成兩種 agent：
  - **初始化 agent**：只在第一個 session 跑。它寫出 `init.sh`（啟動 dev server）、`claude-progress.txt`（記錄每個 session 做了什麼）、一個 feature list（文中範例名為 `feature_list.json`，另一處寫 `tests.json`；欄位有 `category`、`description`、`steps`、`passes`，起初全部標成失敗），以及第一個 git commit。
  - **coding agent**：之後每個 session 的開頭固定是 `pwd` → 讀 git log 與 progress 檔 → 讀 feature list，挑最高優先、尚未完成的項目 → 跑 `init.sh` 和基本 E2E 測試，然後才動工。
- **為何用 JSON**：文中說模型比較不會不當改寫 JSON。prompt 中只允許修改 `passes` 欄位，並寫明 "It is unacceptable to remove or edit tests"。
- **與 compaction 的關係**：文中寫 "compaction isn't sufficient"。Claude Agent SDK 雖然內建 compaction，但它不保證把清楚的指示傳給下一個 context window，所以靠 progress 檔加 git history 來銜接。
- **列出的失敗模式**：想一口氣做完，結果 context 用盡、留下沒有文件的半成品；過早宣告完成；沒做 E2E 就標記完成；花時間摸索怎麼啟動 app。
- **可攜性**：產物都是純文字檔加 git，任何能讀檔的 agent 都能用，跟工具無關。但「session 開頭要先讀這些檔」這條指示必須寫進各工具的 instructions 檔（由其他研究檔負責）。
- **限制**：文中說這個 demo 針對全端 web app 最佳化，推廣到其他領域列為未來工作。

### A2. OpenAI：ExecPlan／`PLANS.md` 與長任務檔案組

- **Cookbook《Using PLANS.md for multi-hour problem solving》**（[連結](https://developers.openai.com/cookbook/articles/codex_exec_plans)）：在 `AGENTS.md` 寫明何時要產生 "ExecPlan"，再把 `PLANS.md` 放進 repo。文中說範例 `PLANS.md` 曾讓 Codex 從單一 prompt 工作超過 7 小時，並說這是一種寫 prompt 的方式，不是必要做法。（本研究只取得搜尋摘錄，沒有擷取全文，見「未確認」。）
- **Blog《Run long horizon tasks with Codex》**（[連結](https://developers.openai.com/blog/run-long-horizon-tasks-with-codex)；頁面沒寫日期與作者）：
  - 檔案組有四個：`Prompt.md`（規格、交付物、"done when"）、`Plan.md`（里程碑、驗收條件、驗證指令、stop-and-fix 規則）、`Implement.md`（runbook：照計畫走、每個里程碑後跑驗證、持續更新文件）、`Documentation.md`（共享記憶與稽核紀錄：目前里程碑狀態、決策與理由、已知問題）。
  - 文中實驗：GPT-5.3-Codex 在 Extra High 推理強度下連跑約 25 小時，用了約 13M token，產出約 30k 行程式碼。
  - 提到 `/plan` 原生 plan mode。
- **可攜性**：與 A1 相同，都是 repo 內的 markdown，與工具無關。

### A3. Amp Handoff（取代 compaction，2025-10-23）

- **機制**（[Amp: Handoff (No More Compaction)](https://ampcode.com/news/handoff)）：使用者指定新 thread 的目標，Amp 分析目前的 thread，產生新 thread 的起始 prompt 和相關檔案清單。這份 prompt 以草稿形式出現在新 thread，使用者可以先修改再送出。CLI 用 `/handoff <goal>`，編輯器則從 token usage 的 hover 開啟。
- **拿掉 compaction 的理由**（原文要點）：compaction 會失真，因為摘要直接取代 context；它也鼓勵冗長的 thread，使用者等到 context 用完才壓縮，變成 "stacking summary on top of summary"；團隊希望 thread 保持聚焦。
- **與四個目標工具的關係**：Amp 不在目標之內。它值得記錄的原因是它把「交接」做成產品功能的設計：以目標為導向、產出可編輯的 prompt 加檔案清單、開新 thread。opencode 也有社群 plugin `opencode-handoff` 自稱仿照它（[socket.dev 頁面](https://socket.dev/npm/package/opencode-handoff)，第三方／未驗證）。

### A4. 社群 `/handoff` skill 與 `HANDOFF.md`

- 搜尋可以找到大量同名 skill，例如 skills.sh 上的 `handoff`、`create-handoff`、`agent-handoff`。共通做法是在 session 結束前讓 agent 寫出交接檔（`HANDOFF.md`、`.claude/handoffs/<date>-<desc>.md` 等），新 session 再讀它（[weirdsky924/agent-handoff-skill](https://raw.githubusercontent.com/weirdsky924/agent-handoff-skill/main/README_en.md)、[aihero.dev skills-handoff](https://aihero.dev/skills-handoff)，皆為第三方／未驗證）。
- **沒有標準**：檔名、位置、是否 commit、長度上限各自不同。有些 skill 自稱可同時給 Codex、Gemini CLI、Antigravity 讀，因為內容是 markdown，但沒有任何一方的官方文件背書。
- **與 Agent Skills 的關係**：skill 的格式和分發屬於「開放標準／設定同步」研究檔的範圍。本檔只記錄一點：`/handoff` 是慣例，不是任何一個目標工具的內建指令。內建情況見 A5。

### A5. 工具內建：壓縮、分支、檢查點、匯出（對照組，均不可攜）

| 工具 | 壓縮 | 分支／fork | 檢查點 | 匯出成可攜文字 |
|---|---|---|---|---|
| Claude Code | `/compact`；`/rewind` 選單裡的 "Summarize from here／up to here"，官方說它等同 targeted `/compact`（[checkpointing](https://code.claude.com/docs/en/checkpointing)） | `/branch`、`claude --continue --fork-session`（同上） | 每個 prompt 一個 checkpoint，保留最近 100 個，snapshot 約 30 天後清除；**只追蹤檔案編輯工具的變更**，Bash 改的檔、背景 subagent 的編輯、symlink 都不會還原（同上） | 未驗證 |
| Copilot CLI | `/compact [FOCUS-INSTRUCTIONS]`（[command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference)） | `/fork [NAME]`、`/branch`（同上） | `/session checkpoints [n]`；`session-store.db` 用來索引 checkpoint（[config dir](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference)） | `/share file|html|gist|link`、`--share=PATH`（programmatic session 結束後輸出 Markdown，預設 `./copilot-session-<ID>.md`）（command reference） |
| Codex CLI | 未在本檔驗證 | app-server 的 `thread/fork`（[app-server](https://learn.chatgpt.com/docs/app-server)） | 未驗證 | 未驗證 |
| `agy` | 未驗證 | 未驗證 | 未驗證 | `--output-format json` 回傳的 `conversation_id`、`response`（[headless](https://antigravity.google/docs/cli/headless)） |

**handoff 與 compaction 的差別**（依上述來源整理）：
- compaction 在**同一個** session 內用摘要取代歷史，下一步仍由同一工具、同一 context 繼續。
- handoff **開新的** session／thread，用「目標 + 精選脈絡 + 檔案清單」當起點，可以人工審閱，也可以換工具或換模型。
- checkpoint 解決的是「回復檔案」，不負責傳遞知識。
- Copilot CLI 的 `/share file` 和 `--share=PATH` 是四個目標工具中唯一有官方文件的「session 匯出成 Markdown」功能，匯出檔可以拿來當交接文的原料。

---

## 3. Part B — Session 可攜工具

先列出各工具的 session 檔位置，以下工具的 README 都引用這些路徑：

| 工具 | 路徑（依各工具 README 與官方文件） |
|---|---|
| Claude Code | `~/.claude/projects/**/*.jsonl` |
| Codex CLI | `~/.codex/sessions/**/rollout-*.jsonl`、`~/.codex/archived_sessions`（`cass` README 說可能是 zstd 壓縮） |
| Copilot CLI | `~/.copilot/session-state/<session-id>/events.jsonl`（[config dir 官方文件](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference)）；`continues` 稱格式為 "YAML + JSONL"；官方文件說 session 可能也同步到 GitHub 帳號 |
| `agy`（Antigravity CLI） | `~/.gemini/antigravity-cli/`（`cass` README：`brain/<uuid>/.system_generated/logs/transcript.jsonl`）；續接快取 `~/.gemini/antigravity-cli/cache/last_conversations.json`（第三方／未驗證，來自搜尋摘要）；設定檔 `~/.gemini/antigravity-cli/settings.json`（[headless 官方文件](https://antigravity.google/docs/cli/headless)） |
| Antigravity IDE | `~/.gemini/antigravity/`（`continues` 稱為 "PB + brain artifacts + optional live RPC"） |
| Gemini CLI | `~/.gemini/tmp/*/chats/`（JSON） |

### B1. `continues`（yigitkonur/cli-continues）— 跨工具 resume

- **機制**（[README](https://github.com/yigitkonur/cli-continues)，原始碼）：
  - `continues <tool> [n]` 用目標工具的原生 resume 叫回同一工具的第 n 個 session，保留完整歷史，不注入任何內容。
  - `continues resume <id> --in <tool>` 是跨工具交接：解析來源 session，抽出最近的訊息、檔案變更、工具活動（bash、檔案編輯、grep/glob、MCP 呼叫）、thinking、subagent 派工、token 用量、模型資訊，以及原 session 檔的完整路徑，組成結構化交接文件注入目標工具，同時寫出交接檔。`--debug-prompt` 只輸出 prompt，不啟動目標工具。常用 flag（model、sandbox、auto-approve、extra dirs）會轉譯成目標工具的對應 flag。
- **解析格式**：共 16 種，表格見 README，包括 Claude Code `~/.claude/projects/`（JSONL）、Codex `~/.codex/sessions/`（JSONL）、Copilot `~/.copilot/session-state/`（YAML + JSONL）、Gemini CLI、Antigravity `~/.gemini/antigravity/`。
- **四個目標工具**：Claude Code ✅、Codex ✅、Copilot CLI ✅、Antigravity ✅（README 列的是 `~/.gemini/antigravity/`，**是否涵蓋 `agy` CLI 的 `~/.gemini/antigravity-cli/` 未確認**；README 沒有出現 "agy" 字樣）。
- **保真度限制**：有 verbosity preset。`minimal` 3 則訊息；`standard`（預設）10 則訊息、5 個工具樣本、subagent 細節 500 字；`verbose` 20 則；`full` 50 則。README 沒有專門的「遺失項目」章節。注入方式是當成 prompt 交給目標，**不會重建目標工具的原生 session**。來源檔唯讀。
- **成熟度**：1,624★；npm `continues` 最新版 4.1.1（npm registry 最後修改 2026-04-28）；repo 最後 push 2026-05-07；MIT；個人維護。最近 7 個月沒有新 commit，不到棄置標準，但要留意。
- **需求**：Node.js 22.5+。

### B2. `cass`（Dicklesworthstone/coding_agent_session_search）— 跨工具索引與搜尋

- **機制**（[README](https://github.com/Dicklesworthstone/coding_agent_session_search)，原始碼）：
  - Rust 寫的 TUI/CLI，把大約 30 多種 agent 的本機 session 索引成一條時間軸，可做 lexical 搜尋；語意搜尋需要另外安裝約 90 MB 的 MiniLM。
  - 給 agent 使用時要加 `--robot`／`--json`（README 明說在 agent 環境不要跑裸 `cass`，它會開 TUI）。`cass pack` 產生有上限、附引用的證據包，「交給另一個 agent」。
  - `cass export-html` 匯出 HTML（可用 AES-256-GCM 加密，預設遮蔽憑證）。`cass sources sync` 透過 SSH/rsync 從其他機器拉 session，只做新增。
- **resume 能力**：大部分 agent 只能搜尋。README 記載 `cass resume <transcript> --agent agy` 可續接 Antigravity，另外 Oh My Pi、Grok Build 也有 resume。
- **四個目標工具**：Claude Code ✅（`~/.claude/projects`）、Codex ✅（`~/.codex/sessions`、`archived_sessions`）、Copilot CLI ✅（`~/.copilot/session-state`，以及舊路徑 `history-session-state`）、`agy` ✅（`~/.gemini/antigravity-cli/` 與 IDE 的 `~/.gemini/antigravity/`）。**這是本次看到唯一明確同時列出 `agy` CLI 路徑的工具。**
- **限制**：README 自標 **alpha**；建置要 pinned Rust nightly；Linux 預編譯版需要 glibc 2.28+；部分 connector 因為資料內含秘密而停用 raw mirroring。
- **成熟度**：1,337★；v0.12.0（2026-12-07）；最後 push 2026-12-10；授權為 **"MIT License (with OpenAI/Anthropic Rider)"**（`LICENSE` 原檔首行），不是純 MIT，附加條款內容本研究未讀；個人維護（Jeffrey Emanuel）。

### B3. `agent-sessions`（jazzyalex/agent-sessions）— macOS session 瀏覽器

- **機制**（[README](https://github.com/jazzyalex/agent-sessions)，原始碼）：原生 macOS app，只讀不改各 agent 的 session 資料夾，提供統一搜尋、分析、配額追蹤。resume 的方式是「複製 resume 指令」或「在 Terminal.app／iTerm2／Warp／Ghostty 等開啟該 CLI 的 session」，**只能回到原工具**，README 沒有描述跨 agent 交接。
- **四個目標工具**：Claude Code ✅、Codex ✅、Copilot CLI ✅、Antigravity ✅（README 寫 resume 只支援 Antigravity 的 CLI session）。
- **限制**：**只支援 macOS 14+**（使用者環境是 Windows，無法使用）；部分來源只能瀏覽。
- **成熟度**：971★；v8.0（2026-12-04）；MIT；個人維護。

### B4. Codex `/import` — 官方、單向：Claude Code／Cursor → Codex

- **機制**（[Import 官方文件](https://learn.chatgpt.com/docs/import)）：在閒置的 Codex CLI session 輸入 `/import`，選 Claude Code 或 Cursor；Codex app 從 Settings > Import 進入。可匯入的項目有 config、skills、`AGENTS.md`、plugins、MCP server 設定、subagents、hooks、commands、sessions（[app-server 的 `externalAgentConfig/import`](https://learn.chatgpt.com/docs/app-server) 列了相同項目）。
- **session 部分**："Codex CLI imports up to 50 chats from the last 30 days"。官方頁**沒有說明**匯入的是完整 transcript 還是摘要，也沒說在 Codex 裡怎麼呈現。
- **四個目標工具**：只有 Claude Code → Codex。**`agy`、Copilot CLI 都不是來源，也不是目標。**
- **限制**（官方列出）：不會修改來源設定；匯入的 skill 和 agent 要檢查權限；自訂 auth 的 MCP 可能要重新登入；hooks 行為可能不同；帶參數或 shell 插值的 prompt 範本需要人工檢查。

### B5. `/codex:transfer` 與 `$cc:transfer` — plugin 內的單向轉移

- **`/codex:transfer`**（OpenAI 官方 `codex-plugin-cc`，見 C4）：從目前的 Claude Code session 建立 Codex thread。它透過 `SessionStart` hook 找到 transcript（也可用 `--source` 指定）。README 說它**需要有「session import」能力的 Codex 版本，來源必須在 `~/.claude/projects` 底下**（[README](https://github.com/openai/codex-plugin-cc)，原始碼）。
- **`$cc:transfer`**（Sendbird 的 `cc-plugin-codex`，見 C5）：用 app-server 的 `thread/read` 讀 Codex thread，在 plugin 資料夾寫出 `transfers/<thread-id>-<timestamp>.md`，再以**關閉所有工具**的方式呼叫一次 `claude -p`，把交接文當作 user message 種進去，最後印出 `cd <cwd> && claude --resume <uuid>`。交接文「保留放得下的最新幾輪，並註明省略了幾輪；每個工具呼叫壓成一行」（[README](https://github.com/sendbird/cc-plugin-codex)，原始碼）。
- **重點**：`$cc:transfer` 產出的是**真的 Claude Code session**，可以 `--resume`，但內容仍是摘要後的交接文，不是原始 transcript 重建。

### B6. `agent-deck session handoff` 與 `ccmanager` 的 session 複製

- `agent-deck session handoff`：「建立一個 prompt，把 Claude 對話帶進新的 Codex session」（[README](https://github.com/asheshgoplani/agent-deck)，原始碼）。README 只描述 Claude → Codex 這個方向，其他方向沒提。工具本身見 D1。
- `ccmanager`：建立新 worktree 時可以**複製 Claude Code 的 session 資料**，讓對話在新 worktree 接續（[README](https://github.com/kbwo/ccmanager)，原始碼）。這只在 Claude Code 內部、不同 worktree 之間，不跨廠商。

### B7. 其他觀察

- SpecStory 文件有 `specstory resume copilot` 一類指令（[docs.specstory.com](https://docs.specstory.com/integrations/terminal-coding-agents/resume)，只從搜尋看到，未擷取，第三方／未驗證）。
- `pavbyte/cli-sessions` 只有 1★，不列入。

---

## 4. Part C — 一個 agent 呼叫另一個

### C1. Headless 模式：最低共同介面

| 工具 | 單次執行 | 結構化輸出 | 後續接續 | 自動核准 | 來源 |
|---|---|---|---|---|---|
| Claude Code | `claude -p "<prompt>"`（`--bare` 跳過 hooks、skills 等自動探索，官方建議腳本使用） | `--output-format text|json|stream-json`；json 內含 `session_id` | `--continue`（最近一個）、`--resume <session_id>` | `--allowedTools`、`--permission-mode` 等 | [headless](https://code.claude.com/docs/en/headless) |
| Codex CLI | `codex exec "<prompt>"` | `--json`、`--output-last-message <path>` | `codex exec resume <SESSION_ID>`、`codex exec resume --last`；`--ephemeral` 不保存 | （本檔未逐一驗證 flag） | [non-interactive](https://developers.openai.com/codex/noninteractive)（以 curl 抓頁面後 grep 驗證 flag 名稱） |
| Copilot CLI | `copilot -p PROMPT`／`--prompt=PROMPT`（完成後退出；被中斷時 exit 130） | `--output-format=json`（JSONL） | `--continue`（依 repo+branch → repo → cwd → 全域最近）、`--resume`（ID、前綴或名稱）、`--session-id ID` | `--allow-all-tools`、`--allow-all`／`--yolo`、`--no-ask-user`、`--autopilot` | [command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference) |
| `agy` | `agy -p "<prompt>"`（`--print`／`--prompt`） | `--output-format text|json|stream-json`；json 內含 `conversation_id`、`status`、`response`、`usage` | `-c`／`--continue`（最近一個）、`--conversation <id>`；同一個 process 內要多輪，用 `--input-format stream-json` | `--mode`／`agentMode`；`--dangerously-skip-permissions`；或在 `~/.gemini/antigravity-cli/settings.json` 的 `permissions.allow` 預先核准 | [headless](https://antigravity.google/docs/cli/headless) |

- **跨越邊界的內容**：prompt 文字、cwd 中的檔案（被呼叫的 agent 自己去讀）、回傳的 session id。呼叫方的對話歷史**不會自動帶過去**，必須自己塞進 prompt。
- **`agy` 的已知風險**：
  - [issue #76](https://github.com/google-antigravity/antigravity-cli/issues/76)：`agy --print` 在非 TTY（pipe、subprocess、redirect）時 stdout 被靜默吞掉。
  - [issue #318](https://github.com/google-antigravity/antigravity-cli/issues/318)：非 TTY 時卡住。
  - 兩個 issue 本研究只看到標題，**是否已修復未確認**。
    - **已解決（彙整階段，2026-12-14）**：#76 已關閉（關閉事件 2026-07-12），#318 已關閉（關閉事件 2026-09-03）。本機實測：`agy -p` 的輸出導向檔案（15 次）與經由 pipe（1 次）都有內容，結束碼是 0。見 [09-local-verification.md](09-local-verification.md) §5.1。
  - 彙整階段補充（本機實測）：從 Git Bash 呼叫 `agy -p "/<指令>"` 時，MSYS 會把 `/<指令>` 改寫成 Windows 路徑。加上 `MSYS_NO_PATHCONV=1` 可以避開。見 09 §5.3。
  - 彙整階段補充（本機實測）：`agy` 會在執行時自動更新。本機在一次 headless 執行中從 1.5.21 升到 1.5.30。呼叫方無法假設版本固定。見 09 §1。
  - 官方文件說無法取得核准時會 "soft-denied"：程式繼續跑、exit 0，只在 stderr 印通知。呼叫方如果只看 exit code，會誤以為成功。
- **Claude Code 注意**：官方文件說不加 `--bare` 時，`claude -p` 會執行專案 `.claude/` 裡的 hooks。Sendbird plugin README 也寫 `claude -p` 會信任工作目錄，因此對被審查的分支改用 `--setting-sources user`。

### C2. `codex mcp-server` — 已移除

- 官方 [MCP server 頁](https://learn.chatgpt.com/docs/mcp-server)寫："The `codex mcp-server` command and the standalone `codex-mcp-server` binary have been removed." 以前的 MCP 工具參考和 Agents SDK 範例都標示 "no longer supported"。Codex 仍可當 MCP **client**，用 `codex mcp` 管理。
- 時間線：第三方部落格說 2026-08-24 deprecated，0.154.0 移除（[Daniel Vaughan](https://codex.danielvaughan.com/2026/08/30/codex-mcp-server-deprecated-migration-app-server-agents-sdk/)、[developersdigest](https://www.developersdigest.tech/blog/codex-mcp-server-removed)）。版本號各來源不一致，屬第三方／未驗證。
- **影響**：所有「把 Codex 當 MCP tool 掛進 Claude Code、Copilot、agy」的舊教學都已失效。

### C3. Codex app-server — 取代者，但不是 MCP

- **機制**（[app-server](https://learn.chatgpt.com/docs/app-server)）：
  - `codex app-server` 使用 JSON-RPC 2.0（wire 上省略 `"jsonrpc"` 欄位），transport 有 stdio（預設）、`--listen ws://…`、unix socket。
  - 核心概念是 Thread、Turn、Item；方法包括 `thread/start`、`thread/resume`、`thread/fork`、`turn/start`。
  - 官方點名的 client 有 Codex VS Code extension 和 `codex --remote`。
- **跨越邊界的內容**：thread id 可以持續 resume，跨呼叫保留完整歷史，這點比 headless 好。
- **限制**：官方說它面向深度整合產品，CI 或自動化建議改用 Codex SDK；WebSocket transport "experimental and unsupported"；部分方法要 `experimentalApi` capability。**四個目標工具中沒有任何一個原生是 app-server client**，Claude Code 要靠 C4 的 plugin。

### C4. `openai/codex-plugin-cc` — 官方：在 Claude Code 裡呼叫 Codex

- **機制**（[README](https://github.com/openai/codex-plugin-cc)，原始碼）：plugin 包裝 Codex app-server，使用本機全域的 `codex` binary，套用 `~/.codex/config.toml` 和 `.codex/config.toml`（專案層要 trusted 才會載入），沿用 ChatGPT 訂閱或 API key。
  - 指令：`/codex:review`、`/codex:adversarial-review`、`/codex:rescue`、`/codex:transfer`、`/codex:status`、`/codex:result`、`/codex:cancel`、`/codex:setup`。
  - subagent：`codex:codex-rescue`。
- **跨越邊界的內容**：review 傳的是未 commit 的變更或 `--base <ref>` 的分支差異；rescue 傳任務文字，Codex 在同一個 checkout 上工作；transfer 傳整個 Claude Code transcript（見 B5）。`/codex:result` 會給 session id，可以用 `codex resume <session-id>` 回到 Codex。`/codex:rescue --resume|--fresh` 決定是否延續同 repo 最近的 rescue thread。
- **Review gate**：`/codex:setup --enable-review-gate` 註冊一個 `Stop` hook，讓 Codex 審 Claude 的回覆，有問題就擋下 stop。README 警告這可能形成長時間的 Claude/Codex 迴圈，很快耗光額度。
- **四個目標工具**：Claude Code（宿主）→ Codex（被呼叫）。**沒有 Copilot 或 agy 版本。**
- **成熟度**：35,917★；v1.0.6（2026-07-08），之後到 2026-12-14 都沒有新 push；Apache-2.0；廠商（OpenAI）維護。
- **限制**：用量算在 Codex 額度上；`/codex:review` 不接受自訂 focus 文字；review 類指令唯讀。

### C5. `sendbird/cc-plugin-codex` — 反方向：在 Codex 裡呼叫 Claude Code

- **機制**（[README](https://github.com/sendbird/cc-plugin-codex)，原始碼）：Codex plugin，指令有 `$cc:review`、`$cc:adversarial-review`、`$cc:rescue`、`$cc:transfer`、`$cc:status`、`$cc:result`、`$cc:cancel`、`$cc:setup`。背景工作以 Codex subagent 執行並當作 job 追蹤；結果附 Claude Code session id，可以 `claude --resume`。需要 Codex 開啟 `[features].hooks`，以及已登入的 `claude` CLI。
- **安全處理**：分支 review 在被審 commit 的 worktree 中以 `--setting-sources user` 執行，不載入那個 commit 的 hooks、`env`、`CLAUDE.md`、`AGENTS.md`。
- **成熟度**：240★；v1.5.0（2026-08-30）；最後 push 2026-12-09；Apache-2.0；**公司（Sendbird）維護，不屬於 Anthropic 或 OpenAI**。
- **Anthropic 官方的反向 plugin**：本次搜尋**沒有找到**。

### C6. PAL MCP server（前身 zen-mcp-server）的 `clink`

- **機制**（[clink 文件](https://github.com/BeehiveInnovations/pal-mcp-server/blob/main/docs/tools/clink.md)，原始碼）：MCP 工具，讓宿主 agent 以子程序啟動外部 CLI。預設 preset 在 `conf/cli_clients/*.json`：
  - `gemini.json`：`gemini --telemetry false --yolo -o json`
  - `claude.json`：`claude --print --output-format json --permission-mode acceptEdits --model sonnet`
  - `codex.json`：`codex exec --json --dangerously-bypass-approvals-and-sandbox`
  - 角色有 `default`、`planner`、`codereviewer`，對應 `systemprompts/clink/` 下的 prompt。
- **跨越邊界的內容**：prompt；對話歷史（以文字併入 prompt）；檔案以路徑傳遞，由子 CLI 自己開；圖片。`continuation_id` 讓後續呼叫延續同一條 PAL 對話（PAL 稱之為 "context revival"）。
- **四個目標工具**：Claude Code ✅、Codex ✅（兩者既可當宿主，也可被呼叫）；**Copilot CLI、`agy` 都沒有內建 preset**。文件說可以加 JSON 設定，必要時註冊新的 output parser，但沒有現成的。
- **限制**：preset 預設**略過各 CLI 的安全確認**（`--yolo`、`--dangerously-bypass-approvals-and-sandbox`）；文件沒有寫逾時或輸出大小限制。
- **成熟度**：11,910★；最新 release v9.8.2 是 **2025-12-15**（將近 12 個月前），但最後 push 是 2026-11-23，仍有 commit；Apache-2.0；小公司（BeehiveInnovations）維護。

### C7. `claude mcp serve` — 暴露工具，不暴露 agent

- **機制**（[MCP 文件「Use Claude Code as an MCP server」](https://code.claude.com/docs/en/mcp)）：`claude mcp serve` 是 stdio MCP server。官方原文："This MCP server only exposes Claude Code's tools to your MCP client, so your own client is responsible for implementing user confirmation for individual tool calls." Bash 或 PowerShell 結果可能帶 `backgroundOutputPath`（需要 v2.1.295+）。
- **意義**：其他 agent 可以借用 Claude Code 的 Read、Edit、Bash 等工具，但**不會得到 Claude 的推理或 session**。要讓 Claude 當子 agent，仍得用 `claude -p` 或 Agent SDK。

### C8. ACP（Agent Client Protocol）與 ACP host

- **協定**：editor 或 host 與 agent 之間的協定（[agent-client-protocol repo](https://github.com/agentclientprotocol/agent-client-protocol)；4,871★，`schema-v1.38.0` 於 2026-12-11）。
- **四個目標工具的 ACP 支援**（[ACP agents 列表](https://agentclientprotocol.com/get-started/agents)）：
  - Claude Code：列出的是 "Claude Agent SDK"，經由 adapter `zed-industries/claude-agent-acp`，不是 Claude Code CLI 原生支援。
  - Codex CLI：adapter `agentclientprotocol/codex-acp`。
  - Copilot CLI：原生 `copilot --acp --stdio`，標示 public preview。官方文件說 transport 可選 `--stdio`（預設）或 `--port`；tool 過濾和推理強度在 server 啟動時設定，client 不能逐 session 調整；ACP 下只能用一部分 slash command（[Copilot ACP server](https://docs.github.com/en/copilot/reference/copilot-cli-reference/acp-server)）。
  - `agy`：ACP 官網列表**沒有收錄**。但 `agy acp` 子指令存在，說明是「Start the Agent Client Protocol (ACP) stdio server」（本機實測 `agy --help`，1.5.21）。官方文件寫它支援 ACP protocol v1，詳見 [03-antigravity-agy.md](03-antigravity-agy.md) §7.4。（此行在彙整階段依本機實測更正。）
- **Host**：[ACP clients 列表](https://agentclientprotocol.com/get-started/clients)含 Zed、JetBrains、Neovim（CodeCompanion、avante.nvim 等）、Emacs `agent-shell.el`、終端機的 `acpx`、`Toad`，以及大量桌面或行動工作區。
- **跨越邊界的內容**：ACP 是「人 ↔ agent」的 UI 協定。host 可以用同一個 UI 切換不同 agent，**但每個 agent 的 session 仍屬於該 agent**，ACP 本身不提供跨 agent 的 context 轉移。可攜的是 UI 習慣和 host 設定，不是對話內容。

---

## 5. Part D — 並排執行多家 CLI 的工作區與協作器

依四個目標工具的涵蓋程度排序。

### D1. `agent-deck`（asheshgoplani/agent-deck）

- **機制**（[README](https://github.com/asheshgoplani/agent-deck)，原始碼）：單一 Go binary，提供 TUI、CLI、web UI。每個 harness 跑在自己的 tmux session 裡。
  - `agent-deck session send <session> "..."` 把文字打進任何一個執行中的 session，agent 之間可以這樣互相派工。
  - `agent-deck session handoff` 把 Claude 對話轉成新 Codex session 的 prompt。
  - 可以 fork 對話；每個 session 可設定 git worktree、MCP、skills（補充（彙整階段，2026-12-17）：skills 管理只支援 Claude session，見 `14` §2.10）；"conductor" 是長駐的 agent，負責監看其他 session，並透過 Telegram、Slack 等回報。
- **四個目標工具**（README 支援表）：Claude Code ✅（hooks，可 resume）、Codex ✅（notify hook，可 resume）、Antigravity CLI ✅（`-c antigravity`，靠讀畫面判斷狀態，可 resume）、Copilot CLI ✅（靠讀畫面判斷狀態，**重啟後不能 resume**）。
- **限制**：自稱 "research preview"；**Windows 必須用 WSL**，要有 tmux；沒有 hooks 的 harness 只能靠讀畫面推斷狀態。
- **成熟度**：1,394★；v1.16.44（2026-12-06）；最後 push 2026-12-14；MIT；個人維護。

### D2. `ccmanager`（kbwo/ccmanager）

- **機制**（[README](https://github.com/kbwo/ccmanager)，原始碼）：跨 git worktree 管理多個 agent session 的 CLI，可在 app 內建立、合併、刪除 worktree，整合 devcontainer。建立 worktree 時可複製 Claude Code 的 session 資料。支援 `.worktreeinclude`，把 `.env` 這類 gitignored 檔案帶進新 worktree；README 說這個檔名和語意與 Claude Code、Conductor、Codex、`git-worktreeinclude` 相同（他方實作屬第三方／未驗證）。
- **四個目標工具**：Claude Code ✅、Codex ✅、Copilot CLI ✅、**`agy` ❌（未列；列的是 Gemini CLI）**。
- **成熟度**：1,287★；v4.4.11（2026-10-27）；最後 push 2026-12-03；MIT；個人維護。

### D3. Conductor（conductor.build）

- **機制**（[docs](https://www.conductor.build/docs/)）：每個任務一個 workspace、branch、終端機和 diff，完成後 review、開 PR、merge、封存。
- **四個目標工具**：文件列出 Claude Code、Codex、Cursor、OpenCode、Muse Code、**Antigravity ✅**；**Copilot ❌、Gemini 未列**。
- **限制**：docs 頁只提到 Mac；隔離是否靠 git worktree、授權模式、是否開源，docs 首頁都沒寫（未確認）。**部分解決（彙整階段，2026-12-17）**：官方文件寫明它用 git worktree 建立各個 checkout，見 `14` §2.5。

### D4. `claude-squad`（smtg-ai/claude-squad）

- **機制**（[README](https://github.com/smtg-ai/claude-squad)，原始碼）：tmux 搭配 git worktree，用 `cs -p "<program>"` 或 `~/.claude-squad/config.json` 的 `profiles` 指定要啟動的 CLI；`-y/--autoyes` 是 experimental。
- **四個目標工具**：README 明列 Claude Code（預設）、Codex、Gemini、Aider。**Copilot CLI、`agy` 沒有明列**，理論上可以當作任意 `program` 啟動，但未驗證。
- **成熟度**：8,969★；v1.0.20（2026-08-20）；最後 push 2026-11-13；**AGPL-3.0**；小型組織維護。

### D5. Nimbalyst（前身 Crystal）

- Crystal 已在 2026-02 deprecated，由 Nimbalyst 取代（[stravu/crystal README](https://github.com/stravu/crystal)，原始碼）。
- **Nimbalyst**（[README](https://github.com/Nimbalyst/nimbalyst)，原始碼）：MIT 授權，桌面 app 支援 macOS、Windows、Linux，另有 iOS companion。每個 session 一個 git worktree；內建任務追蹤（plans、bugs、todos），agent 可以讀寫；有 markdown、Mermaid、Excalidraw 等視覺編輯器。
- **四個目標工具**："Codex and Claude Code side by side, plus OpenCode and GitHub Copilot in alpha and a Gemini provider"。所以 Claude Code ✅、Codex ✅、Copilot ⚠️（alpha）、**`agy` ❌（未提）**。
- **成熟度**：2,180★；v0.85.2（2026-12-07）；最後 push 2026-12-13。

### D6. vibe-kanban（BloopAI/vibe-kanban）

- **機制**（[README](https://github.com/BloopAI/vibe-kanban)，原始碼）：用 kanban issue 規劃工作，每個 workspace 給 agent 一個 branch、終端機和 dev server，可以在 diff 上留 inline comment 回饋給 agent，也能開 PR。宣稱可在 10 多種 agent 間切換：Claude Code、Codex、Gemini CLI、GitHub Copilot、Amp、Cursor、OpenCode、Droid、CCR、Qwen Code。
- **四個目標工具**：Claude Code ✅、Codex ✅、Copilot ✅（README 寫 "GitHub Copilot"，沒說是不是 CLI）、**`agy` ❌**。
- **風險**：README 頂端寫 **"Vibe Kanban is sunsetting"**。[公告](https://www.vibekanban.com/blog/shutdown)日期為 2026-04-10：母公司 Bloop 結束營運，雲端服務（issues、comments、organisations）於 30 天後下線，本機 workspace 繼續可用，專案改由社群維護。repo 在 2026-12-05 仍有 release。
- **成熟度**：28,991★；最新 release 2026-12-05；Apache-2.0；現由社群維護。

### D7. Gas Town（gastownhall/gastown，原 steveyegge/gastown）

- **機制**（[README](https://github.com/gastownhall/gastown)，原始碼）：
  - 角色分工：Mayor（協調者，預設是 Claude Code）、Polecats（worker）、Witness（監看卡住的 agent）、Refinery（merge queue）。
  - 工作狀態存在 git worktree 型的 "hooks" 和 Beads 帳本中，內建 mailbox、identity、handoff。
  - `gt sling <bead-id> <rig> --agent <preset>` 可以逐次切換 runtime。沒有 hooks 的 runtime（例如 Codex）會在啟動後補送 `gt prime`、`gt mail check --inject`。
- **四個目標工具**：內建 preset 有 `claude`、`gemini`、`codex`、`copilot` 等。Copilot 使用 `--yolo`，lifecycle hooks 寫在 `.github/hooks/gastown.json`，需要 Copilot 席位和組織層級的 CLI policy。**`agy` ❌（preset 清單沒有）**。README 建議 Codex 設定 `project_doc_fallback_filenames = ["CLAUDE.md"]`，讓 Codex 讀得到角色指示。
- **限制**：依賴 Dolt、`bd`、tmux 3.0+；**Windows 建議用 WSL**；預設自動核准模式。
- **成熟度**：19,094★；v1.2.1（2026-06-06）；最後 push 2026-11-14；MIT。

### D8. git worktree 實務（跨上述工具的共通底層）

- D1、D2、D4、D5、D6、D7 都用 git worktree（或宣稱用）隔離每個 agent 的工作樹。Conductor 未確認。
- 共通缺口是 gitignored 檔案（`.env` 等）不會跟著進新 worktree，`.worktreeinclude` 慣例就是為此而生（見 D2）。
- worktree 只隔離**程式碼**。session 仍綁在各工具自己的 session 目錄，而 Claude Code 的 session 依專案路徑分資料夾，所以換 worktree 等於換了 session 位置，這也是 ccmanager 要「複製 session 資料」的原因。後半句是推論，未驗證。

### D9. 對照：一個 harness 多個模型 — opencode

- 不切換 agent，只切換模型。[opencode](https://github.com/anomalyco/opencode)（原 `sst/opencode`；232,961★；v2.5.1 於 2026-12-09）的 [providers 文件](https://opencode.ai/docs/providers/)：
  - 模型目錄來自 models.dev。
  - GitHub Copilot 以 device OAuth 登入。
  - OpenAI 可用 "Sign in with ChatGPT"。
  - Anthropic 走 "Claude Agent"，也就是在本機跑 Claude Code（需要 2.1.248+），不是直接用 Claude 訂閱登入。
  - Google 有 AI Ultra 方案登入（pilot，prompt 會被用於改進模型）或 Gemini API key。
- **取捨**：session、設定、skills 全部留在 opencode 一處，不必做交接。代價是放棄各廠商 CLI 的原生功能，例如 Codex 的 plan mode、Copilot 的 `/delegate`、Antigravity 的 brain artifacts（這是推論）。opencode 也有 ACP 模式（`opencode acp`，見 ACP agents 列表）。

---

## 6. Part E — 共享協調狀態

| 工具／做法 | 協調角色 | 四個目標工具 | 成熟度 | 來源 |
|---|---|---|---|---|
| **Beads**（`bd`，gastownhall/beads，原 steveyegge/beads） | 以 Dolt 為底的 issue／依賴圖帳本。`bd ready` 列出沒有阻擋的工作，`bd update <id> --claim` 認領，`bd prime` 輸出工作流脈絡和記憶，`bd remember` 存專案記憶。`bd init` 預設建立或更新 `AGENTS.md`；`bd setup claude|codex|cursor|factory…` 安裝 hooks 或 skill；`.beads/issues.jsonl` 是匯出檔；跨機器用 `bd dolt push/pull`；另有 `beads-mcp` | Claude Code ✅、Codex ✅（有 `bd setup`）；Copilot、`agy`：README 未列 `bd setup` key，只能走通用的 `AGENTS.md` 段落（未驗證） | 29,620★；v1.4.0（2026-12-10）；MIT | [README](https://github.com/gastownhall/beads)（原始碼） |
| **MCP Agent Mail**（Rust 版） | MCP server，提供 47 個 tools 與 25 個 resources：agent 身分、inbox／outbox、討論串、**advisory file reservation（有 TTL 的租約，不是硬鎖，靠 pre-commit guard 在 commit 時檢查）**。資料存 Git（供稽核）加 SQLite（供即時狀態） | README 列 Claude Code、Codex CLI、Gemini CLI、GitHub Copilot CLI，以及任何 MCP client；`agy` 未列（理論上靠 MCP client 能力，未驗證） | Rust 版 321★、v0.3.41（2026-11-21）、MIT + OpenAI/Anthropic Rider；**Python 原版已標示 deprecated**（2,251★） | [mcp_agent_mail_rust](https://github.com/Dicklesworthstone/mcp_agent_mail_rust)（原始碼）、[原版](https://github.com/Dicklesworthstone/mcp_agent_mail) |
| **Spec Kit**（github/spec-kit） | 規格產物（spec、plan、tasks）當作跨 agent 的共同輸入；`specify init --integration <key>`，可用 `specify integration switch <key>` 換 agent | Claude Code（`claude`）✅、Codex（`codex`）✅、Copilot（`copilot`）✅、**Antigravity（`agy`）✅**，四個都有 key | 155,403★；v1.5.0（2026-12-09） | [integrations](https://github.github.io/spec-kit/integrations/index.html)、[README](https://github.com/github/spec-kit) |
| **Gas Town mail／convoy** | 見 D7；mailbox 透過 hooks 注入（Claude）或啟動時補送 `gt mail check --inject`（沒有 hooks 的 runtime） | 同 D7 | 同 D7 | 同 D7 |
| **Repo 內進度檔**（`claude-progress.txt`、`PLANS.md`、`Documentation.md`、`HANDOFF.md`） | 單一寫入者為主的接力紀錄；沒有鎖，也沒有認領機制 | 四個都能讀，但需要各自的 instructions 檔指向它們 | 廠商工程文章背書（A1、A2） | A1、A2 |

**協調語意對照**：beads 提供「認領 + 依賴」，Agent Mail 提供「訊息 + 檔案租約」，spec-kit 提供「共同規格」，進度檔提供「接力敘事」。四者解決的問題不重疊。gastown 把前兩者包成同一套系統。

---

## 7. 比較表

依與四個目標工具的相關度排序。✅ 有官方或原始碼文件；⚠️ 部分支援、alpha 或有已知問題；❌ 沒有；? 未確認。

| 工具／做法 | 類別 | 移動的脈絡 | Claude Code | Codex CLI | `agy` | Copilot CLI | 成熟度（2026-12-14） | 主要限制 |
|---|---|---|---|---|---|---|---|---|
| Headless CLI（`-p`／`exec`） | C | prompt + cwd 檔案；回傳 session id 供續問 | ✅ | ✅ | ✅ 非 TTY issue 已關閉，本機未重現（見 09 §5.1） | ✅ | 四家官方 | 呼叫方歷史不會自動帶入；需要自動核准 flag |
| Repo 進度檔／ExecPlan／HANDOFF.md | A | 人或 agent 撰寫的結構化摘要 + git | ✅ | ✅ | ✅ | ✅ | Anthropic、OpenAI 工程文章 | 品質取決於撰寫紀律；需各工具 instructions 檔指向它 |
| Spec Kit | E | 規格、計畫、任務檔 | ✅ | ✅ | ✅ | ✅ | 155k★，v1.5.0 | 只處理規格，不處理對話 |
| `cass` | B' | 搜尋結果、`pack` 證據包；`resume --agent agy` | ✅ | ✅ | ✅ | ✅ | 1.3k★，v0.12.0，alpha，MIT + Rider | 主要是搜尋；授權附加條款 |
| `continues` | B | 截斷後的交接 prompt（預設 10 則訊息） | ✅ | ✅ | ? Antigravity IDE 路徑 | ✅ | 1.6k★，npm 4.1.1，最後 push 2026-05 | 非原生 session；有截斷 |
| `agent-deck` | D + B | `session send` 文字；`session handoff` Claude → Codex prompt | ✅ | ✅ | ✅ 讀畫面 | ⚠️ 不能 resume | 1.4k★，v1.16.44，MIT | research preview；Windows 需 WSL |
| MCP Agent Mail（Rust） | E | 訊息、討論串、檔案租約 | ✅ | ✅ | ? | ✅ | 321★（原版 2.2k★ 已 deprecated） | 租約是 advisory |
| Beads | E | issue、依賴、認領、記憶 | ✅ | ✅ | ? 經 AGENTS.md | ? 經 AGENTS.md | 29.6k★，v1.4.0 | 需要 Dolt；只處理工作帳本 |
| `agent-sessions` | B' | 瀏覽；回到原工具 resume | ✅ | ✅ | ✅ 限 CLI | ✅ | 971★，v8.0，MIT | **限 macOS** |
| Gas Town | D + E | bead、mail、`gt prime` 注入 | ✅ | ✅ | ❌ | ✅ | 19k★，v1.2.1 | 重；預設 yolo；Windows 需 WSL |
| `ccmanager` | D | 複製 Claude session 到新 worktree | ✅ | ✅ | ❌ | ✅ | 1.3k★，v4.4.11，MIT | 不跨廠商轉移 |
| ACP | C | UI 協定；session 仍屬各 agent | ⚠️ adapter | ⚠️ adapter | ✅ `agy acp`（ACP v1；彙整階段依本機實測更正） | ⚠️ preview | 4.9k★，schema v1.38 | 不轉移 context |
| Conductor | D | 每個任務的 workspace、branch | ✅ | ✅ | ✅ | ❌ | 閉源？（未確認） | macOS；細節未公開 |
| vibe-kanban | D | issue、workspace、diff 評論 | ✅ | ✅ | ❌ | ✅ | 29k★；母公司已結束，社群維護 | 長期維護不確定 |
| `codex-plugin-cc` | C + B | diff、任務文字、整份 Claude transcript（transfer） | 宿主 | 被呼叫 | ❌ | ❌ | 35.9k★，v1.0.6（2026-07），OpenAI | 單向；耗 Codex 額度 |
| Codex `/import` | B | config、skills、hooks、≤50 個 chat（30 天內） | 來源 | 目標 | ❌ | ❌ | 官方 | 單向；匯入形式未說明 |
| PAL `clink` | C | prompt + 歷史 + 檔案路徑；`continuation_id` | ✅ | ✅ | ❌ | ❌ | 11.9k★，最後 release 2025-12 | preset 略過安全確認 |
| `cc-plugin-codex` | C + B | review、rescue；`$cc:transfer` 產生可 resume 的 Claude session | 被呼叫 | 宿主 | ❌ | ❌ | 240★，v1.5.0，Sendbird | 非官方；交接文截斷 |
| Nimbalyst | D | worktree session + 任務追蹤 | ✅ | ✅ | ❌ | ⚠️ alpha | 2.2k★，v0.85.2，MIT | Copilot 仍在 alpha |
| `claude-squad` | D | tmux + worktree | ✅ | ✅ | ? | ? | 9k★，v1.0.20，AGPL-3.0 | 只明列 CC、Codex、Gemini、Aider |
| `claude mcp serve` | C | 只有 Claude Code 的工具 | 被呼叫（工具） | ? | ? | ? | 官方 | 不暴露 agent 推理 |
| Codex app-server | C | thread、turn、item（JSON-RPC） | 經 plugin | 原生 | ❌ | ❌ | 官方，部分 experimental | 非 MCP；面向產品整合 |
| Amp Handoff | A | 目標導向 prompt + 檔案清單 | — | — | — | — | Amp 產品功能 | 只在 Amp 內 |
| opencode（對照） | D' | 不移動，同一 harness 換模型 | 經 Claude Agent | 經 ChatGPT 登入 | — | 經 Copilot OAuth | 233k★，v2.5.1 | 放棄各家 CLI 原生功能 |

**已檢查但剔除或改道**：
- `stravu/crystal`：2026-02 deprecated，改為 Nimbalyst。
- `Dicklesworthstone/mcp_agent_mail`（Python）：deprecated，改用 Rust 版。
- `codex mcp-server`：已移除，改用 app-server。
- `pavbyte/cli-sessions`：1★，不列入。
- `steveyegge/gastown`、`steveyegge/beads`：已搬到 `gastownhall/*`。
- `sst/opencode`：現為 `anomalyco/opencode`。

---

## 8. 未確認／待查

1. `continues` 是否讀取 `agy` CLI 的 `~/.gemini/antigravity-cli/`？README 只列 `~/.gemini/antigravity/`。
2. `agy -p` 非 TTY 的 [#76](https://github.com/google-antigravity/antigravity-cli/issues/76) 和 [#318](https://github.com/google-antigravity/antigravity-cli/issues/318) 是否已修復，以及在哪個版本修復。**已解決大部分（彙整階段）**：兩個 issue 都已關閉，本機沒有重現。確切的修復版本沒有查明；#76 的討論串有留言提到 1.0.15，本機 `agy changelog` 的 1.2.9 與 1.5.5 各有一筆相關修正。見 [09-local-verification.md](09-local-verification.md) §5.1。
3. `agy` 有沒有被其他 agent 呼叫的官方 plugin？本次沒有找到。ACP clients 列表有一個 "agy-remote-wecom" bridge，未查。（已解決的部分：`agy acp` 存在，本機 `agy --help` 實測確認；`agy` 沒有 MCP server 模式，見 [03-antigravity-agy.md](03-antigravity-agy.md) §7.5。）
4. Codex `/import` 匯入的 chat 是完整 transcript 還是摘要？匯入後在 CLI 怎麼 resume？
5. `codex mcp-server` 移除的確切版本號。第三方說是 0.154.0，沒有對照 openai/codex release notes。
6. OpenAI Cookbook《Using PLANS.md》只取得搜尋摘錄，沒有擷取全文。OpenAI〈Harness engineering〉、Anthropic〈harness-design-long-running-apps〉（[連結](https://www.anthropic.com/engineering/harness-design-long-running-apps)）都沒有讀。
7. Codex CLI 的 `/compact`、`/fork`、checkpoint 指令，以及 `codex exec` 的核准 flag，本檔沒有逐一驗證。
8. Conductor 的授權、價格、隔離機制（是否用 worktree）、是否支援 Copilot CLI 或 Gemini。
9. `claude-squad` 實際能否用 `cs -p copilot`、`cs -p agy` 正常運作。
10. PAL `clink` 新增 Copilot 或 `agy` 的 JSON preset 是否可行，以及是否需要新的 output parser。
11. `cass`、Agent Mail 的 "OpenAI/Anthropic Rider" 附加條款內容（可能限制特定公司使用）。
12. Copilot CLI session 同步到 GitHub 帳號的觸發時機，以及能否從另一台機器 resume。
13. Anthropic 有沒有官方的「在 Claude Code 外呼叫 Claude」plugin，例如給 Codex、Copilot 用的。本次沒有找到。
14. 社群 `/handoff` skill 的實際品質與跨工具相容性，本次沒有逐一驗證。

---

## 9. 來源

**廠商文件與工程文章**
- Anthropic — Effective harnesses for long-running agents: https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
- Claude Code — Checkpointing: https://code.claude.com/docs/en/checkpointing
- Claude Code — Headless / programmatic: https://code.claude.com/docs/en/headless
- Claude Code — MCP（Use Claude Code as an MCP server）: https://code.claude.com/docs/en/mcp
- OpenAI — Run long horizon tasks with Codex: https://developers.openai.com/blog/run-long-horizon-tasks-with-codex
- OpenAI Cookbook — Using PLANS.md for multi-hour problem solving: https://developers.openai.com/cookbook/articles/codex_exec_plans
- Codex — MCP server（已移除公告）: https://learn.chatgpt.com/docs/mcp-server
- Codex — App server: https://learn.chatgpt.com/docs/app-server
- Codex — Import（Migrate to Codex）: https://learn.chatgpt.com/docs/import
- Codex — Non-interactive mode: https://developers.openai.com/codex/noninteractive
- GitHub Copilot CLI — Command reference: https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference
- GitHub Copilot CLI — ACP server: https://docs.github.com/en/copilot/reference/copilot-cli-reference/acp-server
- GitHub Copilot CLI — Configuration directory: https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference
- Antigravity CLI — Headless mode: https://antigravity.google/docs/cli/headless
- Amp — Handoff (No More Compaction): https://ampcode.com/news/handoff
- Agent Client Protocol — Agents: https://agentclientprotocol.com/get-started/agents
- Agent Client Protocol — Clients: https://agentclientprotocol.com/get-started/clients
- Conductor docs: https://www.conductor.build/docs/
- Vibe Kanban — shutdown announcement: https://www.vibekanban.com/blog/shutdown
- Spec Kit — Integrations: https://github.github.io/spec-kit/integrations/index.html
- opencode — Providers: https://opencode.ai/docs/providers/

**Repo（README、LICENSE、release；原始碼）**
- https://github.com/yigitkonur/cli-continues
- https://github.com/Dicklesworthstone/coding_agent_session_search
- https://github.com/jazzyalex/agent-sessions
- https://github.com/kbwo/ccmanager
- https://github.com/asheshgoplani/agent-deck
- https://github.com/openai/codex-plugin-cc
- https://github.com/sendbird/cc-plugin-codex
- https://github.com/BeehiveInnovations/pal-mcp-server（`docs/tools/clink.md`）
- https://github.com/BloopAI/vibe-kanban
- https://github.com/smtg-ai/claude-squad
- https://github.com/stravu/crystal、https://github.com/Nimbalyst/nimbalyst
- https://github.com/gastownhall/gastown
- https://github.com/gastownhall/beads
- https://github.com/Dicklesworthstone/mcp_agent_mail、https://github.com/Dicklesworthstone/mcp_agent_mail_rust
- https://github.com/github/spec-kit
- https://github.com/anomalyco/opencode
- https://github.com/agentclientprotocol/agent-client-protocol
- https://github.com/github/copilot-cli
- Issue：https://github.com/google-antigravity/antigravity-cli/issues/76、https://github.com/google-antigravity/antigravity-cli/issues/318
- 成熟度數據鏡像：https://ungh.cc（GitHub API 公開鏡像；npm 版本來自 https://registry.npmjs.org/continues）

**第三方／未驗證（僅供發現線索）**
- Daniel Vaughan — codex mcp-server deprecated: https://codex.danielvaughan.com/2026/08/30/codex-mcp-server-deprecated-migration-app-server-agents-sdk/
- developersdigest — Codex MCP Server Removed: https://www.developersdigest.tech/blog/codex-mcp-server-removed
- opencode-handoff（socket.dev）: https://socket.dev/npm/package/opencode-handoff
- agent-handoff-skill README: https://raw.githubusercontent.com/weirdsky924/agent-handoff-skill/main/README_en.md
- aihero skills-handoff: https://aihero.dev/skills-handoff
- SpecStory resume: https://docs.specstory.com/integrations/terminal-coding-agents/resume
