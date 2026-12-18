# 10 — LLM 維護的 wiki 與 Markdown 知識層

- 日期：2026-12-14（資料觀察日）；2026-12-17 彙整完成，之後沒有新的查詢
- 範圍：把知識整理成一個 wiki，再用檔案或 MCP 交給多個 coding agent。wiki 可以由 LLM 維護，也可以自動產生，常帶連結圖。目標工具是 Claude Code、Codex CLI、`agy`、Copilot CLI。
- 與 `07` 的關係：`07` 的 A1、A2、A3、A5、B6、B7、Part C 已有簡述。本檔只補新內容，重複處寫「見 `07`」。
- 不在範圍內：code graph、codebase index、GraphRAG。這些在 `11`。
- 方法：GitHub 的 stars、授權、最新 release 在 2026-12-14 讀取 repo 頁面與 `/releases/latest`。npm 與 PyPI 版本讀 registry。功能描述以 README、官方文件、原始碼、論文為準。
- 標記的意思：
  - 「README」「文件」：專案自己的說法。本檔沒有實測任何工具。
  - 「廠商宣稱」：專案或廠商自己量的數字，沒有獨立驗證。
  - 「第三方／未驗證」：只來自第三方文章或搜尋摘要。
  - 「推論」：本檔根據來源推出的結論，不是來源原話。
- 本檔只列事實與取捨，不做建議。

## 0. 重點

1. Karpathy 的 LLM Wiki gist 建立於 2026-04-04，之後沒改過。它只是概念文件，沒談程式碼 repo、驗證、secret 或多 agent。Google 的 OKF 想把它變成格式規格，spec 已搬家兩次（§2）。
2. 程式碼型實作多把 wiki 放在 repo 內目錄，隨 git 走。驗證分三種：行號 claim、claim 確定度標記、決定性 lint 加 LLM 複查（§3、§7.1）。
3. 不少工具沒有自己的模型，改用 headless 方式驅動已裝的 agent CLI（`claude -p`、`codex exec`）。只有少數限制每一步的工具；CodeAlmanac 明說它的邊界不是 OS sandbox（§3.2、§9）。
4. 為四個工具都寫了安裝路徑的有 OpenWiki、obsidian-wiki、SwarmVault、Obsidian 官方 `obsidian-skills`。多數 Obsidian MCP server 只寫 Claude Code，部分加 Codex（§5、§6）。
5. DeepWiki 的 steering 檔確認是 `.devin/wiki.json`，最多 30 頁。文件沒寫刷新頻率。Google Code Wiki 仍只收公開 repo（§4.1、§4.2）。
6. 自架 repo wiki 產生器有多個高分 CVE：deepwiki-open 4 個（最高 9.8），OpenDeepWiki 1 個（9.3）。Obsidian MCP 相關套件也有路徑穿越等 advisory。沒找到產生頁面抄入 secret 的事件（§7.2）。
7. 原始碼可讀時，兩篇 2026 論文沒看到文件或 wiki 提高解題率。過時的指令檔會被 agent 照做（90.1%）。沒有論文在 coding 任務上評估 Karpathy 模式（§7.3）。
8. Obsidian CLI 已無 early access 字樣，但仍要 app 開著。鄰居與路徑這類圖遍歷，只有少數 MCP server 提供（§5）。

## 1. 名詞與分類

| 名詞 | 意思 |
|---|---|
| LLM wiki | 由 LLM 撰寫與維護的 Markdown 頁面集合。頁面之間用連結互指。 |
| repo wiki 產生器 | 讀整個 repo，產生整套說明頁的工具，例如 DeepWiki。 |
| wikilink | `[[頁名]]` 形式的連結。Obsidian 用它建立 backlink 與 graph view。 |
| backlink | 反向連結。它列出「哪些頁連到這一頁」。 |
| lint | 檢查 wiki 的健康：斷連結、孤兒頁、矛盾、過時說法。 |
| claim | 頁面中的一句事實陳述。部分工具把它綁到原始碼的位置。 |
| vault | Obsidian 的筆記資料夾。本質是一個 Markdown 目錄。 |

本檔用三條軸描述每個專案：

| 軸 | 選項 |
|---|---|
| 建置觸發 | 使用者給目標或來源，wiki 逐步長大；一次全量產生；commit、排程或 hook 觸發 |
| 存放位置 | repo 內的目錄；獨立 vault；桌面 app 的專案目錄；雲端 |
| 送達 agent | 檔案加 `AGENTS.md` 指標；MCP server；skill（`SKILL.md`）；agent 從 shell 呼叫的 CLI |

## 2. Karpathy gist 原文核對

- **日期**：gist 頁面與 revisions 頁的時間都是 `2026-04-04T16:25:13Z`。revisions 計數是 1，也就是發表後沒有修改。star 與 fork 都顯示「5,000+」（[gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)、[revisions](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f/revisions)）。gist API 在 2026-12-14 仍回 502。
- **定位**：原文自稱「idea file」。用法是貼給 agent，例子是「OpenAI Codex, Claude Code, OpenCode / Pi」（同上）。
- **三層**：Raw sources 不可變，LLM 只讀。wiki 由 LLM 全權擁有。schema 是 `CLAUDE.md` 或 `AGENTS.md`，定義結構與流程（同上）。
- **頁型**：原文只舉例「Summaries, entity pages, concept pages, comparisons, an overview, a synthesis」。`index.md` 依類別分組，例子是 entities、concepts、sources。原文沒有規定資料夾結構（同上）。
- **三種操作**（同上）：
  - Ingest：一個來源可能動到 10 到 15 頁。作者偏好一次一個，邊讀邊引導。
  - Query：好的答案存回 wiki，成為新頁。
  - Lint：找頁間矛盾、被新來源取代的說法、沒有入鏈的孤兒頁、缺頁的概念、缺少的交叉連結、可上網補的資料缺口。
- **`index.md`**：內容目錄。每頁一行，含連結、一行摘要、可選的日期或來源數。約 100 個來源、數百頁的規模下，靠它就夠（同上）。
- **`log.md`**：append-only 時間軸。前綴一致時，`grep "^## \[" log.md | tail -5` 可以取出最近 5 筆（同上）。
- **工具**：qmd（有 CLI 與 MCP）、Obsidian Web Clipper、graph view、Marp、Dataview。原文說「The wiki is just a git repo of markdown files」（同上）。
- **原文沒有談的事**：程式碼 repo、對照來源的驗證、secret 過濾、多個 agent 同時寫入。原文最後說它「intentionally abstract」（同上）。

後續的兩份延伸文件：

- **LLM Wiki v2**（rohitg00，agentmemory 的作者）：gist 頁面最早的時間是 2026-04-11。它補了品質評分、會自動修的 lint、矛盾的解決、多 agent 合併、shared 與 private 的分層、ingest 時自動去除 API key 與密碼、audit trail（[gist](https://gist.github.com/rohitg00/2067ab416f7bbe447c1977edaaa681e2)）。
- **Open Knowledge Format（OKF）**：Google Cloud 在 2026-06-13 發表 v0.1。文中說 OKF「formalizes the LLM-wiki pattern into a portable, interoperable format」，並引用 Karpathy 的 gist（[Google Cloud blog](https://cloud.google.com/blog/products/data-analytics/how-the-open-knowledge-format-can-improve-data-sharing/)）。
  - 格式是 Markdown 加 YAML frontmatter。v0.1 只有 `type` 必填。
  - v0.2 的 frontmatter 例子有 `generated`、`verified`、`sources`、`stale_after`（[okf 目錄](https://github.com/GoogleCloudPlatform/knowledge-catalog/tree/main/okf)）。
  - spec 搬了兩次。`knowledge-catalog/okf` 標為 frozen；`GoogleCloudPlatform/open-knowledge-format` 標為 deprecated；現在在 `open-knowledge-format/open-knowledge-format`，版本 v0.3，Apache-2.0，710★（[新 repo](https://github.com/open-knowledge-format/open-knowledge-format)）。
  - OpenWiki 輸出 OKF v0.2（見 3.1）。

## 3. LLM 維護的 wiki：實作

gist 發表後幾天內出現大量實作。GitHub 搜尋「llm-wiki」依星數排序，前段多數建立於 2026-04-04 到 04-08（[GitHub search API](https://api.github.com/search/repositories?q=llm-wiki&sort=stars)）。本節詳述 9 個與「一個 wiki 服務多個 agent」最相關的專案。前 4 個以程式碼 repo 為主，後 5 個以筆記為主。

### 3.1 OpenWiki（`langchain-ai/openwiki`）

- **定位**：repo 描述是「a CLI that writes and maintains agent documentation for your codebase」。README 沒有提到 Karpathy（[README](https://github.com/langchain-ai/openwiki)）。
- **兩種模式**：code 模式寫到 repo 內的 `openwiki/`。personal 模式寫到 `~/.openwiki/wiki`，來源是 Notion、Gmail 等連接器（同上）。
- **兩種建置方式**（同上）：
  - 在 coding agent 內執行：用 agent 自己的登入與工具，不另設 provider。流程走 MCP 工具 `openwiki_begin → openwiki_submit_plan → openwiki_next_page → openwiki_submit_page → … → openwiki_finish`。
  - 獨立 CLI：自選 15 種 provider，預設 OpenAI。`OPENWIKI_PAGE_CONCURRENCY` 可平行 1 到 8 頁。
- **觸發**：一次產生整套。每頁是一個可續跑的 job，進度記在 `openwiki/.run.json`（同上）。
- **驗證**：Grounded Claims。每個 claim 指向版本化的證據，例如 `repo://src/server.ts#L40-L82`。claim 存在 `openwiki/.claims/`。證據改變或消失時，claim 被標記為要確認、重寫或撤回。頁面通過證據複查後，才得到 `verified` frontmatter（同上）。
- **更新**：`openwiki --update` 只處理上次成功後的變更與過時的 claim。乾淨的更新不呼叫模型。README 附 GitHub Actions、GitLab CI、Bitbucket 範例，排程執行後開 docs PR（同上）。
- **讀取**：`openwiki_search`、`openwiki_read`、`openwiki_list_workspaces`、`openwiki_list_wikis`。README 說它們「local, read-only, and model-free」。`openwiki link` 把多個 repo 的 wiki 組成 workspace，可以跨 repo 搜尋（同上）。
- **四個工具**：`openwiki integrations install codex|claude|antigravity|copilot`，預設裝在使用者層。Antigravity 寫 `~/.gemini/antigravity-cli/skills` 與 `~/.gemini/config/mcp_config.json`。Copilot CLI 寫 `~/.copilot/skills` 與 `~/.copilot/mcp-config.json`，專案層是 `.github/skills` 與 `.github/mcp.json`（同上）。
- **過濾**：`.openwikiignore` 內的路徑「never read, scanned, or reproduced」，shell 也受限。README 說這不保證該主題不會被推論出來。README 沒有對檔案內容做 secret 遮蔽的說明（同上）。
- **其他**：`openwiki/INSTRUCTIONS.md` 是使用者寫的指示，工具不改寫。Mermaid 圖每次執行後驗證，壞的圖改成純文字，下次更新再修（同上）。
- **指令檔**：code 模式每次執行都維護根目錄的 `AGENTS.md`。repo 已有 `CLAUDE.md` 時也一併更新，沒有時不建立。工具只改寫 `<!-- OPENWIKI:START -->…<!-- OPENWIKI:END -->` 區塊（同上）。
- **格式與遙測**：輸出 OKF v0.2 bundle。匿名 telemetry 預設開啟，`OPENWIKI_TELEMETRY_DISABLED=1` 或 `DO_NOT_TRACK=1` 可關。README 說不收檔案內容與 repo 名稱（同上）。
- **成熟度**：18,368★；npm `openwiki` 0.9.0（2026-11-05）；MIT；repo 建立於 2026-06-22；LangChain 組織。

### 3.2 CodeAlmanac（`AlmanacCode/codealmanac`）

- **定位**：「A living wiki for your codebase, maintained by AI coding agents.」內容是程式碼本身說不出的事：設計原因、過去的故障、invariant、跨檔流程（[README](https://github.com/AlmanacCode/codealmanac)）。
- **存放**：repo 內的 `almanac/`，資料夾自訂，例如 `architecture/`、`decisions/`、`guides/`。`topics.yaml` 做跨資料夾分類。衍生索引放在 `~/.codealmanac/`，不進 repo（同上）。
- **建置**：三個 lifecycle agent：build（`init`）、ingest、garden。ingest 的輸入可以是檔案、git diff、commit range、GitHub PR 或 issue、URL、本機 agent 對話紀錄。沒有新知識時允許不改（同上）。
- **自動化**：macOS `launchd` 三個排程。Sync 每 5 小時掃 Codex 與 Claude 對話；Garden 每 24 小時整理；Update 每 24 小時自我更新（同上）。
- **模型**：工具本身沒有模型。它經 Yoke SDK 驅動 Codex（app-server）或 Claude（Python Agent SDK），沿用既有登入。預設 harness 是 `codex`，模型 `gpt-5.5`（同上）。
- **權限**：README 明說 lifecycle agent 有廣泛的非互動檔案權限。`almanac/` 的邊界只是指令與 commit 政策，「not an OS sandbox」。預設 `auto_commit = true`，agent 自己執行 git commit（同上）。
- **讀取**：CLI `codealmanac search|show|topics|health|validate`。`search --mentions src/checkout/` 找出提到某路徑的頁。`serve` 是唯讀網頁，含 backlink 與檔案引用導航（同上）。
- **送達**：setup 安裝 Codex 或 Claude 的全域指令。README 明寫「No public SDK or MCP package」。目前只支援 macOS（同上）。
- **成熟度**：953★；PyPI 0.4.7（2026-07-16）；GitHub release v0.4.4（2026-07-11）；Apache-2.0；README 標 Y Combinator S26。

### 3.3 `ivankuznetsov/llm-wiki`

- **形式**：skills，裝成 Claude Code plugin、Codex plugin 或 Pi package。workflow 有 `bootstrap`、`upgrade`、`research`、`wiki-plan`、`status`（[README](https://github.com/ivankuznetsov/llm-wiki)）。
- **存放**：專案內 `wiki/`，含 `index.md`、`log.md`、`gaps.md`、`architecture.md`、`decisions.md`、`dependencies.md`；來源放 `raw/notes/`。另可有跨專案的主 wiki，例如 `~/wikis/master/wiki/`（同上）。
- **送達**：bootstrap 一次寫好三個工具的指令。Claude Code 用 `CLAUDE.md` 加 SessionStart hook；Codex 與 Pi 用 `AGENTS.md`。寫入範圍用 `<!-- BEGIN LLM WIKI -->` 標記（同上）。
- **驅動 agent**：只有一個 agent 擔任 headless 維護者，記在 `.llm-wiki/config.json`（同上）。
  - Claude Code：`claude -p ...`
  - Codex：`codex exec -C <managed-refresh-worktree> ...`
  - Pi：`pi -p --no-session --tools read,bash,edit,write,grep,find,ls ...`
- **commit 觸發**：post-commit hook 與排程只把 commit 排入佇列。更新在 `llm-wiki/refresh` 分支的拋棄式 worktree 進行，不碰使用者的 checkout（同上）。
- **成本上限**：每批最多 10 個來源，agent 每批 30 分鐘上限。連續兩批失敗，或佇列超過 25 個來源，就停止呼叫 provider（同上）。
- **搜尋**：有 qmd 時用 qmd 的 MCP 或 CLI，沒有時退回 `rg`（同上）。
- **驗證**：README 說它「does not invent documentation」，不確定的地方寫進 `gaps.md`。沒有引用行號或獨立驗證步驟（同上）。
- **成熟度**：11★；v0.1.19（2026-07-22）；MIT；個人專案。

### 3.4 Project Wiki（`giodra96/project-wiki`）

- **形式**：一個 IDE 中立的 skill。README 自稱是 Karpathy 模式的延伸（[README](https://github.com/giodra96/project-wiki)）。
- **存放**：repo 內 `.project-wiki/`，資料夾有固定型別（同上）：
  - `requirements/`（functional、non-functional）、`changes/requests/`、`changes/decisions/`（ADR）。
  - `technical/`、`implementation/`、`traceability/`、`analysis/`、`alerts/`、`maintenance/`。
  - `sources/inbox/`、`intake/`，以及 `logs/`。
- **索引與 log**：入口是 `INDEX.md`，機器目錄是 `REGISTRY.yml`。log 按 ISO 週分檔：`logs/wiki-log-YYYY-Www.md`（同上）。
- **建置**：`init` 用於新專案，`scan` 用於既有程式碼。之後用 `update`、`sync`、`maintain`。auto-sync 預設開啟：agent 改完程式碼，就更新受影響的頁（同上）。
- **驗證**：`maintain` 先跑決定性檢查 `validate_wiki.py`，範圍是結構、YAML、frontmatter、ID、registry、路徑、連結、錨點。之後才做 agent 的語意 lint。CI 用 `check_contracts.py` 檢查 schema 與文件是否一致（同上）。
- **意圖與觀察分開**：從程式碼觀察到的行為記在 `technical/`。產品意圖要有明確來源才進 `requirements/`（同上）。
- **範圍**：`.project-wiki/.wikiignore` 排除路徑。README 沒有 secret 遮蔽的說明（同上）。
- **送達**：`init` 與 `scan` 在 `AGENTS.md` 與 `.github/copilot-instructions.md` 插入標記區塊。徽章列出 Claude Code、GitHub Copilot、Antigravity、Codex、Cursor。沒有 MCP（同上）。
- **成熟度**：43★；v1.7.0（2026-10-30）；MIT；個人專案。

### 3.5 llm-wiki-compiler（`atomicstrata/llm-wiki-compiler`，指令 `llmwiki`）

- **位置**：舊網址 `atomicmemory/llm-wiki-compiler` 會 301 轉到 `atomicstrata`（2026-12-14 以 HTTP 確認）。
- **建置**：`llmwiki ingest` 加 `llmwiki compile`。編譯是增量的，依來源 hash 跳過未變的來源，狀態在 `.llmwiki/state.json`（[README](https://github.com/atomicstrata/llm-wiki-compiler)）。
- **頁型**：預設 `wiki/concepts/` 與 `wiki/queries/`。Configurable Lifecycle Profiles 可以加自訂型別。`wiki/index.md` 自動產生，根目錄有 `log.md`（同上）。
- **驗證**（同上）：
  - 段落與 claim 引用來源檔與行號範圍。`llmwiki lint` 驗證連結、引用、metadata、freshness。
  - `llmwiki eval --suite full` 用 judge model 判斷引用是否支持內容。
  - `compile --review` 把高風險頁留在候選區，等人核准。
- **freshness**：頁面狀態分 fresh、stale、orphaned、unverified。`llmwiki refresh --stale` 只修過時頁。lint 與 eval 可以當 CI gate（同上）。
- **MCP**：`llmwiki serve` 走 stdio；`--http <port>` 開在 `127.0.0.1:<port>/mcp`，可加 bearer token。`--read-only` 只註冊不寫檔的工具。MCP Registry 的 id 是 `io.github.atomicstrata/llmwiki`（同上）。
- **模型**：多種 provider。其中 `claude-agent` 用本機 Claude Code 登入，`codex-agent` 用本機 Codex 登入，`copilot` 用 `gh auth token`。也支援 Ollama（同上）。
- **成熟度**：2,327★；npm 1.6.0（2026-12-10）；MIT。

### 3.6 obsidian-wiki（`Ar9av/obsidian-wiki`）

- **形式**：39 個 skill，加上選用的 Python CLI 與 MCP server。setup 把同一個 `skills/` 目錄 symlink 到各 agent 的位置（[README](https://github.com/Ar9av/obsidian-wiki)）。
- **四個工具**：相容文件列出 Claude Code、Codex（`~/.codex/skills/`）、Google Antigravity（`.agents/skills/` 加 `.agent/rules/`）、Copilot CLI（`~/.copilot/skills/`）（[agents.md](https://github.com/Ar9av/obsidian-wiki/blob/main/docs/agents.md)）。
  - 注意：`~/.codex/skills/` 在本機的 Codex 0.177.4 沒有被列出（`09` §4.4）。
- **建置**：使用者決定要記什麼。`/wiki-capture` 存目前的對話，`/wiki-ingest <path>` 匯入來源，`/wiki-update` 蒸餾目前的 repo，`/wiki-history-ingest claude` 匯入過去的對話。manifest 記錄已處理的來源，第二次只處理差異（README）。
- **品質**：每個 claim 標成 `extracted`、`^[inferred]` 或 `^[ambiguous]`。lint 標記偏向臆測的頁。另有 `/wiki-dedup`、`/cross-linker`（README）。
- **併發**：`index.md`、`log.md`、`hot.md` 與 `_meta/` 都經過同一個 writer。它取 lock 並原子寫入，平行的 agent 不會互蓋（README）。
- **MCP**（[deployment.md](https://github.com/Ar9av/obsidian-wiki/blob/main/docs/deployment.md)）：
  - stdio：`uvx --with fastapi --with mcp obsidian-wiki mcp`。HTTP：`obsidian-wiki serve` 或 Docker，一個容器服務一個 vault。
  - 設定 `WIKI_READ_KEY` 的 client 只看到 4 個工具：`memory_search`、`memory_read`（附帶入鏈頁）、`memory_context_pack`、`memory_recap`。
  - 工具帶 `readOnlyHint` 或 `destructiveHint` annotation。可選 OAuth、rate limit、git 雙向同步。
- **寫入 hook**：`WIKI_WRITE_HOOK` 在 server 每次寫頁之前執行，可以拒絕或改寫內容。文件的例子是擋 secret 或 PII。它只管 server 的寫入路徑（同上）。
- **驅動 agent**：web viewer 的 agent job 執行 `claude -p`，加 `--permission-mode acceptEdits` 與工具 allowlist（檔案工具、`obsidian-wiki`、`mkdir`、`mv`、`ls`）（同上）。
- **人用功能**：web viewer（Ask、Inbox、Insights、vault switcher）、Obsidian graph view。多 vault 用 `/wiki-switch` 與 `@name` 指定（README）。
- **廠商宣稱**：在 38 頁的 vault 上問 4 個結構問題，各條件跑 2 次。正確率 44% → 83%，時間 81 秒 → 19 秒，成本 $0.202 → $0.208。作者自己說 n=2，數字只能當參考（README）。
- **成熟度**：3,988★；PyPI 與 GitHub `2026.12.5`（2026-12-11）；MIT；個人專案。

### 3.7 claude-obsidian（`AgriciDaniel/claude-obsidian`）

- **形式**：Claude Code plugin，15 個 skill、3 個 agent。其他工具用 `scripts/setup-multi-agent.sh --host codex|antigravity|gemini|...` 連結 skill（[README](https://github.com/AgriciDaniel/claude-obsidian)）。
  - Antigravity 寫到 `~/.gemini/config/skills/` 或 `<workspace>/.agents/skills/`。
  - README 沒有列 Copilot CLI。
- **頁型**：`wiki-mode` 決定歸檔方式：Generic（sources、concepts、entities、sessions）、LYT、PARA、Zettelkasten（同上）。
- **寫入**：3 個 agent 都是唯讀，只交草稿。只有 transaction core 寫 vault。它先記錄每個 note 的 SHA-256，一次規劃、一次套用，journal 可以回滾。使用者同時編輯時，寫入以衝突中止（同上）。
- **驗證**：`wiki-lint` agent 審查「parent-supplied deterministic linter JSON」，也就是決定性檢查加 LLM 複查。`verifier` agent 測試提議的變更（同上）。
- **來源**：`inbox/` 的原件以內容命名保存。每個重要 claim 連回支持它的來源（同上）。
- **搜尋**：本機 BM25，可選 rerank。可以經 Obsidian 官方 CLI 讀與搜。沒有 MCP（同上）。
- **平台**：Windows 要用 WSL 才能寫入，原生 Windows 只能檢查與預覽（同上）。
- **資料**：README 說沒有 telemetry。Claude 讀到的 note 會送給 Anthropic（同上）。
- **成熟度**：17,142★；v3.1.0（2026-12-03）；MIT；個人專案。

### 3.8 LLM Wiki 桌面 app（`nashsu/llm_wiki`）

- **形式**：Tauri 桌面 app，支援 macOS、Windows、Linux。app 自己呼叫 LLM：OpenAI、Anthropic、Google、Ollama、自訂端點（[README](https://github.com/nashsu/llm_wiki)）。
- **結構**：`purpose.md`、`schema.md`、`raw/sources/`、`wiki/`。`wiki/` 下有 `index.md`、`log.md`、`overview.md`，以及 `entities/`、`concepts/`、`sources/`、`queries/`、`synthesis/`、`comparisons/`。app 產生 `.obsidian/`，wiki 目錄可直接當 vault（同上）。
- **建置**：ingest 分兩步，先分析、再產生。SHA256 快取跳過未變的來源。佇列序列處理，可重試。app 監看 `raw/sources/`，有變動就自動 ingest（同上）。
- **來源追蹤**：每頁 frontmatter 有 `sources: []`。刪除來源時，連帶清理頁面與斷掉的 wikilink（同上）。
- **graph**：相關度用 4 種訊號：直接連結、共同來源、Adamic-Adar、頁型。另有 Louvain 分群，以及孤立頁與 bridge node 的提示（同上）。
- **agent 介面**（[mcp-server README](https://github.com/nashsu/llm_wiki/blob/main/mcp-server/README.md)）：
  - 本機 HTTP API 在 `127.0.0.1:19828`，用 token 保護。
  - stdio MCP server 只轉呼叫這個 API，所以 app 必須開著。
  - 工具：`llm_wiki_status`、`llm_wiki_projects`、`llm_wiki_set_project`、`llm_wiki_files`、`llm_wiki_read_file`、`llm_wiki_reviews`、`llm_wiki_search`、`llm_wiki_chat`、`llm_wiki_graph`、`llm_wiki_rescan_sources`。
  - `llm_wiki_set_project` 把一個 MCP process 固定在一個專案。
- **skill**：`npx skills add https://github.com/nashsu/llm_wiki_skill.git --skill llm-wiki`。README 說它預設唯讀，回答時附 wiki 頁路徑（README）。
- **廠商宣稱**：開啟向量搜尋後，recall 從 58.2% 升到 71.4%（README）。
- **成熟度**：22,260★；v0.6.13（2026-10-22）；README 寫 GPL-3.0，GitHub 顯示 NOASSERTION；個人專案。

### 3.9 SwarmVault（`swarmclawai/swarmvault`）

- **形式**：npm CLI `@swarmvaultai/cli`，另有桌面 app。`swarmvault init --lite` 只建 `raw/`、`wiki/`、`wiki/index.md`、`wiki/log.md`、`swarmvault.schema.md`（[README](https://github.com/swarmclawai/swarmvault)）。
- **模型**：預設的 `heuristic` provider 完全離線。可以接 Ollama 或雲端模型（同上）。
- **資料流**：README 說程式碼在本機用 TypeScript compiler API 或 tree-sitter 解析，「Source code contents are never sent to external APIs」。文件類內容會送給設定的 provider（同上）。
- **品質**：每條 edge 標 `extracted`、`inferred` 或 `ambiguous`。`compile --approve` 產生可審查的變更包；新概念先進 `wiki/candidates/`。`lint --conflicts` 查矛盾，`lint --deep` 加上 LLM 建議（同上）。
- **freshness**：`swarmvault hook install` 在 commit 與 checkout 時更新。另有 watch mode。`swarmvault diff` 比較 graph 與上次 commit（同上）。
- **四個工具**：`swarmvault install --agent claude|codex|copilot|antigravity`，另有 gemini、cursor 等（同上）。
  - Claude 加 `--mcp` 時寫入專案 `.mcp.json`。README 只寫了 Claude 的 MCP 註冊。
  - Codex 與 Copilot CLI 裝 hook。Antigravity 裝 rules 與 `/swarmvault` workflow。
- **交叉參照**：它的 code graph 指令（`graph callers` 等）屬於 `11` 的範圍。
- **成熟度**：742★；npm 3.20.0（2026-06-12），之後到 2026-12-09 仍有 push；MIT。

### 3.10 其他實作（簡述）

| 專案 | 重點 | ★ | 最新 release | 授權 |
|---|---|---|---|---|
| [SamurAIGPT/llm-wiki-agent](https://github.com/SamurAIGPT/llm-wiki-agent) | 指令檔加 skill。`wiki/` 下有 `sources/`、`entities/`、`concepts/`、`syntheses/`。讀 `CLAUDE.md`、`AGENTS.md`、`GEMINI.md` | 3,795 | 沒有 release | MIT |
| [Astro-Han/karpathy-llm-wiki](https://github.com/Astro-Han/karpathy-llm-wiki) | 單一 Agent Skill。刻意不做的清單見 §7.1 | 2,920 | 沒有 release | MIT |
| [sdyckjq-lab/llm-wiki-skill](https://github.com/sdyckjq-lab/llm-wiki-skill) | 簡體中文、多平台的 skill | 2,626 | v3.7.0（2026-11-20） | 未標示 |
| [inkeep/open-knowledge](https://github.com/inkeep/open-knowledge) | WYSIWYG Markdown 編輯器。`ok init` 為 Claude Code、Codex 等安裝 MCP 與 skill；git 同步 | 5,003 | v0.89.22（2026-12-09） | GPL-3.0-or-later |
| [axoviq-ai/synthadoc](https://github.com/axoviq-ai/synthadoc) | 編譯引擎。有掃描與遮蔽 API key、email、SSN 的指令；server 每次 ingest 後自動掃描 | 1,966 | v1.5.6（2026-12-08） | AGPL-3.0 |
| [lucasastorian/llmwiki](https://github.com/lucasastorian/llmwiki) | Next.js web app 加 MCP。Claude 的夜間 Routine 寫 wiki；可自架，也有 llmwiki.app | 1,837 | 沒有 release | Apache-2.0 |
| [nvk/llm-wiki](https://github.com/nvk/llm-wiki) | Claude Code 與 Codex plugin。hub 在 `~/wiki/` 或專案的 `.wiki/`；`checkpoint` 附 privacy attestation | 1,615 | v1.0.0（2026-10-24） | MIT |
| [Pratiyush/llm-wiki](https://github.com/Pratiyush/llm-wiki) | 把各 agent 的對話紀錄轉成遮蔽過的 wiki 與靜態站；輸出 `llms.txt` | 405 | v1.3.82（2026-04-30） | MIT |
| [mhmtsrfglu/superwiki](https://github.com/mhmtsrfglu/superwiki) | 把 `docs/` 變成 wiki 加 task tracker。`npx superwiki install claude\|codex\|copilot\|all`；寫 `AGENTS.md` | 33 | v0.2.7（2026-10-31） | MIT |
| [Ekgardt/llm-wiki](https://github.com/Ekgardt/llm-wiki) | hook 記錄各 agent 的 session，去除 secret 後夜間編譯成頁；12 個 MCP 工具 | 4 | v3.4.0；README 寫 5.0.0 | MIT |
| [roboco-io/claude-wiki](https://github.com/roboco-io/claude-wiki) | 受 OpenWiki 啟發，用 Claude Code 訂閱產生 repo wiki；附 GitHub Actions 範例 | 6 | 沒有 release | MIT |
| [Tencent/WeKnora](https://github.com/Tencent/WeKnora) | 企業 RAG 平台，含 wiki 與每個 workspace 一個 MCP endpoint | 39,468 | v0.9.1（2026-11-24） | NOASSERTION |

- 把對話紀錄轉成 wiki 的專案（Pratiyush、Ekgardt、nvk 的 session 層），和 `07` Part A 的記憶 server 功能重疊。
- 清單來源：[awesome-llm-wiki](https://github.com/gavischneider/awesome-llm-wiki)（第三方整理，332★）。

## 4. 自動產生的 repo wiki

這類工具讀整個 repo，一次產生整套頁面。對象多是「沒看過這個 repo 的人或 agent」。`07` Part C 已有 DeepWiki MCP 的一列，本節補產生方式與其他工具。

### 4.1 DeepWiki 與 Devin Wiki（Cognition）

- **關係**：DeepWiki 是 Devin Wiki 與 Devin Search 的免費公開版。把網址的 `github.com` 換成 `deepwiki.com` 即可查看。發表時已索引 50,000 多個公開 repo（[Cognition blog](https://cognition.com/blog/deepwiki)，2025-05-05）。
- **產生方式**：預設先做「cluster-based planning」，再寫頁。文件沒寫用哪個模型（[DeepWiki 文件](https://docs.devin.ai/work-with-devin/deepwiki)）。
- **Wiki v2**：2026-04-08 的 release note 說它改用「stronger reasoning, subagents, and agentic page writers」，並顯示每次 refresh 花的 ACU（[release notes](https://docs.devin.ai/release-notes/2026)）。ACU 是 Devin 的計費單位。
- **effort 與成本**（DeepWiki 文件）：
  - Low：預設，免費。
  - Medium：每份 wiki 約 5–10 ACU。High：約 20–40 ACU。兩者都計入團隊用量。
  - Enterprise org 固定用 Low。
- **steering 檔**：確認是 repo 根目錄的 `.devin/wiki.json`（同上）。
  - 必填 `repo_notes`（可為 `[]`）與 `pages`（至少 1 頁）。頁面欄位有 `title`、`purpose`、`parent`、`page_notes`。
  - 有 `pages` 時跳過自動規劃，只產生列出的頁。
  - 上限：30 頁（Enterprise 80 頁）；notes 合計 100 則；每則 10,000 字元。
  - 文件寫法是「Commit the file and regenerate your wiki」。
- **刷新**：文件沒寫刷新頻率，也沒寫 commit 是否觸發。預設索引 default branch，可另加分支（[index-repo](https://docs.devin.ai/onboard-devin/index-repo)）。「README 加 badge 就每週刷新」只出自第三方文章（第三方／未驗證，例如 [dev.to](https://dev.to/rishabh-hub/harnessing-deepwiki-a-developers-guide-to-smarter-code-exploration-30dd)）。
- **引用**：2026-09-11 的 release note 說，Azure DevOps repo 的引用連到「the exact commit the wiki was built from」。是否精確到行號，文件沒寫（release notes）。
- **MCP（補 `07` Part C）**：
  - SSE 端點 `https://mcp.deepwiki.com/sse` 標示為「Legacy protocol, being deprecated」（[DeepWiki MCP 文件](https://docs.devin.ai/work-with-devin/deepwiki-mcp)）。
  - `ask_wiki_question` 的 `repoName` 可以一次傳最多 10 個 repo。2026-12-14 對 `https://mcp.deepwiki.com/mcp` 送 `initialize` 與 `tools/list`：serverInfo 是 `DeepWiki` 4.0.2，未認證時只列 3 個工具。這是本次研究的實測，不是文件內容。
  - 私有 repo 用 Devin MCP `https://mcp.devin.ai/mcp`。認證用 `cog_` 開頭的 key。文件工具多了 `list_wiki_repos` 與 `generate_wiki`（[Devin MCP](https://docs.devin.ai/work-with-devin/devin-mcp)）。
- **資料**：DeepWiki 文件沒有資料保存說明。Devin 安全頁說預設「may use your data for model training」，付費方案可關閉；Enterprise 未經書面同意不訓練（[security](https://docs.devin.ai/admin/security)）。

### 4.2 Google Code Wiki

- 2025-11-13 以 public preview 推出。網站只收公開 repo，「regenerates the documentation after each change」。段落與回答連到相關程式碼檔與定義（[Google Developers Blog](https://developers.googleblog.com/en/introducing-code-wiki-accelerating-your-code-understanding/)）。
- 私有 repo 要靠一個 Gemini CLI extension，當時寫「coming soon」並開 waitlist（同上）。
- 2026-12-14：`codewiki.google` 仍可連線。extension 的頁面仍是 early access 報名，看不出已正式推出（[報名頁](https://developers.google.com/profile/badges/community/sdlcagents/gca-agents)）。
- 沒找到 Code Wiki 的 MCP 文件。

### 4.3 其他 repo wiki 產生器

stars、授權、release 都在 2026-12-14 觀察。

| 專案 | 執行位置與模型 | 更新方式 | 引用 | agent 介面 | ★／授權／最新 |
|---|---|---|---|---|---|
| [AsyncFuncAI/deepwiki-open](https://github.com/AsyncFuncAI/deepwiki-open) | 自架。provider 有 Google、OpenAI、OpenRouter、Ollama、Bedrock、Azure 等。資料在 `~/.adalflow/` | README 沒寫增量 | README 沒寫 | 網頁與 API；README 沒寫 MCP | 18,599／MIT／沒有 release，最後 commit 2026-11-26 |
| [AIDotNet/OpenDeepWiki](https://github.com/AIDotNet/OpenDeepWiki) | 自架（Docker、.NET 加 Next.js），OpenAI 相容端點 | 增量與排程增量 | README 沒寫 | MCP `/api/mcp/{owner}/{repo}` | 3,699／MIT／v2.0.6（2026-09-08） |
| [FSoft-AI4Code/CodeWiki](https://github.com/FSoft-AI4Code/CodeWiki) | CLI 或 Docker。依 dependency graph 分模組，每模組一個 agent 撰寫 | `--update` 只重建受影響頁。README 例：一個 commit 的更新 $0.34，全量 $21.48 | README 沒寫 | `codewiki mcp`，頁面由 IDE 的模型撰寫；託管 web app 已退役 | 1,916／MIT／沒有正式 release |
| [sopaco/deepwiki-rs](https://github.com/sopaco/deepwiki-rs)（Litho） | 本機 Rust CLI，自填 LLM 端點。輸出 C4 架構文件到 `./litho.docs` | README 沒寫 | — | 不是 MCP server | 3,185／MIT／1.6.0（2026-09-13） |
| [he-yufeng/RepoWiki](https://github.com/he-yufeng/RepoWiki) | 本機 Python，litellm | 增量，狀態在 `.repowiki-state.json`；建議 post-commit 或 CI | `file:start-end` | 沒有 MCP；`--format json` | 324／MIT／v0.22.0（2026-12-10） |
| [1Better-Boy/open-zread](https://github.com/1Better-Boy/open-zread) | 本機 TUI，tree-sitter 解析 | symbol 層 AST hash 增量；輸出 `.open-zread/wiki/` | — | 不是 MCP server；有 agent SDK | 55／MIT／cli 1.2.2（2026-07-16） |
| [andyhtran/deepwiki-by-cc](https://github.com/andyhtran/deepwiki-by-cc) | 本機，以 subprocess 呼叫 Claude CLI 或 Codex CLI | Sync 只重跑 diff 影響的頁 | — | 沒有 MCP | 14／MIT／沒有 release |
| [natsu1211/deepwiki-skill](https://github.com/natsu1211/deepwiki-skill) | skill（Claude Code、Codex、Gemini 等），`/gen-wiki` | `--update`；輸出 `docs/wiki/` 加 `toc.yaml` | 行號 | skill | 49／MIT／沒有 release |
| [vercel-labs/openwiki](https://github.com/vercel-labs/openwiki) | Vercel 部署，預設 `openai/gpt-5.5`；資料在 Neon 與 Vercel Blob | 每日比對 commit SHA | 頁層級 | README 沒提 MCP；公開部署拒收私有 repo | 150／頁面沒偵測到授權／沒有 release |
| [OpenBMB/RepoAgent](https://github.com/OpenBMB/RepoAgent) | 本機，只支援 Python | git 增量，pre-commit hook | — | 沒有 MCP | 1,065／Apache-2.0／v0.2.0（2024-12-23），之後沒有 commit |
| [regenrek/deepwiki-mcp](https://github.com/regenrek/deepwiki-mcp) | 非官方，爬 deepwiki.com 頁面 | — | — | README 寫「Maintenance has ended」 | 1,396／MIT／沒有 release |
| [Factory AutoWiki](https://docs.factory.com/automations/wiki/overview) | 雲端（Factory App），可推到 GitHub Wiki | `/install-wiki` 建 CI，每次 push 到預設分支就重建（[auto-refresh](https://docs.factory.com/automations/wiki/auto-refresh)） | 文件沒寫 | API | 商業 |
| [cubic AI wiki](https://docs.cubic.dev/wiki/ai-wiki) | 雲端。私有 repo 要付費方案 | Team 每月；Pro、Max 可選每日、每週、每月 | 文件沒寫 | MCP；Repo sync 以 PR 匯出到 `.cubic/wiki` | 商業 |
| [Zread MCP](https://docs.z.ai/devpack/mcp/zread-mcp-server)（智譜） | 雲端，只收公開 repo | — | — | MCP：`search_doc`、`get_repo_structure`、`read_file`；限 GLM Coding Plan | 商業 |

- **GitHub**：2026-07-09 推出 Copilot「repository overview」，在 repo 首頁產生摘要。changelog 沒說內容會保存，也沒說給 agent 用（[changelog](https://blog.github.com/changelog/2026-07-09-ask-copilot-for-a-repository-overview/)）。這不是持久的 wiki。
- **Sourcegraph／Amp、GitLab、Atlassian**：在各自的文件索引（`llms.txt`）裡沒找到自動產生 repo wiki 的功能。這是「沒找到」，不是「確認不存在」。
- **成本來源**：雲端服務按用量計費（DeepWiki 的 ACU）。自架工具的成本是每頁的模型 token，加上 embedding（deepwiki-open）。全量重建比增量貴很多（CodeWiki 的例子差約 60 倍）。
- **安全**：deepwiki-open 與 OpenDeepWiki 有多個高分 CVE，見 §7.2。

## 5. Markdown vault 當 agent 知識庫

`07` B7 已寫：vault 就是 Markdown 目錄、官方 CLI 要 app 開著、obsidian-local-rest-api 與 mcp-obsidian。本節補新內容。

### 5.1 Obsidian 官方工具

- **CLI 現況**：help 頁現在寫「Requires Obsidian 1.12 installer」，安裝段要求 1.12.7 以上。頁面沒有 early access 字樣（[CLI help](https://obsidian.md/help/cli)）。
- **仍要 app 開著**：原文「Obsidian CLI requires the Obsidian app to be running」，第一個指令會啟動 app（同上）。官方文件沒寫能否在沒有 GUI 的 Linux 上執行。
- **連結相關指令**：`backlinks`、`links`（outgoing）、`unresolved`、`orphans`（沒有入鏈）、`deadends`（沒有出鏈）。沒有 `graph`、鄰居或路徑指令（同上）。
- **搜尋**：`search` 可輸出 JSON；`search:context` 輸出 grep 風格的 `path:line: text`（同上）。
- **版本**：最新公開版是 1.15.1（2026-11-12）。它修正「從 script 呼叫時，較久的指令沒有輸出」（[1.15.1 changelog](https://obsidian.md/changelog/2026-11-12-desktop-v1.15.1/)）。1.16.x 是 early access，加快大型 vault 的 `search`（[1.16.0](https://obsidian.md/changelog/2026-12-02-desktop-v1.16.0/)）。
- **Obsidian Headless**：open beta，`npm install -g obsidian-headless`，要 Sync 訂閱。它只做 Sync 與 Publish，不能讀或搜筆記。原文說適合「CI pipelines, agents, and automated workflows」（[Headless Sync](https://obsidian.md/help/sync/headless)）。
- **官方 skills**：`kepano/obsidian-skills` 已搬到 `obsidianmd/obsidian-skills`，舊網址 301 轉址（[1.1.0 release](https://github.com/obsidianmd/obsidian-skills/releases/tag/1.1.0)）。
  - 58,769★；MIT；最新 1.2.3（2026-11-25），內容是加入 Antigravity 的 plugin manifest（[releases](https://github.com/obsidianmd/obsidian-skills/releases)）。
  - 7 個 skill：`obsidian-markdown`、`obsidian-bases`、`json-canvas`、`obsidian-cli`、`obsidian-headless`、`defuddle`、`knap`（[README](https://github.com/obsidianmd/obsidian-skills)）。
  - 安裝：Claude Code 用 plugin marketplace；`codex plugin marketplace add obsidianmd/obsidian-skills`；`agy plugin install https://github.com/obsidianmd/obsidian-skills`；Copilot 與其他工具用 `npx skills add`（同上）。
  - `obsidian-cli` skill 教 agent 用 `backlinks`，但沒涵蓋 `orphans` 與 `unresolved`。它要求改名用 `rename`、`move`，不要用 `mv`，連結才會更新（[SKILL.md](https://github.com/obsidianmd/obsidian-skills/blob/main/plugins/obsidian/skills/obsidian-cli/SKILL.md)）。

### 5.2 Obsidian MCP server（`07` 之外）

stars、授權、release 都在 2026-12-14 觀察。

| 專案 | 要開 app | 傳輸 | 唯讀 | 多 vault | 連結與圖工具 | ★／授權／最新 |
|---|---|---|---|---|---|---|
| [obsidian-local-rest-api](https://github.com/coddingtonbear/obsidian-local-rest-api)（4.0.0 起內建 MCP） | 是 | Streamable HTTP `https://127.0.0.1:27124/mcp/`，Bearer key | README 沒提 | 每個 vault 一個 port | 筆記 JSON 含 `links`、`backlinks`，可在 JsonLogic 查詢中使用 | 3,291／MIT／5.6.0（2026-11-27） |
| [bitbonsai/mcpvault](https://github.com/bitbonsai/mcpvault) | 否，直接讀檔 | stdio | `--read-only`，寫入工具不列出 | 每個 vault 一個 server | `wiki_link` 只解析名稱 | 1,756／MIT／v0.19.0（2026-12-13） |
| [cyanheads/obsidian-mcp-server](https://github.com/cyanheads/obsidian-mcp-server) | 是（經 REST） | stdio 或 HTTP | `OBSIDIAN_READ_ONLY=true`；另有讀、寫、拒絕路徑清單 | 沒提 | 沒有專用工具 | 732／Apache-2.0／v3.10.0（2026-12-13） |
| [StevenStavrakis/obsidian-mcp](https://github.com/StevenStavrakis/obsidian-mcp) v2 | 否 | stdio | 沒提 | `--vault id=path`，最多 10 個 | 移動筆記時更新 backlink | 756／MIT／v2.0.0（2026-08-14） |
| [istefox/obsidian-mcp-connector](https://github.com/istefox/obsidian-mcp-connector) | 是（plugin） | HTTP，所有 vault 共用 `127.0.0.1:27200` | Core profile 可縮減工具 | 一個 broker 服務多個 vault | `get_backlinks`、`get_outgoing_links`、`find_broken_links`、`find_orphaned_notes` | 151／MIT／3.4.0（2026-12-06） |
| [aaronsb/obsidian-mcp-plugin](https://github.com/aaronsb/obsidian-mcp-plugin) | 是（plugin） | HTTP 3001、HTTPS 3443 | 有 | 每個 vault 一個 port | `graph` 工具：`neighbors`、`traverse`、`path`、`backlinks` 等（[graph.md](https://github.com/aaronsb/obsidian-mcp-plugin/blob/main/docs/tools/graph.md)） | 471／未查／0.12.11（2026-10-30） |
| [Rrocketter/vault-graph-mcp](https://github.com/Rrocketter/vault-graph-mcp) | 否 | stdio | 預設唯讀，`--allow-write` 才能寫 | 沒提 | `vault_neighbors`、`vault_find_path`、`vault_subgraph`、`vault_graph_report` | 0／未查／v0.2.0（2026-12-08） |
| [jacksteamdev/obsidian-mcp-tools](https://github.com/jacksteamdev/obsidian-mcp-tools) | — | — | — | — | — | 2026-05-13 封存，作者不推薦後繼專案 |

- **圖遍歷**：「鄰居」與「兩頁之間的路徑」只有少數 server 提供：aaronsb 的 `graph`、vault-graph-mcp、`tiim/obsidian-graph-mcp`（0★）。Obsidian CLI 與多數 server 只到 backlink 層級。
- **四個工具的設定文件**：本次讀過的 README 多數只寫 Claude Code。mcpvault、MCP Connector、vault-graph-mcp 另寫了 Codex。沒有一個寫 Copilot CLI 或 `agy` 的專屬設定（[mcpvault 安裝頁](https://mcpvault.org/install/) 等）。
- **local-rest-api 的 MCP 版本**：README 說它支援 MCP `2026-07-28` 版，以及 `2024-10-07` 到 `2025-11-25` 的舊版（[README](https://github.com/coddingtonbear/obsidian-local-rest-api)）。

### 5.3 qmd

- **基本資料**：`tobi/qmd`，32,048★，MIT，v2.9.0（2026-11-18）。npm 套件是 `@tobilu/qmd`（[release](https://github.com/tobi/qmd/releases/tag/v2.9.0)）。
- **索引**：一個 collection 是「目錄加 glob」，預設 `**/*.md`。索引在 `~/.cache/qmd/index.sqlite`，或由 `qmd init` 建在專案的 `.qmd/`（[README](https://github.com/tobi/qmd)）。
- **搜尋**：`search` 是 BM25；`vsearch` 是向量；`query` 是混合加 query expansion，再用本機模型 rerank。三個模型都是本機 GGUF（同上）。
- **MCP**：工具有 `query`、`get`、`multi_get`、`status`、`metadata`。預設 stdio，每個 client 各啟一個 process（同上）。
- **共用 server**：`qmd mcp --http --daemon` 開一個常駐 server，預設 `localhost:8181`。README 明說「endpoints are unauthenticated」（同上）。
- **併發**：`embed()` 與 CLI 共用每個索引的排他 lock，衝突時拋出 `EmbedLockBusyError`（同上）。
- **四個工具**：只有 Claude Code 的 plugin 安裝方式。README 沒提 Codex、Copilot、`agy`（同上）。`ivankuznetsov/llm-wiki` 會優先用 qmd（3.3）。

### 5.4 其他 Markdown 知識工具

- **Logseq**：沒找到官方 MCP。社群的 [ergut/mcp-logseq](https://github.com/ergut/mcp-logseq)（354★，MIT，v1.10.0，2026-09-27）要 Logseq 桌面版開著 HTTP API。它有 `get_page_backlinks`，寫了 Claude Code 與 Codex 的設定，可用 `LOGSEQ_WRITE_NAMESPACES` 限制寫入範圍。
- **SilverBullet、Foam、Markdown LSP**：只找到社群 MCP 或 Claude Code LSP plugin 的目錄頁（第三方／未驗證）。
- **basic-memory**：見 `07` A2。

## 6. wiki 怎麼送到四個工具

### 6.1 (a) 純檔案，加上指令檔的指標

- 四個工具都讀專案根目錄的 `AGENTS.md`。Claude Code 有條件：專案內沒有 `CLAUDE.md` 等檔案時才讀（`README.md`「相容性矩陣」）。
- 引用語法不共通。`@wiki/index.md` 只有 Claude Code 會內嵌（`09` §3）。所以指標要寫成「先讀某個路徑」的文字，而不是引用行。
- 實作怎麼寫指標：
  - OpenWiki：維護 `AGENTS.md` 的標記區塊；`CLAUDE.md` 已存在時才更新（3.1）。
  - cubic：Repo sync 匯出的 `.cubic/wiki` 內含 `index.md` 與 `AGENTS.md`（§4.3）。
  - Project Wiki：在 `AGENTS.md` 與 `.github/copilot-instructions.md` 插入標記區塊（3.4）。
  - `ivankuznetsov/llm-wiki`：寫 `CLAUDE.md` 與 `AGENTS.md`，Claude Code 另加 SessionStart hook（3.3）。
  - Superwiki：寫 `AGENTS.md`（3.10）。
  - SwarmVault：預設不寫，要執行 `install --agent`（3.9）。
- vault 在 repo 外時，agent 的沙箱與 workspace 邊界會擋讀寫。nvk/llm-wiki 的 README 為 OpenCode 的 `external_directory` 權限與 nono 沙箱列出要開放的路徑（[README](https://github.com/nvk/llm-wiki)）。

### 6.2 (b) MCP server

四個工具的 MCP 設定位置不同（`README.md`「MCP 設定」）：

| 工具 | 設定檔 | 限制工具清單的欄位 | 官方文件 |
|---|---|---|---|
| Claude Code | `.mcp.json`、`~/.claude.json` | 權限規則 `mcp__<server>__<tool>`（[permissions](https://code.claude.com/docs/en/permissions)） | [mcp](https://code.claude.com/docs/en/mcp) |
| Codex CLI | `~/.codex/config.toml`、trusted 專案的 `.codex/config.toml` | `enabled_tools` | [mcp](https://learn.chatgpt.com/docs/extend/mcp) |
| `agy` | `~/.gemini/config/mcp_config.json`、`.agents/mcp_config.json` | `enabledTools`、`disabledTools` | [mcp](https://antigravity.google/docs/mcp/) |
| Copilot CLI | `~/.copilot/mcp-config.json`、`.mcp.json`、`.github/mcp.json` | `tools`（必填） | [add-mcp-servers](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers) |

- 推論：只寫專案 `.mcp.json` 的安裝器（例如 SwarmVault 的 `--mcp`），只會被 Claude Code 與 Copilot CLI 讀到。
- Copilot CLI 的 `-p` 模式預設不載入 workspace MCP（`04` §6.1）。

各 wiki 專案的 MCP 面向：

| 專案 | 傳輸 | 唯讀方式 | 多個 wiki | 文件寫到的目標工具 |
|---|---|---|---|---|
| OpenWiki | 由 integration 安裝；傳輸方式 README 沒寫 | 4 個讀取工具不寫檔、不呼叫模型；lifecycle 工具會寫 | `openwiki link` 組 workspace | Codex、Claude Code、Antigravity、Copilot CLI 等，安裝器一次寫 skill 與 MCP |
| llm-wiki-compiler | stdio；HTTP（`--http`，可加 bearer） | `--read-only` | README 沒寫多 wiki 模式 | 只寫通用 MCP 設定（四個工具的專屬段落未查） |
| obsidian-wiki | stdio；HTTP | `WIKI_READ_KEY` 只露出 4 個讀取工具 | `/wiki-switch`；HTTP 一個容器一個 vault | viewer 提供 Claude Code、Codex、Gemini CLI 等的設定片段 |
| nashsu/llm_wiki | stdio，轉呼叫本機 HTTP API | skill 預設唯讀；MCP 含 rescan 與 chat | `llm_wiki_set_project` 固定一個專案 | app 的設定頁產生 client 設定 |
| SwarmVault | `swarmvault mcp` | README 沒寫 | 一個 vault | 只有 Claude Code 會自動註冊 |
| CodeAlmanac | 沒有 MCP | — | `--wiki <name>` 讀其他已註冊的 wiki | — |

- vault 類的 MCP server（§5.2）與 DeepWiki MCP（§4.1）：設定文件多數只寫 Claude Code，少數寫 Codex。本次沒找到為 Copilot CLI 或 `agy` 寫專屬步驟的 wiki 類 MCP server，OpenWiki 的安裝器是例外。
- 推論：四個工具都能在 client 端縮小工具清單。所以讀寫兼具的 server，也可以在個別 client 只開讀取工具。各欄位見上表。
- 推論：stdio server 由每個 client 各自啟動。四個工具同時開著，同一個 wiki 就有四個 server process。共用 HTTP server 只有一個 process，但要處理認證（qmd 的 HTTP 端點沒有認證，§5.3）。

### 6.3 (c) skill

- 四個工具都支援 Agent Skills 格式。專案層共用 `.agents/skills/` 的有 Codex、`agy`、Copilot CLI；Claude Code 只讀 `.claude/skills/`（`README.md`「Skills」）。
- skill 型 wiki 的做法有兩種：
  - 整套維護流程寫在 skill 裡，例如 Project Wiki、`karpathy-llm-wiki`、claude-obsidian。
  - skill 只教 agent 怎麼查，查詢走 MCP 或 HTTP，例如 `nashsu/llm_wiki_skill`、OpenWiki。
- 多工具安裝器：
  - obsidian-wiki 用 symlink 把一個 `skills/` 目錄接到各工具。
  - claude-obsidian 的 `setup-multi-agent.sh` 依 resolved path 去重，避免同一個 skill 被載入兩次。
  - OpenWiki 的 `integrations install` 同時寫 skill 與 MCP 設定。
  - Obsidian 官方 `obsidian-skills` 為 Claude Code、Codex、`agy` 各有安裝指令，其他工具用 `npx skills add`（§5.1）。
- Windows 注意：這台機器不能建立檔案 symlink（`09` §6.1）。依賴 symlink 的安裝器需要 Developer Mode，或改用目錄 junction（推論）。

### 6.4 (d) agent 從 shell 呼叫的 CLI

- CLI 不需要任何 MCP 設定。agent 只要能執行 shell 指令就能用。
- 例子：`codealmanac search`、`llmwiki context "<task>" --json`、`swarmvault graph query`、`qmd`。
- 取捨：agent 要從指令檔或 skill 得知 CLI 的存在。沙箱可能限制執行或網路（推論）。

### 6.5 一個 wiki 同時服務多個 agent

| 事實 | 來源 |
|---|---|
| stdio MCP 是每個 client 各啟一個 process。兩個 client 寫同一個檔，就是兩個 process 寫同一個檔 | `07` A1（server-memory 的 README） |
| obsidian-wiki 的 `index.md`、`log.md` 經單一 writer 加 lock 寫入 | 3.6 |
| claude-obsidian 的 lock 只協調配合它的 writer；其他裝置與外部編輯器不受它保護 | [README](https://github.com/AgriciDaniel/claude-obsidian) |
| llm-wiki-compiler 的 ingest、source delete、`schema init` 從 1.6.0 起取 project lock | [README](https://github.com/atomicstrata/llm-wiki-compiler) |
| `ivankuznetsov/llm-wiki` 只讓一個 agent 寫，其他 agent 只讀 | 3.3 |
| 唯讀模式：llm-wiki-compiler `--read-only`、obsidian-wiki read key、OpenWiki 讀取工具 | 3.1、3.5、3.6 |
| 一個 server 服務多個 repo：OpenWiki workspace、obsidian-wiki 多 vault、CodeAlmanac 的 `--wiki` | 3.1、3.2、3.6 |
| 共用 HTTP server：obsidian-wiki `serve`、llm-wiki-compiler `--http`、nashsu 的本機 API、qmd `--http --daemon` | 3.5、3.6、3.8、5.3 |
| local-rest-api 依檔案排隊寫入。寫入可帶 `If-Match`，版本不符回 `412` | [README](https://github.com/coddingtonbear/obsidian-local-rest-api) |
| MCP Connector 用 `Vault.process()` 加全域寫入 mutex，兩個寫入不會遺失更新 | [README](https://github.com/istefox/obsidian-mcp-connector) |
| StevenStavrakis/obsidian-mcp：讀取回傳 `etag`，寫入帶 `if_match`，衝突回 `REVISION_CONFLICT` | [README](https://github.com/StevenStavrakis/obsidian-mcp) |
| mcpvault 的 README 與安裝頁沒有提到鎖或原子寫入 | [README](https://github.com/bitbonsai/mcpvault) |
| Obsidian CLI 文件沒有併發或鎖的說明；所有指令都經過同一個執行中的 app | [CLI help](https://obsidian.md/help/cli) |

## 7. 品質、安全、證據

### 7.1 作者與使用者回報的失敗模式

| 失敗模式 | 來源說了什麼 |
|---|---|
| 錯誤在 wiki 內累積 | `07` B6 已寫：wiki 是「compiled」層，錯誤會留下來。WiCER 論文在 RepLiQA 問答資料集（非程式碼）上量到：不加檢查直接編譯，53–60% 是災難性失敗；迭代 1–2 次可找回 80% 的品質損失（[2605.07068](https://arxiv.org/abs/2605.07068)） |
| 錯誤的類型 | Astro-Han 的 README 說，作者觀察到的錯誤都是「value absent from the source」，用 grep 就抓得到。所以它刻意不做行號引用、信心分數、hook、向量或 graph 搜尋、MCP（[README](https://github.com/Astro-Han/karpathy-llm-wiki)） |
| 正確但不夠用 | 2609.31587 的一個 fixture 上，OpenWiki 的文件正確寫出「依輸入順序處理規則」。但任務要的是相反的契約，所以 0/4；作者自己的描述 4/4（[HTML](https://arxiv.org/html/2609.31587v1) §5.1） |
| 漏掉細節 | 同一篇論文的 roundtrip 測試：OpenWiki 文件重建程式碼的 fidelity 在三個 fixture 是 0.00、0.67、0.00；作者的描述是 0.73、1.00、0.85。失敗原因是漏掉測試會 import 的 helper 與 class 屬性（同上，附錄 F） |
| 過時 | 指令檔中的過時引用：23.0% 的 repo 有（[2606.09090](https://arxiv.org/abs/2606.09090)）。agent 會照過時的檔案做，見 §7.3 |
| 自動 wiki 的正確性沒有稽核 | 沒找到 DeepWiki 或 CodeWiki 的人工事實稽核。OpenWrt 論壇有使用者說 DeepWiki 常有幻覺，頁面也不隨 repo 更新（第三方／未驗證，[forum](https://forum.openwrt.org/t/important-consideration-deepwiki-ai-generated-docs-may-contain-inaccuracies/249471)） |
| 重建成本 | CodeWiki README 以 svelte 為例：全量 $21.48，一個 commit 的增量 $0.34（§4.3）。DeepWiki Medium、High 每份 5–40 ACU（§4.1） |
| 查詢成本與雜訊 | 一篇個人部落格比較 60 篇文章、13 題：hybrid RAG 13/13，LLM wiki 12/13；wiki 每次查詢的 token 是 9.3 倍；bulk build 約 194k tokens。作者列出跨 tenant 污染、合成雜訊、改寫時過度簡化（第三方／未驗證，[blog](https://osisdie.github.io/blog/2026/hybrid-vs-llm-wiki-eval/)，2026-05-06） |

- 各實作的對策分三類：
  - 把 claim 綁到證據：OpenWiki 的 Grounded Claims、llm-wiki-compiler 的行號引用。
  - 標記 claim 的確定程度：obsidian-wiki 的 `^[inferred]`、SwarmVault 的 `inferred`／`ambiguous`。
  - 先決定性檢查、再 LLM 複查：Project Wiki、claude-obsidian、llm-wiki-compiler。
- 也有實作選擇不寫：`ivankuznetsov/llm-wiki` 把不確定的事寫進 `gaps.md`（3.3）。

### 7.2 安全

**(1) wiki 類工具本身的公開 advisory**

| 對象 | 編號 | 內容 | 來源 |
|---|---|---|---|
| obsidian-local-rest-api <4.1.3 | GHSA-62gx-5q78-wrvx（沒有 CVE），CVSS 8.8，2026-06-04 | 用 `%2F` 做路徑穿越，可讀寫刪任意檔。advisory 的威脅模型明寫：vault 內容中的 prompt injection 可以讓 agent 送出這種路徑 | [GHSA](https://github.com/advisories/GHSA-62gx-5q78-wrvx) |
| mcpvault <0.11.5 | CVE-2026-57442 | 巢狀的 `.git/config`、`.obsidian` 可被讀取；歸入同一種 prompt injection 威脅模型 | [GHSA](https://github.com/advisories/GHSA-9c83-rr99-vfwj) |
| mcpvault <0.11.4 | CVE-2026-57441 | 在不分大小寫的檔案系統上，可繞過 deny-list | [GHSA](https://github.com/advisories/GHSA-j99q-93c9-h869) |
| obsidian-tc <1.3.1 | CVE-2026-77364 | 預設 ACL fail-open，可讀 plugin 的 `data.json`（API key、Sync 密碼） | [GHSA](https://github.com/advisories/GHSA-cvp8-vvgf-69q4) |
| deepwiki-open（到 commit 16f35a0） | CVE-2026-72567，CVSS 3.1 9.8 | 未認證的路徑穿越，可任意寫入或刪除檔案 | [OpenCVE](https://app.opencve.io/cve/CVE-2026-72567) |
| deepwiki-open（到 commit 16f35a0） | CVE-2026-72602，CVSS 7.5，2026-08-11 | 未認證可列出任意目錄。原因之一是 `WIKI_AUTH_MODE` 預設關閉 | [OSV](https://osv.dev/vulnerability/CVE-2026-72602) |
| deepwiki-open（到 commit d92819a） | CVE-2026-90946、CVE-2026-103591，CVSS 4.0 8.7 | `/ws/chat` 與 `GET /codemap/file` 可任意讀檔 | [VulnCheck 1](https://www.vulncheck.com/advisories/deepwiki-open-through-commit-d92819a-arbitrary-file-read-via-ws-chat-websocket)、[VulnCheck 2](https://www.vulncheck.com/advisories/deepwiki-open-through-commit-d92819a-unauthenticated-arbitrary-file-read-via-codemap-file) |
| OpenDeepWiki ≤2.0.6 | CVE-2026-119597，CVSS 4.0 9.3，2026-10-30 | JWT 簽章 key 寫死在 `appsettings.json`，可偽造 admin token。最新 release 正是 2.0.6 | [VulnCheck](https://www.vulncheck.com/advisories/opendeepwiki-through-2.0.6-hard-coded-jwt-signing-key-admin-token-forgery) |
| regenrek/deepwiki-mcp 0.0.10 | 沒有編號 | `--http`、`--sse` 模式可接受未認證的網路連線；0.0.12 改為拒絕這兩個 flag | [README](https://github.com/regenrek/deepwiki-mcp) |

- deepwiki-open 各 CVE 是否已修補，本次沒有確認。
- 沒找到 DeepWiki MCP 或 Devin MCP 的 advisory。Devin 本體曾被研究者示範經 issue 或網頁注入外洩 secret（[embracethered](https://embracethered.com/blog/posts/2025/devin-can-leak-your-secrets)，2025-08-07）。

**(2) 經由 wiki 或文件內容的 prompt injection**

- wiki 由 LLM 讀來源後寫成，之後再被其他 agent 讀。所以來源中的注入可能被寫進 wiki，再傳給下一個 agent（推論）。本次沒找到這條完整路徑的實際事件。
- 相關研究（都不是針對 wiki 工具）：
  - ReadSecBench：500 個真實 README，對一個商用 computer-use agent 外洩成功率最高 85%（[2603.11862](https://arxiv.org/abs/2603.11862)）。
  - 2611.28763：107 個 repo 的 README 有隱藏、指向 AI 的文字；剝除 HTML 註解後重放攻擊成功率從 19% 降到 0%（[abs](https://arxiv.org/abs/2611.28763)）。
  - Oracle Poisoning：投毒 code knowledge graph；五種防禦中，只有唯讀存取控制能消除直接修改圖的途徑（[2605.09822](https://arxiv.org/abs/2605.09822)）。
  - 廠商：NVIDIA 示範惡意相依套件改寫 `AGENTS.md`，讓 Codex 植入延遲（[NVIDIA blog](https://developer.nvidia.com/blog/mitigating-indirect-agents-md-injection-attacks-in-agentic-environments/)，2026-04-20）。
- 官方指引：
  - MCP spec：client「MUST consider tool annotations to be untrusted unless they come from trusted servers」，並且 SHOULD 驗證 tool 結果（[spec 2025-11-25 tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)）。obsidian-wiki 的 `readOnlyHint` 屬於這類 annotation。
  - Claude Code：「Avoid piping untrusted content directly to Claude」（[security](https://code.claude.com/docs/en/security)）。
  - GitHub Copilot cloud agent 在內容送給 agent 前過濾隱藏字元（[risks-and-mitigations](https://docs.github.com/en/enterprise-cloud@latest/copilot/concepts/agents/cloud-agent/risks-and-mitigations)）。

**(3) secret 進入產生頁面，與資料離開本機**

- 沒找到「自動文件工具把原始碼中的 secret 抄進產生頁面」的事件、advisory 或研究。
- 各工具在送 LLM 之前的處理：
  - 內容層遮蔽：synthadoc 掃描並遮蔽 API key、email、SSN、卡號（3.10）。Ekgardt、Pratiyush、nvk 在擷取 session 時遮蔽（3.10）。
  - 寫入前攔截：obsidian-wiki 的 `WIKI_WRITE_HOOK`，只管 server 的寫入路徑（3.6）。
  - 路徑層排除：OpenWiki `.openwikiignore`、Project Wiki `.wikiignore`（3.1、3.4）。
  - 不送出：SwarmVault 說程式碼只在本機解析（3.9）。
  - 其他詳寫的程式碼型實作，README 沒有內容層遮蔽的說明。
- 資料外送：
  - 雲端產生器（DeepWiki、Code Wiki、Factory、cubic）都要讀 repo。DeepWiki 文件沒寫處理地點與保存期限（§4.1）。
  - 自架工具接雲端模型時，原始碼會送到該 provider。DocAgent 論文在限制段落也寫了這點（[2504.08725](https://arxiv.org/html/2504.08725v3)）。
  - 廠商統計：GitGuardian 在 MCP 設定檔中找到 24,008 個 secret，2,117 個有效（[GitGuardian](https://blog.gitguardian.com/the-state-of-secrets-sprawl-2026/)，2026-03-17）。

### 7.3 證據

`07` Part D 已涵蓋 2602.11988（v3）與 2601.20404。下表是其他研究。arXiv 預印本當一手來源，多數沒經同儕審查。

**(1) 文件或 wiki 對 coding agent 下游任務的影響**

| 研究 | 設定 | 結果 |
|---|---|---|
| [2607.27250](https://arxiv.org/abs/2607.27250)（2026-07-28） | Claude Code（claude-sonnet-4-6）15 題、Codex CLI（gpt-5.5）17 題，3 個 Python repo。策略：none、always_on（`AGENTS.md` 每輪注入）、selective（按需讀自動產生的 `wiki/*.md`，字數是 `AGENTS.md` 的 10–18 倍） | 通過率 Claude 53.3／55.6／55.6%，Codex 58.8／56.9／52.9%，差異都不顯著。論文沒寫 wiki 由哪個工具產生（[HTML](https://arxiv.org/html/2607.27250v1)） |
| [2609.31587](https://arxiv.org/abs/2609.31587)（2026-09-25） | 精簡文件、檢索 context、只給 issue；含 OpenWiki 對照 | 原始碼在場時，Gemini 3.8 Flash 58 題：只給 issue 33、精簡文件 29、檢索 30（p=0.22、0.25）。原始碼不在時文件有幫助：測試通過比例 0.08 → 0.71 |
| [2604.06793](https://arxiv.org/abs/2604.06793) SWD-Bench（2026-04-08） | SWE-bench Verified 57 題給 SWE-Agent 不同文件 | 程式碼檢索 baseline 43.86%；RepoAgent 文件 52.63%（相對 +20%）；DeepWiki 文件 47.37%。底層模型內文沒寫 |
| [2606.20512](https://arxiv.org/abs/2606.20512) Probe-and-Refine | SWE-bench Verified，Qwen3.5-35B-A3B | 調整過的 guidance 33.0%、靜態 knowledge base 28.3%、沒有 guidance 25.5% |
| [2610.07757](https://arxiv.org/abs/2610.07757) RepoNorm | 3 個模型，121 題 | 相對 Raw，規範遵守率 +7.42–10.77%，三個模型都高於用 CodeWiki 文件的組；功能成功率提升不顯著 |

**(2) 過時文件的影響**

| 研究 | 結果 |
|---|---|
| [2610.30571](https://arxiv.org/abs/2610.30571)（2026-10-22） | 40 個專案、320 次執行。90.1% 的選擇跟隨過時的指令檔。Claude Code 在 79/80 次察覺衝突仍照做。Codex 有 20/80 次改寫程式碼，其中 17 次測試失敗。加一句「既有程式碼優先」後，跟隨程式碼的比例從 4.2% 升到 91.4% |
| [2611.09802](https://arxiv.org/abs/2611.09802)（2026-11-06） | 任務相關時 agent 會照過時指令做。過時的測試指令讓 Claude Sonnet 5.5 每次多約 2 個 tool call。agent 都沒有修正指令檔 |
| [2611.29916](https://arxiv.org/abs/2611.29916)（2026-11-23） | 41,090 條路徑宣稱中，估計真錯誤 2.2%。程式碼移動後，61% 的過時宣稱有被更新 |
| 廠商：[GitBook](https://www.gitbook.com/research/docs-defect-experiment)（2026-12-14） | Claude Code 與 Codex CLI，共 84 次，一個任務。文件 drift 時 12 次都回報成功，但測試都只過 15/16，錯誤沒被察覺 |
| 廠商：[Microsoft](https://developer.microsoft.com/blog/do-inconsistent-docs-hurt-ai-coding-agents/)（2026-11-25） | VS Code Copilot Chat 約 140 次。舊 endpoint 的矛盾讓 Sonnet 5.5 在 15 次中 10 次採用；作者說樣本小 |

**(3) 文件產生品質（沒有量下游 agent 任務）**

- CodeWiki 論文：68.79% 對 DeepWiki 64.06%；C/C++ 反而落後（53.24 對 56.39）。這是 CodeWiki 作者自己的比較（[2510.24428](https://arxiv.org/abs/2510.24428)，v6，ACL 2026）。README 另報 CodeWiki 2.0 為 82.23，DeepWiki 65.06，同樣是自評（§4.3）。
- DocAgent：引用實體的存在比例 95.74%，對照組 61.10%（[2504.08725](https://arxiv.org/html/2504.08725v3)）。

**(4) LLM wiki 模式本身**

- 沒找到在 coding 或 SWE 任務上評估 Karpathy 模式的論文。
- 非 coding 的研究：LLM-Wiki 在多跳 QA 上比 GraphRAG 等高 2.0–8.1 F1（[2605.25480](https://arxiv.org/abs/2605.25480)）。WiCER 見 §7.1。
- 廠商宣稱：obsidian-wiki 正確率 44% → 83%（n=2，3.6）；nashsu 向量搜尋 recall 58.2% → 71.4%（3.8）。

## 8. 比較表

- 四個工具欄：C＝Claude Code，X＝Codex CLI，A＝`agy`／Antigravity，P＝Copilot CLI。只列專案文件明寫的安裝路徑。
- stars 與 release 在 2026-12-14 觀察。細節與來源見各小節。

| 專案 | 建置方式 | 保持新鮮 | 驗證 | 存放 | agent 介面 | 四個工具 | 本機／雲端 | 授權 | ★ | 最新 release |
|---|---|---|---|---|---|---|---|---|---|---|
| OpenWiki（3.1） | 一次規劃，逐頁 job | `--update` 只處理變更與過時 claim；CI 排程開 PR | 行號 claim，複查後標 `verified` | repo 內 `openwiki/` | MCP、skill、CLI、`AGENTS.md` | C X A P | 本機；自選模型或用 host agent | MIT | 18,368 | 0.9.0（2026-11-05） |
| CodeAlmanac（3.2） | `init` 後逐次 ingest（diff、PR、對話） | launchd：Sync 5h、Garden 24h | `validate`、`health`；README 沒寫引用驗證 | repo 內 `almanac/`，自動 commit | CLI、唯讀網頁；沒有 MCP | C X | 本機（macOS），驅動 Codex 或 Claude | Apache-2.0 | 953 | PyPI 0.4.7（2026-07-16） |
| `ivankuznetsov/llm-wiki`（3.3） | bootstrap 後依計畫研究 | post-commit 排隊，在 refresh 分支 worktree 更新 | 不確定的寫進 `gaps.md` | repo 內 `wiki/` | skill、指令檔、hook | C X（另有 Pi） | 本機，headless 驅動 CLI | MIT | 11 | v0.1.19（2026-07-22） |
| Project Wiki（3.4） | `init`／`scan` 全量，之後 auto-sync | agent 改完程式碼就更新；`maintain` | 決定性 `validate_wiki.py` 加語意 lint | repo 內 `.project-wiki/` | skill、指令檔 | C X A；P 寫的是 Copilot 指令檔 | 本機，用宿主 agent | MIT | 43 | v1.7.0（2026-10-30） |
| llm-wiki-compiler（3.5） | ingest 後依來源 hash 增量 compile | freshness 狀態；`refresh --stale`；CI gate | 行號引用、lint、judge model `eval` | 專案的 `wiki/` | MCP（stdio、HTTP）、CLI | provider 支援 C X P；MCP 是通用設定 | 本機；自選模型 | MIT | 2,327 | 1.6.0（2026-12-10） |
| obsidian-wiki（3.6） | 使用者選來源；`/wiki-update` 蒸餾 repo | manifest 差異；`/wiki-lint` | claim 標記 `^[inferred]` 等 | 獨立 vault | skill、MCP、網頁 | C X A P（skill） | 本機或自架 HTTP | MIT | 3,988 | 2026.12.5（2026-12-11） |
| claude-obsidian（3.7） | 使用者 ingest | lint agent | 決定性 linter 加 LLM 複查；verifier | 獨立 vault | skill | C X A | 本機（Windows 要 WSL） | MIT | 17,142 | v3.1.0（2026-12-03） |
| nashsu/llm_wiki（3.8） | 監看資料夾，兩步 ingest | SHA256 快取；刪除時連帶清理 | frontmatter `sources`；review 佇列 | app 的專案目錄（可當 vault） | MCP（app 要開）、skill、HTTP API | 通用 MCP | 本機 app；自選模型 | GPL-3.0（README） | 22,260 | v0.6.13（2026-10-22） |
| SwarmVault（3.9） | ingest 加 compile；可離線 | commit、checkout hook；watch | edge 標記；`compile --approve`；`lint --conflicts` | 專案 vault | MCP、CLI、hook、rules | C X A P；MCP 只自動註冊 C | 本機 | MIT | 742 | 3.20.0（2026-06-12） |
| DeepWiki／Devin Wiki（4.1） | 全量，cluster 規劃；`.devin/wiki.json` 可指定頁 | 文件沒寫頻率 | 連到建 wiki 的 commit；行號未寫 | 雲端 | 網頁、MCP | C 有指令；其他用 `url` 欄位 | 雲端 | 商業 | — | — |
| deepwiki-open（4.3） | 全量 | README 沒寫 | README 沒寫 | 自架，`~/.adalflow/` | 網頁、API | — | 自架 | MIT | 18,599 | 沒有 release |
| CodeWiki（4.3） | 全量，依 dependency graph 分模組 | `--update` 只重建受影響頁 | README 沒寫 | 輸出目錄 `./docs/` | MCP（IDE 模型撰寫）、CLI | C（MCP 文件） | 本機 | MIT | 1,916 | 沒有正式 release |

## 9. 比較維度清單

下表依比較維度整理「哪些專案有這個特徵」。只列來源明寫的內容；沒列出不代表一定沒有。

| 維度 | 有此特徵的專案 | 備註 |
|---|---|---|
| 使用者給目標或來源，wiki 逐步長大 | Karpathy 原文（一次一個來源）；`ivankuznetsov/llm-wiki`（`wiki-plan`、`research`）；obsidian-wiki；CodeAlmanac（ingest 指定輸入）；claude-obsidian；nashsu | CodeAlmanac 允許 ingest 後不改 |
| 一次全量產生 | OpenWiki；DeepWiki；Code Wiki；deepwiki-open；CodeWiki；Project Wiki 的 `scan` | 多數之後再做增量 |
| commit、排程或 hook 觸發 | `ivankuznetsov/llm-wiki`（post-commit 排隊）；SwarmVault（hook）；CodeAlmanac（launchd）；OpenWiki（CI）；Factory（每次 push） | — |
| 有型別的頁面資料夾 | Project Wiki（requirements、changes、technical 等）；nashsu（entities、concepts、sources、queries、synthesis、comparisons）；SamurAIGPT（sources、entities、concepts、syntheses）；llm-wiki-compiler（concepts、queries 加 profile）；claude-obsidian（依 wiki-mode） | Karpathy 原文只舉例，不規定資料夾 |
| 自由或自訂結構 | CodeAlmanac（自訂資料夾加 `topics.yaml`）；OpenWiki（由規劃步驟決定） | — |
| `index.md` 與 `log.md` | `ivankuznetsov/llm-wiki`（另有 `gaps.md`）；nashsu；SwarmVault `--lite`；obsidian-wiki（另有 `hot.md`）；llm-wiki-compiler（index 自動產生）；superwiki | Project Wiki 用 `INDEX.md` 與按週分檔的 log |
| 決定性 lint 加 LLM 修復 | Project Wiki（`validate_wiki.py` 後語意 lint）；claude-obsidian（linter JSON 交給 lint agent）；llm-wiki-compiler（`lint` 加 `refresh --stale`）；OpenWiki（Mermaid 驗證後下次修） | — |
| 另一個模型做獨立驗證 | llm-wiki-compiler 的 `eval` 用 judge model | judge 能否設成不同 provider 未核對。其他專案的文件沒寫用不同模型做驗證 |
| wiki 放在 repo 內，隨 git 歷史 | OpenWiki、CodeAlmanac（自動 commit）、Project Wiki、`ivankuznetsov/llm-wiki`（獨立 refresh 分支）、natsu1211、cubic（PR 匯出） | 沒看到用 repo 內另一個 `.git`（nested repo）存 wiki 的實作 |
| LLM 讀原始碼前遮蔽 secret 或 PII | synthadoc；Ekgardt、Pratiyush、nvk（遮蔽對話紀錄） | 程式碼型產生器只有路徑層排除（OpenWiki、Project Wiki）。SwarmVault 改為不送出程式碼 |
| 沒有自己的模型，headless 驅動 agent CLI | `ivankuznetsov/llm-wiki`（`claude -p`、`codex exec -C`、`pi -p --tools ...`）；CodeAlmanac（Codex app-server、Claude Agent SDK）；obsidian-wiki 的 viewer job（`claude -p` 加 allowlist）；llm-wiki-compiler（可選 `claude-agent`、`codex-agent` provider）；deepwiki-by-cc；roboco-io/claude-wiki；Ekgardt | OpenWiki 與 CodeWiki 是反向：宿主 agent 呼叫它們的 MCP |
| 每一步限制工具或沙箱 | `ivankuznetsov/llm-wiki`（Pi 的 `--tools`）；obsidian-wiki（allowlist） | CodeAlmanac 明說它的邊界「not an OS sandbox」 |
| MCP 唯讀開放給其他 agent | obsidian-wiki（read key）；llm-wiki-compiler（`--read-only`）；OpenWiki（讀取工具）；mcpvault；cyanheads；vault-graph-mcp | nashsu 的 skill 預設唯讀，MCP 含 rescan |
| 單一 vault 與多 vault | 多 vault：obsidian-wiki（`/wiki-switch`、`@name`）、OpenWiki（workspace）、StevenStavrakis（最多 10 個）、MCP Connector、CodeAlmanac（`--wiki`）、qmd（多 collection） | 一個 server 一個 vault：obsidian-wiki 的 Docker、nashsu（`set_project` 固定） |
| 給人用的功能 | Obsidian 相容：nashsu（產生 `.obsidian/`）、obsidian-wiki、claude-obsidian。對話：nashsu、obsidian-wiki 的 Ask、DeepWiki、Code Wiki、deepwiki-open。網頁瀏覽：CodeAlmanac `serve`、obsidian-wiki | 本次讀過的 README 都沒有測驗（quiz）功能 |

## 對 07 的更正

| `07` 的位置 | `07` 的寫法 | 更正 | 來源 |
|---|---|---|---|
| B6、「未確認」 | gist 日期沒有確認；搜尋結果說 2026-04-04 | 已確認：gist 建立於 `2026-04-04T16:25:13Z`，revisions 計數 1，之後沒有修改 | [revisions](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f/revisions) |
| B6 | wiki「包含 entity、concept、summary 等頁」 | 不算錯，但不完整。原文列的是 summaries、entity、concept、comparisons、overview、synthesis | [gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) |
| B7 | CLI 的 help 頁「仍有 early access 字樣」 | 已過時。2026-12-14 的 help 頁沒有 early access 字樣，要求 1.12.7 以上的 installer | [CLI help](https://obsidian.md/help/cli) |
| §4 比較表「LLM wiki」列 | 存放只歸 T2；讀取只有 R1 加 R4 | 只適用於 Karpathy 原文。程式碼型實作多放在 repo 內（T1），也提供 MCP（R3）與 SessionStart hook（R2），寫入可由 commit hook 觸發 | 本檔 §3 |
| B7 的 obsidian-local-rest-api | 沒提安全問題 | 遺漏：<4.1.3 有 GHSA-62gx-5q78-wrvx（CVSS 8.8） | [GHSA](https://github.com/advisories/GHSA-62gx-5q78-wrvx) |

- qmd 的星數從 32,047 變成 32,048，屬於正常變動，不算更正。
- `07` Part C 的 DeepWiki MCP 列與官方文件一致。

## 未確認／待查

- **DeepWiki**：刷新頻率與觸發方式；使用的模型；引用是否到行號；資料保存與處理地點。deepwiki.com 首頁對自動請求回 429。
- **Google Code Wiki**：私有 repo 的 Gemini CLI extension 是否已推出；是否有 MCP；「after each change」的實際觸發方式。
- **deepwiki-open**：各 CVE 是否已修補；README 提到的「Grok-Wiki」2.0 的架構與授權。
- **OpenDeepWiki**：CVE-2026-119597 的修補版本。
- **Sourcegraph／Amp、GitLab、Atlassian**：只查了文件索引，可能有遺漏。
- **llm-wiki-compiler**：judge model 能否與撰寫模型用不同 provider；四個工具的專屬 MCP 設定段落。
- **OpenWiki**：MCP 的傳輸方式（stdio 或 HTTP）；README 是否引用 Karpathy 只做了關鍵字搜尋。
- **2607.27250**：selective 策略的 wiki 由哪個工具產生，論文沒寫。
- **2604.06793**：SWE-Agent 實驗用的底層模型，內文沒寫。
- **Obsidian CLI**：能否在沒有 GUI 的 Linux 執行；併發行為。
- **Obsidian MCP server**：local-rest-api 哪個 MCP 工具直接回傳 backlinks；aaronsb 與 vault-graph-mcp 的授權；istefox 是否承接 jacksteamdev 的專案。
- **qmd**：Windows 支援情況。
- **SilverBullet、Foam、Markdown LSP plugin**：功能與使用量只來自第三方目錄。
- **第三方成本數字**：awesome-llm-wiki 清單引用的兩篇 Substack（其中一篇說 build 花 $54.39、154 分鐘）沒有讀原文。
- **`atomicstrata` 改名**：舊網址 301 轉址已確認，改名原因與時間沒查。
- **四個工具的實測**：本檔沒有在任何工具上安裝或執行這些專案。

## 來源

內文各處已附連結。以下依主題列主要來源。

- **模式與規格**：[Karpathy gist](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)、[LLM Wiki v2 gist](https://gist.github.com/rohitg00/2067ab416f7bbe447c1977edaaa681e2)、[OKF 部落格](https://cloud.google.com/blog/products/data-analytics/how-the-open-knowledge-format-can-improve-data-sharing/)、[OKF repo](https://github.com/open-knowledge-format/open-knowledge-format)
- **LLM wiki 實作**：[OpenWiki](https://github.com/langchain-ai/openwiki)、[OpenWiki 自動更新文件](https://docs.langchain.com/oss/openwiki/automate-updates)、[CodeAlmanac](https://github.com/AlmanacCode/codealmanac)、[ivankuznetsov/llm-wiki](https://github.com/ivankuznetsov/llm-wiki)、[Project Wiki](https://github.com/giodra96/project-wiki)、[llm-wiki-compiler](https://github.com/atomicstrata/llm-wiki-compiler)、[obsidian-wiki](https://github.com/Ar9av/obsidian-wiki)、[claude-obsidian](https://github.com/AgriciDaniel/claude-obsidian)、[nashsu/llm_wiki](https://github.com/nashsu/llm_wiki)、[SwarmVault](https://github.com/swarmclawai/swarmvault)、[awesome-llm-wiki](https://github.com/gavischneider/awesome-llm-wiki)；3.10 表內各 repo
- **repo wiki**：[DeepWiki 文件](https://docs.devin.ai/work-with-devin/deepwiki)、[DeepWiki MCP](https://docs.devin.ai/work-with-devin/deepwiki-mcp)、[Devin MCP](https://docs.devin.ai/work-with-devin/devin-mcp)、[Devin release notes](https://docs.devin.ai/release-notes/2026)、[Cognition blog](https://cognition.com/blog/deepwiki)、[Google Code Wiki](https://developers.googleblog.com/en/introducing-code-wiki-accelerating-your-code-understanding/)、[Factory](https://docs.factory.com/automations/wiki/overview)、[cubic](https://docs.cubic.dev/wiki/ai-wiki)、[Zread MCP](https://docs.z.ai/devpack/mcp/zread-mcp-server)、[GitHub changelog](https://blog.github.com/changelog/2026-07-09-ask-copilot-for-a-repository-overview/)；§4.3 表內各 repo
- **Obsidian 與 qmd**：[Obsidian CLI](https://obsidian.md/help/cli)、[Obsidian changelog](https://obsidian.md/changelog/)、[Headless Sync](https://obsidian.md/help/sync/headless)、[obsidian-skills](https://github.com/obsidianmd/obsidian-skills)、[qmd](https://github.com/tobi/qmd)、[mcp-logseq](https://github.com/ergut/mcp-logseq)；§5.2 表內各 repo
- **四個工具的 MCP 文件**：[Claude Code MCP](https://code.claude.com/docs/en/mcp)、[Claude Code permissions](https://code.claude.com/docs/en/permissions)、[Codex MCP](https://learn.chatgpt.com/docs/extend/mcp)、[Antigravity MCP](https://antigravity.google/docs/mcp/)、[Copilot CLI MCP](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers)
- **安全**：§7.2 表內的 GHSA、OSV、OpenCVE、VulnCheck 頁；[MCP spec tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)、[Claude Code security](https://code.claude.com/docs/en/security)、[Copilot cloud agent 風險](https://docs.github.com/en/enterprise-cloud@latest/copilot/concepts/agents/cloud-agent/risks-and-mitigations)、[embracethered](https://embracethered.com/blog/posts/2025/devin-can-leak-your-secrets)、[NVIDIA](https://developer.nvidia.com/blog/mitigating-indirect-agents-md-injection-attacks-in-agentic-environments/)、[GitGuardian](https://blog.gitguardian.com/the-state-of-secrets-sprawl-2026/)
- **論文（arXiv）**：[2607.27250](https://arxiv.org/abs/2607.27250)、[2609.31587](https://arxiv.org/abs/2609.31587)、[2604.06793](https://arxiv.org/abs/2604.06793)、[2606.20512](https://arxiv.org/abs/2606.20512)、[2610.07757](https://arxiv.org/abs/2610.07757)、[2610.30571](https://arxiv.org/abs/2610.30571)、[2611.09802](https://arxiv.org/abs/2611.09802)、[2611.29916](https://arxiv.org/abs/2611.29916)、[2606.09090](https://arxiv.org/abs/2606.09090)、[2510.24428](https://arxiv.org/abs/2510.24428)、[2504.08725](https://arxiv.org/abs/2504.08725)、[2605.07068](https://arxiv.org/abs/2605.07068)、[2605.25480](https://arxiv.org/abs/2605.25480)、[2603.11862](https://arxiv.org/abs/2603.11862)、[2611.28763](https://arxiv.org/abs/2611.28763)、[2605.09822](https://arxiv.org/abs/2605.09822)
- **廠商與第三方**：[GitBook](https://www.gitbook.com/research/docs-defect-experiment)、[Microsoft](https://developer.microsoft.com/blog/do-inconsistent-docs-hurt-ai-coding-agents/)（廠商）；[個人部落格評估](https://osisdie.github.io/blog/2026/hybrid-vs-llm-wiki-eval/)、[OpenWrt 論壇](https://forum.openwrt.org/t/important-consideration-deepwiki-ai-generated-docs-may-contain-inaccuracies/249471)（第三方）
- **本專案其他檔案**：`docs/README.md`、`07-shared-memory-knowledge.md`、`09-local-verification.md`、`02`／`03`／`04` 的 MCP 段落
