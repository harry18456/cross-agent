# 12 — codebus 本機紀錄：LLM wiki 加 MCP 的一個實作

- 日期：2026-12-14
- 對象：`D:/side_project/codebus`（使用者自己的專案）
- 範圍：它的 README、`docs/`、`openspec/specs/`、部分原始碼，以及這台機器的安裝狀態。
- 方法：全部唯讀。沒有修改 codebus 的任何檔案。沒有對外查詢。
- 用途：記錄 codebus 在這個研究中的位置。§9 的維度和 `10`、`11` 用的是同一組，之後可以直接對照。
- 本檔不含建議，也不做優劣比較。

標記的意思：

| 標記 | 依據 |
|---|---|
| 規格 | `openspec/specs/<名稱>/spec.md` |
| 文件 | `README.md`、`README.zh-TW.md`、`docs/` |
| 原始碼 | repo 內的 `.rs`、`Cargo.toml` |
| 本機 | 在這台機器執行指令看到的結果 |
| 實測 | 啟動 codebus 的執行檔，送出 MCP 請求後看到的結果 |

## 0. 重點

1. codebus 是 Karpathy「LLM Wiki」做法的一個實作。它自己沒有模型。它驅動已安裝的 agent CLI 讀 repo、寫 wiki。（文件）
2. wiki 是 `<repo>/.codebus/wiki/` 內的 Markdown。結構是 5 個類型資料夾，加上 `index.md` 與 `log.md`。（規格、本機）
3. `.codebus/` 是點開頭的目錄。母 repo 的 `.gitignore` 也忽略它。它有自己的 git 歷史。（規格、本機）
4. 所以預設的檔案搜尋掃不到 wiki。Claude Code 的 Grep 工具從 repo 根目錄搜尋時，沒有回傳 vault 內的任何頁面。（本機）
5. `codebus mcp` 是 stdio 的 MCP server。它唯讀，只開放 4 個工具。搜尋是關鍵字的子字串比對，不是語意搜尋。（規格、實測）
6. 一鍵註冊只涵蓋 Claude Code 與 Codex。規格沒有 `agy` 與 Copilot CLI。（規格）
7. 這台機器的註冊目前不能用。兩個 client 的註冊都指向一個不存在的執行檔。（本機）
8. 產生 wiki 的那一端支援 3 個 provider：Claude Code、Codex、MyCoder。`agy` 與 Copilot CLI 不在其中。（文件）

## 1. 讀了哪些資料

| 資料 | 讀的範圍 |
|---|---|
| `README.zh-TW.md` | 全文 |
| `README.md` | 「MCP server」一節 |
| `docs/codebus-ai-architecture.md` | 全文 |
| `openspec/specs/mcp-server/spec.md` | 全文（362 行） |
| `openspec/specs/mcp-client-install/spec.md` | 全文（171 行） |
| `openspec/specs/lint-feedback-loop/spec.md` | 第 1 到 80 行；其餘只看條文標題 |
| `openspec/specs/skill-bundles/spec.md` | 「Skill Bundle Layout」與「Codebus-Goal Verify Mode」兩條 |
| `openspec/specs/vault/spec.md`、`pii-filter/spec.md` | Purpose 段落，加上關鍵字搜尋到的條文 |
| `.codebus/AGENTS.md`（wiki 的 schema） | 第 40 到 209 行 |
| `codebus-cli/src/commands/mcp.rs` | 全文 |
| `codebus-app/src-tauri/src/ipc/global_md.rs` | 引導文字的常數 |

沒有讀的部分：

- wiki 頁面的內文。只數了檔案、量了大小、看了一頁的 frontmatter 欄位名稱。
- `raw/` 的內容、`docs/security.md`、`docs/internal/`。
- 其餘 20 多份規格。多數的 Purpose 段落還是「TBD」。

## 2. codebus 是什麼

README 的定義（文件）：

> 驅動你已裝好的 AI coding agent（Claude Code 或 OpenAI Codex）邊讀你的 repo、邊把理解寫成一份結構化、可用 Obsidian 開啟的 wiki，存在 repo 裡的 `.codebus/` 資料夾（稱為 vault）。codebus 本身不含 LLM。

README 明寫它遵循 Karpathy 的「LLM Wiki」做法：「typed folders + wikilinks + goal-driven 慢慢長大，不是一次性 RAG」。這個做法的原始出處見 `07` 的 B6 與 `10`。

| 項目 | 內容 | 依據 |
|---|---|---|
| 組成 | Rust workspace，3 個 crate：`codebus-core`、`codebus-cli`、`codebus-app`（Tauri 桌面 app） | 原始碼 |
| 版本 | 原始碼是 3.2.1。repo 內已建置的執行檔回報 3.2.0 | 原始碼、本機 |
| 指令 | `init`、`goal`、`query`、`chat`、`quiz`、`lint`、`fix`、`config`、`mcp` | 文件 |
| provider（負責寫 wiki 的 agent CLI） | Claude Code CLI（預設）、OpenAI Codex CLI（含 Azure OpenAI）、AFS MyCoder CLI | 文件 |
| 設定檔 | `~/.codebus/config.yaml`。CLI 與 app 共用 | 文件 |
| 平台 | Windows 是主要的開發與測試平台 | 文件 |

## 3. vault 的結構

vault 是 codebus 在 repo 內建立的 `.codebus/` 資料夾。

```
<repo>/.codebus/                  母 repo 的 .gitignore 忽略這個資料夾
├─ .git/                          vault 自己的 git 歷史
├─ .codebus-vault                 標記檔
├─ manifest.yaml                  來源快照：git HEAD、檔案數、總位元組數
├─ CLAUDE.md、AGENTS.md           wiki 的 schema，給 codebus 啟動的 agent 讀
├─ .claude/skills/codebus-*/      5 個 skill：goal、query、fix、chat、quiz
├─ .codex/skills/codebus-*/       同樣 5 個，給 Codex
├─ raw/code/                      原始碼的鏡像，經過 PII 掃描
├─ wiki/                          知識頁面
│  ├─ concepts/ entities/ modules/ processes/ synthesis/
│  ├─ index.md                    頁面目錄與摘要
│  └─ log.md                      每個 goal 的紀錄
├─ quiz/
└─ log/
```

### 3.1 五種頁面類型（schema）

| 資料夾 | 放什麼 |
|---|---|
| `concepts/` | 跨模組的想法、原則、心智模型 |
| `entities/` | 資料結構、紀錄、schema |
| `modules/` | 程式的組織單位：函式庫、服務 |
| `processes/` | 有順序的流程、狀態機、生命週期、演算法 |
| `synthesis/` | 整合多個頁面的總覽 |

- frontmatter 的 `type` 才是正式的分類。資料夾只是排列用的提示。
- schema 另外寫了 3 組判斷規則，處理「同一段內容可以放兩種類型」的情況。

### 3.2 每頁的 frontmatter（schema）

8 個欄位全部必填：`title`、`type`、`sources`、`goals`、`created`、`updated`、`related`、`stale`。

| 欄位 | 意思 |
|---|---|
| `sources` | 這一頁讀過的原始檔清單。每項是 repo 內的邏輯路徑 |
| `goals` | 產生這一頁的 goal 文字 |
| `related` | 相關頁面。每項是加引號的 `"[[slug]]"` |
| `stale` | 布林值。建立時是 `false`。verify 判定頁面有缺陷而且還沒修好時設成 `true` |

### 3.3 連結與引用的規則（schema）

1. wikilink（`[[slug]]` 形式的頁面連結）用檔名解析，不用標題。
2. `[[slug#heading]]` 這種錨點不支援。lint 也抓不到它。
3. 頁面已存在時，一般的 ingest 只在結尾加一節 `## from goal: <X> (YYYY-MM-DD)`。它不修改既有段落。
4. `title`、`type`、`created` 三個欄位鎖定，不能改。
5. 內文引用程式碼時，用 code block 加一行路徑註解，例如 `# from src/services/payment.py`。範例只有檔案路徑，沒有行號。

### 3.4 這台機器上的 vault（本機）

對象是 codebus repo 自己的 vault。

| 項目 | 數值 |
|---|---|
| `.md` 檔 | 17 個：15 個知識頁面，加 `index.md`、`log.md` |
| 各類型頁數 | concepts 2、entities 2、modules 3、processes 5、synthesis 3 |
| 總大小 | 60,853 bytes。最小的頁 1,904 bytes，最大的頁 14,609 bytes |
| vault 的 git 歷史 | 4 個 commit，日期從 2026-06-09 到 2026-06-12 |
| 未 commit 的路徑 | 7 個（`wiki/` 3 個、`quiz/` 4 個） |

### 3.5 原始碼鏡像與 PII（規格）

PII 是個人或敏感資料，例如金鑰、email。

- codebus 把原始碼複製到 `.codebus/raw/code/`。agent 讀的是這份鏡像。
- 鏡像遵守母 repo 的 `.gitignore`。它跳過 `.env`、所有 `.git/`、`.codebus/` 本身、超過 5 MiB 的檔案。
- 掃描器有兩個嚴重等級。
  - `Critical`（例如 `aws-access-key`、`anthropic-api-key`）：一律遮成 `[REDACTED:<名稱>]`。設定無法關閉。
  - `Warn`（例如 `email`、`ipv4`）：預設只在 stderr 印警告，檔案原樣鏡像。`pii.on_hit` 可以改成 `mask` 或 `skip`。
- 無法掃描的二進位檔原樣複製，並計入 `unscanned_files`。
- 兩份文字並列：`pii-filter` 規格說 `Warn` 等級預設不遮罩。schema 檔對 agent 說「`raw/code/` 已經過 PII 遮罩，可以直接引用」。

## 4. wiki 怎麼產生與維護

### 4.1 產生方式

- 使用者給一個 goal（想了解的主題）。`codebus goal` 啟動 agent。agent 讀鏡像，寫或補充相關頁面。（文件）
- wiki 隨著 goal 一次一次長大。它不是一次掃完整個 repo。（文件）

### 4.2 agent 的啟動方式（文件：架構文件）

codebus 用 headless 指令啟動 agent，工作目錄是 vault。

| provider | 啟動 | 限制手段 |
|---|---|---|
| Claude Code | `claude -p` | `--tools <清單>` 是工具白名單，例如 goal 用 `Read,Glob,Grep,Write,Edit`；`--strict-mcp-config` 加空的 `--mcp-config`，結果是零個 MCP server |
| Codex | `codex exec` | `--ignore-user-config`；`-s read-only` 或 `-s workspace-write`；`-c project_root_markers=['.codebus-vault']` |

- Codex 那一行最後的設定把 project root 固定在 vault。架構文件說，目的是排除被分析 repo 的 `.codex/` 與 `AGENTS.md`。
- 也就是說：codebus 啟動的 agent 刻意不載入使用者的全域設定、MCP server、以及被分析 repo 的指令檔。
- README 說 3 個 provider 的隔離強度不同。Claude 最強，MyCoder 最弱。細節在 codebus 的 `docs/security.md`，本檔沒有讀。

### 4.3 結構檢查：lint 與 fix（規格）

`codebus lint` 是不呼叫模型的確定性檢查。它只掃 `wiki/`。共 7 條規則：

| 規則 | 嚴重度 |
|---|---|
| frontmatter 解析失敗 | error |
| 不同資料夾有同名的頁面 | warn |
| `wiki/` 根目錄有不該出現的 `.md` | warn |
| `related[]` 的格式不是 `[[wikilink]]` | error |
| `related[]` 指向不存在的頁面 | error |
| 內文的 wikilink 指向不存在的頁面 | warn |
| `index.md` 或 `log.md` 不存在，或它的連結壞掉 | warn |

- `codebus fix` 每次執行最多啟動一次 fix agent。最後由 CLI 再跑一次 lint 當驗證。
- 一個 PreToolUse hook 把 agent 的 Bash 工具限制成只能執行 `codebus lint *` 或 `codebus quiz validate *`。

### 4.4 內容檢查：content-verify（規格、文件）

- 這是另一次獨立的 agent 啟動，權限是唯讀。它可以用和產生時不同的模型。
- 它對每個變動的頁面判斷 3 種缺陷：`unfaithful`（和原始碼不符）、`off-goal`（和這次 goal 無關）、`taxonomy-misplaced`（類型放錯）。
- 流程是 verify → repair → 再 verify。上限 3 輪（`CONTENT_VERIFY_CAP = 3`）。
- 架構文件的流程圖把它畫成由 `goal.content_verify` 這個設定控制。

### 4.5 新鮮度

- `manifest.yaml` 記錄來源快照。快照變動時，codebus 重新同步鏡像。（規格）
- `stale` 欄位由 verify 設定（§3.2）。
- 我讀到的範圍內，沒有條文說「原始碼變動後，自動把相關頁面標成過期」。`fs-watcher` 規格沒有讀。

## 5. MCP server

### 5.1 規格

`codebus mcp` 啟動一個 stdio 的 MCP server。它只宣告 `tools` 能力，沒有 resources，沒有 prompts。

| 工具 | 參數 | 回傳 |
|---|---|---|
| `vault_list` | 無 | 已註冊而且存在的 vault 清單：`vault`（絕對路徑）、`name` |
| `wiki_list` | `vault`（選填） | 每一頁的 `slug`、`title` |
| `wiki_read` | `slug`、`vault`、`offset`、`limit`（後三個選填） | 去掉 frontmatter 的內文，按字元分頁。`limit` 預設 12,000，上限 20,000 |
| `wiki_search` | `query`、`vault`（選填） | 符合的頁面與前後各 100 字元的片段。總共最多 20 筆 |

兩種啟動模式：

| 模式 | 指令 | 行為 |
|---|---|---|
| registry | `codebus mcp` | 服務 `~/.codebus/app-state.json` 內登記的每個 vault。每次請求重新讀這個檔 |
| pinned | `codebus mcp --vault <repo>` | 啟動時固定一個 vault |

安全邊界：

1. 只讀 `wiki/`。`raw/` 永遠不開放。
2. `vault` 參數必須是已登記的 vault。任意路徑會被拒絕。
3. `slug` 用檔名比對，不做路徑拼接。
4. 不寫 `app-state.json`。沒有任何寫入工具。

server 沒有的功能：

- 沒有語意搜尋。規格原文：「RAG / semantic search is out of scope」。
- 沒有走訪連結的工具，例如「列出連到這一頁的頁面」。
- `wiki_read` 去掉 frontmatter。所以 `stale`、`sources`、`related`、`updated` 不會經由 MCP 傳給 client。內文裡的 wikilink 會保留。

工具描述的要求：描述要告訴 agent 何時使用，也要說 wiki 是參考資料，重要細節要對照目前的原始碼。

### 5.2 實測

- 執行檔：`D:/side_project/codebus/target/release/codebus.exe`，建置日期 2026-07-20，回報版本 3.2.0。
- 方法：一支 Python script 啟動執行檔，送出 `initialize`、`tools/list`、10 個唯讀的 `tools/call`。
- 兩種模式各跑一次。

| 項目 | 結果 |
|---|---|
| 協定版本 | `2025-06-18` |
| 宣告的能力 | 只有 `tools` |
| `serverInfo` | `rmcp` 1.8.0。回報的是函式庫名稱，不是 `codebus` |
| 工具數 | 4 個 |
| `tools/list` 的大小 | JSON 共 3,736 字元。4 段描述各是 346 到 606 字元 |
| 工具的 annotations（例如 `readOnlyHint`） | 沒有 |
| 回傳格式 | `content` 內的一段 JSON 文字。沒有 `structuredContent` |

pinned 模式（指向 codebus repo 自己的 vault）：

| 呼叫 | 結果 |
|---|---|
| `vault_list` | 1 筆 |
| `wiki_list` | 17 筆，欄位是 `slug`、`title` |
| `wiki_search`，關鍵字 `vault` | 15 筆，`truncated` 是 `false`，欄位是 `slug`、`title`、`snippet` |
| `wiki_read`，`slug` 是 `index` | 1,303 字元，`has_more` 是 `false`。內文不含 frontmatter |
| `wiki_read`，`slug` 是 `../../raw/code/Cargo` | 錯誤：`no such page` |
| `wiki_search`，空白關鍵字 | 錯誤：`query must be a non-empty keyword` |
| `wiki_search`，沒有符合的關鍵字 | 成功，0 筆 |
| `wiki_list`，`vault` 給另一個路徑 | 錯誤：和固定的 vault 不符 |

registry 模式（這台機器的註冊用的就是這個模式）：

| 呼叫 | 結果 |
|---|---|
| 啟動訊息 | `registry mode — 0 vault(s) from ~/.codebus/app-state.json` |
| `vault_list` | 成功，0 筆 |
| `wiki_list`、`wiki_search`、`wiki_read` | 錯誤：`no codebus vault is registered` |

其他觀察：

1. 錯誤以 JSON-RPC 的 `error` 物件回傳，例如 code −32602。
2. 這個 vault 的 `index.md` 開頭是「No wiki pages yet」這句預設文字，後面才是 goal 的段落。
3. 實測前後比對了 3 項：`~/.codebus/` 是否存在、vault 的未 commit 路徑數、`log/` 的檔案數。3 項都沒有變化。

## 6. 怎麼把 server 註冊到 agent

### 6.1 app 的一鍵註冊（規格）

- 支援的 client 只有兩個：`claude_code` 與 `codex`。每個 client 各有一個開關。
- app 呼叫 client 自己的 CLI 完成註冊。它不直接改 client 的設定檔。

| client | 註冊 | 移除 |
|---|---|---|
| Claude Code | `claude mcp add --scope user codebus -- <執行檔絕對路徑> mcp` | `claude mcp remove --scope user codebus` |
| Codex | `codex mcp add codebus -- <執行檔絕對路徑> mcp` | `codex mcp remove codebus` |

- 其他 provider 名稱一律回傳 `client_missing`。規格的例子是 `gemini_cli`。

### 6.2 寫進全域指令檔的引導區塊（規格、原始碼）

開啟註冊時，app 也在該 client 的全域指令檔寫入一段文字。關閉時移除。

- 目標檔：`~/.claude/CLAUDE.md`（或 `CLAUDE_CONFIG_DIR` 之下）、`~/.codex/AGENTS.md`（或 `CODEX_HOME` 之下）。
- 區塊用 `<!-- codebus:mcp:start -->` 與 `<!-- codebus:mcp:end -->` 兩個標記包住。
- 寫入是冪等的：重複開啟只會有一個區塊。標記外的內容不動。寫入用暫存檔加改名完成。
- 兩個 client 的文字相同：

> You have a library of codebus-generated codebase wikis available via MCP (vault_list, wiki_list, wiki_search, wiki_read). When applying a pattern from a codebase you've indexed, when a cross-project reference would help, or when asked, run vault_list to see what's available and wiki_search across them. Treat the wiki as reference — verify load-bearing details against current source.

這個做法屬於「做法分類」的 B 類：由一個工具把同一段內容寫進各 agent 的全域指令檔（`06`）。

### 6.3 手動註冊（文件）

`README.md` 給的例子是 Claude Code 的 `.mcp.json`：

```json
{ "mcpServers": { "codebus": { "command": "codebus", "args": ["mcp"] } } }
```

- 這個寫法需要 `codebus` 在 PATH 上。
- `README.zh-TW.md` 沒有 MCP 的章節。

### 6.4 `agy` 與 Copilot CLI

- 規格與文件都沒有這兩個工具的註冊步驟。
- `README.md` 的說法是「any MCP client (Claude Code, OpenAI Codex, …)」。
- 依 [README](../README.md) 的「MCP 設定」矩陣，4 個工具都支援 stdio 的 MCP server，設定檔的位置與格式各不相同。那一節的依據是官方文件，沒有實測。
- 把 `codebus mcp` 手動註冊到 `agy` 或 Copilot CLI：沒有測。

## 7. 這台機器的狀態（本機）

| 項目 | 觀察 |
|---|---|
| Claude Code 的註冊 | 存在。User 範圍，stdio。指令是 `%LOCALAPPDATA%\codebus\bin\codebus.exe`，參數是 `mcp`。狀態：連線失敗 |
| Codex 的註冊 | 存在。`codex mcp list` 有一列 `codebus`，路徑與參數相同 |
| `%LOCALAPPDATA%\codebus\` | 只有 `codebus-sidecar.exe`（2026-05-01）。沒有 `bin\` 資料夾 |
| PATH 上的 `codebus` | 沒有 |
| repo 內已建置的執行檔 | `target/release/codebus.exe`、`target/debug/codebus.exe`，都是 2026-07-20 |
| `~/.codebus/` | 不存在。所以沒有 `app-state.json`，也沒有 `config.yaml` |
| 全域指令檔內的引導區塊 | `~/.claude/CLAUDE.md` 與 `~/.codex/AGENTS.md` 都沒有這個標記 |

由這些觀察得到的事實：

1. 註冊的路徑不存在。Claude Code 因此無法啟動這個 server。這個研究的 session 也因此沒有 `codebus` 的 MCP 工具。
2. Codex 的註冊指向同一個路徑。我沒有啟動 Codex 確認它的錯誤訊息。
3. 就算路徑有效，registry 模式在這台機器也會回傳 0 個 vault（§5.2）。
4. pinned 模式指向 codebus repo 時可以正常運作（§5.2）。
5. 註冊存在而引導區塊不存在。原因沒有查。執行檔為什麼不在註冊的位置，也沒有查。

我沒有修改任何註冊，也沒有修改全域設定。

## 8. 和跨 agent 共用有關的事實

一個 codebus vault 可以經由 4 種管道被其他 agent 用到。

### 8.1 直接讀檔

- wiki 是純 Markdown。任何 agent 只要知道路徑就能讀。
- 但是預設的搜尋掃不到它（本機）：

| 搜尋方式 | 從 repo 根目錄找 vault 內的 `.md` |
|---|---|
| `rg` 預設 | 0 個 |
| `rg --hidden` | 0 個 |
| `rg --no-ignore` | 0 個 |
| `rg --hidden --no-ignore` | 33 個（主 vault 的 17 個，加上 `target/` 下測試用的 vault） |
| Claude Code 的 Grep 工具 | 0 個。同一個樣式把路徑指定成 `.codebus/wiki` 時是 17 個 |
| Claude Code 的 Glob 工具 | 找得到 |

- `rg`（ripgrep）預設同時跳過點開頭的目錄與 `.gitignore` 忽略的路徑。`.codebus/` 兩個條件都符合。
- Claude Code 的 Grep 工具會搜尋點開頭的目錄：同一次測試中，它找到了 `.agents/skills/` 內的檔案。所以它掃不到 vault 的原因是 `.gitignore`。
- Codex、`agy`、Copilot CLI 的搜尋工具：沒有測。
- codebus 自己啟動的 agent 不受影響，因為它們的工作目錄就是 vault。

### 8.2 MCP

見 §5 到 §7。重點：唯讀、4 個工具、子字串搜尋、一鍵註冊涵蓋 2 個 client。

### 8.3 Skills

- 預設只寫在 vault 內：`<repo>/.codebus/.claude/skills/` 與 `.codebus/.codex/skills/`。（規格）
- 加上 `codebus init --with-repo-root-skills` 才會另外寫到 `<repo>/.claude/skills/codebus-*/`。這時它也把這些路徑加進母 repo 的 `.gitignore`。（規格）
- codebus 不寫 `~/.claude/skills/`。規格的理由是避免不同 vault 的版本互相衝突。
- 依 [README](../README.md) 的 Skills 矩陣：專案的 `.claude/skills/` 由 Claude Code 讀（實測）、Copilot CLI 讀（文件）；Codex 與 `agy` 不讀（實測）。
- 這 5 個 skill 在 codebus 之外被其他 agent 觸發時的行為：沒有測。

### 8.4 全域指令檔的引導文字

見 §6.2。只涵蓋 Claude Code 與 Codex。

### 8.5 跨機器與跨人

- `.codebus/` 被母 repo 忽略。所以 `git clone` 母 repo 不會帶到 wiki。（規格、本機）
- vault 有自己的 git 歷史。
- `README.zh-TW.md` 沒有提到把 vault 推到遠端或分享給他人的做法。其他文件沒有查。

## 9. 對照維度

這一節用和 `10`、`11` 相同的維度描述 codebus。它只列事實。

| 維度 | codebus | 依據 |
|---|---|---|
| 建立方式 | 使用者給 goal，wiki 逐次增長。不是一次掃完 | 文件 |
| 頁面分類 | 5 個固定類型資料夾 | 規格 |
| `index.md` 與 `log.md` | 都有。lint 檢查兩者是否存在 | 規格 |
| 確定性的 lint | 7 條規則，不呼叫模型 | 規格 |
| LLM 修復迴圈 | fix agent 每次執行最多啟動 1 次，CLI 做最後驗證 | 規格 |
| 獨立的內容驗證 | 有。可以用不同的模型。最多 3 輪 | 規格、文件 |
| 內容和原始碼的對應 | frontmatter 的 `sources` 加內文的路徑註解。沒有行號 | schema |
| 過期標記 | `stale` 欄位，由 verify 設定 | schema |
| 儲存位置 | repo 內的 `.codebus/`，有自己的 git 歷史，母 repo 忽略它 | 規格、本機 |
| 人看得懂的格式 | 是。Markdown，可用 Obsidian 開啟 | 文件 |
| 人可以審閱與修改 | 可以。它是檔案，有 git 歷史 | 規格 |
| LLM 讀原始碼前的過濾 | 鏡像加 PII 掃描。`Critical` 一律遮罩，`Warn` 預設不遮罩 | 規格 |
| 自己有沒有模型 | 沒有。它用 headless 指令驅動已安裝的 agent CLI | 文件 |
| 每一步的工具與沙箱限制 | 有。各 provider 的強度不同 | 文件 |
| 知識的來源 | LLM 撰寫。結構由確定性規則檢查 | 規格 |
| 對其他 agent 的介面 | 檔案；stdio MCP server（唯讀） | 規格、實測 |
| MCP 的單一與多 vault | 都有：pinned 與 registry | 規格、實測 |
| 其他 agent 能不能寫入 | 不能經由 MCP。寫入只走 codebus 的指令 | 規格 |
| 搜尋方式 | 不分大小寫的子字串比對。沒有 embedding | 規格、實測 |
| 連結圖的查詢 | 沒有對應的 MCP 工具 | 規格 |
| 需要常駐服務 | 不需要。每個 client 各自啟動一個 stdio 程序 | 規格 |
| MCP 工具定義的大小 | 4 個工具，JSON 共 3,736 字元 | 實測 |
| 明確支援的讀取端 | Claude Code、Codex | 規格 |
| 明確支援的寫入端（provider） | Claude Code、Codex、MyCoder | 文件 |
| 給人用的功能 | Obsidian 相容、quiz、chat、桌面 app | 文件 |

## 10. 沒有確認的事

1. `codebus mcp` 註冊到 `agy` 與 Copilot CLI 後的行為。
2. Codex、`agy`、Copilot CLI 的搜尋工具會不會掃到 `.codebus/wiki/`。
3. 在 `AGENTS.md` 放一行指向 `.codebus/wiki/index.md` 的指引後，各 agent 的實際行為。
4. 原始碼變動後，既有頁面怎麼被更新或標成過期。
5. registry 模式在有多個 vault 時的實際輸出。這台機器沒有登記任何 vault。
6. 這台機器的註冊為什麼指向不存在的路徑。
7. codebus 的 `docs/security.md` 與多數規格的內容。
8. wiki 頁面內容的正確性。本檔沒有讀頁面內文。

## 11. 來源

全部是本機檔案，沒有網路來源。路徑都相對於 `D:/side_project/codebus/`。

- `README.zh-TW.md`
- `README.md`（「MCP server」一節）
- `docs/codebus-ai-architecture.md`
- `openspec/specs/mcp-server/spec.md`
- `openspec/specs/mcp-client-install/spec.md`
- `openspec/specs/lint-feedback-loop/spec.md`
- `openspec/specs/skill-bundles/spec.md`
- `openspec/specs/vault/spec.md`
- `openspec/specs/pii-filter/spec.md`
- `.codebus/AGENTS.md`
- `codebus-cli/src/commands/mcp.rs`
- `codebus-cli/Cargo.toml`、`Cargo.toml`
- `codebus-app/src-tauri/src/ipc/global_md.rs`
- `.gitignore`

本機指令：`claude mcp get codebus`、`codex mcp list`、`git check-ignore`、`git log`、`git status`、`rg --files`，以及 §5.2 的 MCP 實測。
