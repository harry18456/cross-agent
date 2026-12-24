# 0001 專案層只用 AGENTS.md

- 狀態：已決定
- 日期：2026-12-19
- 修訂：2026-12-24。既有的專案可以保留 `CLAUDE.md`，但只放一行 `@AGENTS.md` 與其他工具管理的區塊。`xa init` 會做這個轉換（`0012`）。
- 對應：`../README.md`「開放問題」問題 1

## 決定

1. 每個專案只有一個指令檔：根目錄的 `AGENTS.md`。
2. 不放 `CLAUDE.md`、`CLAUDE.local.md`、`.claude/CLAUDE.md`、`GEMINI.md`、`.github/copilot-instructions.md`。
3. `AGENTS.md` 是地圖，不是知識本身。目標 80 行以內，上限 24,000 bytes。
4. `AGENTS.md` 內不寫 `@` 引用行。
5. `AGENTS.md` 必須有這條規則：文件和程式碼衝突時，以程式碼為準，並告訴使用者哪裡衝突。

## 原因

| 事實 | 來源 |
|---|---|
| 四個工具都讀 `AGENTS.md`。Claude Code、Codex、`agy` 已實測 | `09` §3 |
| Claude Code 看到 `CLAUDE.md`、`CLAUDE.local.md` 或 `.claude/CLAUDE.md`，就不讀 `AGENTS.md` | `01`、`09` §3 |
| 三種引用語法互不相容 | `09` §3 |
| Copilot CLI 合併所有指令檔。`CLAUDE.md` 引用 `AGENTS.md` 時會不會載入兩次，文件沒寫 | `04` |
| `agy` 單檔上限 24,000 bytes。Codex 指令合計 32 KiB | `03`、`02` |
| 過時的指令檔被照做的比例是 90.1%。加一句「既有程式碼優先」後，跟隨程式碼的比例從 4.2% 升到 91.4% | `10` §7.3（arXiv 2610.30571） |

## 不選的做法

- **`AGENTS.md` 加一個只寫 `@AGENTS.md` 的 `CLAUDE.md`**（問題 1 的選項 B）。
  - Claude Code 2.1.277 以上不需要它。
  - Copilot CLI 可能載入兩次。實測見 `16`。
- **用產生器從一份來源產生多個指令檔。** 四個工具已經讀同一個檔。複本只會增加漂移的機會。

## 代價與風險

- 有人執行 Claude Code 的 `/init`，或手動加了 `CLAUDE.md`，Claude Code 會靜默停止讀 `AGENTS.md`。
  - 對策：`xa doctor` 把它列為 error。
- Claude Code 2.1.277 以前的版本不讀 `AGENTS.md`。
- 子目錄的 `AGENTS.md` 在四個工具的行為不同（README「專案層指令檔」）。所以只依賴根目錄那一份。

## 驗證

- `18` E1（已實測）：Claude Code、Codex、`agy` 都讀到模板的 `AGENTS.md`，模型答對探針。
- `18` E4（已實測）：必須保留 `CLAUDE.md` 的專案，可在使用者設定加 `pluginConfigs["cc-plugin-agents-md@builtin"].options.instructionFiles = "claude-md-and-agents-md"`，讓 Claude Code 兩個檔都讀。這個設定只從使用者設定讀取，專案設定無效。
- `16` C1 到 C3（已實測）：Copilot CLI 讀 `AGENTS.md`。`CLAUDE.md` 只寫 `@AGENTS.md` 時，內容送出 2 次。這支持不用 `@AGENTS.md` 的決定。
- `xa doctor` 的單元測試：偵測 `CLAUDE.md`、大小、引用行。
