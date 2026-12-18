# xa

`xa` 讓四個 coding agent 共用指令、skills 與 MCP 設定：
Claude Code、Codex CLI、Antigravity CLI（`agy`）、GitHub Copilot CLI。
名稱是 cross-agent 的縮寫：x 代表 cross，a 代表 agent。

指令分成兩層（決策 `0010`）：

- 專案層：`init`、`link`、`mcp`、`doctor`。前三個只改專案資料夾，隊友 clone 後也能用。`doctor` 只檢查，不修改。
- 全域層（選用）：`sync`、`skills`。它們修改家目錄裡各工具的設定。xa 只在你執行這兩個指令時，才修改家目錄的檔案。

## 安裝

需要 Python 3.11 以上與 uv。在 repo 根目錄執行：

```bash
uv tool install ./kit
xa --version
```

不想安裝時：

```bash
uv run --project kit xa --help
```

## 共通選項

- `--home DIR`：把 DIR 當成 home。也可以設環境變數 `XA_HOME`。預設是真正的 home。
- 沒有 `--home` 也沒有 `XA_HOME` 時，xa 跟隨 `CODEX_HOME` 與 `COPILOT_HOME`（有設時）：
  - `sync` 的 codex、copilot 目標。
  - `skills status` 與 `doctor` 掃描 `$CODEX_HOME/skills` 與 `$COPILOT_HOME/skills`。
- 有 `--home` 或 `XA_HOME` 時，忽略這兩個變數。
- `--dry-run`：會改檔的指令都有。只印出將做的事與 diff，不寫任何檔。
- `xa --version`：印出版本。

## 專案層指令

這些指令只改專案資料夾。`doctor` 也會檢查全域層，但不修改任何檔案。

### `xa init [PATH]`

建立共用的專案結構。PATH 預設是目前目錄。

1. 複製模板到 PATH：`AGENTS.md` 與 `.agents/skills/` 底下的 `handoff`、`resume`。已存在的檔一律跳過，並列出來。
2. 確保 repo 的 `.gitignore` 忽略 `HANDOFF.md` 與 `.claude/skills`。還沒忽略的，才補上 `/HANDOFF.md` 或 `.claude/skills`。
   - 只寫在 `.git/info/exclude` 或全域 excludes 檔的規則不算，因為隊友的 clone 沒有它們。
   - `.gitignore` 用 `!` 規則明確取消忽略的，不補，並印出說明。
   - 判斷方式見「git 是否忽略」。
3. 執行 `xa link`。
4. 印出摘要。接著請執行 `xa doctor`。

交接檔是 repo 根目錄的 `HANDOFF.md`。Codex 的沙盒不能寫 `.agents/`。
舊的 `.agents/HANDOFF.md` 行不會被移除；`doctor` 會提醒。

### 專案指令不在 home 執行

`init`、`link`、`mcp` 在下列情況 exit 2，沒有 `--force`：

- PATH 是 home（`--home` 或真正的 home），或是它們的上層。
- PATH 的 `.claude` 或 `.agents` 和 home 的是同一個資料夾。

使用者層的 skill 請用 `xa skills share` 與 `xa skills link`。

### `xa link [PATH] [--migrate]`

讓 Claude Code 看到 `.agents/skills`。

- 建立 `.agents/skills`。
- 把 `.claude/skills` 做成指向 `.agents/skills` 的連結：Windows 是 junction，其他系統是 symlink。
- `.claude` 與 `.agents` 是同一個資料夾，或一個在另一個裡面時，拒絕。
- `.claude/skills` 是有內容的真目錄時，需要加 `--migrate`。
- `--migrate` 先檢查全部。有同名但內容不同的 skill、散落的檔案，或要跨磁碟搬移，就整個中止，不改任何東西。
- 搬移用 rename，不會「先複製再刪除」。每完成一步就印出來。
- 和 `.agents/skills` 內容相同的 skill，會隨 `.claude/skills` 一起 rename 進備份。
- 備份在另一個磁碟時，先在 `.claude/` 內改名成 `.skills.xa-old-<亂數>`。連結建好後，再複製到備份並刪除。
- 刪除這種副本時，先刪每個 skill 的 `SKILL.md`（不分大小寫），再刪其他內容。中斷時，不會留下會被當成 skill 的半份。
- 刪除失敗或被中斷時，說明殘留資料夾在哪裡，以及怎麼處理。
- 殘留資料夾（`.claude/.skills.xa-old-<8 個十六進位字元>`）由 `xa link` 收尾。連結已經就位（OK 或剛建立）後才處理；拒絕時只回報。
  - 殘留裡的每個檔，在 `.agents/skills` 的同一位置都有內容相同的檔時，先備份再刪除，並印出來。殘留通常是刪到一半的副本，所以逐檔比對；殘留裡少掉的檔不影響。
  - 殘留裡有連結（junction 或 symlink）、有檔不在 `.agents/skills`，或內容不同時，不刪除。印出 warning，並把資料夾路徑單獨印成一行，請你檢查後自己刪除。
  - 比對時不走進任何連結。
  - xa 不印出可以直接貼上執行的刪除指令：資料夾名稱可能夾帶 shell 語法。
  - 只認 xa 自己取的名稱。其他名稱的資料夾不會被當成殘留，也不會被刪除。
- 建立連結失敗時，把移出去的 `.claude/skills` 搬回原位。搬回也失敗時，訊息說明內容在哪裡、兩個失敗原因，以及怎麼手動還原。
- 還沒改任何東西就失敗時（例如移進備份失敗），exit 2。

### `xa mcp [PATH] [--check] [--prune] [--show-secrets]`

從專案的 `.mcp.json` 產生其他工具的 MCP 設定：

- Codex：`.codex/config.toml` 內兩個 `xa:mcp` 標記之間的區塊。專案要被 trusted，Codex 才會讀。
- `agy`：`.agents/mcp_config.json`，整份由 xa 產生。
- SSE server 會略過。值裡有 `${` 時會提醒，因為各工具展開環境變數的方式不同。

Claude Code 與 Copilot CLI 直接讀 `.mcp.json`。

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

- xa 產生的 server，區塊外只能有 `[mcp_servers.<server>.tools.<tool>]` 表。TOML 的各種引號寫法都認得。
- 其他表會讓 codex 目標被拒絕，例如 `[mcp_servers.<server>]`、`[mcp_servers.<server>.env]`、`[[...]]`。
- 寫入前用 `tomllib` 解析整份結果。不合法就拒絕，不寫入。
- 孤兒：xa 原本產生的 server 不再產生（從 `.mcp.json` 移除，或被略過），區塊外卻還有它的 `tools` 表時，拒絕，不寫入。處理方式二選一：刪除那些表，或把 server 留在 `.mcp.json`。
  - 原因：結果會是只有 `tools`、沒有 `command` 或 `url` 的 server。Codex 會整份設定讀不了，`codex mcp list` 失敗：`invalid transport in mcp_servers.<server>`（實測，codex-cli 0.178.0）。
- xa 沒產生過的 server 不受影響。例如 `~/.codex/config.toml` 定義了 server，專案只加它的 `tools` 表：Codex 會合併兩層設定，照常列出這個 server（實測）。

`.agents/mcp_config.json` 的歸屬：

- 檔內的每個 server 都由 `.mcp.json` 產生。同名的條目照 `.mcp.json` 重寫；內容有變的會印出 `replaced: <名稱>`。
- 檔內有 xa 不會寫的 server（`.mcp.json` 沒有，或是被略過的 SSE server）時，exit 2，什麼都不寫。處理方式三選一：搬進 `.mcp.json`、手動刪除、加 `--prune`。
- `--prune`：刪除那些條目（有備份），並逐一印出 `pruned: <名稱>`。

機密：

- diff 裡可能是機密的值顯示成 `***`，並印一則 note。加 `--show-secrets` 才顯示原值。遮罩的範圍：
  - `env` 與 `headers` 的每個值。
  - URL（`url`、`serverUrl`）裡的帳號密碼，以及每一個 query 值。
  - `args` 裡，名稱含 key、token、secret、password、auth 或 bearer 的旗標（不分大小寫）後面的值。`--flag value` 與 `--flag=value` 都算。
  - 遮罩只是盡量做，認不出的寫法就會漏掉。真正的保護是下面的 gitignore 規則。
- `.codex/config.toml` 的 diff 不顯示上下文行，xa 區塊外的行一律遮住，並另外印一則 note 說明。使用者自己的設定可能含有機密。`--show-secrets` 也會顯示這些行。
- `env` 或 `headers` 有不含 `${` 的值時，發 warning：值會被複製到 `.codex/config.toml` 與 `.agents/mcp_config.json`。
- git 忽略 `.mcp.json` 時，兩個輸出檔也必須被忽略，不管值放在哪裡。否則 exit 2，並列出要加進 `.gitignore` 的行。原因：輸出檔會複製 `.mcp.json` 的每一個值，機密可能在 `env`、`headers`、`args` 或 `url`。判斷方式見「git 是否忽略」。
  - 輸出檔已被 git 追蹤時，加規則沒有用。改列出 `git rm --cached <檔>`，磁碟上的檔會保留。
- 非 Windows：新建的輸出檔用「umask 允許的權限 & `.mcp.json` 的權限」。已存在的檔用「舊權限 & `.mcp.json` 的權限」，只會收緊，不會放寬。

### `xa doctor [PATH] [--no-global] [--json]`

檢查專案與使用者層的設定。不寫任何檔。每個發現有等級、代號、訊息與建議的修正。

- 有 error 時結束代碼是 1。
- `--json` 輸出 JSON 陣列。
- `--no-global` 只檢查專案，略過使用者層的檢查。
- `AGENTS.md`：超過 24,000 bytes 是 error；超過 80 行是 warning。
- `AGENTS.md` 的引用：行首的 `@path` 或 `@[...](...)`，以及程式碼以外、檔案確實存在的 `@path`，都是 warning。Claude Code 會展開它們，其他工具不會。`@~/` 開頭的路徑從 home 算起。`@` 後面是資料夾時不算。
- `.gitignore`：repo 的 `.gitignore` 沒有忽略 `HANDOFF.md` 或 `.claude/skills` 時發 warning。只寫在 `.git/info/exclude` 或全域 excludes 檔的規則不算。
  - `.gitignore` 用 `!` 規則取消忽略時發 info（`gitignore-entry-unignored`）。那是使用者明確的選擇，doctor 只提出來，不要求改回。
  - 規則在 `.gitignore` 裡，但檔案已被 git 追蹤時，規則沒有作用，發 warning（`gitignore-entry-tracked`），建議 `git rm --cached HANDOFF.md`（資料夾加 `-r`）。磁碟上的檔會保留。
  - 判斷方式見「git 是否忽略」。
- `.claude/` 內有殘留的 `.skills.xa-old-*` 資料夾時發 warning（見 `xa link`）。doctor 只回報，不刪除。
- `AGENTS.md` 的 `@` 後面是網路路徑（`\\server\share\...`、`//server/...` 等）時發 warning，而且不檢查它：在 Windows 上，開啟這種路徑可能把你的登入資訊（NTLM hash）送給那台機器。
- 根目錄的 `HANDOFF.md` 是 `status: open` 時，發 info。
- 用 `--source` 同步過時，從產生的檔讀回來源路徑來比對。讀回的路徑是網路路徑時，不開啟它，改發 info。
- 同步的目標不存在時發 info（`sync-target-missing`），建議 `xa sync --only <工具>`：你可能沒有用那個工具。
- 已存在、但內容過時的目標才發 warning。建議的指令只更新已存在的目標：有目標不存在時，用 `--only` 列出過時的目標，避免建立你沒建立的檔。
- 建議的同步指令：來源是預設值時不加 `--source`；其他來源加 `--source "<絕對路徑>"`。
  - 路徑含有 shell 會處理的字元（例如 `$`、`` ` ``、`'`、`"`、`%`、`!`、`&`、`;`、括號）時，不放進指令。指令寫 `--source <the path below>`，路徑單獨印成一行，請你自己加引號。
- 目標記錄的來源不只一個、預設來源又不存在時，只說預設來源不存在，並列出每個目標記錄的來源。
- 在 home 執行時，不建議 `xa link`，改指向 `xa skills`。
- 環境變數：`COPILOT_HOME`、`CLAUDE_CONFIG_DIR` 有設時發 warning（沒有 `--home`、`XA_HOME` 時才檢查）。
  - `COPILOT_HOME` 的建議：取消設定，或自己把 skill 連到（或複製到）`<COPILOT_HOME>/skills`。xa 不管理那個資料夾。
- codex 資料夾有非空的 `AGENTS.override.md` 時發 warning。建議指向 Codex 實際讀的 `AGENTS.md`（跟隨 `CODEX_HOME`）。

## 全域層指令（選用）

這些指令修改家目錄裡各工具的設定。不執行它們，專案層也能正常使用（決策 `0010`）。

### `xa sync [--source FILE] [--only LIST] [--check] [--remove]`

把一份共用指令複製到每個工具的使用者層指令檔。

- 來源：`~/.agents/instructions/shared.md`。
- `--source` 開頭的 `~/` 代表 xa 的 home（有 `--home` 時就是它）。PowerShell 與 cmd 不會展開 `~`。
- 來源有 YAML frontmatter，或有 `@` 引用（定義同 `doctor`）時，exit 2。
- 行內 `@path` 指的檔是否存在，以 `~/.claude/rules/` 為基準判斷：Claude Code 讀的是那裡的 `xa-shared.md`，並從含引用的檔所在的資料夾解析相對路徑。`@~/` 從 home 算起。`@` 後面是資料夾時不算引用。
- `@` 後面是網路路徑時，不檢查它（理由同 `doctor`），直接當成引用拒絕。
- 來源和某個目標是同一個檔（含連結、硬連結）時，exit 2。
- `claude`：`~/.claude/rules/xa-shared.md`，整份由 xa 產生。
  - 已存在但內容是空的（或只有 BOM 與空白）時，也算 xa 的檔：sync 直接寫入，`--remove` 不改它。
- `codex`、`agy`、`copilot`：只改檔案內兩個 `xa:shared` 標記之間的區塊。
- 目標是唯讀、有多個硬連結、父路徑不是資料夾、或是指向 home 外的連結時，規劃階段就拒絕。`--dry-run`、`--check`、`doctor` 都看得到。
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
- 有 error 時結束代碼是 1。

### `xa skills share NAME`

把 `~/.claude/skills/NAME` 搬到 `~/.agents/skills/NAME`，原位置改成連結。
之後四個工具都讀同一份。

- 兩邊都有而內容不同時，什麼都不改。
- 兩邊內容相同時，Claude 那一份 rename 進備份，再建立連結。
  - 備份在另一個磁碟時，先在 `~/.claude/skills` 內改名成 `.<NAME>.xa-old-<亂數>`。連結建好後，再複製到備份並刪除；刪除方式同 `xa link`。
- 成功後（含 `--dry-run`），處理 NAME 的殘留資料夾：條件與做法同 `xa link`，比對的對象是 `~/.agents/skills/NAME`。`xa skills link NAME` 也一樣。名稱只能是通過 NAME 規則、而且不含 shell 特殊字元的資料夾。
  - 移進備份或改名失敗時，什麼都不改，exit 2。
- 跨磁碟的搬移直接拒絕。
- 每完成一步就印出來。失敗時，訊息附上備份路徑。
- 回復也失敗時，訊息說明 skill 現在在哪裡、兩個失敗原因，以及怎麼手動還原。

### `xa skills unshare NAME`

`share` 的反向。移除連結，把 skill 搬回 `~/.claude/skills/NAME`。

### `xa skills link NAME`

`~/.agents/skills/NAME` 已存在時，在 `~/.claude/skills/NAME` 建立指向它的連結。

NAME 必須和磁碟上的名稱完全相同。只差在大小寫時 exit 2，並提示正確的名稱。
`~/.claude/skills` 與 `~/.agents/skills` 各有一份、名稱只差大小寫時，先把其中一個改名成一致，再執行指令。

## 結束代碼

| 代碼 | 意思 |
|---|---|
| 0 | 成功 |
| 1 | 有目標被拒絕或失敗、`--check` 發現差異、`doctor` 或 `skills status` 有 error，或開始修改後才發生錯誤 |
| 2 | 沒有改任何東西。例如來源不存在、名稱不合法、在 home 執行專案指令、規劃時發現衝突 |
| 130 | 被中斷（Ctrl+C）。上方的輸出列出已完成的步驟 |

開始修改後才失敗時，訊息會說明哪些步驟已完成，以及備份在哪裡。

## git 是否忽略

`init`、`doctor` 與 `mcp` 問的問題不同。

`init` 與 `doctor`：repo 的 `.gitignore` 有沒有忽略它？只有 `.gitignore` 會跟著 clone，所以 `.git/info/exclude` 與全域 excludes 檔不算。

- 執行 `git check-ignore --no-index -v`，看決定結果的規則來自哪個檔。
- 規則來自 repo 內的 `.gitignore`，而且不是 `!` 規則，才算已忽略。
- 是 `.gitignore` 的 `!` 規則時，算明確取消忽略：`init` 不補，`doctor` 發 info。
- 已被追蹤的檔也照規則判斷。一般的 `git check-ignore` 說沒忽略、`--no-index` 說忽略時，就是已追蹤：`doctor` 建議 `git rm --cached`。
- 決定結果的規則不是來自 repo 的 `.gitignore` 時，另外用下面的退回方式讀專案的 `.gitignore`。例如 `.git/info/exclude` 忽略了上層的 `.claude/`，git 就不再看 `.gitignore` 對 `.claude/skills` 的規則。
- 結尾有 `/` 的規則只對資料夾有效，所以 `.claude/skills/` 不算涵蓋 `.claude/skills`，因為它是連結。經由上層資料夾（例如 `.claude/`）才算。
  - 原因（實測，Git for Windows 2.45.1）：Windows 上的 git 把 junction 當成資料夾，`.claude/skills/` 對它有效；Linux 與 macOS 的 git 把 symlink 當成檔案，同一條規則就無效，隊友會把連結提交上去。

`mcp`：這台機器上的 git 會不會忽略它？被忽略的 `.mcp.json` 只在這台機器上，所以個人規則也算。

- 執行 `git check-ignore`。所有 `.gitignore`、`.git/info/exclude`、全域 excludes 檔、萬用字元與 `!` 規則都算。
- 已被 git 追蹤的檔算「沒忽略」，因為它的修改仍會被提交。

共通：

- 只從 PATH 上的絕對路徑找 git，不用目前目錄裡的 git。不經過 shell，有 timeout。
- 加上 `-c core.fsmonitor=false`、`-c safe.bareRepository=explicit`、`-c core.virtualFilesystem=`：repo 的設定不能讓 git 執行指令，專案裡內嵌的 bare repo 也不會被採用。實測：一般的 `git check-ignore` 會執行 `core.fsmonitor` 指向的程式，加了這些設定就不會。
- 限制：專案自己帶著 `.git/`（例如從壓縮檔解開，不是 `git clone`）時，它的 config 仍然可以讓 git 讀網路路徑，例如 `core.excludesFile`。`git clone` 產生的 config 不受 repo 內容控制。
- 沒有 git、不是 git repo、逾時，或 git 回報錯誤時，改讀專案的 `.gitignore`：
  - 只做整行比對，不認得萬用字元。開頭的 `/` 可有可無。
  - 結尾有 `/` 的行只對資料夾有效，所以 `.claude/skills/` 不算涵蓋 `.claude/skills`，因為它是連結。
  - 符合路徑本身或它上層資料夾（例如 `.claude/`）的最後一行決定結果。`!` 開頭的行表示取消忽略。

## 安全設計

- 不覆寫使用者的檔案。整份產生的檔，第一行必須是 xa 標頭；區塊模式只改標記之間的內容。
  - 例外：`.agents/mcp_config.json` 是 JSON，沒有標頭。它以 server 名稱判斷歸屬，見 `xa mcp`。
- 修改或刪除檔案前，先備份。見下一節。
- 原子寫入：先寫同目錄的 `.xa-tmp` 暫存檔，再取代原檔。暫存檔不會是唯讀。
- 寫入前重讀目標，和規劃時讀到的內容比對。
- 不取代唯讀的檔、有多個硬連結的檔，以及不是一般檔案的項目。
- 保留原檔的換行格式（CRLF 或 LF）與 UTF-8 BOM。
- 移除 junction 用 `os.rmdir`，移除 symlink 用 `os.unlink`。不會對連結使用 `shutil.rmtree`，所以不會刪到目標的內容。
- 清除唯讀屬性不會穿過連結。Windows 只改 junction 本身；其他系統遇到連結就不改權限。
- 建立連結不呼叫外部程式。
- 資料夾用 rename 搬移。中斷時不會留下半份。
- 寫入路徑必須在 home、專案目錄，或 `CODEX_HOME`、`COPILOT_HOME` 指向的資料夾內（後兩者只在沒有 `--home`、`XA_HOME` 時）。專案內的連結會檢查實際指向的位置；讀 `.mcp.json` 與 `.gitignore` 前也會檢查。路徑跑到外面時，訊息會指出是哪一段連結。
- 輸出前把名稱、路徑裡的控制字元轉成 `\xNN`。TAB 除外，以保留 diff 與表格的排版。
- 建議的指令只放入只含安全字元的路徑與 skill 名稱。含有 shell 會處理的字元時，指令改用佔位字（例如 `xa skills link <the name below>`），路徑或名稱單獨印成一行，請你自己加引號。刪除殘留資料夾時，xa 不印出任何刪除指令。
- 不開啟從檔案內容讀到的網路路徑（`\\server\share`、`//server/share`、`\\?\UNC\`、`\\.\` 等），只看字串判斷：開啟它可能把 Windows 的登入資訊送給那台機器。適用：`AGENTS.md` 與共用指令來源裡的 `@` 路徑、產生檔標頭記錄的來源路徑。
  - 不在範圍內：專案裡指向網路位置的連結本身（例如 `AGENTS.md` 是 symlink）。這種連結要在可以建立 symlink 的環境 checkout 才會出現。
- skill 名稱只能是單一資料夾名稱：不能有 `/`、`\`、`:`、`..`，不能以 `.` 開頭，不能以 `.` 或空白結尾。

## 備份

- 位置：`~/.agents/xa/backups/<時間>/`，保留相對於 home 的路徑。
- 專案的檔放在 `projects/<專案資料夾名>/` 底下。
- `CODEX_HOME`、`COPILOT_HOME` 在 home 外時，放在 `env-CODEX_HOME/`、`env-COPILOT_HOME/` 底下。
- 備份可能含機密，例如舊的 `.codex/config.toml` 裡的 `env` 值。
- 非 Windows：備份資料夾的權限是 0700。
- 備份隨時可以刪除。xa 不會自動清理。

## 開發

```bash
cd kit
uv run pytest --cov=xa --cov-report=term-missing
uv run mypy
uv run ruff check src tests
```

- ruff 用 `uv.lock` 鎖住的版本與它的預設規則。不使用 `ruff format`。
- `tests/fixtures` 以 Python 3.9 檢查：e2e 用 PATH 上的 `python` 啟動 MCP 探針。

`tests/e2e` 會呼叫真正的 agent，需要設定 `XA_E2E=1` 才會執行。
