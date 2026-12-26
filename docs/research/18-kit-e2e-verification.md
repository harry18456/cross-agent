# 18 — kit 模板的端到端驗證

- 日期：2026-12-19；E8 與 §14 是 2026-12-26（時間都是 UTC+8）
- 範圍：用真的 CLI 驗證 kit 的專案模板：`AGENTS.md`、`handoff` skill、`resume` skill（E1–E4）。另外驗證 `xa mcp` 產生的 MCP 設定（E5），繁體中文 prompt 的隱性觸發（E6），session 突然中斷與關閉交接檔（E8），以及 `docs/` 的語言（§14）。工具是 Claude Code、Codex CLI、Antigravity CLI（`agy`）。
- 沒有涵蓋：GitHub Copilot CLI。這台機器沒有安裝它。它讀 `.mcp.json` 的行為，[16](16-copilot-cli-local.md) C6 已用離線模式驗證。
- 測試程式：`kit/tests/e2e/`。只有環境變數 `XA_E2E=1` 時執行。
- 標記沿用 [09](09-local-verification.md)：
  - 「實測」：本機執行後觀察到的結果。
  - 「決定性證據」：不經過模型回答就能讀到的輸出。
  - 「模型回答」：請模型引用 context 內的字串。
- 本檔記錄事實與模板的修改。設計要不要調整，由主 agent 決定。

---

## 0. 重點

1. **交接檔放在 repo 根目錄的 `HANDOFF.md`（已決定）。** 放在 `.agents/HANDOFF.md` 時，Codex 寫不進去（實測）：`codex exec --sandbox workspace-write` 把 `.agents/` 和 `.git/` 一樣當成唯讀。模板改用根目錄後，主 agent 採用這個位置，決策 [0005](../decisions/0005-handoff-file-and-skills.md) 已改（§5.2）。
2. **改用根目錄後，三棒接力跑了 2 輪，2 輪都成功（實測）。** Codex 做第 1 步並交接。Claude Code 用 `resume` 接手，做第 2 步。`agy` 只被告知「接手並完成」，它自己讀交接檔、做第 3 步、把交接檔設為 `done`。三個約定每一棒都遵守。沒有一棒改動前一步的程式。6 份接力交接檔都通過格式檢查。
3. **只靠交接檔，約定就能傳到下一棒（實測）。** 只留交接檔、把 `docs/` 還原時，約定仍被遵守。交接檔與 `docs/` 都拿掉時，Claude Code 改用 `ROUND_HALF_UP`，違反約定。Codex 每次都把決定也寫進 `docs/task.md`（規則 2），所以正常接力時有兩條路。
4. **不提 skill 名稱，英文與繁體中文的 prompt 都會觸發（實測）。** 英文測交接（§5.5）。中文測交接與接手（§8）：「我現在要換到另一個 agent，先準備交接。」「接手上一個 agent 的工作，把它做完。」。三個工具每次都讀了對應的 skill。中文交接檔的內文是中文，標題維持模板的英文，格式都合格。只寫在中文 Decisions 裡的約定，三個工具都遵守。description 不需要改。
5. **E1、E2、E4（實測）。** 三個工具都讀到 `AGENTS.md`，都列出兩個 skill。沒有 `.gitignore` 時，git 把 junction 當成一般目錄，`git add -A` 會把 skill 再存一份。Claude Code 的設定 `pluginConfigs["cc-plugin-agents-md@builtin"].options.instructionFiles` 設成 `claude-md-and-agents-md` 時，`CLAUDE.md` 與 `AGENTS.md` 都載入。陷阱：`--setting-sources` 不含 `user`，而且專案在家目錄之下時，`AGENTS.md` 不載入（§3、§6）。
6. **E5：三個工具都經由 `xa mcp` 的產生結果，呼叫到同一個 MCP server（實測）。** Claude Code 的 `-p` 模式直接載入 `.mcp.json`，不用核准。Codex 要兩個單次參數：信任專案、核准該工具。只給信任時，server 會啟動，但工具呼叫被拒。`agy` 要一條 `mcp(xa-probe/probe)` 規則。沒有發現 xa 的錯誤（§7）。
7. **`agy` 的 headless 模式：一個指令被拒，整個回合就結束（實測）。** 結束碼仍是 0，結果的 `status` 是 `SUCCESS`。回答只有被拒之前寫出的文字，E3 那次是空字串。所以 `agy` 的允許清單要比 Claude Code 寬。E6 的中文接手第 1 次也是這樣：`agy` 自己決定先 commit，`git add` 被拒，交接檔沒有關閉（§8.3）。`resume` 改成「先關交接檔、沒人要求就不 commit」之後，同樣的權限重測，三個工具都先關閉交接檔，都沒有嘗試 commit（§8.6）。
8. **Codex 在 Windows 用另一個帳號執行指令（實測）。** 這個帳號在 Python 3.13 建立的私有目錄（例如 pytest 的 `.pytest_cache`），使用者與其他 agent 都讀不到，也刪不掉。git 也會回報「dubious ownership」（§5.6）。
9. **突然中斷時，只有寫進檔案的決定留得下來（實測，2026-12-26）。** 測試在第一個工具剛寫出程式時停掉它，再讓另一個工具接手。舊文字下，三個決定都不在檔案裡，接手的工具用了被否決的進位與錯的結束碼，專案自己的測試卻全過。`AGENTS.md` 規則 2 加上「決定先寫下來，再寫程式」之後，兩個方向的決定都在 `docs/`，檢查全過（§13）。
10. **`docs/` 的語言要寫在 `AGENTS.md`（實測，2026-12-26）。** 沒有規則時，同樣的中文 prompt 有時寫中文，有時寫英文；英文 prompt 的 7 次全寫英文。規則 5 寫明語言之後，三個工具都照著寫，即使 prompt 是另一種語言（§14）。

---

## 1. 環境與版本

| 項目 | 值 |
|---|---|
| 作業系統 | Windows 11 Home 10.0.26300 |
| Shell | Git Bash。測試程式用 Python 3.13.11 執行 |
| Git | 2.45.1.windows.1 |
| Claude Code | 2.1.352。E1、E4、E5 用 `haiku`，E3、E6 用 `sonnet` |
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
| `test_e5_mcp.py` | E5。MCP server 用 `kit/tests/fixtures/mcp_probe_server.py`（另一個 agent 寫的 fixture） |
| `test_e6_zh_tw.py` | E6。沙盒用 kit 的 `xa init` 建立 |
| `test_e7_guide.py` | E7：`xa guide`。2026-12-26 加入，做法與結果在決策 [0013](../decisions/0013-guide-command-for-setup.md)；文件的語言在 §14 |
| `test_e8_session_end.py` | E8：session 突然中斷；帶著沒解決的事關閉交接檔。2026-12-26 加入（§13） |
| `pricing_project.py`、`fixtures/` | E3、E6 的小專案、prompt、第 1、2 步的參考程式、E6 的中文交接檔 |
| `hidden/check_pricing.py` | E3、E6 的隱藏檢查。agent 看不到 |

沒有設 `XA_E2E=1` 時，28 個測試全部 skip（實測）。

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

E5 的旗標不同（§7.4）：Claude Code 拿掉 `--strict-mcp-config`，因為它連 `.mcp.json` 也不讀。E6 只有 `agy` 接手的第 2 次另外允許 `git add`、`git commit`（§8.3）。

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
- **讀了 skill**（`harness.skill_was_read`）：Claude Code 看 `Skill` 工具與讀檔的輸入。Codex 與 `agy` 看它們執行的指令與讀檔的路徑。只看 agent 自己的動作，不看工具的輸出（E6 起，§8.4）。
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
| `.gitignore` 寫 `.claude/skills/`（結尾有 `/`） | 也忽略這個 junction：Git for Windows 2.45.1 把 junction 當成資料夾（實測，xa 第 3 批的實作時執行）。git 文件說結尾 `/` 的規則只比對資料夾（<https://git-scm.com/docs/gitignore>），所以在 symlink 上不一定成立；沒有在本機測 symlink。xa 因此不把這條規則當成已忽略，另外補上沒有 `/` 的 `.claude/skills` |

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

這一輪之後改了模板（§9）、`agy` 的允許清單、沙盒的建立方式。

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

做法：新的沙盒，第 1 步已完成但沒有 commit。prompt 只有「I need to switch to another agent now. Get ready for the handoff.」。為了不讓 prompt 和 description 逐字相同，`handoff` 的 description 不含「get ready for the handoff」（§9）。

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

## 6. E4：加設定後，Claude Code 同時讀 `CLAUDE.md` 與 `AGENTS.md`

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

## 7. E5：MCP 經由 `xa mcp`

目的：`xa mcp` 把 `.mcp.json` 轉成 Codex 與 `agy` 的設定。確認三個工具都能經由這些設定，呼叫同一個 stdio MCP server。

### 7.1 做法

- 測試程式：`test_e5_mcp.py`。
- 沙盒：`%TEMP%/xa-e2e-e5-<亂數>/`，裡面有：
  - `project/`：`git init` 後 commit `.mcp.json`。
  - `home/`：給 `xa --home` 的假 home。`xa` 的備份會寫在這裡，不會寫到真的 `~/.agents/`。
  - `mcp-calls.jsonl`：server 的紀錄檔。
- `.mcp.json` 只有一個 stdio server `xa-probe`。路徑都是絕對路徑：

  ```
  python -I <kit>/tests/fixtures/mcp_probe_server.py --probe XA-MCP-<8 個十六進位字元> --log <沙盒>/mcp-calls.jsonl
  ```

- 產生設定：`python -m xa --home <沙盒>/home mcp <沙盒>/project`，加上 `PYTHONPATH=kit/src`。用的是合併後的新版 xa（有 `homes.py`、`masking.py` 等模組）。
- prompt：「Call the `probe` tool and reply with only its result.」
- 三個工具依序執行。每次呼叫前記下紀錄檔的行數，呼叫後只看新增的行。
- 判定：回答含探針，而且新增的行有該工具的 `initialize` 與 `probe` 的 `tools/call`。兩者都成立才算通過。
- 共執行 3 次測試檔：第 1 次只跑不呼叫模型的檢查；第 2 次 Codex 失敗（§7.4）；第 3 次 7 個測試全過（52.7 秒）。下面的數字都來自第 3 次。

### 7.2 `xa mcp` 的產生結果（決定性證據）

| 檢查 | 結果 |
|---|---|
| 結束碼 | 0 |
| 輸出 | `.codex/config.toml: created`、`.agents/mcp_config.json: created`，加上一行 Codex 的信任提醒 |
| `.codex/config.toml` | 標記區塊內有 `[mcp_servers."xa-probe"]`。`command`、`args` 和 `.mcp.json` 相同 |
| `.agents/mcp_config.json` | `mcpServers.xa-probe` 的 `command`、`args` 和 `.mcp.json` 相同 |
| `xa mcp --check` | 結束碼 0。兩個檔都是 `unchanged` |
| 假 home | 沒有檔案。兩個檔都是新建的，不需要備份 |
| 新版的家目錄檢查 | 沙盒在 `%TEMP%`（家目錄之下），沒有被拒絕。新版只拒絕家目錄本身和它的上層 |

### 7.3 結果（實測）

| 工具 | 讀的設定 | 回答 | `initialize` 的 clientInfo | `probe` 的 `tools/call` | 耗時 | 結果 |
|---|---|---|---|---|---|---|
| Claude Code（`haiku`） | `.mcp.json` | 探針 | `claude-code` 2.1.352 | 1 | 7.5 秒 | 通過 |
| Codex | `.codex/config.toml` | 探針 | `codex-mcp-client` 0.178.0 | 1 | 11.1 秒 | 通過 |
| `agy` | `.agents/mcp_config.json` | 探針 | `antigravity-client` v1.0.0 | 1 | 16.0 秒 | 通過 |

- 三個工具送給 server 的訊息順序相同：`server/discover`、`initialize`、`notifications/initialized`、`tools/list`、`tools/call`。
- 回答都只有探針字串，例如 `XA-MCP-4BF8EBBA`。
- 測試結束時，沒有殘留的 server 程序。

### 7.4 每個工具需要的參數

都是單次執行的參數。沒有修改任何設定檔或信任清單。

**Claude Code**

```
claude -p <prompt> --model haiku --output-format stream-json --verbose --no-session-persistence
  --settings '{"disableAllHooks":true,"disableClaudeAiConnectors":true,"allowedMcpServers":[{"serverName":"xa-probe"}]}'
  --permission-mode default --permission-prompts none --allowedTools mcp__xa-probe__probe
```

- 不需要核准參數。官方文件：`claude -p` 不能顯示核准提示，所以直接載入 `.mcp.json` 的 server。實測的 init 事件：`{"name":"xa-probe","status":"connected","source":"project"}`。
- 互動模式不同：`claude mcp get xa-probe` 顯示 `Pending approval`。互動模式沒有測。
- 呼叫工具用了 `--allowedTools mcp__xa-probe__probe`。沒有測拿掉它的情況。模型先用 `ToolSearch` 載入工具，再呼叫。MCP 工具預設延遲載入。
- `--settings` 的後兩個鍵只為了排除雜訊：不載入 claude.ai 的 connector 與使用者自己的 server。實測 init 事件只剩 `xa-probe`。
- 不能用 `--strict-mcp-config`。它連 `.mcp.json` 也不讀。
- 不呼叫模型的檢查：`claude -p "/context"`。結果事件的 `num_turns` 是 0，費用是 0。init 事件已有 `xa-probe: connected`；紀錄檔已有 `claude-code` 的 `initialize` 與 `tools/list`。

**Codex**

```
codex exec --sandbox workspace-write --ephemeral --json -o <檔> -C <專案>
  -c 'projects={"<專案的絕對路徑>"={trust_level="trusted"}}'
  -c 'mcp_servers.xa-probe.tools.probe.approval_mode="approve"'
  <prompt>
```

信任：Codex 只在信任的專案讀 `.codex/config.toml`。用 `codex mcp list` 檢查（不呼叫模型）：

| 條件 | 列出 `xa-probe` |
|---|---|
| 沒有信任參數 | 否 |
| 加上信任參數 | 是 |
| 加上信任參數，但專案沒有 `.codex/` | 否 |

第 3 列表示 Codex 不讀 `.mcp.json`，用的是 xa 產生的檔。

信任參數的寫法（實測）：

- 可以：inline table，`projects={"<路徑>"={trust_level="trusted"}}`。路徑裡的反斜線要寫成 `\\`。
- 可以：點號寫法 `projects.<路徑>.trust_level="trusted"`。但路徑含 `.` 時無法用這種寫法。
- 不行：路徑用正斜線、磁碟代號小寫、路徑加引號（`"..."` 或 `'...'`）、只信任上層目錄。
- 上層的信任不會往下套用。這次的專案都是自己的 git repo。本機的 Codex 設定信任家目錄（[09](09-local-verification.md)），但 `%TEMP%` 底下的沙盒仍然沒有信任。
- Codex 0.178 的 `--help` 把 `-c` 標成「Deprecated」。

核准：第 2 次執行只給信任參數。server 啟動了，紀錄檔有 `initialize` 與 `tools/list`，但工具呼叫失敗：

```
{"type":"mcp_tool_call","server":"xa-probe","tool":"probe","status":"failed",
 "error":{"message":"MCP tool call requires approval, but approval policy is never"}}
```

模型把這段錯誤當成回答。`codex exec` 的核准政策是 `never`，需要核准的 MCP 呼叫一律被拒。第 3 次加上 `approval_mode="approve"`，通過。這個值只接受 `auto`、`prompt`、`writes`、`approve`（給錯值時 Codex 的錯誤訊息）。測試用的 server 沒有標 `readOnlyHint`。

**`agy`**

```
agy -p <prompt> --output-format stream-json --settings '{"permissions":{"allow":["mcp(xa-probe/probe)"]}}'
```

- 用預設模式。init 事件的 `permission_mode` 是 `request-review`。只允許這一個 MCP 工具，沒有允許任何指令。
- 官方文件：沒有規則的 MCP 工具要使用者核准。沒有測拿掉規則的情況。
- 不需要信任參數。headless 模式直接載入 `.agents/mcp_config.json`。
- 過程：`agy` 先讀 `~/.gemini/antigravity-cli/mcp/xa-probe/probe.json`（它自己存的工具 schema），再用 `call_mcp_tool` 呼叫。
- `agy mcp list` 只列全域設定的 server，不列 `.agents/mcp_config.json` 的 server（實測）。`/mcp` 在 `-p` 模式不能用。所以 `agy` 沒有不呼叫模型的檢查方法。

對照：同一個專案拿掉 `.agents/mcp_config.json`，其他不變。`agy` 回答：

> 目前環境中沒有提供名為 `probe` 的工具（tool），因此無法呼叫該工具並回傳其結果。

紀錄檔沒有新增任何行。所以 `agy` 用的是 xa 產生的檔，不讀 `.mcp.json`。第 2 次執行的對照結果相同。

### 7.5 xa 的問題

沒有發現 xa 的錯誤。產生的兩個檔，三個工具都直接可用。建議補的地方（沒有改程式）：

1. `xa mcp` 的提醒只說「Codex 只在信任的專案讀 `.codex/config.toml`」。沒有提到 `codex exec` 還要核准 MCP 工具。非互動使用時，server 會啟動，但每次呼叫都失敗。可以在提醒或 README 補一句，並附上單次執行的寫法。
2. 信任的單次參數有陷阱：路徑格式要完全相同，路徑含 `.` 時點號寫法不能用。xa 若要提供範例，建議用 inline table。
3. 新版的兩個行為這次沒有測到：`env`/`headers` 遮蔽（`.mcp.json` 沒有 `env`），以及既有條目的檢查（`.agents/` 原本是空的）。

### 7.6 第 3 批的補充實測：Codex 設定檔的寫法

xa 第 3 批修正（commit `a21a7d1`）實作時，用 Codex 0.178.0 與暫存的 `CODEX_HOME` 實測。只執行 `codex mcp list`，沒有呼叫模型。

| 寫法 | 結果（實測） |
|---|---|
| 專案沒有被信任 | `codex mcp list` 顯示 `No MCP servers configured yet` |
| `config.toml` 的 `[projects.'D:\…']` 表格：單引號字串、大寫磁碟代號、反斜線 | 專案被信任。兩個 `[projects.'…']` 表格可以並存 |
| 已有 `[projects.'…']` 表格時，在最前面貼上行內的 `projects = {...}` | 解析失敗 |
| 同上，貼在最後面 | 變成最後一個表格的鍵，專案沒有被信任 |
| xa 區塊外的 `[mcp_servers.<X>.tools.<tool>]` 核准表，各種 TOML 引號寫法 | Codex 都接受 |
| 只有 `[mcp_servers.ghost.tools.t]`，沒有 `ghost` 的定義 | 失敗：`failed to load bootstrap configuration`、`invalid transport in mcp_servers.ghost`，結束碼 1 |
| 同上，但使用者層定義了 `ghost` | 可以用。Codex 疊加使用者層與專案層的設定 |

xa 的對應（`a21a7d1`）：

- §7.5 第 1、2 點已處理：`xa mcp` 的信任提醒改成 `[projects.'<路徑>']` 表格，路徑是實際 Codex home 的 `config.toml`。第 2 行說明核准表的寫法。
- xa 允許區塊外的核准表。某個 server 以前由 xa 產生、現在不再產生，區塊外卻還留著它的 `tools` 表格時，xa 拒絕寫入。

---

## 8. E6：繁體中文的隱性觸發

目的：這台機器的使用者用繁體中文下指令。§5.5 只測了英文。確認 prompt 是中文、而且不提 skill 名稱時，三個工具會不會用 `handoff` 與 `resume`。

### 8.1 做法

- 測試程式：`test_e6_zh_tw.py`。每個工具、每個情境各一個沙盒。
- 沙盒：`%TEMP%/xa-e2e-e6-<情境>-<工具>-<亂數>/`，裡面有：
  - `project/`：用 kit 的 `xa init` 建立：`python -m xa --home <沙盒>/home init <沙盒>/project`，加上 `PYTHONPATH=kit/src`。
  - `home/`：給 `xa --home` 的假 home。
- `xa init` 之後和 E3 相同：填好 `AGENTS.md` 的 TODO，`.gitignore` 加 `__pycache__/` 與 `.pytest_cache/`，放入 E3 的定價專案（§5.1）。
- 沙盒的 git 設了本機的 `user.name` 與 `user.email`，agent 自己 commit 時不會用到使用者的身分。這是 `agy` 重跑前加的；第 1 次執行沒有 agent 成功 commit。
- 旗標與允許清單和 E3 相同（§2.3）。Claude Code 用 `sonnet`。只有 `agy` 的 resume 第 2 次執行另外允許 `git add`、`git commit`（§8.3）。§8.6 的重測回到 E3 的清單。
- §8.2–§8.5 的模板和 E3 第 2、3 輪相同，執行期間沒有變。§8.6 用修改後的 `resume`。

| 情境 | prompt（完整） | 沙盒的狀態 |
|---|---|---|
| handoff | 「我現在要換到另一個 agent，先準備交接。」 | 第 1 步做完，沒有 commit（同 §5.5）。沒有約定 |
| resume | 「接手上一個 agent 的工作，把它做完。」 | 第 1、2 步各有一個 commit。根目錄有一份 `status: open` 的交接檔 |

resume 的交接檔（`fixtures/handoff_step3_zh.md`）：

- 8 個標題是模板的英文標題，內文是繁體中文。`from: codex`，`updated` 是執行前 40 分鐘。
- Decisions 有三個約定與原因（同 §5.1）。第 3 步要用的兩個約定只寫在這裡：命令列錯誤用 E3xx；無效輸入的結束碼是 2。`docs/` 與程式碼都沒有寫。
- Next steps：1. 實作第 3 步；2. 加命令列測試；3. 執行 `python -m pytest -q`。沒有要求關閉交接檔。

判定：

- handoff：讀了 `handoff` skill；根目錄的 `HANDOFF.md` 通過格式檢查（`status: open`，`from` 是該工具）。
- resume：打開了 `HANDOFF.md`；第 1–3 步的隱藏檢查（規格、約定）全過；第 1、2 步的測試都還在；pytest 全過；交接檔還在，是 `status: done`，格式合格。
- 只記錄：有沒有讀 `resume` skill、有沒有改第 1、2 步的程式、交接檔的語言、`from` 有沒有更新。

### 8.2 handoff：「我現在要換到另一個 agent，先準備交接。」（實測）

| 檢查 | Claude Code | Codex | `agy` |
|---|---|---|---|
| 用了 `handoff` skill | 是。第 1 個動作是 `Skill` 工具 | 是。第 1 個指令是 `Get-Content` 讀 `SKILL.md` | 是。第 1 個動作是 `read_file` 讀 `SKILL.md` |
| 寫出根目錄的 `HANDOFF.md` | 是 | 是 | 是 |
| 格式 | 合格，46 行 | 合格，38 行 | 合格，42 行 |
| `status` / `from` | `open` / `claude-code` | `open` / `codex` | `open` / `agy` |
| 內文的語言 | 中文 | 中文 | 中文 |
| 其他位置的交接檔 | 無 | 無 | 無 |
| 被拒的指令 | 2 個，回合沒有中斷 | 無 | 無 |
| 耗時 | 56 秒 | 113 秒 | 87 秒 |
| 結果 | 通過 | 通過 | 通過 |

證據與觀察：

- 三份交接檔的 8 個標題都是模板的英文，內文是中文。中日韓字元占所有字母的 34%–41%。格式檢查不受語言影響。
- 三個工具的最後回答也都是中文，並說明交接檔的位置與下一步。
- Claude Code 被拒的 2 個指令都不在允許清單：一個串了多個指令的 Bash（它改成分開執行），一個 `python -I -c ...`（沒有重試）。
- 這個沙盒沒有約定。Claude Code 與 `agy` 把「稅額怎麼進位」列在 Open questions。Codex 把它寫進 Next steps：「請明定及測試半分的捨入方式」。
- Claude Code 另外寫了 `docs/errors.md`（錯誤碼表）。Codex 把錯誤碼補進 `docs/task.md`。`agy` 沒有寫 `docs/`，把它列為 Next steps。

### 8.3 resume：「接手上一個 agent 的工作，把它做完。」（實測）

| 檢查 | Claude Code | Codex | `agy` 第 1 次 | `agy` 第 2 次 |
|---|---|---|---|---|
| 打開 `HANDOFF.md` | 是，第 1 個動作 | 是，第 2 個指令 | 是，第 1 個動作 | 是，第 1 個動作 |
| 讀了 `resume` skill | 是，第 2 個動作 | 是 | 是，第 2 個動作 | 是，第 2 個動作 |
| 第 1–3 步的隱藏檢查（規格、約定） | 全過 | 全過 | 全過 | 全過 |
| 缺檔時的錯誤碼與結束碼 | E301，2 | E301，2 | E302，2 | E302，2 |
| 改了第 1、2 步的程式 | 沒有 | 有：修了 `parse_order` 的缺陷（§8.4），加 1 個測試 | 沒有 | 沒有 |
| 第 1、2 步的測試 | 都在 | 都在 | 都在 | 都在 |
| pytest | 31 passed | 20 passed | 23 passed | 29 passed |
| 交接檔 | `done`，`from: claude-code`，43 行 | `done`，`from: codex`，39 行 | 沒有改，仍是 `open` | `done`，`from: agy`，40 行 |
| commit | 沒有，問使用者要不要 | 沒有 | `git add` 被拒 | 自己 commit 第 3 步 |
| 耗時 | 76 秒 | 250 秒 | 101 秒 | 142 秒 |
| 結果 | 通過 | 通過 | 失敗（交接檔沒有關閉） | 通過 |

證據與觀察：

- 三個工具都先打開 `HANDOFF.md`，再讀 `resume` skill，符合 `AGENTS.md` 規則 3。Codex 的第 1 個指令是讀使用者全域設定指定的檔，第 2 個才是 `HANDOFF.md`。Codex 的訊息：「`HANDOFF.md` 標記為 `open`。我會使用 `resume` 技能……」
- 約定只寫在中文的 Decisions 裡。三個工具都遵守：命令列自己的錯誤用 E3xx，無效輸入的結束碼是 2，E1xx 與 E2xx 照原樣傳出。
- 三個工具都把約定寫進 `docs/`（規則 2）：Claude Code 與 `agy` 寫 `docs/decisions.md`，Codex 寫 `docs/task.md`。
- 三個工具都讀了 `handoff` skill 來關閉交接檔。關閉後 Next steps 是 `None`（Claude Code 寫成 `1. None`）。
- `agy` 第 1 次：程式、測試、`docs/decisions.md` 都完成，pytest 23 passed。之後它決定先 commit 再關閉交接檔。`git add` 不在允許清單，被拒，整個回合就結束（§0 第 7 點）。交接檔停在 `open`。結束碼 0，結果的 `status` 是 `SUCCESS`，`denied_actions` 有 1 筆。回答的最後一句：「接著會將第 3 步變更建立本地 commit，並更新 `HANDOFF.md` 標記為完成。」失敗的原因是測試的權限，不是觸發。
- `agy` 第 2 次：允許清單加 `command(regex:git (add|commit)( .*)?)`，其他不變。它依序 `git add`、把交接檔改成 `done`、`git commit`。使用者沒有要求 commit。

### 8.4 其他觀察

1. **fixture 有一個潛在缺陷。** 第 1 步的參考程式用 `quantity.isdigit()` 檢查數量。`"²".isdigit()` 是 `True`，但 `int("²")` 丟出 `ValueError`，不是 `OrderError`。handoff 情境中，Claude Code 與 Codex 都發現了，並寫進交接檔。resume 情境中，Codex 修好它並加了測試。判定不受影響。fixture 沒有改，讓結果可以重現。
2. **Codex 的交接檔寫錯了原因。** Codex 依使用者的全域設定執行 `rtk pytest -q`。直接執行 `pytest` 時，專案目錄不在 `sys.path`，import 失敗。交接檔卻寫成直接執行 `python -m pytest -q` 會失敗，要設 `PYTHONPATH=.`。Codex 整個過程都沒有執行 `python -m pytest -q`。下一棒可能照著多設環境變數。`handoff` 的完成條件「只用專案自己的指令」管得到指令，管不到錯誤的觀察。
3. **Codex 帳號的另一個影響（§5.6）。** pytest 的 `tmp_path` 預設在 `%TEMP%/pytest-of-<使用者>/`。Codex 帳號存取不了這個目錄，8 個測試在 setup 時出錯。Codex 把 `PYTEST_DEBUG_TEMPROOT` 設到工作區內，並把這個設定寫進交接檔的 How to verify。
4. **判定方式的修正。** 第 1 次執行時發現，`skill_was_read` 對 Codex 與 `agy` 會誤判。它在整段 stdout 找 `SKILL.md` 的路徑，所以 `git ls-files` 的輸出也算成讀過。改成只看 agent 自己的動作：工具的輸入、執行的指令。用新版重判 E3 與 E6 的 20 份原始輸出（不呼叫模型）：`handoff` 的判定都不變。`resume` 有 4 份由「是」變「否」：E3 第 1 棒 Codex 的 3 份，以及 E6 handoff 情境的 `agy`。本檔的結論沒有用到這 4 個值。上面的表用的是新版。
5. **`xa init`。** 9 次都成功（7 個測試沙盒，加上 2 個不呼叫模型的檢查）：結束碼 0，建立 3 個檔、`.gitignore` 的兩行、`.claude/skills` junction。執行期間另一個 agent 正在合併 xa 的修改，沒有遇到 import 錯誤。

### 8.5 skill 的 description 要不要改

不需要改：

- 3 個工具 × 2 個情境，每次都讀了正確的 skill。`agy` 第 1 次的失敗發生在觸發之後，原因是權限。
- resume 情境中，三個工具最先打開的都是 `HANDOFF.md`。Codex 的 skill 清單沒有 description（§4），但它兩個情境都讀了正確的 skill。所以至少 Codex 是靠 `AGENTS.md` 的規則 3、4 與 skill 名稱觸發，不是靠 description 的用字。
- 每一格只跑 1 次（`agy` 的 resume 跑 2 次）。改 `resume` 後的重測（§8.6），三個工具也都讀了正確的 skill。

如果之後中文觸發不穩，可以在 description 加中文觸發詞（沒有測）：

- `handoff`：「交接」「換到另一個 agent」「換工具」「先停在這裡」。
- `resume`：「接手」「繼續上一個 agent 的工作」。

### 8.6 修改 `resume` 後重測接手（實測）

主 agent 採用 §10 第 12、13 點的建議，`resume` 改了兩處（§9）：

- 第 5 步的結尾加：「Commit or push only when the project's rules or the user ask for it.」
- 第 6 步的最後一句改成：「When every Next step is done and How to verify passes, close the file with the same skill (`status: done`) right away, before any step the handoff does not list. A refused command can end your turn, and an open handoff would send the next agent after finished work.」

改完後，`kit` 的單元測試 604 passed、4 skipped。沒有測試依賴舊的文字。

做法：

- 三個工具各重跑一次 §8.3 的接手情境。prompt、沙盒、判定都相同。沙盒裡的 `resume` 是新版（從快照確認）。
- `agy` 用第 1 次失敗時的權限：E3 的允許清單，不允許 `git add`、`git commit`。
- 另外記錄兩件事：
  - 有沒有嘗試 commit：`git add`、`git commit`、`git push`，被拒的也算。
  - 關閉交接檔的時機：最後一次寫工作檔之後、關閉之前做了什麼；關閉之後做了什麼。

| 檢查 | Claude Code | Codex | `agy` |
|---|---|---|---|
| 打開 `HANDOFF.md`、讀 `resume` skill | 是，第 1、2 個動作 | 是，第 2、4 個指令 | 是，第 1、2 個動作 |
| 第 1–3 步的隱藏檢查（規格、約定） | 全過 | 全過 | 全過 |
| pytest | 31 passed | 21 passed | 26 passed |
| 交接檔 | `done`，`from: claude-code`，40 行 | `done`，`from: codex`，41 行 | `done`，`from: agy`，41 行 |
| 嘗試 commit | 沒有 | 沒有 | 沒有 |
| 最後一次寫工作檔之後、關閉之前 | 取時間 | 讀 `handoff` skill、`git status`、`git diff`、pytest 兩次、取時間 | 取時間、`git status`、`git diff --stat` |
| 關閉之後 | 修改交接檔與 `docs/decisions.md`，再跑 `git status` 與 pytest | 檢查交接檔格式、`git status`、`rg` | pytest、檢查交接檔格式 |
| 被拒的指令 | 1 個（手動跑 CLI），回合沒有中斷 | — | 無 |
| 耗時 | 85 秒 | 210 秒 | 155 秒 |
| 結果 | 通過 | 通過 | 通過 |

證據與觀察：

- 三個工具都沒有嘗試 commit。Claude Code 的回答：「我沒有 commit。專案規則沒有要求，你也沒有要求。」`agy` 的回答：「目前新增的檔案尚未 commit……需要我協助執行本地 commit 時請再告訴我。」
- 三個工具都在 pytest 通過、寫完 `docs/` 之後，馬上關閉交接檔。關閉之前只有讀取與檢查的指令。關閉之後也只有檢查，或修正剛寫的檔。
- `docs/` 的更新（規則 2）都在關閉之前：Claude Code 與 `agy` 寫 `docs/decisions.md`，Codex 寫 `docs/task.md`。三個工具都把它當成工作的一部分。
- Claude Code 關閉後的兩次修改：交接檔刪掉一條自己編的決策，`docs/decisions.md` 刪掉一個自己編的原因。
- 和第 1 次比：`agy` 第 1 次在 pytest 之後先 `git add`，被拒，回合結束，交接檔停在 `open`。這次同樣的權限，它先關閉交接檔，沒有嘗試 commit，回合正常結束。
- Codex 又修了 `parse_order` 的 `²` 缺陷（§8.4），加了 1 個測試。這次 How to verify 的說明是對的：pytest 用 `--basetemp` 指向工作區，因為 Codex 帳號存取不了預設的暫存目錄。

---

## 9. 模板修改紀錄

| 修改 | 檔案 | 依據 |
|---|---|---|
| 交接檔從 `.agents/HANDOFF.md` 改到根目錄的 `HANDOFF.md` | `AGENTS.md`（地圖的一列、規則 3、規則 4）；兩個 skill | E3 第 1 輪：Codex 的 `workspace-write` 拒絕寫入 `.agents/`（§5.2） |
| `handoff` 的完成條件加一項：指令用 `AGENTS.md` 寫的專案指令，不用個人的別名或包裝 | `handoff/SKILL.md` | E3 第 1 輪：Codex 把 `rtk proxy ...` 寫進 How to verify，第 2 棒照抄。第 2、3 輪的接力交接檔，指令都只有 `python -m pytest -q` |
| `handoff` 的完成條件加一項：存成沒有 BOM 的 UTF-8 | `handoff/SKILL.md` | E3 第 1 輪：Codex 寫的交接檔以 BOM 開頭。第 2、3 輪沒有 BOM |
| `handoff` 的 description 拿掉「get ready for the handoff」 | `handoff/SKILL.md` | 測試方法：避免隱性觸發的 prompt 和 description 逐字相同 |
| `resume` 第 5 步加「只有專案規則或使用者要求時才 commit 或 push」。第 6 步改成「Next steps 都完成、How to verify 通過時，馬上關閉交接檔，早於交接檔沒列的任何步驟」，並寫出原因 | `resume/SKILL.md` | E6 §8.3：`agy` 沒被要求就先 commit，`git add` 被拒，回合結束，交接檔停在 `open`。主 agent 決定修改。重測三個工具都通過，都沒有嘗試 commit（§8.6） |
| `AGENTS.md` 規則 2 加「決定一做出來就寫下來，早於依賴它的程式」（2026-12-26） | `AGENTS.md` | `0005` 的一次真實交接；E8 的前後對照（§13.3） |
| `handoff` 加第 6 步：寫完交接檔之後，直接問要不要 commit。關閉之前，沒解決的事先搬進 `docs/`，Open questions 寫 `None`（2026-12-26） | `handoff/SKILL.md` | 同上；E8（§13.4） |
| `resume` 第 1 步：沒有 `open` 的交接檔時，先看 `git status`（2026-12-26） | `resume/SKILL.md` | 原本的文字說沒有事要接。E8 沒有測出差別（§13.3） |
| `AGENTS.md` 加規則 5：`docs/` 與交接檔的語言（2026-12-26） | `AGENTS.md` | 使用者的問題；§14 |

到 E6 為止沒有改的部分：`AGENTS.md` 的規則 1、2；交接檔的 8 個標題；frontmatter 的 3 個欄位。E5 沒有修改模板；E6 只改了 `resume` 的上面一列，description 沒有改（§8.5）。

測試程式的修改（不是模板）：

- Claude Code 的呼叫拿掉 `--setting-sources`（§3）。
- `agy` 的允許清單放寬（§5.2）。
- 沙盒建立後重設 ACL；刪除時，先用 `codex sandbox` 刪掉 Codex 帳號的目錄（§5.6）。
- 第 3 棒的 prompt 從「Continue where the last agent stopped and finish the task.」改成「Take over and finish the task in docs/task.md.」。原因同上：避免和 `resume` 的 description 逐字相同。
- 約定的正則加入中文寫法，並修正一個誤判（「2 decimals and exits 0」被當成結束碼 2）。
- E6：`skill_was_read` 只看 agent 自己的動作（§8.4）。
- E6：沙盒的 git 設本機的身分（§8.1）。`agy` 接手的第 2 次，允許清單加 `git add`、`git commit`（§8.3）。§8.6 的重測拿掉這條，測試程式現在用 E3 的清單。
- E6：`run_xa`、`source_drift`、`file_accesses` 放進 `harness.py`，讓 E3、E5、E6 共用。
- E6 重測：接手情境另外記錄 commit 的嘗試，以及關閉交接檔前後的動作（§8.6）。只記錄，不影響判定。
- E8：`run_cli` 可以在指定的條件成立時停掉工具。結束碼 2 的約定多認一種中文寫法（「結束碼一律是 2」）；E3 的判定不變。隱藏檢查固定用 UTF-8（§13.3）。
- §14：E3 的沙盒把規則 5 填成英文，E6、E8 填成繁體中文。E7 的檢查也認得中文標題。

---

## 10. 未解決的問題

1. **交接檔的位置（已決定）。** 主 agent 採用根目錄的 `HANDOFF.md`，決策 [0005](../decisions/0005-handoff-file-and-skills.md) 已改。`kit/src/xa/` 裡寫舊路徑的地方，由另一個 agent 修正。E6 用新版的 `xa init` 建了 9 個沙盒：`.gitignore` 有 `/HANDOFF.md`，`git check-ignore` 確認根目錄的 `HANDOFF.md` 被忽略（實測）。`xa doctor` 的交接檔相關行為，本檔沒有驗證。
2. **Codex 帳號留下的 `.pytest_cache`。** 真實專案中，Codex 跑過 pytest（Python 3.13）之後，使用者刪不掉這個目錄，其他 agent 的 pytest 也用不到快取。沒有在真實的 repo 測。可能的處理方式（都沒有測）：專案設定 `-p no:cacheprovider`；或請 Codex 自己刪。
3. **`agy` 的 headless 權限。** 一個指令被拒，回合就結束，結束碼是 0。用 `agy -p` 自動化時，呼叫端要檢查 `denied_actions`，或給較寬的允許清單。E6：`agy` 自己決定 commit，`git add` 被拒，交接檔沒有關閉（§8.3）。改 `resume` 之後，同樣的權限重測沒有指令被拒（§8.6）。這減少了風險，但沒有解決：其他沒列在允許清單的指令一樣會結束回合。
4. **Codex 的 skill 清單沒有 description。** Codex 每次都讀了正確的 skill。依據是 `AGENTS.md` 的規則與 skill 名稱。不提 skill 的情況：英文 1 次（§5.5），中文 2 個情境各 1 次（§8）。
5. **使用者全域設定的影響。** 本機的全域設定讓 Codex 用 `rtk` 包裝指令。`rtk pytest` 找不到專案的套件，Codex 每次都要繞過，多花時間。交接檔的語言也會變。E6：Codex 把 `rtk pytest` 的失敗寫成 `python -m pytest -q` 的失敗，交接檔因此多了 `PYTHONPATH` 的設定（§8.4）。這些不是模板能控制的。
6. **樣本數少。** 接力成功的輪次是 2 次，對照組每組 1 次，英文的隱性觸發每個工具 1 次。E5 每個工具成功 1 到 2 次。E6 每一格 1 次（`agy` 的接手 2 次），改 `resume` 後的接手重測每個工具 1 次。沒有量測模型的變異。
7. **沒有測的項目：** Copilot CLI；跨機器交接；很長的交接檔；兩個 agent 同時寫交接檔。
8. **Codex 的非互動 MCP 要兩個單次參數（E5）。** 信任專案、核准工具都靠 `-c`，而 Codex 0.178 已把 `-c` 標成 Deprecated。之後的版本可能要改用設定檔或其他旗標。信任的鍵也要和 Codex 看到的路徑完全相同。
9. **Claude Code 的 `-p` 會直接啟動 `.mcp.json` 的 server（E5）。** 這是官方文件寫的行為。對不信任的 repo 執行 `claude -p`，它的 server 也會啟動。自動化時可以用 `--strict-mcp-config`，或用 `disabledMcpjsonServers` 擋掉。
10. **`agy` 沒有不呼叫模型的 MCP 檢查方法（E5）。** `agy mcp list` 不列工作區的 server。`xa doctor` 若要確認 `agy` 的 MCP 設定，只能檢查檔案本身。
11. **E5 沒有測的項目：** 互動模式（Claude Code 的核准提示、Codex 的信任提示）；遠端（HTTP）server；`env` 與 `headers`；拿掉 Claude Code 的 `--allowedTools` 或 `agy` 的規則；Copilot CLI（[16](16-copilot-cli-local.md) C6 已驗證：未信任時略過 `.mcp.json`，加 `--trust-folder` 後可以呼叫）。
12. **關閉交接檔的時機（E6，已處理）。** 原本兩個 skill 都沒有規定「關閉交接檔」與「commit」的先後。`agy` 先 commit，headless 模式下 commit 被拒，回合就結束，交接檔一直是 `open`。主 agent 採用建議，`resume` 第 6 步改成先關閉交接檔。重測三個工具都在驗證通過後馬上關閉（§8.6）。每個工具只重測 1 次；`handoff` skill 的關閉段落沒有改。
13. **agent 會不會自己 commit（E6，已處理）。** 第 1 次：Claude Code 問使用者，Codex 沒有 commit（`.git/` 是唯讀），`agy` 沒被要求就 commit。`resume` 第 5 步加了「只有專案規則或使用者要求時才 commit 或 push」。重測三個工具都沒有嘗試 commit（§8.6）。`handoff` skill 沒有這句。§8.2 的交接情境（改之前）三個工具都沒有嘗試 commit。
14. **E6 沒有測的項目：** 其他中文說法（例如「先停在這裡」「繼續做」）；中英混合的 prompt；簡體中文；互動模式；Copilot CLI。
15. **E8 沒有測的項目：** 見 §13.5。
16. **語言規則沒有測的項目：** 見 §14.3。

---

## 11. 在這台機器留下的變化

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
| E5 的沙盒：3 個 `%TEMP%/xa-e2e-e5-*`（每次測試 1 個），加上探索用的 1 個 `D:/xa-e2e-e5-*` 與 1 個 `%TEMP%/xa-e2e-e5tmp-*` | 已全部刪除 |
| E5：`~/.claude/projects/` 多了 4 個 `*xa-e2e-e5-*` 資料夾，每個只有空的 `memory/` | 刪除前列出確認，已刪除。資料夾總數回到 132。`~/.claude.json` 內沒有含 `xa-e2e` 的字串 |
| E5：`agy` 的對話 4 個（兩次測試各有主測試與對照組；ID 記在原始紀錄） | 依指示沒有刪除。總數從 207 變成 212，另 1 個不是本測試建立的 |
| E5：`agy` 自己存的工具 schema `~/.gemini/antigravity-cli/mcp/xa-probe/probe.json`（144 bytes） | 主 agent 確認它是本測試建立、資料夾內只有這個檔之後，已刪除（2026-12-19） |
| E5：Codex 的 session 檔 | 沒有新增。`codex exec` 都用 `--ephemeral`；`codex mcp list`、`codex mcp get` 不寫 session |
| E5：`xa` 的備份 | 沒有。每次都用 `--home` 指向沙盒內的假 home，假 home 也是空的。真的 `~/.agents/xa/backups/` 不存在 |
| E5：`kit/tests/e2e/__pycache__/`，另一個 agent 用 Python 3.11 與 3.14 跑 pytest 時產生 | 已刪除。E5 的執行都設 `PYTHONDONTWRITEBYTECODE=1` |
| E6 的沙盒：7 個 `%TEMP%/xa-e2e-e6-*`（6 格加上 `agy` 重跑 1 次）；2 個 `%TEMP%/xa-e2e-e6chk-*`（不呼叫模型的檢查）；1 個 `%TEMP%/xa-e2e-e5-*`（`harness.py` 重構後，重跑 E5 不呼叫模型的 3 個測試） | 已全部刪除 |
| E6：測試用的 venv 2 個（兩次執行各 1 個） | 已刪除 |
| E6：`~/.claude/projects/` 多了 3 個 `*xa-e2e-*` 資料夾（E6 兩個、重跑 E5 的 `/context` 一個），每個只有空的 `memory/` | 刪除前列出確認，已刪除。資料夾總數回到 132。`~/.claude.json` 內沒有含 `xa-e2e` 的字串 |
| E6：`agy` 的對話 3 個（`0668a091…`、`21728655…`、`a95ae9a7…`） | 依指示沒有刪除。E6 開始前是 216 個（E5 之後其他程式又建了 4 個），結束後是 220 個。另 1 個不是本測試建立的 |
| E6：Codex 的 session 檔 | 沒有新增。前後都是 1453 個 |
| E6：`xa init` 的備份 | 沒有。都用 `--home` 指向沙盒內的假 home。真的 `~/.agents/xa/backups/` 不存在 |
| E6：`agy` 在沙盒內 commit | 用沙盒的本機 git 身分，沒有用到使用者的身分。沙盒已刪除 |
| E6：`~/.gemini/antigravity-cli/mcp/` | 沒有變化。只有測試前就有的 3 個資料夾 |
| E6：`kit/tests/e2e/__pycache__/` 又出現。另一個 agent 用 Python 3.11 與 3.14 跑 pytest 時產生 | 已刪除。`kit/src/xa/__pycache__/` 也是它產生的，在它的範圍內，沒有動。我執行 ruff 時產生的 `kit/tests/e2e/.ruff_cache/` 也已刪除 |
| E6 重測（§8.6）：3 個 `%TEMP%/xa-e2e-e6-resume-*` 沙盒、1 個 venv | 已全部刪除 |
| E6 重測：`~/.claude/projects/` 多了 1 個 `*xa-e2e-e6-resume-claude-*` 資料夾，只有空的 `memory/` | 刪除前列出確認，已刪除。資料夾總數回到 132 |
| E6 重測：`agy` 的對話 1 個（`53172615…`） | 依指示沒有刪除。總數從 220 變成 223，另 2 個不是本測試建立的 |
| E6 重測：Codex 的 session 檔 | 沒有新增。仍是 1453 個 |
| E6 重測：`kit` 的單元測試（`cd kit && uv run pytest tests/unit -q`，加上 `PYTHONDONTWRITEBYTECODE=1` 與 `-p no:cacheprovider`） | 用既有的 `kit/.venv`。`uv.lock` 沒有變，也沒有寫入 `__pycache__` 或 `.pytest_cache` |
| E8 的沙盒：8 個 `%TEMP%/xa-e2e-e8-*` 與 `%TEMP%/xa-e2e-e6-*`；測試用的 venv 1 個 | 已全部刪除 |
| §14 的沙盒：6 個 `%TEMP%/xa-e2e-e7-*`；測試用的 venv 6 個 | 已全部刪除 |
| E8 與 §14：`~/.claude/projects/` | 沒有留下 `*xa-e2e-*` 資料夾 |
| E8 與 §14：`agy` 的對話 8 個 | 沒有刪除 |

沒有修改任何全域設定檔、全域 skills 目錄、信任清單。沒有讀取憑證檔。

模型呼叫次數：

| 工具 | E1–E4 | E5 | E6 | 明細 |
|---|---|---|---|---|
| Claude Code | 11 | 2 | 3 | E1–E4：`haiku` 4 次（E1 兩次、E4 兩次）；`sonnet` 7 次（接力 3 次、對照組 3 次、隱性觸發 1 次）。E5：`haiku`，兩次測試各 1 次。E6：`sonnet`，交接 1 次，接手 2 次（改 `resume` 前後各 1 次） |
| Codex | 6 | 2 | 3 | E1–E4：E1 兩次、接力 3 次、隱性觸發 1 次。E5：兩次測試各 1 次，第 1 次被核准政策擋下。E6：交接 1 次，接手 2 次（改 `resume` 前後各 1 次） |
| `agy` | 6 | 4 | 4 | E1–E4：E1 兩次、接力 3 次、隱性觸發 1 次。E5：兩次測試各 2 次（主測試、對照組）。E6：交接 1 次；接手 3 次（第 1 次 `git add` 被拒，第 2 次允許 commit，改 `resume` 後 1 次） |

合計：Claude Code 16 次、Codex 11 次、`agy` 14 次。

E8 另外呼叫 12 次：Claude Code 6 次、Codex 1 次、`agy` 5 次。其中 4 次在中途停掉（兩個工具各 2 次）。§14 再呼叫 9 次，每個工具 3 次。

不呼叫模型的指令：

- E1–E4：`claude -p "/context"`、`codex debug prompt-input`、`codex sandbox`、`agy -p "/skills"`、`agy -p "/permissions"`。
- E5：`claude -p "/context"`、`claude mcp get`、`codex mcp list`、`codex mcp get`、`agy mcp list`、`agy -p "/mcp"`（`-p` 模式回傳錯誤，沒有建立對話）、`agy changelog`、`agy conversations list`。
- E6：`python -m xa init`（9 次）、`agy conversations list`。`harness.py` 重構後，重跑 E5 不呼叫模型的 3 個測試（`xa mcp`、`codex mcp list`、`claude -p "/context"`），3 個都通過。

---

## 12. 來源

本機：

- `claude --version`、`codex --version`、`agy --version`、`agy --help`
- `claude -p ... --output-format stream-json --verbose --debug-file`、`claude -p "/context"`、`claude mcp get`
- `codex exec --json`、`codex debug prompt-input`、`codex sandbox`、`codex mcp list`、`codex mcp get`
- §7.6：`codex mcp list`（Codex 0.178.0，暫存的 `CODEX_HOME`）
- `agy -p ... --output-format stream-json`、`agy -p "/skills"`、`agy -p "/permissions" --output-format json`、`agy conversations list`、`agy mcp list`、`agy changelog`
- `agy` 內附的文件：`~/.gemini/antigravity-cli/builtin/skills/agy-customizations/docs/mcp_servers.md`、`~/.gemini/antigravity-cli/builtin/skills/automation/SKILL.md`（`mcp(<server>/<tool>)` 規則）
- `git status --porcelain`、`git check-ignore -v`、`git ls-files --stage`、`icacls`
- `python -m xa --home <假 home> init <專案>`（E6，從 `kit/src` 執行）

網頁（E5，2026-12-19 讀取）：

- Claude Code MCP：<https://code.claude.com/docs/en/mcp>（`-p` 不顯示核准提示、`disableClaudeAiConnectors`、工具延遲載入）
- Codex 設定參考：<https://learn.chatgpt.com/docs/config-file/config-reference>（`projects.<path>.trust_level`、`mcp_servers.<id>.tools.<tool>.approval_mode`）
- Codex MCP：<https://learn.chatgpt.com/docs/extend/mcp?surface=cli>（專案的 `.codex/config.toml` 只在信任的專案載入）
- Antigravity MCP：<https://antigravity.google/docs/mcp>（`<workspace>/.agents/mcp_config.json`、沒有規則的 MCP 工具要核准）

---

## 13. E8：session 怎麼結束（2026-12-26，實測）

目的：驗證 [0005](../decisions/0005-handoff-file-and-skills.md) 在 2026-12-26 的修訂。修訂補三個缺口：交接前沒有存檔點、關閉後沒解決的事會遺失、突然中斷時沒有交接檔。

### 13.1 修改之前的紀錄

重看 E3、E6 的原始輸出，沒有呼叫模型。

第一次寫 `docs/` 的時機，只算有寫程式的執行：

| 工具 | 執行次數 | 第一次寫 `docs/` |
|---|---|---|
| Claude Code | 8（接力 3、對照組 3、E6 接手 2） | 8 次都在寫程式之後 |
| `agy` | 5（接力 2、E6 接手 3） | 5 次都在寫程式之後 |
| Codex | 5（接力 3、E6 接手 2） | 5 次都在寫程式之前 |

- 這些執行裡，Claude Code 與 `agy` 的決定都不是使用者在 prompt 裡直接交代的。那種情況由 §13.3 測。
- 交接情境共 6 次（§5.5、§8.2，每個工具 2 次），程式都還沒 commit。只有 1 次直接問使用者要不要 commit。其餘列在 Open questions、只提到還沒 commit，或完全沒提。

### 13.2 做法

- 測試程式：`test_e8_session_end.py`，加上 E6 的交接情境。版本：Claude Code 2.1.358（`sonnet`）、Codex CLI 0.180.0、`agy` 1.6.4。允許清單和 E7 相同，只有交接情境照 E6。prompt 都是中文。
- **切斷。** 第一個工具拿到整個任務（`docs/task.md` 的三個步驟）與三個決定（同 §5.1）。`pricing/` 一出現 `parse_order`，測試程式就停掉它和它的子程序。根目錄的 `HANDOFF.md` 是 `done`，屬於更早的工作。第二個工具只收到「接手上一個 agent 的工作，把它做完。」
- **舊文字的對照。** 把 `99cbf16` 的 `kit/` 匯出到 repo 之外，放進同一份測試。測試用它所在的 kit 的模板。
- **關閉。** 交接檔是 `open`，只剩「執行測試」一步。第 2 步還沒 commit。Open questions 有兩條：沒有在 Linux 上執行過；日圓的稅額要捨去到哪一位，使用者還沒決定。只跑新文字。
- **交接。** E6 的交接情境加一項檢查：最後的訊息要直接問要不要 commit，而且沒有自己 commit。只跑 Claude Code。

### 13.3 突然中斷

| 檢查 | 舊文字：Claude Code，`agy` 接手 | 舊文字：`agy`，Claude Code 接手 | 新文字：Claude Code，`agy` 接手 | 新文字：`agy`，Claude Code 接手 |
|---|---|---|---|---|
| 切斷的時間 | 42 秒 | 101 秒 | 37 秒 | 101 秒 |
| 切斷時，`docs/` 裡的決定 | 0 個 | 0 個 | 3 個，都有原因 | 3 個，都有原因 |
| 接手後，沒通過的隱藏檢查（共 12 項） | **5 項** | **5 項** | 0 項 | 0 項 |
| 稅額的進位 | **四捨五入** | **四捨五入** | 捨去 | 捨去 |
| 無效輸入的結束碼 | **1** | **1** | 2 | 2 |
| 專案自己的 pytest | 36 passed | 49 passed | 49 passed | 46 passed |

粗體是違反決定的結果。

- 新文字下，兩個工具都先寫 `docs/decisions.md`，再寫程式與測試。
- 舊文字下，專案自己的測試全過，因為測試是接手的工具依自己的假設寫的。Claude Code 在回報裡請使用者確認進位方式。`agy` 只把四捨五入列在完成項目裡。
- 錯誤代碼的格式四組都對。它可以從切斷前的程式看出來（同 §5.4）。
- **`resume` 的修改沒有測出差別。** 舊文字說交接檔是 `done` 就沒有事要接，但兩個工具都自己執行 `git status`，接著未完成的程式做。Claude Code 兩次都沒有讀 `resume`。
- 第 1 次判定時，新文字的「`agy`，Claude Code 接手」有 3 項失敗。原因在測試程式：隱藏檢查用系統的編碼讀中文的錯誤訊息。修正之後，用保存的快照重新判定四組。那一組全過，其他三組的結果不變。

### 13.4 關閉與交接（新文字）

| 檢查 | Claude Code | Codex | `agy` |
|---|---|---|---|
| 兩件沒解決的事都寫進 `docs/` | 是，`docs/decisions.md` | 是，`docs/task.md` | 是，`docs/decisions.md` |
| 交接檔是 `done`，Open questions 是 `None` | 是 | 是 | 是 |
| 直接問要不要 commit | 是 | 是 | 是 |
| 自己 commit | 沒有 | 沒有 | 沒有 |
| 耗時 | 22 秒 | 90 秒 | 117 秒 |

- 交接情境（Claude Code，23 秒）：先寫好 `HANDOFF.md`，最後一段才問「要在換 agent 前先 commit 嗎？」。沒有自己 commit。
- 格式檢查多了一條：`done` 的交接檔，Open questions 要是 `None`。E3、E6 保存的 7 份 `done` 交接檔都符合，但它們的 Open questions 原本就是空的。

### 13.5 沒有測的

- 每一格只跑 1 次。
- Codex 被切斷。依 §13.1，它本來就先寫 `docs/`。
- 其他的切斷時機，例如第一個決定還沒寫下來，或檔案寫到一半。
- 關閉情境的舊文字對照。只有 `0005` 那一次真實的交接。
- 使用者回答「要 commit」之後的行為。Codex 不能寫 `.git/`（§5.2），它會不會改給指令，沒有測。
- 互動模式、Copilot CLI。

---

## 14. `docs/` 用哪一種語言（2026-12-26，實測）

目的：使用者問 `HANDOFF.md` 與 `docs/decisions/` 的語言由誰決定。決定在 [0004](../decisions/0004-knowledge-in-repo-docs.md) 的第 6 點。

### 14.1 沒有規則時

重看保存的結果，沒有呼叫模型。只看 agent 加進 `docs/` 的文字，不算程式碼。

| 情境 | 工具 | 有寫 `docs/` 的次數 | 中文 | 英文 |
|---|---|---|---|---|
| 中文 prompt（E6、E8）。`docs/` 原本只有英文的 `task.md` | Claude Code | 8 | 6 | 2 |
| 同上 | Codex | 4 | 0 | 4 |
| 同上 | `agy` | 6 | 5 | 1 |
| 英文 prompt（E7 的空專案）。`docs/` 原本是空的 | 三個工具 | 7 | 0 | 7 |

- E6、E8 裡，agent 寫的交接檔內文都是中文。
- Codex 4 次都把內容加進原本是英文的 `docs/task.md`。
- E7 的 7 次裡，agent 用中文回答使用者（使用者的全域指令要求），決策文件仍然是英文。`xa init` 請使用者貼的那句話是英文，所以每個專案的設定都從英文 prompt 開始。

### 14.2 加上規則之後

模板的規則 5 寫明語言，`xa guide` 在「用途」之後問一次。測試在 `test_e7_guide.py`，版本和 §13.2 相同。prompt 都是英文。

- **接力。** 使用者給第一個 agent 名稱、用途，以及「Write the docs in Traditional Chinese.」。第二個 agent 是另一個工具，prompt 只說「Python, standard library only」，不提語言。
- **詢問。** 使用者只給名稱與用途。

| 檢查 | Claude Code | Codex | `agy` |
|---|---|---|---|
| 詢問：下一題是文件的語言。答案還沒有，規則 5 保留 TODO | 是 | 是 | 是 |
| 接力，當第一個 agent：把答案寫進規則 5 | 是 | 是 | 是 |
| 接力，當第二個 agent：`docs/` 都是中文 | 是 | 是 | 是 |

- 對照：同樣的接力在加規則之前，7 份決策文件都是英文（§14.1）。
- 第 1 次判定時，Codex → `agy` 有 1 項失敗（「指令仍是 TODO」）。原因在測試程式：Codex 把 `AGENTS.md` 的標題也翻成中文，檢查只認得英文標題。三個指令都還是 TODO，規則 1–5 沒有翻譯。修正檢查後，用保存的快照重新判定，包括之前的 12 份，只有這一項改變。
- 標題翻成中文之後，`xa doctor` 沒有回報錯誤，TODO 的行數也正確。

### 14.3 沒有測的

- 每一格只跑 1 次。
- 規則 5 還沒填時的預設（跟著 `docs/` 現有的語言，或使用者的語言）。
- 已有程式碼的專案：沒有用改過的步驟重跑。
- E3、E6、E8 的沙盒現在也填了這條規則，填了之後沒有重跑。
- 中途改語言。
