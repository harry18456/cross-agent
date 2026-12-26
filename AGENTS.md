# cross-agent

研究與工具：讓工程師在 Claude Code、Codex CLI、Antigravity CLI（`agy`）、GitHub Copilot CLI 之間切換時，共用知識與 context。研究與決策是繁體中文的 Markdown。工具 `xa` 是 Python 3.11 以上的 CLI，只用標準函式庫。

## Where things are

| Looking for | Go to |
|---|---|
| 研究結果、相容性矩陣、文件索引 | `docs/README.md` |
| 各主題的研究與實測紀錄 | `docs/research/` |
| 決策與原因 | `docs/decisions/` |
| `xa` 的原始碼與測試 | `kit/src/xa/`、`kit/tests/unit/`、`kit/tests/e2e/` |
| `xa init` 複製到專案的模板 | `kit/src/xa/templates/project/` |
| 上一個 agent 留下的未完成工作 | 根目錄的 `HANDOFF.md`（只在交接期間存在） |
| Agent skills | `.agents/skills/` |

## Build and test

- Setup：`cd kit && uv sync`
- Test：`cd kit && uv run pytest -q`
- Type check：`cd kit && uv run mypy src`
- Type check（Linux 與 macOS 的設定）：`cd kit && uv run mypy src --platform linux`、`cd kit && uv run mypy src --platform darwin`
- Lint：`cd kit && uv run ruff check src tests`
- 端到端測試會呼叫真的 CLI 與模型，有費用。只在需要時執行：`cd kit && XA_E2E=1 uv run pytest tests/e2e -q`

## Rules

1. **既有程式碼優先。** 本檔或 `docs/` 和程式碼不一致時，照程式碼做，並告訴使用者哪裡不一致。
2. **知識寫在 `docs/`。** 長期有效的知識寫進 `docs/`，例如運作方式、決策與原因。你或使用者一做出決定就寫下來，再寫依賴它的程式，因為 session 可能突然中斷。改變行為時，在同一個變更中更新描述它的文件。
3. **先檢查交接檔。** 開始工作前，直接用路徑開啟根目錄的 `HANDOFF.md`。它被 git 忽略，搜尋可能找不到。frontmatter 是 `status: open` 時，用 `resume` skill（`.agents/skills/resume/SKILL.md`）從 Next steps 接續。
4. **停下時要交接。** 工作沒做完就停下，或使用者要換 agent 時，用 `handoff` skill（`.agents/skills/handoff/SKILL.md`）在根目錄寫 `HANDOFF.md`。工作完成後，用同一個 skill 設成 `status: done`。
5. **語言。** 文件與對使用者的說明用繁體中文。例外：根目錄的 `README.md` 是英文，`README.zh-TW.md` 是它的繁體中文版，兩份要一起改。commit 訊息用英文，格式是 `<type>: <description>`。
6. **隱私。** 不要把使用者名稱、email、家目錄的完整路徑寫進 repo。路徑寫成 `~` 或 `%LOCALAPPDATA%`。
7. **不改全域設定。** 不要修改 `~/.claude`、`~/.codex`、`~/.gemini`、`~/.agents`、`~/.copilot`。手動試 `xa` 時一律加 `--home <暫存目錄>`。
8. **研究檔要能查證。** 每個事實附上來源。本機執行過的寫「實測」，只有文件依據的不寫。
9. **Python 套件用 uv 管理。** 不要用 pip 安裝。
