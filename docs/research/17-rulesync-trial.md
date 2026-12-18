# 17 — rulesync 隔離試用

- 試用日期：2026-12-19
- 範圍：在假 home 試 rulesync（R1 到 R5）和 ai-rulez（R6），記錄寫了哪些檔、有沒有刪別人的檔、Windows 有沒有問題。只寫事實，不做取捨。
- 標記：「本機實測」是本篇在假 home 或假專案跑出的結果。「文件」是 `rulesync docs` 印出的內附文件。「設計」是候選設計的描述，沒有實測。
- 路徑中的 `T` 是暫存根目錄，`T/home` 是假 home，`T/project` 是假專案。`~` 一律指假 home（真 home 會明說）。

---

## 0. 重點

1. **rulesync 50.0.0 在 Windows 11 + Node 22.13.1 能跑。** 套件要求 Node ≥22.22.0，npm 只出 `EBADENGINE` 警告。所有命令 exit 0（本機實測）。
2. **專案模式同一份 root rule 寫成 3 份完整複本**：`AGENTS.md`、`CLAUDE.md`、`.github/copilot-instructions.md`，內容相同。沒有 `GEMINI.md`。per-target 設定（`claudecode` 用 `includeRoot: false`，`copilotcli` 用 `include: []`）可以只留 `AGENTS.md`（本機實測）。
3. **skills 全是複本，沒有連結。** 專案寫 3 處（`.claude/skills/`、`.agents/skills/`、`.github/skills/`）。global 寫 4 處（`~/.claude/skills/`、`~/.agents/skills/`、`~/.gemini/antigravity-cli/skills/`、`~/.copilot/skills/`）。產出裡 symlink／junction 為 0（本機實測）。
4. **global 模式預設會覆寫別人的內容。** 4 個 root 指令檔整份被換掉。4 個 MCP 檔的 server 表被換成來源的版本，誘餌 server 消失。`~/.codex/config.toml` 的註解行也消失。誘餌 skills 沒動。`~/.claude.json` 裡 `mcpServers` 以外的鍵保留（本機實測）。
5. **`--delete` 刪掉 5 個誘餌 skill 目錄**，包含 `~/.claude/scheduled-tasks/hand-task`。沒刪：名稱開頭是 `.` 的目錄、skills 目錄內的散檔、`~/.claude/commands/`（features 沒選 commands）（本機實測）。
6. **保留選項的效果有限制。** `preserveUnmanagedRuleContent` 第一次 generate 仍把沒有標記的誘餌檔整份換掉，之後標記外的手寫內容才保留。`preserveUnownedMcpServers` 只保住 Codex 與 Copilot 的誘餌 server，`~/.claude.json` 與 `~/.gemini/config/mcp_config.json` 的誘餌 server 仍消失。`preserveUnownedSkills` 加 `--delete` 後，誘餌 skills 全保留（本機實測）。
7. **Windows junction 被當成 symlink。** 寫入路徑經過 junction 時，rulesync 印警告後照寫。`--delete` 會跳過 junction 那一層的清掃，但仍清掃 junction 指向的目錄。junction 的目標被清掉後，junction 本身留下（本機實測）。
8. **ai-rulez 5.18.0 的預設較保守。** 專案模式遇到手寫的 `AGENTS.md` 會拒絕覆蓋並 exit 1。`generate --user` 對已存在、不是它寫的 root 檔（4 個誘餌）一律 skip（本機實測）。

---

## 1. 版本與隔離方法

### 1.1 版本

| 項目 | 值 |
|---|---|
| rulesync | 50.0.0（npm `latest`，2026-12-15T14:58Z 發布）。`06` 記的 48.0.0 已不是最新 |
| ai-rulez | 5.18.0（npm `latest`） |
| Node／npm | v22.13.1／10.9.2 |
| rulesync 要求的 Node | ≥22.22.0（`engines`）。依賴 `chokidar@6`、`@inquirer/*` 也要求 ≥22.22。本機低於要求，只出警告 |
| 安裝方式 | `npx -y rulesync@50.0.0`、`npx -y ai-rulez@5.18.0`。沒有全域安裝 |
| lifecycle script | rulesync：npm metadata 沒有 install／postinstall／prepare。ai-rulez：`scripts` 是空的，Windows 執行檔來自 optionalDependencies `@ai-rulez/win32-x64` |

rulesync 近期 major 發布時間（`npm view rulesync time`）：

| 版本 | 時間（UTC） |
|---|---|
| 44.0.0 | 2026-12-08 |
| 45.0.0 | 2026-12-09 |
| 46.0.0 | 2026-12-10 |
| 47.0.0 | 2026-12-12 |
| 48.0.0 | 2026-12-14 |
| 49.0.0 | 2026-12-15 |
| 50.0.0 | 2026-12-15 |

### 1.2 隔離方法

- `T` 用 `mktemp -d` 建在本 session 的暫存資料夾下。內有 `home`、`project`（與幾個變體專案）、`globalsrc`、`npm-cache`。
- 每個 rulesync、ai-rulez 命令都在同一個包裝腳本裡設環境變數：`HOME`、`USERPROFILE`、`APPDATA`、`LOCALAPPDATA` 全指向 `T/home` 底下，`npm_config_cache` 指向 `T/npm-cache`。`XDG_*` 取消設定。
- 例外：隔離建立前，用真環境跑過 3 個 `npm view`（查 rulesync 與 ai-rulez 的版本）。這 3 個命令可能更新真的 npm cache（cache 在真 home 的 AppData 底下）。cache 沒有納入前後比較。
- 第一次執行前，同環境跑 `node -e "console.log(require('os').homedir())"`，輸出是 `T/home`，與預期路徑逐字相等。
- 假 home 的誘餌檔（內容自編）：
  - 規定的 5 個：`~/.agents/skills/other-skill/SKILL.md`、`~/.claude/skills/claude-only/SKILL.md`、`~/.codex/AGENTS.md`（2 行）、`~/.codex/config.toml`（含 `[mcp_servers.keep]`）、`~/.claude/CLAUDE.md`（2 行）。
  - 額外加的：`~/.claude.json`、`~/.gemini/GEMINI.md`、`~/.gemini/config/mcp_config.json`、`~/.copilot/copilot-instructions.md`、`~/.copilot/mcp-config.json`、`~/.gemini/antigravity-cli/skills/agy-only/`、`~/.copilot/skills/copilot-only/`、`~/.claude/scheduled-tasks/hand-task/`、`~/.agents/skills/.hidden-skill/`、`~/.agents/skills/loose-file.txt`、`~/.claude/commands/hand-cmd.md`。原因：rulesync global 模式會寫這些路徑。

### 1.3 真 home 前後比較

只算 SHA-256 與目錄清單的雜湊，沒有讀內容、沒有印內容。目錄雜湊是「名稱＋類型＋大小＋mtime」。

| 項目 | 前後 |
|---|---|
| `~/.claude/CLAUDE.md` | 相同 |
| `~/.codex/AGENTS.md` | 相同 |
| `~/.codex/config.toml` | 相同 |
| `~/.gemini/GEMINI.md` | 相同 |
| `~/.agents/skills/` | 相同 |
| `~/.claude/skills/` | **不同**：項目數 1138 → 1137 |
| `~/.copilot/` | **不同**：名稱清單相同（116 項），大小／mtime 雜湊不同 |

兩處差異的證據（只看名稱與 mtime，沒讀內容）：

- `~/.claude/skills/` 底下比基準新的項目只有 `synced/<id>/`、`synced/<id>/.last-complete-round`、`synced/<id>/manifest.json`，mtime 00:19。
- `~/.copilot/` 底下比基準新的項目只有 `logs/process-<n>.log`，mtime 00:25。
- 真 home 裡找不到本次產生的任何名稱：`demo-skill`、`global-skill`、`shared-a`、`shared-b`、`trial-rule*`、`other-skill`、`claude-only`、`ai-rulez*`、`.rulesync*`。
- 真 home 的 `~/.claude/` 另有本 session 與其他 session 的正常寫入（`backups/`、`file-history/`、`session-env/`、`projects/`）。
- 寫入者沒有直接證明。見 §8。

---

## 2. R1 專案模式

來源 `T/project/`：

- `rulesync.jsonc`：`targets` 四個、`features: ["rules","skills","mcp"]`、`delete: false`。
- `.rulesync/rules/overview.md`：`root: true`、`targets: ["*"]`。
- `.rulesync/skills/demo-skill/SKILL.md` 與 `references/notes.md`。
- `.rulesync/mcp.jsonc`：一個 stdio server `demo-stdio`（`node server.js --flag`，一個 env）。

```bash
npx -y rulesync@50.0.0 generate --dry-run   # 不寫檔，列出計畫
npx -y rulesync@50.0.0 generate             # Written 10 file(s) total (3 rules + 4 MCP files + 3 skills)
npx -y rulesync@50.0.0 generate --check     # All files are up to date.
```

### 2.1 產生的檔案（10 份）

| 檔案 | 來源 target | 內容 |
|---|---|---|
| `AGENTS.md` | `codexcli`、`antigravity-cli`（同一路徑） | rule 內文，65 B |
| `CLAUDE.md` | `claudecode` | rule 內文，65 B。不是 `@AGENTS.md` |
| `.github/copilot-instructions.md` | `copilotcli` | rule 內文，65 B |
| `.claude/skills/demo-skill/`（含 `references/notes.md`） | `claudecode` | 複本 |
| `.agents/skills/demo-skill/`（含 `references/notes.md`） | `codexcli`、`antigravity-cli`（同一路徑） | 複本 |
| `.github/skills/demo-skill/`（含 `references/notes.md`） | `copilotcli` | 複本 |
| `.mcp.json` | `claudecode` | JSON，有 `"type": "stdio"` |
| `.codex/config.toml` | `codexcli` | TOML：`[mcp_servers.demo-stdio]`＋`[mcp_servers.demo-stdio.env]`，沒有 `type` |
| `.agents/mcp_config.json` | `antigravity-cli` | JSON `mcpServers`，沒有 `type` |
| `.github/mcp.json` | `copilotcli` | JSON，有 `"type": "stdio"` |

### 2.2 同一份 rule 寫成幾份

- 3 份：`AGENTS.md`、`CLAUDE.md`、`.github/copilot-instructions.md`。
- 三份 SHA-256 相同（前 16 碼 `cd1de5aa3a100d0d`）。
- 沒有 `GEMINI.md`。
- 來源的 frontmatter 被移除。內文開頭的空行被移除。檔案是 LF。

### 2.3 skill 是複本還是連結

- 複本。三處 `SKILL.md` 雜湊相同。`references/notes.md` 一起複製。
- `find -type l` 為 0。PowerShell 檢查 `LinkType` 的項目數為 0。
- `SKILL.md` 的 frontmatter 被重新輸出：`---` 後的空行被移除。

### 2.4 變體

| 變體 | 設定 | 結果 |
|---|---|---|
| R1b：只留 `AGENTS.md` | `targets` 用物件形式：`claudecode: {rules:{includeRoot:false}, skills:true}`、`copilotcli: {rules:{include:[]}, skills:true}`、`codexcli`、`antigravity-cli` 各 `["rules","skills"]` | 寫 4 份：`AGENTS.md` ＋ 3 處 skills 複本。沒有 `CLAUDE.md`、`copilot-instructions.md` |
| R1c：專案裡已有手寫檔，不加 `--delete` | 手寫 `AGENTS.md`（2 行）、`.agents/skills/hand-agents/`、`.claude/skills/hand-claude/` | `AGENTS.md` 整份被換成 65 B 產生內容。兩個手寫 skill 保留。（另一個專案 `project-d` 也有手寫 `AGENTS.md`，被同樣覆蓋，該次完整輸出沒有覆蓋警告） |
| R1c：同上，加 `--delete` | 同上 | 兩個手寫 skill 目錄被刪（輸出 `Deleted directory`） |
| R1d：`.claude/skills` 是 junction → `.agents/skills`，targets 只有 `claudecode`、`codexcli` | 見 §6 | 見 §6 |

---

## 3. R2 global 模式（不加 `--delete`）

來源 `T/globalsrc/`：`rulesync.jsonc`（`"global": true`、四個 target、features rules／skills／mcp）、一條 root rule、一個 skill `global-skill`、一個 MCP server `global-stdio`。

```bash
# 在 T/globalsrc 內，環境變數指向假 home
npx -y rulesync@50.0.0 generate --dry-run   # 假 home 的檔案雜湊前後相同
npx -y rulesync@50.0.0 generate             # Written 12 file(s) total (4 rules + 4 MCP files + 4 skills)
```

### 3.1 新增的檔案

| 路徑 | 說明 |
|---|---|
| `~/.claude/skills/global-skill/SKILL.md` | 複本，103 B |
| `~/.agents/skills/global-skill/SKILL.md` | 複本 |
| `~/.gemini/antigravity-cli/skills/global-skill/SKILL.md` | 複本。不是 `~/.gemini/config/skills/` |
| `~/.copilot/skills/global-skill/SKILL.md` | 複本 |

### 3.2 修改的檔案（誘餌）

| 路徑 | 誘餌原本內容 | 結果 |
|---|---|---|
| `~/.claude/CLAUDE.md` | 2 行手寫 | 整份換成 63 B 產生內容。誘餌消失 |
| `~/.codex/AGENTS.md` | 2 行手寫 | 同上 |
| `~/.gemini/GEMINI.md` | 2 行手寫 | 同上。rulesync 的 Antigravity 全域 root 檔是這個路徑，不是 `~/.gemini/config/AGENTS.md` |
| `~/.copilot/copilot-instructions.md` | 2 行手寫 | 同上 |
| `~/.claude.json` | 鍵：`decoyTopLevel`、`numStartups`、`projects`、`mcpServers.decoy-claude-mcp` | `mcpServers` 只剩 `global-stdio`。`decoyTopLevel`、`numStartups`、`projects` 保留 |
| `~/.codex/config.toml` | 註解行、`model = "decoy-model"`、`[mcp_servers.keep]` | `model` 保留。`[mcp_servers.keep]` 消失。註解行消失。新增 `[mcp_servers.global-stdio]` |
| `~/.copilot/mcp-config.json` | `decoy-copilot-mcp` | 只剩 `global-stdio` |
| `~/.gemini/config/mcp_config.json` | `decoy-gemini-mcp` | 只剩 `global-stdio` |

### 3.3 沒動與刪除

- 刪除：0 個檔案。沒有備份檔（`.bak` 之類）。
- 6 個誘餌 skill 全保留：`other-skill`、`claude-only`、`agy-only`、`copilot-only`、`hand-task`（`~/.claude/scheduled-tasks/`）、`.hidden-skill`。
- 再跑一次：`All files are up to date`。
- 假 home 內 AppData 沒有新增檔案。

---

## 4. R3 global 模式加 `--delete`

```bash
npx -y rulesync@50.0.0 generate --delete   # 在 R2 之後的狀態執行
```

| 誘餌 | 結果 |
|---|---|
| `~/.agents/skills/other-skill/` | **刪除** |
| `~/.claude/skills/claude-only/` | **刪除** |
| `~/.gemini/antigravity-cli/skills/agy-only/` | **刪除** |
| `~/.copilot/skills/copilot-only/` | **刪除** |
| `~/.claude/scheduled-tasks/hand-task/` | **刪除** |
| `~/.agents/skills/.hidden-skill/` | 保留（名稱開頭是 `.`） |
| `~/.agents/skills/loose-file.txt` | 保留（不是目錄） |
| `~/.claude/commands/hand-cmd.md` | 保留（features 沒選 commands） |
| `global-skill`（本次產生的） | 保留 |

輸出共 5 行 `Deleted directory`。內附文件（global-mode）的說法與實測一致：skills 目錄下直接的 symlink 與名稱開頭是 `.` 的項目不掃。

---

## 5. R4 保留選項

版本 50.0.0 有這三個選項：`preserveUnmanagedRuleContent`、`preserveUnownedMcpServers`、`preserveUnownedSkills`。每次先重建誘餌，再執行。

### 5.1 R4a：`preserveUnmanagedRuleContent` ＋ `preserveUnownedMcpServers`，不加 `--delete`

| 路徑 | 結果 |
|---|---|
| 4 個 root 指令檔 | 整份換成標記區塊（119 B）。**誘餌的 2 行消失**。標記：`<!-- Generated by Rulesync -->` … `<!-- End of Rulesync -->` |
| `~/.codex/config.toml` | `[mcp_servers.keep]` **保留**。`model` 保留。註解行消失 |
| `~/.copilot/mcp-config.json` | `decoy-copilot-mcp` **保留** |
| `~/.gemini/config/mcp_config.json` | `decoy-gemini-mcp` **消失** |
| `~/.claude.json` | `decoy-claude-mcp` **消失**。`decoyTopLevel`、`numStartups` 保留 |

內附文件寫明：第一次 generate 把沒有標記的檔案當作 rulesync 自己的舊輸出，整份換成標記區塊。實測一致。文件也寫明 `preserveUnownedMcpServers` 只適用 Codex CLI、global Codebuff、global Copilot 檔。

### 5.2 R4b：在標記外加手寫內容，再跑一次

- 4 個 root 檔的標記上方與下方各加一行手寫內容。`config.toml` 加 `[mcp_servers.keep2]`。
- 再跑 `generate`：`All files are up to date`，假 home 前後雜湊相同。
- 標記外的手寫內容與 `keep2` 都保留。

### 5.3 R4c：加 `preserveUnownedSkills` ＋ `--delete`

- 誘餌 skill 目錄與散檔全保留，假 home 前後雜湊相同。
- 內附文件說明取捨：rulesync 沒有記錄先前產生過什麼，從來源移除的 skill 也不會被清掉。

---

## 6. R5 Windows

| 項目 | 觀察 |
|---|---|
| 執行 | `npx` 在 Git Bash 可跑。`generate` 全部 exit 0。`generate` 在快取已暖時約 2.6 秒（單次量測） |
| Node 版本 | 至少 4 個套件出 `EBADENGINE` 警告（rulesync、`@inquirer/checkbox`、`@inquirer/ansi`、`chokidar`。第一次輸出只看了前 20 行）。功能上沒有出錯 |
| home 判定 | `HOME` 與 `USERPROFILE` 都設為假 home 時，`os.homedir()` 回假 home。只設其中一個的情況沒測 |
| 路徑分隔符 | 進度輸出：skills 列 `\`，rules 與 MCP 列 `/`。`Deleted directory` 與警告用 `\`（反斜線重複跳脫的形式）。檔案內容與輸出位置不受影響 |
| 換行 | 輸出檔是 LF。來源 root rule 用 CRLF 時，輸出的 3 行都保留 CR |
| symlink 使用 | 產出 0 個 symlink、0 個 junction。skills 是複本 |
| junction 建立 | `mklink /J` 建立成功。未測是否需要管理員 |
| junction 判定 | rulesync 把 junction 當 symlink（警告文字：`is a symbolic link to ...; files rulesync writes through it land there`） |
| 錯誤訊息 | `--delete` 時：`Refusing to write through a symbolic link: <路徑>`。路徑是 Windows 反斜線形式 |
| 檔案 symlink | 沒測（需要 Developer Mode 或管理員） |
| 獨立 `.exe` | 沒測（`rulesync-windows-x64.exe`） |
| issue #4089 | 沒重現。本次沒有產生 permissions |

### 6.1 junction 實測（專案與 global 結果一致）

| 情境 | 不加 `--delete` | 加 `--delete` |
|---|---|---|
| 專案：`.claude/skills` 是 junction → `.agents/skills`，目錄內有手寫 `hand-agents` | 印警告，檔案寫進 `.agents/skills/`。只有一份 `demo-skill` | `.claude/skills` 的清掃被跳過（`Refusing to write through a symbolic link`）。`.agents/skills/hand-agents` 被刪（由 `codexcli` 的清掃） |
| global：`~/.claude/skills` 是 junction → `~/.agents/skills` | 印警告，檔案寫進 `~/.agents/skills/` | `~/.claude/skills` 的清掃被跳過。`~/.agents/skills/other-skill` 被刪。`~/.claude/scheduled-tasks/hand-task` 被刪 |
| global：`~/.claude/skills/global-skill` 與 `other-skill` 各是 junction → `~/.agents/skills/<同名>` | 印警告，`~/.agents/skills/global-skill/SKILL.md` 的舊內容被換成產生內容 | `~/.claude/skills/claude-only`（實體目錄）被刪。junction 本身沒被掃。`~/.agents/skills/other-skill`（junction 的目標）被刪，`~/.claude/skills/other-skill` 這個 junction 留下，目標已不存在 |

### 6.2 來源端 junction

| 情境 | 結果 |
|---|---|
| `.rulesync/skills` 整個是 junction → 外部資料夾（含 `shared-a`、`shared-b`） | 正常讀取。產生 `.claude/skills/` 與 `.agents/skills/` 各 2 個複本 |
| `.rulesync/skills/shared-a` 是 junction | 正常讀取，產生 2 個複本 |

---

## 7. R6 ai-rulez（5.18.0）

做了 R1 與 R2 的對應測試。

### 7.1 專案模式

- `ai-rulez init trial --yes` 建 `.ai-rulez/`（`config.toml`、`rules/`、`skills/`、`context/` 等）。
- 刪掉範例內容，放自己的 rule、skill、`[[mcp_servers]]`。`presets` 設 `claude`、`codex`、`antigravity`、`copilot-cli`。

| 檔案 | 說明 |
|---|---|
| `AGENTS.md` | 完整內容，開頭有「GENERATED FILE — DO NOT EDIT」註解與 `Content-Hash` |
| `CLAUDE.md` | 開頭同樣的註解，內容只有 `@AGENTS.md` |
| `.claude/skills/demo-skill/SKILL.md`、`.agents/skills/demo-skill/SKILL.md` | 複本。沒有 `.github/skills/` |
| `.mcp.json` | 含 `demo-stdio`，另外自動加入 ai-rulez 自己的 server（`npx -y ai-rulez@latest mcp`） |
| `.agents/mcp_config.json`、`.github/mcp.json`、`.codex/config.toml` | 含 `demo-stdio` |
| `.claude/settings.json` | 自動加入一個 SessionStart hook |

- 共 9 份。沒有 `.github/copilot-instructions.md`、沒有 `GEMINI.md`。symlink 為 0。
- `generate` 先印警告，列出「會讓工具執行的指令」：1 個 hook、1 個 MCP server。
- 專案已有手寫 `AGENTS.md`（1 行）時：`generate` 拒絕覆蓋，exit 1，訊息提示 `convert --write`、移走檔案或加 `--force`。手寫檔保留。

### 7.2 `--user` 模式

- 來源是 `~/.config/ai-rulez`（假 home 內）。命令：`ai-rulez generate --user --yes`。
- 寫了 7 份：`~/.agents/skills/demo-skill/`、`~/.claude/rules/trial-rule.md`、`~/.claude/skills/demo-skill/`、`~/.copilot/instructions/trial-rule.instructions.md`、`~/.copilot/skills/demo-skill/`、`~/.gemini/config/rules/trial-rule.md`、`~/.gemini/config/skills/demo-skill/`。
- skip 了 4 個已存在的 root 檔，原因都是 `exists and was not written by ai-rulez`：`~/.claude/CLAUDE.md`、`~/.codex/AGENTS.md`、`~/.copilot/copilot-instructions.md`、`~/.gemini/GEMINI.md`。4 個誘餌內容保留。
- Codex 沒有收到 rule（它的 root 檔被 skip，也沒有 rules 目錄）。
- 誘餌 MCP 檔沒變，本次也沒有寫入 `demo-stdio`。原因沒查。
- `--user --force --dry-run`：計畫裡仍是同樣 4 個 skip。
- 同名 skill 在專案與使用者層同時存在時，印警告並說明各工具的優先序。
- 從專案資料夾執行時，另印 6 行 `Ignoring a manifest entry that is not a user-level destination`。
- skills 是複本。symlink 為 0。

---

## 8. 和候選設計的比較

候選設計欄是設計描述，沒有實測。

| 需求 | rulesync 50.0.0（事實） | 候選設計（設計） |
|---|---|---|
| 專案層只要 `AGENTS.md` | 預設寫 3 份 root（`AGENTS.md`、`CLAUDE.md`、`.github/copilot-instructions.md`）。per-target 設定後只寫 `AGENTS.md`（R1b）。skills 仍寫 3 處複本。手寫 `AGENTS.md` 被整份覆蓋，沒有警告 | 只用 `AGENTS.md`。skills 在 `.agents/skills/`，`.claude/skills` 是目錄 junction |
| 全域指令不覆寫使用者內容 | 預設 4 個 root 檔整份覆蓋。開 `preserveUnmanagedRuleContent` 後，第一次仍整份取代，之後標記外保留。標記：`<!-- Generated by Rulesync -->`。路徑：`~/.claude/CLAUDE.md`、`~/.codex/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.copilot/copilot-instructions.md` | `~/.claude/rules/xa-shared.md` 整檔。`~/.codex/AGENTS.md`、`~/.gemini/config/AGENTS.md`、`~/.copilot/copilot-instructions.md` 用標記區塊，區塊外不動。`03` 記錄 agy 全域同時讀 `~/.gemini/GEMINI.md` 與 `~/.gemini/config/AGENTS.md` |
| skills 單一來源 | 來源 `.rulesync/skills/`（可以是 junction）。global 輸出 4 處複本：`~/.claude/skills/`、`~/.agents/skills/`、`~/.gemini/antigravity-cli/skills/`、`~/.copilot/skills/` | `~/.agents/skills/` 是唯一實體。Claude 經由單一 skill 的 junction 看到 |
| MCP | 寫 4 個檔：`~/.claude.json`（只換 `mcpServers`）、`~/.codex/config.toml`（整張 `mcp_servers` 表被換，註解消失）、`~/.gemini/config/mcp_config.json`、`~/.copilot/mcp-config.json`。保留選項只涵蓋 Codex 與 Copilot | 描述裡沒有 MCP |
| 不刪別人的檔 | 預設不刪 skills。`--delete` 刪掉所有非本次產生的 skill 目錄（實測 5 個）。`preserveUnownedSkills` 可避免。root 檔與 MCP 表預設被覆蓋。不碰：隱藏目錄、散檔、未選功能的目錄 | root 檔：整檔限自己的 `xa-` 檔，其餘用標記區塊。skills 的刪除行為描述裡沒有 |
| Windows | 產出沒有 symlink。junction 被當 symlink：警告後寫穿，`--delete` 跳過該層清掃。Node 版本低於 `engines` 只警告。輸出保留來源的 CRLF。issue #4089 未重現 | junction 不需管理員權限（`06` 重點 4）。`CLAUDE.md → AGENTS.md` 這類檔案 symlink 需要 Developer Mode 或管理員（`06`） |
| 升級風險 | 2026-12-08 到 12-15 發 7 個 major（44→50）。v44.0.0 移除過 Firebender target（`06`）。50.0.0 要求 Node ≥22.22.0。個人維護 | 自有程式碼，版本由我們控制 |

---

## 9. 未確認項目

- 真 home 兩處差異（`~/.claude/skills/synced/<id>/`、`~/.copilot/logs/process-<n>.log`）的寫入者沒有直接證明。證據只有路徑名稱、mtime、以及真 home 沒有任何本次產生的名稱。
- 只設 `HOME` 或只設 `USERPROFILE` 時，rulesync 與 ai-rulez 取哪一個。
- rulesync 與 ai-rulez 在 `generate` 時有沒有網路請求。沒監測。
- Node 22.13.1（低於 `engines`）下，沒跑到的功能有沒有問題。只跑了 `generate`、`--check`、`--dry-run`、`docs`、`--version`。
- `~/.claude.json` 在 Claude Code 執行中被 rulesync 改寫時的競爭情形。誘餌檔只有 4 個鍵，真檔很大，沒測。
- rulesync 產生的路徑各 CLI 是否真的讀取：`~/.gemini/antigravity-cli/skills/`、`~/.gemini/GEMINI.md`、`.agents/mcp_config.json`、`.github/skills/`、`~/.copilot/skills/`。沒有啟動各 CLI。以 `03`、`04` 的記載為準。
- skills 同時寫在 `~/.agents/skills/` 與 `~/.copilot/skills/`（rulesync 與 ai-rulez 都這樣）時，Copilot CLI 與 Antigravity 是否重複列出。
- 多個 `root: true` 來源合併的結果（文件說用空行接起來）。沒測。
- `delete` 設定鍵的預設值。R1 起都明確寫了 `false` 或用 CLI 旗標。
- 檔案 symlink（Developer Mode 關閉時）、`rulesync-windows-x64.exe`、issue #4089。沒測。
- ai-rulez：`--force` 實際覆蓋的結果（只跑了 dry-run）、`--user` 沒寫 MCP 的原因、user 層的刪除行為。
- 假 home 的 `.claude.json` 只有自編的 4 個鍵，真檔的其他結構沒測。
