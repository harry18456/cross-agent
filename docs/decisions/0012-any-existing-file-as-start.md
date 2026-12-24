# 0012 任何一個既有的檔案都能當起點

- 狀態：已實作
- 日期：2026-12-24
- 對應：使用者的要求「應該要做成有其中一個就可以」「遇到不一致的檔案可能要看要合併還是怎樣處理」
- 修訂的決策：`0001` 第 2 點、`0003` 第 4 點、`0008` 第 1 點與第 5 點、`0009` 的「不覆寫手寫的檔案」

## 決定

1. xa 不要求專案先有 `AGENTS.md`、`.agents/skills/` 或 `.mcp.json`。每一組檔案，哪一個存在就從哪一個開始。
2. 三組檔案用同樣的三條規則：
   - **只有一邊有：** 補到另一邊。自動做。
   - **兩邊相同：** 不動。
   - **兩邊不同：** 不猜。兩邊都保留，列出差異，由使用者選。
3. xa 不刪除使用者的檔案。覆寫之前先備份。
4. 起點可以是任何一個。之後要改時，改固定的那一個：
   - 指示檔改 `AGENTS.md`。
   - MCP 改 `.mcp.json`。
   - skill 的兩個路徑是同一個資料夾，改哪一邊都一樣。

### 指示檔：`xa init`

「自己的內容」是扣掉這三種之後剩下的行：空白行、`@AGENTS.md` 那一行、其他工具管理的區塊。管理的區塊有成對的標記，例如 `<!-- SPECTRA:START v1.0.2 -->` 到 `<!-- SPECTRA:END -->`。

| `CLAUDE.md` 自己的內容 | `AGENTS.md` 自己的內容 | xa 怎麼做 |
|---|---|---|
| 沒有這個檔 | 沒有這個檔 | 用模板建立 `AGENTS.md`（和以前相同） |
| 有 | 沒有這個檔，或沒有自己的內容 | 內容搬到 `AGENTS.md`。`CLAUDE.md` 改成一行 `@AGENTS.md`，加上它原本的管理區塊 |
| 有，和 `AGENTS.md` 相同 | 有 | `CLAUDE.md` 改成一行 `@AGENTS.md`，加上它原本的管理區塊 |
| 沒有自己的內容 | 任何情況 | `CLAUDE.md` 的開頭加一行 `@AGENTS.md`。沒有 `AGENTS.md` 時用模板建立 |
| 已經有 `@AGENTS.md` 那一行 | 任何情況 | `CLAUDE.md` 不動。它其餘的內容只給 Claude Code 看 |
| 有，而且不同 | 有 | 停下來。兩個檔都不動，印出一句可以貼給 agent 的合併指示 |

- 沒有 `CLAUDE.md` 也沒有 `AGENTS.md`，而 `GEMINI.md` 與 `.github/copilot-instructions.md` 剛好有一個：內容複製到 `AGENTS.md`，原檔不動。兩個都有就停下來。
- `CLAUDE.md` 與 `AGENTS.md` 是同一個檔（其中一個是連結）：不動。
- `AGENTS.md` 和模板一樣，沒有人填過：當成沒有自己的內容。這個決策之前的 `xa init` 會在 `CLAUDE.md` 旁邊留下這種檔。
- 來源檔被 git 忽略，而 `AGENTS.md` 沒有：內容可能是私人的，搬過去就會進 git。xa 停下來，兩個檔都不動，列出可以選的做法。
- `AGENTS.md` 沒有提到 `HANDOFF.md` 時，在最後加上模板的兩條交接規則。

### skill：`xa init` 與 `xa link`

| 情況 | xa 怎麼做 |
|---|---|
| 只有 `.agents/skills/`，或兩個都沒有 | `.claude/skills` 做成連結（和以前相同） |
| 只有 `.claude/skills/` | `.agents/skills` 做成連結，指向 `.claude/skills`。不搬檔案 |
| 兩個都是有內容的資料夾 | 都不動。xa 自己的 `handoff` 與 `resume` 兩邊各放一份。列出只有一邊有的 skill，以及內容不同的 skill |

- `.gitignore` 只忽略做成連結的那一邊。
- `xa link --migrate` 保留。要把實體集中到 `.agents/skills/` 時，由使用者自己選。

### MCP：`xa mcp`

| 情況 | xa 怎麼做 |
|---|---|
| 沒有 `.mcp.json`，Codex 或 `agy` 的檔有 server | 建立 `.mcp.json`，再照常產生其他檔 |
| 有 `.mcp.json`，`agy` 的檔有它沒有的 server | 停下來。這個 server 可能是新加的，也可能是剛從 `.mcp.json` 刪掉的。使用者選 `xa mcp --from agy`（加進來）或 `xa mcp --prune`（刪掉） |
| 有 `.mcp.json`，Codex 手寫的表有它沒有的 server | 不動，印一行提醒：`xa mcp --from codex` 可以加進來 |
| 同名但定義不同，xa 同步過這個專案 | 以 `.mcp.json` 為準（和以前相同） |
| 同名但定義不同，xa 沒有同步過這個專案 | 停下來。使用者用 `--from claude`、`--from codex` 或 `--from agy` 選以誰為準 |
| Codex 手寫的表和 `.mcp.json` 同名但定義不同 | 不改 Codex 的檔，結束代碼是 1，`agy` 的檔照常寫。使用者執行 `xa mcp --from codex`，或手動刪除那個表。xa 不改標記區塊以外的內容，所以 `--from claude` 不能解決這一種 |
| Codex 手寫的表和 `.mcp.json` 的定義相同 | 保留手寫的表，包含 Codex 專用的欄位。xa 不在區塊裡重複寫 |

- 「同步過」的判斷：`.codex/config.toml` 裡有 xa 的標記區塊。
- `--from` 只加入或取代 server，不刪除。
- 沒有 `.mcp.json` 而且 Codex 與 `agy` 的檔都有 server：兩邊合起來。同名但不同就停下來。
- 機密的規則和 `0008` 第 4 點對稱：來源檔被 git 忽略，而且有直接寫入的 `env` 或 `headers` 值時，`.mcp.json` 也必須被忽略。否則 xa 拒絕執行。

## 原因

「本機統計」是 2026-12-24 在這台機器做的。範圍是放專案的資料夾底下，第一層的 232 個資料夾。只看檔案的組合與相同或不同。

| 事實 | 來源 |
|---|---|
| 43 個專案有指示檔。25 個只有 `CLAUDE.md`，9 個同時有 `CLAUDE.md` 與 `AGENTS.md`，7 個只有 `AGENTS.md` | 本機統計 |
| 之前的 `xa init` 在只有 `CLAUDE.md` 的專案建立沒有內容的模板。Codex 讀到模板，Claude Code 讀到舊的 `CLAUDE.md` | 本機模擬，2026-12-24 |
| 9 個同時有兩個檔的專案裡，5 個的 `AGENTS.md` 只有 Spectra 的區塊。兩邊都有自己的內容而且不同的只有 2 個 | 本機統計 |
| 25 個專案只有 `.claude/skills/`，其中 11 個把 skill 放進 git。搬走之後，沒有執行 xa 的隊友在 Claude Code 就看不到 skill | 本機統計；後半是推論 |
| 有 50 組 skill 同名但內容不同，全部由 Spectra 產生。Claude 版寫 `/spectra-apply`，Codex 版寫 `$spectra-apply`。它們本來就該不同 | 本機統計 |
| 整個 `.agents/skills` 是 junction 時，Codex 與 `agy` 都列出裡面的 skill。Copilot CLI 也跟隨 | `09` §4.1（`p7`）、`16` C5b，實測 |
| `CLAUDE.md` 的第一行是 `@AGENTS.md` 時，Claude Code 兩個檔的內容都讀到 | `09` §3（`p3`），實測 |
| 278 KB 的規則經由 `@AGENTS.md` 載入時沒有被截斷：和直接寫在 `CLAUDE.md` 一樣是 138.9k token | 本機實測，2026-12-24，Claude Code 2.1.358 的 `/context` |
| 專案的 `CLAUDE.md` 有 `@AGENTS.md` 時，上層資料夾的 `CLAUDE.md`、`.claude/CLAUDE.md`、`CLAUDE.local.md` 都存在，`AGENTS.md` 仍然載入。拿掉那一行就不載入 | 同上 |
| `.mcp.json` 的遠端 server 沒寫 `type` 時，Claude Code 會報錯 | `01` §6 |

## 不選的做法

- **自動合併兩份不同的指示檔。** 文字沒有可以比對的鍵。合併要理解意思，所以交給 agent 做，使用者看 diff。
- **合併同名的 skill。** 上表的 50 組都不該合併。
- **刪除 `CLAUDE.md`。** Spectra 這類工具會更新 `CLAUDE.md` 的區塊。推論：刪掉之後它會重新建立這個檔，Claude Code 就靜默停止讀 `AGENTS.md`。留一行 `@AGENTS.md` 可以避免這件事。
- **把 `.claude/skills/` 搬到 `.agents/skills/`。** 會改動已經進 git 的檔。反方向的連結不用搬檔案。
- **記錄上次同步的狀態，做雙向同步。** 有 MCP server 的專案只有 11 個，其中只有 1 個是 Codex 獨有。多一份狀態檔不值得。
- **以修改時間較新的檔為準。** `git clone` 與切換分支會重設修改時間。

## 代價與風險

- `CLAUDE.md` 留著 `@AGENTS.md` 時，Copilot CLI 會把 `AGENTS.md` 的內容載入兩次（`16` C3）。只多用 token。
- 實體在 `.claude/skills/` 的專案，clone 之後要執行 `xa link`，Codex 與 `agy` 才看得到 skill。
- 從 Codex 或 `agy` 的檔加進 `.mcp.json` 的 server，`claude -p` 不用核准就會啟動。所以只在信任的 repo 使用（`0011`）。
- 其他工具管理的區塊靠標記判斷。沒有標記的自動產生內容，會被當成自己的內容。
- 很長的 `CLAUDE.md` 搬過去之後，`AGENTS.md` 可能超過其他工具的上限（例如 `agy` 的 24,000 bytes）。`xa doctor` 會回報 `agents-md-too-large`，使用者要自己把內容拆到 `docs/`。
- Linux 上整個 `.agents/skills` 是 symlink 時，Codex 與 Copilot CLI 都讀得到（`23` §4.1 與 `g2-whole`，實測）。`agy` 在 Linux、以及 macOS 上的所有工具沒有測過。

## 驗證

都在 2026-12-24 執行。

- 單元測試：上面每一列各有測試。另外用 120 組產生的 `CLAUDE.md` 與 `AGENTS.md` 檢查：自己的內容一行都沒有少；管理的區塊不變；第二次執行沒有任何變更。
- 真實專案的複本，共 75 份（第一層與第二層的資料夾）。檢查的程式和 xa 分開寫，不使用 xa 的判斷：
  - 沒有遺失任何一行。Spectra 的區塊逐字相同。第二次執行沒有任何變更。
  - 41 份自動轉換。2 份停下來，就是上面那 2 個內容真的不同的專案。其餘的不需要轉換。
  - 原本只有一邊的 skill，兩個路徑都看得到。
  - 有 MCP server 的 14 份裡，13 份直接完成。1 份的 Codex 表有不同的 `url`，`xa mcp --from codex` 之後三個檔一致。
- 端到端測試：`test_e1_e2_load.py` 的 `test_e1_e2_project_that_starts_with_claude_files`。一個只有 `CLAUDE.md` 與 `.claude/skills/` 的專案，執行 `xa init` 之後，Claude Code、Codex、`agy` 都讀到指示與 3 個 skill。
