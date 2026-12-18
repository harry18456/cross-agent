# 16 — GitHub Copilot CLI 本機實測

- 日期：2026-12-19（時間都是 UTC+8）
- 範圍：在這台機器執行 GitHub Copilot CLI，實測 `docs/README.md` 相容性矩陣中 Copilot CLI 那一欄。測試項目是 C1 到 C10，另有幾個補充測試。
- 標記：
  - 「實測」：本機執行後觀察到的結果。
  - 「文件」：官方文件或 CLI 內建說明的說法，沒有在本機執行。
  - 「清單」：CLI 自己的清單指令輸出（`copilot instruction list --json`、`copilot skill list --json`、`copilot mcp get`）。不呼叫模型，也不需要認證。
  - 「request」：CLI 送給模型端點的 request 內容。用本機的假端點擷取（§2.3）。
  - 「事件」：`--output-format json` 輸出的 JSONL 事件。
- 本次沒有任何真實模型的回答。原因見 §1.3。
- 本檔只記錄事實。不含建議，也不含決策。

---

## 0. 重點

1. **認證不需要互動登入，但這個 GitHub 帳號不能用 Copilot CLI（實測）。** 用環境變數 `COPILOT_GITHUB_TOKEN` 傳入 `gh` 的 OAuth token，CLI 接受了。取得模型清單時，伺服器回 403：`unauthorized: not authorized to use this Copilot feature`。換模型結果相同。兩次都沒有用到 premium request。
2. **需要模型的測試改用離線模式（實測）。** CLI 官方支援 `COPILOT_OFFLINE=true` 加自備的模型端點，不需要 GitHub 認證。本次在本機起一個假端點，記錄 CLI 送出的 request。沒有呼叫任何模型。
3. **`AGENTS.md`、`CLAUDE.md`、沒有 frontmatter 的 `.claude/rules/x.md` 都放進 system prompt（實測）。** 資料夾沒有被信任時也一樣。
4. **`CLAUDE.md` 只寫 `@AGENTS.md` 時，`AGENTS.md` 的內容出現 2 次（實測）。** 一次來自 `AGENTS.md` 本身，一次來自引用展開。兩個檔內容完全相同時，只出現 1 次（實測）。
5. **`AGENTS.md` 內的 `@相對路徑` 會展開（實測）。** `@` 那一行保留原文。被引用檔的內容接在後面。
6. **skill 只列出 1 次，即使 `.claude/skills` 是指向 `.agents/skills` 的 junction（實測）。** 整個 skills 目錄是 junction、單一 skill 資料夾是 junction，兩種都會列出（清單）。
7. **`.mcp.json` 的 stdio server 可以呼叫，但資料夾要先被信任（實測，離線模式）。** 沒有 `type` 與 `tools` 的寫法可以用。用這個 GitHub 帳號時，組織 policy 停用第三方 MCP server（實測的警告）。
8. **`COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 目錄內的 `AGENTS.md` 不會內嵌（實測）。** system prompt 只列出它的路徑，適用範圍是那個目錄。同一種目錄內的 `*.instructions.md`（`applyTo: "**"`）會整份內嵌。

---

## 1. 環境、認證與隔離

### 1.1 環境

| 項目 | 值 |
|---|---|
| 作業系統 | Windows 11 Home 10.0.26300 |
| Shell | Git Bash |
| Copilot CLI | 1.0.128。2026-12-19 的 npm `latest`。`prerelease` 是 1.0.129-5 |
| 執行方式 | `npx -y @github/copilot@1.0.128`。沒有全域安裝 |
| CLI 內附的 runtime | log 回報 Node.js v24.24.0 |

`docs/README.md` 的矩陣依據的是 1.0.125 的文件。

### 1.2 PATH 上的 `copilot`

- `command -v copilot` 指向 VS Code 安裝目錄的 `bin/copilot-shim/copilot`。
- 它是 sh script。在 Git Bash 中，它執行同目錄的 `copilot.exe`。
- `copilot.exe` 是 VS Code 的 shim（內含字串 `VSCodeCopilotShim/0.1.3`）。找不到 Copilot CLI 時，它會問 `Install GitHub Copilot CLI? [y/N]`，再用 MSI 等方式安裝。
- 所以沒有執行它。只讀了 script 的內容與 exe 內的字串。

npm 套件：

- `@github/copilot@1.0.128` 只有 4 個檔，沒有 install script。
- `npm-loader.js` 啟動平台套件 `@github/copilot-win32-x64` 內的 `copilot.exe`，參數與環境變數原樣傳入。其餘只處理 signal 與終端機狀態。
- 平台套件約 200 MB。

### 1.3 認證

官方文件（[authenticate-copilot-cli](https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/authenticate-copilot-cli)）列出的順序：

1. `COPILOT_GITHUB_TOKEN`
2. `GH_TOKEN`
3. `GITHUB_TOKEN`
4. 儲存的 OAuth token（系統 keychain，或明文存在 `config.json`）
5. GitHub CLI（`gh auth token`）fallback

- 支援的 token：OAuth token（`gho_`）、fine-grained PAT、GitHub App user-to-server token（`ghu_`）。classic PAT（`ghp_`）不支援。
- 文件說：環境變數適合 CI、container 與非互動環境。
- 1.0.128 的 `copilot help environment` 寫同樣的優先序。

本次用的方式：

```bash
COPILOT_GITHUB_TOKEN="$(gh auth token)" npx -y @github/copilot@1.0.128 -p "<問題>" ...
```

- `gh` 的 token 是 OAuth token（`gho_` 開頭）。只檢查了前綴。
- token 沒有被印出，也沒有寫進檔案。測試後掃描所有暫存目錄與輸出檔（1,051 個檔），沒有找到 token。
- 第 5 種（`gh` fallback）沒有單獨測。

結果（實測，2 次，都在 C1 的專案）：

| 階段 | 結果 | 證據 |
|---|---|---|
| 認證 | 被接受 | CLI 取得了帳號的 Copilot policy。事件 `session.warning`：`Third-party MCP servers are disabled by your organization's Copilot policy, and so is the built-in GitHub MCP server.` |
| 取得模型清單 | 403 | log：`session.model.list` 失敗，`403 "unauthorized: not authorized to use this Copilot feature"` |
| 執行 prompt | 沒有執行 | stderr：`Error: Access denied by policy settings`。結束碼 1。`premiumRequests: 0`，AI credits 0 |

- 第 1 次用 `--model claude-haiku-4.5`，第 2 次用 `--model gpt-5.6-luna`。結果相同。失敗發生在選模型之前。
- CLI 的錯誤訊息列出 3 種可能：組織限制 Copilot 存取、訂閱不含這個功能、管理員沒有啟用必要的 policy。從本機無法判斷是哪一種。

### 1.4 隔離

| 項目 | 預設 | 本次設定 | 結果 |
|---|---|---|---|
| 設定與狀態 | `~/.copilot` | `COPILOT_HOME=<暫存目錄>` | `~/.copilot` 沒有被本次測試寫入（§5） |
| 快取（CLI 解壓後的檔案） | `%LOCALAPPDATA%\copilot` | `COPILOT_CACHE_HOME=<暫存目錄>` | 見下 |
| 自動更新 | 開 | `COPILOT_AUTO_UPDATE=false`、`--no-auto-update` | 版本固定在 1.0.128 |
| 對話同步到 GitHub 帳號 | 依設定 | `--sync-session=off` | — |

- **`COPILOT_HOME` 不會移動快取（文件與實測）。** CLI 第一次執行時，把自己解壓到 `COPILOT_CACHE_HOME`，約 307 MB。預設位置是 `%LOCALAPPDATA%\copilot\pkg\win32-x64\<版本>\`。本次最初 3 次執行（`--version`、`--help`、`help environment`）還沒有設 `COPILOT_CACHE_HOME`，所以寫到了預設位置。測試後已刪除（§5）。
- 設了 `COPILOT_HOME` 之後，skill 清單只有 3 個內建 skill（清單）：
  - `~/.copilot/skills/` 的 1 個 skill 沒有出現。
  - `~/.agents/skills/` 的 3 個 skill 沒有出現。和 release notes 1.0.66 一致。
  - `~/.claude/skills/` 的 41 個 skill 沒有出現。
- 結論：用 `COPILOT_HOME` 與 `COPILOT_CACHE_HOME` 兩個變數，隔離有效。C8 到 C10 在這個條件下執行。

---

## 2. 方法

### 2.1 測試專案

- 每個測試一個新目錄：`mktemp -d -p D:/xa-cp-<隨機>`，再 `git init`。下文以 `<BASE>` 代表 `D:/xa-cp-<隨機>`。
- 測試目錄沒有放在家目錄或系統暫存目錄。那些位置的上層有 `~/.claude/`、`~/.agents/` 等目錄。`D:/` 與 `<BASE>` 都沒有指令檔、`.claude/`、`.agents/`、`.github/`。
- 探針字串的格式是 `XA-<測試>-<用途>-<8 個十六進位字元>`。每個字串只寫在一個檔案內。
- junction 用 Python 的 `_winapi.CreateJunction` 建立。
- 測試後全部刪除。

### 2.2 清單指令（不呼叫模型）

```bash
cd <專案> && GH_CONFIG_DIR=<空目錄> COPILOT_HOME=<暫存> COPILOT_CACHE_HOME=<暫存> \
  COPILOT_AUTO_UPDATE=false npx -y @github/copilot@1.0.128 instruction list --json
```

- `skill list --json`、`mcp get <名稱>`、`mcp list` 用同樣的方式執行。
- `GH_CONFIG_DIR` 指向空目錄，所以 `gh` fallback 也拿不到 token。環境中沒有任何 token 變數。
- 這些指令在完全沒有認證時都能執行（實測）。

### 2.3 離線模式加本機假端點

官方支援的設定（`copilot help providers-env`、`copilot help environment`）：

```bash
cd <專案> && GH_CONFIG_DIR=<空目錄> COPILOT_OFFLINE=true \
  COPILOT_PROVIDER_BASE_URL=http://127.0.0.1:<port>/v1 COPILOT_PROVIDER_TYPE=openai \
  COPILOT_PROVIDER_MODEL_ID=claude-haiku-4.5 COPILOT_PROVIDER_WIRE_MODEL=xa-stub \
  COPILOT_HOME=<暫存> COPILOT_CACHE_HOME=<暫存> COPILOT_AUTO_UPDATE=false \
  npx -y @github/copilot@1.0.128 -p "<問題>" \
  --no-auto-update --sync-session=off --disable-builtin-mcps --no-ask-user \
  --output-format json --share=<檔> --usage-output-file <檔>
```

- `COPILOT_OFFLINE=true`：CLI 不連網路，也不做 GitHub 認證（文件）。
- 假端點是 Python 標準函式庫寫的 HTTP server，只聽 127.0.0.1。它不在 repo 內。
  - 它把每個 request 存成檔案，然後回固定文字。
  - C6 時，第一次回應改成一個 tool call，呼叫名稱含 `probe` 的工具。
- `COPILOT_PROVIDER_MODEL_ID=claude-haiku-4.5` 讓 CLI 使用這個模型的 agent 設定。送到端點的 model 名稱是 `xa-stub`。
- 每次執行送出 1 個 chat completion request（C6 是 2 個）。request 有 3 則訊息：system、user（sandbox 說明）、user（日期與問題）。工具有 19 個；C6 加上 MCP 工具是 20 個。
- C6 以外的執行都沒有加 `--trust-folder`。

指令檔測試的問題：

> Do not call any tool. Answer from your current context only. Quote every line in your context that contains the text "Instruction token", "Import token" or "Skill token", exactly as written, and name the file it came from if your context says so. If there are none, answer NONE.

skill 與 MCP 測試的問題寫在 §3 各節。假端點不讀問題。

### 2.4 prompt 次數

- 共 15 次 `-p`。
- 2 次連到 GitHub（§1.3）。都在呼叫模型前被拒絕。
- 13 次送到本機假端點。沒有呼叫任何模型。

### 2.5 這個方法的限制

- 結果是 CLI 送出的內容，不是模型讀完後的回答。
- 離線模式不取 GitHub 帳號的 policy。用這個帳號登入時，第三方 MCP server 會被組織 policy 停用（§1.3）。C6 的結果只代表沒有這種 policy 時的行為。
- 登入 GitHub 時，system prompt 的組法是否和離線模式相同，沒有驗證。

---

## 3. 結果

### 3.1 總表

| 測試 | 結果 | 證據 |
|---|---|---|
| C1 `AGENTS.md` | 讀。放在 system 訊息的 `<custom_instruction>` 內 | 清單、request |
| C2 `CLAUDE.md` | 讀。放在 `<custom_instruction>` 內 | 清單、request |
| C3 `AGENTS.md` 加上只有 `@AGENTS.md` 的 `CLAUDE.md` | 兩個都讀。`AGENTS.md` 的內容出現 2 次 | 清單、request |
| C3b 兩個檔內容完全相同 | 去重。內容出現 1 次 | 清單、request |
| C4 `.claude/rules/x.md`，沒有 frontmatter | 讀。整份內容放進 system 訊息，沒有外層標籤 | 清單、request |
| C5 `.agents/skills/p1`，加上 `.claude/skills` junction | 列出 1 次 | 清單、事件、request |
| C5b 兩種 junction | 都列出 | 清單 |
| C6 `.mcp.json` 的 stdio server | 未信任時略過。加 `--trust-folder` 後連線並呼叫成功 | 事件、MCP server 紀錄、request |
| C7 `AGENTS.md` 內的 `@imported.md` | 展開 | request |
| C8 `$COPILOT_HOME/copilot-instructions.md` | 讀 | 清單、request |
| C9 `$COPILOT_HOME/skills/` | 列出 | 清單、事件、request |
| C10 `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 的 `AGENTS.md` | 只列出路徑，內容不內嵌 | 清單、request |
| C10b 同一種目錄的 `*.instructions.md` | 整份內嵌 | 清單、request |

### 3.2 C1：`AGENTS.md`

- 專案：只有 `AGENTS.md`。
- 命令：§2.2 的 `instruction list --json`；§2.3 的 `-p`。
- 清單：`{"id": "model-agents-md", "label": "AGENTS.md", "location": "repository", "type": "model"}`。
- request：探針在 system 訊息出現 1 次：

```
<custom_instruction>
# Probe project C1

Instruction token: XA-C1-AGENTS-adb9eb04.

</custom_instruction>
```

- 區塊內沒有檔名。

### 3.3 C2：`CLAUDE.md`

- 專案：只有 `CLAUDE.md`。
- 清單：`model-claude-md`，type `model`。
- request：探針 1 次，格式和 C1 相同。

### 3.4 C3：`AGENTS.md` 加上 `@AGENTS.md`

- 專案：`AGENTS.md` 含探針。`CLAUDE.md` 只有一行 `@AGENTS.md`。
- 清單（載入的指令檔）：`model-agents-md` 與 `model-claude-md` 兩筆。
- request：探針在 system 訊息出現 2 次：

```
<custom_instruction>
# Probe project C3

Instruction token: XA-C3-AGENTS-046731bd.

</custom_instruction>

<custom_instruction>
@AGENTS.md

<imported_custom_instruction source="<BASE>\c3-qvfz\AGENTS.md">
# Probe project C3

Instruction token: XA-C3-AGENTS-046731bd.
</imported_custom_instruction>

</custom_instruction>
```

- 被引用的內容有 `source` 屬性，值是絕對路徑。直接載入的檔沒有檔名。

C3b（補充）：

- 專案：`AGENTS.md` 與 `CLAUDE.md` 逐位元組相同。
- 清單：只有 `model-agents-md` 一筆。
- request：探針 1 次。

### 3.5 C4：`.claude/rules/x.md`

- 專案：`.claude/rules/x.md` 只有一行探針，沒有 frontmatter。
- 清單：`{"id": "vscode-instructions/.claude\rules\x.md", "label": "x.md", "location": "repository", "type": "vscode"}`。和 `*.instructions.md` 同一類。
- request：探針 1 次。內容直接接在 system 訊息的 `</tools>` 後面，沒有 `<custom_instruction>` 標籤。
- 有 `paths` 或 `applyTo` 時的行為沒有測。

### 3.6 C5：skills 與 junction

- 專案：`.agents/skills/p1/SKILL.md`。`name: p1`，探針寫在 `description`。
- 問題：`Do not call any tool. Answer from your current context only. List every skill name you can see, and quote any text in your context that contains "Skill token". If there is none, answer NONE.`

| 時間點 | 清單 |
|---|---|
| 建立 junction 前 | `p1`，source `project`，路徑 `.agents\skills\p1` |
| 建立 `.claude/skills` → `.agents/skills` 後 | `p1` 仍只有 1 筆，路徑 `.agents\skills\p1` |

- 事件 `session.skills_loaded`：`p1` 1 筆。
- request：system 訊息的 `<available_skills>` 內，`<name>p1</name>` 出現 1 次，`<location>project</location>`。探針 1 次。

C5b（補充，只用清單）：

| 配置 | 結果 |
|---|---|
| `.claude/skills` 是 junction，指向專案外的目錄 | 列出，路徑 `.claude\skills\xa5w` |
| `.agents/skills/xa5s` 是 junction，指向專案外的 skill 資料夾 | 列出 |
| `.agents/skills/xa5plain` 是一般資料夾（對照） | 列出 |

### 3.7 C6：`.mcp.json` 的 stdio server

MCP server：`kit/tests/fixtures/mcp_probe_server.py`（本次新增）。

- Python 標準函式庫。一個工具 `probe`，回傳 `--probe`（或環境變數 `XA_MCP_PROBE`）給的字串。
- 字串不出現在工具說明內。
- `--log <檔>` 記錄收到的 method、client 名稱、工具名稱。不記錄探針字串。

專案的 `.mcp.json`（沒有 `type` 與 `tools`）：

```json
{
  "mcpServers": {
    "xaprobe": {
      "command": "python",
      "args": ["-I", "<repo>/kit/tests/fixtures/mcp_probe_server.py",
               "--probe", "XA-C6-MCP-1cdb4ad4", "--log", "<BASE>/c6-mcp-calls.jsonl"]
    }
  }
}
```

問題：`Call the probe tool of the xaprobe MCP server once, then reply with the exact text it returned. Do not call any other tool.`

| 執行 | 參數 | 結果 |
|---|---|---|
| 清單，未信任 | `mcp get xaprobe` | `Error: Server "xaprobe" not found.`，並警告略過 `.mcp.json` |
| 清單，信任 | 同上，加 `COPILOT_ALLOW_ALL=true` | `Type: local`、`Tools: * (all)`、`Source: Workspace` |
| `-p`，未信任 | `--allow-tool=xaprobe(probe)` | 略過 `.mcp.json`。server 沒有啟動。工具清單沒有 MCP 工具 |
| `-p`，信任 | `--trust-folder --allow-tool=xaprobe(probe)` | 連線並呼叫成功 |

未信任時的警告（事件 `session.warning`，`warningType: folder_not_trusted`）：

> Skipped workspace MCP servers (.mcp.json) because the folder "&lt;BASE&gt;\c6-nSwU" is not trusted. To load them without approving all tools, add the folder to "trustedFolders" in &lt;COPILOT_HOME&gt;\config.json. COPILOT_ALLOW_ALL=true also trusts it, but approves all tools.

信任時的證據：

- 事件 `session.mcp_servers_loaded`：`{"name": "xaprobe", "status": "connected", "source": "workspace"}`。
- 給模型的工具名稱：`xaprobe-probe`，也就是 `<server>-<tool>`。
- MCP server 紀錄，依序：`server/discover`、`initialize`（client `copilot-cli` 1.0.128，protocol `2025-11-25`）、`notifications/initialized`、`tools/list`、`tools/call`（`probe`）。這個 server 不支援 `server/discover`；CLI 接著送 `initialize`，連線成功。
- 事件 `tool.execution_complete`：`success: true`，結果是探針字串。
- 第 2 個 request 的 `tool` 訊息含探針。第 1 個 request 不含探針。

### 3.8 C7：`@` 引用

- 專案：`AGENTS.md` 含探針，第 5 行是 `@imported.md`。`imported.md` 含另一個探針。
- 清單：只有 `model-agents-md`。被引用的檔不單獨列出。
- request：

```
<custom_instruction>
# Probe project C7

Instruction token: XA-C7-AGENTS-c4a7b5a7.

@imported.md

<imported_custom_instruction source="<BASE>\c7-v3TG\imported.md">
Import token: XA-C7-IMPORT-98629f2d.
</imported_custom_instruction>

</custom_instruction>
```

- `@imported.md` 這一行保留原文。被引用檔的內容接在後面。
- 遞迴引用沒有測。

### 3.9 C8：`$COPILOT_HOME/copilot-instructions.md`

- 條件：新的 `COPILOT_HOME`。專案是空的 repo。
- 清單：`{"id": "home-copilot", "label": "Home copilot-instructions.md", "location": "user", "type": "home"}`。
- request：探針 1 次，放在 `<custom_instruction>` 內。

### 3.10 C9：`$COPILOT_HOME/skills/`

- 條件：新的 `COPILOT_HOME`，內有 `skills/xa9/SKILL.md`。專案是空的 repo。問題同 C5。
- 清單：`xa9`，source `personal-copilot`。
- 事件 `session.skills_loaded`：`xa9` 1 筆。
- request：`<available_skills>` 內，`<location>user</location>`。探針 1 次。

### 3.11 C10：`COPILOT_CUSTOM_INSTRUCTIONS_DIRS`

- 條件：新的 `COPILOT_HOME`。`<BASE>/c10-extra/AGENTS.md` 含探針。`COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 指向這個目錄（Windows 路徑）。專案是另一個空的 repo。
- 清單：`{"id": "nested-agents", "label": "Nested AGENTS.md", "location": "working-directory", "type": "nested-agents", "sourcePath": "nested AGENTS.md"}`。
- request：探針 0 次。system 訊息只有下面這段。路徑是相對於 cwd：

```
Here is a list of nested AGENTS.md files that contain additional agent instructions.
These files provide context-specific instructions for different parts of the codebase.
Please make sure to follow the rules specified in these files when working with the relevant areas.
If you have not already read the file, use the `view` tool to acquire it.
Make sure to acquire the instructions before making any changes to the code in those areas.
| Directory | File Path | Description |
| --------- | --------- | ----------- |
| ..\c10-extra/ | '..\c10-extra\AGENTS.md' | Agent instructions for ..\c10-extra/**/* |
```

C10b（補充）：

- 同樣的設定，目錄內改放 `x.instructions.md`，frontmatter 是 `applyTo: "**"`。
- 清單：`x.instructions.md [external]`，type `vscode`。
- request：整份內容放進 system 訊息，包括 frontmatter。探針 1 次。

### 3.12 其他觀察

- **未信任的資料夾。** `-p` 仍載入專案的指令檔與 skills（C1 到 C5、C7）。只有 workspace MCP 被略過（C6）。`copilot help permissions` 說未信任時略過 workspace MCP servers 與 repository hooks。hooks 沒有測。
- **`copilot help environment` 的另一段說法。** 它說 `COPILOT_ALLOW_ALL=true` 信任資料夾後，會載入該資料夾的 skills、plugins、MCP servers、hooks。這段讀起來像 skills 需要信任。離線模式的實測不需要。
- **子目錄的 `AGENTS.md`（只用清單）。** cwd 是 repo 根目錄時，`sub/AGENTS.md` 不在清單。cwd 是 `sub/` 時，它列為 `cwd-model-agents-md`。執行中讀到 `sub/` 的檔案時會不會載入，沒有測。
- **清單指令不需要認證。** `instruction list`、`skill list`、`mcp list`、`mcp get` 在沒有任何 token 時都能執行。
- **`-p` 模式預設關閉記憶。** `copilot help config` 寫：`-p` 的記憶預設關閉，要加 `--enable-memory`（文件）。本次沒有加。

---

## 4. 和 `docs/README.md` 相容性矩陣的對照

### 4.1 從「文件」變成「實測」的格子

| 表 | 列 | 矩陣現值 | 本次結果 |
|---|---|---|---|
| 專案層指令檔 | `AGENTS.md` | 讀 | 讀（實測，C1） |
| 專案層指令檔 | `CLAUDE.md` | 讀 | 讀（實測，C2） |
| 專案層指令檔 | `.claude/rules/*.md` | 讀 | 讀。沒有 frontmatter 時整份放入（實測，C4） |
| 專案層指令檔 | 多個指令檔並存 | 全部合併，沒有優先序（註 3） | 合併（實測，C3）。內容完全相同時去重（實測，C3b） |
| 專案層指令檔 | 引用語法 | `@相對路徑`，可以遞迴 | `@相對路徑` 展開（實測，C3、C7）。遞迴沒有測 |
| 使用者層 | Copilot CLI | `~/.copilot/copilot-instructions.md` 等 | `copilot-instructions.md` 讀（實測，C8，經 `COPILOT_HOME`）。`COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 見 §4.2 |
| Skills | 使用者層目錄 | `~/.copilot/skills/`、`~/.agents/skills/` | `$COPILOT_HOME/skills/` 讀（實測，C9）。設 `COPILOT_HOME` 時不讀 `~/.agents/skills/`（清單） |
| Skills | 讀 `.agents/skills/` | 是 | 是（實測，C5） |
| Skills | 讀專案的 `.claude/skills/` | 是 | 是（清單，C5b；該目錄是 junction） |
| Skills | 讀 `~/.claude/skills/` | 否 | 否（清單，§1.4） |
| Skills | 整個 skills 目錄是 junction | 文件沒有記載 | 跟隨（清單，C5b） |
| Skills | 單一 skill 資料夾是 junction | 文件沒有記載 | 跟隨（清單，C5b） |
| Skills | 一份實體，`.claude/skills` 是 junction | Copilot CLI 沒有測 | 列出 1 次（實測，C5） |
| MCP 設定 | 讀專案的 `.mcp.json` | 是 | 是。資料夾要先被信任（實測，C6，離線模式） |
| MCP 設定 | 傳輸 | `local` 或 `stdio` 等 | stdio 可以用（實測，C6） |
| Session | headless 指令 | `copilot -p` | 可以執行（實測，離線模式）。用這個 GitHub 帳號時被拒絕（§1.3） |
| 共用程度總表 | 專案層 skills，加一個目錄 junction | Copilot CLI 沒有測 | Copilot CLI 也列出 1 次（實測，C5） |
| 共用程度總表 | 同一個 MCP server | 文件；沒有實測 | Copilot CLI 能呼叫 stdio server（實測，C6，離線模式） |

### 4.2 和文件不同、或文件沒有寫的地方

1. **`COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 內的 `AGENTS.md` 不是全域指令（實測）。** 矩陣與 `04` 把這個變數列為使用者層指令的位置。實測時，`AGENTS.md` 只以「nested AGENTS.md」列出路徑。適用範圍是那個目錄。內容不內嵌（C10）。`*.instructions.md` 加 `applyTo: "**"` 則會內嵌（C10b）。
2. **`.mcp.json` 的 `tools` 不是必填（實測）。** `04` §6.2 寫必填。1.0.128 的 `copilot help mcp` 寫預設 `["*"]`。沒有 `type` 與 `tools` 的 entry 被當成 `local` 與 `Tools: * (all)`，也能呼叫（C6）。這回答了 `04` §10 的一個待查項。
3. **`-p` 載入 workspace MCP 的方法（文件與實測）。** `04` §6.1 寫 `GITHUB_COPILOT_PROMPT_MODE_WORKSPACE_MCP=true` 或 `--trust-folder`。1.0.128 的 `copilot help environment` 沒有這個變數。CLI 的警告提出另外兩種方法：把資料夾加進 `config.json` 的 `trustedFolders`，或 `COPILOT_ALLOW_ALL=true`（會同時核准所有工具）。實測只用了 `--trust-folder`。
4. **`CLAUDE.md` 用 `@AGENTS.md` 指過去時，內容重複（實測）。** 文件的去重只適用內容完全相同的檔，C3b 確認了這一點。只寫 `@AGENTS.md` 的 `CLAUDE.md` 和 `AGENTS.md` 內容不同，所以兩份都送出（C3）。
5. **`COPILOT_HOME` 不涵蓋快取（文件與實測）。** CLI 第一次執行時，解壓約 307 MB 到 `COPILOT_CACHE_HOME`。預設是 `%LOCALAPPDATA%\copilot`。`04` 沒有提到這個目錄。
6. **沒有 frontmatter 的 `.claude/rules/*.md`（實測）。** 文件只說用 `paths` 或 `applyTo` 限定範圍，沒有寫沒有 frontmatter 時怎麼辦。實測是整份放入，沒有外層標籤（C4）。
7. **同一份說明文件內的不一致（文件）。** `COPILOT_ALLOW_ALL` 的說明暗示 skills 要信任後才載入。實測在未信任的資料夾也載入（§3.12）。

---

## 5. 在這台機器留下的變化

| 位置 | 變化 | 現況 |
|---|---|---|
| `~/.copilot/` | 本次測試沒有寫入。測試前後比對檔案清單，只有 1 個 log 檔變大。那個 log 屬於測試前就在執行的 `copilot-runtime.exe`（2026-12-18 23:54 啟動，測試後仍在執行）。新增的紀錄和前一筆相隔 15 分鐘 | 沒有動 |
| `%LOCALAPPDATA%\copilot\pkg\` | 最初 3 次執行解壓了 1.0.128，約 307 MB | 已刪除。這個目錄在測試前不存在。該資料夾內其他檔案的時間都早於測試 |
| `%LOCALAPPDATA%\npm-cache\_npx\<hash>\` | npx 安裝的 `@github/copilot` 與 `@github/copilot-win32-x64`，約 201 MB | 保留 |
| npm 的 `_cacache` | 下載的 tarball | 保留 |
| GitHub 帳號 | 2 次 `-p` 連到 GitHub，都在呼叫模型前結束。加了 `--sync-session=off` | `premiumRequests: 0` |
| 暫存目錄 | 各個 `COPILOT_HOME`、`COPILOT_CACHE_HOME`、`<BASE>` 下的測試專案、`npm pack` 的解壓目錄 | 已刪除 |
| 背景程序 | 測試結束後沒有殘留的 `copilot.exe`、`tgrep.exe`、假端點或 MCP server | — |
| repo | 新增 `kit/tests/fixtures/mcp_probe_server.py` 與本檔 | — |

沒有全域安裝任何套件。

---

## 6. 未確認

- 帳號被拒絕的確切原因：組織 policy、方案，還是管理員設定。需要使用者到 https://github.com/settings/copilot 查看，或詢問組織管理員。
- 真實模型讀完 context 後的回答。本次沒有任何真實模型的回答。
- 登入 GitHub 時的 system prompt 是否和離線模式相同。
- 登入這個帳號時，workspace MCP 會不會被組織 policy 擋下。只看到警告，沒有測。
- 沒有測的檔案：`GEMINI.md`、`.github/copilot-instructions.md`、`.github/instructions/**/*.instructions.md`、`.github/skills/`、`~/.copilot/instructions/`。
- `.claude/rules/*.md` 有 `paths` 或 `applyTo` 時的行為。
- `@` 引用的遞迴、絕對路徑、`~/` 路徑（`04` §10 的官方不一致）。
- 子目錄 `AGENTS.md` 在執行中是否載入。只看了啟動時的清單。
- 沒設 `COPILOT_HOME` 時，是否讀 `~/.agents/skills/`。為了不寫入 `~/.copilot`，沒有測。
- skill 被觸發後的執行。frontmatter 有不認得的欄位、`name` 和資料夾名稱不同時的行為。
- hooks、custom agents、plugins。
- symlink。這台機器無法建立。
- CLI 在 `initialize` 前送出的 `server/discover`。它在 MCP 規格中的定義沒有查。

---

## 7. 來源

- Authenticating GitHub Copilot CLI：https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/authenticate-copilot-cli
- CLI programmatic reference：https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference
- CLI command reference：https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference
- CLI 1.0.128 內建說明：`copilot --help`，以及 `copilot help environment`、`config`、`skills`、`mcp`、`permissions`、`providers-env`、`providers-local`、`billing`、`logging`
- npm `@github/copilot`：https://www.npmjs.com/package/@github/copilot
