# 0003 共用 skills：實體放在 ~/.agents/skills/

- 狀態：已實作
- 日期：2026-12-19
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
- junction 不能跨機器。換電腦要重新執行 `xa skills link`。

## 驗證

- `xa skills` 的單元測試（暫存的 home）：`kit/src/xa/skills.py`、`kit/tests/unit/test_skills.py`（commit `5261ffd`）。
- 專案層的 `.claude/skills` junction 由 `xa init` 建立，E2 已實測（`18` §4）。`xa skills share` 沒有在真的 home 執行過。
- `16` C5（已實測）：專案層的 `.claude/skills` junction 不會讓 Copilot CLI 重複列出 skill。
- `16` §1.4（已實測）：設了 `COPILOT_HOME` 時，Copilot CLI 不讀 `~/.agents/skills/`。這是上面列的風險。
- `19`（已實測）：Claude Code 2.1.352 把 `~/.claude/skills/` 底下的單一 skill junction 列為 `User` 層 skill。`agy` 1.6.0 列出 `~/.agents/skills/` 的 skill。專案層已在 `09` 實測。
