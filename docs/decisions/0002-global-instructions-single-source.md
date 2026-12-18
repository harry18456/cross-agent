# 0002 全域指令：一份來源，寫到四個工具

- 狀態：已實作
- 日期：2026-12-19
- 修訂：2026-12-19。依程式碼審查，加入環境變數的處理，並寫明 `--remove` 的限制。
- 對應：`../README.md`「開放問題」問題 2

## 決定

1. 四個工具共用的個人規則，寫在一份來源：`~/.agents/instructions/shared.md`。
2. `xa sync` 把來源寫進四個工具各自會讀的位置：

| 工具 | 寫到哪裡 | 方式 |
|---|---|---|
| Claude Code | `~/.claude/rules/xa-shared.md` | 整個檔由 xa 產生 |
| Codex CLI | `~/.codex/AGENTS.md` | 檔內一個標記區塊。區塊外不動 |
| `agy` | `~/.gemini/config/AGENTS.md` | 標記區塊 |
| Copilot CLI | `~/.copilot/copilot-instructions.md` | 標記區塊 |

3. 只給某個工具用的規則，留在那個工具原本的檔案。xa 不碰它們。
4. 來源不能有 frontmatter，也不能有 `@` 引用（行首或行內）。xa 遇到時拒絕執行。
5. 沒有指定 `--home` 時，Codex 與 Copilot 的目標跟隨 `CODEX_HOME`、`COPILOT_HOME`。
6. Codex 的 `AGENTS.override.md` 有內容時，Codex 不讀 `AGENTS.md`。xa 會警告。

## 原因

| 事實 | 來源 |
|---|---|
| Codex 沒有引用語法，也沒有 rules 目錄。Codex 的檔案一定要有實體內容 | `02`、`09` §3 |
| 這台機器不能建立檔案 symlink | `09` §6 |
| Claude 的 `~/.claude/rules/*.md` 沒有 `paths` 時一律載入 | `01` §2.3 |
| `agy` 的 `~/.gemini/config/AGENTS.md` 一律生效，不需要 frontmatter | `03` |
| `agy` 的 `~/.gemini/config/rules/*.md` 沒有 `trigger` frontmatter 時會被靜默丟棄 | `03` |
| `~/.gemini/GEMINI.md` 也被 Gemini CLI 讀 | `03` |
| Copilot CLI 讀 `~/.copilot/copilot-instructions.md` | `04` |

- 只新增檔案或標記區塊，不覆寫使用者手寫的內容。
- 修改前先備份。`xa sync --remove` 移除 xa 寫入的內容。原本是空檔的會被刪除，原本沒有結尾換行的會多一個換行（`kit/README.md`）。

## 不選的做法

- **各工具用原生引用指向同一份來源**（問題 2 的選項 A）。
  - Codex 做不到。
  - `agy` 與 Copilot 的全域引用沒有實測。
  - Copilot 的 `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 不內嵌目錄內的 `AGENTS.md`（`16` C10）。
- **寫進 `~/.gemini/config/rules/`。** frontmatter 寫錯時會被靜默丟棄。
- **rulesync 的 global 模式。** 它預設整份覆蓋使用者的指令檔（`17`）。見 `0009`。

## 代價與風險

- 改了來源要執行 `xa sync`。忘記時，`xa doctor` 會回報不一致。
- 各工具的載入上限不同。`agy`：單檔 24,000 bytes，全域規則預算 20,000 tokens。Codex：32 KiB。

## 驗證

- `xa sync` 的單元測試（暫存的 home）：`kit/src/xa/sync.py`、`kit/tests/unit/test_sync.py`（commit `5261ffd`）。
- `xa sync` 本身沒有在真的 home 執行過。依 `0010`，全域層是選用。
- `16` C8（已實測）：Copilot CLI 讀 `$COPILOT_HOME/copilot-instructions.md`。
- `19`（已實測）：`agy` 1.6.0 讀 `~/.gemini/config/AGENTS.md`，模型答對探針。
