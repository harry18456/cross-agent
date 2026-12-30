# 決策紀錄

這個資料夾記錄第二階段（決定與實作）的決定。

- 研究的事實在 `../research/`。總索引在 `../README.md`。
- 2026-12-18 起，使用者把決定交給主 agent。主 agent 依研究結果決定，subagent 實作與測試，主 agent 判斷結果可不可以接受。
- 每份決定都有：決定、原因、不選的做法、代價與風險、驗證方式。
- 狀態的意思：
  - 已決定：寫好決定與原因。
  - 已實作：`kit/` 有對應的程式，並有單元測試。
  - 已實測：用真的 CLI 確認過。

## 一覽

| 編號 | 決定 | 對應的問題 | 狀態 |
|---|---|---|---|
| [0001](0001-project-instructions-agents-md.md) | 專案層只用 `AGENTS.md` | 問題 1 | 已實測 |
| [0002](0002-global-instructions-single-source.md) | 全域指令：一份來源，寫到四個工具 | 問題 2 | 已實作 |
| [0003](0003-skills-single-location.md) | 共用 skills 的實體放在 `~/.agents/skills/` | 問題 3 | 已實作 |
| [0004](0004-knowledge-in-repo-docs.md) | 知識放在 repo 的 `docs/`，`AGENTS.md` 當地圖 | 問題 4 | 已實測 |
| [0005](0005-handoff-file-and-skills.md) | 任務交接：根目錄的 `HANDOFF.md` 加兩個 skill | 問題 5 | 已實測 |
| [0006](0006-code-navigation-builtin-search.md) | 程式碼導航：用內建搜尋，不加共用索引 | 問題 6 | 已決定 |
| [0007](0007-multi-agent-terminal-optional.md) | 多 agent 終端機：選用 | 問題 7 | 已決定 |
| [0008](0008-mcp-config-single-source.md) | MCP 設定：專案層以 `.mcp.json` 為來源 | 範圍較小的問題 1 | 已實測 |
| [0009](0009-own-tool-not-generator.md) | 同步工具：用自己的小工具 xa，不用 rulesync | `0002`、`0003`、`0008` 的實作 | 已實作 |
| [0010](0010-project-layer-first.md) | 範圍：以專案層為主，全域層選用 | 使用者的問題：影響全域還是專案 | 已實作 |
| [0011](0011-trust-boundary.md) | 信任邊界：xa 用在你信任的 repo | 使用者的問題：這些處理都必要嗎 | 已決定 |
| [0012](0012-any-existing-file-as-start.md) | 任何一個既有的檔案都能當起點 | 使用者的要求：有其中一個就可以 | 已實作 |
| [0013](0013-guide-command-for-setup.md) | 設定的引導：`xa guide` 印出給 agent 的步驟 | 使用者的問題：`xa init` 之後，能不能讓 agent 帶著完成設定 | 已實測 |
| [0014](0014-claude-code-plugin.md) | 分發：用 Claude Code plugin 包裝 xa，另加 session 開始的提醒 | 範圍較小的問題 2；使用者的要求：把 xa 包成 plugin | 已決定 |

## 合起來的樣子

| 要共用的東西 | 放在哪裡 | 四個工具怎麼讀到 |
|---|---|---|
| 專案規則與知識地圖 | 專案的 `AGENTS.md` | 直接讀。既有專案的 `CLAUDE.md` 用一行 `@AGENTS.md` 指過去（`0012`） |
| 專案知識 | 專案的 `docs/` | 依 `AGENTS.md` 的地圖讀 |
| 進行中的任務 | 專案根目錄的 `HANDOFF.md` | `handoff`、`resume` 兩個 skill，加上 `AGENTS.md` 的規則。Claude Code 裝了 plugin 時，session 開始另有一行提醒（`0014`） |
| 專案 skills | 專案的 `.agents/skills/` 或 `.claude/skills/` | 另一個路徑是連結（`0012`） |
| 專案 MCP server | 專案的 `.mcp.json` | Codex 與 `agy` 讀 `xa mcp` 產生的檔 |
| 個人規則（選用，`0010`） | `~/.agents/instructions/shared.md` | `xa sync` 寫到四個工具各自的位置 |
| 個人 skills（選用，`0010`） | `~/.agents/skills/` | Claude 經由單一 skill 的 junction，其他直接讀 |
