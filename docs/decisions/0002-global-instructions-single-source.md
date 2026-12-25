# 0002 全域指令：一份來源，寫到四個工具

- 狀態：已實作
- 日期：2026-12-19
- 修訂：2026-12-19。依程式碼審查，加入環境變數的處理，並寫明 `--remove` 的限制。同日依 `20`、`22`、`23` 的查證與實測，重寫設定資料夾變數的規則（第 5 點）。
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
5. 工具的設定資料夾被搬動時，xa 寫到工具實際會讀的位置：

| 工具 | 搬動的方式 | xa 寫到哪裡 |
|---|---|---|
| Claude Code | 環境變數 `CLAUDE_CONFIG_DIR`，或 `settings.json` 的 `env.CLAUDE_CONFIG_DIR` | `<該資料夾>/rules/xa-shared.md` |
| Codex CLI | `CODEX_HOME` | `$CODEX_HOME/AGENTS.md` |
| Copilot CLI | `COPILOT_HOME` | `$COPILOT_HOME/copilot-instructions.md` |
| `agy` | 沒有這種變數 | 不變 |

   - **Claude Code 的資料夾怎麼決定：** 起點是環境變數的值，沒有就是 `~/.claude`。起點的 `settings.json` 有 `env.CLAUDE_CONFIG_DIR` 時，改用它。xa 只跟隨這一步，也只讀這一個鍵，因為 `env` 裡的其他值可能是機密。
   - **值的規則，三個變數相同：** 不展開 `~`。空字串算沒有設定。必須是絕對路徑，而且資料夾已經存在。
   - **值不符合時：** xa 不寫那個工具的目標，也不退回預設位置。`xa sync` 把它列為被拒絕並說明原因，其他工具照常處理。`xa doctor` 發 warning。xa 不建立那個資料夾。
   - **指定 `--home` 或 `XA_HOME` 時：** xa 不跟隨任何變數或設定檔，一律用 `<home>` 底下的預設位置。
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

### 設定資料夾變數的規則從哪裡來

- 三個工具都不展開 `~`：值以 `~` 開頭時，工具把它當成目前資料夾底下的相對路徑，結果隨啟動的位置而變（`22` §3、§5、§6，`23` §3.6、§4.5、§5.3，已實測）。xa 展開它的話，會寫到工具不讀的位置。
- 資料夾不存在時，Codex 啟動失敗（`22` §5，已實測）。xa 替使用者建立它，等於幫忙把錯誤的設定變成「看起來正常」。
- 設了 `CLAUDE_CONFIG_DIR` 之後，Claude Code 不再讀 `~/.claude` 的指令檔（2.1.347 起，`20` §2.2），所以退回預設位置沒有用。
- 指定 `--home` 時不跟隨，是隔離的保證：`AGENTS.md` 規則 7 要求手動測試一律加 `--home`，這時 xa 不能因為環境變數而寫到 home 以外。

## 不選的做法

- **各工具用原生引用指向同一份來源**（問題 2 的選項 A）。
  - Codex 做不到。
  - `agy` 與 Copilot 的全域引用沒有實測。
  - Copilot 的 `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 不內嵌目錄內的 `AGENTS.md`（`16` C10）。
- **寫進 `~/.gemini/config/rules/`。** frontmatter 寫錯時會被靜默丟棄。
- **rulesync 的 global 模式。** 它預設整份覆蓋使用者的指令檔（`17`）。見 `0009`。

## 代價與風險

- 改了來源要執行 `xa sync`。忘記時，`xa doctor` 會回報不一致。
- `CLAUDE_CONFIG_DIR` 只跟隨一步。生效資料夾的 `settings.json` 又指向別處時，Claude Code 會不會再跟隨沒有測過；`xa doctor` 這時發 info，並建議用 `claude auth status` 的 `configDirectory` 確認。
- 搬動之後，舊位置留下的 `xa-shared.md` 不會自動刪除。`xa doctor` 發 info。
- 這些規則只在 Windows 與 Linux（WSL）對照過工具的實際行為。macOS 沒有實測。
- 各工具的載入上限不同。`agy`：單檔 24,000 bytes，全域規則預算 20,000 tokens。Codex：32 KiB。

## 驗證

- `xa sync` 的單元測試（暫存的 home）：`kit/src/xa/sync.py`、`kit/tests/unit/test_sync.py`（commit `9c6fcf2`）。
- `xa sync` 本身沒有在真的 home 執行過。依 `0010`，全域層是選用。
- `16` C8（已實測）：Copilot CLI 讀 `$COPILOT_HOME/copilot-instructions.md`。
- `19`（已實測）：`agy` 1.6.0 讀 `~/.gemini/config/AGENTS.md`，模型答對探針。
- 設定資料夾變數的規則：`kit/tests/unit/test_tool_dirs.py`（84 個案例，暫存的 home）。主 agent 另外用假的家目錄手動試了 5 種情境，都只用 `--dry-run`：變數有效、值以 `~` 開頭、寫在 `settings.json`（同一個 `env` 裡另放一個假的機密，輸出沒有出現）、`CODEX_HOME` 指向不存在的資料夾（沒有被建立）、指定 `--home`（全部不跟隨）。
- 工具本身的行為：`22`（已實測，Windows）、`23`（已實測，Linux）。
