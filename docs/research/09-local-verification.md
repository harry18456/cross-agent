# 09 — 本機實測與補查紀錄

- 日期：2026-12-14（時間都是 UTC+8）
- 範圍：在這台機器上實際執行 Claude Code、Codex CLI、Antigravity CLI（`agy`），確認 `01` 到 `08` 中標示「未實測」「未驗證」的載入行為。另外重新抓取官方文件，補上彙整表中「研究檔未記載」的欄位。
- 沒有涵蓋：GitHub Copilot CLI。這台機器沒有安裝它。
- 標記：
  - 「實測」：本機執行後觀察到的結果。
  - 「文件」：官方文件的說法，沒有在本機執行。
  - 「決定性證據」：不經過模型回答就能讀到的輸出（初始化事件、除錯紀錄、工具自己的清單指令）。
  - 「模型回答」：請模型引用 context 內的字串。只在該次執行沒有任何 tool 呼叫時採用。
- 本檔只記錄事實。不含建議，也不含決策。

---

## 0. 重點

1. **Claude Code 對 `AGENTS.md` 的行為和官方文件一致（實測）。** 只有 `AGENTS.md` 時會載入。同目錄有 `CLAUDE.md` 或 `CLAUDE.local.md` 時不載入 `AGENTS.md`。`.claude/rules/` 與使用者層的 `~/.claude/CLAUDE.md` 都不影響這個判斷。
2. **三個工具的 `@` 引用語法互不相容（實測）。** `@path` 只有 Claude Code 展開。`@[label](path)` 只有 `agy` 內嵌。Codex 兩種都不展開，原文保留。
3. **junction 的結果要分兩種情況（實測）。**
   - 整個 skills 目錄是 junction：Claude Code、Codex、`agy` 都會跟隨。
   - 目錄內的單一 skill 資料夾是 junction：Claude Code 與 Codex 會跟隨，`agy` 不會列出它。
4. **有一種專案層配置，三個工具都列出同一個 skill（實測）。** skill 的實體放在 `.agents/skills/`，`.claude/skills` 是指向 `.agents/skills` 的目錄 junction。
5. **`agy` 可以用 `.agents/skills.json` 讀專案的 `.claude/skills/`（實測）。** 這個做法不需要 junction。
6. **Claude Code 專屬的 frontmatter 欄位不會讓 Codex 與 `agy` 拒絕 skill（實測）。** 兩者都照常列出該 skill。
7. **frontmatter 的 `name` 和資料夾名稱不同時，Codex 與 `agy` 都照常載入（實測）。** 兩者都用 frontmatter 的 `name` 顯示。這和 `agy` 隨附文件的說法不同。
8. **`agy -p` 在非 TTY 環境輸出正常（實測）。** 輸出導向檔案與經由 pipe 都有內容，結束碼是 0。GitHub issue #76 與 #318 都已關閉。
9. **這台機器不能建立檔案 symlink，可以建立目錄 junction（實測）。** Developer Mode 沒有開啟。Git 的系統設定是 `core.symlinks=false`。

測試過程中另外發現 4 件事：

- `agy` 會在執行時自動更新。本機在測試中從 1.5.21 升到 1.5.30（§1、§9）。
- Claude Code 刻意不載入 session 暫存目錄（scratchpad）內的指令檔（§2.4）。
- 本機的 `~/.codex/AGENTS.md` 有一行 `@` 加絕對路徑。Codex 不展開它，被引用的檔案內容沒有進入 Codex 的 context（§5.2）。
- 本機 `~/.codex/skills/` 內的 2 個 skill 沒有出現在 Codex 送給模型的清單（§4.4）。

---

## 1. 環境

| 項目 | 值 |
|---|---|
| 作業系統 | Windows 11 Home 10.0.26300 |
| Shell | Git Bash（MSYS），部分步驟用 PowerShell 7 |
| Git | 2.45.1.windows.1 |
| Claude Code | 2.1.346。測試用 `--model haiku`，實際模型是 `claude-haiku-5-5` |
| Codex CLI | 0.177.4 |
| `agy` | 研究開始時是 1.5.21。測試中自動更新成 1.5.30 |
| Copilot CLI | 未安裝，沒有測 |

`agy` 的版本變化：

| 時間 | 事件 | 依據 |
|---|---|---|
| 研究開始時 | `agy --version` 回報 1.5.21 | 指令輸出 |
| 21:37:21 | 第 1 次 `agy -p` 開始 | 輸出檔的時間 |
| 21:37:22 | 舊的 `agy.exe` 被改名為 `agy.exe.<時間戳>.old` | 檔名內的時間戳 |
| 21:37:37 | 新的 `agy.exe` 寫入完成 | 檔案修改時間 |
| 21:37:40 | 第 1 次 `agy -p` 寫出結果 | 輸出檔的時間 |
| 21:38:02 起 | 之後的每一次執行 | `agy --version` 回報 1.5.30 |

更新發生在第 1 次執行的期間。那一次的結果無法歸屬到單一版本。其餘的 `agy` 結果都是 1.5.30 的行為。

---

## 2. 方法

### 2.1 探針

每個測試檔放一個隨機字串，格式是 `XA-<用途>-<8 個十六進位字元>`。字串只出現在一個檔案內。工具的輸出出現某個字串，代表工具載入了那個檔案。字串是隨機產生的，模型無法憑空寫出。

- 指令檔：字串寫在內文。
- Skill：字串寫在 frontmatter 的 `description`。

### 2.2 測試專案

每個專案都執行過 `git init`。

**第 1 輪（21:33 到 21:40）：指令檔與 skills**

| 專案 | 內容 | 要回答的問題 |
|---|---|---|
| `p1` | `AGENTS.md`；`imported-at.md`；`imported-agy.md`；`.agents/skills/` 內 5 個探針 skill；`.claude/skills/` 內 2 個探針 skill | 只有 `AGENTS.md` 時誰會讀；引用語法；skills 的載入 |
| `p2` | `AGENTS.md`、`CLAUDE.md`（沒有引用） | 兩個檔並存時各讀哪一個 |
| `p3` | `AGENTS.md`、`CLAUDE.md`（第一行是 `@AGENTS.md`） | Claude Code 的引用是否生效 |
| `p4` | `AGENTS.md`、`.claude/rules/xa-rule.md` | `.claude/rules/` 是否讓 Claude Code 停止讀 `AGENTS.md` |
| `p5` | `AGENTS.md`、`CLAUDE.local.md` | `CLAUDE.local.md` 是否讓 Claude Code 停止讀 `AGENTS.md` |

`p1/AGENTS.md` 的內容：

```markdown
# Probe project p1

Instruction token: XA-I-AGENTS-P1-<hex>.

@imported-at.md

@[agy-include](imported-agy.md)
```

`p1` 的探針 skill：

| 路徑 | 類型 | 特點 |
|---|---|---|
| `.agents/skills/xa-plain/` | 一般資料夾 | 只有 `name` 與 `description` |
| `.agents/skills/xa-claude-fields/` | 一般資料夾 | 加上 Claude Code 的擴充欄位（見下） |
| `.agents/skills/xa-mismatch-dir/` | 一般資料夾 | frontmatter 寫 `name: xa-mismatch-name`，和資料夾名稱不同 |
| `.agents/skills/xa-junc-agents` | junction | 目標在專案外 |
| `.agents/skills/xa-junc-inside` | junction | 目標在專案內的 `shared-skills/xa-junc-inside/`。這個探針是中途加的 |
| `.claude/skills/xa-claude-native/` | 一般資料夾 | 對照組 |
| `.claude/skills/xa-junc-claude` | junction | 目標在專案外 |

`xa-claude-fields` 的 frontmatter 含下列欄位：`when_to_use`、`argument-hint`、`arguments`、`disable-model-invocation: false`、`user-invocable: true`、`allowed-tools: Read Grep`、`disallowed-tools`、`model`、`effort`、`context: fork`、`agent`、`background`、`paths`、`shell`、`version`、`tools`、`hooks`（巢狀結構）。欄位清單來自 [01-claude-code.md](01-claude-code.md) §3.2，再加上本機 skill 實際用到的 `version` 與 `tools`。

**第 2 輪（21:51 到 21:53）：junction 的對照測試**

第 1 輪的 `agy` 清單剛好都是 40 筆，無法排除「清單有上限」這個干擾因素。第 2 輪用來排除它，並補測「整個目錄是 junction」的情況。

| 專案 | 內容 | 要回答的問題 |
|---|---|---|
| `p0` | 空專案 | `agy` 清單的基準筆數 |
| `p6` | `.agents/skills/xa6-plain/`（一般資料夾）；`.agents/skills/xa6-junc`（junction，目標在專案內） | 單一 skill 的 junction，在清單未滿時是否被列出 |
| `p7` | `shared-skills/xa7-whole/`；`.agents/skills` 本身是指向 `shared-skills` 的 junction | 整個 `.agents/skills` 是 junction 時的行為 |
| `p10` | `.agents/skills/` 內 6 個一般 skill | `agy` 的清單是否有 40 筆上限 |
| `p11` | `.agents/skills/xa11-shared/`（實體）；`.claude/skills` 是指向 `.agents/skills` 的 junction | 一份實體能否同時被三個工具列出 |

junction 用 PowerShell 建立，不需要提權：

```powershell
New-Item -ItemType Junction -Path "<專案>\.claude\skills" -Target "<專案>\.agents\skills"
```

### 2.3 觀察方式

**Codex CLI**：不呼叫模型。

```bash
cd <專案> && codex debug prompt-input "probe" > out.json
```

`codex debug prompt-input` 把 Codex 會送給模型的輸入印成 JSON。輸出內有 `AGENTS.md` 的內容與 skills 清單。

**`agy`（skills）**：不呼叫模型。

```bash
cd <專案> && MSYS_NO_PATHCONV=1 agy -p "/skills" > out.txt
```

headless 模式會執行 slash command。輸出是每行一個 skill 的名稱與 description。這些執行沒有留下對話紀錄。

**`agy`（指令檔）**：每個專案呼叫模型 1 次。

```bash
cd <專案> && agy -p "<問題>" --output-format json > out.json
```

**Claude Code**：每個專案呼叫模型 1 次。

```bash
cd <專案> && claude -p --model haiku --tools "Skill" --strict-mcp-config \
  --no-session-persistence --settings '{"disableAllHooks":true}' \
  --debug-file debug.log --output-format stream-json --verbose "<問題>" > out.jsonl
```

Claude Code 有 3 種證據：

1. `out.jsonl` 第一個事件（`type: system`、`subtype: init`）的 `skills` 陣列。這是決定性證據。
2. `debug.log` 中內建 plugin `cc-plugin-agents-md` 的紀錄。這是決定性證據。
3. 模型的回答。每次執行的 tool 呼叫次數都是 0。

問題的文字（指令檔測試）：

> Do not call any tool. Answer from your current context only. (1) List every skill name you can see that starts with "xa-". (2) Quote every line in your context that contains the text "Instruction token" or "Import token", and name the file it came from if your context says so. If there are none, answer NONE.

### 2.4 測試位置與一個干擾因素

第 1 次把測試專案放在 Claude Code 的 session 暫存目錄（路徑含 `claude/s/<12 位數字>/scratchpad`）。Claude Code 沒有載入任何指令檔。除錯紀錄寫明原因：

```
[CLAUDE.md] not loading <路徑>\p1\AGENTS.md: it, or what it links to, is in a session's scratchpad,
a folder laid out like one (claude/<project>/<session id>/scratchpad or claude/s/<12 digits>/scratchpad), ...
```

所以 Claude Code 的測試改在 `D:/side_project/cross-agent/.xa-verify-tmp/` 重跑。上層目錄（`D:/side_project/cross-agent`、`D:/side_project`、`D:/`）都沒有 `CLAUDE.md`、`AGENTS.md`、`.claude/`、`.agents/`。測試結束後這個資料夾已刪除。

- `agy` 的測試全部在第 2 個位置執行。
- Codex 的 `p1` 在兩個位置都執行過，結果相同。`p2` 只在第 1 個位置執行。

---

## 3. 結果：指令檔

| 測試 | Claude Code 2.1.346 | Codex CLI 0.177.4 | `agy` 1.5.30 |
|---|---|---|---|
| `p1`：只有 `AGENTS.md` | 載入 | 載入 | 載入 |
| `p1`：`AGENTS.md` 內的 `@imported-at.md` | 展開。被引用檔的字串可見 | 不展開。這一行以原文出現 | 不內嵌 |
| `p1`：`AGENTS.md` 內的 `@[label](imported-agy.md)` | 不展開 | 不展開。這一行以原文出現 | 內嵌。被引用檔的字串可見 |
| `p2`：`AGENTS.md` 加 `CLAUDE.md` | 只載入 `CLAUDE.md` | 只載入 `AGENTS.md` | 只載入 `AGENTS.md` |
| `p3`：`CLAUDE.md` 第一行是 `@AGENTS.md` | 兩個檔的字串都可見 | 沒有測 | 沒有測 |
| `p4`：`AGENTS.md` 加 `.claude/rules/xa-rule.md` | 兩個都載入 | 沒有測 | 沒有測 |
| `p5`：`AGENTS.md` 加 `CLAUDE.local.md` | 只載入 `CLAUDE.local.md` | 沒有測 | 沒有測 |

證據等級：

- Codex：決定性證據（`codex debug prompt-input` 的輸出）。
- `agy`：模型回答。回答有指出字串來自哪個檔案。
- Claude Code：模型回答，加上除錯紀錄。

Claude Code 的除錯紀錄（`p1`，路徑已縮短）：

```
$.fs.ancestors (cc-plugin-agents-md): CLAUDE.md, .claude/CLAUDE.md, CLAUDE.local.md found 0 of 4 directories
$.fs.ancestors (cc-plugin-agents-md): AGENTS.md, .claude/AGENTS.md found 1 of 4 directories
[cc-plugin-agents-md] $.ui.log (to debug): no CLAUDE.md found; AGENTS.md loaded: D:\...\p1\AGENTS.md
```

從除錯紀錄讀到的事實：

- `AGENTS.md loaded` 這一行在 `p1` 與 `p4` 各出現 1 次。在 `p2`、`p3`、`p5` 出現 0 次。
- 這台機器有 `~/.claude/CLAUDE.md`。`p1` 的紀錄仍然是「found 0 of 4 directories」，而且 `AGENTS.md` 有載入。所以使用者層的 `CLAUDE.md` 不會讓專案的 `AGENTS.md` 停止載入。
- plugin 檢查的檔名有兩組。第二組含 `.claude/AGENTS.md`。這個位置在 [01-claude-code.md](01-claude-code.md) 沒有記載。本次沒有測它。
- plugin 的設定只從 user settings、`--settings`、managed settings 讀取。紀錄原文是「project settings are not read」。

**使用者層的旁證。** 這不是設計好的測試。它來自執行本研究的 Claude Code session（2.1.346）自己的 context：

- context 內有 `~/.claude/CLAUDE.md`、`~/.claude/RTK.md`、`~/.claude/rules/` 內 6 個檔案的內容。
- `~/.claude/CLAUDE.md` 內有一行 `@RTK.md`。`RTK.md` 的內容是經由這一行載入的。
- 所以在這台機器上，Claude Code 會展開使用者層的 `@` 相對路徑引用，也會載入 `~/.claude/rules/*.md`。
- 對照：`~/.codex/AGENTS.md` 內同樣寫法的 `@` 行，Codex 沒有展開（§5.2）。

---

## 4. 結果：skills

### 4.1 總表

| 探針 | Claude Code 2.1.346 | Codex CLI 0.177.4 | `agy` 1.5.30 |
|---|---|---|---|
| `.claude/skills/<name>/`，一般資料夾 | 列出 | 沒有列出 | 沒有列出。加上 `.agents/skills.json` 後列出（§4.3） |
| `.claude/skills/<name>` 是 junction | 列出 | 沒有列出 | 沒有列出。加上 `.agents/skills.json` 後仍然沒有 |
| 整個 `.claude/skills` 是 junction，指向 `.agents/skills`（`p11`） | 列出 | 不適用 | 不適用 |
| `.agents/skills/<name>/`，一般資料夾 | 沒有列出 | 列出 | 列出 |
| 同上，frontmatter 含 Claude Code 擴充欄位 | 沒有列出 | 列出 | 列出 |
| 同上，`name` 和資料夾名稱不同 | 沒有列出 | 列出，名稱取自 frontmatter | 列出，名稱取自 frontmatter |
| `.agents/skills/<name>` 是 junction，目標在專案外 | 沒有列出 | 列出 | **沒有列出** |
| `.agents/skills/<name>` 是 junction，目標在專案內 | 不適用 | 列出 | **沒有列出** |
| 整個 `.agents/skills` 是 junction（`p7`） | 不適用 | 列出 | 列出 |
| `~/.agents/skills/` 內的 skill | 沒有列出 | 列出 | 列出 |

「不適用」的意思：該工具本來就不讀那個目錄。

三個工具的證據都是決定性證據：Claude Code 的初始化事件、Codex 的 `debug prompt-input`、`agy -p "/skills"`。

### 4.2 由此確認的事實

**各工具讀哪些目錄**

- Claude Code 不讀 `.agents/skills/`，也不讀 `~/.agents/skills/`。
- Codex 與 `agy` 不讀 `.claude/skills/`。
- `agy` 讀 `~/.agents/skills/`。`microsoft-foundry`、`officecli`、`spec-codex-orchestrate` 三個名稱只存在於 `~/.agents/skills/`，三個都出現在 `agy` 的清單。

**junction**

- Claude Code 會跟隨 `.claude/skills/` 內的 junction，也會跟隨整個 `.claude/skills` 的 junction。官方文件只寫支援 symlink。
- Codex 會跟隨 `.agents/skills/` 內的 junction，也會跟隨整個 `.agents/skills` 的 junction。它在清單中顯示的是 junction 的目標路徑。
- `agy` 會跟隨整個 `.agents/skills` 的 junction。
- `agy` 不列出 `.agents/skills/` 內的單一 skill junction。6 次清單執行的結果都相同。同一個清單內的一般資料夾都有列出。原因沒有查明。
- 「清單有 40 筆上限」不是原因。`p10` 的清單有 43 筆。`p6` 的清單只有 37 到 38 筆，junction 的 skill 仍然沒有出現。
- 官方的 skills、rules、customization-discovery 三頁都沒有提到 symlink 或 junction 形式的 skill 資料夾。

**一份實體，三個工具（`p11`）**

配置：

```
<專案>/.agents/skills/xa11-shared/SKILL.md     實體
<專案>/.claude/skills  →  <專案>/.agents/skills  目錄 junction
```

結果：Claude Code、Codex、`agy` 都列出 `xa11-shared`。Copilot CLI 沒有測。

**frontmatter**

- Codex 與 `agy` 遇到 Claude Code 的擴充欄位時照常列出 skill。本次沒有測這些欄位有沒有作用。
- `name` 和資料夾名稱不同時，Codex 與 `agy` 都用 frontmatter 的 `name`。

### 4.3 `agy` 用 `.agents/skills.json` 讀 `.claude/skills/`

在 `p1/.agents/skills.json` 寫入：

```json
{
  "entries": [
    { "path": ".claude/skills" }
  ]
}
```

再執行 `agy -p "/skills"`。結果：

- `xa-claude-native`（一般資料夾）出現在清單。
- `xa-junc-claude`（junction）沒有出現。

格式來源是 `agy` 隨附文件 `agy-customizations/docs/json_configs.md` 與官方的 [Customization discovery](https://antigravity.google/docs/customization-discovery)。

### 4.4 清單的其他觀察

**Codex 的清單沒有 description。** `debug prompt-input` 輸出的清單（`p1`）有 24 筆。清單前面有一張「Skill roots」表，把 `r0` 到 `r5` 對應到 6 個目錄。每筆只有名稱與縮短的路徑：

```
- xa-plain: (file: r5/xa-plain/SKILL.md)
```

清單的說明文字是「Each entry includes a name and a short path that can be expanded into an absolute path using the skill roots table」。同一份輸出的通用說明則寫「Each entry includes a name, description, and location」。官方文件說初始清單含名稱與 description，預算是 context window 的 2%，超過時先縮短 description（[Build skills](https://learn.chatgpt.com/docs/build-skills)）。本機為什麼完全沒有 description，沒有查明。

**Codex 沒有列出 `~/.codex/skills/` 內的 skill。** 這個目錄有 `doc-distill` 與 `doc-mine`。兩個都有 `SKILL.md`，frontmatter 都有 `name` 與 `description`。兩個名稱在 `debug prompt-input` 的輸出中都出現 0 次。「Skill roots」表有 `~/.codex/skills/.system`，沒有 `~/.codex/skills`。官方的位置表也沒有列這個目錄。[02-codex-cli.md](02-codex-cli.md) 依 `main` 分支的原始碼寫「deprecated 但仍讀」。兩者不一致，原因沒有查明。

**Codex 把巢狀的 `SKILL.md` 當成獨立的 skill。** `~/.agents/skills/microsoft-foundry/` 底下的子資料夾另有 `SKILL.md`。Codex 把它們列成 `capacity`、`customize`、`deploy-model`、`finetuning`、`preset` 等獨立項目。

**Codex 沒有列出 `spec-codex-orchestrate`。** 原因是本機的 `~/.codex/config.toml` 有這一段：

```toml
[[skills.config]]
path = '<使用者家目錄>\.agents\skills\spec-codex-orchestrate\SKILL.md'
enabled = false
```

這是官方記載的停用方式（[Build skills](https://learn.chatgpt.com/docs/build-skills)），不是相容性問題。

**`agy` 的清單筆數會差 1。** 內建的 `swarm` 有時出現，有時不出現。12 次清單執行中，8 次有它，4 次沒有。同一個專案（`p0`）連續執行 3 次，結果是沒有、有、有。原因沒有查明。其他項目在每次執行都相同。

**Claude Code 的初始化事件**在 `p1` 列出 77 個 skill、137 個 slash command。

---

## 5. 結果：其他觀察

### 5.1 `agy -p` 的非 TTY 輸出

| 執行方式 | 版本 | 次數 | 結果 |
|---|---|---|---|
| 標準輸出導向檔案，文字輸出，有模型呼叫 | 更新期間（§1） | 1 | 有輸出，結束碼 0 |
| 標準輸出導向檔案，`/skills` | 1.5.30 | 12 | 有輸出，結束碼 0 |
| 標準輸出導向檔案，`--output-format json`，有模型呼叫 | 1.5.30 | 2 | 有輸出，結束碼 0。JSON 含 `conversation_id`、`status`、`response`、`usage` 等欄位 |
| 經由 pipe 傳給另一個程式 | 1.5.30 | 1 | 有輸出，結束碼 0 |

[08-session-handoff-orchestration.md](08-session-handoff-orchestration.md) 提到的兩個 issue，本機沒有重現：

- [issue #76](https://github.com/google-antigravity/antigravity-cli/issues/76)（非 TTY 時標準輸出被吞掉）：已關閉，關閉事件的時間是 2026-07-12。討論串中有留言說 1.0.15 的修正解決了主要情況。
- [issue #318](https://github.com/google-antigravity/antigravity-cli/issues/318)（非 TTY 時卡住）：已關閉，關閉事件的時間是 2026-09-03。

本機 `agy changelog` 有兩筆相關修正：

- 1.2.9：headless 執行結束後留下背景程序，讓讀取輸出的 script 卡住。
- 1.5.5：`agy -p` 印出結果後有時不結束。

### 5.2 Codex 不展開全域 `AGENTS.md` 內的 `@` 行

本機的 `~/.codex/AGENTS.md` 有一行 `@` 加上 `RTK.md` 的絕對路徑。在 `codex debug prompt-input` 的輸出中，這一行以原文出現。`RTK.md` 的內容沒有出現。

所以 [docs/README.md](../README.md)「本機現況」提到的 `~/.codex/RTK.md`，在目前的設定下不會自動進入 Codex 的 context。模型仍然可以自己用工具去讀那個路徑。

### 5.3 Git Bash 會改寫 slash command

在 Git Bash 執行 `agy -p "/skills"` 時，MSYS 把參數 `/skills` 轉成 `C:/Program Files/Git/skills`。`agy` 收到的是一個路徑，不是 slash command，於是把它交給模型回答。

加上 `MSYS_NO_PATHCONV=1` 之後，slash command 正常執行。任何從 Git Bash 呼叫 `agy -p "/<指令>"` 的 agent 都會遇到這個問題。

### 5.4 Codex 的專案信任

- 第 1 個位置在使用者家目錄之下。本機的 Codex 設定把家目錄標為 `trust_level = "trusted"`。
- 第 2 個位置（`D:\side_project\cross-agent\.xa-verify-tmp\`）和它的上層目錄都沒有信任設定。
- 兩個位置的 `debug prompt-input` 輸出都含 `AGENTS.md` 與專案的 `.agents/skills/`。

限制：這是除錯指令的輸出。互動 session 對未信任專案的流程沒有測。[02-codex-cli.md](02-codex-cli.md) §10 的那一項因此只解決一部分。

### 5.5 Claude Code 的其他行為

- 加了 `--no-session-persistence`，Claude Code 仍然在 `~/.claude/projects/<cwd 編碼>/` 建立一個空的 `memory/` 資料夾。
- 不加 `--strict-mcp-config` 時，headless session 載入全部 MCP 工具，單次輸入約 245,000 tokens。加上之後約 21,000 tokens。

---

## 6. 本機環境事實

### 6.1 連結

| 檢查 | 結果 |
|---|---|
| 不提權建立目錄 junction | 成功 |
| 不提權建立檔案 symlink | 失敗。錯誤訊息：「此作業需要系統管理員權限。」 |
| Developer Mode 的登錄值 `AllowDevelopmentWithoutDevLicense` | 沒有值 |
| `git config --system core.symlinks` | `false` |
| `git config --global core.symlinks` | 沒有設定 |

### 6.2 全域 skills 目錄

[docs/README.md](../README.md) 在實測前的清單少了 `~/.gemini/config/skills/`，現在已補上。完整清單：

| 目錄 | 資料夾數 | 備註 |
|---|---|---|
| `~/.claude/skills/` | 42 | 其中 41 個有 `SKILL.md` |
| `~/.gemini/config/skills/` | 16 | 原清單沒有列。`agy` 與 Antigravity App 共用 |
| `~/.gemini/skills/` | 10 | |
| `~/.agents/skills/` | 3 | `microsoft-foundry`、`officecli`、`spec-codex-orchestrate` |
| `~/.codex/skills/` | 2 | `doc-distill`、`doc-mine`。另有 `.system/`（4 個內建 skill） |
| `~/.copilot/skills/` | 1 | |
| `~/.gemini/antigravity-cli/skills/` | 不存在 | 官方文件有這個位置 |

### 6.3 本機 skill 用到的 frontmatter 欄位

只統計欄位名稱，沒有讀內容。

| 目錄 | 欄位與出現次數 |
|---|---|
| `~/.claude/skills/`（41 個檔） | `name` 39、`description` 39、`disable-model-invocation` 4、`version` 3、`allowed-tools` 2、`tools` 1、`model` 1、`license` 1、`compatibility` 1 |
| `~/.gemini/skills/`（10 個檔） | `name` 10、`description` 10、`version` 5、`metadata` 1、`license` 1 |
| `~/.agents/skills/`（3 個檔） | `name` 3、`description` 3、`metadata` 1、`license` 1 |
| `~/.codex/skills/`（2 個檔） | `name` 2、`description` 2 |
| `~/.copilot/skills/`（1 個檔） | `name` 1、`description` 1 |

`~/.claude/skills/` 有 2 個 `SKILL.md` 沒有 `name` 與 `description`。不在 Agent Skills 規格內的欄位有 4 種：`disable-model-invocation`、`version`、`tools`、`model`。

### 6.4 Codex 的記憶

- `~/.codex/config.toml` 的 `[features]` 沒有 `memories = true`。
- `~/.codex/memories/` 存在，內容是空的。`~/.codex/memories_v2/` 不存在。

---

## 7. 補查的官方文件事實

以下頁面都在 2026-12-14 重新抓取。這一節用來補上 [docs/README.md](../README.md) 中原本寫「研究檔未記載」的欄位。

### 7.1 Codex CLI

| 項目 | 事實 | 來源 |
|---|---|---|
| 指令檔的引用語法 | 官方頁面沒有記載任何引用語法。實測也不展開（§3） | [AGENTS.md 頁](https://learn.chatgpt.com/docs/agent-configuration/agents-md) |
| 指向額外 skills 目錄的設定 | 設定參考中 `skills.*` 只有 4 類鍵：`skills.bundled.enabled`、`skills.include_instructions`、`skills.max_context_tokens`、`skills.config`（停用或啟用個別 skill）。沒有新增目錄的鍵 | [Config reference](https://learn.chatgpt.com/docs/config-file/config-reference) |
| skills 的位置表 | `$CWD/.agents/skills`、上層到 `$REPO_ROOT/.agents/skills`、`$HOME/.agents/skills`、`/etc/codex/skills`、內建。表內沒有 `~/.codex/skills` | [Build skills](https://learn.chatgpt.com/docs/build-skills) |
| skill 資料夾是 symlink | 支援，會跟隨到目標 | 同上 |
| 同名 skill | 不合併，兩個都會出現 | 同上 |
| 記憶的位置 | 在 `$CODEX_HOME` 之下：`memories/` 或 `memories_v2/`。`memories.*` 的設定鍵沒有指定目錄的鍵。要搬位置只能改 `CODEX_HOME`，那會連同整個 Codex 設定一起搬 | [Memories](https://learn.chatgpt.com/docs/customization/memories)、[Config reference](https://learn.chatgpt.com/docs/config-file/config-reference) |
| 檢查載入了哪些指令檔 | `codex -c log_dir=./.codex-log`，再看 `codex-tui.log` | [AGENTS.md 頁](https://learn.chatgpt.com/docs/agent-configuration/agents-md) |

### 7.2 GitHub Copilot CLI（只有文件，沒有實測）

| 項目 | 事實 | 來源 |
|---|---|---|
| 重複的指令檔 | 內容完全相同的 `copilot-instructions.md`、repository-wide、agent instructions 會被去重。沒有定義優先序 | [Adding custom instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions#how-multiple-instruction-files-interact) |
| `@` 引用 | `.github/copilot-instructions.md`、`AGENTS.md`、`CLAUDE.md` 內的 `@相對路徑` 會被讀入，可以遞迴。`GEMINI.md` 與 `*.instructions.md` 內不展開 | 同上 |
| `@` 引用的路徑限制 | how-to 頁：絕對路徑與 `~/` 開頭的路徑不載入。command reference：路徑可以是相對或絕對。兩頁不一致 | 同上；[CLI command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-instructions-imports) |
| 指令檔的大小上限 | 兩頁都沒有寫數值。command reference 只說引用有「depth limit, with cycle and size guards」 | [CLI command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#custom-instructions-imports) |
| `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` | 從指定目錄讀「Additional `AGENTS.md` and `*.instructions.md` files」。文件沒有說它會讀其他檔名 | [Adding custom instructions](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions#types-of-custom-instructions) |
| skill 的 frontmatter 欄位 | `name`（最多 64 字元）、`description`（最多 1024 字元）、`argument-hint`、`allowed-tools`（逗號分隔或 YAML 陣列）、`user-invocable`、`disable-model-invocation` | [CLI command reference › Skills reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#skills-reference) |
| skill 目錄的優先序 | `.github/skills/` → `.agents/skills/` → `.claude/skills/` → 上層的 `.github/skills/` → `~/.copilot/skills/` → `~/.agents/skills/` → plugin → `COPILOT_SKILLS_DIRS` → `--add-dir` → 內建。同名時先找到的勝 | 同上 |
| 新增 skills 目錄 | `COPILOT_SKILLS_DIRS`、`/skills add <目錄>`、`copilot skill add`、`--add-dir`。排除目錄用 `ignoredSkillsLocations` | 同上；[Adding agent skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills) |
| skill 資料夾是 symlink 或 junction | 兩頁都沒有記載 | — |
| 不認得的 frontmatter 欄位 | 兩頁都沒有記載 | — |
| MCP 傳輸 | `local` 或 `stdio`；`http`（Streamable HTTP，`streamable-http` 是別名）；`sse` | [CLI command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference) |

`argument-hint`、`user-invocable`、`disable-model-invocation` 這三個欄位，Claude Code 與 Copilot CLI 都有記載。它們不在 Agent Skills 規格內。

Copilot CLI 同時讀 `.agents/skills/` 與 `.claude/skills/`。在 §4.2 的 `p11` 配置下，它會經由兩條路徑看到同一個 skill。文件說同名時先找到的勝。這個情況沒有實測。

### 7.3 Antigravity CLI（`agy`）

| 項目 | 事實 | 來源 |
|---|---|---|
| skill 的 `name` | 選填。沒有寫時用資料夾名稱 | [Skills](https://antigravity.google/docs/skills) |
| 全域 skills 的優先序 | CLI 專用的 `~/.gemini/antigravity-cli/skills/` 與 `~/.gemini/skills/` 最優先。其次是 `~/.gemini/config/skills/`。`~/.agents/skills/` 排在它之後 | [Customization discovery](https://antigravity.google/docs/customization-discovery) |
| `~/.agents/skills/` 從哪一版開始讀 | 1.5.16 | 本機 `agy changelog` |
| `skills.json` 的路徑 | 文件：絕對路徑與 `~` 開頭的路徑在全域與 workspace 的 manifest 都可以用。changelog 1.5.2：workspace 的 `.agents/skills.json` 只載入 workspace 或 repo root 之內的項目；絕對路徑、`../`、symlink 指向外面的項目會被略過。兩者不一致，本次沒有測 | [Customization discovery](https://antigravity.google/docs/customization-discovery)；本機 `agy changelog` |
| `~` 路徑的修正 | 1.5.30 修正：manifest 內 `~` 開頭的路徑在全域設定被忽略、在 workspace 設定被當成字面目錄 | 本機 `agy changelog` |
| workspace 的 MCP 設定 | `<workspace>/.agents/mcp_config.json`。全域是 `~/.gemini/config/mcp_config.json` | [MCP](https://antigravity.google/docs/mcp) |
| MCP 傳輸 | `stdio` 與 Streamable HTTP。不支援舊的 HTTP+SSE，也不支援 `httpUrl`、`sseUrl` 欄位 | 同上 |
| 全域規則檔是 symlink | 1.2.15 修正：全域的 `GEMINI.md`、`AGENTS.md` 是指向同一個檔的 symlink 時，內容被重複加入 | 本機 `agy changelog` |
| 規則的大小限制 | 單檔 24,000 bytes。全域與 `always_on` 規則共用 20,000 tokens | [Rules](https://antigravity.google/docs/rules) |
| 關閉 headless 的 slash command | `--disable-slash-commands`：「Disable slash command and skill expansion in print mode」 | 本機 `agy --help` |
| 手動更新 | `agy update` | 本機 `agy --help` |
| symlink 或 junction 形式的 skill 資料夾 | skills、rules、customization-discovery 三頁都沒有記載 | — |

`agy` 隨附的 `migrate-agent-settings/SKILL.md` 寫「The `name` in frontmatter must match the folder name」。這一句出現在「搬移 Claude Code skill」的步驟說明內。它和 §4 的實測結果不同。

### 7.4 arXiv 2602.11988

重新讀了 [HTML v3](https://arxiv.org/html/2602.11988v3) 的全文。

- 作者的機構是「Department of Computer Science, ETH Zurich」。全文首頁有列。
- 引言：「developer-committed files outperform LLM-generated ones by a significant margin of 7% on average」。這是「開發者寫的檔」對「LLM 產生的檔」的比較。
- 4.2 節：「Developer-provided context files improve agent performance by 2.4% on average (p=21%), significantly outperforming LLM-generated ones (p=3.8%)」。這是「開發者寫的檔」對「沒有檔」的比較。
- 兩個數字的比較基準不同。4.2 節沒有說明 7% 的算法。Table 3 沒有讀。
- 4.2 節另有：LLM 產生的檔讓解題率平均下降 0.5%（SWE-bench）與 2%（CTXbench），成本平均增加 20% 與 23%。開發者寫的檔讓步數平均增加 3.34，成本最多增加 19%。
- 限制一節的第一項：評估只涵蓋 Python。

[07-shared-memory-knowledge.md](07-shared-memory-knowledge.md) D1 引用的數字都和全文相符。

---

## 8. 對其他研究檔的更正與補充

| 檔案 | 原本的說法 | 更正或補充 |
|---|---|---|
| [01](01-claude-code.md) §10 | 沒有實測 `AGENTS.md` 與 `CLAUDE.md` 的互斥 | 已實測，和文件一致（§3） |
| [01](01-claude-code.md) §3.1 | skill 資料夾可以是 symlink | 目錄 junction 也可以，單一 skill 與整個目錄都可以（§4） |
| [02](02-codex-cli.md) | 沒有記載引用語法 | 官方頁面沒有引用語法；實測不展開（§3、§7.1） |
| [02](02-codex-cli.md) §3.2 | `~/.codex/skills` 是 deprecated 但仍讀 | 本機 0.177.4 沒有列出這個目錄內的 2 個 skill（§4.4）。原因沒有查明 |
| [02](02-codex-cli.md) §10 | untrusted 專案是否載入 `AGENTS.md` | 沒有信任設定的專案，`debug prompt-input` 仍含 `AGENTS.md`（§5.4）。互動流程沒有測 |
| [03](03-antigravity-agy.md) §3 | frontmatter 的 `name` 必須和資料夾名稱一致 | 實測 1.5.30 照常載入不一致的 skill（§4）。官方文件說 `name` 是選填 |
| [03](03-antigravity-agy.md) §10 | `agy changelog` 沒有執行；本機是 1.5.21 | 已執行。本機已自動更新到 1.5.30（§1） |
| [05](05-open-standards.md) §10 | Claude Code 的 `AGENTS.md` 行為需要確認 | 官方文件與實測都已確認（§3） |
| [06](06-sync-tools.md) §4.2 | Copilot CLI 會不會展開 `CLAUDE.md` 內的 `@AGENTS.md`：未驗證 | 官方文件說會展開（§7.2）。沒有實測 |
| [06](06-sync-tools.md) §4.3 | junction 可以用在 skills 目錄 | `agy` 不列出單一 skill 的 junction（§4）。這影響以「每個 skill 一個連結」運作的工具 |
| [06](06-sync-tools.md) §7 | Antigravity 專案層 MCP 路徑說法不一 | 官方文件是 `<workspace>/.agents/mcp_config.json`（§7.3） |
| [07](07-shared-memory-knowledge.md) D1 | 機構未驗證；「7%」待核對 | 都已核對（§7.4） |
| [08](08-session-handoff-orchestration.md) §C1、§8 | `agy -p` 非 TTY 的 issue 是否修復 | 兩個 issue 都已關閉；本機沒有重現（§5.1） |

各檔案內的對應位置已加上「見 09」的註記。

---

## 9. 副作用與清理

測試在這台機器上造成的變化，以及處理方式：

| 變化 | 處理 |
|---|---|
| `agy` 自動更新：1.5.21 → 1.5.30 | 沒有還原。舊執行檔仍在 `%LOCALAPPDATA%/agy/bin/`，檔名是 `agy.exe.<時間戳>.old` |
| `agy` 建立了 3 個對話（3 次模型呼叫） | 已用 `agy conversations clean --yes <id>` 刪除這 3 個。對話總數從 120 回到 117 |
| Claude Code 在 `~/.claude/projects/` 建立了 7 個空資料夾 | 已刪除。每個資料夾只有一個空的 `memory/` |
| 專案內的暫時資料夾 `.xa-verify-tmp/`（兩輪各建立一次） | 已刪除。每次都先移除 junction，再刪除資料夾 |
| session 暫存目錄內的測試專案與輸出 | 保留在暫存目錄。它會被系統清理 |

沒有修改任何全域設定檔、全域 skills 目錄、信任清單。

模型呼叫次數：

- Claude Code：8 次，都用 `haiku`。第 1 次沒有關閉 MCP，輸入約 245,000 tokens。其餘 7 次各約 21,000 tokens。
- `agy`：3 次，每次約 15,000 tokens。另有 12 次 `/skills`，不呼叫模型。
- Codex：0 次。

---

## 10. 沒有測的項目

1. **GitHub Copilot CLI 的所有行為。** 沒有安裝。§7.2 全部來自文件。
2. **全域目錄內的 junction。** 例如 `~/.claude/skills` 指向 `~/.agents/skills`。測試需要在全域目錄新增或替換項目，所以沒有做。專案層的結果見 §4。
3. **全域指令檔的引用組合。** 例如 `~/.gemini/AGENTS.md` 內的 `@[label](path)`，或 `~/.claude/CLAUDE.md` 引用 `~/.claude/` 以外的檔案。測試需要修改全域檔，所以沒有做。專案層的語法結果見 §3。Claude Code 的同目錄相對引用有旁證（§3）。
4. **檔案 symlink 與目錄 symlink。** 這台機器無法不提權建立（§6.1）。
5. **Claude Code 的 `claude-md-and-agents-md` 設定。** 沒有測兩個檔都讀的模式。
6. **`.claude/AGENTS.md`。** 除錯紀錄顯示 Claude Code 會檢查這個位置（§3）。沒有測。
7. **`agy` 不列出單一 skill junction 的原因。** 只確認了現象。
8. **`agy` 的 `swarm` 為什麼時有時無。**（§4.4）
9. **Codex 的 skills 清單為什麼沒有 description；為什麼沒有 `~/.codex/skills/`。**（§4.4）
10. **擴充欄位的效果。** 只測了 skill 有沒有被列出。沒有測 `allowed-tools`、`hooks`、`context: fork` 等欄位在 Codex 與 `agy` 有沒有作用。
11. **skill 實際被觸發與執行。** 所有 skills 測試只確認「工具有沒有列出這個 skill」。
12. **Codex 互動 session 的信任流程。**（§5.4）
13. **`agy` 1.5.21 的行為。** 自動更新後無法再測舊版。

---

## 11. 來源

### 本機

- `claude --version`、`codex --version`、`agy --version`、`agy --help`
- `codex debug prompt-input`
- `agy -p "/skills"`、`agy -p ... --output-format json`、`agy changelog`、`agy conversations list`
- `claude -p ... --output-format stream-json --verbose --debug-file`
- `agy` 隨附文件：`~/.gemini/antigravity-cli/builtin/skills/agy-customizations/docs/json_configs.md`、`~/.gemini/antigravity-cli/builtin/skills/migrate-agent-settings/SKILL.md`
- PowerShell `New-Item -ItemType Junction`、`New-Item -ItemType SymbolicLink`；`git config --system --get core.symlinks`

### 官方文件（2026-12-14 抓取）

- Codex：[Custom instructions with AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)、[Build skills](https://learn.chatgpt.com/docs/build-skills)、[Memories](https://learn.chatgpt.com/docs/customization/memories)、[Config reference](https://learn.chatgpt.com/docs/config-file/config-reference)
- Copilot CLI：[Adding custom instructions for GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)、[Adding agent skills for GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills)、[GitHub Copilot CLI command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference)
- Antigravity：[Skills](https://antigravity.google/docs/skills)、[Rules](https://antigravity.google/docs/rules)、[Customization discovery](https://antigravity.google/docs/customization-discovery)、[MCP](https://antigravity.google/docs/mcp)、[文件索引](https://antigravity.google/docs/llms.txt)

### 其他

- arXiv 2602.11988 v3 全文：https://arxiv.org/html/2602.11988v3
- GitHub issue：[google-antigravity/antigravity-cli#76](https://github.com/google-antigravity/antigravity-cli/issues/76)、[#318](https://github.com/google-antigravity/antigravity-cli/issues/318)（從公開網頁讀取狀態）
