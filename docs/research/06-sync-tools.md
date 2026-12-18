# 06 — 單一來源投射到各 agent 原生設定的工具與手法

- 研究日期：2026-12-14
- 範圍：把一份來源（instructions／rules、skills、MCP、commands、subagents、hooks、ignore）投射到 Claude Code、OpenAI Codex CLI、Google Antigravity CLI（`agy`）、GitHub Copilot CLI 原生設定的工具與手法。各工具本身的原生功能、開放標準、共用 memory server、session handoff 不在本篇範圍，見 `01`～`05`、`07`、`08`。
- 成熟度數字（stars、release、license、維護者類型）都是 2026-12-14 從 GitHub REST API 或 repo 頁面取得。API 額度用完後的幾筆改由 repo HTML 內嵌資料讀取。
- 標記：未加標記的連結是該專案或該廠商的官方文件。「原始碼」「issue」「本機實測」「第三方／未驗證」照任務規則使用。某工具的文件描述**其他工具**的行為時，標為「第三方」。

---

## 0. 重點

1. **專案層級的 instructions 已經不需要工具。** 四個目標工具都會原生讀 repo 根目錄的 `AGENTS.md`：Codex（[文件](https://learn.chatgpt.com/docs/agent-configuration/agents-md.md)）、Claude Code v2.1.277 起（沒有 `CLAUDE.md` 時才讀，[文件](https://code.claude.com/docs/en/memory)）、Copilot CLI（[文件](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)）、Antigravity（[文件](https://antigravity.google/docs/rules)）。需要同步工具的地方是使用者層級的檔案（四個工具的路徑都不同），以及 skills、MCP、hooks、subagents。
2. **四個目標都明確列出的生成器只有 rulesync 和 ai-rulez。** rulesync 有 `claudecode`／`codexcli`／`antigravity-cli`／`copilotcli` 四個 target，功能最廣，也能 import 既有檔案。ai-rulez 有 `claude`／`codex`／`antigravity`／`copilot-cli` 四個 preset。ruler 和 block/ai-rules 的 Copilot 只寫 `AGENTS.md`，Antigravity 支援過時或沒有。
3. **Skills 已收斂到 `.agents/skills/`。** `skills` CLI（vercel-labs，43.6k stars）把 Codex、Copilot、Antigravity 視為讀 `.agents/skills/` 的「universal agent」，只有 Claude Code 需要另外 link 到 `.claude/skills/`（[原始碼](https://github.com/vercel-labs/skills/blob/main/src/agents/definitions.ts)）。
4. **Windows 上的差別在 junction 和 file symlink。** `skills` CLI 和 skillshare 對目錄用 NTFS junction，不需要管理員權限，失敗時退回複製。`CLAUDE.md → AGENTS.md` 這種檔案 symlink 需要 Developer Mode 或管理員權限，Git for Windows 預設 `core.symlinks=false`，clone 下來只剩一行文字。Claude Code 官方文件因此建議 Windows 使用者改用 `@AGENTS.md` import（[文件](https://code.claude.com/docs/en/memory)）。
5. **工具之間會互相踩。** rulesync 在 global 模式加上 `--delete` 時，會刪掉 `~/.agents/skills/`、`~/.claude/skills/` 底下所有不是這次產生的 skill 目錄，包含 `skills` CLI 裝的（[文件](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/global-mode.md)）。同一個目錄只能交給一個工具管理。
6. **MCP 只有 add-mcp 明確分開 Copilot CLI 和 VS Code。** add-mcp 同時寫入四個目標。Antigravity 只有全域檔。Claude Code 和 Copilot CLI 共用專案的 `.mcp.json`（[README](https://github.com/neon-solutions/add-mcp)）。mcpm 不支援 Copilot CLI 和 Antigravity。
7. **Plugin 可以當作分發管道。** Copilot CLI 會讀 `.claude-plugin/marketplace.json` 和 `.claude-plugin/plugin.json`（[文件](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference)）。rulesync 能從同一份來源產生 Claude Code、Codex、Copilot CLI、Antigravity 四種 plugin 目錄（[文件](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/plugin-packaging.md)）。

---

## 1. 分類

| 類型 | 定義 | 來源位置 | 代表 |
|---|---|---|---|
| Generator（產生器） | 讀一個來源目錄，**產生複本**寫成各工具的原生格式，並做格式轉換（Markdown↔TOML、JSON↔TOML、frontmatter 改寫） | repo 內的 `.rulesync/`、`.ruler/`、`.ai-rulez/`、`.agent-layer/` | rulesync、ruler、ai-rulez、agent-layer |
| Linker（連結器） | 保留一份 canonical 目錄，用 symlink 或 junction 讓各 agent 看到同一份檔案，不轉換格式 | `.agents/`、`~/.config/skillshare/`、`ai-rules/` | skillshare、agentsync、block/ai-rules、`skills` CLI（預設模式） |
| Installer（安裝器） | 從遠端抓內容寫進各 agent 目錄。本身通常沒有長期來源檔，只有 lock | lock 檔或各 agent 自己的設定檔 | `skills` CLI、add-mcp、openskills |
| Runtime lookup（執行期查找） | agent 設定裡只放一個指向工具的入口，內容在執行時才查 | 工具自己的 registry | mcpm（`mcpm profile run`）、openskills（`npx openskills read`）、ai-rulez `mcp --serve-skills` |
| GUI 管理器 | 桌面程式，資料存在 DB，寫入各工具設定 | `~/.cc-switch/cc-switch.db` | cc-switch |
| 手動手法 | 不裝工具，靠原生讀檔、import、symlink、設定鍵、dotfile 管理、plugin | repo 或 dotfiles repo | `AGENTS.md` 原生讀取、`@AGENTS.md`、symlink、`project_doc_fallback_filenames`、chezmoi、plugin marketplace |

---

## 2. 比較表

依「對四個目標的相關度」排序。✅ 支援。◐ 部分支援，原因見各節。— 不支援或未提及。✗ 明確不支援。

| 工具／手法 | 類型 | rules | skills | MCP | commands | subagents | hooks | ignore | Claude Code | Codex CLI | Antigravity CLI | Copilot CLI | Windows |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rulesync | Generator（雙向） | ✅ | ✅ | ✅ | ◐ | ✅ | ✅ | ◐ | ✅ | ✅ | ✅ | ✅ | ✅ 有 `.exe` |
| `skills` CLI | Installer + Linker | — | ✅ | — | — | — | — | — | ✅ link | ✅ 原生讀 | ✅ | ◐ | ✅ junction，失敗改複製 |
| ai-rulez | Generator | ✅ | ✅ | ✅ | ◐ | ✅ | ✅ | — | ✅ | ✅ | ✅ | ✅ | ✅ Scoop |
| skillshare | Linker | ◐ | ✅ | ✅ | ◐ | ✅ | ✅ | — | ✅ | ✅ | ✅ | ◐ | ✅ junction |
| agentsync | Linker | ✅ | ✅ | ✅ | ✅ | ✅ | ✗ | — | ✅ | ✅ | ✅ | ✗ 只支援 VS Code | ◐ 需 Developer Mode |
| cc-switch | GUI | ◐ | ✅ | ✅ | — | — | — | — | ✅ | ✅ | ✅ | ✅ | ✅ MSI |
| add-mcp | Installer | — | — | ✅ | — | — | — | — | ✅ | ✅ | ◐ 只有全域 | ✅ | ? 未寫 |
| ruler | Generator | ✅ | ✅ | ✅ | — | ✅ | — | — | ✅ | ✅ | ◐ 舊路徑 | ◐ | ◐ 有 issue |
| agent-layer | Generator + wrapper | ✅ | ✅ | ✅ | — | — | ◐ | — | ✅ | ✅ | ◐ | ✅ | ? 未寫 |
| block/ai-rules | Generator／Linker | ✅ | ✅ | ✅ | ◐ | — | — | — | ✅ | ✅ | ✗ | ◐ | ? symlink 為主 |
| mcpm | Runtime lookup | — | — | ✅ | — | — | — | — | ✅ | ✅ | ✗ | ✗ | ? 未寫 |
| openskills | Installer + Runtime | — | ✅ | — | — | — | — | — | ✅ | ◐ | ? | ? | ? 未寫 |
| `AGENTS.md` 原生讀取 | 手法 | ✅ 專案 | — | — | — | — | — | — | ✅ v2.1.277+ | ✅ | ✅ | ✅ | ✅ |
| `@AGENTS.md` import | 手法 | ✅ | — | — | — | — | — | — | ✅ | 不需要 | 不需要 | ◐ | ✅ |
| symlink `CLAUDE.md→AGENTS.md` | 手法 | ✅ | — | — | — | — | — | — | ✅ | 不需要 | 不需要 | ◐ | ⚠ |
| Codex `project_doc_fallback_filenames` | 手法 | ✅ | — | — | — | — | — | — | — | ✅ | — | — | ✅ |
| chezmoi | dotfile 管理 | ✅ 使用者層 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ 預設複製 |
| Plugin marketplace | 分發 | ◐ | ✅ | ✅ | ✅ | ✅ | ✅ | — | ✅ | ◐ 第三方 | ◐ 第三方 | ✅ | ✅ |

chezmoi 一列的 ✅ 只代表「能放任何 home 底下的檔案」，不做格式轉換。

---

## 3. 各工具

### 3.1 rulesync（dyoshikawa/rulesync）

- **同步項目**：rules、ignore、mcp、models、commands、subagents、skills、hooks、permissions、checks、workflows（[supported-tools](https://github.com/dyoshikawa/rulesync/blob/main/docs/reference/supported-tools.md)）。
- **四個目標逐一核對**（同一份表格。✅ 專案模式、🌏 global 模式、🔧 支援 MCP `enabledTools`／`disabledTools`）：

  | target | rules | ignore | mcp | commands | subagents | skills | hooks | permissions |
  |---|---|---|---|---|---|---|---|---|
  | `claudecode` | ✅🌏 | ✅ | ✅🌏 | ✅🌏 | ✅🌏 | ✅🌏 | ✅🌏 | ✅🌏 |
  | `codexcli` | ✅🌏 | — | ✅🌏🔧 | 🌏（只有 global） | ✅🌏 | ✅🌏 | ✅🌏 | ✅🌏 |
  | `antigravity-cli` | ✅🌏 | ✅ | ✅🌏🔧 | ✅🌏（輸出成 skill） | ✅🌏 | ✅🌏 | ✅🌏 | ✅🌏 |
  | `copilotcli` | ✅🌏 | — | ✅🌏🔧 | — | ✅🌏 | ✅🌏 | ✅🌏 | ✅🌏（只有 webfetch URL 清單） |

  另有 `copilot`（VS Code／Copilot 本體）、`antigravity-ide`，以及 `*-plugin` target。Copilot CLI 的 permissions 只對應 `.github/copilot/settings.json`、`~/.copilot/settings.json` 裡的 `allowedUrls`／`deniedUrls`。原因是 CLI 的 `permissions.allow/ask/deny` 只在 MDM 或 enterprise managed settings 裡有效（[file-formats](https://github.com/dyoshikawa/rulesync/blob/main/docs/reference/file-formats.md)，第三方）。Antigravity 的 commands 會輸出成 skill，因為 Antigravity 在 2026-10-19 退場 workflows（[supported-tools](https://github.com/dyoshikawa/rulesync/blob/main/docs/reference/supported-tools.md)，第三方）。
- **方向**：雙向。`rulesync import --targets claudecode` 把既有的 `CLAUDE.md` 等檔案讀進 `.rulesync/`。`rulesync generate` 輸出到各工具。`rulesync convert --from X --to Y` 直接在工具之間轉換，不寫 `.rulesync/`（[README](https://github.com/dyoshikawa/rulesync)）。
- **機制**：產生複本。來源是 `.rulesync/`（`rules/`、`commands/`、`subagents/`、`skills/*/SKILL.md`、`mcp.jsonc` 等）加上 `rulesync.jsonc`。Global 模式是任意目錄（例如 `~/.aiglobal`）設 `"global": true`，輸出到 `~/.claude/CLAUDE.md`、`~/.claude/skills/`、`~/.codex/AGENTS.md`、`~/.agents/skills/`（[global-mode](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/global-mode.md)）。目標工具沒有 commands、subagents 或 skills 時，可以用 `--simulate-commands` 等旗標產生「模擬」版本，只限專案模式（[simulated-features](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/simulated-features.md)）。找來源時會跟隨 symlink。Plugin 樹裡不允許 symlink（[file-formats](https://github.com/dyoshikawa/rulesync/blob/main/docs/reference/file-formats.md)、[plugin-packaging](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/plugin-packaging.md)）。
- **成熟度**：1,724 stars。MIT。個人維護。最新 v48.0.0（2026-12-14）。major 版號升得很快，v44.0.0 移除過 Firebender target（[README](https://github.com/dyoshikawa/rulesync)），升級可能有破壞性變更。
- **Windows**：npm 或獨立的 `rulesync-windows-x64.exe`，Homebrew 不支援 Windows（[installation](https://github.com/dyoshikawa/rulesync/blob/main/docs/getting-started/installation.md)）。已知問題：產生的 permission profile 只要含 filesystem `deny`，`codex exec` 在 Windows 上會卡住（[issue #4089](https://github.com/dyoshikawa/rulesync/issues/4089)，issue）。
- **安全／供應鏈**：
  - 單檔安裝是 `curl … install.sh | bash`。另外提供 `SHA256SUMS` 和 `gh attestation verify` 驗證（[installation](https://github.com/dyoshikawa/rulesync/blob/main/docs/getting-started/installation.md)）。
  - `rulesync fetch`／`rulesync install` 會把遠端 skills、rules 抓進 `.rulesync/*/.curated/`（[declarative-sources](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/declarative-sources.md)）。
  - Global 加 `--delete` 時，會清掉目標 skills 目錄裡所有不是這次產生的 skill，包含其他安裝器放的。`claudecode` 還會一起清 `~/.claude/scheduled-tasks/`。
  - Root rule 檔預設整份由 rulesync 擁有，手寫內容會被覆蓋，除非設 `preserveUnmanagedRuleContent`。
  - `~/.codex/config.toml` 的 `mcp_servers` 預設整張表被取代，要保留就設 `preserveUnownedMcpServers`（[global-mode](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/global-mode.md)）。

### 3.2 `skills` CLI（vercel-labs/skills，`npx skills`）

- **同步項目**：只有 skills。`skills use` 另外可以把單一 skill 轉成 prompt 印出來（[commands](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)）。
- **方向**：從來源單向安裝。來源可以是 GitHub、GitLab、Azure Repos、任意 git URL、`/.well-known/agent-skills/index.json`、直接 URL 或壓縮檔、本機路徑、npm（透過 `skills sync`）、Notion。指令有 `list`／`check`／`update`／`remove`（[README](https://github.com/vercel-labs/skills)、[commands](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)）。沒有看到從 agent 目錄反向 import 的指令。
- **機制**（[installer.ts](https://github.com/vercel-labs/skills/blob/main/src/agents/installer.ts)，原始碼）：
  - 安裝模式有三種。`symlink` 是預設，複製到 canonical 目錄，再讓各 agent 目錄 symlink 到它。`copy` 直接複製到每個 agent 目錄（`--copy`）。`link` 讓 canonical 目錄 symlink 到來源。
  - Canonical 目錄：專案是 `<cwd>/.agents/skills/<name>`，`-g` 是 `~/.agents/skills/<name>`（`getCanonicalSkillsDir`）。
  - `skillsDir === '.agents/skills'` 的 agent 稱為「universal agent」，直接讀 canonical 目錄，不另外建 link，以免重複列出（`isUniversalAgent`）。Global 安裝時，除非該 agent 設了 `globalReadsCanonical: false`，否則也直接讀 `~/.agents/skills`（`readsCanonicalGlobally`，[definitions.ts](https://github.com/vercel-labs/skills/blob/main/src/agents/definitions.ts)）。
- **Lock 檔**：
  - 專案層級是 `skills-lock.json`（v2，`computedHash` 是安裝後檔案的 SHA-256，Git 來源另記 `commit`），文件要求把它 commit 進 repo（[README](https://github.com/vercel-labs/skills)）。
  - 全域層級是 `~/.agents/.skill-lock.json`，有設 `$XDG_STATE_HOME` 時改用 `$XDG_STATE_HOME/skills/.skill-lock.json`。欄位：`version`、`skills.<name>.{source, sourceType, sourceUrl, ref?, commit?, skillPath?, skillName?, skillFolderHash, installedAt, updatedAt, pluginName?, sourceBaseUrl?, wellKnownDigest?}`、`dismissed`、`lastSelectedAgents`（[lock/global.ts](https://github.com/vercel-labs/skills/blob/main/src/lock/global.ts)，原始碼）。
- **四個目標逐一核對**（[definitions.ts](https://github.com/vercel-labs/skills/blob/main/src/agents/definitions.ts)，原始碼；[docs/agents.md](https://github.com/vercel-labs/skills/blob/main/docs/agents.md)。全部共 79 個 agent）：
  - **Claude Code**（`claude-code`）：專案 `.claude/skills/`，全域 `~/.claude/skills/`（會看 `CLAUDE_CONFIG_DIR`）。不是 universal agent，所以會被 symlink 或 junction 過去。
  - **Codex**（`codex`）：專案 `.agents/skills/`，全域 `~/.agents/skills/`。直接讀 canonical 目錄，不建 link。`02-codex-cli.md` 用 Codex 文件和原始碼證實 Codex 讀這兩處。
  - **Antigravity CLI**（`antigravity-cli`，偵測 `~/.gemini/antigravity-cli`）：專案 `.agents/skills/`。全域寫到 `~/.gemini/config/skills/`，因為設了 `globalReadsCanonical: false`。原始碼註解說「agy、IDE、Antigravity 2.0 都不會在 workspace 外讀 `~/.agents/skills`」。**這跟 `03-antigravity-agy.md` 的結論衝突**：該篇記錄 CLI v1.5.16 起會讀 `~/.agents/skills/`。**彙整階段已確認這段註解過時**：本機 `agy changelog`（本機實測）的 1.5.16 條目寫明「Added discovery of user-global skills in `~/.agents/skills`」，而且 `~/.gemini` 內的同名 skill 優先。
  - **GitHub Copilot**（`github-copilot`，偵測 `~/.copilot`，也就是 Copilot CLI 的 home）：專案 `.agents/skills/`。全域欄位寫 `~/.copilot/skills/`，但因為沒設 `globalReadsCanonical: false`，實際上視為直接讀 `~/.agents/skills`，不另外 link。沒有分開 Copilot CLI 和 VS Code 的 entry，所以標 ◐。
- **本機實測**（只看結構）：
  - `~/.agents/.skill-lock.json` 的頂層鍵是 `version`、`skills`、`dismissed`，有 1 筆 skill entry。Entry 欄位是 `source`、`sourceType`、`sourceUrl`、`skillPath`、`skillFolderHash`、`installedAt`、`updatedAt`，比目前原始碼的 interface 少了 `ref`、`commit` 等選填欄位。
  - `~/.agents/skills/` 有 3 個 skill 目錄，其中 2 個不在 lock 裡，表示是用別的方式放進去的。
  - 用 `find -type l` 和 `dir /AL` 檢查 `~/.claude/skills`、`~/.codex/skills`、`~/.copilot/skills`、`~/.gemini/skills`、`~/.gemini/antigravity/skills`，都沒有指回 `~/.agents/skills` 的 symlink 或 junction。這符合「`-g` 安裝時只選了 universal agent，沒有選 Claude Code」的情況。
- **成熟度**：43,635 stars。MIT。組織維護（Vercel Labs）。v1.11.0（2026-12-14）。
- **Windows**：在 `win32` 上用 `junction`，target 是絕對路徑，其他平台用相對路徑的 symlink。建立失敗時回傳 false，改成複製（`symlinkFailed`，[installer.ts](https://github.com/vercel-labs/skills/blob/main/src/agents/installer.ts)，原始碼）。Junction 不需要管理員權限（[Git for Windows](https://gitforwindows.org/symbolic-links)）。已知問題：Windows 上會出現「Filename too long」（[issue #2613](https://github.com/vercel-labs/skills/issues/2613)，issue）。
- **安全**：
  - 預設收集匿名使用資料。`DISABLE_TELEMETRY=1` 或 `DO_NOT_TRACK=1` 會**同時**關掉 telemetry 和安全稽核請求。
  - `add`／`update`／`use` 時會顯示 skills.sh 對公開 GitHub skill 的稽核結果，可以用 `--bypass-audit` 跳過（[commands](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)）。
  - Skill 名稱有 path traversal 檢查（`UNSAFE_NAME_ERROR`，原始碼）。
  - 它會把第三方內容寫進 agent 自動載入的目錄。

### 3.3 ai-rulez（Goldziher/ai-rulez）

- **同步項目**：rules、context、skills、agents、commands、hooks、permissions、MCP。沒有提到 ignore（[README](https://github.com/Goldziher/ai-rulez)）。
- **方向**：以單向產生為主。`init --from auto`、`convert` 可以從既有檔案匯入，`migrate v5` 是版本升級用（[README](https://github.com/Goldziher/ai-rulez)）。
- **機制**：產生複本。來源是 `.ai-rulez/` 和 `.ai-rulez/config.toml`，用 `presets = [...]` 選工具。`claude` preset 產生的 `CLAUDE.md` 內容是 `@AGENTS.md` import。各 preset 共用的 `AGENTS.md` 和 `.agents/skills/` 必須逐位元組相同，否則 `generate` 會失敗。已有使用者自訂鍵的設定檔（`.claude/settings.json`、`.codex/config.toml`）會合併，不會覆蓋（[harnesses](https://goldziher.github.io/ai-rulez/harnesses/)）。另外有 `ai-rulez mcp --serve-skills`，用 MCP tool（`find_skill`／`load_skill`）在執行期提供 skill，不進原生 skill 目錄（[README](https://github.com/Goldziher/ai-rulez)）。
- **四個目標逐一核對**（[harnesses](https://goldziher.github.io/ai-rulez/harnesses/)）：

  | preset | instructions／rules | skills | agents | commands | MCP | hooks／permissions |
  |---|---|---|---|---|---|---|
  | `claude` | `CLAUDE.md`（`@AGENTS.md`）、`.claude/rules/<id>.md` | `.claude/skills/` | `.claude/agents/<id>.md` | 寫成 `.claude/skills/<id>/SKILL.md` | `.mcp.json` | `.claude/settings.json` |
  | `codex` | `AGENTS.md`（rules 內嵌） | `.agents/skills/` | `.codex/agents/<id>.toml` | 寫成 `.agents/skills/<id>/SKILL.md` | `.codex/config.toml` | `.codex/hooks.json`、`.codex/rules/ai-rulez.rules` |
  | `antigravity` | `AGENTS.md`、`.agents/rules/<id>.md` | `.agents/skills/` | `.agents/agents/<id>.md` | 寫成 `.agents/skills/<id>/SKILL.md` | `.agents/mcp_config.json` | `.agents/hooks.json`，沒有 permissions |
  | `copilot-cli` | `AGENTS.md`、`.github/instructions/<id>.instructions.md` | `.agents/skills/` | `.github/agents/<id>.agent.md` | 不產生 | `.github/mcp.json` | `.github/hooks/ai-rulez.json`、`.github/copilot/settings.json`（只有 WebFetch URL 規則） |

  `copilot` preset 是 VS Code 用的：`.vscode/mcp.json`、`.github/prompts/`。
- **成熟度**：186 stars。MIT。個人維護。v5.18.0（2026-12-05）。
- **Windows**：Scoop（`scoop bucket add goldziher https://github.com/Goldziher/scoop-bucket`），也可以用 npm、pipx、uv、`go install`（[README](https://github.com/Goldziher/ai-rulez)）。
- **安全**：lock 檔固定 remote includes 的版本。`validate`（AR 規則碼）、`scan --fail-on threat` 做 skill 靜態掃描。支援 Sigstore 簽章、SBOM（CycloneDX／SPDX）、in-toto／DSSE attestation（[README](https://github.com/Goldziher/ai-rulez)）。

### 3.4 skillshare（runkids/skillshare）

- **同步項目**：skills、agents、extras（rules、commands 等）、MCP、hooks。`skillshare sync --all` 涵蓋這些，plugin 要另外加 `--plugins`（[README](https://github.com/runkids/skillshare)）。
- **方向**：以單向為主，部分項目可以收回來源：`skillshare extras collect rules`、`plugin import`，MCP 可以匯入既有連線（[README](https://github.com/runkids/skillshare)）。
- **機制**：Linker。來源在 `~/.config/skillshare/{skills,agents,extras}/`，Windows 是 `%AppData%\skillshare\…`。專案模式用 `skillshare init -p`。跨機器的做法是把來源放進 git，新機器 `git clone` 後執行 `sync`（[README](https://github.com/runkids/skillshare)）。
- **四個目標逐一核對**（[internal/config/targets.yaml](https://github.com/runkids/skillshare/blob/main/internal/config/targets.yaml)，原始碼）：
  - `claude`：skills `~/.claude/skills`、`.claude/skills`。agents `~/.claude/agents`、`.claude/agents`。instructions `~/.claude/CLAUDE.md`、`CLAUDE.md`，設了 `import: true` 和 `project_fallback: AGENTS.md`。rules `~/.claude/rules`、`.claude/rules`。
  - `codex`：skills `~/.agents/skills`、`.agents/skills`，也掃 `~/.codex/skills`。instructions `~/.codex/AGENTS.md`、`AGENTS.md`。
  - `antigravity-cli`：skills 全域 `~/.gemini/antigravity-cli/skills`、專案 `.agents/skills`。instructions `~/.gemini/GEMINI.md`、`AGENTS.md`（與 `gemini` target 共用）。
  - `copilot`（別名 `github-copilot`）：skills `~/.copilot/skills`、`.github/skills`。agents `~/.copilot/agents`、`.github/agents`。instructions `~/.copilot/copilot-instructions.md`、`.github/copilot-instructions.md`。同一個 entry 同時對應 VS Code 和 Copilot CLI，註解分別提到兩者的 skill listing 行為，所以標 ◐。
- **成熟度**：3,712 stars。MIT。個人維護。v0.38.6（2026-12-11）。
- **Windows**：
  - 目錄用 NTFS junction，不需要管理員權限。檔案 symlink 需要 Developer Mode，沒有的話改複製。每個 target 可以用 `skillshare target <name> --mode copy` 改成複製模式（[README](https://github.com/runkids/skillshare)）。
  - 已知問題：junction 跨磁碟區搬移時會退化成 symlink（[issue #420](https://github.com/runkids/skillshare/issues/420)）。herdr panel 在 Windows 找不到 `sh`（[issue #922](https://github.com/runkids/skillshare/issues/922)）。
- **安全**：`skillshare audit`，install／update 時會自動掃描。安裝腳本是 `irm … install.ps1 | iex` 或 `curl … | sh`（[README](https://github.com/runkids/skillshare)）。

### 3.5 agentsync（dallay/agentsync）

- **同步項目**：rules（`AGENTS.md` 加上 `.agents/rules/`）、skills、MCP（定義在 `.agents/agentsync.toml`）、commands（`.agents/commands/`）、subagents（`.agents/agents/`）。**不同步 hooks**，README 說沒有 canonical 的 hooks 來源。會管理 `.gitignore`（[README](https://github.com/dallay/agentsync)）。
- **方向**：單向。
- **機制**：Linker。來源在 `.agents/`。agent 需要專屬路徑時才建 symlink，原生就讀 `.agents/skills/` 的 agent 不另外 link。MCP 是產生的檔案。取代既有檔案前會先備份。**只處理專案層級**，明確不碰 `~/.claude/` 等使用者設定（[README](https://github.com/dallay/agentsync)）。
- **四個目標逐一核對**（[README](https://github.com/dallay/agentsync)）：
  - Claude Code：`CLAUDE.md`、`.claude/rules/**/*.md`、`.claude/skills/`、`.claude/agents/`、`.claude/commands/`、`.mcp.json`。
  - Codex：`AGENTS.md`、`.agents/skills/` 直接用原生檔案。`.agents/agents/` 轉到 `.codex/agents/`。MCP 寫到 `.codex/config.toml`。
  - Antigravity CLI：原生的 `.agents/` 不動，MCP 寫到 `.agents/mcp_config.json`，全域的 `~/.gemini/config/mcp_config.json` 不改。
  - Copilot：**只支援 VS Code**（`.github/copilot-instructions.md`、`.github/instructions/`、`.github/agents/`、`.github/prompts/`、`.vscode/mcp.json`），不支援 Copilot CLI。
- **成熟度**：89 stars。MIT。組織帳號（dallay）。v1.54.0（2026-12-11）。
- **Windows**：需要 Developer Mode，或用系統管理員身分開終端機。WSL 不是必要的。文件沒有提到 junction 或改複製的退路（[Windows 指南](https://dallay.github.io/agentsync/guides/windows-symlink-setup/)，[issue #276](https://github.com/dallay/agentsync/issues/276)）。
- **安全**：MCP 還原快照存在 repo 外面，可能含有憑證，而且不會自動過期（[README](https://github.com/dallay/agentsync)）。

### 3.6 cc-switch（farion1231/cc-switch）

- **同步項目**：主要功能是切換 API provider（endpoint、key、model）。context 相關的部分：
  - MCP：統一面板，逐個工具切換是否同步。
  - Skills：從 skills.sh、GitHub 或 ZIP 安裝，可選 symlink、複製或自動，也可以選擇存放在 `~/.agents/skills`。
  - Prompts：**每個工具各自一套 prompt 庫**，啟用時寫進該工具的 `CLAUDE.md`／`AGENTS.md`／`GEMINI.md`／`copilot-instructions.md`。所以 prompts 不是單一來源，標 ◐。
  - 不處理 commands、subagents、hooks（[README](https://github.com/farion1231/cc-switch)）。
- **方向**：雙向。第一次啟動會自動匯入既有設定，MCP 有「Import Existing」。啟用 prompt 前會先把檔案原本的內容存回 prompt 庫（[README](https://github.com/farion1231/cc-switch)）。
- **機制**：Tauri 2 桌面程式。資料存在 `~/.cc-switch/cc-switch.db`（SQLite），裡面有 providers、MCP、prompts、Skills。改寫設定檔前會備份到 `backups/live-first-write/`。可以透過 WebDAV 或 S3 跨裝置同步（[README](https://github.com/farion1231/cc-switch)）。
- **四個目標逐一核對**（[README 功能表](https://github.com/farion1231/cc-switch)）：Claude Code（MCP ✓、Skills ✓、`CLAUDE.md`）、Codex（✓／✓／`AGENTS.md`）、Antigravity（✓／✓／`AGENTS.md`，README 說新啟動的 `agy` 立即生效）、GitHub Copilot CLI（✓／✓／`copilot-instructions.md`）。
- **成熟度**：161,164 stars。MIT。個人維護。v4.0.54（2026-12-13）。
- **Windows**：MSI、portable zip、ARM64 MSI，需要 Windows 10 以上。
- **安全**：
  - Routing 模式下，API 請求會經過本機的代理轉送（格式轉換、failover）。
  - README 開頭有大量第三方 API relay 贊助商。
  - 「Accounts」功能讓官方訂閱在官方客戶端以外使用，README 自己寫了「may violate the vendor's terms of service」。
  - API key 存在 SQLite DB，有沒有加密沒有說明（未驗證）。

### 3.7 add-mcp（neon-solutions/add-mcp，原 neondatabase/add-mcp）

- **同步項目**：只有 MCP。
- **方向**：一次性安裝，沒有中央 manifest。`add-mcp sync`／`unify` 會把各 agent 裡相同 URL 或 package 的 server 名稱統一。`~/.config/add-mcp/config.json` 只存搜尋用的 registry 清單（[README](https://github.com/neon-solutions/add-mcp)）。
- **機制**：直接寫進各 agent 的設定檔。
- **四個目標逐一核對**（[README](https://github.com/neon-solutions/add-mcp)）：

  | agent id | 專案 | 全域 |
  |---|---|---|
  | `claude-code` | `.mcp.json` | `~/.claude.json` |
  | `codex` | `.codex/config.toml` | `~/.codex/config.toml` |
  | `antigravity` | 沒有 | `~/.gemini/config/mcp_config.json` |
  | `github-copilot-cli` | `.mcp.json`（若已有 `.github/mcp.json` 就寫那裡） | `$COPILOT_HOME/mcp-config.json`（預設 `~/.copilot/mcp-config.json`） |

  另有一個獨立的 `vscode` target。README 說 Copilot CLI 不讀 `.vscode/mcp.json`。
- **成熟度**：340 stars。Apache-2.0。組織帳號。npm 最新 2.8.0，repo 最後 push 在 2026-12-12。
- **Windows**：文件沒有 Windows 說明，範例路徑都是 macOS 或 Unix 風格。
- **安全**：
  - `--auto-approve` 會跳過每次呼叫的確認，`--approve-tool` 可以限縮到指定 tool。
  - `--env`／`--header` 支援 `${VAR}` 佔位，避免把 secret 寫死。
  - `.mcp.json` 是 Claude Code 和 Copilot CLI 共用的，從其中一邊移除 server 時另一邊也會不見。
  - 寫入 Copilot 設定時會重寫成嚴格 JSON，原本的註解會消失（[README](https://github.com/neon-solutions/add-mcp)）。

### 3.8 ruler（intellectronica/ruler）

- **同步項目**：rules（把多個 Markdown 串接起來，每段標 `<!-- Source: ... -->`）、MCP、skills（直接複製）、subagents（轉成目標格式，Codex 是 TOML）。沒有 commands、hooks、ignore，但會在 `.gitignore` 寫入一個 `# START Ruler Generated Files` 區塊（[README](https://github.com/intellectronica/ruler)）。
- **方向**：單向。`ruler revert` 會從 `.bak` 還原原檔（[README](https://github.com/intellectronica/ruler)）。
- **機制**：產生複本。來源是 `.ruler/`（`AGENTS.md`、`ruler.toml`、`skills/`、`agents/`）。全域設定在 `$XDG_CONFIG_HOME/ruler`。nested 模式標為 experimental。
- **四個目標逐一核對**（[README](https://github.com/intellectronica/ruler)）：
  - `claude`：`CLAUDE.md`、`.mcp.json`、`.claude/skills/`、`.claude/agents/`。
  - `codex`：`AGENTS.md`、`.codex/config.toml`、`.agents/skills/`、`.codex/agents/*.toml`。
  - `copilot`：`AGENTS.md`、`.mcp.json`、`.github/skills/`、`.github/agents/`。沒有獨立的 Copilot CLI target，標 ◐。
  - `antigravity`：`.agent/rules/ruler.md`、`.agent/skills/`，沒有 MCP。Antigravity 官方文件已把 `.agent/rules/` 列為舊路徑，現行路徑是 `.agents/`（[Antigravity rules](https://antigravity.google/docs/rules)），標 ◐。
- **成熟度**：3,020 stars。MIT。個人維護。v0.3.46（2026-10-22），最後 push 在 2026-12-09。
- **Windows**：`ruler apply` 在重新命名原生 skills 時可能出現 EPERM（[issue #412](https://github.com/intellectronica/ruler/issues/412)）。rules 檔在 Windows 和 *nix 上產生的結果不同（[issue #60](https://github.com/intellectronica/ruler/issues/60)）。
- **安全**：README 說 ruler 不會在專案根目錄外寫 MCP 設定。範例把 `Authorization = "Bearer …"` 直接寫在 `ruler.toml`，沒有提醒不要 commit（[README](https://github.com/intellectronica/ruler)）。

### 3.9 agent-layer（conn-castle/agent-layer）

- **同步項目**：
  - instructions：產生 `AGENTS.md`、`.claude/CLAUDE.md`、`.github/copilot-instructions.md`。
  - skills：直接複製到 `.agents/skills/`、`.claude/skills/`。
  - MCP：`[[mcp.servers]]`。
  - 允許的指令前綴：`commands.allow`。這是 approval 用的，不是 slash command。
  - approvals 模式。
  - 只有一個選用的 Stop hook（chime）。
  - `.gitignore` 區塊。
  - 沒有提到 subagents（[README](https://github.com/conn-castle/agent-layer)）。
- **機制**：產生複本。`al sync` 只同步。`al claude` 等 wrapper 指令會先同步再啟動 client。
- **四個目標**：
  - Claude Code：`.claude/CLAUDE.md`、`.mcp.json`、`.claude/settings.json`。
  - Codex：`.codex/`。
  - Antigravity `agy`：`.agy/antigravity-cli/mcp_config.json`。README 自己寫「Antigravity MCP runtime registration 尚未觀察到」，標 ◐。
  - Copilot CLI：`.copilot/mcp-config.json`。
  - 不處理 Gemini CLI。
- **成熟度**：10 stars。MIT。組織帳號。v1.9.3（2026-12-12）。
- **Windows**：文件沒有說明，安裝方式只有 Homebrew 和 macOS／Linux 腳本。
- **安全**：secret 放在 `.agent-layer/.env`，只讀 `AL_` 開頭的變數。有 `yolo` 模式。README 說沒有 telemetry。

### 3.10 block/ai-rules

- **同步項目**：rules、MCP、commands、skills。沒有 hooks、subagents、ignore（[README](https://github.com/block/ai-rules)）。
- **機制**：產生檔案加 symlink 的混合做法。
  - Standard Mode：把所有規則串成 `ai-rules/.generated-ai-rules/ai-rules-generated-AGENTS.md`，各 agent 的 `CLAUDE.md`／`AGENTS.md`／`GEMINI.md` 是指向這個檔案的 **symlink**。
  - Symlink Mode：各 agent 的檔案直接 symlink 到 `ai-rules/AGENTS.md`（[rule-format](https://github.com/block/ai-rules/blob/main/docs/rule-format.md)）。
  - Skills 用 symlink 掛上去，例如 `.claude/skills/ai-rules-generated-<name>` → `../../ai-rules/skills/<name>`，Codex 掛在 `.codex/skills/…`（[commands-and-skills](https://github.com/block/ai-rules/blob/main/docs/commands-and-skills.md)）。
- **四個目標**（[agents.md](https://github.com/block/ai-rules/blob/main/docs/agents.md)）：
  - Claude Code：`CLAUDE.md`，MCP 寫 `.mcp.json`，commands 寫 `.claude/commands/ai-rules/*.md`。
  - Codex：`AGENTS.md`，MCP 寫 `.codex/config.toml`，可以用 `ai-rules/codex-config.toml` overlay。
  - Copilot：只寫 `AGENTS.md`，沒有 MCP，也沒區分 CLI 和 VS Code。
  - 沒有 Antigravity。
- **成熟度**：148 stars。Apache-2.0。組織維護（Block）。v1.7.0（2026-05-11），最後 push 在 2026-12-10。
- **Windows**：文件沒有提到。用 bash 腳本安裝到 `~/.local/bin`，而且大量依賴 symlink。

### 3.11 mcpm.sh（pathintegral-institute/mcpm.sh）

- **同步項目**：只有 MCP。Server 先安裝到一份全域設定，再用 profile 分組，最後 `mcpm client edit <client>` 選擇要套用到哪個 client（[README](https://github.com/pathintegral-institute/mcpm.sh)）。
- **機制**：Runtime lookup。寫進 client 設定的 entry 是呼叫 `mcpm … profile <name>`。Claude Code 的設定檔是 `~/.claude.json`（[claude_code.py](https://github.com/pathintegral-institute/mcpm.sh/blob/main/src/mcpm/clients/managers/claude_code.py)，原始碼）。
- **四個目標**：client managers 目錄有 `claude_code.py`、`codex_cli.py`、`gemini_cli.py`、`vscode.py`，**沒有 Copilot CLI，也沒有 Antigravity**（[managers](https://github.com/pathintegral-institute/mcpm.sh/tree/main/src/mcpm/clients/managers)，原始碼）。
- **成熟度**：1,032 stars。MIT。組織維護。v2.16.0（2026-11-25）。
- **Windows**：README 沒有提到，主要安裝方式是 `curl … | bash`。
- **安全**：`mcpm share` 透過 tunnel 對外分享，README 沒寫驗證方式。`--host 0.0.0.0` 會把 server 暴露到網路上。範例把 `API_KEY` 放在命令列參數裡（[README](https://github.com/pathintegral-institute/mcpm.sh)）。

### 3.12 openskills（numman-ali/openskills），活動已偏低

- **機制**：`openskills sync` 把 `<available_skills>` XML 寫進 `AGENTS.md`，agent 執行時呼叫 `npx openskills read <name>` 取得 skill 內容。安裝目錄：預設 `./.claude/skills`，`--universal` 是 `./.agent/skills`，`--global` 是 `~/.claude/skills`。它用的是單數的 `.agent`，跟目前主流的 `.agents/skills` 不同（[README](https://github.com/numman-ali/openskills)）。
- **四個目標**：README 只寫了 Claude Code 和 Codex 的名字，沒有提 Antigravity 或 Copilot。
- **成熟度**：10,833 stars。GitHub 顯示 license 為 NOASSERTION，README 寫 Apache 2.0。最後 release 是 v1.5.0（2026-01-17），最後 push 是 2026-01-18，**將近 11 個月沒有更新**。

### 3.13 其他 2026 新進者（只取得 metadata，README 沒有逐一讀；功能描述來自搜尋摘要，標「第三方／未驗證」）

| repo | stars | license | 最新 release／commit | 搜尋摘要（未驗證） |
|---|---|---|---|---|
| yelmuratoff/agent_sync，已改名為 **exuno** | 21 | GPL-3.0 | 0.52.0（2026-12-12） | 從 `.ai/src/` 產生 13 個工具的設定，包含 Claude Code、Codex、Copilot、Antigravity |
| yiftahb/agsync | 11 | MIT | v1.8.1（2026-09-27） | 未讀 |
| lehidalgo/codi | 5 | MIT | v2.14.2（2026-04-30） | 未讀 |
| lidge-jun/agent-sync | 4 | — | commit 2026-06-01 | 用 `~/.agent-sync/mcp.json` 寫進各 CLI，並把 skills symlink 過去 |
| dhvcc/code-agnostic | 3 | GPL-3.0 | v0.3.11，commit 2026-08-13 | 以 `~/.config/code-agnostic/` 為中心 |
| xjeway/mcp-manager | 24 | — | commit 2026-11-08 | MCP 桌面管理器 |

---

## 4. 手動手法（不裝工具）

### 4.1 讓 `AGENTS.md` 當唯一的專案 instructions

- **Codex**：每個目錄依序找 `AGENTS.override.md` → `AGENTS.md` → `project_doc_fallback_filenames`，一個目錄最多採用一個檔案。合計上限 `project_doc_max_bytes`，預設 32 KiB。全域檔是 `~/.codex/AGENTS.md`（`CODEX_HOME`）（[文件](https://learn.chatgpt.com/docs/agent-configuration/agents-md.md)）。
- **Claude Code**：v2.1.277 起原生讀 `AGENTS.md`，但預設值 `claude-md-or-agents-md` 的規則是：工作目錄或上層只要有 `CLAUDE.md`、`.claude/CLAUDE.md` 或 `CLAUDE.local.md`，就**不讀** `AGENTS.md`。設成 `claude-md-and-agents-md` 會兩者都讀，而且同一份 `AGENTS.md` 不會重複載入。這個設定只能透過 `/config` 或使用者／managed settings 的 `pluginConfigs`（`cc-plugin-agents-md@builtin`）調整，專案設定檔裡寫了會被忽略（[文件](https://code.claude.com/docs/en/memory)）。
- **Copilot CLI**：在標準位置讀 `AGENTS.md`、`CLAUDE.md`、`.claude/CLAUDE.md`、`GEMINI.md`、`.github/copilot-instructions.md`、`.github/instructions/*.instructions.md`。使用者層級是 `~/.copilot/copilot-instructions.md`。可以用 `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 加入額外目錄（[文件](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)）。
- **Antigravity**：讀 `AGENTS.md` 或 `GEMINI.md`、`.agents/AGENTS.md`、`.agents/rules/*.md`（舊路徑 `.agent/rules/` 也讀）。全域是 `~/.gemini/AGENTS.md`、`~/.gemini/GEMINI.md`、`~/.gemini/config/rules/*.md`。每個檔案超過 24,000 bytes 會截斷，always-on 和全域 rules 共用 20,000 token 預算（[文件](https://antigravity.google/docs/rules)）。
- **結論**：專案層級放一個 `AGENTS.md` 就能涵蓋四個工具。**使用者層級**的四個路徑各不相同（`~/.claude/CLAUDE.md`、`~/.codex/AGENTS.md`、`~/.copilot/copilot-instructions.md`、`~/.gemini/AGENTS.md`），仍然需要同步工具、symlink 或 dotfile 管理器。

### 4.2 在 `CLAUDE.md` 裡寫 `@AGENTS.md` import

- 官方做法：在 `CLAUDE.md` 寫一行 `@AGENTS.md`，下面再補 Claude 專用的內容。相對路徑以「寫 import 的那個檔案」為基準解析，遞迴最多 4 層。專案檔 import 到工作目錄以外的檔案時，第一次會跳出核准對話框。使用者層級的 `~/.claude/CLAUDE.md` import 不會跳對話框（[文件](https://code.claude.com/docs/en/memory)）。
- 適用時機：專案需要 Claude 專用內容；設定成 `claude-md` 模式；或某些 session 無法原生讀 `AGENTS.md`（v2.1.281 以前，Bedrock 或關閉 telemetry 的 session）（[文件](https://code.claude.com/docs/en/memory)）。
- Windows：完全不依賴檔案系統功能，是 Claude 官方在 Windows 上建議的做法。
- 副作用：
  - Copilot CLI 也會讀 `CLAUDE.md`。它會不會展開 `@AGENTS.md`，還是只看到一行字面文字，**未驗證**。
    - 彙整階段補充（2026-12-14，文件）：官方文件說 Copilot CLI 會展開 `CLAUDE.md`、`AGENTS.md`、`.github/copilot-instructions.md` 內的 `@相對路徑`。文件也說內容完全相同的指令檔會被去重。展開後的 `CLAUDE.md` 和 `AGENTS.md` 算不算「完全相同」，文件沒有寫。沒有實測。見 [04-copilot-cli.md](04-copilot-cli.md) §2.2、§2.3 與 [09-local-verification.md](09-local-verification.md) §7.2。
  - 彙整階段補充（本機實測）：Claude Code 的 `@path`、`agy` 的 `@[label](path)` 互不相容，Codex 兩種都不展開。同一個 `AGENTS.md` 內的引用行，在三個工具得到三種結果。見 09 §3。
  - Antigravity 的 `@filename` 不會內嵌檔案內容，要用 `@[label](path)` 才會（[文件](https://antigravity.google/docs/rules)）。所以不能把 Claude 的 import 寫法直接搬到 `GEMINI.md`。

### 4.3 symlink：`CLAUDE.md → AGENTS.md`，以及 `.claude/rules/` symlink

- Claude 官方列出的限制（[文件](https://code.claude.com/docs/en/memory)）：
  - Edit／Write 工具拒絕透過 symlink 寫入，會改去編輯 target。
  - **Windows 上要建立 symlink，需要管理員權限或 Developer Mode。** Git 在沒有開 `core.symlinks` 的情況下，會把 commit 進去的 symlink checkout 成一般文字檔，結果是只有一行的 `CLAUDE.md`。文件建議 Windows 使用者改用 `@AGENTS.md`。
- `.claude/rules/` 支援 symlink，可以把一組共用規則掛進多個專案。target 在工作目錄外時，視同 external import，要先核准。指向 UNC 等網路路徑的 symlink 不會被跟隨（`\\wsl$` 例外）（[文件](https://code.claude.com/docs/en/memory)）。
- Windows 細節：
  - Git for Windows **預設關閉 symlink**。要啟用就用 `core.symlinks=true` 或 `git clone -c core.symlinks=true <URL>`（[Git for Windows](https://gitforwindows.org/symbolic-links)）。
  - 建立 symlink 需要 `SeCreateSymbolicLinkPrivilege`，預設只有 Administrators 有。開啟 Developer Mode 後可以不提權建立（[Git for Windows](https://gitforwindows.org/symbolic-links)）。API 層對應的是 `SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE`，前提是 Developer Mode 已開啟（[CreateSymbolicLinkW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createsymboliclinkw)）。
  - 開 Developer Mode 本身需要管理員權限，組織管理的裝置可能被停用。Windows 11 25H2 起的位置是「系統 > 進階 > 開發人員專用」（[Microsoft Learn](https://learn.microsoft.com/en-us/windows/advanced-settings/developer-mode)）。
  - Git Bash 裡的 `ln -s` 預設是**複製**，不是建立 symlink（[Git for Windows](https://gitforwindows.org/symbolic-links)）。
  - Junction（`mklink /j`）一般使用者就能建立，但只能用在目錄（[Git for Windows](https://gitforwindows.org/symbolic-links)）。所以 skills 目錄可以用 junction，`CLAUDE.md` 這種單一檔案不行。
  - 彙整階段補充（本機實測，2026-12-14）：這台機器不提權可以建立 junction，不能建立檔案 symlink。junction 的載入結果分兩種情況。Copilot CLI 沒有測。見 [09-local-verification.md](09-local-verification.md) §4、§6.1。
    - 整個 skills 目錄是 junction（例如 `.claude/skills` 指向 `.agents/skills`）：Claude Code 2.1.346、Codex 0.177.4、`agy` 1.5.30 都會載入。
    - 目錄內的單一 skill 資料夾是 junction：Claude Code 與 Codex 會載入，`agy` 不會列出。
    - 這個結果影響以「每個 skill 一個連結」運作的工具：連結建立成功，不代表 `agy` 讀得到。本檔 §3.2 記載 `skills` CLI 把 Antigravity 當成直接讀 `.agents/skills/` 的工具，那種情況不經過單一 skill 的連結。
- 跟 Copilot CLI 的互動：Copilot CLI 同時讀 `AGENTS.md` 和 `CLAUDE.md`，symlink 之後內容會不會被載入兩次，**未驗證**。

### 4.4 Codex `project_doc_fallback_filenames`

- 設定在 `~/.codex/config.toml`，例如 `project_doc_fallback_filenames = ["TEAM_GUIDE.md", ".agents.md"]`。不在清單裡的檔名不會被當成 instructions（[文件](https://learn.chatgpt.com/docs/agent-configuration/agents-md.md)）。
- 用途：讓 Codex 在某個目錄沒有 `AGENTS.md` 時，改讀另一個檔名。把 `CLAUDE.md` 放進清單，就能讓 Codex 讀 Claude 的檔案。這是根據文件規則的**推論**，文件範例本身沒有用 `CLAUDE.md`。
- 限制：這是每台機器上的使用者設定，不會跟著 repo 走。一個目錄只取一個檔案，`AGENTS.md` 存在時就不會讀 fallback。純設定、沒有檔案系統依賴，Windows 沒有問題。
- 現在四個工具都讀 `AGENTS.md`，這個鍵比較適合「既有 repo 只有 `CLAUDE.md`、又不想改 repo」的情況。

### 4.5 dotfile 管理器（使用者層級設定）

- **chezmoi**：預設把目標寫成一般檔案（複本）。設 `mode = "symlink"` 後，`chezmoi apply` 對一般檔案改建 symlink，指回來源目錄，但加密、可執行、private、template 檔案除外。`mode` 鍵本身已在[設定參考](https://www.chezmoi.io/reference/configuration-file/variables/)查證；排除條件和「Windows 用預設複本模式即可」這兩點來自搜尋摘要，原文頁 [FAQ design](https://chezmoi.io/user-guide/frequently-asked-questions/design)、[Windows 指南](https://chezmoi.io/user-guide/machines/windows) 沒有打開（第三方／未驗證）。適合管理 `~/.claude/`、`~/.codex/`、`~/.copilot/`、`~/.gemini/` 底下手寫的檔案。
- **注意**：有些使用者層級的檔案也會被工具本身寫入。例如 rulesync 文件提到 `~/.codex/config.toml` 的 `mcp_servers` 也會被 Codex desktop app 寫入（[global-mode](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/global-mode.md)，第三方）。用 dotfile 管理器整份覆蓋這類檔案，會把工具寫進去的內容蓋掉。
- **GNU stow**：用 symlink 建立連結，Windows 原生支援度這次沒有查證（未確認）。

### 4.6 共用 git repo／submodule（團隊規則）

有一級來源支援的組合方式：
- Claude Code 可以讓 `.claude/rules/` symlink 到共用規則目錄，也可以 `@~/…` import 家目錄的檔案（[文件](https://code.claude.com/docs/en/memory)）。
- Copilot CLI 可以用 `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` 指向額外目錄（[文件](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)）。
- ai-rulez 的 remote includes 有 lock 固定版本（[README](https://github.com/Goldziher/ai-rulez)）。
- rulesync 的 declarative sources 用 `rulesync install` 抓到 `.rulesync/*/.curated/`（[declarative-sources](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/declarative-sources.md)）。
- `skills` CLI 的專案 `skills-lock.json` 要 commit，搭配 `--frozen-lockfile` 使用（[README](https://github.com/vercel-labs/skills)）。

用 git submodule 承載規則時，submodule 內的 symlink 同樣受 4.3 的 `core.symlinks` 限制。這點是推論，沒有找到專門的文件。

### 4.7 Plugin marketplace 當分發管道

- **Copilot CLI** 的 marketplace manifest 放在 `.github/plugin/marketplace.json`，**也會查 `.claude-plugin/`**。plugin manifest 依序找 `.plugin/plugin.json`、`plugin.json`、`.github/plugin/plugin.json`、`.claude-plugin/plugin.json`。認得 Agent Plugins（Open Plugin Spec）v1.0.0／v1.1.0 的 `$schema`。plugin 可以包含 agents、skills、hooks、MCP、LSP、commands。指令是 `copilot plugin install`、`copilot plugin marketplace add`（[CLI plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference)）。
- **rulesync** 可以從同一份 `.rulesync/` 產生多種 plugin 目錄，各自支援的功能不同（[plugin-packaging](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/plugin-packaging.md)）：
  - `claudecode-plugin`：mcp、commands、subagents、skills、hooks。
  - `codexcli-plugin`：mcp、skills、hooks。
  - `copilotcli-plugin`：mcp、commands、subagents、skills、hooks。
  - `antigravity-plugin`：rules、mcp、subagents、skills、hooks。

  rulesync 文件還描述了另外兩個工具的 manifest 要求（第三方）：Antigravity 要在根目錄有 `plugin.json`，Codex 是帶 Agent Plugins `$schema` 加 `com.openai` extension 的 `plugin.json`。
- 這種做法的特性：使用者端由各工具自己的 plugin 機制安裝，版本和更新也交給 marketplace 處理。缺點是四個工具的 plugin 能放的元件不一樣，例如 Codex plugin 不帶 commands 和 subagents。各工具的原生 plugin 規格見 `05-open-standards.md`。

---

## 5. 未涵蓋

截至 2026-12-14，查到的工具都沒有做到下列項目：

- **ignore 檔無法一次同步到四個工具。** rulesync 只對 `claudecode`、`antigravity-cli` 產生 ignore，`codexcli`、`copilotcli` 欄位是空的（[supported-tools](https://github.com/dyoshikawa/rulesync/blob/main/docs/reference/supported-tools.md)）。其他工具只處理 `.gitignore`。
- **Copilot CLI 的 slash commands。** rulesync 的 `copilotcli` 和 ai-rulez 的 `copilot-cli` 都不產生 commands。
- **Copilot CLI 的完整 permissions。** 只能對應 webfetch URL 清單（rulesync、ai-rulez）。
- **使用者層級與專案層級混合的單一來源。** agentsync 只做專案層級。ruler 不寫專案外的 MCP。rulesync 要另外開一個 global 來源目錄。沒有工具能讓「同一份來源同時合併到兩種範圍」。
- **auto memory、learned notes。** rulesync 明確表示 `.codex/memories/` 是另一套 auto-memory 系統，不在管理範圍內（[file-formats](https://github.com/dyoshikawa/rulesync/blob/main/docs/reference/file-formats.md)）。其他工具也沒有處理 Claude 的 auto memory。
- **trust 和核准狀態。** Claude 的 external import 核准、Codex 的 trusted project、Copilot CLI 的資料夾信任、Antigravity 的 trust 設定都沒有工具同步。agent-layer 只提醒 `.agy/antigravity-cli/settings.json` 不要刪。
- **secret。** 各工具都只用 `${VAR}` 或 `.env` 迴避，沒有跨工具的 secret store。
- **hooks 的語意對齊。** rulesync 有 hook 事件對照表（[file-formats](https://github.com/dyoshikawa/rulesync/blob/main/docs/reference/file-formats.md)），但各工具的事件集合不同，只能取交集。agentsync 直接不同步 hooks。

---

## 6. 已淘汰或無法取得（已查過，略過）

- **vibe-rules**（FutureExcited/vibe-rules）：最後 push 2025-08-21，沒有 release。
- **rulebook-ai**（botingw/rulebook-ai）：最後 push 2025-10-03，沒有 release。
- **dotagent**（johnlindquist/dotagent）：最後 release v2.10.0（2025-10-27），最後 commit 2026-04-14，視為低活躍。
- **MCP Linker**（milisp/mcp-linker）：repo 和帳號都回 404，只剩 jsDelivr 快取的 README。
- **zacczakk/acsync**：404。
- **JoshuaShunk/Harbor**：2 stars，最後 commit 2026-03-28。
- **ngxtm/skill-rule**：0 stars，最後 commit 2026-02-02。

---

## 7. 未確認／待查

1. **Antigravity 全域 skills 路徑的說法衝突。**
   - `skills` CLI 原始碼註解說 agy 不在 workspace 外讀 `~/.agents/skills`，只讀 `~/.gemini/config/skills`。
   - rulesync 和 skillshare 說 CLI 另有 `~/.gemini/antigravity-cli/skills/`。
   - `03-antigravity-agy.md` 記錄 CLI v1.5.16 起會讀 `~/.agents/skills/`。

   **已解決（彙整階段，本機實測）**：`agy changelog` 的 1.5.16 條目寫明新增 `~/.agents/skills` 的探索，同名時 `~/.gemini` 內的 skill 優先。所以 `agy` CLI 1.5.16 以上會讀 `~/.agents/skills/`，`skills` CLI 的註解已過時。`~/.gemini/antigravity-cli/skills/` 這個路徑另見 `03-antigravity-agy.md` §3.1。
2. **Antigravity 專案層級 MCP 路徑的說法不一。** ai-rulez 和 agentsync 寫 `.agents/mcp_config.json`。agent-layer 寫 `.agy/antigravity-cli/mcp_config.json`，並說「尚未觀察到註冊」。add-mcp 說沒有專案路徑。`03` 篇引用的官方文件是 `.agents/mcp_config.json`。
   **已解決（彙整階段，文件）**：2026-12-14 重新抓取官方 [MCP 頁](https://antigravity.google/docs/mcp)，原文是「Workspace configuration: `<workspace>/.agents/mcp_config.json`」。沒有實測。
3. **Copilot CLI 同時讀 `AGENTS.md` 和 `CLAUDE.md` 時。** symlink 或 `@AGENTS.md` 的內容會不會重複載入，`@` 會不會被展開，都沒有實測。
   **部分解決（彙整階段，文件）**：官方文件說 `@相對路徑` 會被展開，內容完全相同的指令檔會被去重。仍然沒有實測，因為這台機器沒有安裝 Copilot CLI。見 [09-local-verification.md](09-local-verification.md) §7.2。
4. **`skills` CLI 對 Copilot 的處理。** 它把 Copilot 的全域 skills 視為 `~/.agents/skills`。這要靠 Copilot CLI 真的讀 `~/.agents/skills`，本篇只引用到 skillshare 的 `also_scans`（第三方），請對照 `04-copilot-cli.md`。
5. **block/ai-rules 的 Codex skills 路徑。** 寫在 `.codex/skills/`，但 `02` 篇記錄 `~/.codex/skills` 已 deprecated、現行是 `.agents/skills`。專案層級的 `.codex/skills` 是否仍被讀取，`02` 篇標為「僅見於原始碼」。
6. **cc-switch 的 API key 和雲端同步。** DB 裡的 API key 是否加密，WebDAV／S3 同步會不會帶出 key，都沒有查證。
7. **GNU stow 在 Windows 的行為**沒有查證。chezmoi 的 symlink 模式在 Windows 的權限需求也只有第三方說法。
8. **add-mcp 在 Windows 上的實際寫入路徑**（例如 `%USERPROFILE%\.copilot\mcp-config.json`）文件沒寫，沒有實測。
9. **mcpm 的 `codex_cli.py`** 寫哪個檔案、用什麼格式，沒有讀。
10. **3.13 列出的新進者**都沒有讀 README，功能描述是搜尋摘要。

---

## 8. 來源

工具 repo 與文件
- rulesync：[README](https://github.com/dyoshikawa/rulesync)、[supported-tools](https://github.com/dyoshikawa/rulesync/blob/main/docs/reference/supported-tools.md)、[file-formats](https://github.com/dyoshikawa/rulesync/blob/main/docs/reference/file-formats.md)、[global-mode](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/global-mode.md)、[simulated-features](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/simulated-features.md)、[installation](https://github.com/dyoshikawa/rulesync/blob/main/docs/getting-started/installation.md)、[declarative-sources](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/declarative-sources.md)、[plugin-packaging](https://github.com/dyoshikawa/rulesync/blob/main/docs/guide/plugin-packaging.md)、[issue #4089](https://github.com/dyoshikawa/rulesync/issues/4089)
- vercel-labs/skills：[README](https://github.com/vercel-labs/skills)、[docs/agents.md](https://github.com/vercel-labs/skills/blob/main/docs/agents.md)、[docs/commands.md](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)、[src/agents/definitions.ts](https://github.com/vercel-labs/skills/blob/main/src/agents/definitions.ts)、[src/agents/installer.ts](https://github.com/vercel-labs/skills/blob/main/src/agents/installer.ts)、[src/lock/global.ts](https://github.com/vercel-labs/skills/blob/main/src/lock/global.ts)、[issue #2613](https://github.com/vercel-labs/skills/issues/2613)
- ai-rulez：[README](https://github.com/Goldziher/ai-rulez)、[harnesses](https://goldziher.github.io/ai-rulez/harnesses/)、[docs 首頁](https://goldziher.github.io/ai-rulez/)
- skillshare：[README](https://github.com/runkids/skillshare)、[targets.yaml](https://github.com/runkids/skillshare/blob/main/internal/config/targets.yaml)、[issue #420](https://github.com/runkids/skillshare/issues/420)、[issue #922](https://github.com/runkids/skillshare/issues/922)
- agentsync：[README](https://github.com/dallay/agentsync)、[Windows symlink setup](https://dallay.github.io/agentsync/guides/windows-symlink-setup/)、[issue #276](https://github.com/dallay/agentsync/issues/276)
- cc-switch：[README](https://github.com/farion1231/cc-switch)
- add-mcp：[README](https://github.com/neon-solutions/add-mcp)、[npm](https://registry.npmjs.org/add-mcp/latest)
- ruler：[README](https://github.com/intellectronica/ruler)、[issue #412](https://github.com/intellectronica/ruler/issues/412)、[issue #60](https://github.com/intellectronica/ruler/issues/60)
- agent-layer：[README](https://github.com/conn-castle/agent-layer)
- block/ai-rules：[README](https://github.com/block/ai-rules)、[agents.md](https://github.com/block/ai-rules/blob/main/docs/agents.md)、[rule-format.md](https://github.com/block/ai-rules/blob/main/docs/rule-format.md)、[commands-and-skills.md](https://github.com/block/ai-rules/blob/main/docs/commands-and-skills.md)、[mcp.md](https://github.com/block/ai-rules/blob/main/docs/mcp.md)
- mcpm.sh：[README](https://github.com/pathintegral-institute/mcpm.sh)、[clients/managers](https://github.com/pathintegral-institute/mcpm.sh/tree/main/src/mcpm/clients/managers)、[claude_code.py](https://github.com/pathintegral-institute/mcpm.sh/blob/main/src/mcpm/clients/managers/claude_code.py)
- openskills：[README](https://github.com/numman-ali/openskills)
- 新進者（只取 metadata）：[exuno](https://github.com/yelmuratoff/exuno)、[agsync](https://github.com/yiftahb/agsync)、[codi](https://github.com/lehidalgo/codi)、[lidge-jun/agent-sync](https://github.com/lidge-jun/agent-sync)、[code-agnostic](https://github.com/dhvcc/code-agnostic)、[mcp-manager](https://github.com/xjeway/mcp-manager)
- 已淘汰：[vibe-rules](https://github.com/FutureExcited/vibe-rules)、[rulebook-ai](https://github.com/botingw/rulebook-ai)、[dotagent](https://github.com/johnlindquist/dotagent)

官方文件
- Claude Code memory、`AGENTS.md`、import、symlink：<https://code.claude.com/docs/en/memory>
- Codex `AGENTS.md`、`project_doc_fallback_filenames`：<https://learn.chatgpt.com/docs/agent-configuration/agents-md.md>
- Copilot CLI custom instructions：<https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions>
- Copilot CLI plugin reference：<https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference>
- Antigravity rules：<https://antigravity.google/docs/rules>
- Git for Windows symbolic links：<https://gitforwindows.org/symbolic-links>
- CreateSymbolicLinkW：<https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createsymboliclinkw>
- Windows Developer Mode：<https://learn.microsoft.com/en-us/windows/advanced-settings/developer-mode>
- chezmoi：<https://www.chezmoi.io/reference/configuration-file/variables/>、<https://chezmoi.io/user-guide/frequently-asked-questions/design>、<https://chezmoi.io/user-guide/machines/windows>

成熟度資料：GitHub REST API `repos/{owner}/{repo}`、`releases`（2026-12-14 擷取）；API 額度用完後的幾筆改由 repo HTML 內嵌的 `stargazerCount`、`license.spdxId`、`isOrgOwned`、`commits.atom` 讀取。

本機實測：`~/.agents/.skill-lock.json` 的欄位結構、`~/.agents/skills/` 的目錄數量，以及各 agent skills 目錄裡有沒有 symlink 或 junction（2026-12-14，Windows 11、Git Bash，用 `find -type l` 和 `cmd /c dir /AL`）。
