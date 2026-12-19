# 23 Linux（WSL）上 Claude Code、Codex CLI、Copilot CLI 的讀檔實測

- 日期：2026-12-19（時間都是 UTC+8，測試在 20:59 到 21:13 之間執行）
- 執行者：實測 subagent（由主 agent 委派）
- 抽查：主 agent 對照原始紀錄核對了 7 組案例：c1-rel、c2-dot-rel、c5a 到 c5e、x2、x4、x6（5 種鍵）、g3。結果都和本檔相符。其餘案例沒有逐一核對。
- 目的：回答 `20` §7 中可以在 Linux 測的項目，並確認 `22` 的觀察方法在 Linux 是否可行。
  - Claude Code：skill 資料夾的 symlink、`~/.claude` 本身是 symlink、只有 `AGENTS.md` 的專案、檔名大小寫、`XDG_CONFIG_HOME`、`CLAUDE_CONFIG_DIR`。
  - Codex CLI：skill 的 symlink、`SKILL.md` 本身是 symlink、檔名大小寫、`CODEX_HOME=''`、`CODEX_HOME` 的其他寫法、信任表的鍵與 symlink。
  - Copilot CLI：家目錄的檔案、skill 的 symlink 與大小寫、`COPILOT_HOME`。
  - 共通：WSL 內的工具讀哪個家目錄。
- 方法摘要：在 WSL2 的 `Ubuntu-24.04` 執行。三個工具用 npm 裝進 `/tmp` 底下的暫存資料夾，沒有用 WSL 裡已安裝的版本。每次啟動工具都用 `env -i` 的乾淨環境，家目錄與暫存資料夾指向假的資料夾。測試腳本在只有 loopback 的網路 namespace 裡執行，再加上 `22` 的紀錄用 proxy。沒有登入，沒有設定 API key，沒有呼叫模型。

## 0. 重點

1. **三個工具在 Linux 都跟隨 skill 資料夾的 symlink，相對路徑與絕對路徑都可以（實測）。**
   - Claude Code：專案的 `.claude/skills` → `../.agents/skills`，以及使用者層的 `~/.claude/skills/<name>` → `../../.agents/skills/<name>`，都會列出。
   - Codex：單一 skill 的連結與整個 skills 資料夾的連結，專案層與使用者層都會列出。
   - Copilot CLI：專案層的單一 skill 連結（相對、絕對）、整個 `.agents/skills` 的連結，以及使用者層的單一 skill 相對連結，都會列出。
   - 這個專案的配置（`AGENTS.md`、`.agents/skills`、`.claude/skills` 連結、`~/.agents/skills` 加 `~/.claude/skills/<name>` 連結）在 Linux 對三個工具都有效（§6.2）。
2. **`~/.claude` 本身是 symlink（dotfiles 的做法）時，Claude Code 照作業系統的解析讀 skill（實測）。** 相對連結必須以真實資料夾為準計算。以字面路徑 `~/.claude/skills` 計算的相對連結，在作業系統層是斷的，Claude Code 也不列出。
3. **Codex 不列出 `SKILL.md` 本身是 symlink 檔的 skill（實測）。** 和 `20` §3.3 的原始碼推論一致。作業系統讀得到這些檔。
4. **檔名大小寫：三個工具在 Linux 都只認完全相同的檔名（實測）。** `skill.md` 三個工具都不算 skill。專案的 `agents.md`，Claude Code 與 Codex 都不讀（Copilot CLI 沒有測）。Claude Code 的 `~/.claude/claude.md`、Codex 的 `~/.codex/agents.md` 也不讀。
5. **Claude Code 2.1.353 不看 `XDG_CONFIG_HOME`，也不看 `~/.config/claude`（實測）。** 5 種組合都沒有讀 XDG 的位置，有 `~/.claude` 時只讀它；`auth status` 的 `configDirectory` 都是 `<假 home>/.claude`。`20` §2.2 的疑點（1.0.28 的 changelog）在現行版本沒有作用。
6. **`CLAUDE_CONFIG_DIR`、`CODEX_HOME`、`COPILOT_HOME` 的行為和 Windows 相同（實測，版本見 §1）。**
   - 3 個變數都不展開 `~`，以 `~` 開頭的值都當成目前資料夾底下的相對路徑。
   - Codex 遇到不存在的資料夾會啟動失敗。Claude Code（`~` 的案例）與 Copilot CLI 會直接建立該資料夾。
   - **`CODEX_HOME=''`（空字串）時，Codex 退回 `<假 home>/.codex`（實測）。** 這一項 Windows 沒辦法測。
7. **Codex 信任表的鍵：用真實路徑時，從 symlink 路徑啟動也算信任。用 symlink 路徑時，從哪裡啟動都不算（實測）。**
   - 後者和 Windows 的 junction 不同。Windows 上，鍵是 junction 路徑、又從 junction 路徑啟動時，算信任。
   - 原因（推論）：從 symlink 路徑啟動時，Claude Code 與 Codex 回報的目前資料夾都是真實路徑（實測）。它們用的是作業系統解析後的目前資料夾，不看 `PWD`，所以 Codex 查表時拿不到連結路徑。
8. **WSL 內的三個工具都讀 Linux 的 `$HOME`（實測）。** 假 home 的探針都被讀到。工具的輸出與狀態檔裡，沒有任何一個提到 `/mnt/`，也沒有提到真的家目錄路徑。
9. **`22` 的觀察方法在 Linux 都可行（實測）。** 要注意的地方：
   - `PATH` 要換成只有 Linux 的路徑（WSL 的 `PATH` 有 74 個 `/mnt/` 路徑）。
   - WSL 沒有 `jq`，改用 `python3` 判讀。
   - 和 Windows 一樣，`codex debug prompt-input` 每次都會嘗試 `CONNECT api.openai.com:443`，被 proxy 擋下。
   - `codex -C <資料夾> mcp list` 不採用 `-C`，要用 `cd` 切換資料夾。
10. **真的家目錄：WSL 的家目錄在測試前後完全相同（實測）。** Windows 的 `~/.claude.json`、`~/.claude/backups`、`~/.codex`、`~/.gemini/antigravity-cli` 有變動，判斷是同時執行的其他程序造成的，不是本測試（推論，依據見 §9）。

## 1. 版本

| 項目 | 版本 | 來源與執行方式 |
|---|---|---|
| 作業系統 | WSL2 `Ubuntu-24.04`（Ubuntu 24.04.4 LTS），核心 `6.18.33.2-microsoft-standard-WSL2`，x86_64 | — |
| 檔案系統 | `/` 是 ext4。所有測試資料都在 `/tmp` 底下 | `findmnt -T /tmp` |
| Claude Code | 2.1.353（init 事件的 `claude_code_version`；`--version` 印出 `2.1.353 (Claude Code)`） | npm 的 `@anthropic-ai/claude-code@2.1.353`。直接執行平台套件的原生執行檔 `@anthropic-ai/claude-code-linux-x64/claude`（glibc），原因見下 |
| Codex CLI | codex-cli 0.179.0（`codex --version`） | npm 的 `@openai/codex@0.179.0`，平台套件是 `@openai/codex@0.179.0-linux-x64`。用套件的 `bin/codex.js` 啟動（node 以 `execve` 換成 `vendor/x86_64-unknown-linux-musl/bin/codex`） |
| Copilot CLI | 1.0.129（`--version` 印出 `GitHub Copilot CLI 1.0.129.`） | npm 的 `@github/copilot@1.0.129`。直接執行平台套件的 `@github/copilot-linux-x64/copilot`，`npm-loader.js` 也是用同樣的參數與環境啟動它 |
| node、npm | v22.23.2、10.9.8 | WSL 原本就有的 `/usr/local/bin/node`。只執行，沒有更新 |
| 其他 | Python 3.12.3（proxy 與判讀）、git 2.43.0、util-linux 2.39.3（`unshare`、`setpriv`） | WSL 原本就有 |

- 三個 npm 套件都裝得起來，所以**沒有使用** WSL 裡已安裝的 Claude Code 2.1.306 與 codex-cli 0.146.0，也沒有執行它們。WSL 沒有 Copilot CLI 與 `agy`。
- 和 `22`（Windows）的版本比較：Claude Code 相同（2.1.353）；Codex 新一版（0.178.0 → 0.179.0）；Copilot CLI 新一版（1.0.128 → 1.0.129）。
- 安裝時加了 `--ignore-scripts`。Claude Code 套件的 `postinstall`（`install.cjs`）沒有執行。讀過這個檔，它的工作是：找到對應平台的套件，把裡面的原生執行檔複製或硬連結到 `bin/claude.exe` 這個佔位檔，沒有網路動作。所以直接執行平台套件的執行檔，和執行 `postinstall` 之後的 `claude` 是同一個檔。
- Codex 的 `bin/codex.js` 會加上 `CODEX_MANAGED_PACKAGE_ROOT` 與 `CODEX_MANAGED_BY_NPM=1` 兩個變數，再執行原生檔（讀 `codex.js` 確認）。

## 2. 方法

### 2.1 資料夾與安裝

| 項目 | 做法 |
|---|---|
| 暫存資料夾 | `mktemp -d /tmp/xa-linux-probe-XXXXXXXX`，下文稱 `<BASE>` |
| 工具 | `<BASE>/tools/node_modules/`。`<BASE>/bin/` 只放一個指向 `/usr/local/bin/node` 的 symlink |
| 每個案例 | `<BASE>/cases/<案例>/`，下文稱 `<C>`。底下有 `home/`（假 home）、`proj/`（專案）、`tmp/`、`out/`、`gh-empty/`（空的 `GH_CONFIG_DIR`）。每個案例都是新的資料夾 |
| 上層資料夾 | `/` 與 `/tmp` 都沒有 `CLAUDE.md`、`CLAUDE.local.md`、`AGENTS.md`、`agents.md`、`.claude`、`.agents`、`.codex`、`.copilot`、`.git`、`.github`（實測） |
| 管理員層 | `/etc/claude-code`、`/etc/codex`、`/etc/github-copilot` 都不存在（實測） |
| 腳本與紀錄 | Windows 的 `%LOCALAPPDATA%\Temp\claude\s\<12 位數字>\scratchpad\wsl-probe\`，從 Git Bash 用 `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-24.04 -- bash /mnt/c/.../<腳本>.sh` 執行。腳本的換行是 LF |
| 讓 WSL 保持開機 | 背景執行 `wsl.exe -d Ubuntu-24.04 -- bash keepalive.sh`，腳本內容是 `exec sleep 14400`。結束時 `kill` 它 |

安裝指令（每個套件執行一次）：

```bash
cd <BASE>/tools && env -i PATH=<BASE>/bin:/usr/bin:/bin HOME=<BASE>/npm/home TMPDIR=<BASE>/npm/tmp LANG=C.UTF-8 \
  npm_config_cache=<BASE>/npm/cache npm_config_userconfig=<BASE>/npm/npmrc-user \
  npm_config_globalconfig=<BASE>/npm/npmrc-global npm_config_update_notifier=false \
  npm_config_fund=false npm_config_audit=false npm_config_ignore_scripts=true \
  node /usr/local/lib/node_modules/npm/bin/npm-cli.js install --prefix <BASE>/tools --ignore-scripts <套件>
```

- 兩個 npmrc 都是空檔。npm 不接受 user 與 global 指向同一個檔（`double-loading config`），所以分成兩個。
- npm 下載了 8 個套件：3 個主套件、`claude-code-linux-x64`、`claude-code-linux-x64-musl`、`codex-linux-x64`、`copilot-linux-x64`、`detect-libc`。快取 690 MB，`node_modules` 1.3 GB。

### 2.2 隔離

**每次啟動工具的環境**（`<cwd>` 是啟動的資料夾）：

```bash
( cd <cwd> && exec timeout 180 env -i \
    PATH=<BASE>/bin:/usr/bin:/bin HOME=<C>/home TMPDIR=<C>/tmp LANG=C.UTF-8 TERM=dumb \
    USER=probe LOGNAME=probe SHELL=/bin/bash PWD=<cwd> \
    HTTPS_PROXY=http://127.0.0.1:18080 HTTP_PROXY=http://127.0.0.1:18080 ALL_PROXY=http://127.0.0.1:18080 \
    https_proxy=http://127.0.0.1:18080 http_proxy=http://127.0.0.1:18080 all_proxy=http://127.0.0.1:18080 \
    DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    [額外的變數] <受測指令> ) < /dev/null
```

- `env -i` 清掉 WSL 傳進來的所有變數，包括 Windows 的 `PATH` 與 `WSL_*`。
- `PWD` 設成 `<cwd>`，和一般 shell 的做法相同。從 symlink 路徑啟動時，它是連結路徑。
- Copilot CLI 另外加 `COPILOT_OFFLINE=true COPILOT_AUTO_UPDATE=false GH_CONFIG_DIR=<C>/gh-empty COPILOT_CACHE_HOME=<BASE>/copilot-cache`。
- 以 `~` 開頭的值寫成 `'CLAUDE_CONFIG_DIR=~/cfgt'`，加上引號。實測 `env -i 'X=~/x' /usr/bin/env` 印出 `X=~/x`，`env -i 'X=' /usr/bin/env` 印出 `X=`。

**網路。** 每個測試腳本都在新的 user 與 network namespace 裡執行：

```bash
unshare --user --map-current-user --net --keep-caps -- \
  bash -c 'ip link set lo up && exec setpriv --inh-caps=-all --ambient-caps=-all -- bash "$@"' ns-run <測試腳本>
```

- namespace 裡只有 `lo`，uid 不變（1000），沒有任何 capability（`CapEff`、`CapAmb`、`CapInh` 都是 0）。實測在裡面查 DNS 失敗，直接連 `1.1.1.1:443` 得到 `Network is unreachable`。所以繞過 proxy 的連線也出不去。
- 紀錄用 proxy 也在 namespace 裡，聽 `127.0.0.1:18080`，用 Python 標準函式庫寫成。`CONNECT` 一律回 403，其他請求回 401。每個請求只記時間、方法與目標，不記 header 與內容。
- 每次執行前後各算一次 proxy 紀錄的行數，所以每次執行的連線都分得出來。

### 2.3 隔離是否有效（P0，其他測試之前）

| 工具 | 假 home 的探針 | 指令 | 結果（實測） |
|---|---|---|---|
| Claude Code | `~/.claude/skills/xa-p0-user-*`、`~/.claude/CLAUDE.md`、`~/.claude/rules/xa-rule-p0.md`；專案的 `.claude/skills/xa-p0-proj-*` | §2.4 的 A、B | 兩個探針都列出（`userSettings`、`projectSettings`）。`memory_files` 是假 home 的 `CLAUDE.md` 與 rule。`configDirectory` 是 `<假 home>/.claude`。`.claude.json` 寫在 `<假 home>/.claude.json`。另外加 `WSL_DISTRO_NAME=Ubuntu-24.04` 再執行一次，結果相同 |
| Codex | `~/.codex/config.toml`（server `xa_p0_home`）、`~/.codex/AGENTS.md`、`~/.agents/skills/xa-p0-cxuser-*`；專案的 `AGENTS.md`、`.agents/skills/xa-p0-cxproj-*` | C、D | D 列出 `xa_p0_home`。C 的 skill roots 是 `r0` = `<假 home>/.agents/skills`、`r1` = `<假 home>/.codex/skills/.system`、`r2` = `<專案>/.agents/skills`，兩個探針都列出，兩個 `AGENTS.md` 的字串都出現。執行後，假 home 的 `.codex` 多了 `.sandbox_migration`、`installation_id`、`shell_snapshots/`、`skills/`（`r1` 的系統 skill）與 `tmp/` |
| Copilot CLI | `~/.copilot/copilot-instructions.md`、`~/.copilot/skills/xa-p0-cpdot-*`、`~/.agents/skills/xa-p0-cpagents-*` | E、F | E 列出兩個探針（`personal-copilot`、`personal-agents`）。F 的 `sourcePath` 是 `<假 home>/.copilot/copilot-instructions.md` |

### 2.4 觀察方法（不登入、不呼叫模型）

執行檔：`<claude>` = `<BASE>/tools/node_modules/@anthropic-ai/claude-code-linux-x64/claude`，`<codex>` = `<BASE>/tools/node_modules/@openai/codex/bin/codex.js`，`<copilot>` = `<BASE>/tools/node_modules/@github/copilot-linux-x64/copilot`。都用 §2.2 的環境啟動。

| 代號 | 指令 | 判讀的欄位 |
|---|---|---|
| A | `<claude> -p "/context" --output-format stream-json --verbose --debug-file <C>/out/<名稱>.debug.txt` | init 事件的 `skills`、`cwd`、`claude_code_version`、`apiKeySource`、`memory_paths.auto`；`context_usage.skills[]` 的 `name` 與 `source`（`userSettings`、`projectSettings`、`built-in`）；`context_usage.memory_files[]` 的 `path` 與 `type`（`User`、`Project`、`Local`）；result 的 `num_turns`、`total_cost_usd`、`duration_api_ms`；debug 紀錄的 `Loading skills from:` 與 `Loaded N unique skills` |
| B | `<claude> auth status` | `configDirectory`、`projectsDirectory` |
| C | `<codex> debug prompt-input "probe"` | 輸出是 JSON 陣列（抽查的 3 次都是 7 個 item）。developer 訊息裡有「Skill roots」表（`` `r0` = `<路徑>` ``）與清單（`- <名稱>: (file: r1/<名稱>/SKILL.md)`）。user 訊息以 `# AGENTS.md instructions for <目前資料夾>` 開頭，`<INSTRUCTIONS>` 內先放全域的 `AGENTS.md`，再放 `--- project-doc ---` 與專案的 `AGENTS.md` |
| D | `<codex> mcp list --json` | server 的 `name` |
| E | `<copilot> skill list --json` | `name`、`source`（`personal-copilot`、`personal-agents`、`project`、`builtin`）、`path` |
| F | `<copilot> instruction list --json` | `id`、`location`、`sourcePath` |

沒有送出模型請求的證據（每種方法第一次使用時確認，之後每次都記錄）：

| 方法 | 執行次數 | 證據（實測） |
|---|---|---|
| A | 23 次 | 每次都是 `num_turns` 0、`total_cost_usd` 0、`duration_api_ms` 0，`apiKeySource` 是 `none`。proxy 0 次 |
| B | 12 次 | proxy 0 次 |
| D | 27 次（含 `-C` 的 10 次） | proxy 0 次 |
| C | 12 次 | 每次 1 次 `CONNECT api.openai.com:443`，proxy 回 403，TLS 沒有建立，所以沒有任何 HTTP 請求送出。namespace 也沒有對外路由。沒有登入資料，本來就無法送出模型請求。和 `22` §2.3 的觀察相同 |
| E、F | 14 次（E 10、F 4） | proxy 0 次 |

- 全部測試的 proxy 紀錄合計 12 行，都是上面 C 的 `CONNECT api.openai.com:443`。
- 工具執行的總次數：Claude Code 36 次（A 23、B 12、`--version` 1）、Codex 44 次（C 12、D 27、`--version` 2、`--help` 3）、Copilot CLI 15 次（E 10、F 4、`--version` 1）。`--version` 與 `--help` 的 proxy 也都是 0 次。另有 3 次執行的不是受測工具（`/usr/bin/env` 1 次、`/bin/pwd` 2 次）。

### 2.5 探針

- skill：`<root>/<名稱>/SKILL.md`，frontmatter 有 `name` 與 `description`（寫明是暫時的測試）。名稱是 `xa-<案例與用途>-<RID>`，例如 `xa-c2rel-905238`。`<RID>` 是每組測試開始時從 `/dev/urandom` 取的 6 個十六進位字元，同一組共用；名稱的其他部分每個位置不同。下文以 `*` 代表 `<RID>`。
- 指令檔：內容是唯一的字串，例如 `XA-C3-AGENTS-<RID>`。
- MCP（Codex 的 `config.toml`）：server 的 `command` 是不存在的程式名稱，不會執行任何東西。
- 每個 symlink 都先用作業系統確認：`[ -f <連結>/SKILL.md ]` 的結果記在紀錄裡（下文的「作業系統讀得到」）。

### 2.6 真的家目錄的檢查

- WSL：測試前後各執行一次 `cd ~ && find . -mindepth 1 -maxdepth 3 -printf '%P\t%y\t%T@\n' | LC_ALL=C sort`，只記名稱、類型與修改時間，不讀內容。再用 `diff` 比較兩份。
- Windows（Git Bash）：測試前後各記錄 `~/.claude`、`~/.codex`、`~/.copilot`、`~/.gemini`、`~/.agents` 最上層的項目、`~/.claude.json*`，以及 `~/.claude/projects/` 底下的名稱，都只記名稱與修改時間。

### 2.7 `22` §4.1 的指令在 Linux 是否可行

| `22` §4.1 的寫法 | 在這台 WSL 的結果（實測） | 改法 |
|---|---|---|
| `env -i PATH="$PATH" ...` | WSL 的 `PATH` 有 74 個 `/mnt/` 開頭的 Windows 路徑 | 改成只含 Linux 路徑的 `PATH` |
| `jq` 判讀 | WSL 沒有安裝 `jq` | 改用 `python3 -I` 解析 JSON |
| `claude -p "/context" --output-format stream-json --verbose --debug-file` | 可行，欄位和 Windows 相同 | — |
| `claude auth status` | 可行，結束代碼 1，`loggedIn` 是 `false` | — |
| 假 home 放在 `/tmp/...` | `CLAUDE.md` 與 rules 都有載入，沒有 scratchpad 路徑的問題 | — |
| Codex 的 `debug prompt-input` 與 `mcp list --json` | 可行 | 要用 `-C` 指定資料夾時無效，見 §4.6 |
| Copilot CLI 的 `skill list --json` 與 `instruction list --json`（離線） | 可行 | — |

## 3. Claude Code 2.1.353（實測）

### 3.1 C1：專案的 `.claude/skills` 是指向 `.agents/skills` 的資料夾 symlink

| 案例 | 配置 | 指令 | 結果 |
|---|---|---|---|
| c1-control | `<專案>/.agents/skills/xa-c1none-*`，沒有 `.claude/skills` | A | 沒有列出。debug：`project=[]` |
| c1-rel | 同上，加 `.claude/skills` → `../.agents/skills` | A | **列出**，`source` 是 `projectSettings`。debug：`Loading skills from: managed=/etc/claude-code/.claude/skills, user=<假 home>/.claude/skills, project=[<專案>/.claude/skills]`，`Loaded 1 unique skills (… project: 1 …)` |
| c1-abs | `.claude/skills` → `<專案>/.agents/skills`（絕對路徑） | A | **列出**，同上 |

- c1-control 也表示 Claude Code 不直接讀 `.agents/skills`。

### 3.2 C2：使用者層的單一 skill symlink，以及 `~/.claude` 本身是 symlink

| 案例 | 配置 | 指令 | 列出的探針 | 沒有列出的探針 |
|---|---|---|---|---|
| c2-single | `~/.claude/skills/` 底下：`xa-c2real-*`（一般資料夾）；`xa-c2rel-*` → `../../.agents/skills/xa-c2rel-*`；`xa-c2abs-*` → `<假 home>/.agents/skills/xa-c2abs-*`。另外 `~/.agents/skills/xa-c2agentsonly-*` 沒有連結 | A | `xa-c2real`、`xa-c2rel`、`xa-c2abs`（都是 `userSettings`） | `xa-c2agentsonly`（Claude Code 不讀 `~/.agents/skills`） |
| c2-dot-rel | `~/.claude` → `dotfiles/claude`（相對）。`<假 home>/dotfiles/claude/` 有 `CLAUDE.md`、`rules/`、`skills/xa-c2dotrel-real-*`，以及三個連結：`linkreal` → `../../../.agents/skills/…`（以真實資料夾計算，作業系統讀得到）；`linklit` → `../../.agents/skills/…`（以字面路徑 `~/.claude/skills` 計算，作業系統讀不到）；`abs` → `<假 home>/.agents/skills/…` | A、B | `real`、`linkreal`、`abs` | `linklit` |
| c2-dot-abs | 同上，但 `~/.claude` → `<假 home>/dotfiles/claude`（絕對） | A、B | `real`、`linkreal`、`abs` | `linklit` |

- 兩個 dotfiles 案例的 `memory_files`：`<假 home>/.claude/CLAUDE.md`（`User`，字面路徑）與 `<假 home>/dotfiles/claude/rules/xa-rule-*.md`（`User`，真實路徑）。`configDirectory` 是 `<假 home>/.claude`。session 紀錄經過連結寫進 `<假 home>/dotfiles/claude/projects/`。
- `linklit` 如果照字面路徑解析，會指到存在的 `<假 home>/.agents/skills/…`；`linkreal` 照字面路徑解析會指到不存在的位置。實際結果相反，表示 Claude Code 用作業系統的解析，沒有自己拼接連結內容。

### 3.3 C3：專案只有 `AGENTS.md`，再加上 `CLAUDE.local.md`

| 案例 | 專案的檔案 | 指令 | `memory_files` | debug |
|---|---|---|---|---|
| c3-agents-only | `AGENTS.md` | A | `<專案>/AGENTS.md`（`Project`） | `$.fs.ancestors (cc-plugin-agents-md): AGENTS.md, .claude/AGENTS.md found 1 of 5 directories`；`[cc-plugin-agents-md] … no CLAUDE.md found; AGENTS.md loaded: <專案>/AGENTS.md` |
| c3-with-local | `AGENTS.md`、`CLAUDE.local.md` | A | 只有 `<專案>/CLAUDE.local.md`（`Local`）。`AGENTS.md` 不載入 | — |

- 和文件與 Windows 的實測一致（`docs/README.md` 相容性矩陣的註 1）。
- debug 紀錄顯示 2.1.353 的 `AGENTS.md` 由內建 plugin `cc-plugin-agents-md` 處理，也會找 `.claude/AGENTS.md`。`.claude/AGENTS.md` 沒有測。

### 3.4 C4：檔名大小寫

一次執行（A），配置與結果：

| 檔案 | 結果 |
|---|---|
| `<專案>/.claude/skills/xa-c4-projctl-*/SKILL.md`（對照） | 列出（`projectSettings`） |
| `<專案>/.claude/skills/xa-c4-projlower-*/skill.md` | **沒有列出** |
| `~/.claude/skills/xa-c4-userctl-*/SKILL.md`（對照） | 列出（`userSettings`） |
| `~/.claude/skills/xa-c4-userlower-*/skill.md` | **沒有列出** |
| `<專案>/agents.md`（沒有 `AGENTS.md`） | **不載入**，`memory_files` 是空的 |
| `~/.claude/claude.md`（沒有 `CLAUDE.md`） | **不載入** |

- debug 紀錄沒有提到這些小寫的檔案。

### 3.5 C5：`XDG_CONFIG_HOME`

每個案例在列出的資料夾放不同的探針（`CLAUDE.md`、`rules/xa-rule-*.md`、`skills/xa-*`）。A 與 B 分別在兩個全新的案例執行，避免 A 建立的資料夾影響 B。

| 案例 | `XDG_CONFIG_HOME` | 存在的資料夾 | A：列出的 skill 與 `memory_files` | B：`configDirectory` | 工具寫入的位置 |
|---|---|---|---|---|---|
| c5a | `<假 home>/.config` | `~/.config/claude`、`~/.claude` | 只有 `~/.claude` 的 | `<假 home>/.claude` | `~/.claude.json`、`~/.claude/` |
| c5b | `<假 home>/.config` | 只有 `~/.config/claude` | 都沒有 | `<假 home>/.claude` | 建立 `~/.claude/` 與 `~/.claude.json` |
| c5c | 不設 | 只有 `~/.config/claude` | 都沒有 | `<假 home>/.claude` | 同上 |
| c5d | 不設 | `~/.config/claude`、`~/.claude` | 只有 `~/.claude` 的 | `<假 home>/.claude` | `~/.claude.json`、`~/.claude/` |
| c5e | `<假 home>/xdg` | 只有 `<假 home>/xdg/claude` | 都沒有 | `<假 home>/.claude` | 建立 `~/.claude/` 與 `~/.claude.json` |

- 每個案例的 debug 都是 `user=<假 home>/.claude/skills`，紀錄裡沒有出現 `.config` 或 `XDG`。家目錄深度 2 以內的清單，`.config` 底下只有原本的 `claude`。更深的內容沒有檢查。

### 3.6 C6：`CLAUDE_CONFIG_DIR`（和 `22` §3 比較）

每個案例都在 `~/.claude/` 也放了探針。`<C>/cfg` 是絕對路徑。

| 案例 | 條件 | 列出的個人 skill（A） | `memory_files`（A） | `configDirectory`（B） | `.claude.json` 與 `projects/` | 和 Windows（`22` §3） |
|---|---|---|---|---|---|---|
| c6-shell | shell：`CLAUDE_CONFIG_DIR=<C>/cfg` | 只有 `<C>/cfg/skills` 的。debug：`user=<C>/cfg/skills` | `<C>/cfg/CLAUDE.md`、`<C>/cfg/rules/…` | `<C>/cfg` | 都在 `<C>/cfg` | 相同（p1-shell） |
| c6-settings | `~/.claude/settings.json`：`{"env": {"CLAUDE_CONFIG_DIR": "<C>/cfg"}}` | 只有 `<C>/cfg/skills` 的 | `<C>/cfg` 的兩個檔 | `<C>/cfg` | `.claude.json` 在 `<假 home>/.claude.json`；`projects/` 在 `<C>/cfg` | 相同（p1-settings） |
| c6-tilde-shell | shell：`'CLAUDE_CONFIG_DIR=~/cfgt'`；`<專案>/~/cfgt` 與 `<假 home>/cfgt` 都放探針 | 只有 `<專案>/~/cfgt/skills` 的。debug：`user=~/cfgt/skills` | `~/cfgt/CLAUDE.md`（原樣的相對寫法）、`<專案>/~/cfgt/rules/…` | 原樣的 `~/cfgt` | 都在 `<專案>/~/cfgt/` | 相同（p1-tilde-shell-literal） |
| c6-tilde-shell-empty | 同上，但 `<專案>/~/cfgt` 不存在 | 沒有 | 沒有 | — | 建立 `<專案>/~/cfgt/`，內有 `.claude.json`、`backups`、`debug`、`plans`、`plugins`、`projects`、`sessions` | 相同（p1-tilde-shell-empty） |
| c6-tilde-settings | `~/.claude/settings.json` 設 `"~/cfgt"` | 只有 `<專案>/~/cfgt/skills` 的 | `~/cfgt/CLAUDE.md`、`<專案>/~/cfgt/rules/…` | `~/cfgt` | `.claude.json` 在 `<假 home>/.claude.json`；`projects/` 在 `<專案>/~/cfgt/` | 相同（p1-tilde-settings） |

- `<假 home>/cfgt` 的探針在三個 `~` 案例都沒有被讀。
- 9 次執行的 stderr 都是空的，`-p` 模式沒有 `~` 的警告。和 Windows 相同。
- 版本：這台 WSL 原有的 2.1.306 比 2.1.347（行為改變的版本）舊。本測試用的是 npm 的 2.1.353，和 `22` 的 Windows 版本相同，所以結果可以直接比較。

## 4. Codex CLI 0.179.0（實測）

### 4.1 X1：skill 資料夾是 symlink

| 案例 | 配置 | 指令 | 結果 |
|---|---|---|---|
| x1-proj | `<專案>/.agents/skills/` 底下：`xa-x1-real-*`（一般資料夾）；`xa-x1-rel-*` → `../../../skill-src/xa-x1-rel-*`；`xa-x1-abs-*` → `<C>/skill-src/xa-x1-abs-*` | C | 三個都列出，都在 `r1` = `<專案>/.agents/skills` |
| x1-whole-rel | `<專案>/.agents/skills` → `../../skill-src2` | C | 列出。root 顯示成連結的目標 `<C>/skill-src2` |
| x1-whole-abs | `<專案>/.agents/skills` → `<C>/skill-src2`（絕對） | C | 列出。root 同上 |
| x1-user | `~/.agents/skills/` 底下：一般資料夾；`xa-x1u-rel-*` → `../../skill-store/xa-x1u-rel-*`；`xa-x1u-abs-*` → `<假 home>/skill-store/xa-x1u-abs-*` | C | 三個都列出，都在 `r0` = `<假 home>/.agents/skills` |
| x1-user-whole | `~/.agents/skills` → `../dotfiles/agents-skills` | C | 列出。root 顯示成 `<假 home>/dotfiles/agents-skills` |

### 4.2 X2：`SKILL.md` 本身是 symlink 檔

| skill | `SKILL.md` | 作業系統讀得到 | 列出（C） |
|---|---|---|---|
| `<專案>/.agents/skills/xa-x2-ctl-*`（對照） | 一般檔 | 是 | 是 |
| `<專案>/.agents/skills/xa-x2-abs-*` | → `<C>/skill-files/xa-x2-abs.md`（絕對） | 是 | **否** |
| `<專案>/.agents/skills/xa-x2-rel-*` | → `../../../../skill-files/xa-x2-rel.md`（相對） | 是 | **否** |
| `~/.agents/skills/xa-x2-user-*` | → `<C>/skill-files/xa-x2-user.md`（絕對） | 是 | **否**。skill roots 也沒有 `<假 home>/.agents/skills` |

- 和 `20` §3.3 的原始碼推論（`metadata.is_file() && !is_symlink`）一致。

### 4.3 X3：檔名大小寫

| 案例 | 配置 | 指令 | 結果 |
|---|---|---|---|
| x3 | `<專案>/.agents/skills/xa-x3-ctl-*/SKILL.md`（對照）、`<專案>/.agents/skills/xa-x3-lower-*/skill.md`、`~/.agents/skills/xa-x3-userlower-*/skill.md`、`<專案>/agents.md`、`~/.codex/agents.md`；沒有大寫的 `AGENTS.md` | C | 只列出對照的 skill。兩個 `skill.md` 都沒有列出。兩個 `agents.md` 的字串都沒有出現在 prompt |
| x3-with-upper | 同一個專案再加 `<專案>/AGENTS.md` | C | `AGENTS.md` 的字串出現 |

### 4.4 X4：`CODEX_HOME=''`

| 案例 | 條件 | 指令 | 結果 |
|---|---|---|---|
| x4-envcheck | `CODEX_HOME=` | `/usr/bin/env` | 子程序看到 `CODEX_HOME=`（空字串，不是沒有設定） |
| x4-empty | `CODEX_HOME=`；`<假 home>/.codex/config.toml` 定義 `xa_x4_default` | D | 列出 `xa_x4_default` |
| x4-unset | 不設 `CODEX_HOME` | D | 列出 `xa_x4_default`，和空字串相同 |
| x4-empty-prompt | `CODEX_HOME=`；`<假 home>/.codex/AGENTS.md` 放探針字串 | C | 字串出現 |

- 結論：空字串視為沒有設定，退回 `$HOME/.codex`。和 `20` §3.2 的原始碼（`filter(|val| !val.is_empty())`）一致。

### 4.5 X5：`CODEX_HOME` 指向不存在的資料夾、以 `~` 開頭、相對路徑

| 案例 | 條件 | 指令 | 結果 | 和 Windows（`22` §5） |
|---|---|---|---|---|
| x5-missing | `CODEX_HOME=<C>/does-not-exist` | D | 結束代碼 1。stderr 的第 1 行是 `WARNING: proceeding, even though we could not create PATH aliases: CODEX_HOME points to "<值>", but that path does not exist`，接著是 `Error: failed to resolve CODEX_HOME`。資料夾沒有被建立 | 相同 |
| x5-missing | 同上 | `<codex> --version` | 結束代碼 0，只印出第 1 行警告 | 相同 |
| x5-tilde | `'CODEX_HOME=~/x'`；`<專案>/~/x/config.toml` 定義 `xa_x5_literal`，`<假 home>/x/config.toml` 定義 `xa_x5_homex` | D | 只列出 `xa_x5_literal` | 相同 |
| x5-tilde-missing | `'CODEX_HOME=~/x'`；`<專案>/~/x` 不存在，`<假 home>/x/config.toml` 存在 | D | 結束代碼 1，`CODEX_HOME points to "~/x", but that path does not exist`。沒有改讀 `<假 home>/x`，`<專案>/~` 也沒有被建立 | 相同 |
| x5-relative | `CODEX_HOME=relhome` | D | 讀 `<專案>/relhome/config.toml` | 相同 |

### 4.6 X6：信任表的鍵與 symlink

- 專案：`<C>/proj-real/.codex/config.toml` 定義 server `xa_proj_probe`。`<C>/proj-link` 是指向 `<C>/proj-real` 的 symlink（絕對）。
- `CODEX_HOME=<C>/ch`。`<C>/ch/config.toml` 只有 `[projects."<路徑>"]` 與 `trust_level = "trusted"`，或是空檔。
- 用 D 看有沒有列出 `xa_proj_probe`（方法同 `22` §5.1）。「從 symlink 路徑啟動」是 `cd <C>/proj-link`，並設 `PWD=<C>/proj-link`。

| 鍵 | 從真實路徑啟動 | 從 symlink 路徑啟動 | Windows（`22` §5.1，junction）：真實／junction |
|---|---|---|---|
| 沒有 | 否 | 否 | 否／否 |
| 真實路徑 | 是 | **是** | 是／是 |
| symlink 路徑 | 否 | **否** | 否／**是** |
| 真實路徑，專案有 `.git` | 是 | 是 | 沒有測 |
| symlink 路徑，專案有 `.git` | 否 | 否 | 沒有測 |

- **和 Windows 不同的一格：** 鍵是連結路徑、又從連結路徑啟動時，Linux 不算信任。
- 原因（案例 cwd-link 的觀察是實測，因果是推論）：在 `cd <C>/proj-link` 且 `PWD=<C>/proj-link` 的情況下啟動。
  - 子程序的 `/bin/pwd -L` 印出連結路徑，`/bin/pwd -P` 印出真實路徑。
  - Claude Code 的 init `cwd` 是 `<C>/proj-real`，`AGENTS.md` 的路徑與 `~/.claude/projects/` 底下的資料夾名稱也用真實路徑。
  - Codex 的 `# AGENTS.md instructions for` 後面是 `<C>/proj-real`。
  - 兩個工具都用作業系統解析後的目前資料夾，不看 `PWD`。所以從連結路徑 `cd` 進去再啟動時，Codex 看不到連結路徑，用連結路徑寫的鍵不會生效。用 `-C` 傳入連結路徑的情況沒有測（見下）。
- **`-C` 無效：** 從另一個資料夾執行 `<codex> -C <路徑> mcp list --json`，5 種鍵都回 `[]`，連「鍵是真實路徑、`-C` 也是真實路徑」也一樣。`mcp list` 不採用 `-C`，所以「用 `-C` 傳入連結路徑」這個情況無法用 D 測。

## 5. Copilot CLI 1.0.129（實測，離線模式）

### 5.1 G1：家目錄的指令檔與 skills

| 案例 | 配置 | 指令 | 結果 |
|---|---|---|---|
| g1 | `~/.copilot/copilot-instructions.md`、`~/.agents/skills/xa-g1-agents-*`、`~/.copilot/skills/xa-g1-copilot-*`；專案有 `.git` | E、F | E：`xa-g1-copilot`（`personal-copilot`，`path` 是 `<假 home>/.copilot/skills/…`）、`xa-g1-agents`（`personal-agents`，`path` 是 `<假 home>/.agents/skills/…`）。F：`id` 是 `home-copilot`，`sourcePath` 是 `<假 home>/.copilot/copilot-instructions.md` |

### 5.2 G2：專案的 `.agents/skills/<name>` 是 symlink；`skill.md`

| 案例 | 配置 | 指令 | 列出 | 沒有列出 |
|---|---|---|---|---|
| g2 | 專案有 `.git`。`.agents/skills/` 底下：`xa-g2-real-*`；`xa-g2-rel-*` → `../../../skill-src/…`；`xa-g2-abs-*` → `<C>/skill-src/…`；`xa-g2-lower-*/skill.md`。`~/.agents/skills/` 底下：`xa-g2u-rel-*` → `../../skill-store/…`；`xa-g2u-lower-*/skill.md` | E | `xa-g2-real`、`xa-g2-rel`、`xa-g2-abs`（`project`，`path` 顯示連結的路徑，不是目標）；`xa-g2u-rel`（`personal-agents`） | 兩個 `skill.md` |
| g2-whole | `.agents/skills` → `../../skill-src2` | E | `xa-g2w`（`project`，`path` 是 `<專案>/.agents/skills/xa-g2w-*`） | — |
| g2-nogit | 專案沒有 `.git`，`.agents/skills/` 有一個一般的 skill | E | 列出（`project`）。專案的 skill 不需要 git | — |

### 5.3 G3：`COPILOT_HOME`（和 `22` §6 比較）

| 案例 | 條件 | E 的結果 | 留下的資料夾 | 和 Windows |
|---|---|---|---|---|
| g3-tilde | `'COPILOT_HOME=~/x'`；`<假 home>/x/skills`、`<專案>/~/x/skills`、`~/.copilot/skills`、`~/.agents/skills` 各放一個 | 只有 `<專案>/~/x/skills` 的，`path` 顯示成 `~/x/skills/…` | `<專案>/~/x/logs/` | 相同（p4-2） |
| g3-tilde-missing | `'COPILOT_HOME=~/x'`；`<專案>/~/x` 不存在，只有 `<假 home>/x/skills` 放探針 | 只有內建 skill，結束代碼 0 | 建立 `<專案>/~/x/logs/` | 相同（p4-2b） |
| g3-missing | `COPILOT_HOME=<C>/does-not-exist`；`~/.agents/skills` 與 `~/.copilot/skills` 放探針 | 只有內建 skill，結束代碼 0，stderr 是空的 | 建立該資料夾與 `logs/` | 相同（p4-3） |
| g3-set | `COPILOT_HOME=<C>/ch`，內有 `skills/` 與 `copilot-instructions.md`；`~/.agents/skills`、`~/.copilot/skills`、`~/.copilot/copilot-instructions.md` 也有探針 | 只有 `<C>/ch/skills` 的。F 的 `sourcePath` 是 `<C>/ch/copilot-instructions.md` | 沒有檢查 | 相同（p4-4）。Windows 的 p4-4 沒有放指令檔 |

- 設了 `COPILOT_HOME` 之後，不讀 `~/.agents/skills`，也不讀 `~/.copilot` 的 skills 與指令檔。

## 6. 共通

### 6.1 W1：WSL 內的工具讀哪個家目錄

- 三個工具都讀 `HOME` 指向的假 home（§2.3 與所有案例，實測）：
  - Claude Code：`configDirectory` 是 `<假 home>/.claude`，`.claude.json` 寫在 `<假 home>`。
  - Codex：skill root 是 `<假 home>/.agents/skills`，`config.toml` 與 `AGENTS.md` 來自 `<假 home>/.codex`。
  - Copilot CLI：讀 `<假 home>/.copilot` 與 `<假 home>/.agents/skills`，log 寫在 `<假 home>/.copilot/logs/`。
- E1 之後，掃描了 `<BASE>/cases` 底下所有的文字檔（工具的輸出、debug 紀錄、工具寫入的狀態檔）。§4.6 的 cwd-link 案例在掃描之後才執行，不在範圍內：
  - 提到 `/mnt/` 的檔案：0 個。
  - 提到真的家目錄路徑的檔案：0 個。
- Claude Code 另外加上 `WSL_DISTRO_NAME=Ubuntu-24.04` 執行一次（P0），結果相同。
- 限制：環境裡沒有 `WSL_INTEROP`，`PATH` 也沒有 Windows 路徑，所以工具無法呼叫 Windows 的程式。真實的 WSL 終端機兩者都有。

### 6.2 E1：這個專案的配置

一個案例同時放：專案的 `AGENTS.md`、`.agents/skills/xa-e1-proj-*`、`.claude/skills` → `../.agents/skills`；假 home 的 `~/.agents/skills/xa-e1-user-*` 與 `~/.claude/skills/xa-e1-user-*` → `../../.agents/skills/xa-e1-user-*`；專案有 `.git`。

| 工具 | 指令 | 結果（實測） |
|---|---|---|
| Claude Code | A | 兩個 skill 都列出（`userSettings`、`projectSettings`）；`memory_files` 是 `<專案>/AGENTS.md`（`Project`） |
| Codex | C | 兩個 skill 都列出（`r0` = `<假 home>/.agents/skills`、`r2` = `<專案>/.agents/skills`）；`AGENTS.md` 的字串出現 |
| Copilot CLI | E、F | 專案的 skill 只列出 1 次（`project`，`path` 是 `<專案>/.agents/skills/…`），沒有因為 `.claude/skills` 連結而重複；使用者的 skill 是 `personal-agents`；F 有 `model-agents-md`（`location` 是 `repository`，`sourcePath` 是 `AGENTS.md`） |

## 7. 和 `20`、`22` 的對照

### 7.1 `20` §7 待測項目的答案

| `20` §7 | 項目 | 答案（本檔實測） | 位置 |
|---|---|---|---|
| 1 | 設了 `CLAUDE_CONFIG_DIR` 後讀哪個 skills | 只讀 `$CLAUDE_CONFIG_DIR/skills`，和 Windows（`22` §3）相同 | §3.6 |
| 2 | Claude Code 是否讀 `$XDG_CONFIG_HOME/claude` 或 `~/.config/claude` | 都不讀 | §3.5 |
| 3 | `agy` 是否列出本身是 symlink 的 `~/.agents/skills/<name>` | 沒有測（WSL 沒有 `agy`） | §10 |
| 4 | Claude Code、Codex、Copilot CLI 在 POSIX 上是否跟隨單一 skill 的 symlink | 都跟隨。Claude Code 與 Codex 的兩層都測了相對與絕對路徑；Copilot CLI 的使用者層只測了相對路徑 | §3.1、§3.2、§4.1、§5.2 |
| 5 | Codex：`SKILL.md` 本身是 symlink 檔時是否列出 | 不列出 | §4.2 |
| 6 | 各工具在 WSL 內讀哪個家目錄 | Linux 的 `$HOME` | §6.1 |
| 7–9 | macOS 的項目 | 沒有測 | §10 |
| 10 | Claude Code、`agy` 是否接受 `skill.md`、`claude.md` | Claude Code 不接受；`agy` 沒有測 | §3.4 |
| 11 | Copilot CLI 在 Windows 上 `HOME` 與 `USERPROFILE` 不同時 | Windows 的項目，不在本檔範圍（`22` §6 已實測） | — |
| 12 | `COPILOT_HOME` 以 `~` 開頭時是否展開 | 不展開，和 Windows 相同 | §5.3 |

### 7.2 和 Windows 或文件不同的地方

| 項目 | Linux（本檔，實測） | Windows 或文件 |
|---|---|---|
| Codex 信任表：鍵是連結路徑、從連結路徑啟動 | 不算信任 | Windows 的 junction 算信任（`22` §5.1） |
| 從連結路徑啟動時的目前資料夾 | Claude Code、Codex 都用真實路徑 | `22` §5.1：Codex 先查正規化後的路徑，查不到再用原本的拼法查；鍵是 junction 路徑時，從 junction 啟動算信任。推論：Windows 上 Codex 拿到的目前資料夾保留 junction 路徑 |
| 檔名大小寫 | `skill.md`、`agents.md`、`claude.md` 都不算 | Windows 預設的檔案系統不分大小寫（`20` §3.4 推論 `agents.md` 在 Windows 開得到；本檔沒有在 Windows 測） |
| Claude Code 與 XDG | 不看 `XDG_CONFIG_HOME` 與 `~/.config/claude` | 1.0.28 的 changelog 寫有支援（`20` §2.2）。現行文件沒有描述 |
| `CODEX_HOME=''` | 退回 `$HOME/.codex` | Windows 沒有測（`22` §5.2）；原始碼一致 |

其他項目（C1、C2、C3、C6、X1、X5、G1、G2、G3）和 Windows 的實測或文件一致。X2、X3、X4 和 `20` 的原始碼推論一致。

## 8. 對 `xa` 的意義

以下是從上面的結果推論，`xa` 沒有修改。

1. **POSIX 上用相對路徑的 symlink 可行。** Claude Code、Codex、Copilot CLI 都跟隨相對與絕對的連結。`20` §6.4 第 6 點的修法（相對目標，建立與讀取都用兩邊的真實路徑計算；對應 `21` §6 第 5 項）有實測依據：`~/.claude` 是連結時，只有以真實資料夾計算的相對連結讀得到（§3.2）。
2. **專案配置在 Linux 對三個工具都有效（§6.2）。** `AGENTS.md`、`.agents/skills`、`.claude/skills` → `../.agents/skills` 的組合不需要因為 Linux 改變。`agy` 沒有測。
3. **`SKILL.md` 的完整檔名比對（`20` §6.4 第 5 點）和三個工具一致。** 大小寫不同的 skill 在 Linux 上三個工具都不列出，所以檔名大小寫的提示（`21` §6 第 7 項）在 Linux 有實際作用。專案的 `agents.md`，Claude Code 與 Codex 也讀不到。
4. **Codex 不列出 `SKILL.md` 本身是連結的 skill。** `xa` 只連結資料夾，不受影響。使用者自己用檔案連結管理 skill 時，Codex 看不到。可以考慮讓 `doctor` 提示。Claude Code 與 Copilot CLI 對這種配置的行為沒有測。
5. **`xa` 不需要處理 `XDG_CONFIG_HOME`。** Claude Code 2.1.353 只用 `~/.claude` 或 `CLAUDE_CONFIG_DIR`。`20` §6.2 的 XDG 一列可以改成「不影響」。
6. **依 `22` 定下的 `CLAUDE_CONFIG_DIR`、`CODEX_HOME`、`COPILOT_HOME` 規則，在 Linux 也成立**（`20` §6.4 第 1 點與第 4 點）。`CODEX_HOME=''` 退回 `~/.codex` 的實測支持「空字串算沒設」。
7. **信任表的鍵一定要用真實路徑（`20` §6.4 第 8 點）。** 在 Linux，用連結路徑寫的鍵不生效，使用者從連結路徑 `cd` 進去再啟動也一樣（實測）。
8. **WSL 與 Windows 各自獨立。** WSL 內的工具讀 Linux 的家目錄，Windows 上執行的 `xa` 不會影響它們（`20` §0 第 6 點）。要在 WSL 使用，必須在 WSL 內執行 `xa`。

## 9. 在這台機器留下的變化

| 位置 | 變化 | 原因 |
|---|---|---|
| WSL 真的家目錄（深度 3 以內） | **沒有差異。** 測試前後都是 1485 個項目，名稱、類型、修改時間完全相同 | 所有工具都用假 home；npm 的 HOME、快取與設定都在暫存資料夾 |
| WSL 的 `/tmp/xa-linux-probe-<亂數>/` | 測試期間建立，約 2.4 GB（工具 1.3 GB、npm 快取 690 MB、案例資料），已刪除 | — |
| WSL 的 `/tmp/xa-r5-kit`、`/tmp/xa-r5-pkgs` | 存在，**不是本測試建立的**，沒有碰它們 | 本測試開始時 `/tmp` 沒有 `xa-*` 項目，清理時也沒有程序在使用它們。推論是另一位同時在 WSL 工作的子 agent 建立的 |
| WSL 的程序 | 沒有殘留：proxy、受測工具、背景的 `sleep` 都已結束（`ps` 確認） | — |
| Windows 的 `~/.claude.json`、`~/.claude/backups` | 修改時間改變 | 推論：同時執行的 Claude Code session，包括委派這個任務的 session。測試結束時有 15 個 `claude` 程序，最早的在 18:41 啟動 |
| Windows 的 `~/.codex`：多個 `*.sqlite`、`*.sqlite-shm`、`*.sqlite-wal`、`models_cache.json`、`thread-writer-locks`；`turn_metadata_1.sqlite-shm` 與 `-wal` 消失 | 修改時間改變 | 推論：Windows 上的 5 個 `codex` 程序（18:44 到 19:22 啟動）。WSL 的 Codex 都用假 home，不會寫到 Windows |
| Windows 的 `~/.gemini/antigravity-cli` | 修改時間改變（21:08） | 推論：不是本測試。WSL 沒有 `agy`，本測試也沒有在 Windows 執行 `agy` |
| Windows 的 `~/.copilot`、`~/.agents`、`~/.claude/projects/` 的名稱 | 沒有差異 | — |
| Windows 的暫存區 `wsl-probe\` | 保留腳本與紀錄 | — |
| 網路 | npm 從 registry 下載 8 個套件。受測工具的執行都在沒有對外路由的 namespace 內，proxy 只收到 12 次 `CONNECT api.openai.com:443`（都來自 Codex 的 `debug prompt-input`），都被擋下 | npm 用暫存的 HOME 與空的 npmrc，沒有 token；命令列與路徑不含使用者名稱、email 或專案名稱 |

- 在本測試開始之前（約 20:16），委派者的檢查腳本用 WSL 真的家目錄執行了 WSL 原有的 `claude --version` 與 `codex --version`。本測試的「測試前」紀錄在那之後，所以那次執行的影響不在上表的比較範圍內。
  - 那次執行留下一個資料夾：`~/.codex/tmp/arg0/codex-arg0<亂數>/`，裡面是 1 個 `.lock` 檔與 4 個指向 Codex 執行檔的 symlink（主 agent 事後用唯讀指令確認，實測）。`~/.claude` 沒有當天修改的項目。
  - 這個資料夾沒有被刪除。Codex 每次啟動都會建立這種暫存資料夾；`22` 記錄了 Windows 上同類的資料夾在約 7 分鐘後消失。它在 WSL 何時被清掉，沒有測。
  - 教訓：`--version` 也會寫入家目錄。之後的實測連 `--version` 都要用假的家目錄。
- 本測試沒有用真的家目錄執行任何受測工具，也沒有讀任何憑證檔。

## 10. 沒有測的項目

- `agy`：WSL 沒有安裝。`20` §7 第 3 項（Linux 上是否列出 `~/.agents/skills/<name>` 的單一 skill 連結）仍然沒有答案。
- macOS（`20` §7 第 7 到 9 項）：這台機器沒有 macOS。
- WSL 原有的舊版本（Claude Code 2.1.306、codex-cli 0.146.0）：沒有執行。本檔的結果只適用於 §1 的版本。
- C6 只重做 `22` §3 的 shell、`settings.json`、`~` 三類。沒有重做 p1-both-*（shell 與 `settings.json` 都有值）、p1-relative-shell，以及 p1x（使用者層 MCP 從哪個 `.claude.json` 讀）。
- Claude Code 與 Copilot CLI 遇到 `SKILL.md` 本身是 symlink 檔的情況（X2 只問 Codex）。
- Claude Code：整個 `~/.claude/skills` 是連結的情況（本檔只測單一 skill 連結與整個 `~/.claude` 是連結）；`.claude/AGENTS.md`；互動模式的 `~` 警告（沒有登入時互動模式會進入登入畫面，本測試只用 `-p` 模式）。
- Codex：從專案的子資料夾啟動時的信任；用 `-C` 傳入連結路徑時的信任（`mcp list` 不採用 `-C`；會採用 `-C` 的指令，例如 `exec`，會呼叫模型）。
- Copilot CLI：非離線模式、`--config-dir`；使用者層用絕對路徑的單一 skill 連結、整個 `~/.agents/skills` 是連結的情況；專案的 `agents.md`。
- 放在 `/mnt/<磁碟>`（9p 檔案系統）底下的專案或家目錄。
- 帶有 `WSL_INTEROP` 與 Windows `PATH` 的真實 WSL 終端機環境（§6.1 的限制）。

## 11. 來源

- 本機實測（2026-12-19，WSL2 `Ubuntu-24.04`）：§2 到 §6 的指令輸出。原始輸出、腳本與家目錄紀錄放在 Windows 暫存區的 `wsl-probe\`，沒有放進 repo。
- npm 套件的內容（本機讀取）：`@anthropic-ai/claude-code@2.1.353` 的 `package.json` 與 `install.cjs`；`@openai/codex@0.179.0` 的 `package.json` 與 `bin/codex.js`；`@github/copilot@1.0.129` 的 `package.json` 與 `npm-loader.js`。
- `20`：§2.2（`CLAUDE_CONFIG_DIR`、`XDG_CONFIG_HOME` 的疑點）、§3.2 到 §3.4（`CODEX_HOME`、`SKILL.md` 的 symlink 與大小寫的原始碼推論）、§6.2、§7（待測項目）。
- `22`：§2（隔離方法）、§3（`CLAUDE_CONFIG_DIR` 的 Windows 結果）、§4 與 §4.1（觀察方法）、§5（Codex 的 Windows 結果）、§6（Copilot CLI 的 Windows 結果）。
- `21` §2：WSL 的準備方式（只留 Linux 的 `PATH`、在 `/tmp` 底下測試）。`21` §6：第 5 項（絕對路徑的 symlink）與第 7 項（檔名大小寫沒有提示）。
- `16` §2.2：Copilot CLI 的清單指令。`09` §2.3：Codex 的 `debug prompt-input`。`18` §7.6：Codex 信任表的寫法與 `mcp list` 的判讀。
- `docs/README.md` 相容性矩陣的註 1：Claude Code 讀 `AGENTS.md` 的條件。
