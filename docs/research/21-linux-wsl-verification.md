# 21 xa 在 Linux（WSL）的實測

- 日期：2026-12-19
- 執行者：一位子 agent 執行，主 agent 對照程式碼抽查後整理
- 目的：xa 之前只在 Windows 測過。這份紀錄補上 Linux 的行為：symlink、檔案權限、路徑處理。
- 受測版本：commit `a21a7d1` 的 `kit/`
- 範圍：只執行 xa 自己。沒有啟動任何 agent，沒有呼叫模型。

## 0. 重點

1. **xa 在 Linux 建立、移除、搬移 symlink 都正確（實測）。** 連結指向的內容都沒有被刪。
2. **單元測試是 771 passed、2 failed、41 skipped（實測）。** 兩個失敗的原因都是測試寫死了 Windows 的行為，xa 本身正確。
3. **在 Windows 被跳過的 5 個測試第一次執行，全部通過（實測）。** 它們測的是 symlink 與 umask。
4. **找到 3 個要修的問題。** Linux 加 Python 3.11 會當掉（模擬）。mypy 在 Linux 的設定下有 3 個錯誤（實測）。訊息建議的 `rmdir` 在 Linux 移不掉 symlink（實測）。
5. **macOS 沒有測。** 這台機器沒有 macOS。

## 1. 環境

| 項目 | 內容 |
|---|---|
| 系統 | WSL2 的 `Ubuntu-24.04`（24.04.4 LTS），核心 `6.18.33.2-microsoft-standard-WSL2`，x86_64 |
| Python | 系統的 `/usr/bin/python3`，3.12.3 |
| uv | 0.12.1，WSL 內原本就有，沒有下載 |
| git | 2.43.0 |
| 檔案系統 | ext4。測試都在 `/tmp` 底下的暫存資料夾 |
| umask | 0022 |

Windows 端的 uv 是 0.12.19。`uv.lock` 用 0.12.1 執行 `uv sync --frozen` 沒有問題。

## 2. 方法

1. 把 `kit/` 複製到 WSL 的 `/tmp/xa-linux-test-<亂數>/`。來源是 `/mnt/d` 底下的工作目錄，只用來讀取。
2. 複製後把權限設成 644 與 755，和 git clone 的結果相同。
3. 隔離環境：
   - `PATH` 只留 Linux 的路徑。WSL 預設會附加 Windows 的路徑。
   - `HOME`、`XDG_*`、`TMPDIR`、三個 `UV_*` 變數都指向暫存資料夾。
   - `XA_E2E` 沒有設定。
4. 執行 `uv sync --frozen`、`uv run --frozen pytest -q -p no:cacheprovider -rs`、`mypy`、`ruff`。
5. 手動試跑 xa。每個指令都加 `--home <暫存資料夾裡的假 home>`。
6. 測試前後各記錄一次 WSL 家目錄的檔名清單，用來確認沒有留下東西。

測試不在 `/mnt/d` 底下執行。原因：那是 Windows 的檔案系統（9p），symlink 與權限的行為和 Linux 不同。

測試跑了兩輪，結果相同。第一輪結束後 WSL 閒置關機，`/tmp` 被清空，所以重跑一次。

## 3. 單元測試

結果：**771 passed、2 failed、41 skipped**，共 814 個。Windows 上是 781 passed、33 skipped，總數相同。

### 3.1 第一次執行的 5 個測試

這 5 個在 Windows 被跳過，在 Linux 全部通過：

- `test_remove_link_uses_unlink_for_symlinks`
- `test_scope_write_goes_through_file_symlinks`
- `test_backup_of_file_symlink_copies_content`
- `test_sync_refuses_file_symlink_leaving_home`
- `test_final_mode_reads_the_real_umask`

`test_packaging` 也有執行：在 Linux 用 `uv build` 建 wheel，通過。

### 3.2 跳過的 41 個

| 數量 | 原因 |
|---|---|
| 28 | 端到端測試，沒有設 `XA_E2E=1` |
| 9 | junction 是 Windows 才有的連結 |
| 4 | 其他 Windows 專用的行為：跨磁碟的錯誤碼、磁碟代號、反斜線、檔名不分大小寫 |

### 3.3 失敗的 2 個

| 測試 | 錯誤 | 原因 |
|---|---|---|
| `test_helpers.py::test_tree_snapshot_sees_empty_folders_and_link_targets_change` | `NotADirectoryError`，發生在 `(root / "l").rmdir()` | 用 `rmdir` 移除連結只對 junction 有效 |
| `test_project.py::test_messages_use_past_tense_after_changes` | 期望的字串是 `would create junction`，實際是 `would create symlink` | 期望的字串寫死了 `junction`。xa 在 Linux 印 `symlink` 是對的 |

兩個都是測試的問題。

## 4. mypy 與 ruff

- ruff：`All checks passed!`
- mypy：3 個錯誤。

  ```
  src/xa/fsutil.py:78: error: Returning Any from function declared to return "bool"  [no-any-return]
  src/xa/fsutil.py:78: error: Module has no attribute "IO_REPARSE_TAG_MOUNT_POINT"  [attr-defined]
  src/xa/fsutil.py:195: error: Module has no attribute "CreateJunction"  [attr-defined]
  ```

`mypy --platform win32` 通過。`--platform linux` 與 `--platform darwin` 都是這 3 個錯誤。

在暫存複本把 `os.name == "nt"` 改成 `sys.platform == "win32"`，並在 `fsutil.py:72` 的函式加上平台判斷後，三個平台的 mypy 都通過（實測）。

只在 Windows 跑 mypy 抓不到這類問題。

## 5. 手動試跑

| 項目 | 結果（都是實測） |
|---|---|
| `xa init` | `.claude/skills` 是 symlink，用絕對路徑指向 `<專案>/.agents/skills`。`git status --porcelain` 沒有列出 `.claude`。`.gitignore` 加了 `/HANDOFF.md` 與 `.claude/skills` |
| 新檔的權限 | 檔案 644、資料夾 755。umask 是 077 時是 600 與 700 |
| 第二次 `xa init` | 沒有任何改動。`--dry-run` 也沒有改動 |
| `xa doctor --no-global` | 0 個 error、0 個 warning、0 個 info |
| `xa link`：已是正確的 symlink | 回 `link: OK`，沒有改動 |
| `xa link`：指向別處或失效的 symlink | 結束代碼 2，沒有改動，被指向的資料夾完整。但訊息建議的 `rmdir` 無效，見第 6 節 |
| `xa link`：手動建立的相對路徑 symlink | 判定為 OK，`doctor` 也沒有問題 |
| `xa link --migrate`：有內容的真資料夾 | skill 搬到 `.agents/skills`，內容的 sha256 與權限都沒變。指向共用位置的連結被移除，內容完整。重複的 skill 進了備份 |
| `xa link --migrate`：同名 skill 內容不同 | 結束代碼 2，沒有改動 |
| `xa mcp` | 產生 `.codex/config.toml` 與 `.agents/mcp_config.json`，權限 644。第二次執行與 `--check` 都回 `unchanged`。`.mcp.json` 是 600 時，輸出也是 600 |
| `xa sync` | 4 個目標的位置與內容都正確。原有的 600 檔加了區塊後仍是 600。備份資料夾是 700 |
| `xa sync --remove` | 3 個由 xa 產生的檔被刪除。使用者原有的檔還原成一字不差，權限不變 |
| `xa skills share` 與 `unshare` | share 後 `~/.claude/skills/demo` 是指向 `~/.agents/skills/demo` 的絕對路徑 symlink。內容與權限不變。unshare 後還原完整 |
| 專案路徑是假 home | `init`、`link`、`mcp` 都以代碼 2 拒絕，沒有改動 |

### 5.1 檔名大小寫

Linux 區分檔名的大小寫。下列是實測到的行為：

- 專案同時有 `AGENTS.md` 與 `agents.md` 時，它們是兩個檔。`xa doctor` 回 `No problems found`，沒有提到 `agents.md`。
- skill 的檔名是 `skill.md` 時，`xa doctor` 與 `xa skills status` 都略過這個資料夾，沒有提示。`xa skills share` 以代碼 2 拒絕，訊息是 `not a skill folder with SKILL.md`。
- 有 `Mixed` 與 `mixed` 兩個 skill 時，`xa skills status` 建議執行 `xa skills link mixed`。但這個指令以代碼 2 拒絕，訊息是 `differ only in case`。

### 5.2 其他

- **結尾有 `/` 的忽略規則對 symlink 無效。** `.gitignore` 只有 `.claude/skills/` 時，git 2.43 不會忽略這個 symlink。`xa init` 會補上不帶斜線的 `.claude/skills`。`kit/README.md` 的說明和這個結果一致。
- **專案改名後，連結失效。** xa 建立的 symlink 用絕對路徑。改名後 `xa doctor` 報 error，`xa link` 以代碼 2 拒絕，要先手動移除連結。
- **家目錄裡的檔本身是 symlink 時（dotfiles 的做法）：** 目標在 home 內時，xa 經由連結寫入並保留連結。目標在 home 外時，xa 拒絕，外部的檔沒有被改。

## 6. 找到的問題

| 編號 | 問題 | 位置 | 依據 |
|---|---|---|---|
| 1 | Linux、macOS 加 Python 3.11 時，`init`、`link`、`doctor`、`skills` 以 `AttributeError` 結束。`init` 在寫完模板與 `.gitignore` 之後才當掉 | `kit/src/xa/fsutil.py:72-87` | 模擬 |
| 2 | mypy 在 Linux 與 macOS 的設定下有 3 個錯誤 | `kit/src/xa/fsutil.py:78`、`:195` | 實測 |
| 3 | 訊息叫使用者用 `rmdir` 移除連結。Linux 上 `rmdir` 回 `Not a directory`，要用 `unlink` | `doctor.py:237`、`project.py:172`、`:178`、`:201`、`skills.py:122`、`:133`、`:175`、`:605` | 實測 |
| 4 | 2 個單元測試寫死了 Windows 的行為 | 見 3.3 | 實測 |
| 5 | 專案層的 symlink 用絕對路徑。專案改名或掛載到別的路徑時，連結失效 | `kit/src/xa/fsutil.py:188-197` | 實測 |
| 6 | 每個 skill 名稱都少於 4 個字元時，`xa skills status` 的表頭變成 `SKILLWHERE` | `kit/src/xa/skills.py:255` | 實測 |
| 7 | 檔名大小寫寫錯時沒有提示（見 5.1） | `doctor.py`、`skills.py` | 實測 |

第 1 項的說明：

- Python 3.11 沒有 `os.path.isjunction`，所以 xa 改用自己的判斷函式。這個函式讀取 `stat.IO_REPARSE_TAG_MOUNT_POINT`。
- Linux 的 Python 3.12.3 上，`hasattr(stat, "IO_REPARSE_TAG_MOUNT_POINT")` 是 False（實測）。
- WSL 裡沒有 Python 3.11，所以用模擬：在 3.12 上把 `is_junction` 換成 3.11 用的函式，再執行指令。
- 在函式開頭加上「不是 Windows 就回 False」之後重跑同一個模擬，7 個指令都以代碼 0 結束。
- `requires-python` 是 `>=3.11`，所以 Linux 上用 3.11 的人會遇到。哪些發行版預設是 3.11，這份紀錄沒有查證。
- 唯一測到這個函式的單元測試只在 Windows 執行，所以之前沒有發現。

### 6.1 處理結果

2026-12-19 的第四輪修正處理了這 7 項：

| 編號 | 處理 |
|---|---|
| 1 | 判斷函式在不是 Windows 的系統直接回 False。新增每個平台都執行的測試 |
| 2 | 只在 Windows 存在的 API 改用 `sys.platform == "win32"` 判斷。`mypy src --platform linux` 與 `mypy src --platform darwin` 都通過（主 agent 在 Windows 執行） |
| 3 | 訊息裡的指令依系統決定：Windows 是 `rmdir`，其他系統是 `unlink` |
| 4 | 兩個測試改用 `fsutil.remove_link` 與 `fsutil.LINK_WORD` |
| 5 | Linux 與 macOS 的 symlink 改存相對路徑（決策 `0003`）。專案搬移後留下的失效連結，`xa link` 與 `xa init` 會換掉 |
| 6 | 欄寬至少是表頭寬度加 2 |
| 7 | `xa doctor` 新增 `agents-md-case`、`skill-md-case`。`xa skills status` 新增 `skill-name-case`、`skill-md-case` |

修正後，實作的子 agent 在同一個 WSL 重跑單元測試（Python 3.12.3，離線）：947 passed、17 skipped、0 failed。這次沒有收集端到端測試。ruff 與 uv 相關的測試被跳過，原因是離線環境缺少套件快取。

之後的一批（`7d9f5f1`，全域路徑）由實作的子 agent 在同一個 WSL 重跑：1080 passed、19 skipped、0 failed（Python 3.12.3，離線）。

最後一次修正（`SKILL.md` 的相對 symlink，見 `0011` 的驗證）由主 agent 在同一個 WSL 重跑：1086 passed、19 skipped、0 failed（Python 3.12.3，離線，家目錄指到 `/tmp` 底下的暫存資料夾）。真實 symlink 的兩個測試都有執行：相對連結被拒絕，絕對連結照常搬移。

沒有做：在 Linux 用真的 Python 3.11 執行（第 8 節第 2 項）。依決策 `0011` 收尾時決定不做，已寫進 `kit/README.md` 的「限制」。

## 7. 在 WSL 留下的變化

沒有。

- 暫存資料夾已全部刪除。
- WSL 家目錄的檔名清單（深度 4 以內）在測試前後相同。
- 沒有使用 `sudo`，沒有安裝系統套件，沒有啟動另一個發行版。

## 8. 沒有測的項目

1. **macOS。** 這台機器沒有 macOS。
2. **Linux 上真的 Python 3.11。** 第 6 節的第 1 項只有模擬。
3. **Linux 上的 agent 是否讀到 xa 建立的檔。** 這需要在 WSL 安裝並登入各工具，也會呼叫模型。
4. **換行是 LF 的版本。** 工作目錄有 22 個 `.py` 是 CRLF，git 裡是 LF。測試直接複製工作目錄。失敗的原因和換行無關。
5. **`/mnt/<磁碟>` 底下的專案。** WSL 經由 9p 存取 Windows 的檔案系統，行為和 ext4 不同。

## 9. 來源

- 本機實測，2026-12-19，WSL2 `Ubuntu-24.04`。紀錄檔留在這台機器的暫存區，沒有放進 repo。
- 位置欄的行號對應 commit `a21a7d1`。
