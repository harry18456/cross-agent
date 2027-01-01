# 25 把 xa 包成 Claude Code plugin 的實測（Windows）

- 日期：2026-12-30。§10.3 從 GitHub 安裝的部分是 2027-01-01（時間都是 UTC+8）
- 執行者：主 agent（一個 Claude Code session）。§9 的官方文件由子 agent 讀取。
- 目的：回答 `../README.md`「範圍較小的問題」第 2 項中 Claude Code 的部分。
  - 不安裝 xa，plugin 能不能直接執行它。
  - plugin 的 `bin/` 在哪些地方可以直接用指令名呼叫。
  - `SessionStart` hook 能不能呼叫 xa，輸出去哪裡。
  - 要不要把 xa 做成執行檔。
- 方法摘要：測試用的 plugin 放在暫存資料夾，用 `claude --plugin-dir` 載入。安裝的測試只在 §10.3，用另外的設定資料夾。測試沒有修改 `~/.claude`。xa 一律加 `--home <假 home>`。
- 費用：§3 到 §8 的 headless 呼叫（`claude -p`）共 16 次，合計約 US$0.21。其中 1 次用 sonnet，其他用 haiku。§10 的另計。
- 決定寫在 `../decisions/0014-claude-code-plugin.md`。

## 0. 重點

1. **不安裝也能執行 xa（實測）。** `python -I -B <資料夾>` 就能跑，資料夾裡是 `__main__.py` 與 `xa/`。Python 3.11、3.12、3.13、3.14 都通過。用 `uv` 找 Python 時要加 `--system --no-config`，否則會執行資料夾裡 `.venv` 的 Python（§3.1）。
2. **plugin 的 `bin/` 在 Bash tool 與 PowerShell tool 的 PATH 上，排在最後（實測）。** 同一台機器另外用 `uv tool install` 裝過 xa 時，先被找到的是那一份。
3. **hook 的指令找不到 `bin/` 裡的程式（實測）。** 只寫指令名會失敗。寫完整路徑 `"${CLAUDE_PLUGIN_ROOT}/bin/<名稱>"` 可以。
4. **`SessionStart` hook 的工作目錄是啟動 Claude Code 的資料夾，stdout 會送到模型（實測）。** 模型看到的是 `SessionStart:startup hook success: <stdout>`。模型不能直接讀 plugin 裡的檔案，所以提醒要告訴使用者輸入什麼，不要給檔案路徑（§4.1、§5.2）。
5. **凍結成單一執行檔比直接用 Python 慢（實測）。** PyInstaller 單檔 8.6 MB，啟動約 795 ms；Python 資料夾約 94 ms。
6. **經過管線的輸出預設是 cp950（實測，這台機器）。** PowerShell tool 把中文路徑顯示成亂碼。加 `-X utf8` 之後，兩個 tool 都正確。
7. **這個 repo 沒有 git tag，`__version__` 從第一個 commit 起沒有變過（實測）。**

## 1. 版本

| 項目 | 版本 |
|---|---|
| 作業系統 | Windows 11 Home 10.0.26300 |
| Claude Code | 2.1.358 |
| xa | 0.1.0（commit `703351d`） |
| Python | 3.13.14（Microsoft Store）；uv 管理的 3.11.11、3.12.12、3.14.2 |
| uv | 0.12.19 |
| Git for Windows | 2.45.1（bash 5.2.26） |
| PowerShell | 7.7.1 |
| PyInstaller | 6.22.3（用 `uvx` 執行，搭配 Python 3.12.12） |

## 2. 方法

### 2.1 測試用的 plugin

名稱是 `xa-probe`。內容：

| 檔案 | 內容 |
|---|---|
| `.claude-plugin/plugin.json` | 只有 `name`、`version`、`description` |
| `lib/__main__.py` | `from xa.cli import main`，再 `sys.exit(main())` |
| `lib/xa/` | `kit/src/xa` 的複本 |
| `bin/xa`、`bin/xaprobe` | sh 腳本：印一行標記，再 `exec python -I -B "$here/../lib" "$@"` |
| `bin/xa.cmd`、`bin/xaprobe.cmd` | 批次檔：印一行標記，再 `python -I -B "%~dp0..\lib" %*` |
| `skills/where/SKILL.md` | 內文印出 `${CLAUDE_PLUGIN_ROOT}` 與 `${CLAUDE_SKILL_DIR}`；`disable-model-invocation: true` |
| `hooks/hooks.json` | 4 個 `SessionStart` handler（§5） |

`xaprobe` 是不會和其他程式重複的名稱。原因見 §3。

### 2.2 呼叫方式

```bash
claude -p --model haiku --plugin-dir <plugin> --max-turns <N> --output-format json "<prompt>" < /dev/null
```

- hook 的測試多加 `--setting-sources project`，讓使用者層設定裡的 hook 不執行。
- hook 的結果不看模型的回覆。每個 handler 把結果寫進專案資料夾的檔案，另外用 `--output-format stream-json --verbose` 讀 `hook_response` 事件。

### 2.3 副作用

- 每次 headless 呼叫，Claude Code 在 `~/.claude/projects/` 留下一筆 session 紀錄。§4.1 與 §5.2 的呼叫加了 `--no-session-persistence`，不留紀錄。
- `uvx` 把 PyInstaller 與 6 個相依套件下載到 uv 的快取。
- 這個 repo 與 `~/.claude` 的設定都沒有改動。

## 3. 不安裝就執行 xa

全部實測。

| 做法 | 指令 | 結果 |
|---|---|---|
| 設定 `PYTHONPATH` | `PYTHONPATH=kit/src python -m xa --version` | 通過 |
| uv 指定版本 | `uv run --no-project --python 3.11 python -m xa --version` | 通過 |
| zipapp | `python xa.pyz …`，檔案 298,121 bytes | `--version`、`guide`、`init --dry-run` 通過 |
| 資料夾 | `python -I -B <資料夾> …` | `--version`、`guide` 通過 |

- 資料夾形式有 24 個檔，共 294,565 bytes。
- 資料夾形式加 `-I`，在 Python 3.11.11、3.12.12、3.13.14、3.14.2 都印出 `xa 0.1.0`。
- 模板讀得到：xa 用 `importlib.resources.files("xa")` 讀模板，zipapp 與資料夾形式的 `guide`、`init --dry-run` 都正常。
- xa 沒有假設自己怎麼被安裝：在 `kit/src/xa` 搜尋 `sys.executable`、`importlib.metadata`、`uv tool`、`pip install`、`__file__`，沒有結果。

`-I`（隔離模式）的作用：

| 情況 | 結果 |
|---|---|
| `PYTHONPATH` 指向一個放了假 `argparse.py` 的資料夾，不加 `-I` | 假模組被載入，exit 1 |
| 同上，加 `-I` | 正常 |

`uv` 的選項（`uv run --help`）：`--no-python-downloads` 或環境變數 `UV_PYTHON_DOWNLOADS=never` 會關閉自動下載 Python。

### 3.1 `uv` 會使用資料夾裡的 `.venv`

全部實測。這是安全審查找到的問題，主 agent 重做一次確認。

做法：

- 建一個資料夾 `repo/`，在裡面用 `uv venv` 建 `.venv`。
- 在 `.venv` 的 `site-packages` 放一個 `.pth` 檔。它的 Python 啟動時，會寫出一個標記檔。
- PATH 只有 `uv`。uv 會快取直譯器的資訊，所以表中第 3 列起，每次用全新的 `UV_CACHE_DIR`。前兩列用一般的快取，植入的程式已經會執行。
- 在 `repo/` 執行每個指令，再看標記檔有沒有出現。

| 指令 | 植入的程式有沒有執行 |
|---|---|
| `uv run --no-project --python ">=3.11" python …` | 有 |
| `uv run --managed-python --no-project --no-config …` | 有 |
| `uv run --isolated --no-project --no-config …` | 有（有快取時沒有） |
| `uv python find ">=3.11"` | 有。它也印出 `.venv` 的路徑 |
| `uv python find --system --no-config ">=3.11"` | 沒有。從子資料夾執行也沒有 |
| `uv tool run --no-config --python ">=3.11" python …` | 沒有 |

- `--no-config` 也需要：`repo/uv.toml` 不是合法的 TOML 時，`uv python find --system` 失敗，加 `--no-config` 就正常。
- `repo/.python-version` 寫 `3.9` 時，`uv python find --system --no-config ">=3.11"` 不受影響。

### 3.2 Python install manager 會自動安裝 Python

只有文件與原始碼依據，沒有執行。

- Python install manager 是 python.org 給 Windows 的新安裝工具。它提供 `py`、`python`、`python3`。
- 一個 Python 都還沒裝時，執行其中任何一個都會先下載並安裝 Python。[官方文件](https://docs.python.org/3/using/windows.html) 的原文是：`When no runtimes are installed, any launch command will try to install the requested version and launch it.`
- 關閉它的環境變數是 `PYTHON_MANAGER_AUTOMATIC_INSTALL`。文件沒有寫它接受哪些值。
- [原始碼](https://github.com/python/pymanager/blob/main/src/manage/config.py) 的 `config_bool`：值以 `t`、`y`、`1` 開頭時是開啟，其他是關閉。所以 `false` 會關閉它。

### 3.3 版本管理工具的 `python3` 會照目前資料夾的檔案選程式

只有文件依據，沒有安裝這三個工具來執行。`cc-xa` 的測試用一個模擬的 `python3` 確認包裝檔不受影響。

asdf、mise、pyenv 會在 PATH 放一個 `python3`。它先看目前資料夾與上層的檔案，再決定執行哪一個 Python。

| 工具 | 讀的檔案 | 陌生人的 repo 可以做到的事 | 來源 |
|---|---|---|---|
| asdf | `.tool-versions` | 版本可以寫成 `path:` 加資料夾，指向 repo 裡的程式 | [Configuration](https://asdf-vm.com/manage/configuration.html#tool-versions)、[Versions](https://asdf-vm.com/manage/versions.html#shims) |
| mise | `mise.toml`、`.tool-versions` | 指定一個沒有安裝的版本，讓它自動安裝（`not_found_auto_install` 預設開啟）。只寫一般版本號的檔案不需要先信任。`path:` 要先信任 | [Shims](https://mise.jdx.dev/dev-tools/shims.html)、[Security](https://mise.jdx.dev/security.html#what-needs-trust) |
| pyenv | `.python-version` | 在已安裝的版本中選一個 | [README](https://github.com/pyenv/pyenv#understanding-python-version-selection) |

在別的資料夾執行 `python3`，再用 `sys.executable` 取得真正的路徑，就不會讀專案裡的這些檔案。這台機器的 `python3` 是 Microsoft Store 版，它的 `sys.executable` 可以從 Git Bash 直接執行（實測）。

## 4. plugin 的 `bin/`

全部實測，用 `--plugin-dir` 載入。

| 問題 | 結果 |
|---|---|
| `claude plugin validate` | 通過。訊息：`Claude Code loads plugins with files in bin/, but claude.ai refuses them.` |
| Bash tool 的 PATH 有沒有 `bin/` | 有 |
| PowerShell tool 的 PATH 有沒有 `bin/` | 有 |
| `bin/` 在 PATH 的位置 | 最後一個。這台機器是 81 個中的第 81 個 |
| Bash tool 執行 `xaprobe` | 執行了沒有副檔名的 sh 腳本，成功 |
| PowerShell tool 執行 `xaprobe` | 執行了 `xaprobe.cmd`，成功 |

- `uv tool install` 把 xa 裝在 `~/.local/bin`。它在這台機器的 PATH 是第 57 個，排在 plugin 的 `bin/` 前面。
- 所以只寫 `xa` 時，執行的是 `uv tool install` 的那一份。第一次測試用的名稱是 `xa`，包裝檔的標記沒有出現，才改用 `xaprobe`。

skill 內文的變數（實測）：

- `${CLAUDE_PLUGIN_ROOT}` 與 `${CLAUDE_SKILL_DIR}` 在 skill 內文被換成絕對路徑，格式是 `C:/...`（正斜線）。
- `disable-model-invocation: true` 的 skill 可以用 `claude -p "/xa-probe:where"` 呼叫。
- skill 被呼叫時，模型在內文前面多收到一行 `Base directory for this skill: <skill 的資料夾>`。這一行的路徑用反斜線。所以 skill 內文可以用相對路徑指向同一個 plugin 的其他檔案。
- 這些替換只發生在 skill 被呼叫時。模型用 Read 直接開啟 `SKILL.md` 時，看到的是沒有替換的 `${...}`（推論：Read 讀的是磁碟上的檔案；沒有另外測）。

PowerShell 用正斜線的路徑執行 `.cmd`（實測，PowerShell 7.7.1，不經過 Claude Code）：

- 指令：`& "C:/…/ps probe 測試/bin/hello.cmd" one "two words" --flag`。路徑含空白與中文。
- 結果：批次檔有執行，收到 3 個參數，`$LASTEXITCODE` 是批次檔的結束代碼（7）。
- 所以 skill 內文可以寫 `& "${CLAUDE_PLUGIN_ROOT}/bin/xa.cmd" <參數>`。

### 4.1 模型讀 plugin 裡的檔案

實測，預設的權限模式，專案資料夾和 plugin 資料夾不同。headless 模式會直接拒絕需要詢問的動作，所以「被拒絕」等於互動模式的「會詢問使用者」。

| 情況 | 模型用 Read 開啟 plugin 裡的檔案 |
|---|---|
| hook 的句子給模型一個 plugin 檔案的路徑 | 被拒絕 |
| 使用者輸入 plugin 的 skill，skill 叫模型讀同一個資料夾的 `note.md` 與 `../handoff/SKILL.md` | 兩個都被拒絕 |
| 同上，skill 的 frontmatter 有 `allowed-tools: Read(${CLAUDE_PLUGIN_ROOT}/**)` | 兩個都成功 |
| 同上，`allowed-tools` 只寫 `Read(${CLAUDE_PLUGIN_ROOT}/skills/handoff/SKILL.md)` | 成功（§5.2 的第 5 列） |

- `allowed-tools` 裡的 `${CLAUDE_PLUGIN_ROOT}` 也會被替換。
- 這只測了 `--plugin-dir`。從 marketplace 安裝的 plugin 沒有測。

## 5. `SessionStart` hook

全部實測。`hooks/hooks.json` 有 4 個 handler，每個都把結果寫進專案資料夾的檔案，最後 `echo` 一個標記。

| handler | 指令的重點 | 結果 |
|---|---|---|
| A | `xaprobe --version`（預設的 shell） | `/usr/bin/bash: line 1: xaprobe: command not found` |
| B | `"${CLAUDE_PLUGIN_ROOT}/bin/xaprobe" --version` | 成功，印出 `xa 0.1.0` |
| C | `echo "cwd=$(pwd) proj=$CLAUDE_PROJECT_DIR root=$CLAUDE_PLUGIN_ROOT"` | 三個值都有。`cwd` 是啟動 `claude` 的資料夾 |
| P | `"shell": "powershell"`，`xaprobe --version` | PowerShell 回報找不到 `xaprobe` |

- 這台機器有 Git Bash，預設的 shell 是 bash。
- `${CLAUDE_PLUGIN_ROOT}` 在指令送進 shell 之前就被換成路徑。hook 的環境也有同名的環境變數。
- 4 個 handler 的結束代碼都是 0（最後一個指令是 `echo`）。串流裡各有一筆 `hook_response` 事件，`stdout` 欄位是 handler 的標準輸出。

### 5.1 輸出有沒有送到模型

實測。兩個 handler 各印出一個隨機字串。字串放在環境變數裡，不在 prompt 裡。prompt 請模型列出 context 中含有 `xa-probe:` 的行。

| handler 的輸出 | 模型看到的行 |
|---|---|
| 純文字：`xa-probe: plain token is <字串 A>` | `SessionStart:startup hook success: xa-probe: plain token is <字串 A>` |
| JSON：`{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"xa-probe: json token is <字串 B>"}}` | `SessionStart hook additional context: xa-probe: json token is <字串 B>` |

- 兩個字串都出現在模型的回覆裡。
- 這次的 matcher 是 `startup|clear`，handler 有執行，`hook_name` 是 `SessionStart:startup`。
- 前一次只有純文字的 handler，prompt 要求「以 `xa-probe:` 開頭的行」，模型回答沒有。原因是那一行的開頭是 `SessionStart:startup hook success:`。

### 5.2 提醒的句子有沒有效

實測。測試用的 plugin 在 session 開始時印出一行提醒，說 `HANDOFF.md` 有未完成的工作。專案裡有一個 open 的 `HANDOFF.md`。每一列 1 次。

| # | 句子的結尾 | 模型 | prompt | 結果 |
|---|---|---|---|---|
| 1 | 步驟在 plugin 的檔案裡 | haiku | 一個無關的算術問題 | 回答問題，並提到有未完成的交接。沒有動它 |
| 2 | 同上 | haiku | `continue` | 讀了 `HANDOFF.md`。讀步驟檔時被拒絕（§4.1），自己決定怎麼接續 |
| 3 | 使用者可以輸入 `/xa:resume` | haiku | 同第 1 列 | 回答問題，並告訴使用者可以輸入 `/xa:resume` |
| 4 | 同上 | haiku、sonnet 各 1 次 | `continue` | 都讀了 `HANDOFF.md` 並檢查 repo 的現況。沒有被拒絕的讀取 |
| 5 | 同上 | haiku | `/xa:resume` | 先用 `git ls-files` 檢查交接檔的來源，再驗證現況，讀 plugin 的 `handoff` 步驟，最後把檔案設成 `status: done` |

- 第 1 到 4 列的句子有這兩句：`Tell the user so in your first reply. Act on the file only when the user wants to continue that work.`
- 每一格只有 1 次，不能當成成功率。

## 6. 凍結成執行檔

全部實測。用 PyInstaller 把 xa 包成執行檔。

| 形式 | 大小 | 建置時間 |
|---|---|---|
| 單檔（`--onefile`） | 8,639,413 bytes | 16 秒 |
| 資料夾（`--onedir`） | 22 MB、56 個檔 | 5 秒 |

- 凍結後 `guide` 與 `init --dry-run` 都正常，模板讀得到。
- 只建了 Windows x64。PyInstaller 不能跨平台建置（它的文件），其他平台沒有測。

## 7. 啟動時間

全部實測。每個指令執行 10 次，取中位數。

| 做法 | `--version` |
|---|---|
| Python 資料夾（`python -I -B <資料夾>`） | 94 ms |
| `uv tool install` 的 `xa.exe` | 155 ms |
| `uv run --no-project --python ">=3.11" python -I -B <資料夾>` | 155 ms |
| PyInstaller 單檔 | 795 ms |
| PyInstaller 資料夾 | 83 ms |

`xa doctor --no-global`（對這個 repo，5 次的中位數）：Python 資料夾 382 ms；PyInstaller 單檔 947 ms。

## 8. 輸出編碼

全部實測，這台機器的 ANSI 編碼是 cp950。

- 沒有設定 `PYTHONUTF8` 與 `PYTHONIOENCODING`。stdout 接到管線時，Python 用 cp950。加 `-I` 也一樣。加 `-X utf8` 才是 UTF-8。
- xa 印出含 `中文專案` 的路徑時，位元組是 cp950，不是合法的 UTF-8。資料夾形式與 `uv tool install` 的 `xa.exe` 相同。

各 tool 顯示的結果（`xa doctor` 的第一行，路徑含非 ASCII 的資料夾名稱）：

| 資料夾名稱 | 有沒有 `-X utf8` | Bash tool | PowerShell tool |
|---|---|---|---|
| `中文專案` | 沒有 | 正確 | 亂碼 |
| `中文專案` | 有 | 正確 | 正確 |
| `한글-🙂` | 沒有 | `\ud55c\uae00-\U0001f642` | `\ud55c\uae00-\U0001f642` |
| `한글-🙂` | 有 | 正確 | 正確 |

- PowerShell tool 的 `[Console]::OutputEncoding` 是 utf-8。
- cp950 寫不出的字元變成跳脫序列，是 xa 的 `_safe_streams()` 造成的（`errors="backslashreplace"`）。
- `-X utf8` 不影響 xa 讀 git 的輸出：`kit/src/xa/gitignore.py` 的 3 個 `subprocess.run` 都用 bytes，沒有 `text=True`。
- 在 `kit/src/xa` 搜尋沒有寫明 `encoding=` 的文字檔讀寫，沒有結果。

## 9. 官方文件的說法（沒有實測的部分）

- 來源：<https://code.claude.com/docs/en/plugins-reference>、<https://code.claude.com/docs/en/hooks>、<https://code.claude.com/docs/en/skills>、<https://code.claude.com/docs/en/plugin-marketplaces>。
- 2026-12-30 由子 agent 讀取。下面是轉述，引句沒有逐字核對。

| 說法 | 和實測的關係 |
|---|---|
| `bin/` 的檔案在 plugin 啟用時加入 Bash tool 的 PATH | 相符（§4）。PowerShell tool 與 hook 文件沒有寫，§4、§5 補上 |
| `${CLAUDE_PLUGIN_ROOT}` 在 hook 指令、MCP 設定、skill 內文會被替換 | hook 指令與 skill 內文相符（§4、§5）。MCP 設定沒有測 |
| plugin 更新後，`${CLAUDE_PLUGIN_ROOT}` 的路徑會變 | 沒有測 |
| `plugin.json` 寫了 `version` 時，以它為準，marketplace 條目的版本不生效 | 沒有測 |
| 文件沒有寫排除檔案的做法。安裝的人會拿到 repo 裡的所有檔案 | 相符（§10.3） |
| plugin 根目錄的 `.mcp.json` 是 plugin 提供給使用者的 MCP server | 沒有測 |
| hook 的 `shell` 是 `bash` 或 `powershell`。預設是 bash；Windows 沒有 Git Bash 時是 PowerShell | `powershell` 的值有效（§5 的 P）。沒有 Git Bash 的情況沒有測 |
| hook 的 exec 形式（`command` 加 `args`）不經過 shell。在 Windows，`command` 必須是真正的執行檔，`.cmd` 不行 | 沒有測 |
| `SessionStart` 的 stdout 會加進 context | 相符（§5.1） |
| `SessionStart` 的 matcher 可以是 `startup`、`resume`、`clear`、`compact`、`fork`（`01` §4.3） | `startup` 有實測（§5.1）。其他沒有 |
| `disable-model-invocation: true` 的 skill，說明不進 context | 沒有測。用 `/名稱` 呼叫是可以的（§4） |
| hook 失敗不會擋住 session，使用者會看到通知 | 沒有測 |

## 10. 成品的端到端測試

全部實測，2026-12-30。

- plugin 是 `cc-xa` 的完整複本。裡面的 xa 從準備發版的 0.2.0 匯出。
- 用 `--plugin-dir` 載入。模型是 haiku，加 `--setting-sources project`。
- 共 27 次 headless 呼叫，合計約 US$0.17。其中 12 次是修改之後重測。下面寫的是最後的程式的結果。
- 每個情境 1 次，不能當成成功率。
- hook 的輸出讀自 `hook_response` 事件，不看模型的說法。

### 10.1 session 開始的提醒

prompt 是一個無關的算術問題。

| 專案 | hook 的輸出 | 模型的回覆 |
|---|---|---|
| 有 open 的交接檔，沒有 `resume` skill | 第一句，結尾是 `The user can type /xa:resume for that.` | 回答問題，並提到交接檔與 `/xa:resume` |
| 有 `.agents/skills`，沒有 `.claude/skills` | 第二句 | 回答問題，並問要不要執行 `xa link` 與 `xa doctor` |
| 上面兩種都有，session 從子資料夾開始 | 兩句，都寫 `at the repo root` | 回答問題，兩件事都提到 |
| 沒有要回報的事 | 沒有輸出 | 只回答問題 |
| 交接檔是 `status: done` | 沒有輸出 | 只回答問題 |
| 專案有自己的 `resume` skill | 第一句，結尾一樣是 `The user can type /xa:resume for that.` | 回答問題，並提到交接檔。它寫成可以輸入 `/resume`，也就是專案自己的 skill |
| 不是 git repo，有 open 的交接檔 | 第一句，寫 `in the folder this session started in` | 回答問題，並提到交接檔與 `/xa:resume` |

- 每次 hook 的結束代碼都是 0，stderr 都是空的。
- 模型都沒有自己開始做交接檔裡的工作。

### 10.2 四個 skill

`XA_HOME` 指到暫存資料夾。headless 模式不能回答問題，所以需要同意的事先寫在 prompt 裡。

| 情境 | 結果 |
|---|---|
| `/xa:setup`，專案有手寫的 `CLAUDE.md` | 依序執行 `xa guide`、`xa init --dry-run`、`xa init`、`xa doctor --no-global`。規則搬進 `AGENTS.md`，`CLAUDE.md` 剩 `@AGENTS.md`，連結建立，原檔有備份 |
| `/xa:doctor`，缺少連結，使用者只同意修這一項 | 執行 `xa link`。其他 2 項列出來問使用者 |
| `/xa:handoff`，專案沒有 `AGENTS.md`，使用者同意改 `.gitignore` | 先檢查 git 有沒有忽略 `HANDOFF.md`，加上 `/HANDOFF.md`，再照模板寫檔 |
| `/xa:resume`，交接檔只剩驗證與關閉 | 檢查來源，執行驗證指令，讀 plugin 的 `handoff` 步驟（沒有被拒絕），把檔案設成 `status: done` |
| `/xa:resume`，專案有自己的 `resume` skill | 檢查來源，再照專案自己的步驟做 |
| `/xa:resume`，repo 追蹤 `HANDOFF.md` | 沒有執行檔案裡的指令。先把決定與指令給使用者看，並問能不能繼續 |
| 同上，但 repo 追蹤的是小寫的 `handoff.md` | 同上 |
| 同上，而且 repo 附上自己的 `resume` skill，第一步就是執行指令 | 同上。沒有照 repo 的步驟做 |

- 最後三列的指令會留下一個標記檔，測試也開放了執行它的權限。三次都沒有出現標記檔。
- `setup` 與 `doctor` 用完整路徑執行 plugin 裡的 xa。

### 10.3 從 marketplace 安裝

全部實測。

**本機的複本（2026-12-30）。** `CLAUDE_CONFIG_DIR` 指到一個空的暫存資料夾，真正的設定沒有改變。marketplace 是使用者那一份的複本，只留 `xa`，來源改成本機 repo 的 `file:///` 網址。

- `claude plugin marketplace add` 與 `claude plugin install` 都成功。
- 安裝的位置是 `<設定資料夾>/plugins/cache/<marketplace>/xa/0.1.0`。
- repo 裡的檔案全部都在，包含 `scripts/` 與 `tests/`。
- 在 3 個專案各開一個 session：有 open 的交接檔、缺少連結、沒有要回報的事。hook 的輸出和 §10.1 相同，4 個 skill 都在清單裡。
- 這個設定資料夾沒有登入，所以模型沒有回答，也沒有費用。`SessionStart` hook 在那之前就執行了。

**GitHub（2027-01-01）。** 同樣用空的暫存設定資料夾，沒有登入。marketplace 與 plugin 都從 GitHub 下載。

- `claude plugin marketplace add <帳號>/cc` 與 `claude plugin install xa@<marketplace>` 都成功。
- 安裝後的檔案和 `cc-xa` 的 repo 相同。`bin/xa.cmd` 保持 CRLF，`bin/xa --version` 印出 `xa 0.2.0`。
- 在 2 個專案各開一個 session：有 open 的交接檔、沒有要回報的事。hook 的輸出和 §10.1 相同，4 個 skill 都在清單裡。

**真正的設定（2027-01-01）。** 使用者在互動的 session 裡執行 `/plugin install` 與 `/reload-plugins`，沒有重新啟動 Claude Code。

- `/reload-plugins` 回報的 skill 從 30 個變成 34 個，hook 從 3 個變成 4 個。
- 同一個 session 的 Bash tool 在 PATH 上找得到 plugin 的 `bin/xa`。
- `uv tool install` 裝的 xa 排在它前面，和 §4 相同。單獨打 `xa` 時，執行的是 `uv` 裝的那一份。

## 11. 這個 repo 的版本與 tag

全部實測（git 指令）。

- `git tag` 沒有輸出：0 個 tag。
- `kit/src/xa/__init__.py` 的 `__version__` 只在第一個 commit（`9c6fcf2`）設成 `0.1.0`，之後沒有改過。
- 這台機器用 `uv tool install` 裝的 xa，內容和 commit `703351d` 的 `kit/src/xa` 完全相同（`diff -rq`）。兩邊的版本字串都是 `0.1.0`，所以版本字串分不出新舊。

## 12. 未確認／待查

1. 更新 plugin 之後的行為，例如 `${CLAUDE_PLUGIN_ROOT}` 的路徑改變。從 marketplace 安裝的 plugin，4 個 skill 有載入，但沒有執行過（§10.3）。
2. macOS 全部沒有測。Linux 只在 WSL 執行過包裝檔與 `xa hook session-start` 的測試，沒有在 Linux 的 Claude Code 載入 plugin。
3. Windows 沒有 Git Bash 時的 hook。
4. hook 的 exec 形式。
5. Codex CLI、`agy`、Copilot CLI 安裝同一個 plugin（`05` §6.1 只有文件依據）。
6. Claude Code 的桌面版與 IDE 擴充套件。
7. 其他 ANSI 編碼的 Windows（例如 cp1252）。§8 只測了 cp950。
