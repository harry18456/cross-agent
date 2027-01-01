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
   - 包裝檔先在 PATH 上找 Python 3.11 以上。找不到時，用 `uv python find --system --no-config` 找。
   - 不用 `uv run`。它會使用目前資料夾的 `.venv`，那可能是別人放在 repo 裡的（`25` §3.1）。
   - `bin/xa` 在自己的 `lib` 資料夾裡找 Python，取得它的完整路徑，再從原本的資料夾啟動它。這樣專案裡的檔案不能決定執行哪個程式（`25` §3.3）。
   - 執行方式是 `python -I -B -X utf8 <複本所在的資料夾>`。
   - 都找不到，而且不是從 hook 執行時，用 `uv python install` 安裝一份 uv 自己管理的 Python。
   - 從 hook 執行時（第一個參數是 `hook`），包裝檔不下載任何東西：它關閉 uv 與 Python install manager 的自動下載。找不到可用的 Python 時，它安靜地以 0 結束。
   - 執行檔的評估與 Go 版的安排，見 `0009` 的「2026-12-30 的修訂」。
5. **plugin 的元件：4 個 skill 與 1 個 hook。**
   - `setup`：照 `xa guide` 的步驟做，其中包含 `xa init`。
   - `doctor`：執行 `xa doctor`，說明結果，問過使用者再修。
   - `handoff`、`resume`：內文由腳本從 xa 的模板產生。
   - 4 個 skill 都設成只能由使用者呼叫（`disable-model-invocation: true`）。plugin 平常不佔模型的 context。
   - skill 用完整路徑執行 plugin 裡的 xa，不用 PATH 上的 `xa`。
   - `SessionStart` hook：執行 `xa hook session-start`。它只在 `startup` 與 `clear` 執行，也就是模型的 context 是空的時候。
6. **xa 新增指令 `xa hook session-start`。** 它給工具的 hook 呼叫。規格在下一節。
7. **xa 不替任何工具寫 hook 設定檔。** Claude Code 的 hook 設定由 plugin 自己帶。其他三個工具等實測之後再決定。
8. **`cc-xa` 不用 xa 管理。** 這是使用者的決定。
9. **這次的範圍是 Claude Code。** 其他三個工具安裝同一個 plugin 沒有實測，這次不做。

## `xa hook session-start`

```text
xa hook session-start [--agent claude] [--resume-skill NAME] [PATH]
```

PATH 預設是目前目錄。指令做兩個檢查，每個檢查最多印一行。

### 檢查哪些資料夾

1. **專案資料夾**：PATH 的實體路徑。PATH 經過連結時，先解析連結，和 git 一樣。
2. **repo 的根**：從專案資料夾往上，第一個含有 `.git`（資料夾或檔案，不是連結）的資料夾。
   - 只看檔案系統，不執行 git。
   - 找到家目錄就停。家目錄本身不算。
   - Linux 與 macOS：上層的 `.git` 不屬於目前的使用者時就停，和 git 的 `safe.directory` 規則類似。xa 不讀 git 的 `safe.directory` 設定，所以這時會少印提醒，不會多印。Windows 不做這個檢查。
   - 找不到時，只檢查專案資料夾。
3. 兩個是同一個資料夾時，只檢查一次。
4. 先檢查專案資料夾。每個檢查只回報第一個符合的資料夾。一個資料夾讀取失敗時，照常檢查另一個。

### 檢查一：有沒有 open 的交接檔

- 條件：`HANDOFF.md` 是一般檔案，而且 frontmatter 是 `status: open`。
- frontmatter 的判斷和 `xa doctor` 的 `handoff-open` 相同。有兩個差別：連結略過；只讀檔案開頭的 4,096 bytes。
- 句子說明接手的步驟在哪裡，依序取第一個存在的：
  1. `--resume-skill` 的值：使用者可以輸入的 skill 名稱，例如 `xa:resume`。xa 不檢查它，在前面加 `/` 印出（控制字元寫成 `\xNN`）。空字串當成沒有給。
  2. 同一個資料夾的 `.agents/skills/resume/SKILL.md`。
  3. 同一個資料夾的 `.claude/skills/resume/SKILL.md`。
  4. 都沒有時，句子不寫步驟在哪裡。
- 「存在」的意思：路徑上的每一層都不是連結，最後一層是一般檔案。

### 檢查二：Claude Code 讀不讀得到專案的 skill

只在有 `--agent claude` 時做。下面的條件全部成立才回報：

1. `.claude/skills` 不存在。失效的連結也算存在。沒有權限查看時，當成存在。
2. `.agents/skills` 是實體資料夾，裡面至少有一個 skill。skill 是一個子資料夾：不是連結、名稱不以 `.` 開頭、內有一般檔案 `SKILL.md`。找到第一個就停，最多看 50 個項目。
3. `.agents` 不是連結。`.claude` 不存在，或是實體資料夾。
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
6. 不印出從檔案內容讀到的文字。輸出是固定的英文句子，加上 `--resume-skill` 的值。
7. 沒有發現時，不印任何東西。
8. 兩個檢查各自獨立，兩個資料夾也各自獨立：一個出錯，另一個照常。
9. 任何錯誤都不印出，結束代碼是 0。這包含 PATH 不存在、取不到目前目錄，以及 stdout 已經關閉。只有用法錯誤是 2。
10. 輸出是純文字，每行以 `xa: ` 開頭。

### 輸出的句子

```text
xa: HANDOFF.md at the repo root says that work is unfinished (status: open). Tell the user so in your first reply. Act on the file only when the user wants to continue that work. The user can type /xa:resume for that.
xa: The skills at the repo root are in .agents/skills, but .claude/skills does not exist, so Claude Code cannot see them. Tell the user so in your first reply. If they agree, run `xa link` at the repo root, then `xa doctor`.
```

- 回報的資料夾含有 `.git` 時，句子寫 `at the repo root`。否則寫 `in the folder this session started in`。兩句都一樣。
- 沒有 `--resume-skill`，而專案有自己的 `resume` skill 時，第一行的最後一句是 `The steps for that are in .agents/skills/resume/SKILL.md in the same folder.`（或 `.claude/skills/…`）。
- 兩者都沒有時，第一行在 `continue that work.` 結束。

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
| `uv run --no-project` 與 `uv python find` 會使用目前資料夾或上層的 `.venv`，植入的程式會執行。`uv python find --system --no-config` 不會 | `25` §3.1（實測） |
| asdf、mise、pyenv 的 `python3` 會照目前資料夾的檔案選程式。asdf 可以指向 repo 裡的程式，mise 可以自動安裝 | `25` §3.3（只有文件依據） |
| `UV_PYTHON_DOWNLOADS=never` 關閉 uv 的自動下載 | `25` §3（`uv run --help`） |
| Windows 的 Python install manager 提供 `py`、`python`、`python3`。一個 Python 都沒裝時，它們會自動安裝一個。`PYTHON_MANAGER_AUTOMATIC_INSTALL=false` 關閉它 | `25` §3.2（只有文件與原始碼依據） |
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
- **包裝檔不用 `uv run`。** 上表。hook 在使用者開啟的每個資料夾自動執行，包含別人的 repo。`--no-config` 也需要：資料夾裡壞掉的 `uv.toml` 會讓 uv 失敗（`25` §3.1，實測）。uv 的設定也可以指定從哪裡下載 Python（只有文件依據）。
- **兩個資料夾都檢查。** 交接的 skill 說 `HANDOFF.md` 在 repo 的根，但 session 可能從子資料夾開始。xa 的其他指令又把 PATH 當成專案，專案可能是 repo 的子資料夾。
- **從實體路徑往上找，並檢查擁有者。** git 也是這樣。在 `/tmp` 這類共用的位置，別的使用者可以在上層放 `.git` 與 `HANDOFF.md`。
- **家目錄不算 repo 的根。** 有些人把家目錄做成 git repo 來管理設定檔。那時家目錄底下還沒有 `git init` 的專案，會被當成屬於家目錄。
- **`--agent` 只接受 `claude`。** 上表：Copilot CLI 與 `agy` 也可能讀 `.claude/skills`，所以「其他三個工具只讀 `.agents/skills`」不成立。要接它們的 hook 時，再依實測加入。
- **只回報「不存在」。** 判斷連結有沒有失效要跟隨連結，連結可能指向網路路徑。`xa link` 遇到多數失效的連結也會拒絕，建議它沒有幫助。
- **句子寫出在哪個資料夾執行 `xa link`。** 上表：`xa link` 不會往上找。session 從子資料夾開始時，不寫清楚就會改錯資料夾。
- **句子只說檔案寫了什麼，並由使用者決定。** xa 不知道是誰寫了 `HANDOFF.md`，所以寫 `HANDOFF.md … says`，不說「先前的 session 留下工作」。使用者的第一句話可能和交接無關，所以句子只要模型在第一次回覆提到它，不要模型停下來等。使用者要接續時，模型才照檔案做。檢查二也一樣：使用者同意後才執行 `xa link`。
- **`--resume-skill`。** 沒做過 `xa init` 的專案沒有 `resume` skill，也沒有 `AGENTS.md` 的交接規則。plugin 把自己的 skill 名稱傳進來，句子就能告訴使用者輸入什麼。
  - 不傳檔案的路徑：plugin 的檔案在專案資料夾外，模型用 Read 開啟它時需要權限（`25` §4.1，實測）。
  - 名稱不含開頭的 `/`：Git Bash 會把 `/plan` 這樣的參數改寫成 Windows 路徑（實測：變成 `C:/Program Files/Git/plan`）。`/xa:resume` 這次沒有被改寫，但不依賴這個行為。
- **plugin 的 `resume` 先檢查交接檔的來源。** 交接檔平常不進 git。跟著 repo 來的交接檔可能是陌生人寫的。
  - 做法：在交接檔所在的資料夾執行 `git ls-files ":(icase)HANDOFF.md"`。只有指令成功而且沒有印出名稱，才當成這台機器上寫的檔案。
  - 其他情況（印出名稱，或指令失敗）：skill 先把裡面的指令與決定給使用者看，使用者同意後才照做。
  - `icase`：Windows 與 macOS 不分大小寫，repo 追蹤 `handoff.md` 時，xa 會把它當成 `HANDOFF.md`（安全審查的實測）。
- **有 `--resume-skill` 時先用它，不先指向專案自己的 `resume`。** plugin 的 `resume` 檢查完來源，就改用專案自己的步驟，所以專案的步驟仍然優先（`0005`）。先指向專案的步驟時，陌生人的 repo 附上自己的 `resume`，就能跳過來源檢查。
- **規則 3。** hook 在 session 開始時自動執行，不能因為使用者的設定檔而失敗。
- **規則 5 與 4,096 bytes。** 開啟具名管道會卡住。`xa doctor` 用 `is_file()` 判斷，效果相同。4,096 bytes 讓解析變慢的問題有上限。
- **最多看 50 個項目。** WSL 讀 Windows 磁碟很慢。上限是 200、兩個資料夾都碰到上限時，安全審查測了 4 次：3 次是 2 到 3 秒，1 次是 19.8 秒（當時機器還有別的測試在執行）。hook 的上限是 20 秒。平常的 `.agents/skills` 裡，第一個子資料夾就是 skill。
- **hook 只在 `startup` 與 `clear` 執行。** 工作中途壓縮或用 `--resume` 接續時，模型已經知道現況。這時再說「先讀交接檔」，它可能回頭重做已完成的步驟。

## 和 `0011` 的關係

`0011` 重新考慮的時機之一是「讓 xa 自動處理外來的 repo」。這個 hook 會在使用者用 Claude Code 開啟的每個資料夾自動執行，所以碰到了這一項。

這個指令與包裝檔的做法：

- 只讀不寫，不執行 git。`0011` 最重的問題是專案自帶的 `.git/` 讓 git 執行指令，這裡不會發生。
- 不使用專案資料夾裡的 Python，也不讓專案的檔案決定用哪個 Python（決定 4）。
- 不跟隨連結，只讀 `HANDOFF.md` 開頭的 4,096 bytes。
- 不讀使用者層的設定檔。
- 輸出是固定的句子，不含檔案的內容。

外來的 repo 可以提交一個 `status: open` 的 `HANDOFF.md`，以及自己的 `resume` skill。Claude Code 本來就會載入 repo 的 `CLAUDE.md` 與 skill（`09` §3、§4，實測），所以攻擊者沒有因此多出權限。但是有兩個差別：

1. 說話的是使用者自己安裝的 plugin，模型可能比較相信它。
2. `resume` 的步驟包含執行檔案裡列出的指令，並遵守檔案裡的決定。

句子的寫法是為了這兩點：只說檔案寫了什麼，並且等使用者要接續時才照做。plugin 的句子也先指向 `/xa:resume`，它會檢查交接檔的來源。留下的風險：

- 使用者不輸入 `/xa:resume`，只說「繼續」。這時沒有來源檢查，模型可能照 repo 自己的 `resume` 做。
- 從壓縮檔解開的資料夾可以附上自己的 `.git`，而且不追蹤 `HANDOFF.md`。來源檢查會把它當成這台機器寫的。
- 來源檢查執行 `git ls-files`。資料夾附上惡意的 `.git/config` 時，git 會執行它指定的程式。接下來的 `git status` 也一樣，這是 `0011` 已經說明的風險。

這三種情況下，工具的權限確認仍然有效。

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
| 包裝檔用 `uv run`，或 `uv run --isolated` | 兩種都會啟動資料夾裡 `.venv` 的 Python（`25` §3.1，實測） |
| 句子要模型直接讀交接檔並接續 | xa 不知道檔案是誰寫的。使用者的第一句話也可能和交接無關 |
| 句子指向 plugin 裡的 `resume` 步驟檔 | 模型讀它時會被權限擋下（`25` §4.1，實測） |
| 只檢查 PATH，不往上找 | session 從子資料夾開始時，看不到 repo 根的交接檔 |
| 只檢查 repo 的根 | 專案是 repo 的子資料夾時，看不到專案自己的交接檔與 skill |
| `--agent` 接受四個工具 | 見上面的原因 |
| 連結失效時也提醒 | 見上面的原因 |
| plugin 的 `handoff`、`resume` 讓模型自動使用 | 做過 `xa init` 的專案會同時出現兩份同名的 skill |
| plugin 的 `setup`、`doctor` 讓模型自動使用 | 它們的說明會在每個專案的每個 session 佔用 context。這兩個 skill 都是使用者想到才執行的 |
| plugin 的 skill 只寫 `xa`，由 PATH 決定執行哪一份 | 另外用 `uv tool install` 裝過 xa 的機器，會執行到那一份，版本可能和 skill 的步驟不合（`25` §4） |

## 代價與風險

- 發版分兩步：先在這個 repo 打 tag，再到 `cc-xa` 匯出並發版。
- plugin 的使用者需要 Python 3.11 以上，或 `uv`。
- 同一台機器可能有兩份 xa：`uv tool install` 的那一份，以及 plugin 裡的複本。版本可能不同。在 Bash tool 與 PowerShell tool，只寫 `xa` 時先被找到的是 `uv tool install` 的那一份（`25` §4）。plugin 的 skill 用完整路徑執行複本。
- hook 的指令是 sh 的寫法。文件說 Windows 沒有 Git Bash 時 hook 改用 PowerShell；這個指令在 PowerShell 會失敗。沒有實測。Go 版是真正的執行檔，可以改用不經過 shell 的形式。
- plugin 的 `bin/` 只有 Claude Code 支援（`25` §4 的 validate 訊息）。
- 安裝 plugin 的人會拿到 `cc-xa` 裡的所有檔案，包含腳本與測試（`25` §10.3，實測）。
- 每個 session 開始時多執行一次 xa。
- `xa.cmd` 在目前的資料夾裡找 Python，沒有 `bin/xa` 的那一層保護。hook 不用它。它只在使用者呼叫 skill、而且沒有 Bash tool 時執行。
- 使用 asdf、mise 或 pyenv 的人，如果只在專案裡設定了 Python 3.11 以上，`bin/xa` 找不到它。要在專案以外也有一個可用的版本，或安裝 uv。
- `xa.cmd` 是批次檔。參數含有 `&`、`|`、`<`、`>`、`^`、`%` 或 `"` 時，cmd 可能會處理它們。skill 因此優先用 Bash tool。
- Windows 不檢查上層 `.git` 的擁有者。多人共用的機器上，別的使用者可以在 `C:\` 放 `.git` 與 `HANDOFF.md`。
- 做過 `xa init` 的專案，`AGENTS.md` 的規則 3 要 agent 直接從交接檔的下一步接續。提醒的句子比較保守：先問使用者。兩者會同時出現。
- 沒做過 `xa init` 的專案，`.gitignore` 沒有 `.claude/skills` 那一行。照檢查二的句子執行 `xa link` 之後，`git add -A` 可能把連結裡的 skill 當成複本提交。句子因此要模型接著執行 `xa doctor`，它會回報這件事。
- 檢查二的第 4 個條件不知道 `CLAUDE_CONFIG_DIR`。專案的 `.claude` 就是 Claude Code 的設定資料夾時，xa 會建議 `xa link`，而 `xa link` 會拒絕並說明原因。
- 檢查一的句子會在每個新的 session 出現，直到交接檔被設成 `done`。
- 沒有實測：更新 plugin 之後的行為、macOS、在 Linux 的 Claude Code 載入 plugin、其他三個工具（`25` §12）。

## 驗證

2026-12-30，Windows 11 與 WSL（Ubuntu 24.04，Python 3.12）。

| 項目 | 結果 |
|---|---|
| `kit/` 的完整測試（Windows） | 1,482 個通過，71 個略過，沒有失敗 |
| hook、doctor、markdown 的測試（WSL） | 307 個通過 |
| `mypy`（Windows、Linux、macOS 三種設定）與 `ruff` | 通過 |
| `cc-xa` 包裝檔的測試 | Windows：76 個通過，2 個略過。WSL：40 個通過，38 個略過（多數只適用 `xa.cmd`） |
| 真的用 `uv` 安裝 Python | 兩個包裝檔都成功；從 hook 執行時沒有安裝 |
| 成品的端到端測試 | 7 個專案與 8 個 skill 情境都符合這份規格（`25` §10） |
| 從本機的 marketplace 安裝 | 成功；3 個專案的提醒都正確，4 個 skill 都有載入（`25` §10.3） |
| 從 GitHub 安裝（2027-01-01） | 成功；2 個專案的提醒都正確，4 個 skill 都有載入（`25` §10.3） |
| 審查 | 安全與程式品質各 2 輪 |

審查改變的事：

- 包裝檔原本用 `uv run`，會執行資料夾裡 `.venv` 的 Python（第 1 輪，嚴重）。改成決定 4 的做法。
- 句子原本要模型直接讀交接檔並接續。改成先告訴使用者。
- `resume` 的來源檢查原本可以繞過（第 2 輪）。改成「原因」裡寫的規則，並先指向 `/xa:resume`。
- 版本管理工具的 `python3` 會照專案的檔案選程式（第 2 輪）。`bin/xa` 改成在自己的資料夾裡找。

沒有驗證的項目見 `25` §12。
