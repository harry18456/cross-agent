# 11 — Code graph、codebase 索引與 MCP context 層

- 日期：2026-12-14 收集；2026-12-17 補查的項目會標「12-17 補查」。
- 範圍：把 codebase 建成索引，再經 MCP 給多個 agent 共用。索引的形式包括 code graph、符號索引、語意索引、知識圖。
- 目標工具：Claude Code、Codex CLI、Antigravity CLI（`agy`）、GitHub Copilot CLI。
- 不在範圍：
  - LLM 維護的 wiki 與 Markdown 知識庫，見 `10-llm-wiki-knowledge-layer.md`。
  - 知識庫 SaaS 與商業 context 產品的商業面，見 `13-knowledge-saas-context-products.md`。
  - 終端機或桌面產品內建的共用 context，見 `14-product-integrated-context.md`。
  - 記憶 server 與外部文件 MCP，見 `07` 的 Part A 與 Part C。MCP 協定基礎見 `05` §3。
- 方法：
  - GitHub 數字在 2026-12-14 以 GitHub REST API（`api.github.com/repos/<owner>/<repo>`、`/releases/latest`）取得。
  - npm 與 PyPI 版本以兩個 registry 的官方 API 取得。
  - CVE 與 advisory 以 OSV.dev API 和各 repo 的 GitHub Security Advisories 頁查詢。
- 標記的意思：
  - 「第三方／未驗證」：只來自第三方文章或搜尋摘要。
  - 「自報」：專案或廠商自己量測，沒有找到獨立重現。
  - 「推論」：本檔的推論，不是來源原話。
- 本檔只整理事實與取捨，不提出建議。

## 0. 重點

1. **code graph 類在 2026 年快速成長。** 4 個專案超過 3 萬星：graphify（160,815★）、codebase-memory-mcp（50,009★）、GitNexus（49,168★）、code-review-graph（33,168★）。4 個都在 2025-08 以後建立。
2. **主流做法是本機解析，不用 LLM。** 它們用 tree-sitter 抽出符號與呼叫關係，存進 SQLite 或內嵌圖資料庫。這 4 個專案中，只有 graphify 會把文件、PDF、圖片交給 LLM 抽取；GitNexus 的 LLM wiki 是選用。
3. **多數專案附「一次寫入多個 agent」的安裝器。** codebase-memory-mcp 與 code-review-graph 的文件明列 Claude Code、Codex CLI、Copilot CLI、Antigravity。沒有任何專案的文件寫出 `agy` 這個名稱。
4. **同一份索引給多個 agent，要看 process 模型。** stdio 是每個 client 各啟一個 process。GitNexus 建議多 agent 時改開一個 HTTP server。Serena 只在所有 client 都在同一專案時可共用一個 instance。
5. **四個工具現在都會延遲載入或過濾 MCP 工具定義。** Claude Code 預設延遲載入；Copilot CLI 約 30 個工具以上才啟用 tool search；`agy` 預設 lazy；Codex 有 `deferred` 曝光面與 allow／deny list。
6. **獨立證據是混合的。** 語意檢索在唯讀問答勝過 planner 加 subagent 的 agentic search（65.2% 對 46.2%）。AST、call graph 等結構地圖在定位階段省 25–39% token，在修補階段成功率持平。一項小模型研究說 graph 幾乎沒有加成。
7. **專案自己的論文顯示代價。** codebase-memory-mcp 的論文說 token 少 10 倍，但答案品質是 83%，低於檔案探索 agent 的 92%。兩邊都用 Opus 4.6，由第一作者人工評分（§6.1）。
8. **索引不受信任的 repo 本身就是攻擊面。** 已公開的 advisory：Serena 1 個（DNS rebinding 到 RCE）、Repomix 2 個、code-graph-rag 2 個、graphify 2 個、codebase-memory-mcp 5 個（§7.5）。

## 1. 名詞

| 名詞 | 意思 |
|---|---|
| code graph | 把程式碼的符號（函式、類別）當節點，把呼叫、import、繼承當邊，存成一張圖。 |
| AST | abstract syntax tree，語法樹。解析器把原始碼轉成的樹狀結構。 |
| tree-sitter | 一套增量解析器，支援上百種語言，能快速產生 AST。 |
| LSP | Language Server Protocol。編輯器向 language server 查詢定義、參照、改名的標準協定。 |
| embedding | 把一段文字或程式碼轉成一串數字（向量）。意思相近的內容，向量距離也近。 |
| 向量資料庫 | 存 embedding 並做相似度搜尋的資料庫，例如 Milvus。 |
| BM25 | 傳統的關鍵字排序演算法。grep 類搜尋的「正式版」。 |
| hybrid search | 關鍵字搜尋加語意搜尋，再合併排序。RRF 是常見的合併方法。 |
| Cypher | 圖資料庫的查詢語言。 |
| GraphRAG | 先用 LLM 從文件抽出實體與關係，建成知識圖，再用圖做檢索的方法。 |
| agentic search | agent 不靠預先建好的索引，而是在執行時反覆呼叫 grep、glob、讀檔來找程式碼。 |
| tool search | client 先不把全部工具定義放進 context，需要時再搜尋並載入。 |
| daemon | 在背景常駐、可被多個 process 連線的服務程序。 |

## 2. 家族地圖

| 家族 | 定義 | 主要專案（2026-12-14 仍存在） |
|---|---|---|
| (a) 符號導航 | 用 LSP 或 AST 回答「定義在哪、誰呼叫它」，經 MCP 提供。通常不建持久的圖。 | Serena、mcp-language-server、code-index-mcp、codanna；Claude Code 與 Copilot CLI 也內建 LSP 接口（§2.1） |
| (b) code graph | 用 tree-sitter 建持久的圖，支援影響範圍、呼叫路徑、架構查詢。 | GitNexus、codebase-memory-mcp、code-review-graph、graphify、CodeGraphContext、code-graph-rag |
| (c) 語意索引 | 把程式碼切塊後做 embedding，存進向量庫，用相似度搜尋。 | claude-context（Zilliz）、cocoindex-code |
| (d) hosted context engine | 廠商在雲端或自家伺服器建索引，用 MCP 端點提供。 | Augment Context Engine MCP、Sourcegraph MCP。Greptile MCP 不屬於此類（§4） |
| (e) 不需 server 的 repo map 與打包 | 每次產生一份精簡地圖或整包檔案，直接放進 prompt。 | Aider repo map、Repomix（也有 MCP 模式） |
| (f) 通用 GraphRAG 框架 | 用 LLM 抽取實體建圖，不是為程式碼設計。 | Microsoft GraphRAG、LightRAG |
| (g) 對照：agent 自己的搜尋 | 四個目標工具自己怎麼找程式碼。 | 見 §6.3 |

### 2.1 agent 內建的符號導航

- **Claude Code**：內建工具分五類，其中「Code intelligence」能跳到定義、找參照，但需要安裝 code intelligence plugins（[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)）。
- **Copilot CLI**：可設定 LSP server。設定檔依優先序是 `.github/lsp.json`、plugin、`~/.copilot/lsp-config.json`。官方頁說「Language servers index your project in the background」（[LSP servers](https://docs.github.com/en/copilot/concepts/agents/copilot-cli/lsp-servers)）。
- **Copilot CLI 的 C++**：2026-09-22 起支援「whole codebase indexing」，預設開啟，用 Microsoft C++ Language Server 建持久的符號索引（[changelog](https://github.blog/changelog/2026-09-22-faster-c-code-intelligence-with-whole-codebase-indexing)）。
- **Codex CLI、`agy`**：本次讀到的一手文件沒有提到 LSP 接口。

## 3. 專案細節

本節詳述 11 個專案。數字都是 2026-12-14 的觀察。

### 3.1 Serena（家族 a）

- **索引內容**：經 LSP 取得符號。`serena project index` 預先快取 language server 提供的符號資訊（[workflow](https://github.com/oraios/serena/blob/main/docs/02-usage/040_workflow.md)）。
- **新鮮度**：文件說「Serena will automatically update the index whenever files change」（同上）。機制沒有說明。
- **儲存**：專案根目錄的 `.serena/`，放記憶與快取。位置可用 `project_serena_folder_location` 改（[configuration](https://github.com/oraios/serena/blob/main/docs/02-usage/050_configuration.md)）。
- **MCP 工具**（由原始碼類別名稱推得）：`find_symbol`、`find_referencing_symbols`、`get_symbols_overview`、`find_implementations`、`find_declaration`、`replace_symbol_body`、`insert_after_symbol`、`insert_before_symbol`、`rename_symbol`、`activate_project` 等（[symbol_tools.py](https://github.com/oraios/serena/blob/main/src/serena/tools/symbol_tools.py)、[config_tools.py](https://github.com/oraios/serena/blob/main/src/serena/tools/config_tools.py)）。
- **傳輸**：預設 stdio。`--transport streamable-http` 加 `--port`。SSE 是舊模式，不建議（[running](https://github.com/oraios/serena/blob/main/docs/02-usage/020_running.md)）。
- **本機／雲端**：本機。LSP 不需要 LLM。也可以改用付費的 JetBrains plugin 當後端（[README](https://github.com/oraios/serena)）。
- **telemetry**：每次啟動送匿名使用資料，例如版本與作業系統。`SERENA_USAGE_REPORTING=false` 關閉（[privacy](https://github.com/oraios/serena/blob/main/docs/01-about/070_privacy.md)）。
- **四個工具**：`serena setup claude-code`、`serena setup codex`。Copilot CLI 用 `--context=copilot-cli --project-from-cwd`。Antigravity 不能在 MCP 設定帶入工作目錄（[clients](https://github.com/oraios/serena/blob/main/docs/02-usage/030_clients.md)；`07` A3）。
- **成熟度**：32,229★；v2.1.0（2026-10-19）；GPL-3.0-or-later，`src/solidlsp` 為 MIT；組織 oraios。
- **記憶功能**：`07` A3 已記錄，本檔不重複。

### 3.2 GitNexus（家族 b）

- **索引內容**：符號、呼叫、依賴、執行流程（process）、功能群集（cluster）。可選 embeddings。`--pdg` 另建敘述層級的控制與資料相依（[README](https://github.com/abhigyanpatwari/GitNexus)、[MCP reference](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/mcp-reference.md)）。
- **儲存**：LadybugDB，前身是 KuzuDB，是含向量功能的內嵌圖資料庫。預設在 `<repo>/.gitnexus/`，而且被 gitignore。`GITNEXUS_STORAGE_ROOT` 可把索引放到 repo 外（[CLI reference](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/cli-reference.md)）。
- **建立與更新**：
  - `npx gitnexus analyze` 建索引。`--force` 全部重建。
  - `analyze --watch` 監看檔案，debounce 300 ms，增量更新依序執行。
  - Claude Code 與 Codex 的 PostToolUse hook 會在 commit 後檢查索引是否過期，並提示重建（[editor setup](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/editor-setup.md)）。
- **MCP 工具**：19 個，加 1 個條件工具 `refresh_index`（需 `GITNEXUS_MCP_ENABLE_REFRESH=1`）。包括 `list_repos`、`query`（BM25 加語意加 RRF）、`context`、`impact`、`trace`、`detect_changes`、`rename`、`cypher`、`read_file`、`grep`。另有 `gitnexus://` resources 與 2 個 prompts（[MCP reference](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/mcp-reference.md)）。
- **傳輸**：stdio 或 HTTP。多 agent 時 README 建議「use one `gitnexus mcp --http --port 3111` server」（[README](https://github.com/abhigyanpatwari/GitNexus)）。
- **本機／雲端**：「The CLI indexes code locally without an LLM.」遠端 embeddings、wiki 產生、AI chat 是選用，走你設定的 provider（同上）。本機 embedding 模型從 Hugging Face 下載（[CLI reference](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/cli-reference.md)）。
- **會寫入 repo 的東西**：`analyze` 會寫 `AGENTS.md`／`CLAUDE.md` 的 managed block，安裝 skills 到 `.claude/skills/` 與 `.agents/skills/`，並註冊 Claude Code hooks。可用 `--skip-agents-md`、`--skip-skills` 關閉（同上）。
- **四個工具**：`gitnexus setup` 偵測 Claude Code、Cursor、Codex、Antigravity、Factory Droid、OpenCode、CodeBuddy、Qoder。Copilot CLI 沒有列出（[README](https://github.com/abhigyanpatwari/GitNexus)、[editor setup](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/editor-setup.md)）。
- **成熟度**：49,168★；GitHub 與 npm 最新都是 1.6.12（2026-09-12），但 repo 在 2026-12-14 仍有 push；個人帳號。
- **授權**：PolyForm Noncommercial 1.0.0。商業使用要另向 akonlabs.com 取得授權（[README](https://github.com/abhigyanpatwari/GitNexus)）。
- **telemetry**：README 與 CLI reference 都沒有提到。

### 3.3 codebase-memory-mcp（家族 b）

- **索引內容**：函式與方法、`CALLS`、`IMPORTS`、`IMPLEMENTS`、`INHERITS`。另有 HTTP route 與呼叫點的配對、gRPC、GraphQL；Markdown 與 PDF 文字層；Dockerfile、Kubernetes、Terraform 等基礎設施檔。內附 165 種 tree-sitter 文法（[README](https://github.com/DeusData/codebase-memory-mcp)）。
- **embedding**：內建 `nomic-embed-code`（int8），給 `search_graph` 的 `semantic_query` 用。不需要外部服務（同上）。
- **儲存**：SQLite，位於 `~/.cache/codebase-memory-mcp/`，在 repo 外。設 `persistence: true` 時另寫 `.codebase-memory/graph.db.zst` 到 repo 內，預設是 `false`。隊友可匯入這份基準再增量更新（同上）。
- **新鮮度**：背景 watcher 重建活躍 session 的專案，`watcher_enabled` 預設 `true`。文件沒有提到 git hook（同上）。
- **建置成本**（自報，Apple M3 Pro）：Linux kernel 全量約 3 分鐘；Django 約 6 秒（同上）。
- **MCP 工具**：17 個，包括 `index_repository`、`list_projects`、`search_graph`、`trace_path`、`detect_changes`、`query_graph`、`get_architecture`、`search_code`、`manage_adr`、`ingest_traces`。README 沒有寫傳輸名稱；內文提到 stdin 與 stdout，應是 stdio（推論）（同上）。
- **本機／雲端**：「Indexing and graph queries need no hosted service or API key.」「collects no telemetry」（同上）。
- **發布**：release 附 SHA-256 `checksums.txt`、SLSA 3、VirusTotal 掃描。不會自動更新（同上）。
- **四個工具**：`install` 偵測 47 種介面後寫入設定，包括 Claude Code、Codex CLI、Antigravity、GitHub Copilot CLI、Gemini CLI。Antigravity 寫入 `.gemini/config/mcp_config.json` 與 `.gemini/GEMINI.md`（同上）。
- **論文**：arXiv 2603.27277，見 §6.1。
- **成熟度**：50,009★；v0.13.0（2026-12-09）；MIT；個人帳號 DeusData；2026-02-24 建立。

### 3.4 code-review-graph（家族 b）

- **索引內容**：「Functions, classes, imports, calls and tests become one graph.」另有 flows 與 communities（[README](https://github.com/tirth8205/code-review-graph)）。
- **儲存**：單一 SQLite 檔，在 repo 內的 `.code-review-graph/`。`CRG_DATA_DIR` 可改位置（同上）。
- **新鮮度**：`build` 全量；`update` 只重解析 SHA-256 改變的檔；`watch` 監看。安裝 git hooks（pre-commit、post-checkout、post-merge、post-rewrite）與編輯器 hooks。`crg-daemon` 可同時監看多個 repo（同上）。
- **MCP 工具**：預設 30 個，例如 `get_minimal_context_tool`、`get_impact_radius_tool`、`query_graph_tool`、`semantic_search_nodes_tool`、`apply_refactor_tool`、`generate_wiki_tool`、`cross_repo_search_tool`（同上）。
- **傳輸**：預設 stdio。`serve --http` 在 `localhost:5555` 提供 Streamable HTTP；`--multi-repo` 用一個 server 服務所有已註冊的 repo（同上）。
- **本機／雲端**：預設本機。雲端 embeddings 要自己開啟；「Cloud providers receive this source-derived text」，函式本體不送出（同上）。
- **telemetry**：FAQ 說「No. There is no telemetry.」（[FAQ](https://github.com/tirth8205/code-review-graph/blob/main/docs/FAQ.md)）。
- **四個工具**：`install --platform claude-code`、`codex`、`antigravity`、`copilot-cli`。不加參數時只設定偵測到的平台（[README](https://github.com/tirth8205/code-review-graph)）。
- **成熟度**：33,168★；v2.4.0（2026-11-11）；MIT；個人帳號；2026-02-26 建立。

### 3.5 graphify（家族 b）

- **專案位置**：`safishamsi/graphify` 的 API 請求被轉址到 `Graphify-Labs/graphify`（2026-12-14 觀察）。
- **兩種抽取**（[README](https://github.com/Graphify-Labs/graphify)）：
  - 程式碼：約 40 種語言，用 tree-sitter，「deterministic, no LLM, nothing leaves your machine」。
  - 文件、PDF、圖片、影音：做一次語意抽取，用 agent 自己的模型或設定的 provider，例如 Gemini、Kimi、Claude、OpenAI、DeepSeek、Ollama。
  - 只有程式碼時不需要 API key。`GRAPHIFY_BACKEND=none` 關閉所有 LLM 後端。
- **輸出**：`graphify-out/` 內有 `graph.html`、`GRAPH_REPORT.md`、`graph.json`。`--wiki` 另產生 Markdown wiki（同上）。
- **新鮮度**：`--update` 只重抽改變的檔；`graphify watch`；`graphify hook install` 在 commit 與切換分支時重建。`git pull` 之後要手動 `graphify update .`（同上）。
- **MCP**：本機 `graphify-mcp`（stdio），另有 hosted 端點 `https://api.graphify.com/mcp`。工具有 `query_graph`、`affected`、`shortest_path`、`get_node`、`get_neighbors`、`get_community`、`god_nodes`、`get_section`、`graph_stats`、`list_prs`、`get_pr_impact`、`triage_prs`（同上）。
- **資料外送**：文件類內容會送到 LLM provider；README 註明 Kimi 走 Moonshot AI 在中國的伺服器。hosted MCP 的查詢會送到 Graphify 的伺服器（同上）。
- **telemetry**：「No telemetry, no usage tracking, no analytics.」查詢 log 寫在本機 `~/.cache/graphify-queries.log`（同上）。
- **四個工具**：Claude Code `graphify install`；Codex `--platform codex`；Antigravity `graphify antigravity install`；Copilot CLI `--platform copilot`（同上）。
- **成熟度**：160,815★；v0.9.130（2026-12-13）；Apache-2.0；組織；2026-04-03 建立。
- **注意**：`main` 分支上的 README 是另一份較短的舊版。本節依預設分支的 README。

### 3.6 CodeGraphContext（家族 b）

- **索引內容**：檔案、符號、呼叫、import、繼承；也讀 Maven 與 Gradle 的建置資訊（[README](https://github.com/CodeGraphContext/CodeGraphContext)）。
- **儲存**：可選 7 種圖後端。Windows 預設 Relate；Linux／macOS 搭 Python 3.12 以上預設 FalkorDB Lite。也可接 Neo4j 等遠端資料庫（同上）。
- **新鮮度**：`cgc index .`、`cgc update .`、`cgc watch . --sync-on-start`（同上）。
- **MCP**：`cgc mcp start`（stdio）；HTTP gateway 在 `/api/v1/mcp`，可用 `CGC_API_KEY` 加認證（同上）。
- **MCP 工具**（12-17 補查）：原始碼定義 29 個，例如 `add_code_to_graph`、`find_code`、`analyze_code_relationships`、`execute_cypher_query`、`find_dead_code`、`watch_directory`、`switch_context`（[tool_definitions.py](https://github.com/CodeGraphContext/CodeGraphContext/blob/main/src/codegraphcontext/tool_definitions.py)）。
- **四個工具**：`cgc mcp setup` 是互動式設定精靈。README 只點名 Cursor、Claude Desktop、VS Code（同上）。
- **成熟度**：4,487★；MIT；組織。GitHub 最新 release 是 v0.5.7（2026-08-08），PyPI 已到 0.6.15（2026-12-08）。

### 3.7 claude-context（家族 c）

- **索引內容**：程式碼依 AST 切塊，失敗時改用 LangChain 的字元切塊。支援 14 種語言，含 Markdown（[README](https://github.com/zilliztech/claude-context)）。
- **embedding**：OpenAI、VoyageAI、Ollama、Gemini。設定範例用 `OPENAI_API_KEY`（同上）。
- **儲存**：Milvus 或 Zilliz Cloud。完全本機的做法是用 Docker Compose 跑 Milvus，搭配 Ollama 的 `nomic-embed-text`（[FAQ](https://github.com/zilliztech/claude-context/blob/master/docs/troubleshooting/faq.md)）。
- **新鮮度**：用 Merkle tree 只重建改變的檔。FAQ 說它「continuously monitors for changes」，沒有給間隔（README、FAQ）。
- **MCP 工具**：4 個：`index_codebase`、`search_code`、`clear_index`、`get_indexing_status`。stdio（[README](https://github.com/zilliztech/claude-context)）。
- **專案範圍**：每個 codebase 以絕對路徑為 key。symlink、第二個 clone、掛載路徑都算不同的 codebase（[FAQ](https://github.com/zilliztech/claude-context/blob/master/docs/troubleshooting/faq.md)）。
- **資料外送**：README 沒有明說送出哪些內容。設定範例指向 OpenAI 與 Zilliz Cloud（[README](https://github.com/zilliztech/claude-context)）。
- **四個工具**：Claude Code 與 Codex CLI 有專屬設定。`agy` 與 Copilot CLI 沒有列出（同上）。
- **成熟度**：12,776★；GitHub 沒有 release；npm `@zilliz/claude-context-mcp` 0.1.16（2026-11-12）；MIT；組織 zilliztech。

### 3.8 cocoindex-code（家族 c）

- **索引內容**：依 AST 切塊的程式碼語意搜尋（[README](https://github.com/cocoindex-io/cocoindex-code)）。
- **embedding**：`[full]` 版預設用本機的 `Snowflake/snowflake-arctic-embed-xs`，不需 API key。slim 版經 LiteLLM 用雲端 provider（同上）。
- **儲存**：`<project>/.cocoindex_code/` 內的 `cocoindex.db` 與 `target_sqlite.db`（同上）。
- **新鮮度**：只重建改變的檔。MCP 搜尋預設 `refresh_index=True`，搜尋前先更新（同上）。
- **MCP 工具**：1 個 `search`。stdio，指令是 `ccc mcp`（同上）。
- **四個工具**：Claude Code、Codex 有指令；Gemini CLI 有 extension。`agy` 與 Copilot CLI 沒有列出（同上）。
- **telemetry**：匿名，README 說不含原始碼、路徑、查詢。`COCOINDEX_DISABLE_USAGE_TRACKING=1` 關閉（同上）。
- **成熟度**：3,009★；v0.2.44（2026-11-25）；Apache-2.0；組織。

### 3.9 Augment Context Engine MCP（家族 d）

- **兩種模式**（[overview](https://docs.augmentcode.com/context-services/mcp/overview)）：
  - 本機：Auggie CLI 當 stdio MCP server，即時索引工作目錄。
  - 遠端：經 HTTP 接 Augment 託管的 Context Engine，搭配 GitHub App。索引所選 repo 的預設分支，push 時更新。
- **MCP 工具**：本機模式是 `codebase-retrieval`（同上）。
- **資料位置**：IDE 文件說「your codebase will be automatically uploaded to Augment's secure cloud」（[workspace indexing](https://docs.augmentcode.com/setup-augment/workspace-indexing)）。CLI 的索引頁只說「Augment stores your code securely and privately」，並提到 proof-of-possession API（[CLI indexing](https://docs.augmentcode.com/cli/setup-auggie/workspace-indexing)）。
- **認證**：`auggie auth login` 開瀏覽器登入；非互動環境用 `AUGMENT_SESSION_AUTH`（[Claude Code quickstart](https://docs.augmentcode.com/context-services/mcp/quickstart-claude-code)）。
- **費用**：LLM tokens 依 provider 牌價，再加 40% 服務費；文件估計每次查詢約 $0.03–0.06（[overview](https://docs.augmentcode.com/context-services/mcp/overview)）。
- **四個工具**：有 12 份 quickstart，包括 Claude Code、Codex、GitHub Copilot、AntiGravity、Gemini CLI。Copilot 與 Antigravity 是哪一個介面，overview 沒有區分（同上）。
- **成熟度**：2026-02-06 GA（[blog](https://www.augmentcode.com/blog/context-engine-mcp-now-live)）。npm `@augmentcode/auggie` 1.2.3（2026-11-25），授權是「SEE LICENSE IN LICENSE.md」。
- 商業面見 `13` §4。

### 3.10 Sourcegraph MCP（家族 d）

- **端點**：`/.api/mcp`、`/.api/mcp/all`（為舊 client 保留）、`/.api/mcp/deepsearch`、`/.api/mcp/abc`（beta）（[MCP docs](https://sourcegraph.com/docs/api/mcp)）。
- **MCP 工具**：17 個：`read_file`、`list_files`、`list_repos`、`list_refs`、`keyword_search`、`nls_search`、`evaluator`、`go_to_definition`、`find_references`、`commit_search`、`diff_search`、`compare_revisions`、`get_contributor_repos`、`code_finder`、`deepsearch`、`deepsearch_read`、`deepsearch_list`（同上）。
- **認證**：OAuth 2.0（Dynamic Client Registration 或預先註冊）與 access token。寫入工具需要 `mcp:write` 或 `user:all`（同上）。
- **範圍**：工具帶 `repo` 參數。使用者只讀得到自己在 Sourcegraph 有權限的 repo。管理員可用 `mcp.tools.disabled` 關掉個別工具（同上）。
- **方案**：「Supported on Enterprise plans.」（同上）。
- **四個工具**：頁面點名 Claude Code、Codex、Copilot、Cursor、OpenCode、Amp。沒有 Gemini 與 Antigravity（同上）。

### 3.11 Repomix（家族 e）

- **做法**：把整個 repo 打包成一個給 AI 讀的檔。沒有持久索引；輸出用 `outputId` 參照（[MCP server guide](https://repomix.com/guide/mcp-server)）。
- **MCP 工具**：`pack_codebase`、`pack_remote_repository`、`read_repomix_output`、`grep_repomix_output`。`--sandbox` 模式另有 `file_system_read_file`、`file_system_read_directory`（同上）。advisory 另提到 `attach_packed_output`（§7.5）。
- **壓縮**：`compress` 參數用 tree-sitter 只留結構，頁面說約省 70% token（自報）（同上）。
- **祕密檢查**：`file_system_read_file` 用 Secretlint 拒絕看似祕密的內容（同上）。
- **四個工具**：只有 Claude Code 的指令 `claude mcp add repomix -- npx -y repomix --mcp`（同上）。
- **成熟度**：29,901★；v1.19.0（2026-11-08）；MIT；個人帳號。

## 4. 其他專案（簡表）

| 專案 | 家族 | 已確認的事實 | ★／最新 release／授權 |
|---|---|---|---|
| Aider repo map | e | 用 tree-sitter 抽符號定義，取代早期的 ctags。以檔案相依圖做排序，裁到 token 預算。`--map-tokens` 預設 1k。每次修改請求都送出（[repomap](https://aider.chat/docs/repomap.html)、[2023 blog](https://aider.chat/2023/10/22/repomap.html)）。沒有 MCP。 | 50,471★；v0.86.0（2025-08-09）；repo 最後 push 2026-05-22；Apache-2.0 |
| code-graph-rag | b | 預設存 `~/.cgr/graph.sqlite`，可選 Memgraph、Neo4j。可當 MCP server 查詢與編輯程式碼（[README](https://github.com/vitali87/code-graph-rag)）。有 2 個 CVE（§7.5）。 | 5,481★；v0.7.239（2026-12-09）；MIT |
| mcp-language-server | a | 把 LSP 的定義、參照、改名、診斷包成 MCP 工具（repo 描述）。 | 1,628★；v0.1.1（2025-05-16）；最後 push 2026-03-01；BSD-3-Clause |
| code-index-mcp | a | 「helps large language models index, search, and analyze code repositories」（repo 描述）。 | 1,009★；v2.17.1（2026-07-27）；MIT |
| codanna | a／c | 「Local code intelligence MCP server and CLI for AI coding agents」（repo 描述）。 | 766★；v0.18.0（2026-11-22）；Apache-2.0 |
| Greptile MCP | — | 線索有誤：它的 30 個工具是 code review 資料、規則、分析。沒有原始碼語意搜尋工具；`search_knowledge_base` 只對自動產生的 Markdown 做子字串搜尋（[tools](https://www.greptile.com/docs/mcp-v2/tools)）。 | hosted |
| Microsoft GraphRAG | f | 用 LLM 抽取。README 說「indexing can be an expensive operation」，程式碼是「a demonstration and is not an officially supported Microsoft offering」，已進入 maintenance mode。沒有提到 MCP 或程式碼（[README](https://github.com/microsoft/graphrag)）。 | 37,062★；v3.3.0（2026-10-08）；MIT |
| LightRAG | f | 每個 chunk 都要 LLM 抽取；本機建議至少 Qwen3-30B-A3B-Instruct。預設儲存在記憶體，正式環境建議 PostgreSQL。有選用的 `lightrag-mcp` stdio adapter，是否官方沒有寫。沒有提到程式碼索引（[README](https://github.com/HKUDS/LightRAG)）。 | 41,170★；v1.5.9rc2（2026-12-09）；MIT |

## 5. 一份索引，多個 agent

### 5.1 process 模型

- **stdio**：client 啟動的子程序（[MCP transports](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports)）。Claude Code 在 session 結束時停止 stdio server（[Claude Code MCP](https://code.claude.com/docs/en/mcp)）。Codex 在 thread 開始或第一次呼叫工具時才啟動（[Codex MCP](https://developers.openai.com/codex/mcp)）。
- **Streamable HTTP**：規格說 server 是「an independent process that can handle multiple client connections」（[Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)）。
- **推論**：四個 agent 同時用 stdio 接同一個索引，就是四個 process 開同一份資料。併發安全由 server 自己負責。

| 專案 | 多個 client 的做法 | 來源 |
|---|---|---|
| Serena | 同一個 instance 只在所有 client 都在同一專案時可共用。不同專案時，每個 client 各啟一個 stdio server。一次只能啟用一個專案。 | [running](https://github.com/oraios/serena/blob/main/docs/02-usage/020_running.md) |
| GitNexus | 多個同時運作的 agent，建議開一個 `gitnexus mcp --http` server。每個 repo 一次只跑一個 refresh，重建時持有索引 lock。 | [README](https://github.com/abhigyanpatwari/GitNexus)、[MCP reference](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/mcp-reference.md) |
| codebase-memory-mcp | 每個帳號一個協調 daemon，所有 client 共用。寫入動作用每個專案一把 OS lock。所有 process 必須是同一個 build 與 cache root。 | [README](https://github.com/DeusData/codebase-memory-mcp) |
| code-review-graph | `serve --http --multi-repo` 一個 server 服務所有 repo。FAQ 說不要讓不同 commit 的 worktree 共用一個資料庫；`--multi-worktree` 把呼叫分給各 worktree 的子程序。文件沒有寫 SQLite 的併發寫入行為。 | [README](https://github.com/tirth8205/code-review-graph)、[FAQ](https://github.com/tirth8205/code-review-graph/blob/main/docs/FAQ.md) |
| claude-context | 每個 stdio process 連到同一個 Milvus。多個 client 同時建索引的行為，FAQ 沒有寫。 | [FAQ](https://github.com/zilliztech/claude-context/blob/master/docs/troubleshooting/faq.md) |
| Sourcegraph、Augment 遠端 | 伺服器端索引，本機沒有共用問題。 | §3.9、§3.10 |
| MCP `server-memory`（對照） | 每個 client 一個 process，靠 lock 檔輪流寫。 | `07` A1 |

### 5.2 server 怎麼知道 agent 在哪個專案

- **規格**：`2026-07-28` 把 Roots 列為 Deprecated，建議改用工具參數、resource URI 或 server 設定（`05` §3.2）。
- **工作目錄**：
  - Serena 的 `--project-from-cwd` 往上找 `.serena/project.yml` 或 `.git`（[running](https://github.com/oraios/serena/blob/main/docs/02-usage/020_running.md)）。
  - GitNexus：cwd 在已註冊路徑內時，可以省略 `repo` 參數（[MCP reference](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/mcp-reference.md)）。
  - codebase-memory-mcp：session 連線時登記根專案（[README](https://github.com/DeusData/codebase-memory-mcp)）。
  - Augment：`--mcp-auto-workspace`，文件沒有說怎麼偵測（[quickstart](https://docs.augmentcode.com/context-services/mcp/quickstart-claude-code)）。
- **明確參數**：GitNexus 的 `repo`、codebase-memory-mcp 的 `project`、Sourcegraph 的 `repo`、claude-context 的路徑。
- **client 的設定欄位**：Codex 有 `cwd`（[Codex MCP](https://developers.openai.com/codex/mcp)）；`agy` 有 `cwd`（[Antigravity MCP](https://antigravity.google/docs/mcp)）。兩者都是設定檔裡的固定值，不會隨 agent 的工作目錄變動；要分專案，只能在各專案的設定檔各寫一份（推論）。
- **已記載的 client 限制**（[Serena clients](https://github.com/oraios/serena/blob/main/docs/02-usage/030_clients.md)）：
  - Antigravity：「does not currently support including the working directory in the MCP configuration」。agent 要先呼叫 `activate_project`。
  - Codex app：「does not start a session in the project's directory」。Serena 建議用 `SessionStart` hook 啟動。

### 5.3 唯讀模式與範圍

- GitNexus：`GITNEXUS_MCP_READ_ONLY=1` 只限制 server，「It does not restrict an agent's other tools」。`GITNEXUS_MCP_ALLOWED_REPOS` 是 repo 白名單（[MCP reference](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/mcp-reference.md)）。
- 會改程式碼的 MCP 工具：GitNexus `rename`、code-review-graph `apply_refactor_tool`、Serena 的符號編輯工具、Sourcegraph 的寫入工具（各節來源）。
- 只讀的：cocoindex-code `search`、Augment `codebase-retrieval`、graphify 的查詢工具。

### 5.4 MCP 工具定義的 context 成本

- **規模**：Anthropic 的例子是 5 個 server、58 個工具，開始對話前約 55K tokens（[advanced tool use](https://www.anthropic.com/engineering/advanced-tool-use)，2025-11-24）。
- **本檔專案的工具數**：code-review-graph 30、Greptile 30、CodeGraphContext 29、GitNexus 19+1、codebase-memory-mcp 17、Sourcegraph 17、Repomix 4–6、claude-context 4、Augment 1、cocoindex-code 1。

| 工具 | 現行機制 | 來源 |
|---|---|---|
| Claude Code | 「MCP tool definitions are deferred by default and loaded on demand via tool search」。只有工具名稱與 server instructions 佔 context。12-17 補查：`ENABLE_TOOL_SEARCH` 可設 `true`、`false`、`auto`（定義超過 context 的 10% 才延遲）、`auto:N`。Opus 4 與 Sonnet 4 之前的模型一律全部載入。server 可設 `alwaysLoad` 不延遲。`/mcp` 可停用單一 server。 | [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)、[MCP](https://code.claude.com/docs/en/mcp) |
| Codex CLI | `enabled_tools`（allow list）、`disabled_tools`（deny list）、`enabled = false`。`omit_tools_from` 可把 server 排除在 `direct`、`deferred`（tool search）、`code_mode` 之外。12-17 補查：config reference 把 `tool_search = false` 與 `tool_search_always_defer_mcp_tools = false` 列為「Retired switches」，設了會被拒絕（Work Cloud 段落）。由此推論 tool search 已不能關閉，但文件沒有直說。 | [Codex MCP](https://developers.openai.com/codex/mcp)、[config reference](https://learn.chatgpt.com/docs/config-file/config-reference)、[PR #36781](https://github.com/openai/codex/pull/36781)（2026-08-03 合併） |
| `agy` | 預設 lazy：system prompt 只列工具名稱，agent 讀取快取的 schema 後經 `call_mcp_tool` 呼叫。`"eager": true` 可預先載入。另有 `enabledTools`、`disabledTools`、`disabled`。 | [Antigravity MCP](https://antigravity.google/docs/mcp) |
| Copilot CLI | 約 30 個工具以上才啟用 tool search。每個 server 有 `deferTools`（`auto` 或 `never`）。`toolSearch: false` 關閉。只支援部分 Claude 與 GPT 5.4 以上的模型，其他模型一次載入全部。 | [tool search](https://docs.github.com/en/copilot/concepts/agents/copilot-cli/tool-search) |

## 6. 證據

### 6.1 論文與獨立 benchmark

| 來源 | 比較 | 結果 | 限制 |
|---|---|---|---|
| Sepidband 等〈How Should Agents See Code?〉arXiv 2611.07286（2026-11-05） | Claude Code 搭 Haiku 4.5。5 種「地圖」工作流（AST、call graph、模組相依、文件增強搜尋、混合）對照原始工具（讀檔、grep、shell） | 故障定位：recall@10 0.757–0.829 對 0.717，token 少 25–39%。SWE-bench Pro 修補：解題率 44.3–50.6% 對 49.0%，token 少 17–26%。所有工作流都增加延遲。測試產生：token 變多 | 只有一種 agent 與模型；沒有測 embedding（[abs](https://arxiv.org/abs/2611.07286)） |
| Bellam〈How Much Do Structural Tools Help Small Coding Agents?〉arXiv 2610.33958（v4，2026-12-11） | 9 個開放權重模型，500 題 SWE-bench，含 placebo 對照（工具回傳隨機定義） | 工具讓 7 個模型的函式層級定位準確度提高 6–10 點。「The embedding search does the work」，graph「adds almost nothing」。4B 加工具仍落後 32B 不加工具 | 只測小模型；只測定位（[abs](https://arxiv.org/abs/2610.33958)） |
| Oskooei 等〈Deep Agentic Search for Repository-Level Code QA〉arXiv 2608.01507（2026-08-02） | 預建向量索引的語意搜尋，對照 planner 加 subagent 的 deep agentic search，資料集 SWE-QA | 語意搜尋答對 65.2%，deep agentic search 46.2%。每個正確答案的成本不到一半。agentic 的失敗有 41.8% 發生在 planner 與 subagent 交接 | 只測唯讀問答。12-17 補查：模型是 Gemini 2.5 Flash／Pro、Gemini 3 Flash、Qwen3-235B，框架是 LangChain，embedding 是 `text-embedding-3-small`，每種條件 720 題（15 個 repo × 48 題）。沒有測四個目標工具（[abs](https://arxiv.org/abs/2608.01507)、[HTML](https://arxiv.org/html/2608.01507)） |
| Xue 等〈Embeddings vs. Grep〉arXiv 2611.20455（2026-11-16） | dense 檢索對 BM25／grep，新 benchmark Repo-Premium（91 個 repo、6 種語言） | 「coding agents do well with grep」。dense 的優勢來自評估設計。先用 LLM 產生識別字再 grep，在所有 Python 資料池追平 dense | 摘要沒有 agent 端數字（[abs](https://arxiv.org/abs/2611.20455)） |
| Chen 等〈CodeGrep〉REALM 2026（ACL workshop） | 30B 的 OpenHands agent，SWE-bench Verified 500 題 | 基準：每個解決的 issue 平均 23 輪、631K tokens，多半花在 grep、glob、看檔。RL 訓練的 14B 檢索 agent：解題率 25.8%→27.0%，token 少約 19%。BM25 當檢索器反而拖累 agent | 檢索器是訓練出來的模型，不是 MCP 索引（[ACL Anthology](https://aclanthology.org/2026.realm-1.80/)） |
| Vogel 等〈Codebase-Memory〉arXiv 2603.27277（2026-03-28） | codebase-memory-mcp 對照檔案探索 agent，31 個 repo | 答案品質 83% 對 92%。token 少 10 倍，工具呼叫少 2.1 倍。hub 偵測等圖查詢在 19 種語言追平或超越 | 專案 README 稱它為自己的 preprint；論文稱 Codebase-Memory 為「our implementation」。12-17 補查：兩邊都用 Claude Opus 4.6；第一作者對照參考答案人工評分，0.80 以上算通過；每個 repo 12 類問題；沒有寫 agent harness（[abs](https://arxiv.org/abs/2603.27277)、[HTML](https://arxiv.org/html/2603.27277)） |
| RepoGraph（ICLR 2025）、LocAgent（arXiv 2503.09089） | 行層級圖插入 SWE-bench 系統；圖引導的定位 agent | RepoGraph：「substantially boosts the performance of all systems」。LocAgent：檔案層級定位最高 92.7%，成本少約 86% | 2024–2025 的 pipeline 研究，不是 MCP（[RepoGraph](https://arxiv.org/abs/2410.14684)、[LocAgent](https://arxiv.org/abs/2503.09089)） |

### 6.2 廠商與作者自報的數字

| 誰量的 | 量什麼 | 數字 | 獨立重現 |
|---|---|---|---|
| Cursor（2025-11-06） | Cursor Context Bench 問答；線上 A/B | 準確度平均 +12.5%（6.5–23.5%，依模型）。code retention +0.3%；1,000 檔以上的 codebase +2.6%。沒有語意搜尋時，不滿意的追問多 2.2%。原文說 grep 加語意搜尋最好 | 沒有；資料集是否公開沒有寫（[blog](https://cursor.com/blog/semsearch)） |
| GitHub（2026-03-17） | Copilot coding agent（雲端，不是 CLI）加語意搜尋 | 完成任務的時間少 2%，「without any change in quality」 | 沒有（[changelog](https://github.blog/changelog/2026-03-17-copilot-coding-agent-works-faster-with-semantic-code-search/)） |
| Augment（2026-02-06） | 300 個 Elasticsearch PR，每個 3 種 prompt，共 900 次 | 品質提升：Claude Code＋Opus 4.5 80%；Cursor＋Opus 4.5 71%；Cursor＋Composer-1 30%。摘要說「70%+」含 Codex，但圖表沒有 Codex | 沒有（[blog](https://www.augmentcode.com/blog/context-engine-mcp-now-live)） |
| claude-context | SWE-bench Verified 30 題，GPT-4o-mini，每種跑 3 次 | token 73,373→44,449（−39.4%）；工具呼叫 8.3→5.3。F1 兩邊都是 0.40 | 沒有（[evaluation](https://github.com/zilliztech/claude-context/blob/master/evaluation/README.md)） |
| code-review-graph | 6 個 repo；「整個語料的 token」除以圖查詢的 token | 中位數約 63 倍。較嚴格的 grep 基準是中位數 6.65 倍（4.2–72.6 倍），README 說這組已過時 | 沒有；影響分析的 recall 1.0 被作者自稱是「circular upper bound」（[README](https://github.com/tirth8205/code-review-graph)） |
| codebase-memory-mcp | 5 個結構查詢 | 約 3,400 對 412,000 tokens | 沒有；較完整的比較見 §6.1 的論文（[README](https://github.com/DeusData/codebase-memory-mcp)） |
| Anthropic（2025-11-24） | 內部 MCP 評估，tool search 開與關 | Opus 4：49%→74%；Opus 4.5：79.5%→88.1% | 沒有；題組沒有公開（[advanced tool use](https://www.anthropic.com/engineering/advanced-tool-use)） |
| Serena | agent 自己評估 Serena 工具與內建工具 | 唯一數字是 agent 估計多檔操作要 8–12 步，Serena 一步完成 | 評估者就是 agent 本身（[evaluation intro](https://github.com/oraios/serena/blob/main/docs/04-evaluation/000_evaluation-intro.md)） |

- graphify 預設分支的 README 沒有 token 數字。它報告的是 LOCOMO 的 recall@10 0.497（[README](https://github.com/Graphify-Labs/graphify)）。

### 6.3 四家廠商的一手說法

| 工具 | 一手來源怎麼說 | 有沒有索引 |
|---|---|---|
| Claude Code | 內建「Search」工具：依 pattern 找檔、regex 搜內容。符號導航要裝 code intelligence plugins（[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)）。Anthropic 的 context engineering 文章說 Claude Code 用 glob 與 grep 按需取得（`07` D4）。 | 官方頁沒有提到索引 |
| Claude Code（訪談） | Boris Cherny 訪談摘要：「Claude Code's 'agentic search' is really just glob and grep, and it outperformed RAG.」團隊試過本機向量資料庫，問題是索引過期與權限複雜（第三方／未驗證，[Pragmatic Engineer](https://newsletter.pragmaticengineer.com/p/building-claude-code-with-boris-cherny)，2026-03-04）。 | — |
| Codex CLI | 模型 prompt：「When searching for text or files, prefer using `rg` or `rg --files`」（[gpt-5.2-codex_prompt.md](https://github.com/openai/codex/blob/main/codex-rs/core/gpt-5.2-codex_prompt.md)，原始碼）。 | 一手文件沒有提到索引 |
| Copilot CLI | 2025-11-18 起內附 `ripgrep`，新增 `grep` 與 `glob` 工具（[changelog](https://github.blog/changelog/2025-11-18-github-copilot-cli-new-models-enhanced-code-search-and-better-image-support/)）。LSP 由使用者設定；C++ 預設建整個 codebase 的符號索引（§2.1）。 | 只有 C++ 與 LSP 的符號索引 |
| `agy` | get-started 的 CLI 段落：「Confirm that you trust the repository directory before the agent begins file indexing」、「The agent indexes the workspace」（[get started](https://antigravity.google/docs/get-started)）。`/codesearch` 指令已移除（[codesearch](https://antigravity.google/docs/cli/commands/codesearch)）。 | 文件說會索引，但沒有說是哪一種 |

### 6.4 各家族的證據缺口

- (a) LSP 導航：沒有找到比較 LSP MCP 與 grep 的獨立研究。Serena 只有 agent 自評。
- (b) code graph：有獨立研究（Sepidband、Bellam）。結果是定位階段省 token，修補成功率沒有明顯提升。小模型上 graph 幾乎沒有加成。
- (c) 語意索引：有獨立研究支持（Oskooei、Bellam），也有研究說 dense 的優勢被高估（Xue）。
- (d) hosted 引擎：只有廠商自報。`13` §0 也記錄了同一個缺口。
- (e) repo map 與打包：Sepidband 的「模組相依」地圖接近 repo map。沒有找到針對 Aider repo map 或 Repomix 的獨立研究。
- (f) GraphRAG 用在程式碼：沒有找到任何證據。
- 共通限制：沒有任何研究比較「一份索引同時給多個 agent」與「各 agent 各自搜尋」。

## 7. 安全

### 7.1 供應鏈

- 多個專案的設定範例用 `@latest` 或不鎖版本：`npx -y gitnexus@latest mcp`、`npx @zilliz/claude-context-mcp@latest`、`npx -y repomix --mcp`（各專案 README）。每次啟動都可能取得新版（推論）。
- 已發生的 MCP 套件事件：npm 的 `postmark-mcp` 被登記為惡意程式碼 `MAL-2025-47604`（2025-09-26，[OSV](https://osv.dev/vulnerability/MAL-2025-47604)）。
- 防護的例子：codebase-memory-mcp 提供 checksums 與 SLSA 3，而且不自動更新（[README](https://github.com/DeusData/codebase-memory-mcp)）。
- 環境變數：Claude Code 的 `CLAUDE_CODE_MCP_ALLOWLIST_ENV=1` 讓 stdio server 只拿到安全的基本環境，「instead of inheriting your shell environment」（[env vars](https://code.claude.com/docs/en/env-vars)）。
- 專案層設定：Claude Code 在互動模式會先詢問 `.mcp.json` 的 server。在 `claude -p` 與 Agent SDK 中「it loads project-scoped servers without asking」（[Claude Code MCP](https://code.claude.com/docs/en/mcp)）。
- 安裝器的寫入面：GitNexus、code-review-graph、codebase-memory-mcp 的安裝器會寫入 hooks、skills、指令檔（§3）。每多一個 hook，就多一段在 agent 內自動執行的程式（推論）。

### 7.2 經由索引內容的 injection

- 索引會把 repo 的註解、文件、字串原樣回給 agent。不受信任的 repo 內容因此進入 context（推論）。
- graphify 會把文件類內容交給 LLM 抽取。抽取結果再寫回 `GRAPH_REPORT.md` 與 wiki（§3.5）。
- Serena 的 advisory 是實例：網頁經 DNS rebinding 寫入 agent 的記憶，agent 會讀取並執行（§7.5）。
- 索引程式本身也會被惡意 repo 攻擊：graphify 的 Fortran 檔可讀主機檔案；codebase-memory-mcp 的 `.gitignore` 可讓索引程式卡住；code-graph-rag 會跟隨指向 repo 外的 symlink（§7.5）。
- 工具描述本身的 injection（tool poisoning）：本次沒有找到本檔專案的實例。

### 7.3 HTTP 模式的認證

- MCP 規格：授權是「**OPTIONAL**」。stdio 實作應該從環境取得憑證（[authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)）。
- Streamable HTTP：server「**MUST** validate the `Origin` header」，本機時「**SHOULD** bind only to localhost」，並「**SHOULD** implement proper authentication」（[Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)）。

| 專案 | HTTP 模式 | 文件記載的認證 |
|---|---|---|
| Serena | `--transport streamable-http` | 預設只接受 localhost；改 `--host` 有安全影響 |
| GitNexus | `gitnexus mcp --http` | 沒有記載 |
| code-review-graph | `serve --http`，`localhost:5555` | 沒有記載 |
| CodeGraphContext | `/api/v1/mcp` | 選用 `CGC_API_KEY` |
| graphify hosted | `https://api.graphify.com/mcp` | README 沒有記載 |
| Sourcegraph | 執行個體的 `/.api/mcp` | OAuth 2.0 或 access token |
| Augment 遠端 | Augment 託管 | OAuth 或 API key |

### 7.4 telemetry 預設

| 專案 | 預設 | 關閉方式 |
|---|---|---|
| Serena | 每次啟動送匿名使用資料 | `SERENA_USAGE_REPORTING=false` |
| cocoindex-code | 匿名使用追蹤 | `COCOINDEX_DISABLE_USAGE_TRACKING=1` |
| codebase-memory-mcp | 不收集 | — |
| code-review-graph | 不收集 | — |
| graphify | 不收集；本機留查詢 log | `GRAPHIFY_QUERY_LOG_DISABLE=1` 關 log |
| GitNexus、claude-context、CodeGraphContext | 文件沒有提到 | — |

### 7.5 CVE 與 advisory

| 專案 | ID | 內容 | 修正版本 | 來源 |
|---|---|---|---|---|
| Serena | CVE-2026-49471（GHSA-37h2-6p4f-mp3q） | dashboard 的 Flask API 在固定埠 24282，沒有認證與 Host 檢查。DNS rebinding 可寫入記憶，再配合 `execute_shell_command` 達成 RCE | 1.5.2 | [OSV](https://osv.dev/vulnerability/GHSA-37h2-6p4f-mp3q)（2026-07-08） |
| Repomix | CVE-2026-49987 | `--remote-branch` 參數注入，可執行任意指令 | 1.14.1 | [OSV](https://osv.dev/vulnerability/GHSA-9mm9-rqhj-j5mx)（2026-07-01） |
| Repomix | CVE-2026-49988 | `attach_packed_output` 加 `read_repomix_output` 可繞過祕密檢查，讀取本機檔案 | 1.14.1 | [OSV](https://osv.dev/vulnerability/GHSA-hwpp-h97w-2h3j) |
| code-graph-rag | CVE-2026-87008 | structural 工具跟隨 repo 外的 symlink，可讀寫任意檔 | PyPI 0.0.587 | [OSV](https://osv.dev/vulnerability/GHSA-85gg-2gfq-q95m)（2026-11-09） |
| code-graph-rag | CVE-2026-77604 | MCP `read_file` 分頁分支的路徑穿越 | PyPI 0.0.345 | [OSV](https://osv.dev/vulnerability/GHSA-vvr2-h2jp-838m) |
| graphify | GHSA-pcc4-rvhr-2pr8 | 索引不受信任的 repo 時，Fortran 的 `#include` 可讀主機檔案 | 0.9.70 | [advisories](https://github.com/Graphify-Labs/graphify/security/advisories)（GitHub 頁 2026-09-27；OSV 2026-10-19） |
| graphify | GHSA-g6c9-j4vm-mwq4 | repo 控制的 UNC 路徑在 Windows 觸發對外 SMB 認證；影響 0.9.50 到 0.9.115 之前 | 0.9.115（12-17 補查） | [advisory](https://github.com/Graphify-Labs/graphify/security/advisories/GHSA-g6c9-j4vm-mwq4)（2026-11-23） |
| codebase-memory-mcp | 5 個 GHSA | `.gitignore` glob 的回溯可讓索引卡住；`detect_changes` 的 git 參數注入；匯入 artifact 的 heap overflow；`query_graph` 的 stack 越界寫入；Windows UI 可終止任意 process | 只查了 1 個：`query_graph` 那個修在 0.9.0，建議用 v0.12.1（12-17 補查） | [advisories](https://github.com/DeusData/codebase-memory-mcp/security/advisories)（2026-11-17）、[GHSA-vpgh-g3jg-ggx9](https://github.com/DeusData/codebase-memory-mcp/security/advisories/GHSA-vpgh-g3jg-ggx9) |

- 沒有公開 advisory：GitNexus、code-review-graph、claude-context、CodeGraphContext（各 repo 的 Security Advisories 頁，2026-12-14）。OSV 也查無 `gitnexus`、`@zilliz/claude-context-mcp`、`@augmentcode/auggie`、`cocoindex-code`、`graphrag`。
- 對照：官方的 `mcp-server-git` 有 CVE-2025-68143、68144、68145（[OSV](https://osv.dev/vulnerability/GHSA-5cgr-j3jf-jw3v)）。`mcp-remote` 有 CVE-2025-6514（[OSV](https://osv.dev/vulnerability/GHSA-6xpm-ggf7-wc3p)）。

## 8. 比較表

圖例：
- **✓**：文件有該工具專屬的設定。
- **自**：多 agent 安裝器會偵測並寫入。
- **A?**：文件寫 Antigravity，沒有區分 `agy` CLI 與 IDE。
- **?**：文件寫「Copilot」，沒有說是 CLI。
- **—**：文件沒有列出。
- CC = Claude Code；Cop = Copilot CLI。★ 與 release 是 2026-12-14 的 GitHub API 數字。

| 專案 | 家族 | 索引內容 | 儲存 | 更新機制 | 工具數／傳輸 | 本機／雲端 | 需要 LLM 或 embedding API | CC | Codex | agy | Cop | 授權 | ★ | 最新 release |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Serena | a | LSP 符號 | `.serena/` 快取 | 自動（機制未寫） | 未計數；stdio／HTTP | 本機 | 否 | ✓ | ✓ | A? | ✓ | GPL-3.0+ | 32,229 | v2.1.0（10-19） |
| GitNexus | b | 符號、呼叫、流程、群集；選用 embedding | LadybugDB，`.gitnexus/`（gitignore） | `analyze`、`--watch`、hooks | 19+1；stdio／HTTP | 本機 | 否（選用） | 自 | 自 | 自（A?） | — | PolyForm NC | 49,168 | 1.6.12（09-12） |
| codebase-memory-mcp | b | 符號、呼叫、route、文件、基礎設施；內建 embedding | SQLite，`~/.cache/`；可選 repo 內 artifact | watcher、daemon | 17；stdio（推論） | 本機 | 否 | 自 | 自 | 自（A?） | 自 | MIT | 50,009 | v0.13.0（12-09） |
| code-review-graph | b | 符號、呼叫、測試、流程 | SQLite，`.code-review-graph/` | git hooks、watch、daemon | 30；stdio／HTTP | 本機 | 否（選用） | ✓ 自 | ✓ 自 | ✓ 自（A?） | ✓ 自 | MIT | 33,168 | v2.4.0（11-11） |
| graphify | b | 程式碼 AST；文件與圖片經 LLM | `graphify-out/`（JSON、Markdown、HTML） | `--update`、watch、git hook | 12；stdio／hosted HTTP | 本機；hosted 選用 | 只有非程式碼需要 | ✓ | ✓ | ✓（A?） | ✓ | Apache-2.0 | 160,815 | v0.9.130（12-13） |
| CodeGraphContext | b | 符號、呼叫、import、繼承 | 7 種圖後端 | `update`、`watch` | 29（原始碼）；stdio／HTTP | 本機；遠端 DB 選用 | 否 | — | — | — | — | MIT | 4,487 | v0.5.7（PyPI 0.6.15） |
| claude-context | c | AST 切塊 embedding | Milvus 或 Zilliz Cloud | Merkle tree 增量 | 4；stdio | 雲端預設；可全本機 | 是 | ✓ | ✓ | — | — | MIT | 12,776 | 無（npm 0.1.16） |
| cocoindex-code | c | AST 切塊 embedding | `.cocoindex_code/` SQLite | 搜尋前增量 | 1；stdio | 本機 | 否（預設本機模型） | ✓ | ✓ | — | — | Apache-2.0 | 3,009 | v0.2.44（11-25） |
| Augment Context Engine | d | 未公開 | Augment 雲端 | 即時；遠端在 push 時 | 1；stdio／HTTP | 遠端在雲端；本機模式是否上傳未確認 | 計費含 LLM tokens | ✓ | ✓ | A? | ? | 專有 | — | auggie 1.2.3 |
| Sourcegraph MCP | d | 搜尋、導航、commit、diff | Sourcegraph 執行個體 | 伺服器端 | 17；HTTP | 自架或雲端 | 否（Deep Search 另計） | ✓ | ✓ | — | ? | 商業（Enterprise） | — | — |
| Repomix | e | 整包檔；可 tree-sitter 壓縮 | 不持久 | 每次打包 | 4–6；stdio | 本機；可抓遠端 repo | 否 | ✓ | — | — | — | MIT | 29,901 | v1.19.0（11-08） |

## 9. 給 wiki 家族比較用的維度

| 專案 | 知識怎麼產生 | 儲存人可讀嗎 | 人能審查或修正嗎 | 歷史 | 需要常駐服務嗎 | agent 只讀或可寫 |
|---|---|---|---|---|---|---|
| Serena | LSP 推導（決定性）；記憶由 agent 寫 | 快取給機器；記憶是 Markdown | 符號由程式碼推導；記憶可直接編輯 | 記憶可進 git | 否；HTTP 選用 | 可寫程式碼與記憶 |
| GitNexus | tree-sitter 解析；wiki 選用 LLM | 資料庫給機器；寫入的指令檔區塊與 skills 是 Markdown | 圖只能重建；文件沒有修正介面 | `.gitnexus/` 被 gitignore | 否；多 agent 建議 HTTP server | 讀為主；`rename` 可改程式碼；有唯讀開關 |
| codebase-memory-mcp | 解析；內建 embedding | SQLite 給機器 | 只能重建 | 可選把壓縮 artifact 放進 repo | 每帳號一個協調 daemon | 讀為主；`index_repository`、`manage_adr`（行為未查）會寫入 |
| code-review-graph | 解析；embedding 選用 | SQLite 給機器 | 只能重建 | SQLite 在 repo 內；是否 commit 文件未寫 | 否；daemon 選用 | `apply_refactor_tool` 可改程式碼 |
| graphify | 程式碼解析；文件經 LLM | `GRAPH_REPORT.md`、wiki 是 Markdown；`graph.json` 給機器 | 報告可讀；修正方式文件未寫 | 輸出是檔案，可進 git（推論） | 否；hosted 選用 | 只讀查詢 |
| claude-context、cocoindex-code | embedding 模型產生，不是 LLM 撰寫 | 向量給機器 | 不能直接審查 | 無 | claude-context 需要 Milvus；cocoindex-code 不需要 | 讀加建索引 |
| Augment、Sourcegraph | 廠商伺服器 | 給機器 | 否 | Sourcegraph 可查 commit 與 diff | 是（雲端或自架） | 讀；Sourcegraph 有寫入工具 |
| Repomix、Aider repo map | 決定性打包或解析 | Repomix 輸出可讀；repo map 不落地 | 可讀 | 無 | 否 | 讀 |

- 共通事實：由程式碼推導的索引可以隨時重建。它的「歷史」就是程式碼的 git 歷史（推論）。
- 需要審查的是 LLM 產生的部分：graphify 的文件抽取、GitNexus 的選用 wiki、Serena 的記憶。

## 對既有研究檔的更正

沒有錯誤。兩項補充：

1. `07` A3 說 Serena「資料都在本機檔案」「注入面較小」。補充：Serena 1.5.2 以前有 CVE-2026-49471，網頁可經 dashboard 寫入記憶（§7.5）。目前版本 v2.1.0 不受影響。
2. `README.md` 的「做法分類」五類沒有涵蓋本檔的 code graph 與索引層。這是範圍缺口，不是錯誤。

## 未確認／待查

- **網路搜尋額度**：研究中途搜尋額度用完。CVE、證據、替代專案的搜尋都不完整。2026-12-17 只能補抓已知網址。
- **Codex 的 tool search 是否預設開啟**：一手文件列出 `deferred` 曝光面，並把關閉 tool search 的開關列為已退役（12-17 補查）。但沒有一句話直接說「預設開啟」。第三方說 v0.142.2 起預設開啟（第三方／未驗證）。
- **`agy` 的「indexes the workspace」**：索引是什麼、存在哪裡，官方文件沒有寫。
- **Augment 本機模式是否上傳程式碼**：IDE 文件說會上傳；CLI 文件沒有明說。
- **Augment 與 Sourcegraph 的「Copilot」**：是否指 Copilot CLI，沒有查到。
- **Antigravity 支援**：所有專案都寫「Antigravity」，沒有一個區分 `agy` CLI 與 IDE。
- **GitNexus**：Copilot CLI 支援、LadybugDB 的單一寫入者限制、HTTP 模式的認證、telemetry，文件都沒有寫。
- **codebase-memory-mcp**：傳輸名稱、`manage_adr` 的行為、另外 4 個 advisory 的修正版本。論文作者與 DeusData 的關係，論文沒有寫。
- **CodeGraphContext**：`cgc mcp setup` 支援哪些 client。工具數 29 是原始碼的數字，安裝版本可能不同。
- **claude-context**：多個 client 同時建索引的行為；Merkle 快照的位置。
- **Serena 的工具名稱**：由原始碼類別名稱推得，沒有對照工具清單文件。
- **graphify**：`main` 分支與預設分支的 README 不同；hosted 端點的資料處理與認證。
- **Boris Cherny 的原話**：只讀到 Pragmatic Engineer 的摘要，沒有讀到原始貼文。
- **CodeGrep 論文全文**：只讀了 ACL Anthology 的摘要頁。
- **star 數**：graphify 8 個月 16 萬星，沒有分析是否有異常。
- **沒有查**：GitHub 官方 MCP server 的 `search_code`、Copilot 的 semantic code search 是否進入 CLI、Cursor Context Bench 是否公開。

## 來源

### 專案
- Serena：https://github.com/oraios/serena ；docs：[running](https://github.com/oraios/serena/blob/main/docs/02-usage/020_running.md)、[clients](https://github.com/oraios/serena/blob/main/docs/02-usage/030_clients.md)、[workflow](https://github.com/oraios/serena/blob/main/docs/02-usage/040_workflow.md)、[configuration](https://github.com/oraios/serena/blob/main/docs/02-usage/050_configuration.md)、[privacy](https://github.com/oraios/serena/blob/main/docs/01-about/070_privacy.md)、[evaluation](https://github.com/oraios/serena/blob/main/docs/04-evaluation/000_evaluation-intro.md)
- GitNexus：https://github.com/abhigyanpatwari/GitNexus ；[MCP reference](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/mcp-reference.md)、[CLI reference](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/cli-reference.md)、[editor setup](https://github.com/abhigyanpatwari/GitNexus/blob/main/docs/editor-setup.md)
- codebase-memory-mcp：https://github.com/DeusData/codebase-memory-mcp
- code-review-graph：https://github.com/tirth8205/code-review-graph ；[FAQ](https://github.com/tirth8205/code-review-graph/blob/main/docs/FAQ.md)
- graphify：https://github.com/Graphify-Labs/graphify
- CodeGraphContext：https://github.com/CodeGraphContext/CodeGraphContext ；[tool_definitions.py](https://github.com/CodeGraphContext/CodeGraphContext/blob/main/src/codegraphcontext/tool_definitions.py)（12-17）
- code-graph-rag：https://github.com/vitali87/code-graph-rag
- claude-context：https://github.com/zilliztech/claude-context ；[FAQ](https://github.com/zilliztech/claude-context/blob/master/docs/troubleshooting/faq.md)、[evaluation](https://github.com/zilliztech/claude-context/blob/master/evaluation/README.md)
- cocoindex-code：https://github.com/cocoindex-io/cocoindex-code
- Augment：[overview](https://docs.augmentcode.com/context-services/mcp/overview)、[Claude Code quickstart](https://docs.augmentcode.com/context-services/mcp/quickstart-claude-code)、[IDE indexing](https://docs.augmentcode.com/setup-augment/workspace-indexing)、[CLI indexing](https://docs.augmentcode.com/cli/setup-auggie/workspace-indexing)、[blog](https://www.augmentcode.com/blog/context-engine-mcp-now-live)
- Sourcegraph MCP：https://sourcegraph.com/docs/api/mcp
- Greptile MCP tools：https://www.greptile.com/docs/mcp-v2/tools
- Repomix MCP：https://repomix.com/guide/mcp-server
- Aider：https://aider.chat/docs/repomap.html 、https://aider.chat/2023/10/22/repomap.html
- GraphRAG：https://github.com/microsoft/graphrag
- LightRAG：https://github.com/HKUDS/LightRAG
- 其他 repo：https://github.com/isaacphi/mcp-language-server 、https://github.com/johnhuang316/code-index-mcp 、https://github.com/bartolli/codanna

### 四個工具的一手文件
- Claude Code：[How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)、[MCP](https://code.claude.com/docs/en/mcp)、[env vars](https://code.claude.com/docs/en/env-vars)
- Codex：[MCP](https://developers.openai.com/codex/mcp)、[config reference](https://learn.chatgpt.com/docs/config-file/config-reference)、[PR #36781](https://github.com/openai/codex/pull/36781)、[gpt-5.2-codex_prompt.md](https://github.com/openai/codex/blob/main/codex-rs/core/gpt-5.2-codex_prompt.md)
- Antigravity：[MCP](https://antigravity.google/docs/mcp)、[get started](https://antigravity.google/docs/get-started)、[codesearch](https://antigravity.google/docs/cli/commands/codesearch)
- Copilot CLI：[tool search](https://docs.github.com/en/copilot/concepts/agents/copilot-cli/tool-search)、[LSP servers](https://docs.github.com/en/copilot/concepts/agents/copilot-cli/lsp-servers)、[2025-11-18 changelog](https://github.blog/changelog/2025-11-18-github-copilot-cli-new-models-enhanced-code-search-and-better-image-support/)、[2026-09-22 changelog](https://github.blog/changelog/2026-09-22-faster-c-code-intelligence-with-whole-codebase-indexing)、[2026-03-17 changelog](https://github.blog/changelog/2026-03-17-copilot-coding-agent-works-faster-with-semantic-code-search/)

### 規格
- MCP transports：https://modelcontextprotocol.io/specification/2026-07-28/basic/transports
- Streamable HTTP：https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http
- Authorization：https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization

### 證據
- arXiv 2611.07286：https://arxiv.org/abs/2611.07286
- arXiv 2610.33958：https://arxiv.org/abs/2610.33958
- arXiv 2608.01507：https://arxiv.org/abs/2608.01507 ；HTML（12-17）：https://arxiv.org/html/2608.01507
- arXiv 2611.20455：https://arxiv.org/abs/2611.20455
- CodeGrep（REALM 2026）：https://aclanthology.org/2026.realm-1.80/
- arXiv 2603.27277：https://arxiv.org/abs/2603.27277 ；HTML（12-17）：https://arxiv.org/html/2603.27277
- RepoGraph：https://arxiv.org/abs/2410.14684
- LocAgent：https://arxiv.org/abs/2503.09089
- Cursor：https://cursor.com/blog/semsearch
- Anthropic〈Introducing advanced tool use〉：https://www.anthropic.com/engineering/advanced-tool-use
- Pragmatic Engineer（第三方）：https://newsletter.pragmaticengineer.com/p/building-claude-code-with-boris-cherny

### 安全
- OSV：[Serena](https://osv.dev/vulnerability/GHSA-37h2-6p4f-mp3q)、[Repomix 1](https://osv.dev/vulnerability/GHSA-9mm9-rqhj-j5mx)、[Repomix 2](https://osv.dev/vulnerability/GHSA-hwpp-h97w-2h3j)、[code-graph-rag 1](https://osv.dev/vulnerability/GHSA-85gg-2gfq-q95m)、[code-graph-rag 2](https://osv.dev/vulnerability/GHSA-vvr2-h2jp-838m)、[postmark-mcp](https://osv.dev/vulnerability/MAL-2025-47604)、[mcp-server-git](https://osv.dev/vulnerability/GHSA-5cgr-j3jf-jw3v)、[mcp-remote](https://osv.dev/vulnerability/GHSA-6xpm-ggf7-wc3p)
- GitHub Security Advisories：[graphify](https://github.com/Graphify-Labs/graphify/security/advisories)、[codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp/security/advisories)、[GitNexus](https://github.com/abhigyanpatwari/GitNexus/security/advisories)、[code-review-graph](https://github.com/tirth8205/code-review-graph/security/advisories)、[claude-context](https://github.com/zilliztech/claude-context/security/advisories)、[CodeGraphContext](https://github.com/CodeGraphContext/CodeGraphContext/security/advisories)
