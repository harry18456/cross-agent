# 20 三個作業系統的使用者層路徑

- 日期：2026-12-19
- 執行者：研究 subagent（由主 agent 委派）
- 目的：查證 4 個工具在 Windows、Linux、macOS 的使用者層（全域）路徑。範圍是指令檔、skills、MCP 設定的位置，家目錄怎麼決定，哪些環境變數會搬動位置，以及 symlink、WSL、管理員層、檔名大小寫。最後和 `xa` 的程式逐項比對。
- 方法：只用一手來源，包括官方文件、官方 repo 的原始碼與 changelog、工具的 `--help`。本機只在 Windows 11 執行不呼叫模型的指令。**Linux 與 macOS 都沒有實測。** 本檔對這兩個系統的描述，全部來自文件或原始碼。
- 範圍：既有研究已有來源的事實不重查，包括 `01` 到 `04`、`16`、`19` 與 `docs/README.md` 的相容性矩陣。本檔只補跨系統的差異與缺口。
- 抽查：主 agent 在同一天對照來源核對了 11 項，都相符。項目：Claude Code changelog 的 2.1.347、2.1.352、2.1.251、1.0.28；env-vars、memory、skills、claude-directory 四頁文件對 `CLAUDE_CONFIG_DIR` 的說明；Codex 原始碼的 `home-dir/src/lib.rs`、trust 鍵的查詢順序、`discovery.rs` 的 `SKILL.md` 比對。

| 工具 | 本機版本（實測，Windows 11） | 讀的文件與原始碼 |
|---|---|---|
| Claude Code | 2.1.353 | code.claude.com 文件；`CHANGELOG.md` 讀到 2.1.353 |
| Codex CLI | codex-cli 0.178.0 | learn.chatgpt.com 文件；`openai/codex` main 分支的 commit `8aedba0`，可能比 0.178.0 新 |
| `agy` | 1.6.1 | antigravity.google 文件；`agy changelog` 的本機輸出 |
| Copilot CLI | 沒有執行。PATH 上的 `copilot` 是 VS Code 的 shim | docs.github.com 文件；`changelog.md` 讀到 1.0.129（2026-12-18） |

## 0. 重點

1. **三個系統的使用者層路徑相同。** 四個工具都用「家目錄加上同一組相對路徑」：`~/.claude`、`~/.codex`、`~/.gemini`、`~/.copilot`、`~/.agents`。沒有工具在 macOS 改用 `~/Library/...`，也沒有工具在 Linux 改用 `~/.config/...`。只有一個疑點：Claude Code 1.0.28 的 changelog 寫了「Added XDG_CONFIG_HOME support to configuration directory」，現行文件沒有描述這個行為（§2.2）。
2. **Windows 的 `~` 是 `%USERPROFILE%`。** Claude Code 與 `agy` 的文件明寫。Codex 用 Windows 的 Known Folder API，不讀環境變數。Copilot CLI 的文件只寫 `$HOME/.copilot`。Linux、macOS 用 `HOME`：Codex 有原始碼依據，Copilot CLI 有文件依據，Claude Code 文件把 `HOME` 列為決定存放位置的變數，`agy` 文件沒有記載。`xa` 用 Python 的 `Path.home()`，Windows 讀 `USERPROFILE`，Linux、macOS 讀 `HOME`，和工具一致。
3. **會搬動位置的變數，各工具搬的範圍不同。**
   - Claude Code 的 `CLAUDE_CONFIG_DIR`：搬動 settings、`CLAUDE.md`、`rules/`、`.claude.json`（含使用者 MCP）。2.1.347 起，設了它之後 `~/.claude` 的指令檔不再載入。skills 會不會一起搬，文件沒有記載。
   - Codex 的 `CODEX_HOME`：搬動 `AGENTS.md`、`config.toml`（含 MCP）、`$CODEX_HOME/skills`。`~/.agents/skills` 不搬（原始碼）。
   - Copilot CLI 的 `COPILOT_HOME`：搬動整個 `~/.copilot`，而且不再讀 `~/.agents/skills`。
   - `agy`：沒有這類變數或選項。
4. **`xa` 最需要改的是 `CLAUDE_CONFIG_DIR`。** `xa sync` 固定寫 `~/.claude/rules/xa-shared.md`，`xa skills share` 固定在 `~/.claude/skills` 建連結。設了這個變數的使用者，Claude Code 2.1.347 以後不會載入 `xa-shared.md`。`xa doctor` 只警告「沒有驗證」。這個變數也可以寫在 `~/.claude/settings.json` 的 `env` 裡，這時 `xa` 完全看不到。
5. **symlink：Claude Code、Codex、Copilot CLI 都有來源說會跟隨 skill 資料夾的 symlink。**
   - `agy` 1.6.1 修正了 `~/.gemini/config/skills` 等 3 個位置的 symlink 被擋的問題。`~/.agents/skills` 的單一 skill 連結沒有記載；Windows 專案層實測時不列出。
   - Codex 原始碼不把「本身是 symlink 的 `SKILL.md`」當成檔案（推論：那個 skill 不會出現）。
   - 三個系統之間的差別，4 個工具的文件都沒有寫。
6. **WSL 內的工具讀 Linux 的家目錄。** 只有 Codex 文件明寫，其他 3 個工具只寫「在 WSL 內安裝並執行」。`xa` 在 Windows 寫的檔案，WSL 內的工具看不到；反過來也一樣。
7. **檔名大小寫：Codex 原始碼完全比對 `SKILL.md`、`AGENTS.md`、`AGENTS.override.md`，Copilot CLI 文件要求 `SKILL.md`。** Claude Code 與 `agy` 的文件沒有寫。
8. **`xa` 在 Linux、macOS 的風險（程式碼推論，沒有實測）。** 最明確的一項：home 路徑經過 symlink 時（例如 macOS 的 `--home /tmp/...`），`xa sync` 會拒絕寫入「本身是 symlink 的目標檔」。其他幾項是 macOS 不分大小寫造成的路徑比較問題（§6.3）。

## 1. 總表

| 項目 | Claude Code | Codex CLI | `agy` | Copilot CLI |
|---|---|---|---|---|
| 使用者指令檔 | `~/.claude/CLAUDE.md`、`~/.claude/rules/*.md` | `~/.codex/AGENTS.override.md`；它不存在或沒有內容時讀 `~/.codex/AGENTS.md` | `~/.gemini/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.gemini/config/AGENTS.md`、`~/.gemini/config/GEMINI.md`、`~/.gemini/config/rules/*.md` | `~/.copilot/copilot-instructions.md`、`~/.copilot/instructions/**/*.instructions.md` |
| 使用者 skills | `~/.claude/skills/` | `~/.agents/skills/`、`~/.codex/skills/`（已棄用） | `~/.gemini/config/skills/`、`~/.agents/skills/`；CLI 另外讀 `~/.gemini/antigravity-cli/skills/`、`~/.gemini/skills/` | `~/.copilot/skills/`、`~/.agents/skills/` |
| 使用者 MCP | `~/.claude.json` | `~/.codex/config.toml` | `~/.gemini/config/mcp_config.json` | `~/.copilot/mcp-config.json` |
| 三個系統相同 | 是 | 是 | 是 | 是（快取除外） |
| Windows 的 `~` | `%USERPROFILE%`（文件） | Known Folder `FOLDERID_Profile`（原始碼與 `dirs` 文件） | `%USERPROFILE%`（文件） | 文件沒有記載 |
| Linux、macOS 的 `~` | 文件沒有明寫；`HOME` 被列為決定存放位置的變數 | `$HOME`，沒有時查 passwd（原始碼與 `dirs` 文件） | 文件沒有記載 | `$HOME`（文件） |
| 搬動位置的變數 | `CLAUDE_CONFIG_DIR` | `CODEX_HOME` | 無 | `COPILOT_HOME`；`--config-dir`（已棄用） |
| 搬動後的範圍 | 指令檔、MCP 搬；skills 文件沒有記載 | 指令檔、MCP、`$CODEX_HOME/skills` 搬；`~/.agents/skills` 不搬 | — | 全部搬；不再讀 `~/.agents/skills` |
| 變數值以 `~` 開頭 | 不展開（2.1.352 起警告） | 不展開（原始碼） | — | 文件沒有記載 |
| 單一 skill 資料夾是 symlink | 跟隨（文件） | 跟隨（文件、原始碼） | 部分位置跟隨（changelog）；`~/.agents/skills` 沒有記載 | 跟隨（changelog） |
| `SKILL.md` 的大小寫 | 文件沒有記載 | 完全比對（原始碼） | 文件沒有記載 | 必須是 `SKILL.md`（文件） |
| WSL 內讀哪個家目錄 | 文件沒有明寫 | Linux 的家目錄（文件） | 文件沒有記載 | 文件沒有記載 |

各位置之間的優先順序與 Windows 實測結果，見 `docs/README.md` 的相容性矩陣，本表不重複。

## 2. Claude Code

### 2.1 路徑與家目錄

| 項目 | Windows | Linux | macOS | 依據 |
|---|---|---|---|---|
| 使用者指令檔 | `%USERPROFILE%\.claude\CLAUDE.md` | `~/.claude/CLAUDE.md` | `~/.claude/CLAUDE.md` | [memory][cc-memory] |
| 使用者 rules | `%USERPROFILE%\.claude\rules\` | `~/.claude/rules/` | `~/.claude/rules/` | [memory][cc-memory] |
| 使用者 skills | `%USERPROFILE%\.claude\skills\<name>\SKILL.md` | `~/.claude/skills/<name>/SKILL.md` | 同 Linux | [skills][cc-skills] |
| 使用者 MCP | `%USERPROFILE%\.claude.json` | `~/.claude.json` | `~/.claude.json` | [mcp][cc-mcp]、[claude-directory][cc-dir] |

- 文件只對 Windows 另外說明：「On Windows, `~/.claude` means `%USERPROFILE%\.claude`」（[settings][cc-settings]、[claude-directory][cc-dir]）。其他系統沒有不同的路徑。
- `.claude.json` 在家目錄，不在 `~/.claude` 裡面。
- Linux、macOS 用哪個變數決定家目錄，文件沒有明寫。[settings-reference][cc-setref] 把 `HOME`、`TMPDIR` 與 `XDG_*` 列為「決定 Claude Code 存放或寫入自身檔案位置」的變數，專案與 local 設定不能改它們。

### 2.2 會搬動位置的變數

| 變數 | 搬動的內容 | 依據 |
|---|---|---|
| `CLAUDE_CONFIG_DIR` | settings、session 紀錄、plugins、`.claude.json`。使用者 `CLAUDE.md` 改讀 `$CLAUDE_CONFIG_DIR/CLAUDE.md`，rules 改讀 `$CLAUDE_CONFIG_DIR/rules/` | [env-vars][cc-env]、[claude-directory][cc-dir]、[memory][cc-memory] |
| `XDG_CONFIG_HOME` | 1.0.28 的 changelog：「Added XDG_CONFIG_HOME support to configuration directory」。現行文件沒有描述 | [CHANGELOG][cc-cl] |

`CLAUDE_CONFIG_DIR` 的細節：

- **2.1.347（breaking）：設了之後，`~/.claude` 的指令檔不再載入。** 官方的保留方法有兩步：在 `$CLAUDE_CONFIG_DIR/CLAUDE.md` 加上 `@~/.claude/CLAUDE.md`，再把 `$CLAUDE_CONFIG_DIR/rules` 做成指向 `~/.claude/rules` 的 symlink（[CHANGELOG][cc-cl]、[memory][cc-memory]）。2.1.349 起，VS Code 擴充功能會顯示一次性的提示。
- 值不展開 `~`。2.1.352 起，值以 `~` 開頭時，啟動時會警告：每個專案會各有一個設定資料夾（[CHANGELOG][cc-cl]）。寫在設定檔 `env` 時要用絕對路徑（[env-vars][cc-env]）。
- 可以設在 shell、使用者設定（`~/.claude/settings.json` 的 `env`）或 managed settings。專案與 local 設定裡的值會被忽略，2.1.251 起生效（[env-vars][cc-env]、[settings-reference][cc-setref]）。changelog 2.1.268、2.1.269、2.1.353 都有「寫在設定檔裡」的相關修正。
- `child-logs/` 仍然留在 `~/.claude`（[claude-directory][cc-dir]）。
- **skills 沒有記載。** [skills][cc-skills] 的位置表只列 `~/.claude/skills/`。[env-vars][cc-env] 寫「All settings, session history, and plugins are stored under this path」，沒有提到 skills。changelog 顯示，使用者範圍的 workflows（2.1.208）與自訂 style（2.1.268）存放在 `CLAUDE_CONFIG_DIR`。skills 是否改讀 `$CLAUDE_CONFIG_DIR/skills`，需要實測（§7）。

`XDG_CONFIG_HOME`：1.0.28 的 changelog 與現行文件不一致。現行文件把 `XDG_*` 列為「決定存放位置」的變數（[settings-reference][cc-setref]），卻沒有說哪個路徑會用到它。需要在 Linux 實測（§7）。

### 2.3 symlink

| 情況 | 行為 | 依據 |
|---|---|---|
| 單一 skill 資料夾是 symlink | 讀得到：「a `<skill-name>` entry in the enterprise, personal, or project location can be a symlink to a directory elsewhere on disk」。多個位置指向同一個目標時只載入一次 | [skills][cc-skills] |
| 整個 `~/.claude/skills` 或 `~/.claude` 是 symlink | 文件沒有直接說明。changelog 有相關修正：2.0.62「`~/.claude` is symlinked to a project directory」時 slash command 重複；2.1.181「a relative symlink under a symlinked `~/.claude`」 | [CHANGELOG][cc-cl] |
| rules 資料夾是 symlink | 文件建議：設了 `CLAUDE_CONFIG_DIR` 時，把 `$CLAUDE_CONFIG_DIR/rules` 做成指向 `~/.claude/rules` 的 symlink | [memory][cc-memory] |
| 指令檔是 symlink | 專案層文件示範 `ln -s AGENTS.md CLAUDE.md`。指向網路路徑（`\\server\share`、`/net`、`/Network`）的 symlink 不跟隨；`\\wsl$` 不算網路路徑 | [memory][cc-memory] |
| Linux 的 sandbox | 2.1.178 修正「Linux sandbox failing to start when `.claude/skills` or `.claude/hooks` is a symlink」 | [CHANGELOG][cc-cl] |

- 文件沒有分系統描述 symlink 的行為。
- Windows 上建立 symlink 需要管理員權限或 Developer Mode，文件建議 Windows 使用者改用 `@` 引用（[memory][cc-memory]）。文件沒有提到 junction；Windows 實測會跟隨（`docs/README.md`、`19`）。

### 2.4 WSL、管理員層、大小寫

- **WSL：** 在 WSL 內用 Linux 的安裝程式安裝，並在 WSL 的終端機執行 `claude`（[setup][cc-setup]）。Desktop 的 WSL session，Claude Code 的程序在發行版內執行（[desktop-wsl][cc-desktop-wsl]）。WSL 內讀的是 WSL 的 `~/.claude`，這是推論，文件沒有明寫。managed settings 有 `wslInheritsWindowsSettings`，讓 WSL 讀 Windows 的 policy，只限 managed 層（[settings-reference][cc-setref]）。
- **管理員層（`xa` 不處理）：**

| 系統 | 位置 | 依據 |
|---|---|---|
| macOS | `/Library/Application Support/ClaudeCode/`，內含 `CLAUDE.md`、`managed-settings.json`、`managed-settings.d/`、`managed-mcp.json`；另有 MDM 設定描述檔 | [managed-settings][cc-managed]、[memory][cc-memory] |
| Linux、WSL | `/etc/claude-code/`，內容同上 | 同上 |
| Windows | `C:\Program Files\ClaudeCode\`，內容同上；登錄 `HKLM\SOFTWARE\Policies\ClaudeCode`、`HKCU\SOFTWARE\Policies\ClaudeCode` | 同上 |
| 企業 skills | managed settings 資料夾內的 `.claude/skills/<name>/SKILL.md` | [skills][cc-skills] |

- **大小寫：** `CLAUDE.md`、`SKILL.md` 是否區分大小寫，文件沒有記載。

## 3. Codex CLI

### 3.1 路徑與家目錄

| 項目 | Windows | Linux | macOS | 依據 |
|---|---|---|---|---|
| 使用者指令檔 | `%USERPROFILE%\.codex\AGENTS.override.md`，否則 `AGENTS.md` | `~/.codex/AGENTS.override.md`，否則 `AGENTS.md` | 同 Linux | [agents-md][cx-agents]、[windows-app][cx-winapp] |
| 使用者 skills | `%USERPROFILE%\.agents\skills\`；`%USERPROFILE%\.codex\skills\`（已棄用） | `~/.agents/skills/`；`~/.codex/skills/`（已棄用） | 同 Linux | [build-skills][cx-skills]、[host_roots.rs][cx-roots-src] |
| 使用者 MCP | `%USERPROFILE%\.codex\config.toml` 的 `[mcp_servers]` | `~/.codex/config.toml` | 同 Linux | [config-reference][cx-ref] |

- **家目錄：** Codex 用 `dirs::home_dir()`（[home-dir/src/lib.rs][cx-home-src]），版本是 `dirs` 6.0.0（[Cargo.lock][cx-lock]）。依 [`dirs` 的文件][dirs]：
  - Linux、macOS 用 `$HOME`。`$HOME` 沒有設或是空字串時，改用 `getpwuid_r`。
  - Windows 用 `SHGetKnownFolderPath` 取使用者設定檔資料夾（`FOLDERID_Profile`），不讀環境變數。它是否受 `USERPROFILE` 影響，文件沒有記載。
- Windows app 的文件寫：Windows 原生的 Codex 家目錄是 `%USERPROFILE%\.codex`（[windows-app][cx-winapp]）。
- `$CODEX_HOME/skills` 會被讀，這來自原始碼。原始碼的註解是「Deprecated user skills location ... kept for backward compatibility」。[build-skills][cx-skills] 的位置表只列 `$HOME/.agents/skills` 與 `/etc/codex/skills`。

### 3.2 會搬動位置的變數

| 變數或選項 | 搬動的內容 | 依據 |
|---|---|---|
| `CODEX_HOME` | 「Codex state」：config、auth、logs、sessions、skills 等。包括 `AGENTS.md`、`config.toml`（MCP）、`$CODEX_HOME/skills` | [environment-variables][cx-env]、[agents-md][cx-agents]、[host_roots.rs][cx-roots-src] |
| `CODEX_SQLITE_HOME` | SQLite 狀態 | [environment-variables][cx-env] |
| `-p, --profile` | 疊加 `$CODEX_HOME/<name>.config.toml`，不搬動位置 | `codex --help`（實測，Windows 11） |

`CODEX_HOME` 的細節（[home-dir/src/lib.rs][cx-home-src]）：

- 值必須是已存在的資料夾，否則 Codex 啟動失敗，訊息是 `CODEX_HOME points to ..., but that path does not exist`。文件也寫「must already exist」（[environment-variables][cx-env]）。
- 值不展開 `~`（`PathBuf::from(val)`），並用 `canonicalize()` 轉成真實路徑。相對路徑以目前的資料夾為準。
- 只有空字串視為沒有設定（`filter(|val| !val.is_empty())`）。
- **`~/.agents/skills` 不會跟著搬。** 使用者層的 root 用 `home_dir().join(".agents").join("skills")`，不是 `CODEX_HOME`（[host_roots.rs][cx-roots-src] 第 151–172 行）。
- XDG：文件沒有記載任何 XDG 變數。

### 3.3 symlink

| 情況 | 行為 | 依據 |
|---|---|---|
| skill 資料夾是 symlink（單一 skill 或整個 root） | 跟隨：「Codex supports symlinked skill folders and follows the symlink target when scanning these locations.」原始碼中，使用者、管理員、repo 的 root 都設 `follow_directory_symlinks`，只有內建的 system skills 不跟隨 | [build-skills][cx-skills]、[discovery.rs][cx-disc-src] 第 73 行 |
| `SKILL.md` 本身是 symlink 檔 | 走訪資料夾時，symlink 檔不算檔案（`metadata.is_file() && !is_symlink`）。推論：這個 skill 不會被發現。沒有實測 | [local_file_system.rs][cx-fs-src] 第 954–970 行 |
| `AGENTS.md` 本身是 symlink 檔 | 讀取用 `tokio::fs::metadata` 與 `tokio::fs::read`，兩者都跟隨 symlink。推論：讀得到 | [instructions/mod.rs][cx-instr-src] |
| `CODEX_HOME` 是 symlink | `canonicalize()` 後使用真實路徑 | [home-dir/src/lib.rs][cx-home-src] |
| macOS | `allow_symlinked_codex_home` 只在 macOS 有效：讓 `$CODEX_HOME` 底下可寫的 sandbox root 跟隨 symlink，預設 `false`。sandbox 的路徑正規化會解開最上層的系統別名，例如 `/tmp -> /private/tmp` | [config-reference][cx-ref]、[system_aliases.rs][cx-alias-src] |

### 3.4 WSL、管理員層、大小寫

- **WSL：** 在 WSL 內執行的 Codex CLI，預設用 Linux 的家目錄，不和 Windows app 共用設定、認證、對話紀錄。官方提供兩種共用方法：同步兩邊的 `~/.codex`，或在 WSL 內設 `CODEX_HOME=/mnt/c/Users/<windows-user>/.codex`（[windows-app][cx-winapp]）。WSL1 從 0.115 起不支援（[wsl][cx-wsl]）。
- **管理員層（`xa` 不處理）：**

| 系統 | 位置 | 依據 |
|---|---|---|
| Linux、macOS | `/etc/codex/config.toml`、`/etc/codex/requirements.toml`、`/etc/codex/managed_config.toml`（舊）、`/etc/codex/skills/` | [config/src/loader/mod.rs][cx-config-src]、[build-skills][cx-skills]、`02` |
| macOS | 另有 MDM 提供的 managed config | [config/src/loader/mod.rs][cx-config-src] |
| Windows | `%ProgramData%\OpenAI\Codex\config.toml`、`%ProgramData%\OpenAI\Codex\requirements.toml`；管理員 skills 是同一資料夾的 `skills\`（原始碼推論）；`managed_config.toml` 在 `~/.codex/` | [config/src/loader/mod.rs][cx-config-src]、[host_roots.rs][cx-roots-src]、`02` |

- **大小寫（原始碼）：**
  - skills：列出資料夾內容後，用完整檔名比對 `SKILL.md`（[discovery.rs][cx-disc-src] 第 142 行、[loader/mod.rs][cx-loader-src]）。推論：`skill.md` 在三個系統上都不會被當成 skill。
  - 指令檔：直接開啟 `AGENTS.override.md`、`AGENTS.md` 這兩個路徑（[instructions/mod.rs][cx-instr-src]）。推論：Linux 上 `agents.md` 讀不到；Windows 與 macOS 預設的檔案系統不分大小寫，開得到。

## 4. `agy`（Antigravity CLI）

### 4.1 路徑與家目錄

| 項目 | Windows | Linux | macOS | 依據 |
|---|---|---|---|---|
| 使用者指令檔 | `%USERPROFILE%\.gemini\config\AGENTS.md` 等，同右 | `~/.gemini/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.gemini/config/AGENTS.md`、`~/.gemini/config/GEMINI.md`、`~/.gemini/config/rules/*.md` | 同 Linux | [customization-discovery][agy-disc]、`docs/README.md` |
| 使用者 skills | `%USERPROFILE%\.gemini\config\skills\` 等，同右 | `~/.gemini/config/skills/`、`~/.agents/skills/`；CLI 另外讀 `~/.gemini/antigravity-cli/skills/`、`~/.gemini/skills/` | 同 Linux | [customization-discovery][agy-disc] |
| 使用者 MCP | `%USERPROFILE%\.gemini\config\mcp_config.json` | `~/.gemini/config/mcp_config.json` | 同 Linux | [settings][agy-settings] |

- **家目錄：** Windows 上「`~` is your user profile folder, so `~/.gemini/config/` is `%USERPROFILE%\.gemini\config\`」（[customization-discovery][agy-disc]）。Linux、macOS 用哪個變數，文件沒有記載。
- 三個系統都有官方安裝方式：macOS、Linux 用 `install.sh`，Windows 用 `install.ps1`（[getting-started][agy-start]）。文件沒有寫各系統的路徑差異。

### 4.2 會搬動位置的變數

- **沒有。** 文件列出的環境變數只有 `AGY_CLI_GRAPHICS`、`AGY_CLI_OSC94`（[cli/reference][agy-cliref]）與 `AGY_CLI_DISABLE_AUTO_UPDATE`（[troubleshooting][agy-trouble]）。
- `agy --help` 沒有指定設定資料夾的選項（實測，Windows 11）。
- `agy changelog`（1.6.1）裡沒有搬動 `~/.gemini` 的變數。`XDG_CONFIG_HOME` 只出現在 1.5.10 的 sandbox 條目：sandbox 預設擋住讀取 `~/.config`（或 `XDG_CONFIG_HOME`）。
- `personal_customization_dir` 寫在 repo 根目錄的 `.gemini/config.json`，是專案層的設定：它讓每個人從 repo 內自己的資料夾載入 `.agents/`，不會搬動使用者層（[customization-discovery][agy-disc]）。
- 結論：`~/.gemini` 與 `~/.agents/skills` 固定在家目錄。`xa` 不需要為 `agy` 處理環境變數。

### 4.3 symlink

來源是 `agy changelog` 的本機輸出（1.6.1，實測，Windows 11）。

| 版本 | 條目 | 意義 |
|---|---|---|
| 1.6.1 | Fixed reading symlinked (and Windows NTFS-junctioned) skills and rules under `~/.gemini/config/skills`, `~/.gemini/config/rules`, and `~/.gemini/antigravity-cli/skills` (including when a parent directory is symlinked) being falsely blocked ... | 這 3 個位置的 symlink 與 junction 應該讀得到。條目沒有列出 `~/.agents/skills` |
| 1.6.1 | ... MCP configs (`mcp_config.json` and `mcp.json`) ... to their allowed root so symlinks escaping outside it are ignored ... | 指向允許範圍外的 MCP 設定 symlink 會被忽略。這條的對象是 workspace 與 plugin 資料夾 |
| 1.5.32 | Fixed saving `settings.json` and `keybindings.json` replacing symlinked config files ... preserving existing file permissions on macOS and Linux ... | 設定檔可以是 symlink |
| 1.5.21 | Fixed false `symlink loop detected` errors on macOS and Linux ... (such as `/tmp` or `/var` on macOS ...) | macOS 的 `/tmp`、`/var` 曾造成誤判 |
| 1.5.16 | Added discovery of user-global skills in `~/.agents/skills` ... with skills in `~/.gemini` taking precedence on name collisions | 從 1.5.16 起讀 `~/.agents/skills` |
| 1.2.15 | Fixed global rules being added to the agent's context more than once when `~/.gemini/GEMINI.md`, `~/.gemini/AGENTS.md`, or their `~/.gemini/config/` counterparts are symlinks to the same file | 全域指令檔可以是 symlink |
| 1.1.3 | Fixed customization rules being loaded twice when a rules directory is reachable through a symlink | rules 資料夾可以是 symlink |

- `~/.agents/skills` 底下的單一 skill 是 symlink 時：文件與 changelog 都沒有記載。Windows 專案層實測（1.5.30）不列出單一 skill 的 junction；整個資料夾是 junction 時列出（`docs/README.md`）。

### 4.4 WSL、管理員層、大小寫

- **WSL：** 文件沒有記載。changelog 只有 1.5.32 的一條 ACP 修正提到 WSL 的 `file://` URI。
- **管理員層（`xa` 不處理）：** 文件只記載雲端管理，也就是 Admin Console 與 Google Cloud console。本機的管理檔，文件沒有記載（[enterprise][agy-enterprise]）。
- **大小寫：** 文件只寫「skills use `SKILL.md`」（[customization-discovery][agy-disc]），沒有說是否區分大小寫。changelog 1.3.6：plugin 的 manifest 寫成 `Plugin.json` 也找得到；1.5.29：修正 Windows 上不分大小寫的上層資料夾比對。這兩條都不涵蓋 `SKILL.md`、`AGENTS.md`。

## 5. Copilot CLI

### 5.1 路徑與家目錄

| 項目 | Windows | Linux | macOS | 依據 |
|---|---|---|---|---|
| 使用者指令檔 | `%USERPROFILE%\.copilot\copilot-instructions.md`、`%USERPROFILE%\.copilot\instructions\**\*.instructions.md` | `$HOME/.copilot/copilot-instructions.md`、`$HOME/.copilot/instructions/**/*.instructions.md` | 同 Linux | [add-custom-instructions][gh-instr] |
| 使用者 skills | `%USERPROFILE%\.copilot\skills\`、`%USERPROFILE%\.agents\skills\` | `~/.copilot/skills/`、`~/.agents/skills/` | 同 Linux | [add-skills][gh-skills] |
| 使用者 MCP | `%USERPROFILE%\.copilot\mcp-config.json` | `~/.copilot/mcp-config.json` | 同 Linux | [config-dir-reference][gh-cfg] |
| 快取（不是設定） | `%LOCALAPPDATA%\copilot` | `$XDG_CACHE_HOME/copilot` 或 `~/.cache/copilot` | `~/Library/Caches/copilot` | [config-dir-reference][gh-cfg] |

- 文件的 Windows 例子是 `C:\Users\YOUR-USER\.copilot\...`（[config-dir-reference][gh-cfg]）。表中 Windows 欄的 `%USERPROFILE%` 是依這個例子寫的。
- **家目錄：** 文件寫 `$HOME/.copilot`（[command-reference][gh-cmd]）。
  - Windows 上 `HOME` 與 `USERPROFILE` 不同時，設定資料夾用哪一個，文件沒有記載。changelog 1.0.125 修正了「HOME differs from USERPROFILE」時的登入問題，表示兩個變數在不同地方都會用到。
  - `HOME` 是空字串或沒有設時，改用帳號的家目錄（1.0.109、1.0.115）。
- 快取是唯一依系統不同的位置，而且不受 `COPILOT_HOME` 影響。要搬動快取，用 `COPILOT_CACHE_HOME`（`16` 實測）。

### 5.2 會搬動位置的變數

| 變數或選項 | 搬動的內容 | 依據 |
|---|---|---|
| `COPILOT_HOME` | 整個 `~/.copilot`：兩種使用者指令檔、`skills/`、`mcp-config.json` 等 | [config-dir-reference][gh-cfg]、[add-custom-instructions][gh-instr] |
| `--config-dir`（已棄用） | 同上。優先順序是 `--config-dir`、`COPILOT_HOME`、`~/.copilot` | [config-dir-reference][gh-cfg]、[command-reference][gh-cmd] |
| `COPILOT_SKILLS_DIRS`、`COPILOT_CUSTOM_INSTRUCTIONS_DIRS` | 另外加讀的資料夾，不是搬動 | [command-reference][gh-cmd] |
| `COPILOT_CACHE_HOME` | 快取 | [config-dir-reference][gh-cfg] |

- 1.0.66 起，設了 `COPILOT_HOME` 或 `--config-dir`，就不讀 `~/.agents/skills`（[changelog][gh-cl]；`16` 實測）。
- 相對路徑的 `COPILOT_HOME` 可以用（1.0.109、1.0.119）。值以 `~` 開頭時是否展開，文件沒有記載。
- **XDG：**「Previous XDG-based configuration locations are migrated to `~/.copilot` at startup when `COPILOT_HOME` isn't set.」（[config-dir-reference][gh-cfg]）。1.0.106 起，搬移舊的 `$XDG_CONFIG_HOME/.copilot` 時，也會帶上 MCP servers、個人指令、custom agents 與 skills（[changelog][gh-cl]）。現行版本的設定位置不看 `XDG_CONFIG_HOME`。

### 5.3 symlink

| 情況 | 行為 | 依據 |
|---|---|---|
| skill 資料夾是 symlink | 1.0.62「Load skills from symlinked directories outside the configured root」；1.0.115「Skills with sibling symlinks keep their folder names」 | [changelog][gh-cl] |
| 掃描的 root 是 symlink | 1.0.68「Avoid duplicate skill and command parse errors from symlinked scan roots」 | [changelog][gh-cl] |
| `mcp-config.json` 是 symlink | 1.0.106「Saving MCP server changes preserves symlinked mcp-config.json files and updates the symlink target」；1.0.110 起，symlink 指向還不存在的檔案時也能 `mcp add` | [changelog][gh-cl] |
| `settings.json` 是 symlink | `/settings` 寫入時跟隨 symlink | [config-dir-reference][gh-cfg] |
| 指令檔是 symlink | 文件沒有記載 | — |
| 單一 skill 是 junction | 跟隨（實測，Windows，`16`） | `docs/README.md` |

- 文件沒有分系統描述 symlink 的行為。

### 5.4 WSL、管理員層、大小寫

- **WSL：** 使用者層讀哪個家目錄，文件沒有記載。changelog 只有剪貼簿、顏色，以及 1.0.69「Allow WSL UNC paths for local files in the CLI」這類條目。
- **管理員層（`xa` 不處理）：**

| 系統 | 位置 | 依據 |
|---|---|---|
| macOS | MDM 的 plist（`com.github.copilot`）；`/Library/Application Support/GitHubCopilot/managed-settings.json` | [config-dir-reference][gh-cfg] |
| Linux | `/etc/github-copilot/managed-settings.json` | 同上 |
| Windows | `HKLM\SOFTWARE\Policies\GitHubCopilot`；`%ProgramFiles%\GitHubCopilot\managed-settings.json` | 同上 |

  POSIX 上，managed 檔如果是 symlink、不屬於 root，或任何人都能寫，CLI 會拒絕使用（同上）。

- **大小寫：**「Skill files must be named `SKILL.md`.」（[add-skills][gh-skills]）。路徑比較方面：`allowed_directories` 在 Windows 不分大小寫，其他系統區分（[config-dir-reference][gh-cfg]）；`--deny-tool` 的路徑比對在 macOS 與 Windows 不分大小寫（[command-reference][gh-cmd]）。指令檔名的大小寫，文件沒有記載。

## 6. 和 `xa` 的比對

`xa` 的 home 來自 `--home`、`XA_HOME`，或 Python 的 `Path.home()`（`cli.py:80-85`）。沒有 `--home` 與 `XA_HOME` 時，`CODEX_HOME` 與 `COPILOT_HOME` 會搬動 Codex 與 Copilot CLI 的資料夾（`homes.py:34-49`）。`xa` 沒有讀 `CLAUDE_CONFIG_DIR`，只在 `xa doctor` 警告（`doctor.py:469-479`）。以上是讀程式碼確認的現況。下文的程式位置都在 `kit/src/xa/` 底下。

### 6.1 `xa` 寫入或掃描的全域路徑

下表的「對」表示「工具確實讀這個位置」。

| `xa` 的路徑或行為 | 程式位置 | Windows | Linux | macOS | 依據 |
|---|---|---|---|---|---|
| home：`Path.home()` | `cli.py:80-85` | 對：讀 `USERPROFILE`，3.8 起不讀 `HOME`。和 Claude Code、`agy` 的文件一致。Codex 用 Known Folder，一般情況相同。Copilot CLI 在 `HOME` 與 `USERPROFILE` 不同時未知 | 對：讀 `HOME`，沒有時查 passwd，和 Codex 相同 | 同 Linux | [expanduser][py-expanduser]、[Path.home][py-home]、§2.1、§3.1、§4.1、§5.1 |
| `xa sync` → `~/.claude/rules/xa-shared.md` | `sync.py:43`、`sync.py:80` | 對（沒有設 `CLAUDE_CONFIG_DIR` 時） | 對（同左） | 對（同左） | §2.1 |
| 同上，設了 `CLAUDE_CONFIG_DIR` | 同上 | **錯**：2.1.347 起不載入 `~/.claude` 的指令檔 | **錯** | **錯** | §2.2 |
| `xa sync` → `$CODEX_HOME/AGENTS.md` 或 `~/.codex/AGENTS.md` | `sync.py:81`、`homes.py:46` | 對 | 對 | 對 | §3.1、§3.2 |
| 同上，`CODEX_HOME` 以 `~` 開頭或資料夾不存在 | `homes.py:40-42`、`fsutil.py:698` | 錯：`xa` 展開 `~`，並建立資料夾寫入；Codex 不展開 `~`，資料夾不存在時啟動失敗 | 同左 | 同左 | §3.2 |
| `xa sync` → `~/.gemini/config/AGENTS.md` | `sync.py:82` | 對（實測，`19`） | 對（文件） | 對（文件） | §4.1 |
| `xa sync` → `$COPILOT_HOME/copilot-instructions.md` 或 `~/.copilot/copilot-instructions.md` | `sync.py:83`、`homes.py:47` | 對。使用者改用 `--config-dir` 時錯，因為 `xa` 看不到命令列選項 | 同左 | 同左 | §5.2 |
| `xa skills share`：實體放在 `~/.agents/skills/<name>` | `skills.py:304-309` | 對：Codex（不受 `CODEX_HOME` 影響）、`agy`、Copilot CLI（沒有設 `COPILOT_HOME` 時）都讀。設了 `COPILOT_HOME` 時 Copilot CLI 不讀，`xa doctor` 已經警告 | 同左 | 同左 | §3.2、§4.1、§5.2 |
| `xa skills share`、`link`：連結放在 `~/.claude/skills/<name>` | `skills.py:47`、`skills.py:307` | 對（沒有設 `CLAUDE_CONFIG_DIR` 時；junction 實測，`19`） | 對（文件：personal skill 可以是 symlink；沒有實測） | 同 Linux | §2.3 |
| 同上，設了 `CLAUDE_CONFIG_DIR` | 同上 | 未知：skills 是否搬動，文件沒有記載 | 未知 | 未知 | §2.2 |
| 連結種類：Windows 用 junction，其他系統用 symlink（絕對路徑） | `fsutil.py:188-197` | 對（實測） | 對（文件允許 symlink）。絕對路徑在家目錄改變時會斷 | 同 Linux | §2.3 |
| `SCAN_DIRS` 的 7 個資料夾 | `skills.py:49-57` | 對：每一個都是文件或原始碼記載的使用者 skills 位置 | 對 | 對 | §1 |
| 同上，`CODEX_HOME`、`COPILOT_HOME` 只搬動 `.codex/skills`、`.copilot/skills` | `skills.py:85-88` | 對：`~/.agents/skills` 留在家目錄，和 Codex 原始碼一致 | 對 | 對 | §3.2 |
| 判斷 skill：`(path / "SKILL.md").is_file()` | `skills.py:154`、`skills.py:349`、`skills.py:393` | 不精確：`skill.md` 也會通過，但 Codex 不認 | 對（檔案系統區分大小寫） | 不精確（預設不分大小寫） | §3.4、§5.4 |
| 判斷同名 skill：`os.path.normcase(name)` | `skills.py:98-100` | 對 | 對 | 不一致：檔案系統不分大小寫，`normcase` 卻不改大小寫 | [normcase][py-normcase] |
| 拒絕單一 skill 連結的訊息「agy does not list single-skill links」 | `skills.py:5`、`skills.py:356`、`doctor.py:261` | 對（專案層實測，1.5.30） | 未知 | 未知 | §4.3 |
| Codex override 的「非空」判斷：去掉 BOM 後 `strip()` | `sync.py:171-183` | 只有 BOM 的檔案：`xa` 視為空，Codex 視為非空 | 同左 | 同左 | §3.3；Rust 的 `trim()` 不去掉 U+FEFF |
| 使用者層 MCP | `mcp.py:510-525` | `xa` 不寫使用者層 MCP。提示訊息裡的 Codex 使用者設定路徑跟隨 `CODEX_HOME`，對 | 對 | 對 | §3.1 |

### 6.2 `xa` 沒有處理的環境變數

| 變數 | 使用者設了之後，`xa` 現在做什麼 | 結果哪裡不對 |
|---|---|---|
| `CLAUDE_CONFIG_DIR`（環境變數） | sync 照樣寫 `~/.claude/rules/xa-shared.md`；share、link 照樣在 `~/.claude/skills` 建連結；`skills status` 掃 `~/.claude/skills`；`xa doctor` 警告「not verified」 | Claude Code 2.1.347 起不載入 `~/.claude` 的指令檔，所以共用指令對 Claude 無效。skills 可能也看不到（文件沒有記載）。doctor 的說法已經過時，因為這個行為已有文件 |
| `CLAUDE_CONFIG_DIR`（寫在 `~/.claude/settings.json` 的 `env`） | `xa` 只看環境變數，連 doctor 的警告都沒有 | 同上，而且使用者得不到任何提示 |
| `CLAUDE_CONFIG_DIR` 以 `~` 開頭 | 同第一列 | Claude Code 不展開 `~`，每個專案各用一個相對的設定資料夾（2.1.352 起警告）。`xa` 日後支援這個變數時，不能展開 `~` |
| `XDG_CONFIG_HOME`（Linux） | 不處理 | Claude Code 1.0.28 的 changelog 寫有支援，現行文件沒寫。如果 Claude Code 在某些條件下改讀 XDG 的位置，`xa` 寫的 `~/.claude` 會被忽略。需要實測 |
| `CODEX_HOME` 以 `~` 開頭 | 用 `expanduser` 展開成家目錄下的資料夾，必要時建立它，再寫入 `AGENTS.md` | Codex 不展開 `~`，會把它當成目前資料夾下名為 `~` 的資料夾；不存在就啟動失敗。`xa` 寫的檔案沒有工具讀 |
| `CODEX_HOME` 指向不存在的資料夾 | 建立資料夾並寫入 | Codex 原本會啟動失敗並提示。`xa` 建立資料夾後，Codex 會用一個沒有 config 與 auth 的新家目錄啟動，問題被掩蓋（推論） |
| `COPILOT_HOME` 以 `~` 開頭 | 展開 `~` | Copilot CLI 是否展開，文件沒有記載，可能不一致 |
| Copilot CLI 的 `--config-dir` | 看不到，因為它是命令列選項 | `xa` 寫 `~/.copilot` 或 `$COPILOT_HOME`，Copilot CLI 讀 `--config-dir` 的資料夾。只能在文件提醒 |
| `COPILOT_SKILLS_DIRS`、`COPILOT_CUSTOM_INSTRUCTIONS_DIRS` | 不處理 | 不影響 `xa` 寫入的位置。`skills status` 不列出這些資料夾的 skill，這是範圍的選擇，不算錯誤 |
| Windows 的 `HOME`（和 `USERPROFILE` 不同） | 用 `USERPROFILE` | Claude Code、`agy` 的文件寫 `%USERPROFILE%`，一致。Copilot CLI 用哪一個未知 |
| WSL 內的 `CODEX_HOME=/mnt/c/...`（Codex 文件建議的共用方法） | WSL 內的 `xa` 寫 Windows 那邊的 `.codex/AGENTS.md`；Windows 的 `xa` 也寫同一個檔案 | 兩邊的 `shared.md` 不同時，會互相覆蓋 |

### 6.3 Linux、macOS 上可能出錯的地方

全部是讀程式碼的推論，沒有實測。

| 項目 | 程式位置 | 情境與結果 | 嚴重度 |
|---|---|---|---|
| 寫穿 symlink 的目標檔 | `fsutil.py:878-881`（`Scope.write`）、`fsutil.py:500-518`（`ensure_within`） | `dest` 用 `realpath`，root 用 `abspath`，而 `ensure_within` 先做字面比較。home 路徑本身經過 symlink 時，目標檔只要是 symlink 就被拒絕：「refusing to write ... outside ...」。macOS 的 `/tmp`、`/var` 都是 symlink（Claude Code changelog 2.1.268 也列出這兩個）。實際的家目錄 `/Users/<name>` 一般不受影響；`--home /tmp/...`（AGENTS.md 規則 7 要求手動試 `xa` 時用暫存目錄）與 `$TMPDIR`（`/var/folders/...`）會受影響 | 中 |
| home 拒絕可能被繞過 | `homes.py:68-81` | macOS 預設不分大小寫。執行 `xa init /users/<name>` 這類大小寫和 `$HOME` 不同的路徑時，`is_within` 與 `same_path` 都比字串，判斷不出是家目錄。`init`、`link`、`mcp` 可能在家目錄執行。Linux 不會發生 | 中低 |
| macOS 大小寫 | `fsutil.py:119-120`、`fsutil.py:158-159`、`fsutil.py:474-483` | `normcase` 在 POSIX 不改大小寫（[Python 文件][py-normcase]），但 macOS 預設的 APFS 不分大小寫。同一個資料夾用不同大小寫拼寫時，會被當成不同路徑 | 低 |
| Codex trust 表的鍵 | `mcp.py:495-507` | `xa` 印出的鍵用 `abspath`。Codex 先用 `canonicalize` 後的路徑查，再用原本的拼法查；Windows 以外完全比對（[config/src/loader/mod.rs][cx-trust-src]）。使用者用經過 symlink 的路徑指定專案時，例如 macOS 上的 `xa mcp /tmp/proj`，印出的鍵可能和 Codex 查的不同，信任設定無效 | 低 |
| 建立 symlink | `fsutil.py:188-197` | POSIX 上 `os.symlink` 不需要權限，正常。目標是絕對路徑：家目錄改名、換機器，或在 Linux 與 macOS 之間用 dotfiles 同步 `~/.claude` 時，連結會斷 | 低 |
| 移除 symlink | `fsutil.py:200-215`、`fsutil.py:228-244` | POSIX 用 `os.unlink`，不碰目標，正確。權限不足時，`_make_writable` 遇到連結直接返回；`_with_retry` 是為 Windows 的檔案鎖設計，在 POSIX 上只會延遲後丟出同樣的錯誤 | 低 |
| home 經過 symlink 時的 `~` 顯示 | `fsutil.py:536-543` | 只影響訊息：`realpath` 後的路徑不在字面的 home 裡，會顯示成絕對路徑 | 低 |
| 檔案權限 | `fsutil.py:654-680`、`fsutil.py:690-710` | 新檔遵守 umask，舊檔保留原本的權限，備份資料夾是 0700（`fsutil.py:43`）。沒有發現問題 | — |
| 家目錄的判斷 | `cli.py:80-85`、`homes.py:52-57` | POSIX 讀 `HOME`，沒有設時查 passwd（[Python 文件][py-expanduser]），和 Codex 的 `dirs` 相同。沒有發現問題 | — |

### 6.4 建議修改（由重要到不重要）

1. **支援 `CLAUDE_CONFIG_DIR`。**
   - 位置：`homes.py:21-49`、`sync.py:80`、`sync.py:87-93`、`sync.py:139-140`、`skills.py:85-88`、`skills.py:304-309`、`cli.py:124`、`doctor.py:469-479`。
   - 修法：`UserDirs` 加上 `claude` 欄位。讀 `CLAUDE_CONFIG_DIR` 時不展開 `~`；值不是絕對路徑時不搬動，並且警告。sync 的目標改成 `<claude>/rules/xa-shared.md`，同時加進 `extra_roots`，`@` 引用的基準也改成同一個資料夾。另外讀 `~/.claude/settings.json` 的 `env.CLAUDE_CONFIG_DIR`；它和 shell 變數哪個優先，文件沒有記載，至少要在 doctor 報出來。skills 在實測確認位置之前先不搬，doctor 改成引用 2.1.347 的已知行為。
2. **`Scope.write` 的 symlink 檢查，兩邊都用真實路徑。**
   - 位置：`fsutil.py:878-881`。
   - 修法：改成 `is_within(dest, root, resolve=True)`，或先對 root 做 `realpath` 再傳進 `ensure_within`。加一個測試：home 經過 symlink，而且目標檔也是 symlink。
3. **`home_conflict` 補上 `samefile` 比較。**
   - 位置：`homes.py:68-81`。
   - 修法：除了字串比較，也用 `os.path.samefile` 比較 project 與 home、home 的每一層上層資料夾，以及兩邊的 `.claude`、`.agents`。
4. **`CODEX_HOME` 照 Codex 的規則解析。**
   - 位置：`homes.py:40-42`。
   - 修法：不做 `expanduser`；只有空字串視為沒有設定；值不是已存在的資料夾時，sync 不寫 Codex 的目標並回報錯誤，doctor 也報。`COPILOT_HOME` 的 `~` 規則等實測後再定。
5. **`SKILL.md` 用精確檔名檢查。**
   - 位置：`skills.py:154`、`skills.py:349`、`skills.py:393`。
   - 修法：確認資料夾內真的有名稱完全是 `SKILL.md` 的項目；只差大小寫時，在 status 與 doctor 警告「Codex 不認」。
6. **POSIX 的 symlink 改用相對目標。**
   - 位置：`fsutil.py:188-197`。
   - 修法：用 `os.path.relpath(target, link.parent)` 當目標。`read_link_target`（`fsutil.py:110-115`）已經能處理相對目標。Windows 的 junction 維持絕對路徑。
   - 主 agent 補充（讀程式碼確認）：`read_link_target` 用字面上的上層資料夾組合相對目標。上層資料夾本身是 symlink 時，結果會算錯。建立與讀取連結都要改用兩邊的真實路徑計算。
7. **`agy` 單一 skill 連結的訊息註明依據。**
   - 位置：`skills.py:5`、`skills.py:356`、`doctor.py:261`。
   - 修法：註明「Windows、agy 1.5.30 實測」。Linux、macOS 實測後，再決定要不要繼續拒絕。
8. **Codex trust 表的鍵改用真實路徑。**
   - 位置：`mcp.py:503`。
   - 修法：用 `os.path.realpath(project)`，和 Codex 先查 `canonicalize` 路徑的做法一致。
9. **Codex override 只有 BOM 時的判斷。**
   - 位置：`sync.py:178`。
   - 修法：判斷是否為空時不要去掉 BOM，和 Codex 的 `trim()` 一致。

### 6.5 處理結果（2026-12-19）

| 6.4 的編號 | 結果 |
|---|---|
| 1 | 已實作。規則依 `22` 的實測定案，寫在決策 `0002` 第 5 點；skills 的位置寫在 `0003` 第 6 點 |
| 2 | 已實作。`Scope.write` 把目標與每個允許的根都取真實路徑再比較 |
| 3 | 已實作。新增 `fsutil.same_folder`：先比字串，再比真實路徑，最後用 `samefile`；網路路徑只比字串 |
| 4 | 已實作。`COPILOT_HOME` 用同一條規則（`22` §6 實測：它也不展開 `~`） |
| 5 | 已實作。只差大小寫時 `share`、`link` 拒絕 |
| 6 | 已實作（`21` §6.1 第 5 項，決策 `0003`） |
| 7 | 已實作。訊息註明只在 Windows 測過。Linux 上 `agy` 仍然沒有測（`23` §10） |
| 8 | 已實作。`23` §4.6 另外證實：在 Linux，用連結路徑寫的鍵完全無效 |
| 9 | 已實作 |

6.2 的 `XDG_CONFIG_HOME`：`23` §3.5 實測 Claude Code 2.1.353 不讀 XDG 的位置，xa 不處理它。

## 7. 需要在 Linux 或 macOS 實測的項目

| # | 項目 | 目前依據 | 建議的測法（不呼叫模型） |
|---|---|---|---|
| 1 | 設了 `CLAUDE_CONFIG_DIR` 後，Claude Code 讀 `$CLAUDE_CONFIG_DIR/skills` 還是 `~/.claude/skills` | 文件沒有記載。Windows 也沒有測過 | 兩處各放一個探針 skill，用 `19` 的 `claude -p "/context"` 看列出哪一個 |
| 2 | Claude Code 在 Linux 上是否讀 `$XDG_CONFIG_HOME/claude` 或 `~/.config/claude` | 1.0.28 的 changelog 與現行文件不一致 | 在暫時的使用者或容器內，兩處各放探針 `CLAUDE.md`，看 `/context` 列出的 memory files。線索：官方 repo 的 issue #2277 有使用者回報 1.0.28 之後改讀 `~/.config/claude`。這是使用者回報，不是一手來源 |
| 3 | `agy` 是否列出「本身是 symlink」的 `~/.agents/skills/<name>` | Windows 專案層實測不列出 junction；1.6.1 修正了另外 3 個位置 | `19` 的 `agy -p "/skills"` |
| 4 | Claude Code、Codex、Copilot CLI 在 POSIX 上是否跟隨單一 skill 的 symlink | 文件或 changelog 說支援；只在 Windows 測過 junction | `claude -p "/context"`；Copilot CLI 用 `16` 的 `skill list --json`；Codex 用 `09` 的方法 |
| 5 | Codex：`SKILL.md` 本身是 symlink 檔時是否列出 | 原始碼推論：不列出 | 同第 4 項 |
| 6 | 各工具在 WSL 內讀哪個家目錄 | 只有 Codex 有文件 | 在 WSL 內執行第 4 項的清單指令，比較 WSL 的 `~` 與 `/mnt/c/Users/<user>` |
| 7 | macOS 上 `xa sync --home /tmp/<x>`，目標檔是 symlink | 程式碼推論：拒絕寫入 | 在暫存 home 內把 `.codex/AGENTS.md` 做成 symlink，再執行 `xa sync --home /tmp/<x>` |
| 8 | macOS 上用大小寫不同的家目錄路徑執行 `xa init` | 程式碼推論：不拒絕 | `xa init /users/<name> --dry-run`，只看是否拒絕 |
| 9 | macOS 不分大小寫時，`xa` 的路徑比較 | 程式碼推論 | 在 macOS 跑 `kit` 的單元測試，並加入大小寫不同的路徑案例 |
| 10 | Claude Code、`agy` 在 Linux 上是否接受 `skill.md`、`claude.md` 這類大小寫不同的檔名 | 文件沒有記載 | 探針 skill 改用小寫檔名，看清單 |
| 11 | Copilot CLI 在 Windows 上 `HOME` 與 `USERPROFILE` 不同時，讀哪個 `.copilot` | 文件沒有記載。這一項在 Windows 就能測 | 用 `16` 的 `instruction list --json`，只改 `HOME` |
| 12 | Copilot CLI 的 `COPILOT_HOME` 以 `~` 開頭時是否展開 | 文件沒有記載 | `COPILOT_HOME='~/x'` 搭配 `instruction list --json` |

### 7.1 後續的實測（2026-12-19）

| # | 結果 | 出處 |
|---|---|---|
| 1 | 讀 `$CLAUDE_CONFIG_DIR/skills`，不讀 `~/.claude/skills` | `22` §3（Windows）、`23` §3.6（Linux） |
| 2 | 兩個位置都不讀。設定資料夾是 `~/.claude` 或 `CLAUDE_CONFIG_DIR` | `23` §3.5 |
| 4 | 三個工具都跟隨，相對與絕對的連結都可以 | `23` §3.1、§3.2、§4.1、§5.2 |
| 5 | 不列出 | `23` §4.2 |
| 6 | 三個工具都讀 Linux 的 `$HOME` | `23` §6.1 |
| 10 | Claude Code 與 Codex 都不接受大小寫不同的檔名。`agy` 沒有測 | `23` §3.4、§4.3 |
| 11、12 | Windows 上用 `USERPROFILE`；`~` 不展開 | `22` §6、`23` §5.3 |

還沒有答案：第 3 項（WSL 沒有 `agy`），第 7 到 9 項（沒有 macOS）。

## 8. 來源

全部在 2026-12-19 讀取。標「實測」的是本機 Windows 11 的輸出。

**本機（實測，Windows 11）**

- `claude --version`（2.1.353）、`claude --help`：沒有指定設定資料夾的選項。
- `codex --version`（codex-cli 0.178.0）、`codex --help`：`-p, --profile` 的說明是「Layer $CODEX_HOME/<name>.config.toml」。
- `agy --version`（1.6.1）、`agy --help`：沒有指定設定資料夾的選項。`agy changelog`：1.6.1 的完整 changelog。

**Claude Code**

- [cc-settings]：Settings
- [cc-dir]：Explore the .claude directory
- [cc-memory]：Memory（CLAUDE.md、rules、AGENTS.md）
- [cc-env]：Environment variables
- [cc-mcp]：MCP
- [cc-skills]：Skills
- [cc-setref]：Settings reference
- [cc-managed]：Managed settings
- [cc-setup]：Set up Claude Code
- [cc-desktop-wsl]：Claude Code Desktop in WSL
- [cc-cl]：CHANGELOG.md

**Codex CLI**

- [cx-env]：Environment variables
- [cx-agents]：AGENTS.md
- [cx-skills]：Build skills
- [cx-ref]：Config reference
- [cx-winapp]：Windows app
- [cx-wsl]：WSL
- [cx-home-src]：`codex-rs/utils/home-dir/src/lib.rs`
- [cx-roots-src]：`codex-rs/ext/skills/src/host_roots.rs`
- [cx-disc-src]：`codex-rs/ext/skills/src/loader/discovery.rs`
- [cx-loader-src]：`codex-rs/ext/skills/src/loader/mod.rs`
- [cx-fs-src]：`codex-rs/exec-server/src/local_file_system.rs`
- [cx-instr-src]：`codex-rs/codex-home/src/instructions/mod.rs`
- [cx-config-src]：`codex-rs/config/src/loader/mod.rs`（系統設定與 requirements 的位置）
- [cx-trust-src]：`codex-rs/config/src/loader/mod.rs`（trust 表的鍵）
- [cx-alias-src]：`codex-rs/utils/absolute-path/src/system_aliases.rs`
- [cx-lock]：`codex-rs/Cargo.lock`（`dirs` 6.0.0）
- [dirs]：`dirs::home_dir`（docs.rs，6.0.0）

**`agy`**

- [agy-disc]：Customization discovery
- [agy-cliref]：CLI reference
- [agy-trouble]：CLI troubleshooting
- [agy-settings]：Settings
- [agy-start]：Getting started
- [agy-enterprise]：Enterprise

**Copilot CLI**

- [gh-cfg]：Copilot CLI configuration directory reference
- [gh-cmd]：Copilot CLI command reference
- [gh-instr]：Adding custom instructions for Copilot CLI
- [gh-skills]：Adding agent skills for Copilot CLI
- [gh-cl]：`github/copilot-cli` 的 changelog.md

**Python**

- [py-expanduser]：`os.path.expanduser`
- [py-normcase]：`os.path.normcase`
- [py-home]：`pathlib.Path.home`

[cc-settings]: https://code.claude.com/docs/en/settings
[cc-dir]: https://code.claude.com/docs/en/claude-directory
[cc-memory]: https://code.claude.com/docs/en/memory
[cc-env]: https://code.claude.com/docs/en/env-vars
[cc-mcp]: https://code.claude.com/docs/en/mcp
[cc-skills]: https://code.claude.com/docs/en/skills
[cc-setref]: https://code.claude.com/docs/en/settings-reference
[cc-managed]: https://code.claude.com/docs/en/managed-settings
[cc-setup]: https://code.claude.com/docs/en/setup
[cc-desktop-wsl]: https://code.claude.com/docs/en/desktop-wsl
[cc-cl]: https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md
[cx-env]: https://learn.chatgpt.com/docs/config-file/environment-variables
[cx-agents]: https://learn.chatgpt.com/docs/agent-configuration/agents-md
[cx-skills]: https://learn.chatgpt.com/docs/build-skills
[cx-ref]: https://learn.chatgpt.com/docs/config-file/config-reference
[cx-winapp]: https://learn.chatgpt.com/docs/windows/windows-app
[cx-wsl]: https://learn.chatgpt.com/docs/windows/wsl
[cx-home-src]: https://github.com/openai/codex/blob/8aedba0c4f5e0f52abb8e49388d9cc8b1f84ec1e/codex-rs/utils/home-dir/src/lib.rs
[cx-roots-src]: https://github.com/openai/codex/blob/8aedba0c4f5e0f52abb8e49388d9cc8b1f84ec1e/codex-rs/ext/skills/src/host_roots.rs#L151-L180
[cx-disc-src]: https://github.com/openai/codex/blob/8aedba0c4f5e0f52abb8e49388d9cc8b1f84ec1e/codex-rs/ext/skills/src/loader/discovery.rs
[cx-loader-src]: https://github.com/openai/codex/blob/8aedba0c4f5e0f52abb8e49388d9cc8b1f84ec1e/codex-rs/ext/skills/src/loader/mod.rs
[cx-fs-src]: https://github.com/openai/codex/blob/8aedba0c4f5e0f52abb8e49388d9cc8b1f84ec1e/codex-rs/exec-server/src/local_file_system.rs#L954-L970
[cx-instr-src]: https://github.com/openai/codex/blob/8aedba0c4f5e0f52abb8e49388d9cc8b1f84ec1e/codex-rs/codex-home/src/instructions/mod.rs
[cx-config-src]: https://github.com/openai/codex/blob/8aedba0c4f5e0f52abb8e49388d9cc8b1f84ec1e/codex-rs/config/src/loader/mod.rs#L156-L200
[cx-trust-src]: https://github.com/openai/codex/blob/8aedba0c4f5e0f52abb8e49388d9cc8b1f84ec1e/codex-rs/config/src/loader/mod.rs#L1745-L1797
[cx-alias-src]: https://github.com/openai/codex/blob/8aedba0c4f5e0f52abb8e49388d9cc8b1f84ec1e/codex-rs/utils/absolute-path/src/system_aliases.rs
[cx-lock]: https://github.com/openai/codex/blob/8aedba0c4f5e0f52abb8e49388d9cc8b1f84ec1e/codex-rs/Cargo.lock
[dirs]: https://docs.rs/dirs/6.0.0/dirs/fn.home_dir.html
[agy-disc]: https://antigravity.google/docs/customization-discovery/
[agy-cliref]: https://antigravity.google/docs/cli/reference/
[agy-trouble]: https://antigravity.google/docs/cli/troubleshooting/
[agy-settings]: https://antigravity.google/docs/settings/
[agy-start]: https://antigravity.google/docs/getting-started/
[agy-enterprise]: https://antigravity.google/docs/enterprise/
[gh-cfg]: https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference
[gh-cmd]: https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference
[gh-instr]: https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions
[gh-skills]: https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills
[gh-cl]: https://github.com/github/copilot-cli/blob/main/changelog.md
[py-expanduser]: https://docs.python.org/3/library/os.path.html#os.path.expanduser
[py-normcase]: https://docs.python.org/3/library/os.path.html#os.path.normcase
[py-home]: https://docs.python.org/3/library/pathlib.html#pathlib.Path.home
