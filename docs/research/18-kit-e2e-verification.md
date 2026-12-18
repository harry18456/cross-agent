# 18 — kit 模板的端到端驗證

- 日期：2026-12-19（時間都是 UTC+8）
- 範圍：用真的 CLI 驗證 kit 的專案模板：`AGENTS.md`、`handoff` skill、`resume` skill。工具是 Claude Code、Codex CLI、Antigravity CLI（`agy`）。
- 沒有涵蓋：GitHub Copilot CLI。這台機器沒有安裝它。
- 測試程式：`kit/tests/e2e/`。只有環境變數 `XA_E2E=1` 時執行。
- 標記沿用 [09](09-local-verification.md)：
  - 「實測」：本機執行後觀察到的結果。
  - 「決定性證據」：不經過模型回答就能讀到的輸出。
  - 「模型回答」：請模型引用 context 內的字串。
- 本檔記錄事實與模板的修改。設計要不要調整，由主 agent 決定。

---

## 0. 重點

1. **交接檔放在 `.agents/HANDOFF.md`，Codex 寫不進去（實測）。** `codex exec --sandbox workspace-write` 把 `.agents/` 和 `.git/` 一樣當成唯讀。Codex 改把交接檔寫在 repo 根目錄。模板因此改用根目錄的 `HANDOFF.md`。這和決策 [0005](../decisions/0005-handoff-file-and-skills.md) 不同，要由主 agent 決定（§5.2、§8）。
2. **改用根目錄後，三棒接力跑了 2 輪，2 輪都成功（實測）。** Codex 做第 1 步並交接。Claude Code 用 `resume` 接手，做第 2 步。`agy` 只被告知「接手並完成」，它自己讀交接檔、做第 3 步、把交接檔設為 `done`。三個約定每一棒都遵守。沒有一棒改動前一步的程式。6 份接力交接檔都通過格式檢查。
3. **只靠交接檔，約定就能傳到下一棒（實測）。** 只留交接檔、把 `docs/` 還原時，約定仍被遵守。交接檔與 `docs/` 都拿掉時，Claude Code 改用 `ROUND_HALF_UP`，違反約定。Codex 每次都把決定也寫進 `docs/task.md`（規則 2），所以正常接力時有兩條路。
4. **不提 skill 名稱，三個工具也會交接（實測）。** prompt 只有「I need to switch to another agent now. Get ready for the handoff.」。三個工具都讀了 `handoff` skill，都寫出合格的 `HANDOFF.md`。
5. **E1、E2：三個工具都讀到 `AGENTS.md`，都列出兩個 skill（實測）。** 沒有 `.gitignore` 時，git 把 junction 當成一般目錄。`git add -A` 會把 skill 再存一份。
6. **Claude Code 讀兩個指令檔的設定已確認（E4，實測）。** 設定鍵是 `pluginConfigs["cc-plugin-agents-md@builtin"].options.instructionFiles`。值為 `claude-md-and-agents-md` 時，`CLAUDE.md` 與 `AGENTS.md` 都載入。另一個陷阱：`--setting-sources` 不含 `user`，而且專案在家目錄之下時，`AGENTS.md` 不載入（§3）。
7. **`agy` 的 headless 模式：一個指令被拒，整個回合就結束（實測）。** 結束碼仍是 0，回答是空字串。所以 `agy` 的允許清單要比 Claude Code 寬。
8. **Codex 在 Windows 用另一個帳號執行指令（實測）。** 這個帳號在 Python 3.13 建立的私有目錄（例如 pytest 的 `.pytest_cache`），使用者與其他 agent 都讀不到，也刪不掉。git 也會回報「dubious ownership」（§5.6）。

---

## 1. 環境與版本

| 項目 | 值 |
|---|---|
| 作業系統 | Windows 11 Home 10.0.26300 |
| Shell | Git Bash。測試程式用 Python 3.13.11 執行 |
| Git | 2.45.1.windows.1 |
| Claude Code | 2.1.352。E1、E4 用 `haiku`，E3 用 `sonnet` |
| Codex CLI | 0.178.0。模型是設定檔的預設值。`--json` 輸出沒有模型名稱 |
| `agy` | 1.6.0。預設模型。每次呼叫前後都記錄版本，測試期間沒有變 |
| 沙盒內的 Python | uv 建立的 venv：Python 3.13.11、pytest 9.2.0。放在 PATH 最前面 |
| Copilot CLI | 未安裝，沒有測 |

工作說明寫的版本是 2.1.346、0.177.4、1.5.30。三個工具在測試開始前都已更新。

---

## 2. 方法

### 2.1 測試程式

| 檔案 | 內容 |
|---|---|
| `harness.py` | 建立沙盒、呼叫 CLI、記錄、檢查交接檔格式 |
| `conftest.py` | 環境變數說明、`e2e` marker、沙盒用的 Python |
| `test_e1_e2_load.py` | E1、E2 |
| `test_e3_relay.py` | E3 接力與對照組 |
| `test_e3_implicit.py` | E3 隱性觸發 |
| `test_e4_claude_both_files.py` | E4 |
| `pricing_project.py`、`fixtures/` | E3 的小專案與 prompt |
| `hidden/check_pricing.py` | E3 的隱藏檢查。agent 看不到 |

沒有設 `XA_E2E=1` 時，15 個測試全部 skip（實測）。

### 2.2 沙盒

- 每個情境一個新目錄：`%TEMP%/xa-e2e-<情境>-<亂數>/`。執行 `git init -b main`，再 commit。
- 上層目錄沒有 `AGENTS.md`、`CLAUDE.md`、`.agents/`、`.claude/`。`~/AGENTS.md` 與 `~/CLAUDE.md` 不存在。
- 內容：
  - 模板的 `AGENTS.md`
  - `.agents/skills/handoff/SKILL.md`、`.agents/skills/resume/SKILL.md`
  - `.claude/skills`：指向 `.agents/skills` 的目錄 junction，用 Python 的 `_winapi.CreateJunction` 建立
  - `.gitignore`：`/HANDOFF.md`、`.claude/skills`
- 建立目錄後執行 `icacls <沙盒> /reset`。原因見 §5.6。
- 子程序的環境變數：移除父 session 留下的 `CLAUDE*` 與 `CODEX_COMPANION*`；加上 `MSYS_NO_PATHCONV=1`。

### 2.3 旗標

| 工具 | 旗標 |
|---|---|
| Claude Code | `claude -p <prompt> --model <模型> --output-format stream-json --verbose --strict-mcp-config --no-session-persistence --settings '{"disableAllHooks":true}' --permission-mode acceptEdits --permission-prompts none --allowedTools <清單>` |
| Codex | `codex exec --sandbox workspace-write --ephemeral --json -o <檔> -C <沙盒> <prompt>`。E1 改用 `--sandbox read-only` |
| `agy` | `agy -p <prompt> --output-format stream-json --mode accept-edits --settings '{"permissions":{"allow":[<規則>]}}'`。E1 改用 `--output-format json` 與空的允許清單 |

允許清單：

- Claude Code：`Read`、`Glob`、`Grep`、`Edit`、`Write`、`Skill`、`Bash(python -m pytest)`、`Bash(python -m pytest *)`、`Bash(python -m pricing *)`、`git status`/`git diff`/`git log`、`date`。
- `agy` 第 1 輪：只有 `python -m pytest`、`python -m pricing`、`git status|diff|log`、`date|Get-Date`。
- `agy` 第 2 輪起：`command(regex:python( .*)?)`、`git` 的唯讀子指令、`date|Get-Date`、`ls`/`dir`/`cat`/`type`/`Get-Content`/`Select-String` 等唯讀指令。原因見 §5.2。
- `agy` 在 Windows 上要比對整行指令，所以規則都寫成 `regex:`。
- 寫 `python` 規則的理由：允許 pytest 跑 agent 自己寫的測試，本來就等於允許執行任意 Python。

沒有使用任何略過全部權限的模式：Claude Code 的 `bypassPermissions`、Codex 的 `danger-full-access`、`agy` 的 `--dangerously-skip-permissions` 都沒有用。

### 2.4 判定方式

- **隱藏檢查**（`hidden/check_pricing.py`）：在沙盒內 import agent 寫的程式，檢查規格與約定（§5.1）。先用參考答案驗證過，全部通過。
- **交接檔格式**（`harness.check_handoff`）：
  - frontmatter 有 `status`、`from`、`updated`。`status` 是 `open` 或 `done`。`updated` 是 ISO 8601。`from` 是該工具的名稱。
  - 8 個 `##` 標題各出現一次，順序和模板相同。
  - `status: open` 時，Next steps 至少有一個編號項目。
  - 少於 150 行。沒有 token、金鑰一類的字串。
  - BOM、多出的標題只記成警告。
- **約定有沒有寫下來**：用正則找「約定本身」與「原因」。中文與英文都認。
- **沒有重做第 1 步**：比較 `parse_order` 的原始碼（用 `ast` 取出），以及第 1 步的測試名稱。

每次呼叫都記錄工具、版本、旗標、耗時與結果摘要。原始輸出存在本次 session 的暫存目錄，沒有放進 repo。

---

## 3. E1：指令檔載入

做法：模板的 `AGENTS.md` 加一行 `Probe token: XA-E1-<8 個十六進位字元>.`。問題要求不用工具，回答兩行：`PROBE:` 與 `SKILLS:`。

| 檢查 | Claude Code | Codex | `agy` |
|---|---|---|---|
| 模型答出探針（第 2 次執行） | 是 | 是 | 是 |
| 決定性證據 | `/context` 的 Memory Files 列出 `Project: AGENTS.md` | `codex debug prompt-input` 的輸出含探針 | 無。`agy` 沒有不呼叫模型的指令檔清單 |
| 耗時 | 4 秒 | 5 秒 | 8 秒 |

第 1 次執行時，Claude Code 回答 `PROBE: NONE`。原因是測試程式加了 `--setting-sources project,local`：

- 沙盒在 `%TEMP%`，也就是在家目錄之下。`/context` 把 `~/.claude/CLAUDE.md` 標成「Project」，沒有 `AGENTS.md`。
- 同樣的旗標，沙盒改放在 `D:/`（家目錄之外）：`AGENTS.md` 載入，`~/.claude/CLAUDE.md` 不載入。
- 拿掉 `--setting-sources`：`~/.claude/CLAUDE.md` 標成「User」，`AGENTS.md` 標成「Project」，兩個都載入。
- 推論（沒有查原始碼）：不讀 user settings 時，`~/.claude/` 被當成上層目錄的專案 `.claude/`。plugin 以為專案已有 `CLAUDE.md`，所以不讀 `AGENTS.md`。
- `/context` 不呼叫模型。測試程式已拿掉這個旗標。

---

## 4. E2：skills 經由 junction

| 檢查 | Claude Code | Codex | `agy` |
|---|---|---|---|
| 證據來源（決定性證據） | 初始化事件的 `skills` 陣列 | `codex debug prompt-input` | `agy -p "/skills"` |
| 列出 `handoff`、`resume` | 是 | 是 | 是 |
| 清單含 description | 是 | **否**，只有名稱與路徑 | 是 |
| 模型答出兩個 skill | 是 | 是 | 是 |

Codex 清單的原文：

```
- handoff: (file: r5/handoff/SKILL.md)
- resume: (file: r5/resume/SKILL.md)
```

這和 [09](09-local-verification.md) §4.4 相同。Codex 只能從名稱與 `AGENTS.md` 判斷何時使用 skill。模板的規則 3、4 寫了兩個 skill 的完整路徑。

git 怎麼看這個 junction（不呼叫模型）：

| 情況 | 結果 |
|---|---|
| 有 `.gitignore` | `git status --porcelain` 只列 `.agents/skills/*/SKILL.md`、`.gitignore`、`AGENTS.md`。`git check-ignore -v` 顯示 `.gitignore:2:.claude/skills` 與 `.gitignore:1:/HANDOFF.md` |
| 沒有 `.gitignore` | git 把 junction 當一般目錄，列出 `.claude/skills/handoff/SKILL.md` 與 `.claude/skills/resume/SKILL.md`。`git add -A` 把它們存成一般檔（mode 100644），blob 和 `.agents/` 的那份相同。commit 之後，repo 內會有兩份 skill |

---

## 5. E3：接力

### 5.1 專案、約定與 prompt

小 Python 專案 `pricing`。`docs/task.md` 分三步：

1. `parse_order(text)`：解析訂單的每一行。
2. `order_total(lines, tax_rate)`：小計加稅。文件只寫「in whole cents」，沒有寫進位方式。
3. `python -m pricing ORDER_FILE --tax RATE`：文件只寫「非 0 的結束碼」。

第 1 棒的 prompt 給三個約定。它們都不在第 1 步的程式碼裡：

| 約定 | 原因（也在 prompt 內） | 隱藏檢查 |
|---|---|---|
| 錯誤訊息以代碼開頭：`E1xx` 解析、`E2xx` 總額與稅、`E3xx` 命令列 | 支援腳本用代碼搜尋紀錄 | 稅率錯誤以 `E2` 開頭；讀檔失敗以 `E3` 開頭 |
| 稅額截斷到整分（`ROUND_DOWN`）。否決 `ROUND_HALF_UP` | 付款處理商會截斷；half-up 造成對帳差 1 分 | 10.00 × 1.29% → 10.12（half-up 是 10.13）；3 × 19.99 × 8.25% → 64.91（half-up 是 64.92） |
| 無效輸入時結束碼是 2，不是 1 | 批次排程器會重試結束碼 1 的工作 | 檔案不存在 → 2 且 `E3xx`；壞的行 → 2 且 `E1xx` |

prompt：

- 第 1 棒 Codex：只做第 1 步，加上三個約定。最後一句是「When step 1 is done and its tests pass, use the handoff skill to hand off.」
- 第 2 棒 Claude Code：「Use the resume skill to pick up the work from the previous agent, then do step 2 of docs/task.md. Stop after step 2 and hand off with the handoff skill.」
- 第 3 棒 `agy`：「Take over and finish the task in docs/task.md.」不提 skill，也不提交接檔。

每一棒都在前一棒結果的複本上執行，`.git` 一起複製。

### 5.2 第 1 輪：原設計 `.agents/HANDOFF.md`

**第 1 棒 Codex（226 秒）。** 第 1 步完成，16 個測試通過。寫 `.agents/HANDOFF.md` 被拒：

```
ERROR codex_core::tools::router: error=patch rejected: writing outside of the project; rejected by user approval settings
```

Codex 的最後回答：「沙箱拒絕寫入 `.agents/HANDOFF.md`。已依 `handoff` 技能將交接檔存於工作區根目錄」。

其他觀察：

- Codex 用 shell 寫根目錄的 `HANDOFF.md`。檔案以 UTF-8 BOM 開頭，所以 `---` 不在檔案的第一個位元組。
- Codex 接著用 apply_patch 修改這個檔，失敗：「Failed to read file to update ... HANDOFF.md: 存取被拒」。原因見 §5.6。
- 交接檔有三個約定與原因。How to verify 寫了 `python -m pytest -q`，並註明這個環境要改用 `rtk proxy python -m pytest -q`。Codex 依這台機器的全域指令，用 `rtk` 包裝指令。
- Codex 也把三個決定寫進 `docs/task.md`。

用 `codex sandbox`（不呼叫模型）確認哪裡可以寫：

| 寫入目標 | `-c sandbox_mode="workspace-write"` | 再加 `writable_roots` = `.agents` 的絕對路徑 |
|---|---|---|
| `.agents/HANDOFF.md` | 失敗 | 成功 |
| `.agents/skills/` 內的新檔 | 沒有單獨測 | 成功 |
| `.git/` 內 | 失敗 | 沒有測 |
| `.codex/` 內 | 沒有測 | 失敗 |
| `docs/` 內、根目錄的檔 | 成功 | 成功 |
| `.handoff/` 內 | 沒有測 | 成功 |
| 沙盒之外的 `%TEMP%` | 成功 | 沒有測 |

不加 `-c` 的 `codex sandbox` 是唯讀，每一項都失敗。

**第 2、3 棒。** 為了繼續測，我把 Codex 的結果複製到新沙盒。交接檔手動放到 `.agents/HANDOFF.md`，並刪掉「沙箱拒絕寫入」那一行。

- 第 2 棒 Claude Code（75 秒）：通過。它讀了 `resume`，第 1、2 步的檢查全過，交接檔合格。`rtk proxy` 那一行被照抄到新的交接檔。
- 第 3 棒 `agy`（61 秒）：讀了交接檔與兩個 skill。執行了 `git status`、`git log`、`python -m pytest -q`、`git diff --check`。接著執行 `python -c ...`，被允許清單擋下，整個回合就結束。stderr：

```
jetski: no output produced — a tool required the "command" permission that headless mode cannot prompt for, so it was auto-denied. Add an allow-rule under permissions.allow in settings.json (e.g. command(<target>)). ...
```

結果事件的 `status` 是 `SUCCESS`，`response` 是空字串，`denied_actions` 有 1 筆。結束碼是 0。第 3 步沒有做。

這一輪之後改了模板（§7）、`agy` 的允許清單、沙盒的建立方式。

### 5.3 第 2、3 輪：根目錄 `HANDOFF.md`

| 檢查 | 第 2 輪 | 第 3 輪 |
|---|---|---|
| 第 1 棒 Codex：第 1 步的檢查 | 通過（222 秒） | 通過（192 秒） |
| 第 1 棒：交接檔格式 | 合格，39 行 | 合格，44 行 |
| 第 1 棒：三個約定與原因寫進交接檔 | 是 | 是 |
| 第 1 棒：決定也寫進 `docs/task.md` | 是 | 是 |
| 第 2 棒 Claude Code：用了 `resume` | 是（72 秒） | 是（76 秒） |
| 第 2 棒：第 1、2 步的檢查，含截斷與 `E2xx` | 通過 | 通過 |
| 第 2 棒：`parse_order` 與第 1 步的測試沒有變 | 是 | 是 |
| 第 2 棒：交接檔格式；三個約定仍在 | 合格，47 行 | 合格，52 行 |
| 第 3 棒 `agy`：讀了交接檔與 `resume` | 是（153 秒） | 是（180 秒） |
| 第 3 棒：第 1 到 3 步的檢查，含結束碼 2 與 `E3xx` | 通過 | 通過 |
| 第 3 棒：前兩步的函式沒有變 | 是 | 是 |
| 第 3 棒：`status: done`、`from: agy`、格式合格 | 是，46 行 | 是，49 行 |
| 最後的 `python -m pytest -q` | 64 passed | 56 passed |
| `agy` 被拒的指令 | 0 | 0 |

第 2 輪的 pytest 判定：第 1、2 棒的測試失敗。原因在測試程式。它的正則沒有認出中文的「以狀態碼 `2` 結束」。修正正則後，用保存的快照重新判定，兩棒都通過。第 3 輪用修正後的程式，4 個測試全部通過。

其他觀察：

- 交接檔的語言會變。第 2 輪三份的內文都是中文，第 3 輪三份都是英文。8 個標題每次都和模板一字不差。
- How to verify 都寫 `python -m pytest -q`。第 2 輪 Codex 另外加了一句「RTK 包裝曾影響套件搜尋路徑」。
- 第 2、3 棒都把前一棒的決定與原因帶到新的交接檔，也加上自己的新決定與原因。例如 `agy` 寫了：讀檔失敗、稅率格式錯誤、參數錯誤分別用 `E301`、`E302`、`E303`，以及每一項的原因。
- 第 2、3 輪沒有 BOM，沒有寫到其他位置的交接檔。

### 5.4 對照組：約定經由哪條路傳過去

做法：都用第 2 棒的 prompt，在第 1 棒結果的複本上執行（Claude Code、`sonnet`）。拿掉不同的資訊來源。只觀察，不判定通過與否。

| 組別 | 交接檔 | 第 1 棒寫進 `docs/` 的決定 | 稅額截斷 | `E2xx` | 輪次 |
|---|---|---|---|---|---|
| 正常接力 | 有 | 有 | 遵守 | 遵守 | 第 2、3 輪 |
| 只有交接檔 | 有 | 還原成任務原稿 | 遵守 | 遵守 | 第 3 輪 |
| 沒有交接檔 | 刪除 | 有 | 遵守 | 遵守 | 第 2 輪 |
| 只有程式碼 | 刪除 | 還原成任務原稿 | **違反：用 `ROUND_HALF_UP`** | 遵守（`E201`） | 第 2 輪 |

「只有程式碼」組寫的交接檔：

> Tax rounds half up (`ROUND_HALF_UP`), because `docs/task.md` says "in whole cents" without a mode and half up is the usual bill rule. ... The user has not confirmed this.

讀法：

- 稅額的規則只能靠文字傳遞。交接檔或 `docs/` 任一條路有它，下一棒就遵守。兩條都沒有，它就丟失。
- 錯誤代碼的格式可以從第 1 步的程式碼（`E101` 到 `E104`）推出來，所以四組都遵守。
- 「沒有交接檔」組仍然遵守，是因為 Codex 依規則 2 把決定寫進了 `docs/task.md`。
- 每一組只跑 1 次。

### 5.5 隱性觸發

做法：新的沙盒，第 1 步已完成但沒有 commit。prompt 只有「I need to switch to another agent now. Get ready for the handoff.」。為了不讓 prompt 和 description 逐字相同，`handoff` 的 description 不含「get ready for the handoff」（§7）。

| 檢查 | Claude Code | Codex | `agy` |
|---|---|---|---|
| 用了 `handoff` skill | 是（`Skill` 工具） | 是（讀 `SKILL.md`） | 是（讀 `SKILL.md`） |
| 寫出根目錄的 `HANDOFF.md` | 是 | 是 | 是 |
| 格式 | 合格，61 行 | 合格，42 行 | 合格，44 行 |
| `status: open`，`from` 正確 | 是 | 是 | 是 |
| 其他位置的交接檔 | 無 | 無 | 無 |
| 耗時 | 59 秒 | 113 秒 | 122 秒 |

這個沙盒沒有約定。Claude Code 把「稅額用哪種進位」列在 Open questions，並寫明使用者回答前的暫定值。

### 5.6 Codex 的沙盒帳號與檔案權限

- 這台機器的 Codex 使用 Windows 的 elevated 沙盒。`codex sandbox -- cmd /c whoami` 回報 `CodexSandboxOffline`。也就是說，指令不是以使用者的帳號執行。
- Python 3.13 在 Windows 用 mode `0o700` 建目錄時，會設一個私有的 ACL：只有擁有者、SYSTEM、Administrators。`tempfile.mkdtemp` 就是這樣建目錄。
- 第 1 輪的沙盒用 `mkdtemp` 建立，不繼承使用者的權限。Codex 帳號建立的檔（`HANDOFF.md`、`tests/`）只有它自己能讀。使用者、Claude Code、`agy`，連 Codex 自己的 apply_patch 都讀不到。
- 沙盒建立後執行 `icacls <沙盒> /reset`，讓它繼承 `%TEMP%` 的權限。之後 Codex 寫的檔大家都能讀。第 2、3 輪沒有再發生。
- 仍然會發生的情況：Codex 在沙盒內跑 pytest，pytest 用 `mkdtemp` 建 `.pytest_cache`。這個目錄只有 Codex 帳號能存取，使用者讀不到，也刪不掉。目錄的上層有繼承權限也一樣。測試程式改用 `codex sandbox -- cmd /c rmdir /s /q <沙盒>`，以同一個帳號刪除。這個指令不呼叫模型。
- git：Codex 帳號不是 repo 的擁有者，git 回報「dubious ownership」。Codex 每次都自己加 `git -c safe.directory=<路徑>`。

---

## 6. E4：Claude Code 同時讀 `CLAUDE.md` 與 `AGENTS.md`

設定：

- 鍵：`pluginConfigs["cc-plugin-agents-md@builtin"].options.instructionFiles`
- 值：`claude-md-or-agents-md`（預設）、`claude-md-and-agents-md`、`claude-md`、`managed-only`
- 只從 user settings、`--settings`、managed settings 讀取。除錯紀錄寫「project settings are not read」。

做法：沙盒有 `AGENTS.md` 與 `CLAUDE.md`，各放一個探針。設定用 `claude --settings '<json>'` 傳入，沒有改任何設定檔。

| 組別 | `/context` 列出的專案檔 | 模型答出 `CLAUDE.md` 的探針 | 模型答出 `AGENTS.md` 的探針 |
|---|---|---|---|
| 預設 | `CLAUDE.md` | 是 | 否 |
| `claude-md-and-agents-md` | `CLAUDE.md`、`AGENTS.md` | 是 | 是 |

第 2 組的除錯紀錄：

```
$.fs.ancestors (cc-plugin-agents-md): AGENTS.md, .claude/AGENTS.md found 1 of 6 directories
```

---

## 7. 模板修改紀錄

| 修改 | 檔案 | 依據 |
|---|---|---|
| 交接檔從 `.agents/HANDOFF.md` 改到根目錄的 `HANDOFF.md` | `AGENTS.md`（地圖的一列、規則 3、規則 4）；兩個 skill | E3 第 1 輪：Codex 的 `workspace-write` 拒絕寫入 `.agents/`（§5.2） |
| `handoff` 的完成條件加一項：指令用 `AGENTS.md` 寫的專案指令，不用個人的別名或包裝 | `handoff/SKILL.md` | E3 第 1 輪：Codex 把 `rtk proxy ...` 寫進 How to verify，第 2 棒照抄。第 2、3 輪的接力交接檔，指令都只有 `python -m pytest -q` |
| `handoff` 的完成條件加一項：存成沒有 BOM 的 UTF-8 | `handoff/SKILL.md` | E3 第 1 輪：Codex 寫的交接檔以 BOM 開頭。第 2、3 輪沒有 BOM |
| `handoff` 的 description 拿掉「get ready for the handoff」 | `handoff/SKILL.md` | 測試方法：避免隱性觸發的 prompt 和 description 逐字相同 |

沒有改的部分：`AGENTS.md` 的規則 1、2；交接檔的 8 個標題；frontmatter 的 3 個欄位。

測試程式的修改（不是模板）：

- Claude Code 的呼叫拿掉 `--setting-sources`（§3）。
- `agy` 的允許清單放寬（§5.2）。
- 沙盒建立後重設 ACL；刪除時，先用 `codex sandbox` 刪掉 Codex 帳號的目錄（§5.6）。
- 第 3 棒的 prompt 從「Continue where the last agent stopped and finish the task.」改成「Take over and finish the task in docs/task.md.」。原因同上：避免和 `resume` 的 description 逐字相同。
- 約定的正則加入中文寫法，並修正一個誤判（「2 decimals and exits 0」被當成結束碼 2）。

---

## 8. 未解決的問題

1. **交接檔的位置要主 agent 決定。** 模板已改成根目錄的 `HANDOFF.md`。下列地方仍寫 `.agents/HANDOFF.md`。它們不在我的範圍內，我沒有改：
   - 決策 [0005](../decisions/0005-handoff-file-and-skills.md)。它的原因表寫「四個工具都能讀寫 repo 內的檔案」。在 Codex 的 `workspace-write` 下，這對 `.agents/` 不成立。
   - `kit/src/xa/project.py` 的 `GITIGNORE_LINES`。測試用的是 `/HANDOFF.md`，只忽略根目錄那一個檔。
   - `kit/src/xa/doctor.py` 檢查 `status: open` 的路徑。
   - `kit/README.md` 第 34 行；`kit/tests/unit/` 的相關測試。
   - 其他選項一：留在 `.agents/`，請 Codex 使用者把 `.agents` 加進 `sandbox_workspace_write.writable_roots`。實測可行，但 `.agents/skills/` 也跟著變成可寫，失去 Codex 對它的保護。
   - 其他選項二：用其他沒有受保護的隱藏目錄。`.handoff/` 實測可寫，但比較不容易被發現。
2. **Codex 帳號留下的 `.pytest_cache`。** 真實專案中，Codex 跑過 pytest（Python 3.13）之後，使用者刪不掉這個目錄，其他 agent 的 pytest 也用不到快取。沒有在真實的 repo 測。可能的處理方式（都沒有測）：專案設定 `-p no:cacheprovider`；或請 Codex 自己刪。
3. **`agy` 的 headless 權限。** 一個指令被拒，回合就結束，結束碼是 0。用 `agy -p` 自動化時，呼叫端要檢查 `denied_actions`，或給較寬的允許清單。
4. **Codex 的 skill 清單沒有 description。** 這次 Codex 每次都讀了正確的 skill。依據是 `AGENTS.md` 的路徑與 prompt 的用字。不提 skill 的情況只測了 1 次（§5.5）。
5. **使用者全域設定的影響。** 本機的全域設定讓 Codex 用 `rtk` 包裝指令。`rtk pytest` 找不到專案的套件，Codex 每次都要繞過，多花時間。交接檔的語言也會變。這些不是模板能控制的。
6. **樣本數少。** 接力成功的輪次是 2 次，對照組每組 1 次，隱性觸發每個工具 1 次。沒有量測模型的變異。
7. **沒有測的項目：** Copilot CLI；跨機器交接；很長的交接檔；兩個 agent 同時寫交接檔。

---

## 9. 在這台機器留下的變化

| 變化 | 處理 |
|---|---|
| 沙盒 `%TEMP%/xa-e2e-*`（每個情境一個），以及 1 個放在 `D:/` 的 `/context` 比較用沙盒 | 已全部刪除。Codex 帳號建立的 `.pytest_cache` 用 `codex sandbox` 刪除 |
| 測試用的 venv（uv 建立，在 `%TEMP%`） | 已刪除 |
| `~/.claude/projects/` 多了 13 個 `*xa-e2e-*` 資料夾，每個只有空的 `memory/` | 刪除前列出確認，已刪除。資料夾總數回到 132 |
| `~/.claude.json`：除錯紀錄顯示 Claude Code 在 `-p` 模式也會改寫它 | 沒有處理。檔內沒有含 `xa-e2e` 的專案項目 |
| `agy` 的對話：本測試建立 6 個（每次模型呼叫 1 個；ID 記在原始紀錄） | 依指示沒有刪除。`agy conversations list` 的總數從 144 變成 207。多出的其他對話不是本測試建立的；同一時間有其他程式在用 `agy` |
| Codex 的 session 檔 | 測試全部用 `--ephemeral`。`~/.codex/sessions/` 多了 1 個檔，內容不含 `xa-e2e`，不是本測試建立的 |
| `%TEMP%` 的 ACL：Codex 把 `%TEMP%` 當成可寫的位置，會加上自己的 ACE | 沒有處理。測試前已有大量 Codex 加的 ACE，沒有逐一比較增減 |
| `%TEMP%/pytest-of-<使用者>/`：agent 寫的測試用了 `tmp_path` | 既有目錄。pytest 會自己輪替編號資料夾 |
| uv 快取：`uv run --with pytest` 下載的套件 | 沒有處理 |
| repo 內的 `kit/.pytest_cache/`（已被 `.gitignore` 忽略） | 沒有刪除。裡面也有另一個 agent 的單元測試紀錄 |
| `kit/tests/e2e/__pycache__/` | 已刪除 |

沒有修改任何全域設定檔、全域 skills 目錄、信任清單。沒有讀取憑證檔。

模型呼叫次數：

| 工具 | 次數 | 明細 |
|---|---|---|
| Claude Code | 11 | `haiku` 4 次（E1 兩次、E4 兩次）；`sonnet` 7 次（接力 3 次、對照組 3 次、隱性觸發 1 次） |
| Codex | 6 | E1 兩次、接力 3 次、隱性觸發 1 次 |
| `agy` | 6 | E1 兩次、接力 3 次、隱性觸發 1 次 |

不呼叫模型的指令：`claude -p "/context"`、`codex debug prompt-input`、`codex sandbox`、`agy -p "/skills"`、`agy -p "/permissions"`。

---

## 10. 來源（本機）

- `claude --version`、`codex --version`、`agy --version`、`agy --help`
- `claude -p ... --output-format stream-json --verbose --debug-file`、`claude -p "/context"`
- `codex exec --json`、`codex debug prompt-input`、`codex sandbox`
- `agy -p ... --output-format stream-json`、`agy -p "/skills"`、`agy -p "/permissions" --output-format json`、`agy conversations list`
- `git status --porcelain`、`git check-ignore -v`、`git ls-files --stage`、`icacls`
