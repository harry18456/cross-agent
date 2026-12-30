# 0014 分發：用 Claude Code plugin 包裝 xa，另加 session 開始的提醒

- 狀態：已決定
- 日期：2026-12-30
- 對應：`../README.md`「範圍較小的問題」第 2 項（plugin 當分發管道）；使用者的要求：把 xa 包成 Claude Code plugin

## 決定

1. **xa 的來源留在這個 repo 的 `kit/`。** plugin 是另一個 repo `cc-xa`，登記在使用者自己的 marketplace。
2. **plugin 內含一份 xa 的複本。** `cc-xa` 的腳本從這個 repo 的 git tag 匯出 `kit/src/xa`。複本不手改。要改 xa，在這個 repo 改。
3. **版本規則。** 發版時調高 `kit/src/xa/__init__.py` 的 `__version__`，合併後在那個 commit 打 tag `v<版本>`。plugin 只從 tag 匯出。第一個 tag 是 `v0.2.0`。
4. **plugin 用 Python 執行 xa，現在不做執行檔。**
   - 兩個包裝檔：`bin/xa`（sh）與 `bin/xa.cmd`。
   - 包裝檔先找 Python 3.11 以上，找不到就用 `uv`。
   - 執行方式是 `python -I -B -X utf8 <複本所在的資料夾>`。
   - 從 hook 執行時（第一個參數是 `hook`），包裝檔不讓 `uv` 下載 Python。找不到可用的 Python 時，它安靜地以 0 結束。
   - 執行檔的評估與 Go 版的安排，見 `0009` 的「2026-12-30 的修訂」。
5. **plugin 的元件：4 個 skill 與 1 個 hook。**
   - `setup`：照 `xa guide` 的步驟做，其中包含 `xa init`。
   - `doctor`：執行 `xa doctor`，說明結果，問過使用者再修。
   - `handoff`、`resume`：內文由腳本從 xa 的模板產生。兩個都設成只能由使用者呼叫。
   - `SessionStart` hook：執行 `xa hook session-start`。它只在 `startup` 與 `clear` 執行，也就是模型的 context 是空的時候。
6. **xa 新增指令 `xa hook session-start`。** 它給工具的 hook 呼叫。規格在下一節。
7. **xa 不替任何工具寫 hook 設定檔。** Claude Code 的 hook 設定由 plugin 自己帶。其他三個工具等實測之後再決定。
8. **`cc-xa` 不用 xa 管理。** 這是使用者的決定。
9. **這次的範圍是 Claude Code。** 其他三個工具安裝同一個 plugin 沒有實測，這次不做。

## `xa hook session-start`

```text
xa hook session-start [--agent claude] [--resume-steps FILE] [PATH]
```

PATH 預設是目前目錄。指令做兩個檢查，每個檢查最多印一行。

### 檢查哪些資料夾

1. **專案資料夾**：PATH。
2. **repo 的根**：從 PATH 往上，第一個含有 `.git`（資料夾或檔案）的資料夾。
   - 只看檔案系統，不執行 git。
   - PATH 在家目錄底下時，往上找到家目錄就停。家目錄本身不算。
   - 找不到時，只檢查專案資料夾。
3. 兩個是同一個資料夾時，只檢查一次。
4. 先檢查專案資料夾。每個檢查只回報第一個符合的資料夾。

### 檢查一：有沒有 open 的交接檔

- 條件：`HANDOFF.md` 是一般檔案，而且 frontmatter 是 `status: open`。
- frontmatter 的判斷和 `xa doctor` 的 `handoff-open` 相同。有兩個差別：連結略過；只讀檔案開頭的 4,096 bytes。
- 句子指向接手步驟所在的檔案，依序取第一個存在的：
  1. 同一個資料夾的 `.agents/skills/resume/SKILL.md`。
  2. 同一個資料夾的 `.claude/skills/resume/SKILL.md`。
  3. `--resume-steps` 的值。xa 不檢查它，照原樣印出。
  4. 都沒有時，句子不寫步驟在哪裡。
- 「存在」的意思：路徑上的每一層都不是連結，最後一層是一般檔案。

### 檢查二：Claude Code 讀不讀得到專案的 skill

只在有 `--agent claude` 時做。下面的條件全部成立才回報：

1. `.claude/skills` 不存在。失效的連結也算存在。
2. `.agents/skills` 是實體資料夾，裡面至少有一個 skill。skill 是一個子資料夾：不是連結、名稱不以 `.` 開頭、內有一般檔案 `SKILL.md`。找到第一個就停。
3. `.claude` 與 `.agents` 都不是連結。
4. 這個資料夾不是 `xa link` 會拒絕的資料夾。用 `xa link` 自己的判斷（`homes.home_conflict`）與真正的家目錄。找不到家目錄時，不做檢查二。

- 這是「clone 之後還沒執行 `xa link`」的情況：連結不在 git 裡。
- 連結失效或指向別處時不回報。那是 `xa doctor` 的工作。
- `--agent` 目前只接受 `claude`。沒有 `--agent` 時只做檢查一。

### 規則

1. 只讀不寫。
2. 不執行 git，也不執行其他子程序。
3. 不讀使用者層的設定檔，例如 `settings.json`。xa 在找 home 與各工具的設定資料夾之前，就分派這個指令。`--home` 與 `XA_HOME` 可以給，但不使用。
4. 不跟隨連結。路徑上有連結的檔案與資料夾都略過。PATH 自己與它上層的資料夾不在此限。
5. 不是一般檔案的 `HANDOFF.md`（連結、具名管道、裝置）略過，不開啟。
6. 不印出從檔案內容讀到的文字。輸出是固定的英文句子，加上 `--resume-steps` 的值。
7. 沒有發現時，不印任何東西。
8. 兩個檢查各自獨立：一個出錯，另一個照常。
9. 任何錯誤都不印出，結束代碼是 0。這包含 PATH 不存在，以及取不到目前目錄。只有用法錯誤是 2。
10. 輸出是純文字，每行以 `xa: ` 開頭。

### 輸出的句子

```text
xa: HANDOFF.md at the repo root has status: open, so an earlier session left work unfinished. Read it before other work and tell the user what it lists as next. To continue that work, follow the steps in .agents/skills/resume/SKILL.md in the same folder.
xa: The skills at the repo root are in .agents/skills, but .claude/skills does not exist, so Claude Code cannot see them. To fix it, run `xa link` at the repo root, then `xa doctor`.
```

- 回報的資料夾含有 `.git` 時，句子寫 `at the repo root`。否則寫 `in the folder this session started in`。兩句都一樣。
- 步驟檔是 `--resume-steps` 的值時，第一句的結尾是 `follow the steps in <值>.`。
- 沒有步驟檔時，第一句在 `what it lists as next.` 結束。

## 原因

| 事實 | 來源 |
|---|---|
| 不安裝也能執行 xa：`python -I -B <資料夾>`。Python 3.11 到 3.14 都通過 | `25` §3（實測） |
| `-I` 讓 `PYTHONPATH` 裡的同名模組不會被載入 | `25` §3（實測） |
| plugin 的 `bin/` 在 Bash tool 與 PowerShell tool 的 PATH 上 | `25` §4（實測） |
| hook 的指令找不到 `bin/` 裡的程式；寫完整路徑可以 | `25` §5（實測） |
| `SessionStart` hook 的工作目錄是啟動 Claude Code 的資料夾，stdout 會送到模型 | `25` §5（實測） |
| plugin 的 skill 被呼叫時，模型會收到這個 skill 所在的資料夾 | `25` §4（實測） |
| 沒有 `-X utf8` 時，PowerShell tool 把 xa 印出的中文路徑顯示成亂碼 | `25` §8（實測） |
| `uv run` 預設會自動下載 Python；`UV_PYTHON_DOWNLOADS=never` 關閉它 | `25` §3（`uv run --help`） |
| 凍結的單一執行檔 8.6 MB，啟動比 Python 慢約 8 倍 | `25` §6、§7（實測） |
| 這個 repo 沒有 tag；`__version__` 沒有變過，分不出新舊 | `25` §11（實測） |
| `agy` 的 hook 結構與 payload 和 Claude Code 不同。Codex 的事件名與結構一致，但官方沒有聲稱相容。Copilot CLI 官方明載相容。三個工具的 hook 都沒有實測 | `../README.md`「Hooks、subagent、plugin」 |
| Copilot CLI 也讀專案的 `.claude/skills`。`agy` 可以用 `skills.json` 讀 `.claude/skills` | `../README.md`「Skills」；`16`；`09` §4.3（實測） |
| `xa doctor` 已經有這兩個檢查：`handoff-open`，以及 skill 資料夾缺一邊 | `kit/src/xa/doctor.py` |
| xa 的每個指令開始時都會找各工具的設定資料夾，會讀 `settings.json`。有已知的當掉情況 | `kit/README.md`「限制」的「其他」 |
| frontmatter 的解析遇到很長的行會變慢 | `kit/README.md`「限制」 |
| `xa link` 的 PATH 預設是目前目錄，不會往上找 | `kit/src/xa/cli.py` |
| `xa link` 只替換「搬移後留下」的失效連結，其他的拒絕 | `kit/README.md` 的 `xa link` |
| `init`、`link`、`mcp` 只改專案資料夾，隊友 clone 後也能用 | `kit/README.md` 的開頭 |
| xa 拒絕覆寫使用者手寫的檔案 | `0009` 的安全設計 |

- **邏輯放在 xa。** 檢查只需要一份。任何工具的 hook 都能呼叫同一個指令，之後的 Go 版也會有。
- **兩個資料夾都檢查。** 交接的 skill 說 `HANDOFF.md` 在 repo 的根，但 session 可能從子資料夾開始。xa 的其他指令又把 PATH 當成專案，專案可能是 repo 的子資料夾。
- **家目錄不算 repo 的根。** 有些人把家目錄做成 git repo 來管理設定檔。那時家目錄底下還沒有 `git init` 的專案，會被當成屬於家目錄。
- **`--agent` 只接受 `claude`。** 上表：Copilot CLI 與 `agy` 也可能讀 `.claude/skills`，所以「其他三個工具只讀 `.agents/skills`」不成立。要接它們的 hook 時，再依實測加入。
- **只回報「不存在」。** 判斷連結有沒有失效要跟隨連結，連結可能指向網路路徑。`xa link` 遇到多數失效的連結也會拒絕，建議它沒有幫助。
- **句子寫出在哪個資料夾執行 `xa link`。** 上表：`xa link` 不會往上找。session 從子資料夾開始時，不寫清楚就會改錯資料夾。
- **句子要模型先告訴使用者。** 使用者的第一句話可能和交接無關。要不要接續，由使用者決定。
- **`--resume-steps`。** 沒做過 `xa init` 的專案沒有 `resume` skill，也沒有 `AGENTS.md` 的交接規則。plugin 把自己的 `resume` skill 路徑傳進來。
- **規則 3。** hook 在 session 開始時自動執行，不能因為使用者的設定檔而失敗。
- **規則 5 與 4,096 bytes。** 開啟具名管道會卡住。`xa doctor` 用 `is_file()` 判斷，效果相同。4,096 bytes 讓解析變慢的問題有上限。
- **hook 只在 `startup` 與 `clear` 執行。** 工作中途壓縮或用 `--resume` 接續時，模型已經知道現況。這時再說「先讀交接檔」，它可能回頭重做已完成的步驟。

## 和 `0011` 的關係

`0011` 重新考慮的時機之一是「讓 xa 自動處理外來的 repo」。這個 hook 會在使用者用 Claude Code 開啟的每個資料夾自動執行，所以碰到了這一項。

這個指令的做法：

- 只讀不寫，不執行 git。`0011` 最重的問題是專案自帶的 `.git/` 讓 git 執行指令，這裡不會發生。
- 不跟隨連結，只讀 `HANDOFF.md` 開頭的 4,096 bytes。
- 不讀使用者層的設定檔。
- 輸出是固定的句子，不含檔案的內容。

留下的風險：

- 外來的 repo 可以提交一個 `status: open` 的 `HANDOFF.md`，以及自己的 `resume` skill。hook 的句子會讓模型去讀前者，並指向後者。
- Claude Code 本來就會載入 repo 的 `CLAUDE.md` 與 skill（`09` §3、§4，實測），所以 repo 沒有因此多出新的管道。差別是模型會更早去讀交接檔。
- 句子要模型先告訴使用者，不是直接照做。

`0011` 的其他決定不變：xa 的其他指令仍然只用在你信任的 repo。

## 不選的做法

| 做法 | 不選的原因 |
|---|---|
| 把 `kit/` 搬進 `cc-xa` | 測試與決策都指向這個 repo。xa 也要能在 Claude Code 以外單獨安裝 |
| plugin 不帶程式，使用者先執行 `uv tool install` | 安裝變成兩步。plugin 的 skill 也不知道使用者裝的是哪一版 |
| 用 git submodule 把這個 repo 帶進 plugin | plugin 會多出整個 `docs/`。安裝要依賴 marketplace 對 submodule 的支援，沒有實測 |
| 現在做執行檔（凍結或 Go） | `0009` 的「2026-12-30 的修訂」 |
| 用 mod（Claude Code 在自己的行程內執行的 TypeScript）寫 hook | 只有 Claude Code 能用，檢查的邏輯會有第二份 |
| xa 產生四個工具的 hook 設定檔 | 其他三個工具的 hook 沒有實測，`agy` 的格式也不同。放專案層，沒裝 xa 的隊友每次開 session 都會執行失敗。放使用者層，xa 要改使用者手寫的設定檔（`0009`） |
| hook 自動寫交接檔 | `0005` 已經不選 |
| hook 直接印出 `HANDOFF.md` 的內容 | 檔案的內容會不經過使用者就進入模型的 context。`resume` skill 也規定先確認現況，再照內容做 |
| 只檢查 PATH，不往上找 | session 從子資料夾開始時，看不到 repo 根的交接檔 |
| 只檢查 repo 的根 | 專案是 repo 的子資料夾時，看不到專案自己的交接檔與 skill |
| `--agent` 接受四個工具 | 見上面的原因 |
| 連結失效時也提醒 | 見上面的原因 |
| plugin 的 `handoff`、`resume` 讓模型自動使用 | 做過 `xa init` 的專案會同時出現兩份同名的 skill |

## 代價與風險

- 發版分兩步：先在這個 repo 打 tag，再到 `cc-xa` 匯出並發版。
- plugin 的使用者需要 Python 3.11 以上，或 `uv`。
- 同一台機器可能有兩份 xa：`uv tool install` 的那一份，以及 plugin 裡的複本。版本可能不同。在 Bash tool 與 PowerShell tool，只寫 `xa` 時先被找到的是 `uv tool install` 的那一份（`25` §4）。plugin 的 skill 用完整路徑執行複本。
- hook 的指令是 sh 的寫法。文件說 Windows 沒有 Git Bash 時 hook 改用 PowerShell；這個指令在 PowerShell 會失敗。沒有實測。Go 版是真正的執行檔，可以改用不經過 shell 的形式。
- plugin 的 `bin/` 只有 Claude Code 支援（`25` §4 的 validate 訊息）。
- 安裝 plugin 的人會拿到 `cc-xa` 裡的所有檔案，包含腳本與測試（只有文件依據）。
- 每個 session 開始時多執行一次 xa。
- 沒做過 `xa init` 的專案，`.gitignore` 沒有 `.claude/skills` 那一行。照檢查二的句子執行 `xa link` 之後，`git add -A` 可能把連結裡的 skill 當成複本提交。句子因此要模型接著執行 `xa doctor`，它會回報這件事。
- 檢查二的第 4 個條件不知道 `CLAUDE_CONFIG_DIR`。專案的 `.claude` 就是 Claude Code 的設定資料夾時，xa 會建議 `xa link`，而 `xa link` 會拒絕並說明原因。
- 檢查一的句子會在每個新的 session 出現，直到交接檔被設成 `done`。
- 沒有實測：從 marketplace 安裝、macOS、Linux、其他三個工具（`25` §12）。

## 驗證

實作與實測完成後補上。
