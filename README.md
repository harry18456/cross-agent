# cross-agent

研究與工具：讓工程師在 Claude Code、Codex CLI、Antigravity CLI（`agy`）、GitHub Copilot CLI 之間切換時，共用知識與 context。

| 想做的事 | 看哪裡 |
|---|---|
| 看研究結果 | [docs/README.md](docs/README.md) |
| 看做了哪些決定、為什麼 | [docs/decisions/README.md](docs/decisions/README.md) |
| 在自己的專案使用 | [kit/README.md](kit/README.md) |

## 做法摘要

1. 專案規則與知識地圖寫在根目錄的 `AGENTS.md`。四個工具都讀它。
2. 專案知識寫在 `docs/`，跟程式碼一起 review。
3. 換 agent 前，用 `handoff` skill 在 repo 根目錄寫 `HANDOFF.md`。下一個 agent 用 `resume` skill 接手。
4. skills 放在 `.agents/skills/`。Claude Code 經由 `.claude/skills` 這個 junction 看到它們。
5. 個人規則寫一份，用 `xa sync` 寫到四個工具各自的位置。

`xa` 是這個 repo 裡的小工具。它建立上面的結構、檢查漂移、同步個人規則與 skills。
