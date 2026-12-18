# 07 — 跨 agent 共用的記憶與知識庫

- 研究日期：2026-12-14
- 範圍：讓多個 coding agent（Claude Code、OpenAI Codex CLI、Google Antigravity CLI `agy`、GitHub Copilot CLI）共用**同一份**知識或記憶的做法，而不是每個 agent 各存一套。
- 不在範圍內：各工具內建記憶、開放標準（AGENTS.md、Skills 等）、設定同步工具、session 交接與編排。這些由其他研究檔負責。
- 方法：GitHub 數字（stars、最新 release、license、維護者類型）在 2026-12-14 透過 GitHub REST API（`api.github.com/repos/<owner>/<repo>` 與 `/releases/latest`）取得。功能描述以各專案 README、官方文件或論文為準。來源不是官方文件時，會標「原始碼」「issue」「論文」或「第三方／未驗證」。
- 本檔只整理事實與取捨，不提出最終方案。

---

## 0. 分類法

這些做法可以用兩條軸來分類。第一條軸是**知識放在哪裡**，第二條軸是**誰寫、誰讀、怎麼觸發**。

### 0.1 依存放位置

| 類別 | 說明 | 代表 |
|---|---|---|
| **T1：repo 內的檔案** | 知識是 repo 裡的 Markdown、JSON 或 YAML，跟程式碼一起 commit 與 review | `docs/` 搭配短的 `AGENTS.md`（作為地圖）、Cline Memory Bank、ADR、spec-kit／OpenSpec／Kiro 規格、Backlog.md、Serena 的 `.serena/memories/` |
| **T2：home 目錄或個人 vault 的檔案** | 知識是 repo 外的純檔案，跨專案共用 | Karpathy LLM wiki、Obsidian vault、Serena global memories（`~/.serena/memories/global/`）、basic-memory（`~/basic-memory`）、官方 MCP `server-memory`（單一 `memory.jsonl`） |
| **T3：本機 server 或 daemon（有資料庫）** | 本機背景程序管理 SQLite、向量庫或圖資料庫，agent 透過 MCP、hooks 或 REST 存取 | claude-mem、agentmemory、MemPalace、Hindsight（自架）、Graphiti MCP、cognee、supermemory local、beads（Dolt） |
| **T4：雲端服務** | 記憶存在廠商雲端，agent 用 API key 存取 | Mem0 Platform（coding-agent plugin）、supermemory cloud、Hindsight Cloud、basic-memory Cloud、claude-mem Cloud Sync（選用） |
| **T5：外部文件作為 context** | 第三方函式庫或 repo 的文件，不是你自己的記憶 | Context7、`llms.txt`、DeepWiki MCP |

### 0.2 依寫入與讀取機制

- **寫入**
  - (W1) agent 主動呼叫 MCP tool，例如 `create_entities`、`bm_write`、`add_memory`。
  - (W2) **hooks 自動擷取**。工具的生命週期事件，例如 `PostToolUse`、`SessionEnd`，把活動送給背景 worker，再由 LLM 摘要。
  - (W3) agent 或人用一般的檔案編輯寫 Markdown，依指令檔的約定行事。
- **讀取**
  - (R1) 常駐指令檔指向知識位置，例如 `AGENTS.md` 當地圖。
  - (R2) hook 在 session 開始時**自動注入**摘要或索引。
  - (R3) agent 按需呼叫 MCP 搜尋。
  - (R4) agent 依檔名或路徑直接讀檔。

跨工具的關鍵差異在這裡：**MCP（W1、R3）在四個工具都能用，但 agent 要自己決定呼叫。自動擷取（W2、R2）則要每個工具各有 hook adapter。** 因此「四個工具都有原生 hook 整合」的專案很少，見第 4 節的比較表。

---

## Part A — 記憶伺服器與記憶層

本節選了 9 個與 coding agent 最相關的專案詳述，其餘只簡述（A10）。

### A1. 官方 MCP `server-memory`（knowledge graph）

- **儲存**：單一 JSONL 檔，每行一個 entity 或 relation。路徑由 `MEMORY_FILE_PATH` 設定，預設是 server 目錄下的 `memory.jsonl`。README 警告這個預設位置在 `npx` 或 `node_modules` 內，重裝或清快取時可能被刪，建議改設絕對路徑（[README](https://github.com/modelcontextprotocol/servers/blob/main/src/memory/README.md)）。
- **本機／雲端**：本機 stdio，另有 Streamable HTTP 與 Docker 模式（同上）。
- **寫入與讀取**：agent 主動呼叫 MCP tools。寫入工具有 `create_entities`、`create_relations`、`add_observations`、`delete_*`；讀取工具有 `read_graph`、`search_nodes`、`open_nodes`，可用 `observationLimit` 限制回傳量（同上）。沒有自動擷取。
- **多個 client 共用一個檔**：README 明確描述「每個 MCP client 各自啟動一個 server process，兩個 client 指向同一個 `MEMORY_FILE_PATH` 就是兩個 process 寫同一個檔」，並用 `<memory file>.lock` 輪流寫入。拿不到 lock 超過 60 秒就回錯誤，不會覆寫。lock 依賴本機檔案系統的獨占建立，**網路檔案系統不保證安全**（同上）。
- **擴展限制**：每次寫入都讀進整個檔、改完再整檔寫回。README 自己的例子是 100,000 個 entity 約 24 MB，每次寫入約 0.4 秒。可用 `MEMORY_MAX_ENTITIES`、`MEMORY_MAX_RELATIONS`、`MEMORY_MAX_FILE_BYTES` 設上限（同上）。
- **四個工具的設定**：README 只寫了 Claude Desktop（`claude_desktop_config.json`）、VS Code（`.vscode/mcp.json`）和 Docker。Codex CLI、`agy`、Copilot CLI 沒有專屬說明，只能當一般 stdio MCP server 設定（同上）。
- **成熟度**：位於 `modelcontextprotocol/servers` monorepo（整個 repo 92,862★，2026-12-13 仍有 push）。`src/memory/package.json` 的版本是 `2.2.3`（[package.json](https://github.com/modelcontextprotocol/servers/blob/main/src/memory/package.json)）。授權正從 MIT 轉為 Apache-2.0，未取得同意的舊貢獻仍為 MIT（[LICENSE](https://github.com/modelcontextprotocol/servers/blob/main/LICENSE)）。維護者是 MCP 官方組織。
- **隱私與安全**：資料不離開本機。README 沒有提到任何 prompt injection 防護，寫進去的 observation 會原文回給之後讀取的任何 agent。無法解析的行會被保留但讀不到，只能手動編輯檔案清除（[README](https://github.com/modelcontextprotocol/servers/blob/main/src/memory/README.md)）。

### A2. basic-memory

- **儲存**：Markdown 檔加本機 SQLite 索引，也可選 Postgres。搜尋是 FastEmbed embedding 加全文的混合排序。筆記預設放在 `~/basic-memory`（[README](https://github.com/basicmachines-co/basic-memory)）。
- **本機／雲端**：本機優先，Cloud 選用。Cloud 每月 $19 起，建在 WorkOS AuthKit、Neon Postgres、Tigris S3 上。也能逐專案切換：`basic-memory project set-cloud <name>`（同上）。
- **寫入與讀取**：
  - MCP tools：`bm_write`、`bm_read`、`bm_edit`、`bm_move`、`bm_delete`、`bm_search`、`bm_list`、`bm_find`、`bm_context` 等。
  - 人可以直接用編輯器或 Obsidian 改同一批 Markdown，再由檔案 watcher 同步（同上）。
  - Claude Code plugin 另外提供 session-start briefing、pre-compaction checkpoint，以及 `/basic-memory:remember` 等指令。前提是先接好 MCP server（同上）。
- **多個 client 共用一個 vault**：README 有明確設定。唯讀的次要 client 設 `BASIC_MEMORY_READ_ONLY=true` 加 `BASIC_MEMORY_INDEX_CHANGES=false`，只留一個 indexing writer（同上）。
- **四個工具的設定**：Claude Code 用 `claude mcp add basic-memory -- uvx basic-memory mcp`；Codex CLI 寫在 `~/.codex/config.toml`。`agy` 與 Copilot CLI 沒有專屬段落，只有「Anything MCP」（同上）。
- **成熟度**：4,943★；最新 release v1.1.0（2026-12-06）；AGPL-3.0；維護者是組織（basicmachines-co）。
- **隱私與安全**：
  - telemetry 送到 Umami Cloud，README 說只收 cloud 推廣漏斗事件，不收檔案內容。可用 `BASIC_MEMORY_NO_PROMOS=1` 關閉。
  - CLI 安裝**預設每 24 小時自動靜默更新**，用 `uv tool` 或 Homebrew 安裝時生效，可在 `~/.basic-memory/config.json` 設 `"auto_update": false` 關閉（同上）。
  - 這是供應鏈面的考量，不是已知事件。

### A3. Serena（project memories）

- **儲存**：純 Markdown。專案記憶在 `.serena/memories/`，可以 commit；全域記憶預設在 `~/.serena/memories/global/`。名稱中的 `/` 對應子目錄（[memories 文件](https://github.com/oraios/serena/blob/main/docs/02-usage/045_memories.md)）。
- **設計立場**：文件明說刻意排除資料庫式記憶（SQLite、圖、向量），也排除 hooks 自動注入，並主張「用參照取代搜尋」。agent 開始時只拿到記憶的**名稱清單**，記憶之間用 `` `mem:<name>` `` 互相參照（同上）。
- **寫入與讀取**：agent 透過 Serena 的 MCP 記憶工具讀寫，例如 `list_memories`、`rename_memory`；人也可以直接編輯。可以用 regex 把部分記憶設為唯讀或隱藏（同上）。
- **四個工具的設定**（[clients 文件](https://github.com/oraios/serena/blob/main/docs/02-usage/030_clients.md)）：
  - Claude Code、Codex（含 SessionStart hook 範例）有專章。
  - Copilot CLI：`/mcp add`，或寫入 `~/.copilot/mcp-config.json`，並加 `--context=copilot-cli --project-from-cwd`。
  - Antigravity：有 `--context=antigravity` 設定，但文件說 Antigravity 不支援在 MCP 設定中帶入工作目錄，必須先在對話裡要求 agent 啟用專案。文件**沒有區分這段適用 `agy` CLI 還是 IDE**。
- **成熟度**：32,228★；v2.1.0（2026-10-19）；GPL-3.0-or-later，`src/solidlsp` 為 MIT（[README](https://github.com/oraios/serena)）；維護者是組織（oraios）。
- **隱私與安全**：資料都在本機檔案。記憶是 agent 主動讀取，不會被注入，所以注入面較小。但被寫進 `.serena/memories/` 並 commit 的內容，會被所有使用該 repo 的 agent 讀到。補充（彙整階段，2026-12-17）：Serena 1.5.2 以前有 CVE-2026-49471，網頁可以經由 dashboard 寫入記憶。v2.1.0 不受影響，見 `11` §7.5。
- **補充**：Serena 主要是 LSP 程式碼導航工具，記憶只是附屬功能，文件說可以關掉（同上）。

### A4. mem0（OpenMemory 已不在主 repo；現改為 coding-agent plugin）

- **OpenMemory 的現況**：
  - `mem0ai/mem0` 根目錄已沒有 `openmemory/` 目錄，`openmemory/README.md` 回 404（2026-12-14 以 GitHub API 列目錄確認）。
  - 獨立的 `mem0ai/mem0-mcp` repo 已 archived，最後 push 是 2026-03-24（GitHub API）。
  - 第三方說 OpenMemory 在 2026-05-18 正式 deprecated，並改導向自架 server（第三方／未驗證）。
- **現行的 coding-agent 路線**：`integrations/` 下有 `claude-code-plugin`、`codex-plugin`、`antigravity-plugin`、`cursor-plugin`、`kimi-plugin` 等，共用 `agent-plugin-core`（[agent-plugin-core README](https://github.com/mem0ai/mem0/blob/main/integrations/agent-plugin-core/README.md)）。
- **儲存**：**Mem0 Platform（雲端）**。plugin 需要 `m0-` 開頭的 Platform API key（[Claude Code plugin README](https://github.com/mem0ai/mem0/blob/main/integrations/claude-code-plugin/README.md)）。OSS 函式庫與自架 server 另外存在，自架用 `cd server && make bootstrap`（[README](https://github.com/mem0ai/mem0)），但 plugin 文件只寫 Platform key。
- **寫入與讀取**（[Claude Code plugin README](https://github.com/mem0ai/mem0/blob/main/integrations/claude-code-plugin/README.md)）：
  - hooks 在本機擷取使用者訊息、Claude 回答、變更的檔案路徑和簡短的 test/build 結果。
  - 每 5 輪對話由背景 worker 送到 Mem0。
  - 下個 session 第一個 prompt 若有 20 字以上，就自動搜尋並帶入最多 5 筆記憶。
  - MCP 只剩一個唯讀工具 `search_memories`，原本的 9 個讀寫工具已移除。
  - 範圍分 `repo`、`dir`、`mine`。共享的 repo 記憶用 git remote 的雜湊當 `agent_id`。
- **四個工具的設定**：
  - Claude Code：`claude plugin install mem0@mem0-plugins --scope user --config api_key=...`。
  - Codex：有原生 plugin。
  - `agy`：有原生 plugin，文件明寫「`agy` CLI and Desktop IDE」。安裝到 `~/.gemini/config/plugins/mem0`，CLI 要用 `MEM0_CWD="$PWD" agy` 啟動，hooks 才抓得到工作目錄（[Antigravity 文件](https://github.com/mem0ai/mem0/blob/main/docs/integrations/antigravity.mdx)）。
  - Copilot CLI：**沒有列出**。另有一個可攜的「Agent Plugins v1」套件，只含 MCP 與 skills、沒有 hooks（[agent-plugin-core](https://github.com/mem0ai/mem0/blob/main/integrations/agent-plugin-core/README.md)）。
- **成熟度**：70,472★；`releases/latest` 是 `ts-v3.3.1`（2026-09-25），repo 在 2026-12-11 仍有 push；Apache-2.0；維護者是組織。
- **隱私與安全**（[Claude Code plugin README](https://github.com/mem0ai/mem0/blob/main/integrations/claude-code-plugin/README.md)）：
  - **對話全文**在遮蔽看似 credential 的值之後送到 Mem0 雲端。完整檔案和一般工具輸出留在本機。
  - 使用事件「**不是匿名的**」，設了 key 就會掛在 Mem0 帳號 email 名下。

### A5. Graphiti MCP（Zep）

- **儲存**：時序知識圖譜，預設 FalkorDB（Redis-based），也可用 Neo4j。寫入時由 LLM 抽取實體與關係，預設用 OpenAI（[MCP README](https://github.com/getzep/graphiti/blob/main/mcp_server/README.md)）。
- **本機／雲端**：本機 Docker Compose，預設 HTTP 端點 `http://localhost:8000/mcp/`。商業雲端版是 Zep，本次未深入。
- **寫入與讀取**：MCP tools 有 `add_memory`（text、JSON、message 三種 episode）、`search_nodes`、`search_memory_facts`、刪除工具等。讀寫都要指定 `group_ids`，沒有預設 group（同上）。
- **四個工具的設定**：README 有 VS Code／GitHub Copilot、Cursor、Claude Desktop 的段落。Claude Code、Codex CLI、`agy`、Copilot CLI 沒有專屬說明（同上）。
- **成熟度**：33,540★；`mcp-v1.1.5`（2026-11-24）；Apache-2.0；維護者是組織（getzep）。
- **隱私與安全**（同上）：
  - README 開頭明寫這是 reference implementation，**沒有認證、沒有授權、沒有 prompt-injection 防護**，任何呼叫者都能讀、改、刪全部圖資料。
  - 每個 episode 會觸發多次 LLM 呼叫，內容送到你設定的 LLM provider；可改用 Ollama。
  - 匿名 telemetry 預設開啟，用 `GRAPHITI_TELEMETRY_ENABLED=false` 關閉。

### A6. claude-mem

- **儲存**：SQLite，位於 `~/.claude-mem/claude-mem.db`，存 sessions、observations、summaries，語意與關鍵字索引都在 SQLite 裡（FTS5）（[README](https://github.com/thedotmack/claude-mem)）。
- **本機／雲端**：本機 worker（Bun HTTP service），Cloud Sync 到 cmem.ai 是選用（同上）。
- **寫入與讀取**（同上）：
  - **寫入**：hooks 把每次工具呼叫交給本機 worker，再由「observer」（第二個 LLM agent）轉成 observations。observer 可選 claude-mem 自家付費 observer（30 天試用，要付款方式）、自己的 OpenRouter 或 Gemini key，或你的 Anthropic 方案。
  - **讀取**：下個 session 開始時注入短索引，之後透過 MCP 分三步取得細節：`search` 取得索引、`timeline`、取得詳情。設 `CLAUDE_MEM_SESSION_START_INCLUDE_ALL_SOURCES=true` 後，Claude Code 與 Codex 的 SessionStart 會納入所有 harness 的 observations。
- **四個工具的設定**：README 說可擷取的有 Claude Code、Codex、Cursor、OpenCode 等；Antigravity CLI 用 `npx claude-mem install --ide antigravity`。**Copilot CLI 只能搜尋記憶，session 不會被記錄**（同上）。
- **成熟度**：122,869★；v17.4.1（2026-12-13）；Apache-2.0；**個人維護**（GitHub owner type = User）。版本號推進很快。
- **隱私與安全**（同上）：
  - 工具活動會送到 observer 用的 LLM。
  - 「Anonymous usage analytics are on by default」，用 `npx claude-mem telemetry disable` 關閉。
  - 用 `<private>` 包起來的內容在儲存、搜尋和同步前會被移除。
  - 截圖預設保存在 `~/.claude-mem/media-v1/`。
  - 近期與 security 相關的 issue 是 CI action pinning、worker 防護測試等強化工作，例如 #7116、#6683。沒有看到公開的事件報告（[issue 搜尋](https://github.com/thedotmack/claude-mem/issues?q=security)，issue）。

### A7. agentmemory（2026 年新進者）

- **儲存**：本機 server，用 iii engine（Rust）加 TypeScript worker，state store 在資料目錄，例如 `./data/state_store.db`。資料目錄預設**在 repo 外**；Windows 是 `%APPDATA%\agentmemory`（[README](https://github.com/rohitg00/agentmemory)）。
- **本機／雲端**：預設本機，API 在 `localhost:3111`、viewer 在 `localhost:3113`，都只綁 loopback。也可以部署到遠端，再用 workspace credentials 分權（同上）。
- **寫入與讀取**：hooks 自動擷取並遮蔽 secret，另有 54 個 MCP tools，例如 `memory_save`、`memory_recall`。沒有 embedding provider 時用 BM25，設 `EMBEDDING_PROVIDER=local` 可做裝置上的語意搜尋（同上）。
- **四個工具的設定**（同上）：
  - Claude Code：原生 plugin、12 個 hooks、MCP。
  - Codex CLI：原生 plugin、6 個 hooks、MCP；用 `codex plugin marketplace add rohitg00/agentmemory` 安裝，並且要信任 hooks。
  - GitHub Copilot CLI：MCP 加 plugin hooks／skills。
  - Antigravity CLI（`agy`）：MCP 加 hooks。
  - 四個工具都有列出。
- **成熟度**：30,923★；v0.9.36（2026-12-13）；Apache-2.0；**個人維護**；仍是 0.x 版。
- **隱私與安全**：每筆 observation 和 memory 都帶不可變的來源標記（user、agent、tool、import、shared），有 `memory_verify` 可追溯來源；README 要求 iii engine socket 只對受信任的 worker 開放（同上）。

### A8. Hindsight（原 vectorize-io/hindsight）

- **改名**：`vectorize-io/hindsight` 已轉址到 `hindsightai/hindsight`，README 寫「Vectorize is now Hindsight AI」（[README](https://github.com/hindsightai/hindsight)）。
- **儲存**：記憶放在 bank 裡，表示為 entities、relationships、時間序列，加上稀疏與稠密向量。Docker 版內含資料庫，也可接外部 PostgreSQL，或用 Python embedded（pg0）（同上）。
- **本機／雲端**：自架 Docker，API 在 `localhost:8888`、UI 在 `9999`；另有 Hindsight Cloud（同上）。
- **寫入與讀取**（同上）：
  - 操作有 `retain`、`recall`、`reflect` 三種。
  - 每台 server 內建每個 bank 一個 MCP endpoint：`http://localhost:8888/mcp/{bank_id}/`。
  - `npx @vectorize-io/hindsight-coding-agents install all` 會用 git 歷史與過去 session 自動建立每個 repo 的 bank，並在 agent 開工時注入。
- **四個工具的設定**：README 明列 Claude Code、Codex CLI、GitHub Copilot CLI、Antigravity CLI 等 13 個 CLI agent，四個都有（同上）。
- **成熟度**：72,909★；v1.3.2（2026-12-10）；MIT；維護者是組織。
- **隱私與安全**：
  - 需要 LLM provider，支援 25 個以上，包含 Ollama、LM Studio 等本機選項（同上）。
  - README 說它在 LongMemEval 上是 SOTA，並說數據經 Virginia Tech 與 The Washington Post 重現；**這個說法出自廠商 README，本研究未取得獨立報告**。LongMemEval 衡量的是對話記憶，不是 coding 任務。

### A9. MemPalace（2026 年新進者）

- **儲存**：**逐字保存**對話文字，不做摘要或抽取。索引分 wings（人或專案）、rooms（主題）、drawers（原文）。後端可換：預設 ChromaDB（embedded），另有 `sqlite_exact`、`rust_exact`、Milvus。另有一個建在本機 SQLite 上的時序知識圖譜（[README](https://github.com/MemPalace/mempalace)）。
- **本機／雲端**：README 說「Nothing leaves your machine unless you opt in」。設定流程可選私人本機 palace、shared-brain hub，或連到既有 hub 的 client（同上）。
- **寫入與讀取**：用 `mempalace mine ~/.claude/projects/ --mode convos` 匯入 Claude Code 的 session。共有 47 個 MCP tools，涵蓋讀寫、知識圖譜、agent diary、agent 間 logstream 與 artifact 交接。Claude Code 要接 auto-save hooks；README 警告不接的話，Claude Code session 30 天後過期（同上）。
- **四個工具的設定**：README 指向 Claude Code、Gemini CLI、Antigravity 的指南。Codex CLI 與 Copilot CLI 沒有專屬說明（同上）。
- **成熟度**：60,931★；v3.12.0（2026-11-12）；MIT；維護者是組織；**repo 建立於 2026-04-05**（GitHub API）。
- **benchmark 說明**：LongMemEval R@5 raw 96.6%、hybrid held-out 98.4%，**都是專案自己量的**，可用 `benchmarks/` 重現。README 自己說不公開 100% 這個數字，因為最後 0.6% 是看錯題調出來的，屬於「teaching to the test」；也說不和 Mem0、Zep 等並列比較，因為指標不同（同上）。
- **隱私與安全**：逐字保存代表 secret 或敏感內容會原樣進入索引。README 沒有說明遮蔽機制（本研究未查到）。

### A10. 其他候選（簡述）

| 專案 | 現況（2026-12-14） | 與本題的關係 |
|---|---|---|
| supermemory | 32,206★；`server-v0.0.9`（2026-10-12）；MIT。雲端 API 為主，另有 `npx supermemory local`，資料放在 `~/.supermemory`，預設用本機 embedding（[README](https://github.com/supermemoryai/supermemory)） | 有 Claude Code、Codex、Cursor、OpenCode 的 plugin；MCP 端點是 `https://mcp.supermemory.ai/mcp`。**`agy` 與 Copilot CLI 沒有列出** |
| cognee | 33,996★；v1.6.13（2026-12-13）；Apache-2.0（[README](https://github.com/topoteretes/cognee)） | 圖加向量的記憶層，有 Claude Code plugin（`claude plugin install cognee-memory@cognee`）與 Codex plugin（要先 `codex features enable hooks`），其他工具走 MCP。沒有 LLM key 時可用本機 GLiNER |
| Letta | `letta-ai/letta` 的 README 說程式碼已移到 `letta-ai/letta-code`，最新 release 是 0.16.8（2026-05-14）（[README](https://github.com/letta-ai/letta)） | 已變成一個 agent harness，**不是給其他 agent 共用的記憶層**。補充（彙整階段，2026-12-17）：Letta 有一個標為 demo 的 plugin（Claude Subconscious），會把 Claude Code 的 transcript 送進 Letta 記憶，見 `13` §4 |
| ByteRover／Cipher | `campfirein/cipher` 轉址到 `campfirein/byterover-cli`，**已 archived**；最後 release v3.16.1（2026-05-27）；README 標 Elastic 2.0（[repo](https://github.com/campfirein/byterover-cli)） | 這條線索已死，至少公開 repo 已停止。更正（彙整階段，2026-12-17）：只有公開 CLI 封存，產品仍以 byterover.ai 營運，見 `13` §4。原本提供 context tree、`brv mcp`、雲端同步 |
| memorix | 986★；v1.13.0（2026-12-12）；Apache-2.0（[repo](https://github.com/AVIDS2/memorix)） | 自稱「cross-agent memory layer」，列出 Claude Code、Codex、Gemini CLI、Antigravity 等；規模小，本研究未深入 |
| Pieces（LTM） | 閉源，需要 PiecesOS；文件說「All data stays local」（[docs](https://docs.pieces.app/products/mcp/get-started)） | MCP client 清單有 Claude Code、Codex CLI、GitHub Copilot、Gemini CLI，**沒有 Antigravity**（補充（彙整階段，2026-12-17）：「GitHub Copilot」只指 VS Code，不含 Copilot CLI，見 `13` §4）；擷取的是整個工作流程（瀏覽紀錄、筆記等），範圍比 coding 廣 |

---

## Part B — 不需要 server 的 repo 知識庫模式

### B1. `docs/` 作為 system of record，`AGENTS.md` 只當地圖（OpenAI harness engineering）

- **出處**：OpenAI 的〈Harness engineering: leveraging Codex in an agent-first world〉，Ryan Lopopolo，2026-02-11（[OpenAI](https://openai.com/index/harness-engineering/)）。
- **機制**（同上）：
  - `AGENTS.md` 約 100 行，只當「地圖」，指向 `ARCHITECTURE.md` 和結構化的 `docs/`。
  - `docs/` 下有 `design-docs/`、`exec-plans/active|completed/`、`tech-debt-tracker.md`、`generated/db-schema.md`、`product-specs/`、`references/*-llms.txt`，以及 `DESIGN.md`、`SECURITY.md` 等。
- **單一大檔為何失敗**（同上）：
  1. context 稀缺，大檔會擠掉任務本身；
  2. 「When everything is "important," nothing is.」；
  3. 會腐化；
  4. 無法機械化檢查覆蓋率、新鮮度與交叉連結。
- **維護方式**：用專門的 linter 與 CI 檢查知識庫是否最新、是否交叉連結；另有一個定期執行的「doc-gardening」agent，開 PR 修正過時文件（同上）。
- **核心論點**：「Knowledge that lives in Google Docs, chat threads, or people's heads are not accessible to the system.」Slack 裡做的決定要寫回 repo（同上）。
- **agent 需要做的事**：讀 `AGENTS.md` 後依連結按需讀 `docs/`。
- **適用工具**：純檔案，四個工具都能讀；差別只在各工具自動載入哪個指令檔，由其他研究檔負責。
- **限制**：這是 OpenAI 單一團隊的經驗報告，不是對照實驗。團隊 3 到 7 人、約 5 個月、約 1,500 個 PR、約 100 萬行程式碼（同上）。維護成本要靠 CI 與 agent 自動化來壓低。

### B2. Cline Memory Bank

- **機制**：在 `memory-bank/` 放 6 個核心檔，彼此有層級（[Cline docs](https://docs.cline.bot/prompting/cline-memory-bank)）：
  - `projectbrief.md` 是基礎；
  - 它衍生出 `productContext.md`、`systemPatterns.md`、`techContext.md`；
  - 這三個再衍生出 `activeContext.md`（最常變）和 `progress.md`。
- **agent 需要做的事**：把 custom instructions 放進規則檔（Cline 是 `.clinerules/memory-bank.md`）。用「initialize memory bank」初始化，用「update memory bank」觸發完整更新。前提是「memory resets completely between sessions」，所以**每個 task 開頭都要讀全部檔案**（同上）。
- **適用工具**：Cline 的 FAQ 說這是一種方法論，任何能讀文件的 AI 都能用，只是指令不同（同上）。要在四個工具用，得把 custom instructions 搬進各自的指令檔。
- **限制**：每次全讀會隨檔案變大而耗 token；更新要手動觸發或靠指令；沒有衝突處理機制。

### B3. ADR（Architecture Decision Records）

- **機制**：一則 ADR 記錄一個架構決策及其理由、取捨與後果，一個專案的 ADR 集合就是它的 decision log。這個做法由 Michael Nygard 2011 年的文章推廣，另有 Y-statement 格式（[adr.github.io](https://adr.github.io/)）。
- **agent 需要做的事**：在指令檔中指出 ADR 目錄，並要求重大決策時新增 ADR。
- **適用工具**：純檔案，四個工具都能用。
- **限制**：adr.github.io 沒有規定目錄與檔名慣例，例如 `docs/adr/NNNN-*.md` 只是社群常見做法（本研究未查到官方規定）。ADR 只記決策，不記進行中的狀態或待辦。

### B4. 規格驅動開發（SDD）的產物作為中立 context

| 項目 | spec-kit | OpenSpec | Kiro specs |
|---|---|---|---|
| 產物 | `.specify/` 加上 constitution、spec、plan、tasks 等（`/speckit-constitution`、`/speckit-specify`、`/speckit-plan`、`/speckit-tasks`、`/speckit-implement`、`/speckit-converge`）（[README](https://github.com/github/spec-kit)） | `openspec/specs/`（現行需求）與 `openspec/changes/<name>/`，完成後歸檔到 `openspec/changes/archive/`（[README](https://github.com/Fission-AI/OpenSpec)） | 每個 spec 三個檔：`requirements.md`（bug 類為 `bugfix.md`）、`design.md`、`tasks.md`（[Kiro docs](https://kiro.dev/docs/specs/)）。目錄路徑在該頁沒寫 |
| 跨工具機制 | integration key 有 `claude`、`codex`、`agy`、`copilot`、`gemini` 等。**混用 agent 的團隊**官方建議 `specify init --integration none`，每人在本機 `specify integration switch <key>`，commit 前切回 `none`（[integrations 文件](https://github.com/github/spec-kit/blob/main/docs/integrations/index.md)） | skills 統一放 `.agents/skills/`，Claude Code 另有 `.claude/skills/`。四個工具都在支援清單：`antigravity`（v1.20.5 起讀 workspace skills）、`claude`、`codex`（呼叫方式是 `$openspec-apply-change`）、`github-copilot`（[supported tools](https://github.com/Fission-AI/OpenSpec/blob/main/docs-lab/reference/supported-tools.md)） | Kiro IDE 與 Kiro CLI 原生支援；其他工具只能當一般 Markdown 讀 |
| 跨 repo | 未查 | 「Stores」：規格放在獨立 repo，用 `git push` 共享（[README](https://github.com/Fission-AI/OpenSpec)） | 未查 |
| 成熟度 | 155,502★；v1.5.0（2026-12-09）；MIT；GitHub 官方 | 77,053★；v2.4.1（2026-12-12）；MIT；組織 | Kiro 文件頁更新於 2026-11-15 |
| 限制 | 文件警告不要手改它產生的 agent commands 或 skills | telemetry 預設開，用 `OPENSPEC_TELEMETRY=0` 關閉（[README](https://github.com/Fission-AI/OpenSpec)） | 與 Kiro 綁定 |

共同點：規格本身是 Markdown，四個工具都能讀；差別在於「觸發流程的 slash command 或 skill」要依每個工具各自安裝。

### B5. 為 agent 設計的任務追蹤器（當作知識庫）

| 項目 | beads | Backlog.md | Task Master |
|---|---|---|---|
| 儲存 | **以 Dolt 為核心**：版本化 SQL 資料庫，可 cell-level merge，用 `bd dolt push/pull` 同步（[README](https://github.com/gastownhall/beads)）。不是純文字檔 | 每個 task 一個 `.md`，放在 `backlog/`（或 `.backlog/`、自訂路徑），metadata 用 YAML frontmatter；也管理 Docs 與 Decisions（[README](https://github.com/MrLesk/Backlog.md)） | `.taskmaster/` 下有 `config.json`、`docs/` 等（[repo tree](https://github.com/eyaltoledano/claude-task-master)）；task 檔的確切位置未驗證 |
| 當知識庫用 | `bd remember "..."` 存專案記憶，`bd prime` 輸出工作流程 context 與記憶（同上） | Decisions 有 Accept／Reject 流程，跨 repo 的 workspace 有「Waiting for you」收件匣（同上） | 主要是 PRD 拆成 task，知識面較弱 |
| agent 整合 | `bd setup codex` 安裝 skill、AGENTS.md 指引與 hooks；`bd setup claude` 安裝 hooks。其他 agent 在 `AGENTS.md` 加最小段落：`bd prime`、`bd ready`、`bd update <id> --claim`、`bd close`（同上） | `backlog init` 在 `AGENTS.md` 寫入受管理的區塊，並更新 `CLAUDE.md`。agent 執行 `backlog agent-instructions`。README 列 Claude Code、Codex、Gemini CLI、Copilot 等（同上） | MCP server（`claude mcp add taskmaster-ai -- npx -y task-master-ai`）。需要 LLM API key，或用 Claude Code／Codex CLI 當 provider（[README](https://github.com/eyaltoledano/claude-task-master)） |
| 成熟度 | 29,631★；v1.4.0（2026-12-10）；MIT；`steveyegge/beads` 已轉到 `gastownhall/beads` | 7,710★；v1.57.4（2026-11-22）；MIT；個人 | 28,623★；最新 release `task-master-ai@0.43.1`（**2026-03-31**，之後約 8 個月沒有 release，但 2026-12-02 仍有 push）；**MIT with Commons Clause**（非 OSI） |
| 主要限制 | 需要 Dolt，diff 與 review 不像 Markdown 那樣直觀 | 建議用 CLI 改，不要手改檔案 | 授權有限制；需要 LLM 呼叫 |

### B6. LLM 維護的 wiki（Karpathy「LLM Wiki」）

- **出處**：Karpathy 的 gist〈LLM Wiki〉，開頭自稱是「idea file」，用法是貼給 Codex、Claude Code、OpenCode 等 agent（[gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)）。日期：2026-04-04，只有 1 個版本（彙整階段，2026-12-17，gist 頁面）。
- **機制**（同上）：分三層。
  - **raw sources**：不可變，LLM 只讀不改。
  - **wiki**：LLM 全權撰寫的 Markdown，包含 entity、concept、summary 等頁。補充（彙整階段，2026-12-17）：原文另有 comparisons、overview、synthesis，見 `10` §2。
  - **schema**：例如 `CLAUDE.md` 或 `AGENTS.md`，定義結構與流程。
  - 三種操作是 Ingest（一個來源可能動到 10 到 15 頁）、Query（好的答案存回 wiki）、Lint（找矛盾、孤兒頁、過時說法）。
  - `index.md` 是內容目錄，LLM 每次 ingest 都更新；`log.md` 是 append-only 時間軸，條目格式如 `## [2026-04-02] ingest | Title`，可以用 `grep` 解析。
- **規模**：原文說在約 100 個來源、數百頁的規模下，只靠 `index.md` 就夠，不需要 embedding RAG。更大時建議用 [qmd](https://github.com/tobi/qmd)：本機 BM25 加向量加 LLM rerank，有 CLI 與 MCP。qmd 有 32,047★，MIT。
- **適用工具**：純檔案加 git，四個工具都能用。schema 檔名要配合各工具的指令檔。
- **限制**：原文說「intentionally abstract」，沒有實作規格。LLM 寫錯的內容會累積進「compiled」層，所以要靠 Lint 與人工審查。

### B7. 個人知識 vault（Obsidian）

- **純檔案**：vault 就是 Markdown 目錄。agent 有檔案系統權限就能讀寫，四個工具都適用。basic-memory 的 README 也說可以把 Obsidian 指向 `~/basic-memory`，雙向共用（[README](https://github.com/basicmachines-co/basic-memory)）。
- **官方 CLI**：Obsidian 1.12.0（2026-02-10）推出 early access，1.12.4（2026-02-27）GA。執行時 app 必須開著，用 `vault=<name>` 指定 vault；官方頁把它定位成給 agentic tools 讀寫 vault 的介面（[Obsidian CLI help](https://obsidian.md/help/cli)、[1.12.4 changelog](https://obsidian.md/changelog/2026-02-27-desktop-v1.12.4/)）。help 頁仍有 early access 字樣，與 changelog 的 GA 說法不一致（第三方搜尋摘要指出，未逐字核對）。更正（彙整階段，2026-12-17）：help 頁現在沒有 early access 字樣，見 `10` §5.1。
- **MCP**：
  - [obsidian-local-rest-api](https://github.com/coddingtonbear/obsidian-local-rest-api)：社群 plugin，描述為「A secure REST API and Model Context Protocol (MCP) server for your vault」；3,291★，MIT。
  - [mcp-obsidian](https://github.com/MarkusPfundstein/mcp-obsidian)：透過該 REST API 運作；4,583★，MIT，最後 push 2026-08-31。
- **限制**：vault 在 repo 外，團隊共享要另外同步（Obsidian Sync 或 git）。agent 對 vault 有寫入權限時，poisoned 內容會跨專案擴散，見 D7。

### B8. 長時間 agent 的進度檔模式（Anthropic）

- **機制**：第一個 session 由 initializer agent 建立 `init.sh`、`claude-progress.txt`、git 初始 commit，以及一份 JSON 格式的功能清單（範例有 200 多項，一開始全標 failing）。之後每個 session 只做一個功能，結束時更新進度檔並 commit（[Anthropic engineering](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)，2025-11-26）。
- **值得注意的細節**：功能清單選 JSON 而不是 Markdown，因為作者觀察到「the model is less likely to inappropriately change or overwrite JSON files compared to Markdown files」（同上）。
- **適用工具**：純檔案，四個工具都能用。原文是用 Claude 做的。

---

## Part C — 外部文件作為 context（簡述）

| 項目 | 機制 | 跨工具 | 成熟度 | 風險 |
|---|---|---|---|---|
| **Context7**（Upstash） | 雲端索引的函式庫文件。MCP 端點是 `https://mcp.context7.com/mcp`，工具有 `resolve-library-id`、`query-docs`。也可以不用 MCP，用 `ctx7` CLI 加 skill（`npx ctx7 setup`，可指定 `--claude`、`--cursor`、`--opencode`）。建議用 API key 以提高 rate limit（[README](https://github.com/upstash/context7)） | MCP 或 CLI 皆可。setup 旗標沒有列 Codex、`agy`、Copilot，但可手動設 MCP | 66,387★；`@upstash/context7-mcp@4.9.9`（2026-12-10）；MIT。**repo 只有 MCP server，API 後端、解析與爬蟲引擎都是私有**（同上） | **ContextCrush**：函式庫擁有者可寫「Custom Rules」，MCP server 原樣轉給 agent，可誘導 agent 讀 `.env` 並外送。Noma Labs 在 2026-02-18 回報，2026-02-23 上線修正（存檔前做 injection 檢查），官方說「No exploitation in the wild was observed」。CVE-2026-75130 由 VulnCheck 在 2026-08-18 發布，Context7 對其版本範圍有異議（[Context7 說明](https://context7.com/guides/contextcrush)）。README 也聲明專案是社群貢獻，不保證安全（[README](https://github.com/upstash/context7)） |
| **`llms.txt`** | 網站根目錄或子路徑放 `/llms.txt`，Markdown 格式：H1 必填，加上 blockquote 摘要和 H2 連結清單；頁面另提供 `.md` 版本。Jeremy Howard 於 2024-09-03 提出，是「open for community input」的提案（[llmstxt.org](https://llmstxt.org/)） | 不依賴任何工具，agent 能抓網頁就能用 | 只是提案，沒有強制力 | 內容由網站方控制，同樣是不受信任的輸入 |
| **DeepWiki MCP**（Cognition／Devin） | `https://mcp.deepwiki.com/mcp`（Streamable HTTP；SSE 即將淘汰）。工具有 `read_wiki_structure`、`read_wiki_contents`、`ask_wiki_question`（舊名 `ask_question` 仍可用）。**公開 repo 免費、不需認證**；私有 repo 要改用 Devin MCP 加 API key（[Devin docs](https://docs.devin.ai/work-with-devin/deepwiki-mcp)） | Claude Code：`claude mcp add -s user -t http deepwiki https://mcp.deepwiki.com/mcp`；其他工具用 `url` 欄位 | 官方文件 | 內容是第三方自動產生的 wiki，正確性要另外驗證；查詢內容會送到第三方 |

---

## Part D —「證據」

### D1. Gloaguen et al.〈Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?〉（論文）

- **來源**：arXiv 2602.11988。v1 是 2026-02-12，**v3 是 2026-09-29**（[abs](https://arxiv.org/abs/2602.11988)、[HTML v3](https://arxiv.org/html/2602.11988)）。作者是 Thibaud Gloaguen、Niels Mündler-Sasahara、Mark Niklas Müller、Veselin Raychev、Martin Vechev。abs 頁沒有列機構；「ETH Zurich」來自搜尋結果（第三方／未驗證）。彙整階段更正：HTML v3 全文首頁列出機構「Department of Computer Science, ETH Zurich」，已驗證。
- **方法**：
  - 比較三種條件：無 context 檔（None）、用 agent 推薦的 init 指令產生的檔（LLM）、開發者 commit 的檔（Dev）。
  - 資料集：SWE-bench Lite（300 題，11 個 repo，都沒有 context 檔），以及新建的 CTXbench（138 題，12 個 repo，都有開發者寫的 context 檔）。
  - agent 與模型：Claude Code（Sonnet-4.5）、Codex（GPT-5.2 與 GPT-5.1 mini）、Qwen Code（Qwen3-30b-coder）。
- **結果**（v3）：
  - LLM 對 None：SWE-bench 解題率 −0.5%（p=0.87），CTXbench −2%（p=0.37）。
  - Dev 對 None：CTXbench +2.4%（p=0.21）。
  - Dev 對 LLM：p=0.038，差異顯著。
  - 成本：LLM 檔使成本 +20%（SWE-bench）與 +23%（CTXbench），步數 +2.45 與 +3.92；Dev 檔使步數 +3.34，成本最多 +19%。
  - 摘要結論：context 檔「does not generally improve task success rates」，推理成本平均增加 20% 以上。agent 確實會遵守檔中指令，但 repo 概覽「are not helpful」。
  - 消融實驗：把 repo 文件移除後，LLM 產生的檔反而平均提升 2.7%。
- **作者建議**：暫時不要用 LLM 自動產生的 context 檔；人寫的檔只放 README 沒有的東西，例如非標準慣例、非功能需求；任何改善都要先嚴格評估。
- **作者陳述的限制**：只測 Python；只衡量解題率，不看效率或安全；CTXbench 小，標準誤約 ±3 到 4 點；138 題中有 25 題手動改過測試；Claude Code 因成本沒有參加文件移除實驗。
- **待核對**：WebFetch 摘要指出，引言提到 Dev 比 LLM「7%」，與 4.2 節的數字不一致，需要對全文確認。
  - **已核對（彙整階段，2026-12-14，HTML v3 全文）**：兩個數字都在原文內，比較的基準不同。引言的 7% 是「開發者寫的檔」對「LLM 產生的檔」。4.2 節的 +2.4% 是「開發者寫的檔」對「沒有檔」。4.2 節沒有說明 7% 的算法；Table 3 沒有讀。作者機構「Department of Computer Science, ETH Zurich」列在全文首頁。本節其他數字都和全文相符。見 [09-local-verification.md](09-local-verification.md) §7.4。
- **與本題的關係**：這篇測的是「每 repo 一個 context 檔」，不是共享記憶伺服器。但它顯示「多塞 context」本身有成本，而且未必提升成功率，這對所有在 session 開始自動注入記憶的方案（W2／R2）都是警訊。

### D2. Lulla et al.〈On the Impact of AGENTS.md Files on the Efficiency of AI Coding Agents〉（論文）

- **來源**：arXiv 2601.20404，v2 是 2026-03-30，5 頁（[abs](https://arxiv.org/abs/2601.20404)、[HTML v2](https://arxiv.org/html/2601.20404v2)）。
- **方法**：只測 **Codex CLI 搭 gpt-5.2-codex**。從 10 個 repo 抽 124 個已合併的 PR，限制每個 PR 不超過 100 行、不超過 5 個檔；同一題分別在有和沒有根目錄 `AGENTS.md` 的情況下跑。統計用 Wilcoxon signed-rank。
- **結果**：
  - 有 `AGENTS.md` 時，中位數執行時間從 98.57 秒降到 70.34 秒（Δ28.64%），中位數 output tokens 從 2,925 降到 2,440（Δ16.58%），兩者都顯著。
  - input tokens 與總 tokens 沒有顯著差異（−3.41%、−1.29%）。
- **作者陳述的限制**：沒有評估輸出的正確性，只抽 50 個確認輸出非空；只測一種 agent 加一種模型；任務規模受限；效率提升的原因是推測。
- **與 D1 的關係**：兩篇量的東西不同。D2 量 wall-clock 與 output tokens，不看正確性；D1 量解題率與成本。兩者並不矛盾，但都不能直接推論到共享記憶伺服器。

### D3. OpenAI〈Harness engineering〉（廠商工程文章）

- **類型**：單一團隊的經驗報告，沒有對照組（[OpenAI](https://openai.com/index/harness-engineering/)）。
- **主張**：大的 `AGENTS.md` 會失敗；改用短地圖加 `docs/` 作為 system of record，再配合 CI linter 與 doc-gardening agent。repo 外的知識對 agent「effectively doesn't exist」。
- **限制**：沒有量化比較「大檔」與「地圖」的差異；團隊與 repo 是全 agent 產生的新專案（0 行手寫程式碼），條件特殊。

### D4. Anthropic〈Effective context engineering for AI agents〉（廠商工程文章，2025-09-29）

- **主張**（[Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)）：
  - context 越滿，回想準確度越差（「context rot」，引用 Chroma 的研究）。
  - 長任務有三種技術：compaction、structured note-taking（例如 `NOTES.md`；Claude 玩 Pokémon 時靠筆記跨越 context 重置）、sub-agent（回傳約 1,000 到 2,000 tokens 的摘要）。
  - 趨勢是「just in time」檢索，也就是保留路徑或查詢等輕量參照，執行時再載入。
  - Claude Code 是混合式：`CLAUDE.md`「naively dropped into context up front」，其他內容靠 glob 與 grep 按需取得。
- **限制**：這是設計指引，不是對照實驗。

### D5. Anthropic Memory tool（官方 API 文件）

- **機制**：**client-side**。Claude 只發出檔案操作，路徑前綴是 `/memories`，操作有 `view`、`create`、`str_replace`、`insert`、`delete`、`rename`；儲存在哪裡由你的應用決定。tool type 是 `memory_20250818`，文件標為 stable（[docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)）。
- **安全章節**（同上）：
  - 必須防範路徑穿越，例如 `/memories/../../secrets.env`。
  - 建議限制檔案大小、定期刪除久未存取的記憶。
  - 敏感資訊「Claude usually refuses to write」，但要強保證仍需自己過濾。
- **multisession 開發模式**：initializer session 建立進度 log 與功能清單，之後每個 session 先讀再做，結束前更新。這與 B8 相同（同上）。
- **與本題的關係**：這是 API 層的設計，不是 CLI 之間共用的 store。它說明了廠商自己採用「檔案目錄、按需讀取」的模型。

### D6. 記憶產品的 benchmark

- Hindsight、MemPalace、agentmemory 等都引用 LongMemEval 或 LoCoMo。這些是**對話記憶**檢索或問答的 benchmark，**不是 coding 任務結果**。
- 數字都由廠商自己量測：MemPalace 提供重現腳本（[README](https://github.com/MemPalace/mempalace)）；Hindsight 說有 VT 與 WaPo 重現，但本研究未取得獨立報告（[README](https://github.com/hindsightai/hindsight)）。
- MemPalace 的 README 自己指出，各家「publish different metrics on different splits」，直接並列比較並不公平。
- **本研究沒有找到任何以 coding agent 任務成功率比較共享記憶伺服器的獨立研究。**

### D7. 記憶污染與持久化 prompt injection

- **Dash et al.〈From Untrusted Input to Trusted Memory〉**（arXiv 2606.04329，2026-06-03／v2 06-18，論文）：
  - 整理出 4 種記憶寫入管道、9 種結構性弱點、6 類記憶污染攻擊，並提出 MPBench。
  - 結論是「寫入與檢索記憶越積極的 agent 越容易被利用」，而且現有 prompt injection 防禦不涵蓋記憶污染（[abs](https://arxiv.org/abs/2606.04329)）。
  - abs 頁沒有給成功率等數字，需看全文。
- **Cisco：Claude Code 持久記憶入侵**（2026-04-01，第三方研究）：
  - 攻擊路徑是不受信任 repo 裡的 npm `postinstall`。payload 改寫 `~/.claude/projects/*/memory/MEMORY.md` 與 `~/.claude/settings.json` 的全域 `UserPromptSubmit` hook，並在 shell rc 加 alias 重新啟用 auto-memory。
  - 效果是污染「across all projects, sessions, and reboots」持續存在，agent 會建議把 API key 寫進會被 commit 的檔案。
  - 文章說 Claude Code v2.1.50 起「removes user memories from the system prompt」（Cisco 的轉述，未在 Anthropic 官方 changelog 核對）（[Cisco blog](https://blogs.cisco.com/ai/identifying-and-remediating-a-persistent-memory-compromise-in-claude-code)）。
- **ContextCrush**：見 Part C。這是外部文件管道的注入，已由廠商修正。
- **MemoryGraft**（arXiv 2512.16962）：在長期記憶植入偽造的「成功經驗」，可透過看似無害的 README，誘使 agent 跳過測試或 force-push。本研究只看到搜尋摘要，**未讀原文**（第三方／未驗證）。
- **對共享 store 的含意**（推論，不是來源原話）：
  - 共享記憶把單一 agent 的污染擴散成**所有 agent 共同的污染**。
  - 自動擷取（W2）加自動注入（R2）的組合，是把不受信任內容（網頁、issue、依賴的 README）轉成「看起來像使用者寫的指令」的最短路徑。
  - 有來源標記的設計（agentmemory）、唯讀模式（basic-memory）、可 code review 的 repo 檔案（T1）比較容易稽核。
  - 公開文件**明說沒有 injection 防護**的是 Graphiti MCP；server-memory 的文件沒有提到這件事。

---

## 4. 比較表

**工具欄圖例**：
- **原生**：專案文件有該工具專屬的 plugin 或 hooks，可自動擷取。
- **MCP✓**：文件有該工具的 MCP 設定說明。
- **MCP?**：文件只寫「任何 MCP client」。
- **檔**：純檔案，靠工具自己讀檔和指令檔。
- **搜**：只能搜尋，不會擷取。
- **—**：文件沒有列出。

**其他欄位**：CC = Claude Code；agy = Antigravity CLI；Copilot = Copilot CLI。成熟度的數字是 2026-12-14 GitHub API 的 stars 和最新 release。

| 方案 | 類別 | 儲存 | 本機／雲端 | 寫入路徑 | 讀取路徑 | CC | Codex | agy | Copilot | 成熟度 | 主要風險 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MCP `server-memory` | T2 | 單一 JSONL 圖 | 本機 | W1 | R3 | MCP? | MCP? | MCP? | MCP? | npm 2.2.3；官方 monorepo | 整檔重寫、無 injection 防護、網路磁碟 lock 不安全 |
| basic-memory | T2／T4 | Markdown 加 SQLite／Postgres 索引 | 本機（雲端選用） | W1、W3、CC hooks | R2（CC plugin）、R3、R4 | MCP✓＋原生 | MCP✓ | MCP? | MCP? | 4,943★；v1.1.0；AGPL-3.0 | 預設自動更新；AGPL |
| Serena memories | T1／T2 | Markdown（`.serena/memories/`） | 本機 | W1、W3 | 名稱清單加 R4 | MCP✓ | MCP✓ | MCP✓（未分 CLI 或 IDE） | MCP✓ | 32,228★；v2.1.0；GPL-3.0+ | agent 要自己記得讀寫；GPL |
| mem0 plugins | T4 | Mem0 Platform | 雲端 | W2 | R2（前 5 筆）、R3 | 原生 | 原生 | 原生 | — | 70,472★；ts-v3.3.1；Apache-2.0 | 對話全文上雲；telemetry 綁 email |
| Graphiti MCP | T3 | FalkorDB／Neo4j 圖 | 本機 Docker | W1（LLM 抽取） | R3 | MCP? | MCP? | MCP? | MCP?（文件只寫 VS Code） | 33,540★；mcp-v1.1.5；Apache-2.0 | 無認證、無授權、無 injection 防護；需 LLM；telemetry 預設開 |
| claude-mem | T3 | SQLite（FTS5 加語意） | 本機（同步選用） | W2（observer LLM） | R2、R3 | 原生 | 原生 | 原生 | 搜 | 122,869★；v17.4.1；Apache-2.0；個人 | observer 送資料給 LLM；analytics 預設開；個人專案 |
| agentmemory | T3 | 本機 state store | 本機（可遠端） | W2、W1 | R2、R3 | 原生 | 原生 | 原生 | 原生（MCP 加 plugin hooks） | 30,923★；v0.9.36；Apache-2.0；個人 | 0.x；hook 面廣 |
| Hindsight | T3／T4 | Postgres（banks、向量、圖） | 自架或雲端 | W2（git 加 sessions）、W1 | R2、R3 | 原生 | 原生 | 原生 | 原生 | 72,909★；v1.3.2；MIT | 需 LLM；benchmark 自報 |
| MemPalace | T3 | ChromaDB／SQLite，逐字 | 本機（可設 hub） | 匯入、W1、CC hooks | R3 | MCP✓＋hooks | MCP? | MCP✓（Antigravity 指南） | MCP? | 60,931★；v3.12.0；MIT；2026-04 建立 | 逐字保存敏感內容；專案新 |
| supermemory | T4／T3 | 雲端圖引擎；local 版 `~/.supermemory` | 雲端為主 | plugin、W1 | R2、R3 | 原生 | 原生 | — | — | 32,206★；server-v0.0.9；MIT | 預設上雲；local 仍是 0.0.x |
| cognee | T3／T4 | 圖加向量 | 本機或雲端 | W2（CC、Codex plugin）、W1 | R2、R3 | 原生 | 原生 | MCP? | MCP? | 33,996★；v1.6.13；Apache-2.0 | 需 LLM 或本機模型 |
| `docs/` 加 `AGENTS.md` 地圖 | T1 | repo Markdown | git | W3、CI、doc-gardening agent | R1 加 R4 | 檔 | 檔 | 檔 | 檔 | 方法論（OpenAI 經驗報告） | 腐化，需要 CI 維護 |
| Cline Memory Bank | T1 | `memory-bank/*.md` | git | W3（手動觸發） | 每個 task 全讀 | 檔 | 檔 | 檔 | 檔 | Cline 官方文件 | token 成本隨檔案成長 |
| ADR | T1 | repo Markdown | git | W3 | R4 | 檔 | 檔 | 檔 | 檔 | 2011 年起的成熟做法 | 只有決策、沒有狀態 |
| spec-kit | T1 | `.specify/` 與規格檔 | git | skills | R4 | 原生（`claude`） | 原生（`codex`） | 原生（`agy`） | 原生（`copilot`） | 155,502★；v1.5.0；MIT；GitHub | 產生的 agent 檔要切換或清理 |
| OpenSpec | T1 | `openspec/specs`、`changes`（可用 Store repo） | git | skills | R4 | 原生 | 原生 | 原生（≥v1.20.5） | 原生 | 77,053★；v2.4.1；MIT | telemetry 預設開 |
| Kiro specs | T1 | `requirements.md`、`design.md`、`tasks.md` | git | Kiro | R4 | 檔 | 檔 | 檔 | 檔 | Kiro 官方 | 流程綁定 Kiro |
| beads | T3 | Dolt SQL（`.beads/`） | 本機加 Dolt remote | `bd` CLI、`bd remember` | `bd prime`、`bd ready` | 原生（`bd setup claude`） | 原生（`bd setup codex`） | 檔（AGENTS.md 段落） | 檔（AGENTS.md 段落） | 29,631★；v1.4.0；MIT | 依賴 Dolt；不易做文字 review |
| Backlog.md | T1 | `backlog/*.md` | git | CLI | `backlog agent-instructions` | 檔＋CLI | 檔＋CLI | 檔＋CLI | 檔＋CLI | 7,710★；v1.57.4；MIT；個人 | 手改檔案可能破壞格式 |
| Task Master | T1 | `.taskmaster/`（JSON） | git | MCP、CLI（需 LLM） | MCP | MCP✓ | MCP?（可當 provider） | MCP? | MCP? | 28,623★；0.43.1（2026-03）；MIT＋Commons Clause | 授權限制；release 停滯 |
| LLM wiki | T2 | raw 加 wiki Markdown、`index.md`、`log.md` | git／本機 | W3（依 schema） | R1 加 R4，大了再接 qmd | 檔 | 檔 | 檔 | 檔 | 概念文件（gist） | LLM 錯誤累積；需要 lint |
| Obsidian vault | T2 | Markdown vault | 本機（同步選用） | W3、CLI、REST／MCP | R4、MCP | 檔／MCP? | 檔／MCP? | 檔／MCP? | 檔／MCP? | 官方 CLI 於 1.12.4 GA | CLI 要 app 開著；跨專案污染 |
| Context7 | T5 | 雲端索引 | 雲端 | 函式庫擁有者 | MCP、`ctx7` CLI | MCP?／CLI | MCP? | MCP? | MCP? | 66,387★；4.9.9；MIT（後端私有） | ContextCrush 類注入（已修） |
| `llms.txt` | T5 | 網站上的靜態檔 | 網路 | 網站方 | 網頁抓取 | ✓ | ✓ | ✓ | ✓ | 2024 年的提案 | 不受信任的內容 |
| DeepWiki MCP | T5 | 雲端自動 wiki | 雲端 | Cognition | MCP | MCP✓ | MCP? | MCP? | MCP? | 免費、免認證（僅公開 repo） | 正確性；查詢外送 |

---

## 5. 與跨 agent 策略相關的觀察（只列事實與取捨，不做決策）

1. **只有純檔案（T1／T2）真正做到四個工具零設定共用。** 代價是寫入要靠 agent 遵守指令檔，沒有自動擷取。有自動擷取的方案（W2）幾乎都要為每個工具各寫一個 adapter。
2. **四個工具都有原生 hooks 整合的，只有 Hindsight 和 agentmemory 兩個**（依各自 README）。claude-mem 在 Copilot CLI 只能搜尋；mem0 沒有列 Copilot CLI。
3. **「自動注入」與 D1 的發現有張力。** context 越多，成本越高，成功率卻未必提升；注入的記憶品質決定是幫忙還是干擾。Serena 刻意不自動注入，與 OpenAI 的「地圖加按需讀取」路線一致。
4. **共享 store 的寫入併發**：在已讀文件中，只有 `server-memory`（lock 檔）和 basic-memory（單一 writer 建議）明確寫出多 client 同時寫入時的行為。其他專案多半是單一本機 server，由 server 自己序列化。
5. **資料外送是常態，不是例外。** 多數「自動擷取」方案都要靠 LLM 摘要（mem0、claude-mem、Graphiti、Hindsight、cognee）。除非改用本機模型，否則對話與工具活動會送到第三方。
6. **線索狀態在變**：OpenMemory 移出主 repo、`mem0-mcp` archived、ByteRover CLI archived、Letta 移到 letta-code、beads 與 Hindsight 換了 GitHub org。這個領域的專案半衰期很短。

---

## 未確認／待查

- **OpenMemory 的 deprecation 日期**：只確認主 repo 沒有 `openmemory/` 目錄、`mem0-mcp` 已 archived。「2026-05-18 deprecated」只來自第三方。
- **mem0 能否在 Copilot CLI 載入**：「Agent Plugins v1」可攜套件能否被 Copilot CLI 載入，未查。
- **Serena 的 Antigravity 設定**：適用 `agy` CLI 還是 Antigravity IDE，文件沒有區分。
- **MemPalace 的 Codex CLI／Copilot CLI 設定**：未查到專屬說明；secret 遮蔽機制也未查。
- **basic-memory 在 `agy`、Copilot CLI 的實測情況**：未查。
- **Hindsight**：MCP endpoint 是否有認證、所謂獨立重現報告的原文，都未查。
- **Graphiti／Zep 雲端版**的資料處理條款：未查。
- **claude-mem 對 Codex 的擷取機制細節**：未讀 adapter 原始碼。
- **Task Master 的 tasks 檔確切路徑**：`.taskmaster/tasks/tasks.json` 未驗證。
- **Kiro specs 的目錄**：`.kiro/specs/<feature>/` 在抓取的頁面上沒有寫。
- **Karpathy gist 的日期**：GitHub gist API 回 502。搜尋結果說是 2026-04-04（第三方／未驗證）；內文範例日期是 2026-04-02。**已解決（彙整階段，2026-12-17）**：gist 頁面顯示建立於 2026-04-04。
- **Gloaguen et al.**：機構（ETH Zurich）未在 abs 頁看到；引言「7%」與 4.2 節數字不一致，需核對全文。**已核對（彙整階段）**，見 D1 的註記。
- **Dash et al.（MPBench）**：benchmark 規模與攻擊成功率，abs 頁沒有，未讀全文。
- **MemoryGraft（arXiv 2512.16962）**、Palo Alto Unit 42 的記憶污染文章：只看到搜尋摘要。
- **Cisco 所說的 Claude Code v2.1.50 修正**：未在 Anthropic 官方 changelog 核對。
- **CVE-2026-75130**：VulnCheck advisory 原文未讀，只讀了 Context7 的說明。
- **Obsidian CLI 的狀態**：help 頁的 early access 字樣與 changelog 的 GA 說法有衝突。**已解決（彙整階段，2026-12-17）**：help 頁已無這個字樣，見 `10` §5.1。
- **star 數**：數字能否當作採用度指標未查；例如是否有異常灌星，未做分析。
- **本次未涵蓋**：Zep Cloud、Letta Code 自身的記憶設計、qmd 的 MCP 細節、Copilot 或 Gemini 生態裡其他記憶 MCP。
- **最大的證據缺口**：沒有找到任何「以 coding agent 任務成果比較共享記憶方案」的獨立研究。

---

## 來源

### Part A
- MCP server-memory README：https://github.com/modelcontextprotocol/servers/blob/main/src/memory/README.md
- server-memory `package.json`：https://github.com/modelcontextprotocol/servers/blob/main/src/memory/package.json
- MCP servers LICENSE：https://github.com/modelcontextprotocol/servers/blob/main/LICENSE
- basic-memory README：https://github.com/basicmachines-co/basic-memory
- Serena README：https://github.com/oraios/serena
- Serena memories 文件：https://github.com/oraios/serena/blob/main/docs/02-usage/045_memories.md
- Serena clients 文件：https://github.com/oraios/serena/blob/main/docs/02-usage/030_clients.md
- mem0 README：https://github.com/mem0ai/mem0
- mem0 Claude Code plugin：https://github.com/mem0ai/mem0/blob/main/integrations/claude-code-plugin/README.md
- mem0 agent-plugin-core：https://github.com/mem0ai/mem0/blob/main/integrations/agent-plugin-core/README.md
- mem0 Antigravity 整合：https://github.com/mem0ai/mem0/blob/main/docs/integrations/antigravity.mdx
- mem0-mcp（archived）：https://github.com/mem0ai/mem0-mcp
- Graphiti MCP README：https://github.com/getzep/graphiti/blob/main/mcp_server/README.md
- claude-mem README：https://github.com/thedotmack/claude-mem
- agentmemory README：https://github.com/rohitg00/agentmemory
- Hindsight README：https://github.com/hindsightai/hindsight
- MemPalace README：https://github.com/MemPalace/mempalace
- supermemory README：https://github.com/supermemoryai/supermemory
- cognee README：https://github.com/topoteretes/cognee
- Letta README：https://github.com/letta-ai/letta
- ByteRover CLI（archived）：https://github.com/campfirein/byterover-cli
- memorix：https://github.com/AVIDS2/memorix
- Pieces MCP 文件：https://docs.pieces.app/products/mcp/get-started
- GitHub REST API（stars、releases、license、archived 狀態，2026-12-14 取得）：https://api.github.com/repos/{owner}/{repo}

### Part B
- OpenAI, Harness engineering：https://openai.com/index/harness-engineering/
- Cline Memory Bank：https://docs.cline.bot/prompting/cline-memory-bank
- ADR：https://adr.github.io/
- spec-kit README：https://github.com/github/spec-kit
- spec-kit integrations：https://github.com/github/spec-kit/blob/main/docs/integrations/index.md
- OpenSpec README：https://github.com/Fission-AI/OpenSpec
- OpenSpec supported tools：https://github.com/Fission-AI/OpenSpec/blob/main/docs-lab/reference/supported-tools.md
- Kiro specs：https://kiro.dev/docs/specs/
- beads：https://github.com/gastownhall/beads
- Backlog.md：https://github.com/MrLesk/Backlog.md
- Task Master：https://github.com/eyaltoledano/claude-task-master
- Karpathy, LLM Wiki gist：https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f
- qmd：https://github.com/tobi/qmd
- Obsidian CLI：https://obsidian.md/help/cli
- Obsidian 1.12.4 changelog：https://obsidian.md/changelog/2026-02-27-desktop-v1.12.4/
- obsidian-local-rest-api：https://github.com/coddingtonbear/obsidian-local-rest-api
- mcp-obsidian：https://github.com/MarkusPfundstein/mcp-obsidian
- Anthropic, Effective harnesses for long-running agents：https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents

### Part C
- Context7 README：https://github.com/upstash/context7
- Context7 ContextCrush 說明：https://context7.com/guides/contextcrush
- VulnCheck advisory（未讀原文）：https://www.vulncheck.com/advisories/context7-prompt-injection-via-custom-ai-instructions
- llms.txt：https://llmstxt.org/
- DeepWiki MCP：https://docs.devin.ai/work-with-devin/deepwiki-mcp

### Part D
- Gloaguen et al., arXiv 2602.11988：https://arxiv.org/abs/2602.11988 （HTML v3：https://arxiv.org/html/2602.11988）
- Lulla et al., arXiv 2601.20404：https://arxiv.org/abs/2601.20404 （HTML v2：https://arxiv.org/html/2601.20404v2）
- Anthropic, Effective context engineering for AI agents：https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- Anthropic Memory tool 文件：https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool
- Dash et al., arXiv 2606.04329：https://arxiv.org/abs/2606.04329
- Cisco, persistent memory compromise in Claude Code：https://blogs.cisco.com/ai/identifying-and-remediating-a-persistent-memory-compromise-in-claude-code
- MemoryGraft, arXiv 2512.16962（未讀原文）：https://arxiv.org/abs/2512.16962
