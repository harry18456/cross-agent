# 19 全域層的暫時探針

- 日期：2026-12-19
- 執行者：主 agent
- 目的：確認決策 `0002` 與 `0003` 在全域層用到的兩個讀取位置。專案層已在 `09`、`16`、`18` 實測。

## 0. 重點

1. **Claude Code 讀得到 `~/.claude/skills/` 底下的單一 skill junction（實測）。** `/context` 把它列為 `User` 層的 skill。
2. **`agy` 讀 `~/.agents/skills/`（實測）。** `/skills` 列出探針 skill 與它的 description。
3. **`agy` 讀 `~/.gemini/config/AGENTS.md`（實測）。** 模型答對檔案內的探針字串。
4. **探針全部移除，沒有殘留。** 從建立到移除共 15 秒。

## 1. 版本

| 工具 | 版本 |
|---|---|
| Claude Code | 2.1.352 |
| `agy` | 1.6.0 |

兩者都在研究期間自動更新過。`09` 的版本是 Claude Code 2.1.346、`agy` 1.5.30。

## 2. 方法

一個 Python script 依序執行下列步驟。清理放在 `finally`，所以檢查失敗也會移除探針。

1. 確認 3 個目標路徑都不存在。
2. 建立 `~/.agents/skills/xa-probe-<8 個十六進位字元>/SKILL.md`。description 寫明這是暫時的測試。
3. 建立 junction：`~/.claude/skills/xa-probe-<id>` → `~/.agents/skills/xa-probe-<id>`。
4. 建立 `~/.gemini/config/AGENTS.md`，內容只有一行探針字串。這個檔原本不存在。
5. 執行 3 個檢查。工作目錄是暫存區的空資料夾。
6. 移除 junction（只移除連結）、移除 skill 資料夾、刪除 `AGENTS.md`。
7. 刪除 Claude Code 為這個工作目錄建立的 `~/.claude/projects/` 子資料夾（1 個）。

## 3. 結果

| 檢查 | 指令 | 呼叫模型 | 結果 |
|---|---|---|---|
| Claude Code 列出單一 skill junction | `claude -p "/context"` | 否 | 列出，層級是 `User` |
| `agy` 列出 `~/.agents/skills/` 的 skill | `agy -p "/skills"` | 否 | 列出，含 description |
| `agy` 讀 `~/.gemini/config/AGENTS.md` | `agy -p "<問探針字串>"` | 是，1 次 | 答對探針 |

## 4. 在這台機器留下的變化

| 位置 | 變化 |
|---|---|
| `~/.agents/skills/`、`~/.claude/skills/` | 探針已移除，沒有殘留 |
| `~/.gemini/config/AGENTS.md` | 已刪除，回到不存在的狀態 |
| `~/.claude/projects/` | 探針建立的 1 個子資料夾已刪除 |
| `agy` 的對話紀錄 | 2 次 `agy -p` 各留 1 個對話，沒有刪除 |

探針存在的 15 秒內，同時執行的其他 agent session 可能看到探針 skill。它的 description 寫明不要使用。

## 5. 沒有測的項目

- Codex 與 Copilot CLI 的全域層。Codex 讀 `~/.codex/AGENTS.md` 與 `~/.agents/skills/` 已在 `09` 實測。Copilot CLI 見 `16`。
- 全域指令檔的區塊標記（`<!-- xa:shared:begin ... -->`）對模型回答的影響。
- 長期使用：探針只存在 15 秒。
