# 0003 共用 skills：實體放在 ~/.agents/skills/

- 狀態：已實作
- 日期：2026-12-19
- 修訂：2026-12-24。專案只有 `.claude/skills/` 時，實體留在那裡，`.agents/skills` 做成連結。兩個都是有內容的資料夾時，都不動（`0012`）。
- 對應：`../README.md`「開放問題」問題 3

## 決定

1. 要給四個工具共用的 skill，實體放在 `~/.agents/skills/<name>/`。
2. Claude Code 經由 junction `~/.claude/skills/<name>` 看到它。
3. 只給某個工具用的 skill，留在那個工具自己的目錄。
4. 專案層：實體放在 `.agents/skills/`。`.claude/skills` 是指向它的整個目錄的 junction。
5. 用 `xa skills` 操作：
   - `share <name>`：把 Claude 的 skill 搬成共用，原位置留 junction。
   - `unshare <name>`：反向操作。
   - `link <name>`：讓 Claude 看到一個已在 `~/.agents/skills/` 的 skill。
   - `status`：列出重複、內容不同、失效的 junction。
6. Claude Code 的設定資料夾被 `CLAUDE_CONFIG_DIR` 搬動時，連結放在 `<該資料夾>/skills/<name>`。規則和 `0002` 第 5 點相同。原因：設了之後，Claude Code 只從那裡讀使用者層的 skill（`22` §3，已實測）。
7. skill 資料夾裡必須有檔名完全是 `SKILL.md` 的檔。只差大小寫時（例如 `skill.md`），`share` 與 `link` 拒絕，並建議改名。原因：Codex 用完整檔名比對（`20` §3.4，原始碼），而且三個工具在 Linux 都不把 `skill.md` 當成 skill（`23` §3.4、§4.3、§5.2，已實測）。
8. `SKILL.md` 本身是 symlink 檔時，`xa doctor` 與 `xa skills status` 發 warning，但不拒絕。原因：Codex 不列出這種 skill（`23` §4.2，已實測）；Claude Code 與 Copilot CLI 沒有測。xa 不跟隨這個連結，所以不知道它指向的檔讀不讀得到。`link` 只連結整個資料夾，不受影響。`share` 與 `unshare` 會搬資料夾：`SKILL.md` 是相對路徑的 symlink、而且路徑用 `..` 離開 skill 資料夾時，搬移後它會指到別處，所以這兩個指令在搬移前拒絕（exit 2，`--dry-run` 也一樣）。指向絕對路徑或資料夾內的連結照常搬移。

## Linux 與 macOS 的連結（2026-12-19 補充）

Linux 與 macOS 沒有 junction，xa 在這兩個系統建立 symlink。本檔寫 junction 的地方，在這兩個系統都是 symlink。

1. symlink 存相對路徑。xa 用兩邊的真實路徑計算：`relpath(realpath(目標), realpath(連結所在的資料夾))`。
2. 兩邊不在同一個根底下時，存絕對路徑。根的定義：專案層是專案根目錄，使用者層是 home。
3. 專案層與使用者層用同一條規則。
4. 已經存在、而且指向正確位置的連結，不論相對或絕對，都不重建。
5. Windows 的 junction 只能存絕對路徑，不變。

原因：

- 絕對路徑的 symlink 在專案改名後失效（`21` §5.2，實測）。專案掛載到別的路徑時也一樣，例如 devcontainer。
- 用 dotfiles 在 Linux 與 macOS 之間同步 `~/.claude` 時，兩邊的家目錄路徑不同，絕對路徑會失效（`20` §6.3，程式碼推論）。
- 用真實路徑計算，是因為系統從連結實際所在的資料夾解析相對路徑。`~/.claude` 本身是 symlink 時，用字面上的路徑會算錯。

不選的做法：使用者層維持絕對路徑。它在家目錄路徑改變時失效，而用真實路徑計算已經解決 `~/.claude` 是 symlink 的情況。

代價：使用者之後把 `~/.claude` 搬到別處時（例如改成指向 dotfiles 的 symlink），裡面的相對連結會失效。`xa skills status` 會列出失效的連結，`xa skills link` 可以重建。

## 原因

| 事實 | 來源 |
|---|---|
| Codex、`agy`、Copilot 原生讀 `~/.agents/skills/`。Codex 與 `agy` 已實測 | `09` §4 |
| Claude 只讀 `~/.claude/skills/`，但跟隨單一 skill 的 junction | `09` §4（專案層實測） |
| `agy` 不列出「單一 skill 是 junction」的 skill | `09` §4 |
| 建立目錄 junction 不需要管理員權限 | `09` §6 |

- 因為 `agy` 不跟隨單一 skill 的 junction，實體必須放在 `~/.agents/skills/`，不能反過來放在 `~/.claude/skills/`。
- 全域層不用整個目錄的 junction。原因有兩個：
  - `~/.claude/skills/` 有很多只給 Claude 用的 skill。
  - `~/.agents/skills/` 也由 `skills` CLI 管理。

## 不選的做法

- **`~/.claude/skills/` 當來源**（問題 3 的選項 B）。Codex 沒有「額外 skills 目錄」的設定，`agy` 不列出單一 skill 的 junction。
- **複製到每個工具的目錄。** 複本會漂移。這台機器已經有內容不同的複本（README「觀察」第 4 點）。

## 代價與風險

- `agy` 的同名優先序：`~/.gemini/skills/` 與 `~/.gemini/config/skills/` 的同名 skill 會蓋過 `~/.agents/skills/`。`xa skills status` 會警告。
- Copilot CLI 設了 `COPILOT_HOME` 後，不讀 `~/.agents/skills/`（`04`）。
- junction 不能跨機器。換電腦要重新執行 `xa skills link`。Linux 與 macOS 的相對 symlink 在設計上可以跟著 dotfiles 同步，但沒有跨機器實測。

## 驗證

- `xa skills` 的單元測試（暫存的 home）：`kit/src/xa/skills.py`、`kit/tests/unit/test_skills.py`（commit `5261ffd`）。
- 專案層的 `.claude/skills` junction 由 `xa init` 建立，E2 已實測（`18` §4）。`xa skills share` 沒有在真的 home 執行過。
- `16` C5（已實測）：專案層的 `.claude/skills` junction 不會讓 Copilot CLI 重複列出 skill。
- `16` §1.4（已實測）：設了 `COPILOT_HOME` 時，Copilot CLI 不讀 `~/.agents/skills/`。這是上面列的風險。
- `19`（已實測）：Claude Code 2.1.352 把 `~/.claude/skills/` 底下的單一 skill junction 列為 `User` 層 skill。`agy` 1.6.0 列出 `~/.agents/skills/` 的 skill。專案層已在 `09` 實測。
- `21`（已實測，WSL 的 Ubuntu 24.04）：xa 在 Linux 建立、移除、搬移 symlink 都正確，連結指向的內容沒有被刪。相對路徑的規則有單元測試，其中實際建立 symlink 的測試只在 Linux 與 macOS 執行。macOS 沒有實測。
- `23`（已實測，Linux）：Claude Code、Codex、Copilot CLI 都跟隨 skill 資料夾的 symlink，相對與絕對的連結都可以。`~/.claude` 本身是 symlink 時，只有用真實路徑計算的相對連結讀得到。
- 第 6 到 8 點的單元測試：`kit/tests/unit/test_tool_dirs.py`、`test_skill_files.py`、`test_name_case.py`。
