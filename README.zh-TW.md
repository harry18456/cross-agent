# cross-agent

[English](README.md) | 繁體中文

研究與工具：讓工程師在 Claude Code、Codex CLI、Antigravity CLI（`agy`）、GitHub Copilot CLI 之間切換時，共用知識與 context。

| 想做的事 | 看哪裡 |
|---|---|
| 看研究結果 | [docs/README.md](docs/README.md) |
| 看做了哪些決定、為什麼 | [docs/decisions/README.md](docs/decisions/README.md) |
| 在自己的專案使用 | [kit/README.md](kit/README.md) |

## 做法摘要

以專案層為主。隊友 clone 這個 repo 時也需要的東西，都放在專案裡（`0010`）：

1. 專案規則與知識地圖寫在根目錄的 `AGENTS.md`。四個工具都讀它。既有的 `CLAUDE.md` 改成一行 `@AGENTS.md`。
2. 專案知識寫在 `docs/`，跟程式碼一起 review。
3. 換 agent 前，用 `handoff` skill 在 repo 根目錄寫 `HANDOFF.md`。下一個 agent 用 `resume` skill 接手。
4. skills 放在 `.agents/skills/`。Claude Code 經由 `.claude/skills` 這個連結看到它們。專案原本只有 `.claude/skills/` 時，連結的方向相反，不用搬檔案。
5. 專案的 MCP server 寫在 `.mcp.json`。`xa mcp` 產生 Codex 與 `agy` 的設定。

專案已經有其中一種檔時，xa 從它開始，補上缺的那一邊。兩邊不同時 xa 不猜，由你選（`0012`）。

在專案執行 `xa init` 之後，對任何一個 agent 說：「執行 `xa guide`，照它帶我完成設定」。agent 會從專案的檔案找答案，其餘的一次問你一題，填完 `AGENTS.md`（`0013`）。

全域層是選用，只放個人偏好：個人規則寫一份，用 `xa sync` 寫到四個工具各自的位置；個人 skills 用 `xa skills` 共用。

`xa` 是這個 repo 裡的小工具。它建立上面的結構、檢查漂移、同步個人規則與 skills。

Claude Code 的使用者可以用 plugin 取得 `xa`：`cc-xa` 這個 repo（和這個 repo 同一個 GitHub 帳號）內含一份工具、四個 skill，以及有 open 的交接檔時在 session 開始印出的一行提醒（`0014`）。

## 授權

MIT。全文在 [LICENSE](LICENSE)。
