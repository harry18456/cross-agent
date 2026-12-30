# 跨 agent 知識與 context 共用：研究索引

- 研究日期：2026-12-14 到 2026-12-17
- 目標工具：Claude Code、Codex CLI、Antigravity CLI（`agy`）、GitHub Copilot CLI
- 階段：研究的第一輪（`01` 到 `09`）與第二輪（`10` 到 `15`）完成。第二階段（決定與實作）從 2026-12-18 開始，進行中。
- 本檔的用途：整理事實、選項、還不知道的事。本檔不含建議；決定寫在 [decisions/](decisions/README.md)。
- 本檔已併入 `10` 到 `15`。

## 研究問題

工程師同時使用多個 coding agent。
知識與 context 要怎麼保存，才能在 agent 之間順暢切換？

## 第二階段：決定與實作

研究完成後，使用者把決定交給主 agent。主 agent 依研究結果決定，subagent 實作與測試。

| 內容 | 位置 |
|---|---|
| 決定與原因 | [decisions/](decisions/README.md) |
| 範圍：以專案層為主，全域層選用 | [decisions/0010](decisions/0010-project-layer-first.md) |
| xa 可以用在哪些 repo，以及已知的問題 | [decisions/0011](decisions/0011-trust-boundary.md)、`kit/README.md` 的「限制」 |
| 專案已經有 `CLAUDE.md` 等檔案時，從哪一個開始、不一致時怎麼辦 | [decisions/0012](decisions/0012-any-existing-file-as-start.md) |
| `xa init` 之後，怎麼讓 agent 帶你填完 `AGENTS.md` | [decisions/0013](decisions/0013-guide-command-for-setup.md) |
| 把 xa 包成 Claude Code plugin，以及 session 開始的提醒 | [decisions/0014](decisions/0014-claude-code-plugin.md) |
| 實作：`xa` 小工具、專案模板、`handoff` 與 `resume` skill | `../kit/` |
| Copilot CLI 的本機實測 | [research/16](research/16-copilot-cli-local.md) |
| rulesync 的隔離試用 | [research/17](research/17-rulesync-trial.md) |
| 模板的端到端實測 | [research/18](research/18-kit-e2e-verification.md) |
| 全域層的暫時探針 | [research/19](research/19-global-layer-probes.md) |
| 三個作業系統的使用者層路徑 | [research/20](research/20-global-paths-by-os.md) |
| xa 在 Linux（WSL）的實測 | [research/21](research/21-linux-wsl-verification.md) |
| 設定資料夾被環境變數搬動時的實測 | [research/22](research/22-config-dir-probes.md) |
| Linux 上各工具實際讀哪些檔 | [research/23](research/23-linux-tool-probes.md) |
| Claude Code plugin 的實測：`bin/`、hook、執行檔 | [research/25](research/25-claude-code-plugin.md) |

本檔其他章節仍是研究的整理，維持中性寫法。

## 文件索引

| 檔案 | 主題 | 狀態 |
|---|---|---|
| [research/01-claude-code.md](research/01-claude-code.md) | Claude Code 的原生機制 | 完成 |
| [research/02-codex-cli.md](research/02-codex-cli.md) | Codex CLI 的原生機制 | 完成 |
| [research/03-antigravity-agy.md](research/03-antigravity-agy.md) | Antigravity CLI（`agy`）的原生機制 | 完成 |
| [research/04-copilot-cli.md](research/04-copilot-cli.md) | GitHub Copilot CLI 的原生機制 | 完成；沒有本機驗證 |
| [research/05-open-standards.md](research/05-open-standards.md) | 開放標準：AGENTS.md、Agent Skills、MCP、ACP、A2A、Agent Plugins | 完成 |
| [research/06-sync-tools.md](research/06-sync-tools.md) | 同步工具與手動技巧：單一來源，投射到各 agent 的設定 | 完成 |
| [research/07-shared-memory-knowledge.md](research/07-shared-memory-knowledge.md) | 共用記憶與知識層：memory server、repo 知識庫 | 完成 |
| [research/08-session-handoff-orchestration.md](research/08-session-handoff-orchestration.md) | Session 交接與 agent 互相呼叫 | 完成 |
| [research/09-local-verification.md](research/09-local-verification.md) | 本機實測與補查紀錄：指令檔、skills、junction、引用語法 | 完成 |
| [research/10-llm-wiki-knowledge-layer.md](research/10-llm-wiki-knowledge-layer.md) | LLM 維護的 wiki 與 Markdown 知識層 | 完成 |
| [research/11-code-graph-index-mcp.md](research/11-code-graph-index-mcp.md) | code graph、codebase 索引，經由 MCP 提供給 agent | 完成 |
| [research/12-codebus-local-profile.md](research/12-codebus-local-profile.md) | codebus 的本機紀錄：一個 LLM wiki 加 MCP 的實作 | 完成；只用本機資料 |
| [research/13-knowledge-saas-context-products.md](research/13-knowledge-saas-context-products.md) | 知識庫 SaaS（Notion 等）與現成的 context 產品 | 完成 |
| [research/14-product-integrated-context.md](research/14-product-integrated-context.md) | 整合在產品裡的共用 context：多 agent 終端機、各家平台 | 完成 |
| [research/15-landscape-scan.md](research/15-landscape-scan.md) | 廣度掃描：找出前面沒有涵蓋的做法家族 | 完成 |
| [research/16-copilot-cli-local.md](research/16-copilot-cli-local.md) | Copilot CLI 的本機實測（離線模式） | 完成 |
| [research/17-rulesync-trial.md](research/17-rulesync-trial.md) | rulesync 與 ai-rulez 的隔離試用 | 完成 |
| [research/18-kit-e2e-verification.md](research/18-kit-e2e-verification.md) | 模板與交接 skill 的端到端實測：三棒接力、突然中斷、文件的語言 | 完成 |
| [research/19-global-layer-probes.md](research/19-global-layer-probes.md) | 全域層的暫時探針：Claude 單一 skill junction、`agy` 全域指令檔 | 完成 |
| [research/20-global-paths-by-os.md](research/20-global-paths-by-os.md) | 三個作業系統的使用者層路徑、環境變數、symlink，以及和 xa 的比對 | 完成 |
| [research/21-linux-wsl-verification.md](research/21-linux-wsl-verification.md) | xa 在 Linux（WSL）的實測：symlink、權限、單元測試 | 完成 |
| [research/22-config-dir-probes.md](research/22-config-dir-probes.md) | `CLAUDE_CONFIG_DIR`、`CODEX_HOME`、`COPILOT_HOME` 的隔離實測（Windows），以及不登入的觀察方法 | 完成 |
| [research/23-linux-tool-probes.md](research/23-linux-tool-probes.md) | Claude Code、Codex、Copilot CLI 在 Linux（WSL）的讀檔實測：symlink、檔名大小寫、XDG、設定資料夾變數、Codex 信任表 | 完成 |
| [research/24-orca.md](research/24-orca.md) | Orca：在一個 app 裡執行與協調多個 agent；用對話紀錄交接 | 完成；只有文件與原始碼依據 |
| [research/25-claude-code-plugin.md](research/25-claude-code-plugin.md) | 把 xa 包成 Claude Code plugin 的實測（Windows）：不安裝就執行、`bin/`、`SessionStart` hook、執行檔、輸出編碼 | 完成；只測了 Windows，用 `--plugin-dir` 與本機的 marketplace |

每份文件的規則：

1. 每個事實附上一手來源連結（官方文件、官方 repo、規格本身）。
2. 無法驗證的項目列在文件結尾的「未確認／待查」。
3. `01` 到 `08` 中被 `09` 更正或補充的位置，原檔內有「彙整階段」註記。
4. `12` 的對象是使用者自己的專案。它只用本機資料，沒有對外查詢。

## 兩輪研究的範圍

| 輪次 | 檔案 | 看的是什麼 |
|---|---|---|
| 第一輪 | `01` 到 `05`、`09` | 每個 agent 自己的特性，以及它們共通的標準 |
| 第一輪 | `06` 到 `08` | 網路上的做法：同步工具、記憶 server、repo 知識庫、交接 |
| 第二輪 | `10` 到 `15` | 把知識整合成一層、再提供給多個 agent 的做法 |

第二輪補上的主題：

| 主題 | 第一輪的狀態 | 第二輪 |
|---|---|---|
| LLM 維護的 wiki、Obsidian | `07` 各有一小節 | `10`、`12` |
| code graph 與 codebase 索引 | 沒有涵蓋 | `11` |
| 知識庫 SaaS、商業 context 產品 | 沒有涵蓋 | `13` |
| 多 agent 終端機與工作區 | `08` 只看協調與交接 | `14` 看它們共用哪些 context |
| 其他做法家族 | 沒有涵蓋 | `15` |

## 怎麼讀這份文件

| 想知道的事 | 看哪一節 |
|---|---|
| 這台機器現在的狀態 | 本機現況 |
| 哪個工具讀哪個檔案 | 相容性矩陣 |
| 網路上有哪些做法 | 做法分類 |
| 研究涵蓋了什麼、還缺什麼 | 兩輪研究的範圍 |
| 哪些說法有量測數據 | 證據 |
| 還沒決定的事與選項 | 開放問題與選項 |
| 哪些已經實測、哪些還沒 | 實測狀態 |

## 名詞

| 名詞 | 意思 |
|---|---|
| junction | Windows 的資料夾連結。它是一個資料夾入口，指向另一個資料夾。兩個路徑看到的是同一份檔案。它只能指向本機的資料夾。建立它不需要管理員權限。 |
| symlink | 符號連結。它可以指向檔案或資料夾。在 Windows 建立它需要 Developer Mode 或管理員權限。 |
| 漂移（drift） | 同一份內容有多個複本。複本各自被修改後，內容不再一致。 |
| frontmatter | `SKILL.md` 開頭用 `---` 包住的設定區塊，例如 `name` 與 `description`。 |
| headless | 不開互動畫面，用一行指令執行 agent，例如 `claude -p "..."`。 |
| MCP | agent 呼叫外部工具的共通介面。提供工具的一方叫 MCP server。 |
| LLM wiki | 由 agent 撰寫並持續更新的一組 Markdown 頁面。頁面之間互相連結。 |
| code graph | 從程式碼解析出的關係圖，例如哪個函式呼叫哪個函式。 |
| embedding | 把文字轉成數字向量。意思相近的文字，向量也相近。語意搜尋靠它運作。 |
| prompt injection | 外部內容裡藏了指令，agent 讀到後照做。 |

## 本機現況（2026-12-14 實測）

這一節記錄這台機器目前的狀態。

### 已安裝版本

| 工具 | 指令 | 版本 | 備註 |
|---|---|---|---|
| Claude Code | `claude` | 2.1.346 | |
| Codex CLI | `codex` | 0.177.4 | |
| Antigravity CLI | `agy` | 1.5.30 | 研究開始時是 1.5.21。它在測試中自動更新（`09` §1）。 |
| GitHub Copilot CLI | `copilot` | 未安裝 | PATH 上只有 VS Code 的 shim。`~/.copilot/` 目錄已存在。 |
| Gemini CLI | `gemini` | 0.42.0 | 不在目標工具內。它與 `agy` 共用 `~/.gemini/`。 |

### 全域指令檔

| 檔案 | 大小 | 最後修改 |
|---|---|---|
| `~/.claude/CLAUDE.md` | 994 bytes | 2026-07-22 |
| `~/.claude/RTK.md` | 460 bytes | 2026-10-08 |
| `~/.codex/AGENTS.md` | 779 bytes | 2026-09-22 |
| `~/.codex/RTK.md` | 554 bytes | 2026-10-08 |
| `~/.gemini/GEMINI.md` | 4440 bytes | 2026-05-15 |
| `~/.copilot/copilot-instructions.md` | 不存在 | |

### 全域 skills 目錄

| 目錄 | 資料夾數 | 備註 |
|---|---|---|
| `~/.claude/skills/` | 42 | 其中 41 個有 `SKILL.md`。 |
| `~/.gemini/config/skills/` | 16 | `agy` 與 Antigravity App 共用。 |
| `~/.gemini/skills/` | 10 | `agy` 把它排在最高優先。 |
| `~/.agents/skills/` | 3 | 同層有 `.skill-lock.json`（version 3），記錄 1 個從 GitHub 安裝的 skill。 |
| `~/.codex/skills/` | 2 | 另有 `.system/`（4 個內建 skill）。 |
| `~/.copilot/skills/` | 1 | |

共 6 個目錄。

### 觀察

1. 三個全域指令檔（`CLAUDE.md`、`AGENTS.md`、`GEMINI.md`）各自獨立維護。大小都不同。
2. 重複的 skill 都是複本，不是 symlink 或 junction。
3. `officecli` 有 3 份複本（`~/.agents`、`~/.claude`、`~/.copilot`）。3 份的 `SKILL.md` 內容相同。
4. `spec-codex-orchestrate` 有 2 份複本（`~/.agents`、`~/.claude`）。2 份的 `SKILL.md` 內容不同。`~/.agents` 那一份在 Codex 的設定中被停用（`[[skills.config]]`，`enabled = false`）。差異是刻意的還是漂移，尚未判斷。
5. `RTK.md` 有 2 份（`~/.claude`、`~/.codex`）。2 份內容不同。原因尚未判斷。

### 實測發現的本機狀況

第 1 到 5 點的細節在 `09` 的 §4.4、§5.2、§6。第 6 點在 `12` §7。

1. **這台機器不能建立檔案 symlink。** 不提權時，Windows 回報需要系統管理員權限。Developer Mode 沒有開啟。
2. **這台機器可以建立目錄 junction。** 不需要提權。
3. **Git 的系統設定是 `core.symlinks=false`。** repo 內的 symlink 在 checkout 後會變成文字檔。
4. **`~/.codex/AGENTS.md` 有一行 `@` 引用，指向 `~/.codex/RTK.md`。** Codex 不展開 `@`。所以 `RTK.md` 的內容目前沒有自動進入 Codex 的 context。同樣的寫法在 Claude Code 有效：`~/.claude/CLAUDE.md` 的 `@RTK.md` 有被展開（`09` §3）。
5. **`~/.codex/skills/` 的 2 個 skill 沒有出現在 Codex 送給模型的清單。** 原因沒有查明。
6. **`codebus` 的 MCP 註冊目前不能用。** Claude Code 與 Codex 的註冊都指向一個不存在的執行檔。原因沒有查明。

另外兩項：

- Codex 的 memories 功能沒有開啟。`~/.codex/memories/` 是空的。
- 本機 skill 用到 4 種不在 Agent Skills 規格內的 frontmatter 欄位：`disable-model-invocation`、`version`、`tools`、`model`。

## 相容性矩陣

這一節合併 `01` 到 `05`、`08`、`09`、`16` 的結果。來源連結在對應的研究檔內。

- 版本：Claude Code 2.1.346、Codex CLI 0.177.4、`agy` 1.5.30、Copilot CLI 1.0.125。
- 標「實測」的格子：本機執行後確認，細節在 `09`。
- 沒有標記的格子：依據是官方文件或原始碼，沒有在本機執行。
- Copilot CLI 欄：`16` 用 1.0.128 的離線模式實測了大部分格子，標「實測，`16`」。離線模式不呼叫模型，只記錄 CLI 送給模型的內容。

### 專案層指令檔

| 項目 | Claude Code | Codex CLI | `agy` | Copilot CLI |
|---|---|---|---|---|
| `AGENTS.md` | 讀，有條件（註 1；實測） | 讀（實測） | 讀（實測） | 讀（實測，`16`） |
| `CLAUDE.md` | 讀（實測） | 預設不讀（註 2；實測） | 不讀（實測） | 讀（實測，`16`） |
| `GEMINI.md` | 不讀 | 預設不讀（註 2） | 讀 | 讀 |
| `.github/copilot-instructions.md` | 不讀 | 不讀，也無法設定 | 不讀 | 讀 |
| `.claude/rules/*.md` | 讀（實測） | 不讀 | 不讀 | 讀；沒有 frontmatter 時整份放入（實測，`16`） |
| 子目錄的 `AGENTS.md` | 讀到該目錄的檔案時才載入 | 只讀 project root 到 cwd 之間的每一層 | 不讀 | 官方兩頁說法不一致 |
| 多個指令檔並存 | 預設二選一（註 1；實測） | 每個目錄只取一個檔 | 全部累加 | 全部合併（註 3；實測，`16`） |
| 引用語法 | `@path`，內嵌內容（實測）；最多 4 層 | 沒有。`@` 開頭的行以原文保留（實測） | `@[label](path)` 內嵌（實測）；`@file` 不內嵌（實測） | `@相對路徑` 內嵌（實測，`16`）；遞迴沒有測；`GEMINI.md` 內不展開 |
| 大小限制 | 建議每檔少於 200 行 | 合計 32 KiB，超過截斷 | 單檔 24,000 bytes，超過截斷 | 官方文件沒有寫數值 |

- 註 1：Claude Code 從 v2.1.277 起讀 `AGENTS.md`。專案目錄或上層有 `CLAUDE.md`、`.claude/CLAUDE.md`、`CLAUDE.local.md` 任一個時，它預設不讀 `AGENTS.md`。`/config` 的 Project instructions 設成 `claude-md-and-agents-md` 後，兩種檔案都讀。
  - 實測確認：`CLAUDE.md` 與 `CLAUDE.local.md` 都會讓 `AGENTS.md` 停止載入。`.claude/rules/` 不會。使用者層的 `~/.claude/CLAUDE.md` 也不會。
  - 實測（`18` §6）：設定鍵是 `pluginConfigs["cc-plugin-agents-md@builtin"].options.instructionFiles`。值為 `claude-md-and-agents-md` 時兩個檔都載入。這個鍵只從使用者設定、`--settings`、managed settings 讀取。
  - 實測（`18` §3）：`--setting-sources` 不含 `user`，而且專案在家目錄底下時，`~/.claude/CLAUDE.md` 被當成專案檔，`AGENTS.md` 因此不載入。
- 註 2：Codex 的 `project_doc_fallback_filenames = ["CLAUDE.md"]` 讓它在沒有 `AGENTS.md` 的目錄改讀 `CLAUDE.md`。
- 註 3：Copilot CLI 只在內容完全相同時去重（文件；實測，`16`）。`CLAUDE.md` 只寫 `@AGENTS.md` 時，`AGENTS.md` 的內容送出 2 次（實測，`16` C3）。

**引用語法互不相容（實測）。** 同一個 `AGENTS.md` 內的兩種引用行，三個工具的處理結果：

| `AGENTS.md` 內的一行 | Claude Code | Codex CLI | `agy` |
|---|---|---|---|
| `@other.md` | 內嵌 `other.md` 的內容 | 原文保留，不內嵌 | 不內嵌 |
| `@[label](other.md)` | 不內嵌 | 原文保留，不內嵌 | 內嵌 `other.md` 的內容 |

Copilot CLI 內嵌 `@other.md`（實測，`16` C7）。`@[label](other.md)` 沒有測。

### 使用者層（全域）指令檔

| 工具 | 全域指令檔 |
|---|---|
| Claude Code | `~/.claude/CLAUDE.md`、`~/.claude/rules/*.md` |
| Codex CLI | `~/.codex/AGENTS.override.md`；沒有時用 `~/.codex/AGENTS.md` |
| `agy` | `~/.gemini/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.gemini/config/AGENTS.md`、`~/.gemini/config/GEMINI.md`、`~/.gemini/config/rules/*.md` |
| Copilot CLI | `~/.copilot/copilot-instructions.md`、`~/.copilot/instructions/**/*.instructions.md`、`COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 指定的目錄 |

- 沒有任何工具讀另一個工具的全域檔。全域檔的位置也沒有標準。
- `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 指定的目錄內，文件只列出 `AGENTS.md` 與 `*.instructions.md` 兩種檔名。
  - 實測（`16` C10）：該目錄的 `AGENTS.md` 只列出路徑，不內嵌，適用範圍限該目錄。`*.instructions.md`（`applyTo: "**"`）整份內嵌。
- Copilot CLI 讀 `$COPILOT_HOME/copilot-instructions.md`（實測，`16` C8）。`COPILOT_HOME` 預設是 `~/.copilot`。
- `agy` 讀 `~/.gemini/config/AGENTS.md`（實測，`19`）。
- 全域檔的引用行為沒有實測。專案層的結果見上表。

### Skills

| 項目 | Claude Code | Codex CLI | `agy` | Copilot CLI |
|---|---|---|---|---|
| 專案層目錄 | `.claude/skills/` | `.agents/skills/` | `.agents/skills/` | `.github/skills/`、`.agents/skills/`、`.claude/skills/` |
| 使用者層目錄 | `~/.claude/skills/` | `~/.agents/skills/`、`~/.codex/skills/`（deprecated；註 4） | `~/.agents/skills/`、`~/.gemini/config/skills/`、`~/.gemini/skills/`、`~/.gemini/antigravity-cli/skills/` | `~/.copilot/skills/`、`~/.agents/skills/` |
| 讀 `.agents/skills/` | 否（實測） | 是（實測） | 是（實測） | 是（實測，`16`） |
| 讀 `~/.agents/skills/` | 否（實測） | 是（實測） | 是，1.5.16 起（實測） | 是；設了 `COPILOT_HOME` 時不讀（實測，`16`） |
| 讀專案的 `.claude/skills/` | 是（實測） | 否（實測） | 否（實測）；可用 `.agents/skills.json` 指過去（實測） | 是（實測，`16`） |
| 讀 `~/.claude/skills/` | 是；單一 skill junction 也列出（實測，`19`） | 否 | 否 | 否（實測，`16`） |
| 整個 skills 目錄是 junction | 跟隨（實測） | 跟隨（實測） | 跟隨（實測） | 跟隨（實測，`16`） |
| 單一 skill 資料夾是 junction | 跟隨（實測） | 跟隨（實測） | **不列出（實測）** | 跟隨（實測，`16`） |
| skill 資料夾是 symlink | 是 | 是 | 文件沒有記載 | 文件沒有記載 |
| 指向額外目錄的設定 | `--add-dir` | 沒有這種設定 | `.agents/skills.json` 的 `entries`（實測） | `COPILOT_SKILLS_DIRS`、`skillDirectories`、`/skills add` |
| frontmatter 有不認得的欄位 | — | 照常列出（實測） | 照常列出（實測） | 文件沒有記載 |
| `name` 和資料夾名稱不同 | — | 照常列出，用 frontmatter 的名稱（實測） | 照常列出，用 frontmatter 的名稱（實測） | 文件沒有記載 |

- 註 4：本機的 Codex 0.177.4 沒有列出 `~/.codex/skills/` 內的 2 個 skill（`09` §4.4）。
- 四個工具都採用 Agent Skills 格式（`SKILL.md`）。
- Agent Skills 規格定義 6 個 frontmatter 欄位：`name`、`description`、`license`、`compatibility`、`metadata`、`allowed-tools`。
- `argument-hint`、`user-invocable`、`disable-model-invocation` 不在規格內。Claude Code 與 Copilot CLI 的官方文件都有記載這 3 個欄位。
- `allowed-tools` 的分隔符號不一致：規格用空白，Copilot CLI 用逗號或 YAML 陣列。
- skills 的實測只確認「工具有沒有列出這個 skill」。沒有測 skill 被觸發後的執行，也沒有測擴充欄位有沒有作用。
- symlink 沒有在本機測，因為這台機器無法建立。
- `agy` 的 `.agents/skills.json`：changelog 1.5.2 說指向 workspace 之外的項目會被略過。官方文件說絕對路徑與 `~` 路徑可以用。兩者不一致，沒有實測。

**一份實體，四個工具都列出（實測）。** 專案層的配置如下：

```
<專案>/.agents/skills/<name>/SKILL.md          實體
<專案>/.claude/skills  →  <專案>/.agents/skills   目錄 junction
```

Claude Code、Codex、`agy` 都列出同一個 skill。Copilot CLI 也只列出 1 次（實測，`16` C5）。全域目錄改用單一 skill 的 junction（實體在 `~/.agents/skills/`），Claude Code 與 `agy` 都列出（實測，`19`）。

### MCP 設定

| 項目 | Claude Code | Codex CLI | `agy` | Copilot CLI |
|---|---|---|---|---|
| 專案層 | `.mcp.json`（實測，`18` §7） | `.codex/config.toml`（需 trusted；實測，`18` §7） | `.agents/mcp_config.json`（實測，`18` §7） | `.mcp.json`、`.github/mcp.json` |
| 使用者層 | `~/.claude.json` | `~/.codex/config.toml` | `~/.gemini/config/mcp_config.json` | `~/.copilot/mcp-config.json` |
| 格式 | JSON，`mcpServers` | TOML，`[mcp_servers.<name>]` | JSON，`mcpServers`；遠端用 `serverUrl` 或 `url` | JSON，`mcpServers`；`tools` 可以省略，預設全部（實測，`16`） |
| 讀專案的 `.mcp.json` | 是 | 否 | 否，會忽略 | 是；資料夾要先被信任（實測，`16`） |
| 傳輸 | stdio、http、sse、ws | stdio、Streamable HTTP | stdio、Streamable HTTP；不支援 SSE | `local` 或 `stdio`、`http`（Streamable HTTP）、`sse` |

MCP 的 client 設定檔沒有標準。提案 SEP-2633 在 2026-11-27 關閉，沒有合併。實測：Claude Code、Codex、`agy` 經由各自的設定檔，呼叫到同一個 stdio server（`18` §7）。Copilot CLI 見 `16`（離線模式）。

- `codex exec` 呼叫 MCP 工具前要核准：`mcp_servers.<server>.tools.<tool>.approval_mode = "approve"`。只信任專案不夠（實測，`18` §7）。
- `agy` 的 headless 模式要在允許清單加 `mcp(<server>/<tool>)`。`agy mcp list` 不列出 `.agents/mcp_config.json` 的 server（實測，`18` §7）。
- Claude Code 的 `claude -p` 不經核准就載入 `.mcp.json` 的 server。互動模式第一次會詢問（`18` §7）。
- 用某些 GitHub 帳號時，組織的 Copilot policy 會停用第三方 MCP server（`16` §1.3）。

### 記憶

| 項目 | Claude Code | Codex CLI | `agy` | Copilot CLI |
|---|---|---|---|---|
| 機制 | auto memory | memories | `/learn`，需要使用者核准 | Copilot Memory |
| 預設 | 開 | 關 | 沒有自動記憶 | 伺服器端 |
| 位置 | `~/.claude/projects/<repo>/memory/` | `~/.codex/memories/` 或 `memories_v2/` | 寫進規則或 skill 的 Markdown，例如 `.agents/rules/<name>.md` | GitHub 伺服器；沒有本機檔 |
| 格式 | Markdown：`MEMORY.md` 索引加主題檔 | Markdown 加 SQLite | Markdown | 無法直接讀；可匯入 JSONL |
| 可以搬位置 | 可以，`autoMemoryDirectory` | 沒有專用設定；只能改 `CODEX_HOME`，整個 Codex 設定會一起搬 | 檔案在 repo 內，可進版控 | 不行 |

四個工具的記憶設計都不同。沒有任何工具自動讀另一個工具的記憶。這一節沒有任何實測。

### Session 與互相呼叫

| 項目 | Claude Code | Codex CLI | `agy` | Copilot CLI |
|---|---|---|---|---|
| 對話紀錄 | `~/.claude/projects/<cwd>/<id>.jsonl` | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` | `~/.gemini/antigravity-cli/conversations/<id>.db`，另有 `transcript.jsonl` | `~/.copilot/session-state/<id>/events.jsonl` |
| 格式穩定性 | 官方說是內部格式，會改變 | 官方說不是穩定介面 | 沒有文件 | schema 未公開 |
| 匯出 | `/export`，純文字 | `/export`，Markdown | 沒有 | `/share`、`--share=PATH`，Markdown |
| headless 指令 | `claude -p`（實測） | `codex exec` | `agy -p`（實測） | `copilot -p`（實測，`16`，離線模式） |
| 當 MCP server | `claude mcp serve`，只開放工具 | 沒有，已移除 | 沒有 | 沒有 |
| ACP | 需要 adapter | 需要 adapter | `agy acp` | `copilot --acp`，public preview |
| 官方匯入指令 | `/import codex\|gemini\|cursor` | `/import`：Claude Code、Cursor，含最近的對話 | `agy plugin import claude\|gemini`、`/migrate-agent-settings` | 沒有匯入指令；它直接讀 Claude Code 的專案層檔案 |

- 四個 CLI 的官方匯入指令都是一次性複製，不會持續同步。
- 例外不在 CLI：ChatGPT 桌面 app 從 Claude Code 匯入時，可以開啟自動更新（`14` §3.3）。
- 四個工具唯一共通的互相呼叫介面是 headless 指令。
- `agy -p` 在輸出導向檔案與 pipe 時都正常（實測）。過去的兩個非 TTY issue 都已關閉。
- 從 Git Bash 呼叫 `agy -p "/<指令>"` 時，要加 `MSYS_NO_PATHCONV=1`。否則 slash command 會被改寫成路徑（實測）。
- `agy` 會在執行時自動更新。呼叫它的 script 無法假設版本固定（實測）。
- `agy -p` 有一個指令被允許清單擋下時，整個回合就結束。結束碼仍是 0，回答是空字串，結果事件的 `denied_actions` 有紀錄（實測，`18` §5.2）。
- Codex 的 `workspace-write` 沙盒把 `.agents/` 當成唯讀，和 `.git/` 一樣（實測，`18` §5.2）。
- Codex 在 Windows 用另一個帳號執行 shell 指令。這個帳號建立的部分檔案，例如 Python 3.13 的 `.pytest_cache`，使用者與其他 agent 讀不到也刪不掉（實測，`18` §5.6）。
- 用繁體中文、不提 skill 名稱要求交接或接手時，三個工具都用了 `handoff` 與 `resume`（實測，`18` §8）。
- session 突然中斷時，只有寫進檔案的決定留得下來。`AGENTS.md` 要求「決定先寫下來，再寫程式」之後，接手的工具才遵守那些決定（實測，`18` §13）。
- 沒有規則時，agent 寫進 `docs/` 的語言不固定。`AGENTS.md` 寫明語言之後，三個工具都照著寫（實測，`18` §14）。

### Hooks、subagent、plugin

| 項目 | Claude Code | Codex CLI | `agy` | Copilot CLI |
|---|---|---|---|---|
| hooks 設定 | `settings.json` 的 `hooks` | `hooks.json`，位於 `~/.codex/` 與 `.codex/` | `hooks.json`，位於 `~/.gemini/config/` 與 `.agents/` | `.github/hooks/*.json`、`~/.copilot/hooks/*.json`；也讀 `.claude/settings.json` 的 `hooks` |
| 和 Claude hooks 格式的關係 | 原生 | 事件名與結構一致；官方沒有聲稱相容 | 結構與 payload 都不同 | 官方明載相容 |
| subagent 定義 | `.claude/agents/*.md` | `.codex/agents/*.toml` | `.agents/agents/*.md` | `.github/agents/*.agent.md`；也讀 `.claude/agents/` |
| plugin manifest | `.claude-plugin/plugin.json` | Agent Plugins 的 `plugin.json`；也讀 `.claude-plugin/` | `plugin.json` 或 `.antigravity-plugin/`；可匯入 Claude plugin | Agent Plugins 的 `plugin.json`；也讀 `.claude-plugin/` |

Hooks 與 subagent 定義沒有標準。Agent Plugins 1.0.0 明文排除這兩項。

這一節的實測只有 Claude Code 的兩項（`25`，Windows）：

- plugin 的 `bin/` 在 Bash tool 與 PowerShell tool 的 PATH 上，在 hook 的指令裡不在。
- `SessionStart` hook 的工作目錄是啟動 Claude Code 的資料夾，stdout 會送到模型。

其他都沒有實測。

## 共用程度總表

| 項目 | 四個工具中有幾個可以直接共用 | 共用的路徑或介面 |
|---|---|---|
| 專案層指令檔 | 4 個（Claude Code 有條件） | `AGENTS.md` |
| 專案層 skills | 3 個；Claude Code 除外 | `.agents/skills/` |
| 專案層 skills，加一個目錄 junction | 實測 4 個（Copilot CLI 見 `16`） | `.agents/skills/` 是實體；`.claude/skills` 是 junction |
| 使用者層 skills | 3 個；Claude Code 除外 | `~/.agents/skills/` |
| 專案層 MCP 設定 | 2 個：Claude Code、Copilot CLI | `.mcp.json` |
| headless 呼叫 | 4 個 | 各自的 `-p` 或 `exec` 指令 |
| repo 內的 Markdown 檔 | 4 個 | agent 直接讀檔 |
| 同一個 MCP server | 4 個。Claude Code、Codex、`agy` 實測（`18` §7）；Copilot CLI 離線模式實測（`16`） | stdio 或 Streamable HTTP。設定檔要為每個工具各寫一份 |
| 指令檔內的引用語法 | 0 個共通 | 三種語法互不相容 |
| 全域指令檔 | 0 個 | 沒有共用位置 |
| 記憶 | 0 個 | 沒有共用格式 |
| 對話紀錄 | 0 個 | 沒有共用格式 |
| hooks、subagent | 0 個原生共用；Copilot CLI 可讀 Claude Code 的格式 | 沒有標準 |

## 做法分類

網路上的做法分成九類。每一類解決的問題不同，可以同時採用。

先看它們共用的是什麼：

| 共用的東西 | 意思 | 類別 |
|---|---|---|
| 設定 | 指令檔、skills、MCP 設定 | A、B |
| 知識 | 專案怎麼運作、為什麼這樣設計、程式碼在哪裡 | C、D、F、G、H |
| 進行中的任務 | 做到哪裡、下一步是什麼 | E、I |

「知識」有五類。差別在誰整理、放在哪裡、agent 怎麼讀：

| 類別 | 誰整理 | 通常放在哪裡 | agent 怎麼讀 |
|---|---|---|---|
| C. repo 當知識庫 | 人，或人要求 agent 寫 | repo 內的檔案 | 直接讀檔 |
| D. 共用記憶 server | 從對話自動擷取，或 agent 主動寫入 | 本機或雲端的 server；少數是 Markdown 檔 | MCP；部分用 hook 自動注入 |
| F. LLM 維護的 wiki | LLM 讀來源後撰寫並更新 | repo 內的目錄，或獨立的 vault | 直接讀檔、skill、MCP |
| G. code graph 與索引 | 程式解析程式碼 | 本機資料庫；部分在雲端 | MCP |
| H. 知識 SaaS 與商業產品 | 人與團隊平常就寫在那裡 | 雲端服務 | 遠端 MCP |

九類的比較：

| 類別 | 做法 | 解決的問題 | 代表 | 四個工具的涵蓋 | 主要代價 | 研究檔 |
|---|---|---|---|---|---|---|
| A | 靠標準檔案，不裝工具 | 專案層指令、專案層 skills | `AGENTS.md`、`.agents/skills/` | 指令 4 個；skills 3 個 | 全域層沒有共用位置 | `05`、`06` 第 4 節 |
| B | 單一來源，再產生或連結到各工具 | 全域指令、skills、MCP、hooks | 產生複本：rulesync、ai-rulez。建立連結：`skills` CLI、skillshare。MCP：add-mcp | rulesync 與 ai-rulez 涵蓋 4 個 | 多一個工具與一個來源目錄；工具之間會互相刪檔 | `06` |
| C | repo 當知識庫 | 專案知識、決策、規格 | `docs/` 加上當地圖用的 `AGENTS.md`、ADR、spec-kit、OpenSpec | 4 個，不需要設定 | 沒有自動擷取；靠紀律與 CI 維護 | `07` Part B |
| D | 共用記憶 server | 自動累積的記憶 | 4 個工具都有原生 hooks：Hindsight、agentmemory。靠 MCP：basic-memory、Serena | 2 個專案涵蓋 4 個 | 多數有 LLM 費用與資料外送（改用本機模型可避免）；專案壽命短；污染會擴散是推論 | `07` Part A、§D7 |
| E | 交接與互相呼叫 | 進行中的任務換 agent | repo 內的交接檔；headless 指令；`codex-plugin-cc`；`continues`、`cass` | 交接檔與 headless 涵蓋 4 個；真正的 session 轉移只找到 Claude Code 與 Codex 之間的通道 | 交接檔靠紀律；轉換工具依賴不穩定的格式 | `08` |
| F | LLM 讀來源，寫成互相連結的 Markdown，再持續更新 | 專案知識、跨來源的整理 | OpenWiki、obsidian-wiki、SwarmVault、codebus | 為 4 個工具都寫安裝方式的有 OpenWiki、obsidian-wiki、SwarmVault。codebus 的一鍵註冊只有 Claude Code 與 Codex | 建置與更新花 token；內容會過時或出錯；自架的產生器有高分 CVE | `10`、`12` |
| G | 把程式碼解析成圖或向量，經 MCP 查詢 | 找程式碼、看影響範圍 | codebase-memory-mcp、code-review-graph、graphify、GitNexus、Serena | 文件涵蓋 4 個的有 codebase-memory-mcp、code-review-graph、graphify、Serena（Antigravity 沒有區分 CLI 與 IDE） | 工具定義佔 context；stdio 是每個 client 一個 process；索引不受信任的 repo 有攻擊面 | `11` |
| H | 知識留在雲端服務，agent 經遠端 MCP 讀寫 | 團隊文件、ticket、跨部門的知識 | Notion、Atlassian、Linear、Slack、GitHub；Augment、Unblocked、Supermemory | 4 個都有設定文件的只有 GitHub MCP server 與 ToolHive。Notion 接近 | agent 的權限等於連線帳號的權限；有 prompt injection 的公開案例；要訂閱或帳號 | `13` |
| I | 一個 app 同時開多個 agent（多 agent 終端機、工作區） | 同時看多個 agent、轉送任務 | Better Agent Terminal、Herdr、Warp、Paradev、Emdash | 明列 4 個的有 Herdr、Warp、Paradev、Emdash、AionUi、agent-deck、Rove | 多數不保存知識，也不共用 agent 的設定；產品改名與轉型快 | `14` |

對照組：一個工具跑多家模型。Copilot CLI 可以跑 Claude、GPT、Gemini 模型。opencode 也是這個做法。這個做法減少換工具的次數，代價是放棄各家 CLI 的原生功能。

`15` 另外找到 6 個家族。它們多半屬於組織層，或還是草案，所以沒有列入上表：

| 家族 | 做什麼 | 和四個工具的關係 |
|---|---|---|
| 模型 API gateway 與 proxy | 把模型流量改送到一個 gateway，做路由、計費、記錄 | 四個工具都有接點。沒有找到能同時替四個工具注入記憶的 proxy |
| git 原生的 session 紀錄 | 把對話紀錄或歸因存進 git，例如 Entire CLI | 紀錄跟著 repo 走，但不會自動變成下一個 agent 的 context |
| 帶 lockfile 的 agent 套件管理 | 把指令、skills、MCP 當相依套件管理，例如 APM | 規格 OpenAPM v0.1 還是 working draft |
| 跨工具的組織政策派送 | 管理員統一派送設定 | 四家格式不同。跨工具的只找到 Databricks 的 Beta 功能，不含 `agy` |
| 聊天產品的記憶層 | 瀏覽器聊天頁的記憶 | 到不了四個 CLI |
| 交換格式草案 | 記憶、trajectory、歸因的中立格式 | 四個工具都還沒實作 |

細節在 `15` §2。

### 各類別的關鍵事實

**A. 靠標準檔案**

- 專案根目錄放一個 `AGENTS.md`，4 個工具都會讀。Claude Code、Codex、`agy` 已實測。
- Claude Code 的條件：版本 2.1.277 以上，而且專案內沒有 `CLAUDE.md`、`.claude/CLAUDE.md`、`CLAUDE.local.md`。
- `.agents/skills/` 與 `~/.agents/skills/` 有 3 個工具會讀。Claude Code 只讀 `.claude/skills/`。
- 引用語法不能共用。`AGENTS.md` 內的引用行只對一個工具有效。

**B. 單一來源加同步工具**

- 明確支援 4 個目標工具的產生器只有 rulesync 與 ai-rulez。
- `skills` CLI 把 Codex、Copilot、Antigravity 當成直接讀 `.agents/skills/` 的工具。它只為 Claude Code 另外建立連結。
- Windows 的限制：目錄可以用 junction，不需要管理員權限。單一檔案的 symlink 需要 Developer Mode 或管理員權限。這台機器的實測結果相同。
- junction 的限制（實測）：`agy` 不列出「單一 skill 資料夾是 junction」的 skill。整個目錄是 junction 時沒有這個問題。
- 風險：rulesync 的 global 模式加上 `--delete`，會刪掉 `~/.agents/skills/` 內其他工具安裝的 skill。同一個目錄只能交給一個工具管理。

**C. repo 當知識庫**

- OpenAI 的做法：`AGENTS.md` 約 100 行，只當地圖。`docs/` 是知識的正式來源。CI 與一個定期執行的 agent 負責維護。這是單一團隊的經驗報告。
- 規格工具 spec-kit 與 OpenSpec 都支援 4 個目標工具。

**D. 共用記憶 server**

- 多數方案用 LLM 做摘要。對話內容會送到第三方，除非改用本機模型。
- Graphiti MCP 的 README 明說它沒有認證、沒有授權、沒有 injection 防護。
- 這個領域的專案變動很快。研究期間就發現多個專案已經封存、改名或換組織。

**E. 交接與互相呼叫**

- Anthropic 與 OpenAI 對長任務的建議相同：把狀態寫進 repo 內的檔案，不依賴對話紀錄。
- `codex mcp-server` 已經移除。舊教學把 Codex 掛成 MCP 工具的做法都失效了。
- 其他跨工具接續工具的做法是：讀對話紀錄，產生一段截斷的 Markdown，當成新 session 的第一個 prompt。`continues` 預設只帶最近 10 則訊息。

**F. LLM 維護的 wiki**

- 共同的來源是 Karpathy 的 gist〈LLM Wiki〉（2026-04-04）。它是概念文件，沒有談程式碼 repo、驗證、secret、多 agent。
- 給程式碼用的實作多把 wiki 放在 repo 內，隨 git 走。
- 驗證有三種做法：內容綁到行號、標記確定程度、先用固定規則檢查再由 LLM 複查。
- 不少工具沒有自己的模型。它們用 `claude -p` 或 `codex exec` 驅動已安裝的 agent。
- codebus 屬於這一類。它的 MCP server 唯讀，有 4 個工具。wiki 在 `.codebus/wiki/`，Claude Code 的 Grep 從 repo 根目錄掃不到它（實測，`12`）。

**G. code graph 與索引**

- 主流做法是在本機用 tree-sitter 解析程式碼，不需要 LLM。結果存進 SQLite 或內嵌的圖資料庫。
- 從程式碼推導的圖可以隨時重建。它不含決策與理由（推論）。
- 一份索引給多個 agent 時要看 process 模型。stdio 是每個 client 各啟一個 process。GitNexus 建議多 agent 時改開一個 HTTP server。
- Claude Code、Codex、Copilot CLI 內建的是 grep 或 glob 類搜尋。`agy` 的文件說它會索引 workspace，沒有說是哪一種索引。
- 沒有任何專案的文件寫出 `agy` 這個名稱。它們只寫 Antigravity。

**H. 知識 SaaS 與商業產品**

- Notion、Atlassian、Linear、Slack、Google Workspace、GitHub 都有自家的遠端 MCP server，用 OAuth 登入。
- Linear 與 GitHub 有唯讀端點。Notion 沒有。
- `agy` 欄最常是「文件沒有記載」。`agy` 本身支援遠端 MCP 與 OAuth，所以沒有文件不代表不能接（推論）。
- tool 定義佔 context。Anthropic 量到 5 個 server、58 個工具約 55K tokens。
- 服務會消失。Smithery 的 MCP 代管在 2026-10-31 關閉。MetaMCP、Klavis、ByteRover CLI 已封存。

**I. 多 agent 終端機與工作區**

- 使用者提到的「BAT」是 Better Agent Terminal，「render」是 Herdr。BAT 支援 Claude Code 與 Codex。Herdr 明列四個目標工具。兩者都支援 Windows。
- 多數產品共用的是檔案、worktree、任務狀態，不是 agent 的設定。
- 在 agent 之間搬動 context 的做法有兩種：注入一段 prompt，或給對方一個檔案路徑。
- 改寫各 agent 原生設定最多的是 Paradev。它不支援 Windows。
- 平台廠商的共用 context 停在自家邊界。找到的例外只有 ChatGPT 桌面 app 從 Claude Code 匯入的自動更新。

## 證據

### 指令檔、文件、wiki 對任務的影響

| 來源 | 量測內容 | 結果 | 限制 |
|---|---|---|---|
| arXiv 2602.11988（Gloaguen 等，ETH Zurich） | context 檔對解題率與成本的影響 | LLM 自動產生的檔：解題率 −0.5%（SWE-bench）與 −2%（CTXbench），成本 +20% 與 +23%。開發者寫的檔：對照「沒有檔」是 +2.4%（p=21%），成本最多 +19% | 只測 Python；CTXbench 是 138 題、12 個 repo |
| arXiv 2601.20404（Lulla 等） | `AGENTS.md` 對 Codex 執行效率的影響 | 中位數執行時間 −28.64%；output tokens −16.58% | 沒有評估正確性；只測一個 agent |
| arXiv 2607.27250 | Claude Code 與 Codex，17 題。比較不給 context、每輪注入 `AGENTS.md`、按需讀 wiki | 通過率沒有可量測的差異。失敗原因多是實作能力，不是缺少 repo 知識 | 3 個 Python repo；沒有寫 wiki 由哪個工具產生 |
| arXiv 2609.31587 | 精簡文件、檢索 context、只給 issue | 原始碼在場時，文件與檢索都沒有勝過只給 issue。原始碼不在時，文件有幫助 | 兩個模型家族、10 個 repo |
| arXiv 2604.06793（SWD-Bench） | 給 SWE-Agent 不同來源的 repo 文件 | 最好的文件讓解題率相對提高 20%（43.86% → 52.63%） | 解題率只測 57 題；沒有寫底層模型 |
| arXiv 2606.20512（Probe-and-Refine） | 用合成的除錯題反覆修正 repo 的指令檔。SWE-bench Verified | 解題率：修正過的指令檔 33.0%，沒有修正的知識庫 28.3%，沒有指引 25.5% | 主要結果來自一個模型（Qwen3.5-35B-A3B） |
| OpenAI〈Harness engineering〉 | 單一團隊的經驗 | 大的 `AGENTS.md` 失敗；短地圖加 `docs/` 可行 | 沒有對照組 |

- 這一組的結果不一致。三篇沒有看到解題率明顯提高：2602.11988、2607.27250、2609.31587。兩篇有看到：2604.06793、2606.20512。
- 第一列的數字已對照論文全文（HTML v3）核對。
- 同一篇論文的引言另有一個數字：開發者寫的檔比 LLM 產生的檔高 7%。它和 +2.4% 的比較基準不同（`09` §7.4）。

### 過時與被污染的內容

| 來源 | 量測內容 | 結果 | 限制 |
|---|---|---|---|
| arXiv 2610.30571 | 指令檔和現有程式碼衝突時，agent 跟哪一邊。40 個專案、320 次執行 | 90.1% 跟隨過時的指令檔。加一句「既有程式碼優先」後，跟隨程式碼的比例從 4.2% 升到 91.4% | 量的是指令檔，不是 wiki |
| Cisco 的研究（2026-04-01） | 記憶污染 | Claude Code 的 `MEMORY.md` 被改寫後，污染跨專案持續存在 | 第三方研究 |
| 實務者回報（Zenn，2026-12-14） | 換 agent 時的過時文件 | 過時的規格文件讓另一個 agent 把程式碼改回舊方針。作者改用 GitHub Issues 記進度 | 單一案例；第三方（`15` §3） |

### 索引與 code graph

| 來源 | 量測內容 | 結果 | 限制 |
|---|---|---|---|
| arXiv 2611.07286 | Claude Code 搭 Haiku 4.5。5 種程式碼地圖對照原始工具 | 定位階段的 token 少 25–39%。修補的解題率 44.3–50.6%，對照組 49.0% | 一種 agent 與模型；沒有測 embedding |
| arXiv 2610.33958 | 9 個小模型、500 題，有安慰劑對照 | 工具讓 7 個模型的定位準確度提高 6–10 點。效果來自 embedding 搜尋，graph 幾乎沒有加成 | 只測小模型的定位 |
| arXiv 2608.01507 | repo 問答：語意搜尋，對照 planner 加 subagent 的搜尋 | 答對 65.2% 對 46.2%，每個正確答案的成本不到一半 | 只測唯讀問答；沒有測四個目標工具 |
| arXiv 2603.27277 | codebase-memory-mcp 對照檔案探索 agent，31 個 repo | 答案品質 83% 對 92%。token 少 10 倍 | 作者評估自己的工具 |

### 長任務

| 來源 | 量測內容 | 結果 | 限制 |
|---|---|---|---|
| Anthropic〈Effective harnesses for long-running agents〉 | 長任務的做法 | 進度檔、功能清單 JSON、git commit；原文說 compaction 不足夠 | 針對全端 web app 的示範 |

### 還沒有人回答的事

1. 沒有獨立研究用 coding 任務的成果比較各種共用記憶方案。
2. 沒有論文在 coding 任務上評估 LLM wiki 這個模式。
3. 沒有研究比較「一份索引給多個 agent」與「各 agent 自己搜尋」。
4. 商業 context 產品的成效數字都是廠商自己量的。

細節與連結在 `07` Part D、`10` §7.3、`11` §6、`13` §8。

## 開放問題與選項（尚未決定）

這一節列出 7 個還沒有答案的問題。每個問題列出選項，以及和選項有關的已知事實。

- 目前沒有做任何決定。
- 選項的順序不代表優先。
- 「還不知道」是做決定前可以先查的事。

### 問題 1：專案層指令檔用哪個檔案當單一來源

- 選項 A：只放 `AGENTS.md`。Claude Code 專屬的內容放進 `.claude/rules/`。
  - Claude Code、Codex、`agy` 都載入 `AGENTS.md`（實測）。Copilot CLI 依文件也讀。
  - `.claude/rules/` 不影響 Claude Code 的二選一判斷（實測）。Copilot CLI 依文件也讀這個目錄。
  - 新增 `CLAUDE.md` 或 `CLAUDE.local.md` 會讓 Claude Code 停止讀 `AGENTS.md`（實測）。
- 選項 B：`AGENTS.md` 加上一個 `CLAUDE.md`，`CLAUDE.md` 的內容是 `@AGENTS.md`。
  - Claude Code 經由引用讀到 `AGENTS.md` 的內容（實測）。
  - Codex 與 `agy` 不讀 `CLAUDE.md`，只讀 `AGENTS.md`（實測）。
  - Copilot CLI 兩個檔都讀，而且會展開 `@`（文件）。
- 兩個選項共通的事實：
  - `AGENTS.md` 內不能靠引用行拆檔。引用語法只對一個工具有效（實測）。
- 還不知道：
  - Copilot CLI 在選項 B 下會不會載入兩份相同內容。文件說「內容完全相同」的檔會去重，沒有說展開後才相同的情況。
  - Claude Code 的 `claude-md-and-agents-md` 設定在本機的實際行為。

### 問題 2：全域指令檔怎麼維持一份

現況：`~/.claude/CLAUDE.md`、`~/.codex/AGENTS.md`、`~/.gemini/GEMINI.md` 各自維護，內容不同。

- 選項 A：不裝工具。選一個檔當來源，其他工具用原生機制指過去。
  - Claude Code：在 `~/.claude/CLAUDE.md` 寫 `@` 引用。依文件，使用者層的引用不會跳出核准框。本機現有的 `@RTK.md`（同目錄的相對路徑）有被展開。
  - `agy`：在 `~/.gemini/AGENTS.md` 寫 `@[label](path)`。依文件，`~/` 會展開。
  - Copilot CLI：用 `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 指向來源目錄。依文件，它只讀該目錄內的 `AGENTS.md` 與 `*.instructions.md`。實測：`AGENTS.md` 不內嵌，要用 `*.instructions.md`（`16` C10）。
  - Codex：沒有引用語法（文件、實測）。它只能直接讀 `~/.codex/AGENTS.md` 這個檔案本身。
  - 這台機器不能建立檔案 symlink（實測）。所以「讓 `~/.codex/AGENTS.md` 成為指向來源的 symlink」需要先開啟 Developer Mode 或提權。
- 選項 B：用產生器（rulesync 的 global 模式，或 ai-rulez）從一份來源產生 4 個檔。
  - 涵蓋 4 個工具。也可以一起處理 skills、MCP、hooks。
  - 代價：多一個工具。rulesync 的 major 版號升得很快。`--delete` 有誤刪風險。
- 還不知道：
  - 選項 A 的全域引用組合是否如文件運作。專案層的語法已實測。全域層只有 Claude Code 的同目錄引用有觀察到；`agy`、Copilot CLI、跨目錄的引用都沒有測。
  - 三個現有全域檔的內容差異，哪些是刻意的。

### 問題 3：skills 的單一位置放哪裡

現況：6 個全域目錄。有複本，其中一組內容不同。

- 選項 A：`~/.agents/skills/` 當來源。
  - Codex、`agy` 直接讀（實測）。Copilot CLI 依文件也讀。
  - Claude Code 不讀這個目錄（實測），需要連結。`skills` CLI 與 skillshare 會自動建立連結。
  - Claude Code 跟隨兩種 junction：整個目錄、單一 skill（專案層實測）。
- 選項 B：`~/.claude/skills/` 當來源。現有 41 個 skill 在這裡。
  - Copilot CLI 用 `COPILOT_SKILLS_DIRS` 指過來（文件）。
  - Codex 沒有「額外 skills 目錄」的設定（文件）。它跟隨兩種 junction（專案層實測）。
  - `agy` 不列出單一 skill 的 junction（專案層實測）。它跟隨整個目錄的 junction，也可以用 `skills.json` 的 `entries` 指向另一個目錄（專案層實測）。
- 兩個選項共通的事實：
  - Claude Code 專屬的 frontmatter 欄位不會讓 Codex 與 `agy` 拒絕 skill（實測）。
  - `agy` 的同名優先序：`~/.gemini/skills/` 與 `~/.gemini/antigravity-cli/skills/` 最高，其次 `~/.gemini/config/skills/`，再來才是 `~/.agents/skills/`（文件）。
  - 本機的 `~/.gemini/skills/` 有 10 個 skill，`~/.gemini/config/skills/` 有 16 個。
- 還不知道：
  - 全域目錄的 junction 行為。實測只做了專案層。
  - 擴充欄位（例如 `allowed-tools`、`hooks`、`context: fork`）在其他工具有沒有作用。實測只確認 skill 有被列出。
  - 現有的 skill 哪些值得共用。這需要逐一看內容。
  - `~/.codex/skills/` 的 2 個 skill 為什麼沒有被 Codex 列出。

### 問題 4：知識與記憶放哪裡

這一題拆成三個小題。三個小題可以分開決定。

**4-1 誰來寫**

- 選項 A：人寫，或人要求 agent 寫（C 類）。
  - 內容可以 code review。
  - 沒有自動擷取。
- 選項 B：LLM 持續撰寫與更新（F 類的 wiki、D 類的記憶）。
  - 人不需要每次動手。
  - 內容會過時或出錯。各實作的檢查方式在 `10` §7.1。
  - 建置與更新花 token。CodeWiki 的作者以 svelte 為例：全量 21.48 美元，一個 commit 的增量 0.34 美元。

**4-2 放在哪裡**

- 選項 A：repo 內的檔案。
  - 4 個工具都能直接讀，不需要設定。
  - 內容隨 git 走。
  - 它只跟著一個 repo。跨 repo 的知識要另外處理。
  - 被 `.gitignore` 忽略的目錄，預設搜尋可能掃不到。codebus 的 wiki 就是這樣（Claude Code 實測，`12`）。
- 選項 B：repo 外（獨立的 vault、記憶 server、SaaS）。
  - 可以跨 repo，也可以放和程式碼無關的知識。
  - 多數需要 server 或帳號。每個工具要各寫一份連線設定。
  - 雲端服務的風險：agent 的權限等於連線帳號的權限，而且有 prompt injection 的公開案例（`13` §7）。

**4-3 agent 怎麼讀**

- 選項 A：直接讀檔。`AGENTS.md` 當地圖，指向知識的位置。
  - 4 個工具都適用，不需要 server。
- 選項 B：經 MCP 工具查詢。
  - 4 個工具都能連 stdio 與 Streamable HTTP 的 server（文件）。
  - 工具定義佔 context。四個工具都能延遲載入或篩選，機制不同（`11` §5.4）。
  - agent 要自己決定去查。

附帶問題：各工具的內建記憶要保留、關閉，還是導向共用位置。

- Claude Code 的 auto memory 預設開啟，位置可以用 `autoMemoryDirectory` 改。
- Codex 的 memories 在本機沒有開啟。它的位置只能靠改 `CODEX_HOME` 搬。

還不知道：

- 各種做法在 coding 任務上的實際成效（見「還沒有人回答的事」）。
- 在 `AGENTS.md` 放一行指向 wiki 後，各 agent 會不會真的去讀。
- `codebus mcp` 接到 `agy` 與 Copilot CLI 後的行為。
- 這一題的本機實測只有兩項：`codebus mcp` 的工具，以及 Claude Code 能不能搜到它的 wiki。

### 問題 5：任務交接怎麼做

- 選項 A：repo 內的交接檔（進度檔、計畫檔、`HANDOFF.md`）。用一個共用的 skill 產生。
  - 4 個工具都能讀。
  - 品質取決於撰寫紀律。
- 選項 B：session 轉換工具（Codex `/import`、`/codex:transfer`、`continues`）。
  - 真正的 session 轉移只找到 Claude Code 與 Codex 之間的通道。沒有找到匯入 `agy` 或 Copilot CLI 的官方通道（`08` §0 第 3 點）。
  - 對話紀錄的格式被官方標為不穩定。
- 相關事實：
  - headless 呼叫（`claude -p`、`agy -p`）在本機可用（實測）。
  - 多 agent 工作區（I 類）的交接也是把一段 prompt 或一個檔案路徑交給對方（`14` §2）。
- 還不知道：
  - 這一題的工具都沒有在本機實際操作。

### 問題 6：程式碼導航要不要加一層共用索引

- 選項 A：只用各工具內建的搜尋。
  - 不需要額外的 server。
  - 各工具的內建搜尋不同，見 G 類的關鍵事實。
- 選項 B：加一個 code graph 或語意索引的 MCP server。
  - 文件涵蓋 4 個工具的有 codebase-memory-mcp、code-review-graph、graphify、Serena。
  - 研究結果：找程式碼時省 token；修補的成功率沒有明顯提升。
  - 索引不受信任的 repo 有攻擊面。多數專案的 HTTP 模式沒有記載認證方式（`11` §7）。
- 還不知道：
  - 「一份索引給多個 agent」和「各 agent 自己搜尋」哪個好。沒有研究比較過。
  - 這一題沒有任何本機實測。

### 問題 7：要不要用多 agent 終端機或工作區

- 選項 A：分開使用各 CLI。共用靠檔案與設定。
  - 不增加新的產品。
- 選項 B：用一個多 agent 產品，例如 Better Agent Terminal 或 Herdr。
  - 可以同時看多個 agent 的狀態，也可以轉送任務。
  - 多數產品不共用指令檔、skills、MCP 設定、知識（`14` §4）。所以它不能代替問題 1 到 4 的答案。
- 還不知道：
  - 這些產品都沒有在本機安裝或執行。

### 範圍較小的問題

1. MCP 設定的同步：add-mcp 或 rulesync。
2. plugin 當分發管道：Codex、Copilot CLI、`agy` 都能讀或匯入 `.claude-plugin/` 格式。`05` §6.1 有一個同時提供 Claude 格式與 Agent Plugins 格式的實例。
   - Claude Code 的部分已經決定（`decisions/0014`），並用 `--plugin-dir` 與本機的 marketplace 實測（`25`）。從 GitHub 安裝沒有實測。
   - 其他 3 個工具的安裝都沒有實測。
3. hooks 與 subagent 定義的同步：沒有標準。
4. 要不要安裝 Copilot CLI 來做實測。目前關於它的結論全部來自文件。

## 實測狀態

細節在 [research/09-local-verification.md](research/09-local-verification.md)。

### 已實測

| 項目 | 結果 | 位置（沒有寫檔名的是 `09`） |
|---|---|---|
| Claude Code 對 `AGENTS.md`、`CLAUDE.md`、`CLAUDE.local.md`、`.claude/rules/` 的載入 | 和官方文件一致 | §3 |
| 三個工具的引用語法 | 互不相容 | §3 |
| junction 形式的 skill | 整個目錄：三個工具都跟隨。單一 skill：`agy` 不列出 | §4 |
| Claude Code 專屬的 frontmatter 欄位，在 Codex 與 `agy` | 照常列出 | §4 |
| `name` 和資料夾名稱不同 | Codex 與 `agy` 照常列出 | §4 |
| `agy` 讀 `~/.agents/skills/` | 會讀 | §4.2 |
| `agy` 用 `skills.json` 讀 `.claude/skills/` | 可以 | §4.3 |
| `agy -p` 的非 TTY 輸出 | 正常 | §5.1 |
| 這台機器能否建立 symlink 與 junction | 檔案 symlink 不行；junction 可以 | §6.1 |
| `codebus mcp` 的 4 個工具 | 指定一個 vault 時正常；沒有登記 vault 時回傳 0 筆 | `12` §5.2 |
| Claude Code 的 Grep 能不能搜到 `.codebus/wiki/` | 從 repo 根目錄搜不到 | `12` |
| Claude Code plugin 的 `bin/` 能不能直接用指令名呼叫 | Bash tool 與 PowerShell tool 可以；hook 的指令不行，要寫完整路徑 | `25` §4、§5 |

### 只有文件依據，沒有實測

1. GitHub Copilot CLI 的模型回答與 skill 執行。載入行為已在 `16` 實測。
2. 記憶、hooks、subagent、plugin。例外是 Claude Code 的 plugin `bin/` 與 `SessionStart` hook（`25`）。MCP 只實測了專案層（`16`、`18` §7），使用者層沒有。
3. 全域目錄的 junction：只實測了 Claude Code 的單一 skill junction（`19`）。
4. `agy` 與 Copilot CLI 的全域指令檔引用；任何工具的跨目錄引用。
5. symlink 形式的指令檔與 skill。
6. 第二輪提到的所有產品。codebus 除外。

### 實測中出現、還沒有解釋的現象

1. `agy` 不列出單一 skill 的 junction。原因沒有查明。
2. Codex 的 skills 清單沒有 description，只有名稱與路徑。
3. Codex 沒有列出 `~/.codex/skills/` 內的 skill。
4. `agy` 內建的 `swarm` 在清單中時有時無。

完整的未測清單在 `09` §10。

## 研究的限制

1. 第一輪的實測只涵蓋「工具有沒有載入檔案、有沒有列出 skill」。第二階段的 `18` 測了 skill 的執行與三棒接力。記憶與 session 轉移沒有實測。
2. 這台機器沒有安裝 Copilot CLI。`16` 用 npx 執行 1.0.128，在離線模式實測載入行為。這台機器登入的 GitHub 帳號不能使用 Copilot CLI（403），所以沒有真實模型的回答。
3. 全域層只做了暫時的探針（`19`）：建立、檢查，15 秒內移除。沒有長期修改全域設定。
4. `agy` 在測試中從 1.5.21 自動更新到 1.5.30。實測結果屬於 1.5.30。
5. 這個領域變化很快。第一輪事實的日期是 2026-12-14。第二輪是 2026-12-14 或 2026-12-17，各檔有標。
6. 彙整階段更正了研究檔之間的矛盾，也更正了和實測不符的說法。更正處在原檔內有「彙整階段」標記，清單在 `09` §8。
7. `03` 的研究過程讀了 `agy` 安裝時附帶的內建 skill 文件。這超出原定「只列目錄名稱」的範圍。內容是 Google 隨程式附帶的文件，不含個人資料。
8. 實測在這台機器留下的變化都記錄在 `09` §9。全域設定檔沒有被修改。
9. 第二輪的網頁搜尋額度在 2026-12-14 用完。之後只能直接讀已知的網址。受影響的項目列在各檔的「未確認／待查」。
10. 多數研究檔由 subagent 撰寫。彙整階段用一手來源抽查，沒有逐條核對。
