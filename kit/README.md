# xa

`xa` 讓四個 coding agent 共用指令、skills 與 MCP 設定：
Claude Code、Codex CLI、Antigravity CLI（`agy`）、GitHub Copilot CLI。
名稱是 cross-agent 的縮寫：x 代表 cross，a 代表 agent。

指令分成兩層（決策 `0010`）：

- 專案層：`init`、`guide`、`link`、`mcp`、`doctor`、`hook`。`init`、`link`、`mcp` 只改專案資料夾，隊友 clone 後也能用。`guide` 只印出給 agent 的說明，`doctor` 只檢查，`hook` 只印出給 agent 的提醒，三個都不修改檔案。
- 全域層（選用）：`sync`、`skills`。它們修改家目錄裡各工具的設定。xa 只在你執行這兩個指令時，才修改家目錄的檔案。

## 安裝

需要 Python 3.11 以上與 uv。在 repo 根目錄執行：

```bash
uv tool install ./kit
xa --version
```

安裝的是當時的版本。repo 裡的 xa 有變更後，在 repo 根目錄更新：

```bash
uv tool install --reinstall ./kit
```

不想安裝時：

```bash
uv run --project kit xa --help
```

Claude Code 的使用者也可以安裝 plugin（repo `cc-xa`，決策 `0014`）。plugin 內含一份 xa，不需要上面的安裝步驟。這份 xa 只有 Claude Code 的工具用得到，你自己的終端機沒有 `xa` 指令。

### 版本

`xa --version` 印出版本。發版時調高 `src/xa/__init__.py` 的 `__version__`，並打 tag `v<版本>`（決策 `0014`）。plugin 裡的 xa 是從 tag 匯出的。

## 共通選項

- `--home DIR`：把 DIR 當成 home。也可以設環境變數 `XA_HOME`。預設是真正的 home。
- 沒有 `--home` 也沒有 `XA_HOME` 時，xa 跟隨 `CLAUDE_CONFIG_DIR`、`CODEX_HOME`、`COPILOT_HOME`。有 `--home` 或 `XA_HOME` 時，全部不跟隨。見「xa 跟隨哪些環境變數」。
- `--dry-run`：會改檔的指令都有。只印出將做的事與 diff，不寫任何檔。
- `xa --version`：印出版本。

## xa 跟隨哪些環境變數

沒有 `--home` 也沒有 `XA_HOME` 時，xa 照下表找各工具的使用者層資料夾。本文件用 `<claude>`、`<codex>`、`<copilot>` 稱呼找到的資料夾；`sync` 與 `skills` 兩節寫的 `~/.claude`、`~/.codex`、`~/.copilot` 指的也是它們。

| 變數 | 資料夾（沒有設時） | xa 用在哪裡 |
|---|---|---|
| `CLAUDE_CONFIG_DIR` | `<claude>`（`~/.claude`） | `sync` 的 claude 目標 `<claude>/rules/xa-shared.md`，以及檢查 `@` 引用的基準；`skills` 的連結與掃描（`<claude>/skills`）；`doctor` 檢查使用者層的 `CLAUDE.md` 與 rules |
| `CODEX_HOME` | `<codex>`（`~/.codex`） | `sync` 的 codex 目標 `<codex>/AGENTS.md` 與 `AGENTS.override.md` 的檢查；`skills status` 與 `doctor` 掃描 `<codex>/skills`；`xa mcp` 信任提醒裡的 `config.toml` |
| `COPILOT_HOME` | `<copilot>`（`~/.copilot`） | `sync` 的 copilot 目標 `<copilot>/copilot-instructions.md`；`skills status` 與 `doctor` 掃描 `<copilot>/skills` |

- `XA_HOME`：和 `--home` 相同。
- 指定 home 時（`--home` 或 `XA_HOME`），三個資料夾一律是 `<home>/.claude`、`<home>/.codex`、`<home>/.copilot`。不看上表的變數，也不跟隨 `settings.json`，所以 xa 不會寫到 home 以外。這時 `<home>/.claude/settings.json` 有 `env.CLAUDE_CONFIG_DIR` 的話，`doctor` 發 info（`claude-config-dir-not-followed`）。

`CLAUDE_CONFIG_DIR` 也可以寫在 `settings.json` 的 `env`。設了之後，Claude Code 只從那個資料夾讀 `CLAUDE.md`、`rules/`、`skills/`（研究 `20` §2.2、`22` §3，實測，Claude Code 2.1.353；Linux 相同，研究 `23` §3.6）。xa 這樣決定 `<claude>`：

1. 起點：環境變數 `CLAUDE_CONFIG_DIR`（不是空字串時），否則 `~/.claude`。
2. 起點的 `settings.json` 有 `env.CLAUDE_CONFIG_DIR`（不是空字串）時，改用它。環境變數有值時，`~/.claude/settings.json` 不會被讀取，和 Claude Code 相同。
3. 只跟隨這一步。`<claude>/settings.json` 又指向別的資料夾時，`doctor` 發 info（`claude-config-dir-chained`）：Claude Code 會不會再切換沒有測過，請用 `claude auth status` 輸出的 `configDirectory` 確認。

- xa 只讀 `settings.json` 的 `env.CLAUDE_CONFIG_DIR`。`env` 的其他值可能是機密，xa 不印出，也不寫進任何檔。
- 檔案不存在時當成沒有設定。不是合法的 JSON 或結構不符時也當成沒有設定，`doctor` 發 info（`claude-settings-unreadable`），只說無法讀取，不引用內容。
- Claude Code 2.1.353 不讀 `XDG_CONFIG_HOME`，也不讀 `~/.config/claude`（研究 `23` §3.5），所以 xa 不處理 XDG。

值的規則（三個變數相同）：

- 不展開 `~`。三個工具都不展開，會把它當成相對於目前資料夾的路徑，結果隨著在哪個資料夾啟動而變（研究 `22`，實測）。
- 空字串當成沒有設定（`CODEX_HOME=''` 時 Codex 用 `~/.codex`，研究 `23` §4.4，實測）。只有空白的值不是空字串，照下一條判斷。
- 必須是絕對路徑，而且是已存在的資料夾。Codex 遇到不存在的資料夾會啟動失敗（研究 `22` §5，實測）。
- 從 `settings.json` 讀到的網路路徑（例如 `\\server\share`）也不接受：xa 不開啟從檔案內容讀到的網路路徑。

值不符合規則時，xa 不寫那個工具的使用者層檔案，也不退回預設位置（工具本身也不讀預設位置）：

- `sync` 把那個工具的目標列為被拒絕，訊息寫出變數名稱、原因與修法，結束代碼是 1。其他工具的目標照常處理。
- `CLAUDE_CONFIG_DIR` 不符合時，`skills share`、`skills link`、`skills unshare` exit 2；`skills status` 印出 warning，不掃描 Claude 的 skills 資料夾。
- `doctor` 發 warning：`claude-config-dir-invalid`、`codex-home-invalid`、`copilot-home-invalid`。
- xa 不建立變數指向的資料夾。

其他：

- 跟隨的資料夾在 home 外時，它的實際路徑也是允許寫入的地方。`<claude>/rules` 是指向 `~/.claude/rules` 的連結時（官方建議的搬移做法），照常寫入。
- `<claude>` 不是 `~/.claude`，而 `~/.claude/rules/xa-shared.md` 還在、而且是 xa 產生的檔時，`doctor` 發 info（`sync-stale-claude-target`）：Claude Code 不再讀它，可以手動刪除。xa 不自動刪除。

## 專案層指令

這些指令只改專案資料夾。`doctor` 也會檢查全域層，但不修改任何檔案。

### `xa init [PATH]`

建立共用的專案結構。PATH 預設是目前目錄。專案已經有的檔案就是起點，xa 補上缺的那一邊（決策 `0012`）。

1. 複製模板的兩個 skill（`handoff` 與 `resume`）到放 skill 的資料夾。哪一個是放 skill 的資料夾，見 `xa link` 的表；兩個都是時各放一份。已存在的檔一律跳過，並列出來。
2. 整理指示檔 `AGENTS.md` 與 `CLAUDE.md`。見下面的「指示檔」。
3. 確保 repo 的 `.gitignore` 忽略 `HANDOFF.md`，以及做成連結的那個 skill 資料夾（`.claude/skills` 或 `.agents/skills`）。還沒忽略的，才補上那一行。放實體檔案的資料夾不會加進去。
   - 只寫在 `.git/info/exclude` 或全域 excludes 檔的規則不算，因為隊友的 clone 沒有它們。
   - 明確的 `!` 規則（例如 `!HANDOFF.md`、`!/HANDOFF.md`、`!.claude/skills/`）不補，但印出 warning：規則在哪個檔的第幾行、`git add -A` 會把交接內容或 skill 副本提交進去，以及修法（在那一行後面加上該有的那一行）。
   - 其他 `!` 規則不是針對這個路徑的決定，例如 allowlist 型的 `*`、`!*/`、`!*.md`，或寫上層資料夾的 `!.claude/`。這時照「沒有忽略」處理，在檔尾補上 xa 的行。git 以最後一條規則為準，所以補上的行會生效（實測，Git for Windows 2.45.1）。
   - 第一次執行就做出最後的決定：連結建立前後的判斷相同。第二次執行不再改 `.gitignore`，`--dry-run` 的預測和實際執行一致。
   - 判斷方式見「git 是否忽略」。
4. 執行 `xa link`。
5. 印出摘要與下一步。
   - `AGENTS.md` 還有沒填的 TODO 時，印出有幾行，以及一句可以對任何 agent 說的話：「Run xa guide and follow it with me.」見 `xa guide`。
   - 沒有 TODO 時，請執行 `xa doctor`。
   - 專案有 MCP server，而且 `xa mcp` 有事要做時，最後多印一行提醒。`xa init` 不執行 `xa mcp`。

指示檔、`.gitignore` 或連結這三步，有一步停下來時，其他步驟照常做，結束代碼是 1。

交接檔是 repo 根目錄的 `HANDOFF.md`。Codex 的沙盒不能寫 `.agents/`。
舊的 `.agents/HANDOFF.md` 行不會被移除；`doctor` 會提醒。

#### 指示檔

只看專案根目錄。「自己的內容」不含空白行、`@AGENTS.md` 那一行，以及其他工具管理的區塊。

| `CLAUDE.md` 自己的內容 | `AGENTS.md` 自己的內容 | `xa init` 怎麼做 |
|---|---|---|
| 沒有這個檔 | 沒有這個檔 | 用模板建立 `AGENTS.md` |
| 沒有這個檔 | 有這個檔 | 不建立 `CLAUDE.md`。Claude Code 會直接讀 `AGENTS.md` |
| 有 | 沒有這個檔，或沒有自己的內容 | 內容搬到 `AGENTS.md`。`CLAUDE.md` 改成一行 `@AGENTS.md`，加上它原本的管理區塊 |
| 有，和 `AGENTS.md` 相同 | 有 | `CLAUDE.md` 改成一行 `@AGENTS.md`，加上它原本的管理區塊 |
| 沒有自己的內容 | 任何情況 | `CLAUDE.md` 的第一行是 `@AGENTS.md`，下面是它原本的管理區塊。沒有 `AGENTS.md` 時用模板建立 |
| 已經引用 `@AGENTS.md` | 任何情況 | `CLAUDE.md` 不動。它其餘的內容只給 Claude Code 看 |
| 有，而且不同 | 有 | 停下來，兩個檔都不動。印出兩邊的行數，以及一句可以貼給 agent 的合併指示 |

- 沒有 `CLAUDE.md` 也沒有 `AGENTS.md`，而 `GEMINI.md` 與 `.github/copilot-instructions.md` 只有一個有自己的內容：內容複製到 `AGENTS.md`，原檔不動。兩個都有就停下來。
- 兩個檔是同一個檔（其中一個是連結）時，都不動。
- `AGENTS.md` 和模板一樣，沒有人填過：當成沒有自己的內容。
- 來源檔被 git 忽略（包含 `.git/info/exclude` 與全域的 excludes 檔），而 `AGENTS.md` 沒有：內容可能是私人的。xa 停下來，不複製，兩個檔都不動。三種做法選一個，再執行一次 `xa init`：
  - 內容只給 Claude Code 看：在 `CLAUDE.md` 的開頭加一行 `@AGENTS.md`。
  - 內容不進 git：把 `AGENTS.md` 也加進 `.gitignore`。
  - 內容可以進 git：刪掉忽略來源檔的那條規則。
- `AGENTS.md` 沒有提到 `HANDOFF.md` 時，在最後加上模板的兩條交接規則。
- 管理的區塊：獨占一行的 `<!-- 名稱:START ... -->` 到 `<!-- 名稱:END -->`。
  - `BEGIN` 也可以。分隔可以是 `:`、`_`、`-` 或空格。不分大小寫。
  - 寫在 code block 裡的，或沒有成對的標記，都當成一般文字。
  - 區塊留在原來的檔，內容不改。
- 引用是 `@AGENTS.md` 或 `@./AGENTS.md`，後面接空白或換行。寫在 code span、code block、HTML 註解或管理的區塊裡的不算。
- 先寫 `AGENTS.md`，再寫 `CLAUDE.md`，覆寫前先備份。中間失敗時內容不會遺失，再執行一次就會完成。
- 有一個檔不能改時，兩個檔都不動，並說明原因。例如不是 UTF-8、唯讀、有其他硬連結，或 `CLAUDE.md` 是指向另一個檔的 symlink。
- 內容只有另一個檔名（`AGENTS.md` 或 `CLAUDE.md`）的檔，也讓兩個檔都不動。git 沒有開啟 symlink 支援時（Windows 常見），會把 symlink 寫成這種文字檔。改了它，隊友的 symlink 會壞掉。
- 只印出行數與區塊名稱，不印檔案內容。
- `.claude/CLAUDE.md` 與 `CLAUDE.local.md` 不轉換。`doctor` 會回報。

### `xa guide`

印出一份給 agent 的說明：怎麼和你一起填完 `AGENTS.md` 的 TODO。`xa init` 之後，在專案資料夾對任何一個 agent 說：

```text
Run `xa guide` and follow it with me.
```

- agent 先從專案的檔案找答案，找不到的才問你，一次問一題。
- 進度在檔案裡，不在對話裡：每個答案先寫進檔案，才問下一題。你可以隨時停下，之後由另一個 agent 接著做。
- 還不能決定的事，agent 保留 TODO，並寫上什麼時候可以填。
- 其中一題是文件的語言。答案寫進 `AGENTS.md` 的規則 5，之後 `docs/` 與 `HANDOFF.md` 的內文都用它。還沒指定時，跟著 `docs/` 現有的語言；`docs/` 是空的，就用你的語言。
- 說明是英文，內容固定，不看你的專案。這個指令沒有 PATH，也不寫任何檔案。`xa init` 不會把它複製到專案。
- agent 會照說明執行 `xa`，所以要先安裝 `xa`（見「安裝」）。

哪些算沒填的 TODO（`xa init` 與 `xa doctor` 用同一個定義）：

- 大寫的 `TODO`，而且在該填值的位置：HTML 註解的開頭、冒號後面、表格欄位的開頭，或清單項目的開頭。`TODO` 前面可以有反引號。
- 寫了條件的也算，例如 ``- Test: `TODO` (when package.json exists)``。
- 一般句子裡的不算，例如「Never leave TODO comments in the code」。code block 裡的、`TODO.md` 這種檔名也不算。

### 專案指令不在 home 執行

`init`、`link`、`mcp` 在下列情況 exit 2，沒有 `--force`：

- PATH 是 home（`--home` 或真正的 home），或是它們的上層。
- PATH 的 `.claude` 或 `.agents` 和 home 的是同一個資料夾。
- PATH 的 `.claude` 就是 `<claude>`（見「xa 跟隨哪些環境變數」），例如 `CLAUDE_CONFIG_DIR=/work/.claude` 而 PATH 是 `/work`。

除了比對字串，兩邊都存在時也問檔案系統是不是同一個資料夾（`os.path.samefile`）：macOS 預設不分大小寫，Windows 有短檔名與 junction。網路路徑只比對字串。

使用者層的 skill 請用 `xa skills share` 與 `xa skills link`。

### `xa link [PATH] [--migrate]`

讓四個工具看到同一份 skill。Claude Code 只讀 `.claude/skills`，其他三個工具讀 `.agents/skills`。所以一個是實體資料夾，另一個是指向它的連結。哪一個是實體，看專案裡已經有什麼：

| 專案裡有什麼 | `xa link` 怎麼做 | `.gitignore` 該忽略的 |
|---|---|---|
| 只有 `.agents/skills/`，或兩個都沒有 | `.claude/skills` 做成連結，指向 `.agents/skills` | `.claude/skills` |
| 只有 `.claude/skills/` | `.agents/skills` 做成連結，指向 `.claude/skills`。不搬檔案 | `.agents/skills` |
| 兩個都是有內容的資料夾 | 都不動，結束代碼是 0。印出數量，再列出只在一邊的 skill 與內容不同的 skill | 都不忽略 |

- 空的資料夾當成沒有。
- 兩個資料夾都有內容時，同名但內容不同可能是正常的：有些工具替每個 agent 產生不同的版本。要集中到 `.agents/skills/` 時，先合併不同的 skill，再執行 `xa link --migrate`。
- `.gitignore` 由 `xa init` 補，`xa link` 不改它。clone 之後要執行一次 `xa link`，因為連結不在 git 裡。
- 連結在 Windows 是 junction，其他系統是 symlink。
  - Linux 與 macOS 的 symlink 存相對路徑（例如 `../.agents/skills`），專案搬移或改名後仍然有效。規則見「連結的寫法」。
  - 已經正確的連結（相對或絕對）不會重建。
- 該做成連結的那一邊是失效的連結、而且記錄的目標以另一邊的路徑結尾時（通常是專案搬移或改名後留下的 junction），移除它並建立正確的連結，印出舊連結指向哪裡。不需要備份：連結裡沒有內容。其他錯誤或失效的連結仍然拒絕。
- 錯誤訊息裡移除連結的指令依系統而定：Windows 是 `rmdir`，Linux 與 macOS 是 `unlink`（`rmdir` 不能移除 symlink）。
- `link` 與 `doctor` 用同樣的方式顯示錯誤連結的目標：在專案內是相對路徑，在專案外是絕對路徑。
- `.claude` 與 `.agents` 是同一個資料夾，或一個在另一個裡面時，拒絕。
- `--migrate`：把 `.claude/skills/` 的 skill 搬到 `.agents/skills/`，再把 `.claude/skills` 做成連結。只在你要集中到 `.agents/skills/` 時才需要。
  - `.agents/skills` 已經是指向 `.claude/skills` 的連結時，先移除那個連結。
  - `.gitignore` 有 `.agents/skills` 那一行時，搬完後刪掉它，再執行 `xa init` 補上 `.claude/skills`。`xa doctor` 會提醒。
- `--migrate` 先檢查全部。有同名但內容不同的 skill、散落的檔案，或要跨磁碟搬移，就整個中止，不改任何東西。
- 搬移用 rename，不會「先複製再刪除」。每完成一步就印出來。
- 和 `.agents/skills` 內容相同的 skill，會隨 `.claude/skills` 一起 rename 進備份。
- 備份在另一個磁碟時，先在 `.claude/` 內改名成 `.skills.xa-old-<亂數>`。連結建好後，再複製到備份並刪除。
- 刪除這種副本時，先刪每個 skill 的 `SKILL.md`（不分大小寫），再刪其他內容。中斷時，不會留下會被當成 skill 的半份。
- 刪除失敗或被中斷時，說明殘留資料夾在哪裡，以及怎麼處理。
- 殘留資料夾（`.claude/.skills.xa-old-<8 個十六進位字元>`）由 `xa link` 收尾。連結已經就位（OK 或剛建立）後才處理；拒絕時只回報。
  - 殘留裡的每個檔，在 `.agents/skills` 的同一位置都有內容相同的檔時，先備份再刪除，並印出來。殘留通常是刪到一半的副本，所以逐檔比對；殘留裡少掉的檔不影響。
  - 殘留裡有連結（junction 或 symlink）、有檔不在 `.agents/skills`，或內容不同時，不刪除。印出 warning，並把資料夾相對於專案資料夾的路徑單獨印成一行（訊息說明它相對於哪裡），請你檢查後自己刪除。
  - 不印絕對路徑：專案資料夾的名稱可能含 `$(...)` 這類 shell 語法。
  - `--migrate --dry-run` 依搬移後的狀態判斷殘留能不能刪除，說法和實際執行一致。
  - 比對時不走進任何連結。
  - xa 不印出可以直接貼上執行的刪除指令：資料夾名稱可能夾帶 shell 語法。
  - 只認 xa 自己取的名稱。其他名稱的資料夾不會被當成殘留，也不會被刪除。
- 建立連結失敗時，把移出去的 `.claude/skills` 搬回原位。搬回也失敗時，訊息說明內容在哪裡、兩個失敗原因，以及怎麼手動還原。
- 還沒改任何東西就失敗時（例如移進備份失敗），exit 2。

### `xa mcp [PATH] [--from claude|codex|agy] [--check] [--prune] [--show-secrets]`

讓四個工具用同樣的專案 MCP server。`.mcp.json` 是來源，Claude Code 與 Copilot CLI 直接讀它。xa 從它產生另外兩個檔：

- Codex：`.codex/config.toml` 內兩個 `xa:mcp` 標記之間的區塊。專案要被 trusted，Codex 才會讀。
- `agy`：`.agents/mcp_config.json`，整份由 xa 產生。
- SSE server 會略過。值裡有 `${` 時會提醒，因為各工具展開環境變數的方式不同。

三個檔的 server 不一致時（決策 `0012`）：

| 情況 | `xa mcp` 怎麼做 |
|---|---|
| 沒有 `.mcp.json`，Codex 或 `agy` 的檔有 server | 把兩個檔的 server 合起來，建立 `.mcp.json`，再照常產生其他檔 |
| 沒有 `.mcp.json`，兩個檔有同名但定義不同的 server | 停下來。用 `--from codex` 或 `--from agy` 選 |
| `agy` 的檔有 `.mcp.json` 沒有的 server | 停下來。它可能是新加的，也可能剛從 `.mcp.json` 刪掉。`--from agy` 把它加進 `.mcp.json`，`--prune` 把它從 `agy` 的檔刪掉 |
| `agy` 的檔有同名但定義不同的 server | xa 同步過這個專案時，以 `.mcp.json` 為準。沒有同步過時停下來，用 `--from` 選 |
| Codex 手寫的表有 `.mcp.json` 沒有的 server | 不動，印一行提醒。`--from codex` 把它加進 `.mcp.json` |
| Codex 手寫的表和 `.mcp.json` 的定義相同 | 保留手寫的表，包含 Codex 專用的欄位。xa 的區塊不重複寫 |
| Codex 手寫的表和 `.mcp.json` 的定義不同 | codex 目標被拒絕，結束代碼是 1，`agy` 的檔照常寫。執行 `xa mcp --from codex`，或手動刪除那個表 |

- 停下來：什麼都不寫，exit 2，列出可以選的指令。
- 同步過：`.codex/config.toml` 裡有 xa 的標記。所以沒有 server 要寫時，xa 也會寫入空的區塊。
- 定義：`command`、`args`、`env`、`url`、`headers`。只比較這些欄位，空的值當成沒有。
- 要移除全部的 server：把 `.mcp.json` 改成 `{"mcpServers": {}}`，再執行 `xa mcp --prune`。只刪掉 `.mcp.json` 的話，xa 會從另外兩個檔重建它。

`--from` 指定以哪一個檔為準：

- `--from codex` 與 `--from agy`：把那個檔的 server 加進 `.mcp.json`。同名但定義不同時，換掉整個條目。不刪除其他 server。
  - 遠端 server 寫成 `"type": "http"`。沒有它，Claude Code 會報錯。
  - `.mcp.json` 放不下的欄位不轉換，並印出 `not converted: <欄位>`。例如 Codex 的 `startup_timeout_sec`。
  - 停用的 server（Codex 的 `enabled = false`、`agy` 的 `"disabled": true`）不加入，印一行說明。
- `--from claude`：`.mcp.json` 不變。`agy` 的檔有同名但定義不同的 server 時，照 `.mcp.json` 重寫。
- 不能和 `--check` 一起用。加 `--dry-run` 時，也印出 `.mcp.json` 的 diff。
- `.mcp.json` 的其他欄位與 server 的順序不變。縮排、換行與 BOM 照原檔。改之前先備份。
- 先寫 `.mcp.json`。寫入失敗時，另外兩個檔都不寫。
- 只在你信任的 repo 使用。加進 `.mcp.json` 的 server，`claude -p` 不用核准就會啟動（決策 `0011`）。

不用人操作（headless）時，各工具還需要下面的設定（E5 實測）。`xa mcp` 結尾會印出同樣的提醒。xa 不改這些工具自己的設定。

Codex 只在專案被信任時讀 `.codex/config.toml`。信任設定寫在 Codex 自己的 `config.toml`：`~/.codex/config.toml`，有設 `CODEX_HOME` 時是 `<CODEX_HOME>/config.toml`。用表的寫法：

```toml
[projects.'D:\work\demo']
trust_level = "trusted"
```

- 路徑要和 Codex 看到的一致：Windows 是大寫磁碟代號加反斜線。
- 單引號字串裡的反斜線不必跳脫。路徑含 `'` 時，改用雙引號字串，反斜線寫成 `\\`。
- 不要用 inline table `projects = { ... }`。Codex 通常已經寫了 `[projects.'...']` 表。inline table 放在那些表之前，整份設定會讀不了；放在之後，會變成上一個表的鍵，專案不會被信任（實測，codex-cli 0.178.0）。
- `xa mcp` 的提醒印出這個專案的寫法，以及實際的檔案路徑（跟隨 `CODEX_HOME`）。
- 提醒裡的鍵是專案的實際路徑，因為 Codex 用實際路徑查表：鍵是實際路徑時，從實際路徑或連結啟動都算信任（Windows 的 junction 見研究 `22` §5.1，Linux 的 symlink 見研究 `23` §4.6）。你給的路徑和實際路徑不同時，多印一行說明。

只信任專案還不夠。`codex exec` 預設拒絕沒有核准的 MCP 工具呼叫。在 `.codex/config.toml` 的 xa 區塊外，替每個工具加一個表：

```toml
[mcp_servers.<server>.tools.<tool>]
approval_mode = "approve"
```

只跑一次時，也可以用 `-c` 傳入，不改任何檔案（E5 的寫法）：

```bash
codex exec -c 'projects={"<絕對路徑>"={trust_level="trusted"}}' \
  -c 'mcp_servers.<server>.tools.<tool>.approval_mode="approve"' ...
```

這裡的路徑是雙引號字串，反斜線要寫成 `\\`。

- `agy`：headless 模式要在允許清單加 `mcp(<server>/<tool>)`。
- Claude Code：`claude -p` 不用核准；互動模式第一次會詢問。

`.codex/config.toml` 的 xa 區塊外：

- `.mcp.json` 有的 server，區塊外只能有定義相同的 `[mcp_servers.<server>]` 表，或只有 `[mcp_servers.<server>.tools.<tool>]` 表。TOML 的各種引號寫法都認得。
- 其他表會讓 codex 目標被拒絕，例如定義不同的 `[mcp_servers.<server>]`、單獨的 `[mcp_servers.<server>.env]`、`[[...]]`。
- 寫入前用 `tomllib` 解析整份結果。不合法就拒絕，不寫入。
- 孤兒：xa 原本產生的 server 不再產生（從 `.mcp.json` 移除，或被略過），區塊外卻還有它的 `tools` 表時，拒絕，不寫入。處理方式：
  - 從 `.mcp.json` 移除的：刪除那些表，或把 server 加回 `.mcp.json`。
  - 還在 `.mcp.json`、只是被略過的（例如 SSE）：刪除那些表，或把 server 改成 xa 會轉換的類型（stdio 或 http）。
  - 原因：結果會是只有 `tools`、沒有 `command` 或 `url` 的 server。Codex 會整份設定讀不了，`codex mcp list` 失敗：`invalid transport in mcp_servers.<server>`（實測，codex-cli 0.178.0）。
- xa 沒產生過的 server 不受影響。例如 `~/.codex/config.toml` 定義了 server，專案只加它的 `tools` 表：Codex 會合併兩層設定，照常列出這個 server（實測）。
- 區塊外的每個核准表，一般執行、`--dry-run`、`--check` 都會列出，格式像 `github/delete_repository (approval_mode = "approve")`，並說明這些不是 xa 寫的；不是你自己加的就刪掉。原因：來路不明的 repo 可以預先放好核准表，等 `xa mcp` 補上 server 定義後生效。
- 信任提醒也說明：信任專案之後，Codex 會執行 `.codex/config.toml` 裡的每個指令，並套用裡面的每個核准，所以請先讀過這個檔。
- 巢狀超過 64 層的 `.mcp.json`、`.codex/config.toml`、`.agents/mcp_config.json`，當成無法解析的檔：`.mcp.json` exit 2，輸出檔被拒絕。正常的設定不到 10 層。

`.agents/mcp_config.json` 的歸屬：

- 檔內的每個 server 都由 `.mcp.json` 產生。同名的條目：
  - 定義相同時原樣保留，包含 `agy` 專用的欄位（例如 `disabledTools`）。
  - 定義不同時照 `.mcp.json` 重寫，並印出 `replaced: <名稱>`。`agy` 專用的欄位不保留。
- 檔內有 xa 不會寫的 server（`.mcp.json` 沒有，或是被略過的 SSE server）時，exit 2，什麼都不寫。處理方式三選一：`--from agy`、`--prune`、手動修改。
  - 停用的 server（`"disabled": true`）例外。`agy` 不會啟動它，所以留在原處，不用選。
- `--prune`：刪除那些條目（有備份），並逐一印出 `pruned: <名稱>`。

機密：

- diff 裡可能是機密的值顯示成 `***`，並印一則 note。加 `--show-secrets` 才顯示原值。遮罩的範圍：
  - `env` 與 `headers` 的每個值。
  - URL（`url`、`serverUrl`，以及 `args` 裡任何含 `://` 的值）：帳號密碼、每一個 query 值、`#` 後面的值，以及路徑裡像 token 的區段（20 個字元以上、只含英數與 `_`、`-`，而且同時有字母與數字）。
  - `args` 裡，旗標名稱含 key、token、secret、password、passwd、passphrase、auth、bearer、cred、cookie、session 或 conn（不分大小寫），或用非英數字元切開後有一段是 pat、pwd、dsn、jwt、pass 時，後面的值。`--flag value` 與 `--flag=value` 都算。`--path`、`--pattern` 不算。
  - `-H`、`--header` 後面的值，以及 `--header=...`：整個遮住。
  - 不以 `-` 開頭的 `NAME=VALUE`（NAME 是識別字，例如 docker `-e TOKEN=x` 的 `TOKEN=x`）：遮住 VALUE。
  - 遮罩只是盡量做，認不出的寫法就會漏掉。真正的保護是讓 git 忽略這些檔，見下面的 gitignore 規則。印出的 note 也這樣說。
  - 只有被遮住的值改變時，`--dry-run` 沒有可以顯示的 diff，改印一則 note：改變的是被遮住的值，加 `--show-secrets` 可以看。
- `.codex/config.toml` 的 diff 不顯示上下文行，xa 區塊外的行一律遮住，並另外印一則 note 說明。使用者自己的設定可能含有機密。`--show-secrets` 也會顯示這些行。
- `env` 或 `headers` 有不含 `${` 的值時，發 warning，列出值會被複製到哪些檔。
- git 忽略 `.mcp.json` 時，兩個輸出檔也必須被忽略，不管值放在哪裡。否則 exit 2，並列出要加進 `.gitignore` 的行。原因：輸出檔會複製 `.mcp.json` 的每一個值，機密可能在 `env`、`headers`、`args` 或 `url`。判斷方式見「git 是否忽略」。
  - 反方向也一樣：git 忽略 `.codex/config.toml` 或 `.agents/mcp_config.json`，而這次從它加進 `.mcp.json` 的 server 有不含 `${` 的 `env` 或 `headers` 值時，`.mcp.json` 與另一個檔也必須被忽略。
  - 輸出檔已被 git 追蹤時，只加規則沒有用。沒有規則的已追蹤檔，一次列出要加的行與 `git rm --cached <檔>`；已經有規則的，只列 `git rm --cached`。磁碟上的檔會保留。
- 非 Windows：新建的檔用「umask 允許的權限 & 來源檔的權限」。已存在的檔用「舊權限 & 來源檔的權限」，只會收緊，不會放寬。來源檔是 `.mcp.json`，以及這次把 server 加進 `.mcp.json` 的檔。

### `xa doctor [PATH] [--no-global] [--json]`

檢查專案與使用者層的設定。不寫任何檔。每個發現有等級、代號、訊息與建議的修正。

- 有 error 時結束代碼是 1。
- `--json` 輸出 JSON 陣列。
- `--no-global` 只檢查專案，略過使用者層的檢查。
- `AGENTS.md`：超過 24,000 bytes 是 error；超過 80 行是 warning。
- `AGENTS.md` 的引用：行首的 `@path` 或 `@[...](...)`，以及程式碼以外、檔案確實存在的 `@path`，都是 warning。Claude Code 會展開它們，其他工具不會。`@~/` 開頭的路徑從 home 算起。`@` 後面是資料夾時不算。
- `CLAUDE.md` 會不會擋住 `AGENTS.md`：
  - 專案自己的 `CLAUDE.md` 引用了 `@AGENTS.md`，或和 `AGENTS.md` 是同一個檔時，沒有問題。`AGENTS.md` 已經載入，所以 `.claude/CLAUDE.md`、`CLAUDE.local.md` 與上層資料夾的 `CLAUDE.md` 也不回報。引用的寫法見 `xa init` 的「指示檔」。
  - 否則，這些檔都會讓 Claude Code 不讀 `AGENTS.md`，發 error（`claude-md-shadows-agents-md`）。`xa init` 能處理時，建議就是執行它。`CLAUDE.md` 被 git 忽略時，建議是在它的開頭加一行 `@AGENTS.md`，不建議合併。
- `AGENTS.md` 沒有提到 `HANDOFF.md` 時發 info（`agents-md-no-handoff-rules`）。`xa init` 會加上兩條交接規則。
- `AGENTS.md` 有沒填的 TODO 時發 info（`agents-md-todo`），附上有幾行與行號。建議是請 agent 執行 `xa guide`。哪些算沒填，見 `xa guide`。
- 根目錄的檔名和 `AGENTS.md` 只差大小寫時（例如 `Agents.md`）發 warning（`agents-md-case`）：Windows 與 macOS 讀得到，Linux 讀不到，請改名。`.agents/skills/<名稱>/` 裡只差大小寫的 `SKILL.md` 也一樣（`skill-md-case`）。用 `os.listdir` 的名稱比對；兩種寫法同時存在時，請合併成一個。
- skill 資料夾：兩個方向的連結都算正確（見 `xa link` 的表）。
  - 缺一邊時發 warning（`agents-skills-missing`、`claude-skills-missing`）。連結錯誤或失效時發 error（`claude-skills-link-wrong`、`agents-skills-link-broken` 等）。
  - 兩個都是有內容的資料夾時發 info（`claude-skills-not-linked`），附上數量。
- `.gitignore`：repo 的 `.gitignore` 沒有忽略 `HANDOFF.md` 或做成連結的 skill 資料夾時發 warning。只寫在 `.git/info/exclude` 或全域 excludes 檔的規則不算。
  - `.gitignore` 有一行寫的是放實體檔案的 skill 資料夾時發 info（`gitignore-ignores-skills`）：`git add -A` 會跳過裡面的新檔。那一行通常是另一個方向留下的。xa 不刪除它。
  - `.gitignore` 用明確的 `!` 規則取消忽略時發 warning（`gitignore-entry-unignored`），內容同 `init` 的 warning：規則的位置、後果與修法。
  - 萬用字元或上層資料夾的 `!` 規則照「沒有忽略」回報，並指出決定結果的那一行。
  - 規則在 `.gitignore` 裡，但檔案已被 git 追蹤時，規則沒有作用，發 warning（`gitignore-entry-tracked`），建議 `git rm --cached HANDOFF.md`（資料夾加 `-r`）。磁碟上的檔會保留。
  - 沒有規則、檔案又已被追蹤時，一次列出要加的行與 `git rm --cached`，不必改兩次。
  - 判斷方式見「git 是否忽略」。
- `.claude/` 內有殘留的 `.skills.xa-old-*` 資料夾時發 warning（見 `xa link`）。doctor 只回報，不刪除。
- `.agents/skills/` 裡兩個資料夾的名稱只差大小寫時（例如 `Demo` 與 `demo`）發 warning（`skill-name-case`）：Windows 與 macOS 把它們當成同一個資料夾，checkout 後只剩一個。用 `os.listdir` 的實際名稱比對，只比較 A 到 Z 的大小寫。
- `.agents/skills/<名稱>/SKILL.md` 本身是 symlink 時發 warning（`skill-md-symlink`）：Codex 不列出這個 skill（研究 `23` §4.2，實測，Linux），作業系統卻讀得到，所以不容易發現。修法：把 `SKILL.md` 換成一般檔，或改成連結整個 skill 資料夾。xa 不讀連結指向的檔。
- skill 資料夾的連結是專案搬移後留下的失效連結時，建議 `xa link`，它會換掉連結。
- MCP：`xa mcp --check` 會失敗時發 warning（`mcp-out-of-date`）。沒有 `.mcp.json`，而 Codex 或 `agy` 的檔有 server 時發 info（`mcp-json-missing`），建議 `xa mcp`。
- `.codex/config.toml` 等檔的巢狀太深（見 `xa mcp`）時，回報無法解析，照樣印出其他發現。
- `AGENTS.md` 的 `@` 後面是網路路徑（`\\server\share\...`、`//server/...` 等）時發 warning，而且不檢查它：在 Windows 上，開啟這種路徑可能把你的登入資訊（NTLM hash）送給那台機器。
  - 只看 `@` 後面的文字本身（`~/` 開頭時看展開後的路徑）。專案或 `--home` 本身在網路路徑上時（例如 `\\wsl.localhost\...`），相對的 `@docs/style.md` 不算網路位置，照一般的引用檢查。
- 根目錄的 `HANDOFF.md` 是 `status: open` 時，發 info。
- 用 `--source` 同步過時，從產生的檔讀回來源路徑來比對。讀回的路徑是網路路徑時，不開啟它，改發 info。
- 同步的目標不存在時發 info（`sync-target-missing`），建議 `xa sync --only <工具>`：你可能沒有用那個工具。
- 區塊模式的目標（codex、agy、copilot）存在、但沒有 xa 區塊時，當成沒有同步過，發 info（`sync-target-unsynced`）。那可能是你沒選擇同步的檔（例如只執行過 `xa sync --only claude`）。
- 已存在、但內容過時的目標才發 warning。建議的指令只更新 xa 寫過的目標：有目標不存在或沒有同步過時，用 `--only` 列出過時的目標，避免改到你沒選擇同步的檔。
- 建議的同步指令：來源是預設值時不加 `--source`；其他來源加 `--source "<絕對路徑>"`。
  - 路徑含有 shell 會處理的字元（例如 `$`、`` ` ``、`'`、`"`、`%`、`!`、`&`、`;`、括號）時，不放進指令。指令寫 `--source <the path below>`，路徑單獨印成一行，請你自己加引號。
- 目標記錄的來源不只一個、預設來源又不存在時，只說預設來源不存在，並列出每個目標記錄的來源。
- 在 home 執行時，不建議 `xa link`，改指向 `xa skills`。
- 環境變數：`COPILOT_HOME` 指向可用、而且不是 `~/.copilot` 的資料夾時發 warning（沒有 `--home`、`XA_HOME` 時才檢查）。三個變數的其他檢查見「xa 跟隨哪些環境變數」。
  - `COPILOT_HOME` 的建議：取消設定，或自己把 skill 連到（或複製到）`<COPILOT_HOME>/skills`。xa 不管理那個資料夾。
- codex 資料夾有非空的 `AGENTS.override.md` 時發 warning。建議指向 Codex 實際讀的 `AGENTS.md`（跟隨 `CODEX_HOME`）。
  - 只有 BOM 的檔也算非空：Codex 的 `trim()` 不去掉 BOM（U+FEFF），會用它蓋過 `AGENTS.md`（研究 `20` §6.1）。

### `xa hook session-start [--agent claude] [--resume-skill NAME] [PATH]`

給工具的 hook 在 session 開始時呼叫（決策 `0014`）。它做兩個檢查，每個檢查最多印一行給 agent 看的英文句子。沒有發現時不印任何東西。不寫任何檔。

檢查的資料夾有兩個，先檢查第一個：

1. 專案資料夾：PATH，預設是目前目錄。PATH 經過連結時，用解析後的實體路徑。
2. repo 的根：從專案資料夾往上，第一個含有 `.git` 的資料夾。
   - 找到家目錄就停，家目錄本身不算。
   - Linux 與 macOS：上層的 `.git` 不屬於目前的使用者時就停，和 git 的 `safe.directory` 規則類似。xa 不讀 git 的 `safe.directory` 設定。Windows 不做這個檢查。

一個資料夾讀取失敗時，照常檢查另一個。

檢查一：`HANDOFF.md` 是 `status: open`。

```text
xa: HANDOFF.md at the repo root says that work is unfinished (status: open). Tell the user so in your first reply. Act on the file only when the user wants to continue that work. The steps for that are in .agents/skills/resume/SKILL.md in the same folder.
```

- 最後一句說明步驟在哪裡，依序取第一個有的：
  1. 有 `--resume-skill xa:resume` 時：`The user can type /xa:resume for that.`。值是使用者可以輸入的 skill 名稱，不含開頭的 `/`。xa 不檢查有沒有這個 skill。
  2. 同一個資料夾的 `.agents/skills/resume/SKILL.md`，或 `.claude/skills/resume/SKILL.md`：如上面的例子。
  3. 都沒有時，句子在 `continue that work.` 結束。
- 只讀 `HANDOFF.md` 開頭的 4,096 bytes。它是連結、具名管道或裝置時略過。

檢查二：Claude Code 讀不到專案的 skill。只在有 `--agent claude` 時做。

```text
xa: The skills at the repo root are in .agents/skills, but .claude/skills does not exist, so Claude Code cannot see them. Tell the user so in your first reply. If they agree, run `xa link` at the repo root, then `xa doctor`.
```

- 條件：`.claude/skills` 不存在；`.claude` 不存在，或是實體資料夾；`.agents/skills` 是實體資料夾，裡面至少有一個 skill。這是 clone 之後還沒執行 `xa link` 的情況。
- 找 skill 時最多看 `.agents/skills` 的 50 個項目。
- 連結失效或指向別處時不回報；`xa doctor` 會回報。
- `xa link` 會拒絕的資料夾（見「專案指令不在 home 執行」）不回報。這個判斷不看 `CLAUDE_CONFIG_DIR`。
- `--agent` 目前只接受 `claude`。Copilot CLI 與 `agy` 也可能讀 `.claude/skills`，它們的規則還沒有實測。

兩句共同的規則：

- 回報的資料夾含有 `.git` 時寫 `at the repo root`，否則寫 `in the folder this session started in`。
- 不執行 git，也不執行其他程式。不跟隨連結。不印出檔案的內容。
- 不讀使用者層的設定檔。`--home` 與 `XA_HOME` 可以給，但不使用。
- 檢查時發生的錯誤不印出，結束代碼是 0。PATH 不存在也是 0。只有用法錯誤是 2。
- 句子只說檔案寫了什麼。xa 不知道是誰寫的，所以要不要接續、要不要執行 `xa link`，都由使用者決定。

Claude Code 的寫法（plugin 的 `hooks/hooks.json`，或你自己的 `settings.json`）：

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup|clear",
        "hooks": [
          { "type": "command", "command": "xa hook session-start --agent claude \"$CLAUDE_PROJECT_DIR\"", "timeout": 20 }
        ]
      }
    ]
  }
}
```

- `matcher` 讓它只在新的 session 與 `/clear` 之後執行。工作中途壓縮時不執行。
- plugin 的 hook 找不到 `bin/` 裡的程式，要寫完整路徑（研究 `25` §5，實測）。
- xa 不替你寫這個設定。其他三個工具的 hook 沒有實測。

## 全域層指令（選用）

這些指令修改家目錄裡各工具的設定。不執行它們，專案層也能正常使用（決策 `0010`）。

### `xa sync [--source FILE] [--only LIST] [--check] [--remove]`

把一份共用指令複製到每個工具的使用者層指令檔。

- 來源：`~/.agents/instructions/shared.md`。
- `--source` 開頭的 `~/` 代表 xa 的 home（有 `--home` 時就是它）。PowerShell 與 cmd 不會展開 `~`。
- 來源有 YAML frontmatter，或有 `@` 引用（定義同 `doctor`）時，exit 2。
- 行內 `@path` 指的檔是否存在，以 `~/.claude/rules/` 為基準判斷：Claude Code 讀的是那裡的 `xa-shared.md`，並從含引用的檔所在的資料夾解析相對路徑。`@~/` 從 home 算起。`@` 後面是資料夾時不算引用。
- `@` 後面是網路路徑時，不檢查它（理由同 `doctor`），直接當成引用拒絕。只看 `@` 後面的文字本身（以及展開 `~/` 之後的結果）：`--home` 在網路路徑上時，相對的 `@` 路徑照一般規則判斷。
- 來源和某個目標是同一個檔（含連結、硬連結）時，exit 2。
- `claude`：`~/.claude/rules/xa-shared.md`，整份由 xa 產生。
  - 已存在但內容是空的（或只有 BOM 與空白）時，也算 xa 的檔：sync 直接寫入，`--remove` 不改它。
- `codex`、`agy`、`copilot`：只改檔案內兩個 `xa:shared` 標記之間的區塊。
- 目標是唯讀、有多個硬連結、父路徑不是資料夾、或是指向允許寫入的地方以外的連結時，規劃階段就拒絕。`--dry-run`、`--check`、`doctor` 都看得到。
  - 允許寫入的地方是 home 與跟隨的資料夾（見「xa 跟隨哪些環境變數」），兩邊都用實際路徑比對。所以 home 本身經過連結時（例如 macOS 的 `/tmp`、`/var`），指向 home 內的連結照常寫入。
  - `CLAUDE_CONFIG_DIR`、`CODEX_HOME`、`COPILOT_HOME` 不符合規則時，那個工具的目標也列為被拒絕。
- 每個目標各自處理。一個失敗就印出原因，繼續處理其他目標，最後 exit 1。
- 寫入前重讀目標。和規劃時不同（被其他程式改過）就拒絕。
- `--only claude,codex`：只處理列出的工具。
- `--check`：有任何目標過期時結束代碼是 1。
- `--remove`：移除 xa 產生的檔案與區塊。
  - 原本是空檔（或只有空白、BOM）的檔，會被刪除。
  - 原本沒有結尾換行的檔，會多一個換行。
  - 目標是 symlink 時，保留連結，經由連結寫回剩下的內容。沒有剩下內容時，經由連結清空檔案，訊息是 `emptied (kept the symlink)`。之後 sync 與 `--remove` 都能照常執行。
  - 修改前的檔都有備份。

### `xa skills status [--json]`

列出使用者層每個 skills 目錄裡的 skill：在哪裡、是不是連結、內容雜湊。

- 也會指出失效的連結、內容不同的同名 skill，以及 `agy` 會優先採用的 `~/.gemini` 複本。
- `~/.claude/skills` 本身是連結時發 warning。xa 讓它保持真目錄，每個共用的 skill 各一個連結。
- `~/.claude/skills` 裡有殘留的 `.<名稱>.xa-old-<8 個十六進位字元>` 資料夾時發 warning（見 `xa skills share`）。只回報，不刪除。
- Windows 不分大小寫，同名不同大小寫算同一個 skill。
- skill 的名稱只差大小寫時（例如 `~/.agents/skills/Demo` 與 `~/.claude/skills/demo`）發 warning（`skill-name-case`）：Windows 與 macOS 把它們當成同一個名稱。請先把其中一個改名。
  - `share` 與 `link` 真的會拒絕時（見 `xa skills link`），warning 才這樣說，也不建議會被拒絕的指令。其他組合（例如 `~/.codex/skills/demo` 與 `~/.agents/skills/Demo`）只發 warning，照常建議 `xa skills link`。
  - 只比較 A 到 Z 的大小寫，其他字元必須完全相同（例如 `ſ` 不等於 `s`）。
- skill 資料夾裡只差大小寫的 `SKILL.md`（例如 `skill.md`）發 warning（`skill-md-case`）：Linux 上的工具看不到這個 skill，Codex 也用完整檔名比對（研究 `20` §3.4）。這種資料夾不算 skill，`share` 與 `link` 拒絕它，請改名成 `SKILL.md`。
- `~/.agents/skills/<名稱>/SKILL.md` 或 `~/.claude/skills/<名稱>/SKILL.md` 本身是 symlink 時發 warning（`skill-md-symlink`），內容同 `doctor`。xa 不跟隨這個連結，所以不知道它指向的檔讀不讀得到。`link` 照常執行。`share` 與 `unshare` 會搬資料夾：連結是相對路徑、而且用 `..` 離開 skill 資料夾時，搬移後它會指到別處，所以這兩個指令在搬移前拒絕（exit 2）。修法：把 `SKILL.md` 換成一般檔案，或把連結改成絕對路徑。xa 建立的資料夾連結不算。
- 有 error 時結束代碼是 1。

### `xa skills share NAME`

把 `~/.claude/skills/NAME` 搬到 `~/.agents/skills/NAME`，原位置改成連結。
之後四個工具都讀同一份。

- 兩邊都有而內容不同時，什麼都不改。
- 兩邊內容相同時，Claude 那一份 rename 進備份，再建立連結。
  - 備份在另一個磁碟時，先在 `~/.claude/skills` 內改名成 `.<NAME>.xa-old-<亂數>`。連結建好後，再複製到備份並刪除；刪除方式同 `xa link`。
- 成功後（含 `--dry-run`），處理 NAME 的殘留資料夾：條件與做法同 `xa link`，比對的對象是 `~/.agents/skills/NAME`。`xa skills link NAME` 也一樣。名稱只能是通過 NAME 規則、而且不含 shell 特殊字元的資料夾。
  - 請你自己刪除時，印出的是相對於 `~/.claude/skills` 的路徑。
  - `--dry-run` 依搬移後的狀態判斷殘留能不能刪除，說法和實際執行一致。
  - 移進備份或改名失敗時，什麼都不改，exit 2。
- 跨磁碟的搬移直接拒絕。
- 每完成一步就印出來。失敗時，訊息附上備份路徑。
- 回復也失敗時，訊息說明 skill 現在在哪裡、兩個失敗原因，以及怎麼手動還原。

### `xa skills unshare NAME`

`share` 的反向。移除連結，把 skill 搬回 `~/.claude/skills/NAME`。

### `xa skills link NAME`

`~/.agents/skills/NAME` 已存在時，在 `~/.claude/skills/NAME` 建立指向它的連結。

NAME 必須和磁碟上的名稱完全相同。只差在大小寫（A 到 Z）時 exit 2，並提示正確的名稱。
`~/.claude/skills` 與 `~/.agents/skills` 各有一份、名稱只差大小寫時，先把其中一個改名成一致，再執行指令。

## 結束代碼

| 代碼 | 意思 |
|---|---|
| 0 | 成功 |
| 1 | 有目標被拒絕或失敗、`init` 有一步停下來、`--check` 發現差異、`doctor` 或 `skills status` 有 error，或開始修改後才發生錯誤 |
| 2 | 沒有改任何東西。例如來源不存在、名稱不合法、在 home 執行專案指令、規劃時發現衝突，或 `xa mcp` 需要你用 `--from` 或 `--prune` 選擇 |
| 130 | 被中斷（Ctrl+C）。上方的輸出列出已完成的步驟 |

開始修改後才失敗時，訊息會說明哪些步驟已完成，以及備份在哪裡。

`xa hook session-start` 是例外：只有用法錯誤是 2，其他情況都是 0。

## git 是否忽略

`init`、`doctor` 與 `mcp` 問的問題不同。

`init` 與 `doctor`：repo 的 `.gitignore` 有沒有忽略它？只有 `.gitignore` 會跟著 clone，所以 `.git/info/exclude` 與全域 excludes 檔不算。

- 在暫存資料夾建立一個空的 git repo（不用模板），只複製從 repo 根目錄到專案路徑上的 `.gitignore`，在那裡執行 `git check-ignore --no-index -v`。所以 `.git/info/exclude`、全域 excludes 檔、repo 的 config 都不影響結果，連結存不存在也不影響。指向 repo 外的 `.gitignore` 與連結不複製。
- 做成連結的 skill 資料夾（`.claude/skills` 或 `.agents/skills`）用兩種角度問：當成資料夾（Windows 的 git 把 junction 當成資料夾），也當成檔案（Linux 與 macOS 的 git 把 symlink 當成檔案）。兩種都忽略才算已忽略。
  - 所以結尾有 `/` 的 `.claude/skills/` 不算涵蓋它，經由上層資料夾（例如 `.claude/`）才算。原因（實測，Git for Windows 2.45.1）：同一條規則在 Windows 有效，在 Linux 與 macOS 無效，隊友會把連結提交上去。
- 明確的 `!` 規則：去掉開頭的 `!`、開頭的 `/`、結尾的 `/` 之後，不含 `*`、`?`、`[`，而且就是該路徑（例如 `HANDOFF.md` 或 `.claude/skills`）。不含 `/` 的規則用檔名比對，例如 `!HANDOFF.md`。只有這種規則算明確取消忽略：`init` 不補但發 warning，`doctor` 發 warning。
- 其他 `!` 規則（萬用字元、上層資料夾）算「沒有忽略」：`init` 在檔尾補上 xa 的行，`doctor` 照同樣的方式回報。
  - 例外：比專案根目錄更深的 `.gitignore`（例如 `.claude/.gitignore`）裡的 `!` 規則。git 先看較深的檔，補在根目錄的行壓不過它，所以算明確取消忽略，只回報。
- 沒有忽略的路徑，另外用 `git ls-files` 問是否已被追蹤。已追蹤時，`doctor` 與 `mcp` 一次列出要加的行與 `git rm --cached`。
- 已有規則但已被追蹤的檔：一般的 `git check-ignore` 說沒忽略、`--no-index` 說忽略時，就是已追蹤：`doctor` 建議 `git rm --cached`。

`mcp`：這台機器上的 git 會不會忽略它？被忽略的 `.mcp.json` 只在這台機器上，所以個人規則也算。

- 執行 `git check-ignore`。所有 `.gitignore`、`.git/info/exclude`、全域 excludes 檔、萬用字元與 `!` 規則都算。
- 已被 git 追蹤的檔算「沒忽略」，因為它的修改仍會被提交。

共通：

- 只從 PATH 上的絕對路徑找 git，不用目前目錄裡的 git。不經過 shell，有 timeout。
- 加上 `-c core.fsmonitor=false`、`-c safe.bareRepository=explicit`、`-c core.virtualFilesystem=`：擋住 repo 的設定讓 git 執行指令的三種已知做法，專案裡內嵌的 bare repo 也不會被採用。實測：一般的 `git check-ignore` 會執行 `core.fsmonitor` 指向的程式，加了這些設定就不會。這不是完整的保證，見下一項。
- 限制：專案自己帶著 `.git/`（例如從壓縮檔解開，不是 `git clone`）時，xa 呼叫的 git 會採用它的 config。`git clone` 產生的 config 不受 repo 內容控制。
  - config 可以讓 git 執行指令。已重現的做法：partial clone 的設定加上 `core.sshCommand`，再讓 index 缺少物件；`xa doctor` 與 `xa mcp` 都會觸發（Windows git 2.45.1、WSL git 2.43.0）。
  - config 可以讓 git 讀網路路徑，例如 `core.excludesFile`、`include.path`；內容是 `gitdir:` 的 `.git` 檔也可以。
  - `core.worktree` 可以讓 xa 採用專案上層的 `.gitignore`。
  - 所以不要在來路不明、又自帶 `.git/` 的資料夾執行 xa。見「限制」。
- 限制：`safe.bareRepository` 需要 git 2.38 以上，舊版會忽略它。
- 沒有 git、不是 git repo、逾時，或 git 回報錯誤時，改讀專案的 `.gitignore`：
  - 只做整行比對，不認得萬用字元。開頭的 `/` 可有可無。
  - 結尾有 `/` 的行只對資料夾有效。連結一樣用兩種角度判斷，所以 `.claude/skills/` 不算涵蓋 `.claude/skills`。
  - 和 git 一樣：寫上層資料夾（例如 `.claude/`）的行排除裡面的一切，之後寫路徑本身的 `!` 行救不回來。否則由寫路徑本身的最後一行決定。
  - `!` 行套用同樣的「明確」定義。

## 安全設計

- 不覆寫使用者的檔案。整份產生的檔，第一行必須是 xa 標頭；區塊模式只改標記之間的內容。
  - 例外：`.agents/mcp_config.json` 是 JSON，沒有標頭。它以 server 名稱判斷歸屬，見 `xa mcp`。
  - 例外：`xa init` 把 `CLAUDE.md` 的內容搬到 `AGENTS.md`，`CLAUDE.md` 剩下一行 `@AGENTS.md` 與其他工具的區塊。內容一行都不會少，兩個檔都先備份。
  - 例外：`xa mcp` 改寫 `.mcp.json`，只在你加 `--from codex` 或 `--from agy` 時，而且先備份。
- 修改或刪除檔案前，先備份。見下一節。
- 原子寫入：先寫同目錄的 `.xa-tmp` 暫存檔，再取代原檔。暫存檔不會是唯讀。
- 寫入前重讀目標，和規劃時讀到的內容比對。
- 不取代唯讀的檔、有多個硬連結的檔，以及不是一般檔案的項目。
- 保留原檔的換行格式（CRLF 或 LF）與 UTF-8 BOM。
- 移除 junction 用 `os.rmdir`，移除 symlink 用 `os.unlink`。不會對連結使用 `shutil.rmtree`，所以不會刪到目標的內容。
- 清除唯讀屬性不會穿過連結。Windows 只改 junction 本身；其他系統遇到連結就不改權限。
- 建立連結不呼叫外部程式。
- 資料夾用 rename 搬移。中斷時不會留下半份。
- 寫入路徑必須在 home、專案目錄，或 `CLAUDE_CONFIG_DIR`、`CODEX_HOME`、`COPILOT_HOME` 指向的資料夾內（後三者只在沒有 `--home`、`XA_HOME` 時）。目標檔本身是 symlink 時，目標與這些根都取真實路徑再比較。專案內的連結會檢查實際指向的位置；讀 `.mcp.json` 與 `.gitignore` 前也會檢查。路徑跑到外面時，訊息會指出是哪一段連結。
- 輸出前把名稱、路徑裡的控制字元轉成 `\xNN`。TAB 除外，以保留 diff 與表格的排版。
- 建議的指令只放入只含安全字元的路徑與 skill 名稱。含有 shell 會處理的字元時，指令改用佔位字（例如 `xa skills link <the name below>`），路徑或名稱單獨印成一行，請你自己加引號。刪除殘留資料夾時，xa 不印出任何刪除指令。
  - PowerShell 把排版引號（U+2018 到 U+201F，例如 `‘`、`’`、`“`、`”`）當成引號，所以它們也算不安全的字元。
- repo 裡的任何檔案都不應該讓 `doctor`、`mcp`、`init`、`link` 以 traceback 結束。巢狀太深的檔走「無法解析」的路徑；萬一還是遇到太深的遞迴，xa 印出一行錯誤並以代碼 1 結束。
- 不開啟從檔案內容讀到的網路路徑（`\\server\share`、`//server/share`、`\\?\UNC\`、`\\.\`、NT 寫法的 `\??\UNC\` 與 `\??\GLOBALROOT\Device\Mup\` 等，斜線方向都算），只看字串判斷：開啟它可能把 Windows 的登入資訊送給那台機器。適用：`AGENTS.md` 與共用指令來源裡的 `@` 路徑、產生檔標頭記錄的來源路徑。
  - 不在範圍內：專案裡指向網路位置的連結本身（例如 `AGENTS.md` 是 symlink）。這種連結要在可以建立 symlink 的環境 checkout 才會出現。
- skill 名稱只能是單一資料夾名稱：不能有 `/`、`\`、`:`、`..`，不能以 `.` 開頭，不能以 `.` 或空白結尾。

## 連結的寫法

- Windows：junction，一律存絕對路徑（junction 不能存相對路徑）。
- Linux 與 macOS：symlink。專案層與使用者層用同一條規則：
  - 先取實際路徑：`real_parent = realpath(連結所在的資料夾)`、`real_target = realpath(目標)`。
  - 兩者都在同一個根目錄底下時（專案層是專案根目錄的實際路徑，使用者層是 home 的實際路徑），存 `relpath(real_target, real_parent)`。
  - 否則存目標的絕對實際路徑。例如 `<claude>` 在 home 外時（`CLAUDE_CONFIG_DIR`），`<claude>/skills/<名稱>` 存 `~/.agents/skills/<名稱>` 的絕對實際路徑。
  - 用實際路徑的原因：系統從連結「實際所在」的資料夾解析相對路徑。例如 `~/.claude` 是指向 `~/dotfiles/claude` 的 symlink 時，`~/.claude/skills/x` 存的是 `../../../.agents/skills/x`；`~/.claude` 與 `~/.agents` 都指向同一個 dotfiles 資料夾時，存 `../../agents/skills/x`。
- 讀連結時，相對的內容從連結所在資料夾的實際路徑算起，再用使用者看得懂的路徑顯示。
- 已經正確的連結（相對或絕對）都算 OK，不會重建。

## 備份

- 位置：`~/.agents/xa/backups/<時間>/`，保留相對於 home 的路徑。
- 專案的檔放在 `projects/<專案資料夾名>/` 底下。
- `CLAUDE_CONFIG_DIR`、`CODEX_HOME`、`COPILOT_HOME` 指向的資料夾在 home 外時，放在 `env-CLAUDE_CONFIG_DIR/`、`env-CODEX_HOME/`、`env-COPILOT_HOME/` 底下。
- 備份可能含機密，例如舊的 `.codex/config.toml` 裡的 `env` 值。
- 非 Windows：備份資料夾的權限是 0700。
- 備份隨時可以刪除。xa 不會自動清理。

## 限制

### xa 用在你信任的 repo

xa 的設計對象是你自己的 repo，以及從可信來源 `git clone` 的 repo（決策 `0011`）。在來路不明的 repo 執行 xa 不安全，下面的已知問題沒有修。除了標明「沒有重現」的一項，每一項都在 2026-12-19 的複查重現過。

會被惡意 repo 利用的：

- 專案自帶的 `.git/` 可以讓 xa 呼叫的 git 執行指令（見「git 是否忽略」的限制）。
- `.codex/config.toml` 在 xa 區塊外的工具核准：`xa mcp` 拒絕寫入時（標記損壞、巢狀太深、`agy` 的檔多一個 server）不會列出它們。`xa doctor` 也不列。
- 輸出只跳脫控制字元。U+202E 這類 Unicode 排版字元會原樣印出，過長的名稱也不截斷。`.gitignore` 的規則文字會放進訊息，所以有效的規則可以夾帶誤導的句子。
- `.agents` 是指向專案外的連結時，`xa link` 會建立指向外面的連結，`xa doctor` 把外面的 skill 當成專案的 skill 列出，而且不報錯。
- `SKILL.md` 與 `HANDOFF.md` 的 frontmatter 解析遇到很長的行會變慢。實測（這台機器）：一行有 4 萬個空白時約 3 秒，1 萬個時約 0.3 秒，越長越慢。
- 在 Linux、macOS 上，專案的 `.gitignore` 是 FIFO（具名管道）時，`xa doctor` 會卡 15 秒才繼續。
- 沒有重現：刪除殘留資料夾的過程中，有人在本機同時把子資料夾換成連結時，xa 可能刪到連結的目標。靜態的 repo 做不到這件事。
- 遮罩只是盡量做。已知會漏：黏在一起的 `-HAuthorization: Bearer x`、`--env=NAME=VALUE`、`-u user:pass`、單獨出現的 token。已知會多遮：`--connect-timeout 30`、`PORT=8080` 這類一般的值。

正常使用也可能遇到的：

- 其他工具自動產生、但沒有成對標記的內容，`xa init` 會當成你自己的內容。
- 經由 junction 或 symlink 開啟「repo 子資料夾裡的專案」時，`.gitignore` 的根會算錯。`xa init` 每執行一次就再補一次同樣的行；連結所在的資料夾另有 `.gitignore` 時，`xa init` 可能回報 OK 而沒有補行。用真實路徑開啟專案就不會發生。
- 專案的 `.gitignore` 本身是 symlink 時，git 不讀它，`xa init` 每執行一次就再補一次同樣的行。
- 較深的 `.gitignore`（例如 `.claude/.gitignore`）讀不到時，xa 改用只做整行比對的讀法，可能多補一行。
- 在 Windows 上，`.gitignore` 的判斷不分大小寫。規則寫成 `handoff.md` 時，xa 判斷已忽略而不補行；Linux 的隊友 clone 後，`HANDOFF.md` 不會被忽略。
- `skill-name-case` 只比 A 到 Z 的大小寫。`É` 與 `é` 這類名稱在 Windows 與 macOS 也會衝突，xa 偵測不到。`xa skills link` 的「名稱必須完全相同」也一樣：磁碟上是 `CAFÉ` 時，`xa skills link café` 會成功，連結的名稱是 `café`。
- xa 不跟隨 `SKILL.md` 的 symlink。連結已經失效時，`xa skills status` 仍把那個資料夾列為 skill，`xa skills link` 也會連結它，但工具讀不到。
- skill 資料夾可以進入、但不能列出內容時（例如權限是 0311），`xa skills status` 不列出它，也不發任何訊息。
- 加了 `--home`、而專案在真的家目錄底下時，`xa doctor` 往上檢查 `CLAUDE.md` 會把真的 `~/.claude/CLAUDE.md` 報成 `claude-md-shadows-agents-md`。它只檢查，不寫入。

沒有實測的環境：

- macOS。
- Linux 上的 Python 3.11（實測的是 WSL 的 Python 3.12.3）。
- Linux 上的 `agy`。
- `agy` 在 Linux、以及 macOS 上的所有工具，能不能讀到整個是 symlink 的 `.agents/skills`。Windows 的 junction（研究 `09` §4.1、`16`）與 Linux 的 Codex、Copilot CLI（研究 `23`）有實測。

### 其他

- Copilot CLI 的 `--config-dir` 是命令列選項，xa 看不到。
- Windows 與 WSL 是兩個家目錄。在 Windows 執行的 xa 寫的檔，WSL 內的工具讀不到，反過來也一樣。
- 在 WSL 設 `CODEX_HOME=/mnt/c/...` 來共用 Codex 設定時，兩邊的 xa 會寫同一個 `AGENTS.md`；兩邊的 `shared.md` 不同時會互相覆蓋。
- `CLAUDE_CONFIG_DIR` 是空字串、或寫在 managed settings 時，Claude Code 的行為沒有測過。xa 把空字串當成沒有設定，也不讀 managed settings。
- 在 Linux、macOS 上，Claude Code 的 `settings.json` 把 `CLAUDE_CONFIG_DIR` 寫成含 NUL 或不成對 surrogate 的字串時，xa 的每個指令都以 traceback 結束。Windows 上 xa 回報資料夾不存在。
- `settings.json` 把 `CLAUDE_CONFIG_DIR` 寫成 `\\?\C:\...` 這種本機路徑時，xa 把它當成網路路徑而拒絕。寫成 `C:\...` 就可以。
- `settings.json` 有 UTF-8 BOM 時，xa 照樣讀它並跟隨 `CLAUDE_CONFIG_DIR`。Claude Code 接不接受有 BOM 的 `settings.json` 沒有測過。
- agy 不列出本身是連結的 skill 資料夾：只在 Windows 實測過（agy 1.5.30），所以相關的訊息標明 `(tested on Windows)`。
- `SKILL.md` 本身是 symlink 時，Claude Code 與 Copilot CLI 會不會列出那個 skill 沒有測過。

## 開發

```bash
cd kit
uv run pytest --cov=xa --cov-report=term-missing
uv run mypy
uv run mypy src --platform linux
uv run mypy src --platform darwin
uv run ruff check src tests
```

- ruff 用 `uv.lock` 鎖住的版本與它的預設規則。不使用 `ruff format`。
- mypy 也要以 Linux 與 macOS 為目標檢查：只在 Windows 存在的 API 必須放在 `sys.platform == "win32"` 的判斷裡。
- `tests/fixtures` 以 Python 3.9 檢查：e2e 用 PATH 上的 `python` 啟動 MCP 探針。

`tests/e2e` 會呼叫真正的 agent，需要設定 `XA_E2E=1` 才會執行。
