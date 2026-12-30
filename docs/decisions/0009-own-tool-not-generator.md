# 0009 同步工具：用自己的小工具 xa，不用 rulesync

- 狀態：已實作
- 日期：2026-12-19
- 修訂：2026-12-19。依兩輪程式碼審查，更新安全設計的寫法。
- 修訂：2026-12-30。評估「凍結成執行檔」並實測。使用者決定：plugin 先用 Python，Go 版之後在這個 repo 做（「2026-12-30 的修訂」）。
- 對應：`0002`、`0003`、`0008` 的實作方式

## 決定

1. 用這個 repo 的 `xa` 實作 `0002`、`0003`、`0008`。它只用 Python 標準函式庫。
2. 不用 rulesync 或 ai-rulez 管理使用者層的檔案。
3. xa 的安全設計：
   - 只新增檔案、只改標記區塊，或改寫 xa 自己產生的檔。使用者手寫的檔案拒絕覆寫。例外有兩個（2026-12-24，`0012`）：`xa init` 把 `CLAUDE.md` 的內容整份搬到 `AGENTS.md`；`xa mcp --from` 把 server 加進 `.mcp.json`。兩個都先備份。
   - 例外：`.agents/mcp_config.json` 不能放標記，歸屬規則見 `0008`。
   - 不在家目錄執行專案指令（`init`、`link`、`mcp`）。避免把全域的 `~/.claude/skills` 變成整個目錄的 junction。
   - 修改或刪除前備份到 `~/.agents/xa/backups/`。
   - 每個會改東西的指令都有 `--dry-run`。`sync --remove` 移除 xa 寫入的內容，限制見 `0002`。
   - 搬移與去重用 rename 把原資料夾移進備份。中斷時不會留下只刪一半的 skill。
   - 一個目標失敗時，其他目標照常處理，最後回報失敗。
   - 移除 junction 時只移除連結，不碰目標的內容。

## 原因

`17` 在隔離的假 home 試用了 rulesync 50.0.0 與 ai-rulez 5.18.0：

| 事實 | 位置 |
|---|---|
| rulesync 的 global 模式預設整份覆蓋 4 個指令檔：`~/.claude/CLAUDE.md`、`~/.codex/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.copilot/copilot-instructions.md` | `17` §3.2 |
| 4 個 MCP 設定檔裡，別人設定的 server 被移除。`~/.codex/config.toml` 的註解行也消失 | `17` §3.2 |
| `preserveUnmanagedRuleContent` 在第一次 generate 時仍整份取代 | `17` §5.1 |
| `--delete` 刪掉 5 個別人的 skill 目錄，包含 `~/.claude/scheduled-tasks/` 底下的一個 | `17` §4 |
| 在 Windows，`--delete` 會清掃 junction 指向的目錄 | `17` §6.1 |
| 2026-12-08 到 12-15 發了 7 個 major 版（44 到 50） | `17` §6 |
| rulesync 要求 Node 22.22.0 以上。這台機器是 22.13.1 | `17` §6 |
| ai-rulez 遇到手寫的 `AGENTS.md` 會拒絕覆蓋。`--user` 模式跳過已存在的指令檔 | `17` §7 |

- 使用者層的檔案是使用者每天在用的設定。覆寫或刪除它們的工具，即使有保留選項，風險也太高。
- ai-rulez 不覆寫，比較安全。但它跳過已存在的檔案，所以解決不了「已有手寫檔案時，加入共用內容」這個需求。
- 我們需要的功能很少：寫一份 Markdown、管理 junction、轉換一個 JSON。自己寫的程式碼量小，可以完整測試。
- 用 Python 的原因：
  - 這台機器已有 Python 與 uv，不用另外安裝。
  - 只用標準函式庫，沒有第三方套件，少了一個供應鏈風險。
  - 需要的功能 Python 都內建：Windows junction（`_winapi`）、讀 TOML（`tomllib`）、JSON、呼叫 git。`tomllib` 從 3.11 才有，所以最低版本是 3.11。

## 不選的做法

- **rulesync 的 global 模式。** 原因見上表。
- **rulesync 的專案模式。** 預設把同一份 rule 寫成 3 份完整複本（`17` §2.2）。`0001` 已決定專案只用 `AGENTS.md`，不需要產生器。

## 什麼時候重新檢討

- 要支援更多工具（例如 Cursor、Windsurf），或要同步 commands、subagents、hooks。
- 這時考慮 rulesync 的專案模式：固定版本、per-target 設定只留 `AGENTS.md`、開 `preserveUnownedSkills`、不在使用者層使用。

## 要不要改用 Go 或 Rust（2026-12-19 的評估）

使用者提出：為了跨平台、輕量、安全，要不要把 xa 改用 Go 或 Rust 重寫。使用者說可以留到最後再處理。目前維持 Python，還沒有決定改寫。

現況（commit `7d9f5f1`）：原始碼 6,128 行、327 個函式、15 個模組；單元測試 9,271 行、1,082 個；執行時沒有第三方套件。評估當時（commit `a21a7d1`）是 4,935 行、273 個函式，單元測試 6,765 行、781 個。

| 使用者的理由 | 改寫能得到什麼 | 改寫得不到什麼 |
|---|---|---|
| 跨平台 | 單一執行檔，不需要 Python 與 uv | Linux、macOS 沒測過的缺口還在。這個缺口要靠在那些系統上跑測試來補 |
| 輕量 | 啟動較快，安裝是複製一個檔 | xa 每個專案只執行幾次，啟動時間沒有實際差別 |
| 安全 | 型別檢查較嚴格 | 四輪審查找到的都是邏輯問題：路徑、連結、印出的指令、git 設定、機密遮罩。Python 本來就沒有記憶體安全問題 |

改寫的代價：

- 要重寫原始碼與測試，再重做審查，並重跑 E1–E6（會呼叫真的模型）。
- 四輪審查修掉的邊界情況，要在新程式重新確認一次。
- 相依套件會變多。Python 版是 0 個。Go 的標準函式庫沒有 TOML 解析、文字 diff、建立 junction 的功能。Rust 的標準函式庫另外還沒有 JSON、正則表示式、命令列解析。

主 agent 的建議：

1. 現在不改寫。
2. 重新評估的條件：要把 xa 交給沒有 uv 的人使用，或要公開發佈執行檔。
3. 真的改寫時選 Go。原因：xa 只做檔案操作，用不到 Rust 的效能與所有權模型；Go 的交叉編譯最簡單；需要的第三方套件比 Rust 少。
4. 改寫前，先把測試改成「執行 CLI、檢查檔案結果」的黑箱測試。同一套測試就能驗證任何語言的版本。

Rattle（<https://github.com/anthropics/rattle>，2026-12-19 讀取 README）不適合用來寫 xa：

- README 說它是 research preview，不維護，也不建議用於 production。
- README 說它目前只支援 x86-64 Linux。xa 的主要平台是 Windows。
- 和這個研究有關的一點：README 說 repo 內附兩個 Agent Skills 格式的 skill，可以複製到各工具的 skills 資料夾。這和 `0003` 用的格式相同。

## 2026-12-30 的修訂：plugin 與執行檔

使用者要把 xa 包成 Claude Code plugin（`0014`），並提出：要不要編譯成跨平台的執行檔，避免依賴 Python。

上面「重新評估的條件」的第一項成立了一部分：plugin 的使用者不一定有 uv。這次評估了 2026-12-19 沒有評估的做法：凍結，也就是把 Python 與程式包成執行檔。

| 做法 | 實測（`25` §6、§7，Windows x64） | 問題 |
|---|---|---|
| 凍結成單檔 | 8.6 MB。啟動約 795 ms；直接用 Python 是 94 ms | 每次啟動先解壓縮。5 個平台要 5 個檔，而且只能在目標系統上建置；這個 repo 沒有 CI |
| 凍結成資料夾 | 22 MB、56 個檔。啟動約 83 ms | 檔案更大也更多。其餘同上 |
| 改寫成 Go | 沒有實測 | 見上面 2026-12-19 的評估 |

- plugin 從 git 安裝。執行檔放進 plugin 的 repo，每一版都留在 git 歷史裡。5 個單檔約 43 MB，這是用 Windows 的大小估算的。
- 另一條路是第一次執行時才下載執行檔。那需要網路，也多一個要信任的下載來源。

決定：

1. plugin 的第一版用 Python 執行 xa 的複本，找不到 Python 3.11 以上時改用 uv（`0014` 第 4 點）。依賴是二選一：Python 3.11 以上，或 uv。
2. 不做凍結的執行檔。
3. 使用者的決定：Go 版之後在這個 repo 做，做好再搬到 plugin。上面建議的第 4 點（先把測試改成黑箱測試）仍然是前提。
4. plugin 的 skill 與 hook 一律經過 `bin/xa` 執行 xa。換成執行檔時只換這一層。

下次重新評估的時機：有人回報沒有 Python 也沒有 uv，或要在 plugin 以外發佈 xa。

## 代價與風險

- xa 由這個 repo 維護。各工具改變讀檔位置時，要自己更新 xa。
- xa 只支援四個目標工具。

## 驗證

- `17`：rulesync 與 ai-rulez 的隔離試用。
- xa 的單元測試與程式碼審查：`kit/`（commit `9c6fcf2`），安全與正確性各審查 3 輪。
- E1 到 E6 用 `xa init` 建立測試專案，E5 用 `xa mcp` 產生設定（`18`）。
