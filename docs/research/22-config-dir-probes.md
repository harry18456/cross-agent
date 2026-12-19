# 22 設定資料夾被環境變數搬動時的實測（Windows）

- 日期：2026-12-19（時間都是 UTC+8）
- 執行者：實測 subagent（由主 agent 委派）
- 目的：回答 `20` §7 中可以在 Windows 測的項目。
  - Claude Code：設了 `CLAUDE_CONFIG_DIR` 後從哪裡讀 skills 與指令檔；變數寫在 shell 與寫在 `settings.json` 的差別；值以 `~` 開頭時的行為。
  - Codex CLI 的 `CODEX_HOME`；Copilot CLI 的家目錄與 `COPILOT_HOME`。
  - 找出不登入、不呼叫模型就能看到 Claude Code 載入內容的方法，供 Linux 重做。
- 方法摘要：受測工具都在子程序中執行，子程序的家目錄、暫存資料夾與設定資料夾全部指向假的資料夾。沒有呼叫模型，沒有登入，沒有設定 API key。子程序的 HTTP(S) proxy 指向本機的紀錄用 proxy，工具自己發出的連線會被記下並擋掉。
- 抽查：主 agent 對照原始紀錄核對了 `Loading skills from:` 的 6 種情況（沒有設定、只設 shell、只寫在 `settings.json`、兩邊都有、設定資料夾自己再指定、相對路徑），都和 §3 的結論相符。也確認 repo 只新增這一個檔，`D:\` 底下沒有殘留的測試資料夾。

## 0. 重點

1. **設了 `CLAUDE_CONFIG_DIR` 後，Claude Code 的個人 skills 只從 `$CLAUDE_CONFIG_DIR/skills` 讀，不讀 `~/.claude/skills`（實測）。** `CLAUDE.md` 與 `rules/` 也只讀設定資料夾裡的。這和文件一致，表示觀察方法正確。
2. **變數寫在 `~/.claude/settings.json` 的 `env`（絕對路徑）時，skills、`CLAUDE.md`、rules 的結果和寫在 shell 相同（實測）。** 唯一的差別是 `.claude.json`：它留在 `~/.claude.json`，使用者層的 MCP server 也從那裡讀。
3. **shell 與 `settings.json` 都有值時（實測）：**
   - shell 有值時，Claude Code 讀 `$CLAUDE_CONFIG_DIR/settings.json`，不讀 `~/.claude/settings.json`。寫在 `~/.claude/settings.json` 的值不生效，shell 的值生效。
   - 如果 `$CLAUDE_CONFIG_DIR/settings.json` 自己也寫了 `env.CLAUDE_CONFIG_DIR`，這個值會蓋過 shell 的值。skills、`CLAUDE.md`、rules、session 紀錄都改用它，`claude auth status` 也回報它。`.claude.json` 留在 shell 指定的資料夾。
4. **值以 `~` 開頭時不展開，當成相對於目前資料夾的路徑（實測）。**
   - `CLAUDE_CONFIG_DIR='~/cfgt'` 讀寫 `<目前資料夾>\~\cfgt\`，資料夾不存在就建立。寫在 shell 或 `settings.json` 都一樣。
   - `-p` 模式沒有任何警告。執行檔裡有警告的字串，推論只在互動模式顯示，沒有測。
   - 不含 `~` 的相對路徑也以目前資料夾為準。
5. **不登入的觀察方法：`claude -p "/context" --output-format stream-json --verbose --debug-file <檔>`（實測）。**
   - 沒有登入資料也正常結束：結束代碼 0，`num_turns` 0，費用 0。本機 proxy 沒有收到任何連線。
   - 判讀的欄位：init 事件的 `skills`、`memory_paths`，`context_usage` 的 `skills`、`memory_files`，debug 紀錄的 `Loading skills from:`。
   - `claude auth status` 的 `configDirectory` 直接顯示生效的設定資料夾。
6. **Claude Code 不載入「session scratchpad 形狀」路徑底下的 `CLAUDE.md` 與 rules（實測）。** debug 紀錄會寫原因，skills 不受影響。所以 Claude Code 的假 home 改放在 `D:\`，沒有放在指定的工作資料夾（§2.1）。
7. **Codex 0.178.0（實測）：**
   - `CODEX_HOME` 指向不存在的資料夾：結束代碼 1，訊息含 `CODEX_HOME points to "<值>", but that path does not exist`，不會建立資料夾。
   - `CODEX_HOME='~/x'`：不展開，當成 `<目前資料夾>\~\x`。
   - 信任表的鍵用真實路徑時，從真實路徑或 junction 路徑啟動都算信任。鍵用 junction 路徑時，只有從 junction 路徑啟動才算信任。
   - `CODEX_HOME=''` 沒有測。Codex 在 Windows 不看 `USERPROFILE`（實測），退回預設位置時一定會寫入真的 `~/.codex`。
8. **Copilot CLI 1.0.128（實測）：**
   - `HOME` 與 `USERPROFILE` 不同時，讀 `USERPROFILE` 底下的 `.copilot` 與 `.agents/skills`。
   - `COPILOT_HOME='~/x'` 不展開，當成 `<目前資料夾>\~\x`。
   - `COPILOT_HOME` 指向不存在的資料夾時不報錯，直接建立它。
   - 設了 `COPILOT_HOME` 後，不讀 `~/.agents/skills`，也不讀 `~/.copilot/skills`。
9. **真的全域資料夾：受測工具都沒有寫入，只有一個例外。** 我在沒有設 `CODEX_HOME` 的情況下執行了 `codex --version`，Codex 在 `~/.codex/tmp/arg0-windows/` 建立了一個暫存資料夾，之後被 Codex 自己移除。其他差異來自同時執行的其他程序（§8）。

## 1. 版本

| 項目 | 版本 | 執行方式 |
|---|---|---|
| 作業系統 | Windows 11 Home 10.0.26300 | — |
| Claude Code | 2.1.353（init 事件的 `claude_code_version`） | 原生安裝的 `claude.exe`，在原位置執行 |
| Codex CLI | codex-cli 0.178.0 | standalone 安裝的 `codex.exe`，複製到沙盒後執行（§2.1） |
| Copilot CLI | 1.0.128 | `16` 留下的 npx 快取裡的 `@github/copilot-win32-x64/copilot.exe`，直接執行。PATH 上的 `copilot` 是 VS Code 的 shim，沒有執行 |
| 腳本 | CPython 3.14（uv 管理） | 只用標準函式庫。junction 用 `_winapi.CreateJunction` 建立 |

## 2. 方法

### 2.1 隔離

| 項目 | 做法 |
|---|---|
| 子程序的環境變數 | 複製目前的環境，移除名稱以 `CLAUDE`、`ANTHROPIC`、`CODEX`、`OPENAI`、`COPILOT`、`GH_`、`GITHUB`、`XDG_`、`OTEL_`、`VSCODE_`、`TERM_PROGRAM` 開頭的變數，以及名稱含 `TOKEN`、`API_KEY`、`SECRET`、`PASSWORD` 的變數。父 session 留下的 `CLAUDE_CODE_*` 也在其中 |
| 家目錄 | `USERPROFILE`、`HOME`、`HOMEDRIVE`、`HOMEPATH` 指向假 home |
| 暫存與 AppData | `TEMP`、`TMP`、`TMPDIR`、`APPDATA`、`LOCALAPPDATA` 指向沙盒裡的資料夾。三個工具都能正常啟動 |
| 自動更新與遙測 | `DISABLE_AUTOUPDATER=1`、`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` |
| 網路 | `HTTPS_PROXY`、`HTTP_PROXY`、`ALL_PROXY` 指向 `127.0.0.1` 上的紀錄用 proxy（Python 標準函式庫）。`CONNECT` 一律回 403，其他請求回 401。用來確認有沒有對外連線 |
| 工作資料夾 | `%LOCALAPPDATA%\Temp\claude\s\<12 位數字>\scratchpad\cfgdir-probe\`，由委派者指定。腳本、紀錄、Codex 與 Copilot 的假 home、子程序的暫存資料夾放在這裡 |
| 專案資料夾（子程序的目前資料夾） | `D:\xa-cfgdir-<id>\`。工作資料夾在真的家目錄底下；Claude Code 會往上層找 `CLAUDE.md` 與 `.claude/`，可能把真的 `~/.claude` 當成上層專案的設定（推論，沒有測）。`D:\` 沒有 `CLAUDE.md`、`AGENTS.md`、`.claude`、`.codex`、`.git`、`.agents`、`.github`（實測） |
| Claude Code 的假 home 與設定資料夾 | 也放在 `D:\xa-cfgdir-<id>\cc\`，原因見下 |
| Codex | 每次執行都設 `CODEX_HOME`。執行檔用沙盒裡的複本，避免它依照自己的位置寫入 `~/.codex/packages`（預防措施） |
| Copilot CLI | `COPILOT_OFFLINE=true`（不做 GitHub 認證）、`COPILOT_AUTO_UPDATE=false`、`GH_CONFIG_DIR=<空資料夾>`、`COPILOT_CACHE_HOME=<沙盒>\copilot-cache` |

Claude Code 的假 home 為什麼不在工作資料夾：第一次隔離檢查（P0）時，假 home 放在工作資料夾裡。skills 有載入，但 `CLAUDE.md` 與 rules 沒有。`--debug-file` 的紀錄（實測）：

> `[CLAUDE.md] not loading <假 home>\.claude\CLAUDE.md: it, or what it links to, is in a session's scratchpad, a folder laid out like one (claude/<project>/<session id>/scratchpad or claude/s/<12 digits>/scratchpad), or a folder named .artifact-work. To load it, move it out of that folder.`

`rules` 資料夾也有同樣的一行。因此 Claude Code 的假 home 與設定資料夾改放在 `D:\`。子程序的暫存資料夾與 AppData 仍在工作資料夾。

### 2.2 隔離是否有效（P0，其他測試之前）

| 工具 | 檢查 | 結果（實測） |
|---|---|---|
| Claude Code | 假 home 放探針 skill、`CLAUDE.md`、rule，不設 `CLAUDE_CONFIG_DIR`，執行 §2.3 的指令 | 只列出假 home 的探針與內建 skill。debug 紀錄寫 `user=<假 home>\.claude\skills`。`.claude.json` 與 `projects\` 寫在假 home。真的 `~/.claude/skills` 裡的 skill 一個都沒有出現 |
| Codex | `CODEX_HOME=<空的假資料夾>`，執行 `codex mcp list --json` | 輸出 `[]`。寫入只出現在假的 `CODEX_HOME` |
| Copilot CLI | 假 home 放 `.copilot/skills`、`.agents/skills`、`.copilot/copilot-instructions.md`，不設 `COPILOT_HOME` | 只列出假 home 的探針與內建 skill。`instruction list` 的 `sourcePath` 是假 home。log 寫在假 home 的 `.copilot\logs\` |

### 2.3 觀察方法（不登入、不呼叫模型）

**Claude Code**（判讀方式見 §4）

```bash
cd <專案資料夾> && <§2.1 的環境> [CLAUDE_CONFIG_DIR=<值>] \
  claude -p "/context" --output-format stream-json --verbose --debug-file <紀錄檔>
```

**Codex**

```bash
cd <專案資料夾> && <§2.1 的環境> CODEX_HOME=<值> codex mcp list --json
cd <專案資料夾> && <§2.1 的環境> CODEX_HOME=<值> codex debug prompt-input "probe"
```

- `mcp list --json` 列出的 server 名稱，代表讀了哪一個 `config.toml`。信任的判斷照 `18` §7.6：專案的 `.codex/config.toml` 定義一個 server，專案被信任時才會列出。
- `debug prompt-input` 輸出給模型看的 prompt（JSON），用來看 `AGENTS.md` 與 skill 清單。它會嘗試連到 `api.openai.com:443`，被本機 proxy 擋下。`mcp list` 不連線。

**Copilot CLI**（`16` §2.2 的清單指令）

```bash
cd <專案資料夾> && <§2.1 的環境> [COPILOT_HOME=<值>] copilot skill list --json
cd <專案資料夾> && <§2.1 的環境> [COPILOT_HOME=<值>] copilot instruction list --json
```

- `skill list` 每一筆有 `name`、`source`（`personal-copilot`、`personal-agents`、`builtin`）與 `path`。
- 1.0.128 的 `instruction list` 有 `sourcePath` 欄位，可以直接看讀了哪個檔。

### 2.4 探針

- skill：`<root>/<名稱>/SKILL.md`。每個位置用不同的名稱，例如 `xa-skill-cfgc-3ab9`。description 寫明這是暫時的測試。
- 指令檔：`CLAUDE.md` 與 `rules/xa-rule-<位置>.md`，內容是唯一的字串，例如 `XA-CFGC-MD-1fd3ecce`。
- MCP（Codex 的 `config.toml`、Claude Code 的 `.claude.json`）：server 的 `command` 是不存在的程式名稱，不會執行任何東西。

### 2.5 真的全域資料夾的檢查

- 對象：`~/.claude`、`~/.claude.json`、`~/.codex`、`~/.copilot`、`~/.gemini`、`~/.agents`。另外加上 `%LOCALAPPDATA%\copilot` 與 `~/.codex/packages/standalone`。
- 每一類測試的前後，各記錄一次最上層的項目名稱與修改時間，不讀內容。另外檢查 `~/.claude/projects/` 底下有沒有以測試資料夾命名的子資料夾（只看名稱）。
- 對照組：45 秒內不執行任何測試，前後各記錄一次。

## 3. P1：Claude Code 與 `CLAUDE_CONFIG_DIR`（實測）

每個案例都把探針放在 `~/.claude/`（假 home）與表中的每個資料夾。`<A>`、`<B>`、`<C>` 是絕對路徑。

| 案例 | 條件 | 列出的個人 skill | 載入的 `CLAUDE.md`、rules | session 紀錄、`.claude.json` 寫在哪 |
|---|---|---|---|---|
| p0b（對照） | 不設 | `~/.claude/skills` 的 | `~/.claude/CLAUDE.md`、`~/.claude/rules/` | `~/.claude/projects/`、`~/.claude.json` |
| p1-shell | shell：`CLAUDE_CONFIG_DIR=<C>` | 只有 `<C>/skills` 的 | 只有 `<C>` 的 | `<C>/projects/`、`<C>/.claude.json` |
| p1-settings | `~/.claude/settings.json` 的 `env` 設 `<C>` | 只有 `<C>/skills` 的 | 只有 `<C>` 的 | `<C>/projects/`；`.claude.json` 在 `~/.claude.json` |
| p1-both-homesettings | shell `<A>`；`~/.claude/settings.json` 設 `<B>` | 只有 `<A>` 的 | 只有 `<A>` 的 | 都在 `<A>` |
| p1-both-cfgsettings | shell `<A>`；`<A>/settings.json` 設 `<B>` | 只有 `<B>` 的 | 只有 `<B>` 的 | `<B>/projects/`；`.claude.json` 在 `<A>` |
| p1-tilde-shell-empty | shell `'~/cfgt'`；`<目前資料夾>\~\cfgt` 不存在 | 沒有 | 沒有 | 建立 `<目前資料夾>\~\cfgt\`，寫入 `.claude.json`、`projects\` 等 |
| p1-tilde-shell-literal | 同上，但預先在 `<目前資料夾>\~\cfgt` 放探針 | `<目前資料夾>\~\cfgt\skills` 的 | `<目前資料夾>\~\cfgt` 的 | `<目前資料夾>\~\cfgt\` |
| p1-tilde-settings | `~/.claude/settings.json` 設 `'~/cfgt'` | `<目前資料夾>\~\cfgt` 的 | `<目前資料夾>\~\cfgt` 的 | `<目前資料夾>\~\cfgt\`；`.claude.json` 在 `~/.claude.json` |
| p1-relative-shell | shell `relcfg` | `<目前資料夾>\relcfg` 的 | `<目前資料夾>\relcfg` 的 | `<目前資料夾>\relcfg\` |

- 三個 `~` 案例都在 `<假 home>\cfgt` 放了探針，都沒有被讀。
- 每個案例的 result 都是 `num_turns` 0、`total_cost_usd` 0，proxy 沒有收到連線。

補充一（p1x）：使用者層 MCP 從哪個 `.claude.json` 讀。`~/.claude.json` 與 `<C>/.claude.json` 各定義一個 server，看 init 事件的 `mcp_servers`。

| 條件 | 讀到的 server |
|---|---|
| shell `<C>` | `<C>/.claude.json` 的 |
| `~/.claude/settings.json` 設 `<C>` | `~/.claude.json` 的 |

補充二（p2b）：`claude auth status` 的 `configDirectory`。p1-shell 是 `<C>`，p1-settings 是 `<C>`，p1-both-cfgsettings 是 `<B>`，p1-tilde-shell-literal 是原樣的 `~/cfgt`。

### 3.1 各問題的答案

| 問題 | 答案（實測） | 依據 |
|---|---|---|
| P1-1 設了之後，個人 skills 從哪裡讀 | 只讀 `$CLAUDE_CONFIG_DIR/skills`，不讀 `~/.claude/skills` | p1-shell：init 的 `skills` 與 `context_usage.skills` 只有 `<C>` 的探針，`source` 是 `userSettings`。debug：`Loading skills from: managed=C:\Program Files\ClaudeCode\.claude\skills, user=<C>\skills, project=[]` |
| P1-2 `CLAUDE.md` 與 `rules/*.md` | 只讀 `<C>/CLAUDE.md` 與 `<C>/rules/`，和文件一致 | p1-shell：`context_usage.memory_files` 只有這兩個檔，`type` 是 `User` |
| P1-3 寫在 `settings.json` 的 `env` | skills、`CLAUDE.md`、rules 和 shell 相同。`.claude.json` 不同：讀寫 `~/.claude.json` | p1-settings、p1x |
| P1-4 shell 與 `settings.json` 都有值 | 見 §0 第 3 點 | p1-both-homesettings、p1-both-cfgsettings、p2b |
| P1-5 值以 `~` 開頭 | 不展開，當成相對於目前資料夾的路徑，不存在就建立。`-p` 模式的 stderr、stream-json 事件、debug 紀錄都沒有警告 | p1-tilde-shell-empty、p1-tilde-shell-literal、p1-tilde-settings |

- **警告的字串。** 在 `claude.exe` 2.1.353 裡搜尋到兩個字串（字串搜尋，不是實測行為）：`CLAUDE_CONFIG_DIR needs a full path · ~ isn't expanded`、`CLAUDE_CONFIG_DIR needs a full path. With ~, each project gets its own config folder`。它們和其他要使用者執行 `/status` 的通知放在一起，推論是互動模式的提示。互動模式沒有測，因為假 home 沒有登入資料，互動模式會先進入登入畫面。
- **`~` 怎麼送到工具。** Git Bash（bash 5.2.26）會展開沒有加引號的值：`X=~/x cmd` 與 `env X=~/x cmd` 收到的都是家目錄底下的路徑。加上引號（`'~/x'`）或寫在 `settings.json` 時，工具才會收到字面上的 `~`（實測）。
- 設了變數之後，Claude Code 不讀 `~/.claude/settings.json`。p1-both-homesettings 寫在那裡的 `<B>` 完全沒有作用。
- 從 `settings.json` 切換到 `<B>` 之後，debug 紀錄顯示 Claude Code 改為監看 `<B>\settings.json`。`<B>/settings.json` 再設別的值時會不會繼續切換，沒有測。
- 設定資料夾不存在時，Claude Code 直接建立它（p1-tilde-shell-empty）。

## 4. P2：不登入、不呼叫模型的觀察方法（實測）

| 指令 | 沒有登入時的結果 | 有沒有送出模型請求 | skills | `CLAUDE.md`、rules | 設定資料夾 |
|---|---|---|---|---|---|
| `claude -p "/context"` | 結束代碼 0，約 1 秒 | 沒有。本機指令，proxy 收到 0 次連線 | `### Skills` 表，`Source` 欄是 `User` 或 `Built-in` | `### Memory Files` 表，列出路徑 | 從路徑判斷 |
| 同上，加 `--output-format stream-json --verbose` | 同上。輸出 init、assistant、result 三個事件 | 沒有。result 的 `num_turns` 0、`total_cost_usd` 0、`duration_api_ms` 0 | init 的 `skills`；assistant 事件的 `context_usage.skills[]`，有 `name` 與 `source` | `context_usage.memory_files[]`，有 `path` 與 `type` | init 的 `memory_paths.auto` |
| `claude -p "<任意文字>" --output-format stream-json --verbose` | 先輸出 init 事件，再輸出合成的回答 `Not logged in · Please run /login`（`error` 是 `authentication_failed`，`api_error` 是 `no_credential`），結束代碼 1 | 沒有送出。proxy 0 次，`duration_api_ms` 0。**有登入資料的機器會真的呼叫模型，不要用這個方法** | init 的 `skills`、`slash_commands` | 看不到 | init 的 `memory_paths.auto` |
| 在上面的指令加 `--debug-file <檔>` | 寫出 debug 紀錄 | 同上 | `Loading skills from: managed=…, user=<資料夾>, project=[…]`，以及 `Loaded N unique skills (… user: N …)` | 只記錄沒有載入的檔與原因（`[CLAUDE.md] not loading …`），成功載入的不記錄 | `Watching for changes in setting files <資料夾>\settings.json` |
| `claude auth status` | 印出 JSON（`loggedIn` 是 `false`），結束代碼 1 | 沒有。proxy 0 次 | 看不到 | 看不到 | `configDirectory`、`projectsDirectory`，也反映 `settings.json` 的 `env` |
| `claude --help`，以及 `mcp`、`plugin`、`doctor`、`auth`、`agents` 子指令的 `--help` | — | — | 沒有列出 skills 的指令 | 沒有列出 memory 的指令 | — |

- 這些指令的副作用（實測）：在生效的設定資料夾寫入 `.claude.json`（設定來自 `settings.json` 時寫在 `~/.claude.json`）、`backups/`、`plugins/store/`、`projects/<目前資料夾>/<session>.jsonl`、`sessions/`；在 `TEMP` 建立 `claude\fswatch-probe-*`。加 `--no-session-persistence` 時不寫 session 紀錄。
- 最後用同樣的假 home，不設 proxy 再執行一次 stream-json 的 `/context`，結果相同。

### 4.1 在 Linux 重複使用

把上面的方法改寫成 Linux 的指令。**Linux 沒有實測。**

```bash
BASE=$(mktemp -d /tmp/xa-cfgdir-XXXXXX)
mkdir -p "$BASE/home/.claude" "$BASE/cfg" "$BASE/proj" "$BASE/tmp"
# 探針：$BASE/home/.claude/ 與 $BASE/cfg/ 各放 skills/<不同名稱>/SKILL.md、CLAUDE.md、rules/<名稱>.md
cd "$BASE/proj" && env -i PATH="$PATH" HOME="$BASE/home" TMPDIR="$BASE/tmp" \
  DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  CLAUDE_CONFIG_DIR="$BASE/cfg" \
  claude -p "/context" --output-format stream-json --verbose --debug-file "$BASE/debug.txt" > "$BASE/out.jsonl"
```

判讀：

```bash
jq -c 'select(.type=="system" and .subtype=="init") | {skills, memory_paths, apiKeySource}' "$BASE/out.jsonl"
jq -c 'select(.context_usage) | .context_usage | {skills: [.skills[] | select(.source != "built-in")], memory_files}' "$BASE/out.jsonl"
jq -c 'select(.type=="result") | {num_turns, total_cost_usd, duration_api_ms, is_error}' "$BASE/out.jsonl"
grep 'Loading skills from' "$BASE/debug.txt"
cd "$BASE/proj" && env -i PATH="$PATH" HOME="$BASE/home" CLAUDE_CONFIG_DIR="$BASE/cfg" claude auth status
```

- `context_usage.skills[]` 的 `source` 是 `userSettings` 的，是個人 skill。`memory_files[]` 的 `type` 是 `User` 的，是使用者層指令檔。
- 沒有呼叫模型的證據：result 的 `num_turns`、`total_cost_usd`、`duration_api_ms` 都是 0；init 的 `apiKeySource` 是 `none`。
- 注意事項：
  - `env -i` 用來清掉父 session 留下的 `CLAUDE*`、`ANTHROPIC*` 等變數。
  - 假 home 與設定資料夾不能放在 `claude/s/<12 位數字>/scratchpad` 或 `claude/<project>/<session id>/scratchpad` 形狀的路徑底下，也不能放在名為 `.artifact-work` 的資料夾裡。否則 `CLAUDE.md` 與 rules 不會載入，只有 debug 紀錄寫出原因。父 session 的 `TMPDIR` 可能就是這種路徑，所以用 `/tmp/...` 的絕對路徑。
  - 專案資料夾放在真的家目錄之外。
  - 有登入資料的機器上，`/context` 也不呼叫模型（`18` §7.4、`19`：`num_turns` 0，費用 0）。

## 5. P3：Codex CLI 0.178.0 與 `CODEX_HOME`（實測）

| # | 條件 | 指令 | 結果 |
|---|---|---|---|
| 0 | `CODEX_HOME=<空的假資料夾>` | `codex --version` | 結束代碼 0。建立 `CODEX_HOME\tmp\arg0-windows\codex-arg0<亂數>\`，內有 `.lock`、`apply_patch.bat`、`applypatch.bat`，程序結束後仍留著 |
| 0b | 同上 | `codex mcp list --json` | 輸出 `[]`。只留下空的 `tmp\arg0-windows\` |
| 1 | `CODEX_HOME=<不存在的資料夾>` | `codex mcp list --json` | 結束代碼 1，stderr 見下。沒有建立資料夾 |
| 1b | 同上 | `codex --version` | 結束代碼 0，只印出 stderr 的第 1 行警告 |
| 2a | `CODEX_HOME='~/x'`，`<目前資料夾>\~\x` 不存在 | `codex mcp list --json` | 結束代碼 1：`CODEX_HOME points to "~/x", but that path does not exist` |
| 2b | `CODEX_HOME='~/x'`；`<目前資料夾>\~\x\config.toml` 定義 `xa_tilde_literal_cwd`，`<假 home>\x\config.toml` 定義另一個 server | `codex mcp list --json` | 只列出 `xa_tilde_literal_cwd`。`~` 沒有展開，以目前資料夾為準 |
| 2c | `CODEX_HOME=relhome`（相對路徑） | `codex mcp list --json` | 讀 `<目前資料夾>\relhome\config.toml` |
| 3 | `CODEX_HOME=''` | — | 沒有測，原因見 §5.2 |

第 1 項的 stderr（路徑以 `<值>` 代替）：

```
WARNING: proceeding, even though we could not create PATH aliases: CODEX_HOME points to "<值>", but that path does not exist
Error: failed to resolve CODEX_HOME

Caused by:
    CODEX_HOME points to "<值>", but that path does not exist
```

### 5.1 信任表的鍵與 junction（P3-4）

- 專案：`D:\xa-cfgdir-<id>\cx\<案例>\proj-real\.codex\config.toml` 定義 server `xa_proj_probe`。`proj-link` 是指向 `proj-real` 的 junction。專案裡沒有 `.git`。
- 假 `CODEX_HOME\config.toml` 只有一個 `[projects.'<路徑>']` 表格，內容是 `trust_level = "trusted"`。路徑用大寫磁碟代號與反斜線（`18` §7.6）。
- 用 `codex mcp list --json` 看有沒有列出 `xa_proj_probe`。

| 鍵 | 從哪裡啟動 | 被信任 |
|---|---|---|
| 沒有（對照） | 真實路徑 | 否 |
| 沒有（對照） | junction 路徑 | 否 |
| 真實路徑 | 真實路徑 | 是 |
| 真實路徑 | junction 路徑 | **是** |
| junction 路徑 | 真實路徑 | **否** |
| junction 路徑 | junction 路徑 | 是 |

結果和原始碼的說法一致：Codex 先用正規化後的路徑查（junction 解開成真實路徑），查不到再用原本的拼法查。所以鍵用真實路徑時，兩種啟動方式都有效。

### 5.2 Codex 在 Windows 用哪個家目錄，以及為什麼沒有測 `CODEX_HOME=''`

- 案例 p3-h：
  - `CODEX_HOME=<假資料夾>`，裡面放 `AGENTS.md`（探針字串）與 `skills/<探針>`。
  - 假 `USERPROFILE` 放 `.agents/skills/<另一個探針>`。
  - 執行 `codex debug prompt-input "probe"`。
- 結果（實測）：
  - `$CODEX_HOME/AGENTS.md` 的探針字串出現在 prompt 裡。
  - `$CODEX_HOME/skills` 的探針出現在 skill 清單裡。已棄用的位置仍然會讀。
  - 假 `USERPROFILE` 底下 `.agents/skills` 的探針沒有出現。prompt 列出的 skill root 是 `r0` = `<CODEX_HOME>/skills`，`r1` = 真的 `~/.agents/skills`。
- 結論：Codex 在 Windows 不看 `USERPROFILE`，和 `20` §3.1 的原始碼結論一致（`dirs::home_dir()` 用 Known Folder）。
- 因此 `CODEX_HOME=''` 時，如果 Codex 把空字串當成沒有設定，就會用真的 `~/.codex`。案例 0 顯示 Codex 每次啟動都會寫入 `CODEX_HOME\tmp\arg0-windows\`。改變家目錄的環境變數也無法避免寫入真的 `~/.codex`，所以沒有測。
- Linux 可以測，因為 `dirs` 在 Linux 讀 `HOME`（`20` §3.1）。在 `<假 home>/.codex/config.toml` 定義一個 server，再執行 `cd <專案資料夾> && HOME=<假 home> CODEX_HOME='' codex mcp list --json`，看有沒有列出它。

## 6. P4：Copilot CLI 1.0.128（實測）

| 案例 | 條件 | `skill list --json` | `instruction list --json` | log 寫在哪 |
|---|---|---|---|---|
| p4-0（對照） | `HOME` 與 `USERPROFILE` 都是假 home | 假 home 的 `.copilot/skills`（`personal-copilot`）與 `.agents/skills`（`personal-agents`） | `home-copilot`，`sourcePath` 是假 home 的 `.copilot\copilot-instructions.md` | 假 home 的 `.copilot\logs\` |
| p4-1 | `HOME`=A，`USERPROFILE`=B；兩邊都有 skill；指令檔只放在 A | 只有 B 的兩個 | `[]`，A 的指令檔沒有被讀 | B 的 `.copilot\logs\` |
| p4-1c | 同上，但指令檔只放在 B | 只有 B 的兩個 | `home-copilot`，`sourcePath` 在 B | B |
| p4-2 | `COPILOT_HOME='~/x'`；`<假 home>\x\skills`、`<目前資料夾>\~\x\skills`、`<假 home>\.copilot\skills` 各放一個 | 只有 `<目前資料夾>\~\x\skills` 的，`path` 顯示成 `~\x\skills\…` | `[]` | `<目前資料夾>\~\x\logs\` |
| p4-2b | `COPILOT_HOME='~/x'`；`<目前資料夾>\~\x` 不存在 | 只有內建 skill | `[]` | 建立 `<目前資料夾>\~\x\logs\` |
| p4-3 | `COPILOT_HOME=<不存在的資料夾>` | 只有內建 skill。結束代碼 0，沒有任何訊息 | `[]` | 建立該資料夾與 `logs\` |
| p4-4 | `COPILOT_HOME=<資料夾>`，裡面有 `skills`；假 home 另有 `.agents/skills` 與 `.copilot/skills` | 只有 `$COPILOT_HOME/skills` 的 | `[]` | `$COPILOT_HOME\logs\` |

| 問題 | 答案（實測） |
|---|---|
| P4-1 `HOME` 與 `USERPROFILE` 不同 | 讀 `USERPROFILE` 底下的 `.copilot`（skills、指令檔、log）與 `.agents/skills`，不用 `HOME` |
| P4-2 `COPILOT_HOME='~/x'` | 不展開，當成相對於目前資料夾的路徑，不存在就建立 |
| P4-3 指向不存在的資料夾 | 不報錯（結束代碼 0），直接建立資料夾 |
| P4-4 設了之後是否讀 `~/.agents/skills` | 不讀。`~/.copilot/skills` 也不讀，和文件一致 |

- 全部在 `COPILOT_OFFLINE=true` 下執行。沒有離線時的路徑處理是否相同，沒有測。
- 每次執行約 0.3 到 0.5 秒；第一次要解壓快取，7.9 秒。proxy 沒有收到連線。

## 7. 對 `xa` 的意義

以下是從上面的結果推論，`xa` 沒有修改。

1. Claude Code 的 skills 會跟著 `CLAUDE_CONFIG_DIR` 搬。`xa sync` 寫的 rules，與 `xa skills share`、`link` 建的連結，都要寫到生效的設定資料夾，否則 Claude Code 讀不到。
2. 生效的設定資料夾：先取 shell 的值（沒有就是 `~/.claude`）。這個資料夾裡的 `settings.json` 如果有 `env.CLAUDE_CONFIG_DIR`，改用它。`claude auth status` 的 `configDirectory` 可以用來驗證。
3. 以 `~` 開頭的值，三個工具都當成相對於目前資料夾的路徑，每個專案各一份。Claude Code 與 Codex 的一般相對路徑也一樣；Copilot CLI 的一般相對路徑沒有測。`xa` 不應該展開 `~`，也不應該寫入，應該警告。
4. Codex 在 `CODEX_HOME` 指向不存在的資料夾時啟動失敗。`xa` 如果先建立資料夾，會掩蓋這個錯誤（`20` §6.2）。信任表的鍵要用真實路徑（`20` §6.4 第 8 點）。
5. Copilot CLI 在 Windows 的家目錄是 `USERPROFILE`，和 `xa` 用的 `Path.home()` 一致。`COPILOT_HOME` 指向不存在的資料夾時，Copilot CLI 會自己建立。
6. Codex 不看 `USERPROFILE`。在 Windows 用假 `USERPROFILE` 測試 `xa` 與 Codex 時，Codex 仍會讀真的 `~/.agents/skills`。

## 8. 在這台機器留下的變化

| 位置 | 變化 | 原因 |
|---|---|---|
| `~/.claude.json`、`~/.claude/backups/` | 修改時間改變。`backups/` 每 1 到 2 分鐘新增一個 `.claude.json.backup.*`，測試開始前（20:20 起）與 Claude Code 測試結束後（20:34、20:36、20:38）都是如此 | 同時執行的 Claude Code session，包括委派這個任務的 session。受測的子程序都把 `.claude.json` 寫在假 home 或假設定資料夾（每次執行前後的檔案清單）。`~/.claude/projects/` 沒有以測試資料夾命名的子資料夾 |
| `~/.codex/logs_2.sqlite-wal`、`~/.codex/models_cache.json` | 修改時間改變 | 測試以外的 Codex 程序。對照組 45 秒內沒有執行任何測試，這兩個檔也改變了。這台機器有 VS Code 擴充功能與 app-server daemon 的 Codex 在背景執行 |
| `~/.codex` 的多個 `*.sqlite-shm`、`*.sqlite-wal`（新增），以及 `logs_2.sqlite`、`turn_metadata_1.sqlite`、`skills`、`thread-writer-locks`、`cap_sid` | 20:38:44 起新增或修改 | 另一個專案的 agent session 在 20:38:43 啟動了 Codex app-server（程序清單）。當時本測試只在執行 Copilot CLI |
| `~/.codex/tmp/arg0-windows/` | 本測試建立了一個暫存資料夾（20:33:33，內有 `.lock`、`apply_patch.bat`、`applypatch.bat`）。20:40 已經不存在，是 Codex 自己移除的 | **我的疏失。** 我沒有設 `CODEX_HOME` 就執行了沙盒裡的 `codex.exe --version` 與 `codex.exe debug prompt-input --help`。Codex 每次啟動都會寫入這個位置，連 `--version` 也是（§5 案例 0）。測試開始前探索時，我也用 PATH 上的 `codex` 執行了 `--version`、`--help` 等 5 次，推論也建立過同樣的資料夾。這些資料夾現在都不存在。我沒有自己刪除，以免再改動 `~/.codex` |
| `~/.codex/packages/standalone/` | 沒有差異。複製 `codex.exe` 時讀取了一次 | — |
| `~/.agents/skills/` | 沒有修改。Codex 的 `debug prompt-input` 讀了 3 次（唯讀）。紀錄裡的 skill 名稱已經遮蔽 | Codex 在 Windows 用系統的設定檔資料夾（§5.2） |
| `~/.copilot`、`~/.gemini`、`~/.agents`、`%LOCALAPPDATA%\copilot` | 沒有差異 | — |
| `D:\xa-cfgdir-<id>\` | 測試期間建立，已刪除。先用 `os.rmdir` 移除 6 個 junction | 專案資料夾與 Claude Code 的假 home |
| 工作資料夾的 `sandbox\` | 已刪除：假 home、探針、Codex 執行檔的複本（約 383 MB）、Copilot CLI 的解壓快取（約 307 MB） | — |
| 工作資料夾 | 保留 `scripts\`、`logs\` 與 `state.json` | 腳本與紀錄 |
| 背景程序 | 沒有殘留的子程序（程序清單） | — |
| 網路 | 只有 Codex `debug prompt-input` 的 3 次 `CONNECT api.openai.com:443`，都被本機 proxy 擋下。其他 49 次執行沒有任何連線 | — |

- 執行次數：Claude Code 22 次、Codex 16 次、Copilot CLI 14 次。
- 開始測試前，我曾用真實的環境執行 `claude --version`、`claude --help` 與幾個子指令的 `--help`。這些指令是否改寫 `~/.claude.json`，無法和同時執行的 session 區分。

## 9. 沒有測的項目

- Claude Code 互動模式的 `~` 警告。原因見 §3.1。
- `<B>/settings.json` 再設 `env.CLAUDE_CONFIG_DIR` 時，會不會繼續切換。
- managed settings 裡的 `CLAUDE_CONFIG_DIR`；專案與 local 設定裡的 `CLAUDE_CONFIG_DIR`（文件說會被忽略）。
- Claude Code 從專案的子資料夾啟動時，相對路徑以哪個資料夾為準。本次的目前資料夾都是專案根目錄。
- `CODEX_HOME=''`（§5.2）。
- Codex 的信任：有 `.git` 的專案、從子資料夾啟動、symlink（本次只測 junction）。
- Copilot CLI：沒有離線時的行為；`--config-dir`；登入相關功能在 `HOME` 與 `USERPROFILE` 不同時的行為。
- Linux 與 macOS 全部沒有測。`XDG_CONFIG_HOME`（`20` §7 第 2 項）只能在 Linux 測。
- `agy`：沒有搬動位置的變數（`20` §4.2），不在本次範圍。

## 10. 來源

- 本機（實測，Windows 11）：§2 到 §6 的指令輸出。原始輸出與腳本放在本次 session 的暫存資料夾，沒有放進 repo。
- `claude.exe` 2.1.353 的字串搜尋：`~` 警告的文字（§3.1）。
- `20`：§2.2（`CLAUDE_CONFIG_DIR`、changelog 2.1.347 與 2.1.352）、§3.1 與 §3.2（`CODEX_HOME`、`dirs::home_dir`）、§5.1 與 §5.2（`COPILOT_HOME`）、§7（待測項目）。
- `16` §2.2：Copilot CLI 的清單指令與 npx 快取。
- `18` §7.4、§7.6：`/context` 不呼叫模型；Codex 信任表的寫法與 `codex mcp list` 的判斷方式。
- `19`：`/context` 列出使用者層 skill。
