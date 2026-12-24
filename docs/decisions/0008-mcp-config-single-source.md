# 0008 MCP 設定：專案層以 .mcp.json 為來源

- 狀態：已實測
- 日期：2026-12-19
- 修訂：2026-12-19。依程式碼審查，加入機密與 `agy` 檔的歸屬規則。
- 修訂：2026-12-24。沒有 `.mcp.json` 時，xa 可以從 Codex 或 `agy` 的檔建立它。不一致時用 `--from` 選以誰為準（`0012`）。
- 對應：`../README.md`「範圍較小的問題」第 1 點

## 決定

1. 專案層的 MCP server 只寫在 `.mcp.json`。
2. `xa mcp` 由它產生兩個檔：
   - `.codex/config.toml` 內的一個標記區塊。區塊外不動。
   - `.agents/mcp_config.json`（`agy` 用）。
3. Claude Code 與 Copilot CLI 直接讀 `.mcp.json`。
4. 產生的檔案預設進 git。clone 之後不必先執行 xa。
   - 例外：`.mcp.json` 被 git 忽略，而且有直接寫入的 `env` 或 `headers` 值（例如 token）時，兩個輸出檔也必須被忽略。否則 xa 拒絕執行，避免把機密複製到會提交的檔。
   - xa 印出 diff 時，`env` 與 `headers` 的值一律遮成 `***`。
5. `.agents/mcp_config.json` 不能放標記，xa 以 server 名稱判斷條目歸屬。
   - 和 `.mcp.json` 同名的條目，依 `.mcp.json` 重新產生。
   - 其他條目讓 xa 拒絕執行。加 `--prune` 才刪除它們（有備份）。
6. 使用者層的 MCP 設定不由 xa 管理。
   - Claude Code、Codex、Copilot CLI：用各自的 `mcp add` 指令。
   - `agy`：編輯 `~/.gemini/config/mcp_config.json`。

## 原因

| 事實 | 來源 |
|---|---|
| MCP 的 client 設定檔沒有標準。提案 SEP-2633 沒有合併 | README「MCP 設定」 |
| 只有 Claude Code 與 Copilot CLI 共用 `.mcp.json` | README「共用程度總表」 |
| Codex 讀 `.codex/config.toml`，`agy` 讀 `.agents/mcp_config.json` | README「MCP 設定」 |
| Claude Code 的使用者層 MCP 設定在 `~/.claude.json`。local 層也在同一個檔，依專案路徑存在 `projects` 底下 | `01` §6 |

- `~/.claude.json` 混合多種設定。由外部工具改寫它，容易誤改其他設定。所以使用者層交給各工具自己的指令。

## 代價與風險

- Codex 只在專案被 trusted 時讀 `.codex/config.toml`。
- SSE server 無法同步到 Codex 與 `agy`。xa 會略過並警告。
- 環境變數的展開規則各工具不同。值含 `${` 時，xa 會警告。
- `codex exec` 預設拒絕沒有核准的 MCP 工具呼叫。只信任專案還不夠，要再設 `mcp_servers.<server>.tools.<tool>.approval_mode = "approve"`（`18` §7）。
- `agy` 的 headless 模式要在允許清單加 `mcp(<server>/<tool>)`。`agy mcp list` 不列出 `.agents/mcp_config.json` 的 server，只能經由模型確認（`18` §7）。
- Copilot CLI 也只在資料夾被信任時讀 `.mcp.json`。某些 GitHub 帳號的組織 policy 會停用第三方 MCP server（`16` §1.3）。

## 驗證

- `xa mcp` 的單元測試。產生的 TOML 用 `tomllib` 解析確認。
- `16` C6（已實測，離線模式）：Copilot CLI 讀 `.mcp.json` 的 stdio server 並能呼叫。`type` 與 `tools` 可以省略。
- `18` §7（已實測）：Claude Code、Codex、`agy` 分別經由 `.mcp.json`、xa 產生的 `.codex/config.toml`、`.agents/mcp_config.json`，呼叫到同一個 stdio server。server 的紀錄有三個工具各自的 `initialize` 與 `tools/call`。
- 對照組：拿掉產生的檔之後，Codex 與 `agy` 就找不到這個 server。
- `18` §7.6（已實測）：Codex 接受區塊外的核准表，也接受 `[projects.'<路徑>']` 表格形式的信任設定。`xa mcp` 依此修改提醒（`b2f96e6`）。
- 2026-12-19 的第四輪修正：`xa mcp` 每次執行都列出區塊外的每個核准，信任提醒也說明信任專案後 Codex 會套用它們。原因：來路不明的 repo 可以預先放好核准表，等 `xa mcp` 補上 server 定義後生效（第四輪安全複查）。
