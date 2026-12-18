# 13 — 知識庫 SaaS 與現成的 context 產品

- 日期：2026-12-14。stars、版本、價格都是 2026-12-14 的觀察值。標「12-17 補查」的事實在 2026-12-17 取得。
- 範圍：把知識庫 SaaS、企業搜尋、商業 context 產品，當成 Claude Code、Codex CLI、`agy`、Copilot CLI 共用的 context 來源。也涵蓋「設定一次、多個 agent 使用」的 MCP gateway 與 registry。
- 不在範圍：開源記憶 server 與 repo 知識庫（`07`）；同步工具（`06`）；LLM 維護的 wiki 與 Markdown vault（`10`）；code graph 與 codebase 索引（`11`）；多 agent 終端機與 AI 廠商平台內建的 context 功能（`14`）；未知做法的廣度掃描（`15`）。
- 方法：只用一手來源（官方文件、官方 repo、價格頁、安全頁、changelog、論文）。本研究沒有註冊、登入或安裝任何產品，也沒有本機實測。
- 標記的意思：
  - 「第三方／未驗證」：事實只來自第三方文章、論壇貼文或搜尋摘要。
  - 「12-17 補查」：2026-12-17 直接抓取官方頁面取得。
  - 「文件沒有記載」：廠商與工具的官方文件都沒有寫。
  - 「推論」：本檔根據來源推出的結論，不是來源原話。
- 本檔只整理事實與取捨，不提出建議。

## 0. 重點

1. **主要的協作 SaaS 都有一手的遠端 MCP server。** Notion、Atlassian、Linear、Slack、Google Workspace、GitHub 都是 hosted，都用 OAuth 登入。Notion 的本機版已停止維護（§2、§3）。
2. **四個工具都有設定文件的產品，只有 GitHub MCP server 與 ToolHive。** Notion 接近：Copilot CLI 的寫法在 GitHub 文件，`agy` 只寫「Antigravity」。其他產品多半只寫 Claude Code 與 Codex（§6.2）。
3. **agent 的權限等於連線帳號的權限。** Notion 原話是「MCP tools act with your full Notion permissions」。Linear 與 GitHub 有唯讀端點，Notion 沒有（§7.3）。
4. **經由 ticket、issue、頁面的 prompt injection 已有多起公開案例。** 對象包含 GitHub、Linear、Atlassian JSM、Supabase、Notion 3.0。GitHub 的防護自稱「not an authorization boundary」（§7.5）。
5. **tool 定義本身就吃 context。** Anthropic 量到 5 個 server、58 個 tool 約 55K tokens，Jira 一個約 17K。四個工具都有延遲載入或篩選工具的設定，機制各不相同（§6.1、§7.1）。
6. **商業 context 產品多半只明列 Claude Code 與 Codex。** Pieces、Supermemory、Unblocked、Zep 都沒有 `agy` 與 Copilot CLI 的設定文件（§4）。
7. **這個領域變動很快。** Smithery 在 2026-10-31 停止服務。MetaMCP、Klavis、ByteRover CLI 已封存。Continue 被 Cursor 收購。NotebookLM 改名 Gemini Notebook。Swimm 轉為服務業（§4、§5）。
8. **沒有找到獨立研究證明這些產品改善 coding agent 的結果或成本。** 現有數字都是廠商自量，例如 Augment 的「+80%」與 Unblocked 的「tokens −42%」（§8）。

## 1. 分類

| 代號 | 類別 | 定義 | 代表 |
|---|---|---|---|
| K1 | 協作 SaaS 的一手 MCP | 團隊平常寫的頁面、ticket、訊息，經由廠商自己的 MCP server 給 agent 讀寫 | Notion、Atlassian、Linear、Slack、Google Workspace、GitHub、Asana、Box |
| K2 | 文件平台的 MCP 端點 | 文件站自動附一個 MCP 端點，讓 agent 搜尋該站文件 | Mintlify、GitBook、ReadMe、Fern |
| K3 | 企業搜尋 | 索引公司內多個系統，用一個 MCP 回答 | Glean、Dropbox Dash、Guru、Microsoft Work IQ |
| K4 | 商業 context／記憶產品 | 自動擷取或索引，再以 MCP、plugin 或 hooks 提供給多個 agent | Pieces、Supermemory、Unblocked、Zep、Letta、ByteRover、Augment |
| K5 | MCP gateway | 把多個 MCP server 聚合成一個端點，集中處理認證、密鑰、工具篩選 | Docker MCP Toolkit、ToolHive、Obot、ContextForge、agentgateway |
| K6 | 規則與 skills 的 registry | 集中發布 skills 或規則，再安裝到多個 agent | skills.sh、Tessl、Packmind、官方 MCP Registry |

- README「做法分類」的 D 類只含開源記憶 server。K4 是 D 類的商業版。K5、K6 是 B 類（單一來源）在 MCP 與 skills 上的版本。
- K1 到 K3 是另一條路線：知識不在 repo，也不在 agent 的記憶，而在團隊的 SaaS 裡。

## 2. Notion（深入）

### 2.1 Server 與傳輸

- hosted 遠端 server 是 `https://mcp.notion.com/mcp`，用 Streamable HTTP（MCP 的 HTTP 傳輸）。舊的 SSE 端點 `https://mcp.notion.com/sse` 在 2027-02-23 停用（[get-started](https://developers.notion.com/guides/mcp/get-started-with-mcp)）。
- 只支援 stdio 的 client 要用 `npx -y mcp-remote https://mcp.notion.com/mcp` 轉接（同上）。`mcp-remote` 曾有 CVE-2025-6514，見 §7.6。
- 本機版 `makenotion/notion-mcp-server` 的 README 寫「no longer actively maintained or supported. Please use Remote Notion MCP instead」。它有 4.7k★，用 integration token `NOTION_TOKEN`（[repo](https://github.com/makenotion/notion-mcp-server)）。
- npm 最新是 2.6.2，套件沒有標 deprecated（[npm](https://registry.npmjs.org/@notionhq/notion-mcp-server/latest)）。

### 2.2 認證

- 預設是瀏覽器內的 OAuth。訪客（guest）不能連線，只有 workspace 成員可以（[get-started](https://developers.notion.com/guides/mcp/get-started-with-mcp)）。
- headless（不開瀏覽器）用「MCP token」。只有 Business 與 Enterprise 有，只有 workspace owner 能建立。client 把它當 bearer token 送出。文件沒有寫 scope 與期限（同上）。
- Enterprise 加 SAML SSO 可用 enterprise-managed authorization。IdP 簽發的 ID-JAG 換 token，沒有瀏覽器步驟。token 預設 8 小時，沒有 refresh token（[EMA](https://developers.notion.com/guides/mcp/enterprise-managed-authorization.md)）。

### 2.3 工具

| 類別 | 工具 | 備註 |
|---|---|---|
| 搜尋與讀取 | `notion-search`、`notion-fetch`、`notion-list-pages`、`notion-list-page-backlinks`、`notion-get-users`、`notion-get-teams` | `notion-search` 只搜 Notion，最多 50 筆 |
| 外部來源搜尋 | `notion-connector-search` | Slack、Google Drive、GitHub、Jira、郵件、行事曆。要 Business 或 Enterprise 加 Notion AI |
| 資料庫查詢 | `notion-query-data-sources` | 唯讀 SQL。rows 模式最多 100 列 |
| 頁面寫入 | `notion-create-pages`、`notion-update-page`、`notion-move-pages`、`notion-duplicate-page`、`notion-delete-pages` | `update-page` 用 `old_str`／`new_str` 取代。刪頁一次最多 20 頁，要 `user_confirmed: true` |
| 資料庫寫入 | `notion-create-database`、`notion-update-data-source`、`notion-create-view`、`notion-delete-databases` | 刪資料庫標為 destructive |
| 留言、建議編輯、版本 | `notion-create-comment`、`notion-create-suggested-edit`、`notion-restore-version` 等 | 留言與建議編輯要 Business 或 Enterprise |
| 檔案 | `notion-create-file-upload`、`notion-create-attachment` | 上傳最多 20 MiB |
| skills、記憶、agent | `notion-download-skill`、`notion-upload-skill`、`notion-memory-search`、`notion-spawn-session` 等 | agent session 要 Notion AI 與 Custom Agents |

來源：[search](https://developers.notion.com/guides/mcp/tools-search-reference.md)、[pages](https://developers.notion.com/guides/mcp/tools-pages-reference.md)、[databases](https://developers.notion.com/guides/mcp/tools-databases-reference.md)、[comments](https://developers.notion.com/guides/mcp/tools-comments-reference.md)、[skills-agents](https://developers.notion.com/guides/mcp/tools-skills-agents-reference.md)、[get-started](https://developers.notion.com/guides/mcp/get-started-with-mcp)。

- 唯讀：沒有唯讀端點。管理員可以限制 workspace 連線的工具，`notion-get-tool-access` 回報可用工具（[tools-faqs](https://developers.notion.com/guides/mcp/tools-faqs.md)）。
- Enterprise 管理員可以只允許核准的 MCP client，最多 200 個自訂 client（[help](https://www.notion.com/help/notion-mcp)）。
- 在 OpenAI 的 client 內，`notion-search` 與 `notion-fetch` 顯示為 `search` 與 `fetch`（[tools-faqs](https://developers.notion.com/guides/mcp/tools-faqs.md)）。

### 2.4 Rate limit、搜尋範圍、方案

- MCP 共用 Notion API 的 rate limit（速率上限），每次 tool 呼叫都算。要等 2 秒以內時自動重試一次。更久時回 `rate_limited` 與 `retry_after_seconds`（[rate-limits](https://developers.notion.com/guides/mcp/rate-limits.md)）。
- API 上限：Business 與 Enterprise 每分鐘 600 次，其他方案每分鐘 180 次。data source 查詢每個連線約每秒 3 次。workspace 另有上限，沒有公布數字（[request-limits](https://developers.notion.com/reference/request-limits)）。
- 單次 payload 上限是 1,000 個 block 或 500 KB（同上）。
- `notion-fetch` 可以打開 Slack、Google Drive、GitHub、Jira、Teams、Linear 等的項目。Confluence 與 Outlook 不行。這些項目要使用者自己的連線（[search](https://developers.notion.com/guides/mcp/tools-search-reference.md)）。
- 方案差異：所有方案有基本連線與 `notion-search`。Business 與 Enterprise 加上 MCP token、較高 rate limit、外部來源搜尋。Enterprise 另有 MCP 管理控制（[get-started](https://developers.notion.com/guides/mcp/get-started-with-mcp)、[help](https://www.notion.com/help/notion-mcp)）。
- 價格頁：Free $0、Plus $10、Business $20、Enterprise 洽詢，每人每月。頁面另寫年繳最多省 20%，計費基準不明（[pricing](https://www.notion.com/pricing)）。

### 2.5 回傳格式與大小

- 搜尋與讀取回傳 Markdown。大頁面標 `truncated`，附最多 50 個 `unknown_block_ids` 供另外讀取（[search](https://developers.notion.com/guides/mcp/tools-search-reference.md)）。
- 超過約 20,000 筆紀錄（多半是 block）的頁面無法完整載入（[pages](https://developers.notion.com/guides/mcp/tools-pages-reference.md)）。
- REST API 有 `GET /v1/pages/:page_id/markdown`。`markdown_version=v2` 是 Notion 風格的 Markdown，2026-12-01 起成為預設（[markdown](https://developers.notion.com/guides/data-apis/working-with-markdown-content.md)）。

### 2.6 為 agent 推出的功能（2026）

- 2026-09-15，Notion 3.7：skill 可以下載成 `SKILL.md`，放進 Claude Code、Codex、Cursor、Gemini、Grok。Agent SDK 進入 public beta（[3.7](https://www.notion.com/releases/2026-09-15)）。
- 2026-10-13，Notion 3.8「Context for your agents」：任何 MCP agent 可以讀寫 workspace。管理員可以只允許經驗證的工具。新增 Skills API（[3.8](https://www.notion.com/releases/2026-10-13)）。
- 2026-10-19 發布「Agents, rebuilt」（[release](https://www.notion.com/releases/2026-10-19)）。MCP 的 memories 跨 client 保存（[docs](https://developers.notion.com/docs/mcp)）。

### 2.7 四個工具的設定

| 工具 | 設定 | 來源 |
|---|---|---|
| Claude Code | `claude mcp add --transport http notion https://mcp.notion.com/mcp`，再用 `/mcp` 登入。Claude Code 自己的文件也用這行當範例 | [get-started](https://developers.notion.com/guides/mcp/get-started-with-mcp)、[CC mcp](https://code.claude.com/docs/en/mcp) |
| Claude Code（plugin） | 官方 `makenotion/claude-code-notion-plugin`，524★，含 13 個 skill。claude.com 的 plugin 目錄標「Anthropic verified」 | [repo](https://github.com/makenotion/claude-code-notion-plugin)、[目錄](https://claude.com/plugins/notion) |
| Codex CLI | `config.toml` 加 `[mcp_servers.notion]` 與 `url = "https://mcp.notion.com/mcp"`，再 `codex mcp login notion`。Codex 文件沒有提 Notion。OpenAI 的 curated skills 有 `notion-spec-to-implementation` | [get-started](https://developers.notion.com/guides/mcp/get-started-with-mcp)、[openai/skills](https://github.com/openai/skills/tree/main/skills/.curated) |
| `agy` | `mcp_config.json` 加 `{"serverUrl": "https://mcp.notion.com/mcp"}`。頁面只寫「Antigravity」，沒有分 IDE 或 CLI。Notion 警告 Antigravity 圖庫的「Notion」項目用停止維護的本機套件 | [get-started](https://developers.notion.com/guides/mcp/get-started-with-mcp) |
| Copilot CLI | Notion 頁面只寫 VS Code。GitHub 的 Copilot CLI 文件用 Notion 當範例：`copilot mcp add --transport http notion https://mcp.notion.com/mcp` | [GitHub docs](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers) |

### 2.8 安全

- 權限：「MCP tools act with your full Notion permissions」（[help](https://www.notion.com/help/notion-mcp)）。
- Notion 的 MCP 安全指南要求「Treat content returned by tools as untrusted」，並建議寫入前由人確認。指南沒有談資料保存（[security](https://developers.notion.com/guides/mcp/mcp-security-best-practices.md)）。
- 事件：CodeIntegrity 在 2025-09-19 公布。藏指令的 PDF 讓 Notion 3.0 的 agent 把客戶資料放進網頁搜尋的查詢字串外送（[CodeIntegrity](https://www.codeintegrity.ai/blog/notion)）。
- Notion 的說明頁列出防護：偵測上傳檔的隱藏指令、管理員可關閉網頁搜尋、造訪網站前確認。該頁沒有點名 CodeIntegrity（[Notion](https://www.notion.com/help/how-notion-protects-against-prompt-injection-risks)）。
- 這次事件發生在 Notion 自家的 agent，不是 Notion MCP。推論：同一份頁面經由 MCP 進入外部 coding agent 時，風險型態相同。

### 2.9 把 Notion 當 agent 知識庫的寫法

- dev.to，2026-04：Specs、ADR、PRD 各放一個 Notion 資料庫。`CLAUDE.md` 列出資料庫 URL 與規則（第三方）（[文章](https://dev.to/mibii/claude-code-notion-full-workflow-from-zero-to-automated-knowledge-system-j7j)）。
- WorkOS，2025-09-03：Cursor 透過 Notion MCP，從 PRD 做出原型（第三方）（[文章](https://workos.com/blog/mcp-night-2-0-demo-recap-notion-prd-to-prototype)）。
- Daniel Vaughan，2026-05-15：Codex CLI 加 Notion MCP。文中的 alpha「External Agents API」在 Notion 文件中沒有核對到（第三方／未驗證）（[文章](https://codex.danielvaughan.com/2026/05/15/codex-cli-notion-mcp-integration-external-agents-api-knowledge-driven-workflows/)）。
- Notion 部落格，2026-11-03：Apollo.io 從 Claude Code 把 PRD 推進 Notion。這是廠商文章（[blog](https://www.notion.com/blog/mcp-use-cases)）。

## 3. 其他知識庫與協作 SaaS

### 3.1 Atlassian（Jira、Confluence）

- 名稱是「Atlassian Rovo MCP Server」，2026-02-04 宣布 GA（[GA](https://www.atlassian.com/blog/rovo/atlassian-rovo-mcp-ga)、[repo](https://github.com/atlassian/atlassian-mcp-server)）。
- 建議端點是 `https://mcp.atlassian.com/v2/mcp`。v1 連線在 2027-03-01 自動改用 v2 工具（[getting-started](https://support.atlassian.com/atlassian-rovo-mcp-server/docs/getting-started-with-the-atlassian-remote-mcp-server/)）。舊的 `/v1/sse` 在 2026-06-30 後不再支援（[repo](https://github.com/atlassian/atlassian-mcp-server)）。
- 認證預設 OAuth 2.1。管理員開啟後可用 API token。JSM 只能用 API token，Compass 只能用 OAuth（同上）。
- 涵蓋 Jira、JSM、Confluence、Bitbucket Cloud、Compass、Loom 等（[set-up-clients](https://support.atlassian.com/atlassian-ai-gateway/docs/set-up-clients/)）。
- 工具有讀有寫，例如 `searchJiraIssuesUsingJql`、`createJiraIssue`、`updateConfluenceContent`。刪除類工具預設關閉。「enriched」工具每次扣 1–10 個 Rovo credit（[supported-tools](https://support.atlassian.com/atlassian-ai-gateway/docs/supported-tools/)）。
- 官方文件沒有公布 rate limit。社群貼文說 Free 每小時 500 次，Enterprise 最多 10,000 次（第三方／未驗證）（[community](https://community.atlassian.com/forums/discussion/3264359/clarification-on-atlassian-rovo-mcp-server-rate-limits-10-000-calls-on-enterprise-plan)）。
- 管理員控制：client 網域允許清單（只對 OAuth）、API token 開關、IP 允許清單（[settings](https://support.atlassian.com/security-and-access-policies/docs/control-atlassian-mcp-server-settings/)）。
- 設定文件有 Claude Code 與 Codex 的指令。Copilot CLI 列為支援，沒有指令。`agy` 沒有出現（[repo](https://github.com/atlassian/atlassian-mcp-server)）。
- Atlassian 也有自己的終端機 coding agent：Rovo Dev CLI，2025-11-21 公告（[公告](https://www.atlassian.com/blog/announcements/rovo-dev-command-line-interface)）。

### 3.2 Linear

- 一手 hosted server，2025-05-01 推出（[changelog](https://linear.app/changelog/2025-05-01-mcp)）。
- `https://mcp.linear.app/mcp` 可讀寫。`https://mcp.linear.app/mcp/readonly` 只有讀取工具（[docs](https://linear.app/docs/mcp)）。
- 認證：OAuth 2.1 加 DCR（dynamic client registration，client 自動註冊）。也可以把 API key 當 bearer token，適合 headless（同上）。
- 文件沒有列工具名稱與 rate limit。設定文件有 Claude Code 與 Codex，沒有 Copilot CLI 與 `agy`（同上）。
- Linear 文件要 Codex 設 `experimental_use_rmcp_client = true`。現行 Codex 文件已沒有這個鍵（[Codex mcp](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)）。推論：Linear 這段可能過時。
- Linear 的 agent 平台：issue 可以 delegate 給 agent，人仍是 assignee。agent 不算付費座位（[agents](https://linear.app/developers/agents)）。

### 3.3 Slack

- 一手 server 是 `https://mcp.slack.com/mcp`。只支援 Streamable HTTP，沒有 DCR（[Slack MCP](https://docs.slack.dev/ai/mcp-server)）。
- 認證是 confidential OAuth（帶 client secret 的 OAuth），背後要有已註冊的 Slack app。管理員要核准 MCP client。rate limit 依工具分 Tier 2–4（同上）。
- 原文：「Only Marketplace apps and internal apps can use the Slack MCP server. Unlisted apps can't.」（同上）。
- Claude Code 用 `claude plugin install slack`，plugin 內建固定的 client ID（[connect-to-claude](https://docs.slack.dev/ai/slack-mcp-server/connect-to-claude.md)）。
- Slack 的 skills plugin 也能裝進 Codex 與 Antigravity。文件寫「the MCP server connection is available only in Claude Code and Cursor」（[skills plugin](https://docs.slack.dev/ai/slack-skills-plugin.md)）。
- 舊的參考實作 `server-slack` 在 2025-05-29 封存（[servers-archived](https://github.com/modelcontextprotocol/servers-archived/tree/main/src/slack)）。
- 2025-05-29 起，非 Marketplace 的 app 讀 `conversations.history` 每分鐘 1 次、每次 15 筆。目的是「prevent bulk data exfiltration」（[changelog](https://docs.slack.dev/changelog/2025/05/29/rate-limit-changes-for-non-marketplace-apps)）。
- API 條款（2025-10-10 生效）禁止用 API 資料訓練 LLM，也禁止大量匯出（[terms](https://slack.com/terms-of-service/api)）。

### 3.4 Google Workspace 與 Gemini Notebook（原 NotebookLM）

- Google 為每個產品各開一個遠端 MCP server。Drive 是 `drivemcp.googleapis.com`，Docs 是 `docsmcp.googleapis.com`。設定頁把 Drive、Docs、Gmail、Calendar 等標為 GA（[configure](https://developers.google.com/workspace/guides/configure-mcp-servers)）。
- 認證只有 OAuth 2.0。OAuth client 要勾選「Use this client for an AI-powered agent」。已儲存的授權使用者撤不掉，90 天後過期（同上）。
- Drive server 有 18 個工具，有讀有寫，例如 `search_files`、`read_file_content`、`share_file`（[Drive MCP](https://developers.google.com/workspace/drive/api/reference/mcp.md.txt)）。
- 設定文件只明寫 Antigravity：`~/.gemini/config/mcp_config.json`，在 `agy` 內用 `/mcp` 認證。Claude Code、Codex、Copilot CLI 沒有寫（[configure](https://developers.google.com/workspace/guides/configure-mcp-servers)）。
- NotebookLM 改名 Gemini Notebook，2026-07-16 起推出（[公告](https://workspaceupdates.googleblog.com/2026/07/notebooklm-now-gemini-notebook.html)）。它的 API 是「Early Access Public Preview」，只支援個人 Google 帳號（[API](https://developers.google.com/notebook)）。
- Gemini Notebook 的 MCP 端點 `https://notebook.googleapis.com/mcp` 有 8 個工具。沒有問答工具，只能管理筆記本與來源。設定文件只寫 Claude Code 與 Cursor（[MCP](https://developers.google.com/notebook/docs/mcp)）。

### 3.5 GitHub 當知識庫

- `github/github-mcp-server`：35.3k★，最新 v2.3.0。遠端是 `https://api.githubcopilot.com/mcp/`，預設 OAuth，也可用 PAT（[repo](https://github.com/github/github-mcp-server)、[releases](https://github.com/github/github-mcp-server/releases)）。
- 預設 toolset 是 `context`、`issues`、`pull_requests`、`repos`、`users`。`discussions` 要另外開。**沒有 wiki toolset**（[server-configuration](https://github.com/github/github-mcp-server/blob/main/docs/server-configuration.md)）。
- wiki 的 issue #694 在 2026-08-06 以「not planned」關閉，因為 API 沒有 wiki 端點（[#694](https://github.com/github/github-mcp-server/issues/694)）。wiki 只能 `git clone <repo>.wiki.git`（[GitHub docs](https://docs.github.com/en/communities/documenting-your-project-with-wikis/adding-or-editing-wiki-pages)）。
- 唯讀：遠端用 `X-MCP-Readonly` header 或 `/readonly` 路徑，本機用 `--read-only`（[remote-server](https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md)）。
- 四個工具都有安裝指南。Copilot CLI 內建這個 server，預設只開唯讀工具（[Copilot CLI 指南](https://github.com/github/github-mcp-server/blob/main/docs/installation-guides/install-copilot-cli.md)）。
- Copilot Spaces 可經遠端 server 的 `copilot_spaces` toolset 讀取。GitHub 文件說只在 IDE 的 agent mode 可用，沒有提 Copilot CLI（[Spaces](https://docs.github.com/en/copilot/how-tos/provide-context/use-copilot-spaces/use-copilot-spaces)）。

### 3.6 文件平台替文件站發布的 MCP

| 平台 | 端點 | 工具 | 私有文件 | 方案 | 明寫的工具 |
|---|---|---|---|---|---|
| Mintlify | `<site>/mcp`；私有用 `<site>/authed/mcp` | Search、Query docs filesystem、Submit feedback | OAuth 或 client credentials | 所有方案；Pro 年繳每月 $450 | Claude Code、Codex |
| GitBook | `<site>/~gitbook/mcp` | `askQuestion`、搜尋、讀頁 | OAuth（DCR） | 所有方案 | Claude Code、Codex |
| ReadMe | `https://<project>.readme.io/mcp` | `search-endpoints`、`execute-request`、`search` 等 | `x-readme-auth` header | 所有方案；文件搜尋要 AI Booster Pack | Claude Code、Gemini CLI |
| Fern | `<site>/_mcp/server` | 開啟 Ask Fern 時只有一個問答工具 | OAuth 或 `FERN_TOKEN` | 每則訊息 2 個 AI credit | Claude Code |

來源：[Mintlify](https://www.mintlify.com/docs/ai/model-context-protocol)、[Mintlify 價格](https://www.mintlify.com/pricing)、[GitBook](https://gitbook.com/docs/ai-and-search/mcp-servers-for-published-docs)、[ReadMe](https://docs.readme.com/main/docs/your-projects-mcp-server)、[Fern](https://buildwithfern.com/learn/docs/ai-features/mcp-server)。

- Mintlify 每 IP 每小時 5,000 次，超過回 HTTP 429。GitBook 寫「no call limit in practice」（同上）。
- Mintlify 與 GitBook 另有編輯用的 MCP server，不是文件站的讀取端點（[Mintlify MCP](https://www.mintlify.com/docs/ai/mintlify-mcp)、[GitBook MCP](https://gitbook.com/docs/docs-as-code/gitbook-mcp)）。
- 這類端點和 `07` Part C 的 Context7、`llms.txt` 屬於同一類。內容由文件擁有者控制。

### 3.7 企業搜尋與其他工作區產品

| 產品 | 端點 | 認證 | 工具 | 明寫的工具 | 計價 |
|---|---|---|---|---|---|
| Glean | 租戶專屬 URL，從 MCP Configurator 複製 | OAuth 2.1；備援 API token | Search、Chat、Read Document、Code Search 等 | Claude Code、Codex、Gemini CLI、Antigravity CLI；沒有 Copilot CLI | 依用量，FlexCredit；價格頁沒有數字 |
| Dropbox Dash | `https://mcp.dropbox.com/dash` | OAuth（DCR） | 12 個，含 `dash_search` | Claude Code、Codex | 所有 Dash 使用者 |
| Guru | `https://mcp.api.getguru.com/mcp` | OAuth 或 Basic | 搜尋、回答、建立或更新卡片 | Claude Code | 報價 |
| Microsoft Work IQ | `https://workiq.svc.cloud.microsoft/mcp`；本機 `npx -y @microsoft/workiq mcp` | Entra ID 委派；租戶管理員同意 | `fetch`、`ask`、`retrieve` 等 | Copilot CLI（plugin）；其他只有通用設定 | Copilot Credits |
| Asana | `https://mcp.asana.com/v2/mcp` | OAuth，要預先註冊 app；不再支援 DCR | 文件沒有列 | 論壇回報 Codex 要經 `mcp-remote`（第三方） | 文件沒有寫 |

來源：[Glean hosts](https://developers.glean.com/guides/mcp/supported-hosts)、[Glean about](https://docs.glean.com/administration/platform/mcp/about)、[Dropbox](https://help.dropbox.com/integrations/set-up-MCP-server)、[Guru](https://developer.getguru.com/docs/guru-mcp-server-overview)、[Guru 價格](https://www.getguru.com/pricing)、[Work IQ](https://learn.microsoft.com/en-us/microsoft-365-copilot/extensibility/work-iq/mcp/overview)、[work-iq repo](https://github.com/microsoft/work-iq)、[Asana 論壇](https://forum.asana.com/t/new-v2-mcp-server-now-generally-available/1122647)。

- Glean 警告工具定義「can change in any release」（[Glean about](https://docs.glean.com/administration/platform/mcp/about)）。
- Box 有遠端 server `https://mcp.box.com`，2025-08-19 宣布 GA（[Box](https://developer.box.com/guides/box-mcp/remote)、[公告](https://blog.box.com/secure-content-layer-ai-box-mcp-server-now-ga-claude-and-growing-partner-ecosystem)）。

## 4. 商業 context／記憶產品

`07` 已記錄這些產品的開源部分。本節只補商業與 hosted 面。Augment 與 Sourcegraph 的索引細節屬於 `11`。

| 產品 | 存什麼 | 擷取方式 | agent 怎麼讀 | 明寫的工具 | 計價 | 資料位置 |
|---|---|---|---|---|---|---|
| Pieces | 剪貼簿、畫面、音訊的工作流程 | OS 層自動擷取 | 本機 MCP，port 39300 | Claude Code、Codex | Pro 每人每月 $18.99 | 本機 |
| Supermemory | session 記憶 | hooks 自動擷取 | plugin；遠端 MCP | Claude Code、Codex | Free；Pro $19；Max $100；Scale $399（每月） | `api.supermemory.ai` |
| Unblocked | 程式碼與 Slack、Jira、Confluence 的索引 | 索引連接的來源 | 遠端或本機 MCP | Claude Code、Codex | 年繳每人每月 $29 | 廠商雲端 |
| Zep | 時序 context graph | 明確寫入，要管理員開啟 | 遠端 MCP | Claude Code、Codex 只當範例 | Free；Flex $125；Flex Plus $375（每月） | 廠商雲端；Enterprise 可 BYOC |
| Letta | MemFS，以 git 為底的記憶檔案系統 | 背景 subagent 回顧對話 | Claude Subconscious plugin 的 hooks | Claude Code（demo） | Pro 每月 $20 | `api.letta.com` 或自架 |
| ByteRover V4 | 個人與團隊 spaces | 文件沒有寫清楚 | skill | Claude Code、Codex CLI | 每次搜尋 $0.002 | 雲端 |
| Augment Context Engine | codebase 語意索引 | 索引 repo | 本機 CLI 或遠端 MCP | Claude Code、Cursor、Codex | 文件沒有記載 | 文件沒有記載 |
| Sourcegraph | 程式碼搜尋與導覽 | 索引 repo | 執行個體的 `/.api/mcp` | Claude Code、Codex、Copilot 等 | Enterprise 方案 | 自家執行個體 |

- **Pieces**：PiecesOS「continuously captures workflow context—code you copy, screens you view, audio you hear」。資料「stored locally」，雲端 LLM 功能只送該次的 context。標 SOC 2 Type II（[PiecesOS](https://docs.pieces.app/products/core-dependencies/pieces-os)）。
  - 可以排除 app、暫停、依時間刪除。保存期間文件沒有寫（[LTM](https://docs.pieces.app/products/core-dependencies/pieces-os/long-term-memory)）。
  - 端點是 `http://localhost:39300/model_context_protocol/2025-03-26/mcp`，port 可能變動（[MCP remote](https://docs.pieces.app/products/mcp/mcp-remote)）。Copilot 頁只寫 VS Code（[Copilot](https://docs.pieces.app/products/mcp/github-copilot)）。價格見 [pricing](https://pieces.app/pricing)。
- **Supermemory**：Codex plugin 用 SessionStart、UserPromptSubmit、PreToolUse、Stop 四個 hooks（[Codex](https://supermemory.ai/docs/integrations/codex.md)）。
  - 每個 repo 一個 container，以 git remote 為 key，多個 agent 共用。v5 起「the whole session is sent」（[Claude Code](https://supermemory.ai/docs/integrations/claude-code.md)）。
  - 每個方案都標 SOC 2、HIPAA、GDPR，資料區域沒有寫（[pricing](https://supermemory.ai/pricing)）。本機 binary 免費到 10,000 份文件，「Its server source is not in the public repository」（[local](https://supermemory.ai/docs/self-hosting/local-vs-enterprise.md)）。
- **Unblocked**：它「ingests and indexes」連接的來源，含原始碼。標 SOC 2 Type II，資料不用於訓練。文件沒有寫 LLM 供應商與區域（[security](https://docs.getunblocked.com/security-and-data-handling.md)）。
  - 遠端 MCP 是 `https://getunblocked.com/api/mcpsse`，可用 OAuth 或 token（[install](https://docs.getunblocked.com/unblocked-mcp/install-other.md)）。「Auto Context」對 Claude Code 與 Codex 不經 tool call 就送 context（[overview](https://docs.getunblocked.com/unblocked-mcp/mcp-overview.md)）。Enterprise 可 on-prem（[pricing](https://getunblocked.com/pricing)）。
- **Zep**：自稱「the enterprise context layer for reliable agents」（[Zep](https://www.getzep.com/)）。MCP 是 `https://api.getzep.com/mcp`，經組織 IdP 做 OAuth 2.1（[MCP](https://help.getzep.com/memory-mcp-server)）。沒有自動擷取 hook（[blog](https://www.getzep.com/blog/unified-agent-memory-in-any-mcp-client/)）。
  - 說法矛盾：plugin repo 寫「Not positioned for Claude Code, Codex, or other coding-agent CLIs」，首頁卻在「Coding agents」下列出它們（[plugin](https://github.com/getzep/zep-context-plugin)）。SOC 2 Type II 在 Flex 方案標為不提供（[pricing](https://www.getzep.com/pricing)）。
- **Letta**：Letta Code 的記憶是「MemFS, a git-backed memory filesystem」（[memory](https://docs.letta.com/letta-code/memory)）。0.33.1 新增「Claude Code and Codex subagent workers」（[changelog](https://docs.letta.com/letta-code/changelog)）。價格見 [pricing](https://docs.letta.com/letta-code/pricing)。
  - Claude Subconscious plugin 用 hooks 把 Claude Code transcript 送到 `https://api.letta.com`。README 標「demo app… not intended to be used in production」（[repo](https://github.com/letta-ai/claude-subconscious)）。
- **ByteRover**：`byterover-cli` 在 2026-09-27 封存（[repo](https://github.com/campfirein/byterover-cli)）。`byterover.dev` 轉到 `byterover.ai`，賣「Open-book document search for your agents」（[byterover.ai](https://www.byterover.ai/)）。
  - V4 用 spaces 取代舊的 `.brv/context-tree/`（[migrate](https://docs.byterover.dev/v4/agents/migrate-v3-to-v4.md)）。agent 經由 `npx skills add campfirein/skills` 連線，文件沒有提 MCP（[V4](https://docs.byterover.dev/v4/agents/overview.md)）。舊 connector 清單有 Antigravity（[connectors](https://docs.byterover.dev/connectors/overview.md)）。
- **Augment**（12-17 補查）：2026-02-06 公布。本機是 Auggie CLI 當 MCP server，遠端是 `https://api.augmentcode.com/mcp`。內文點名 Claude Code、Cursor、Codex。圖片另列 GitHub Copilot、Gemini CLI、Antigravity（[blog](https://www.augmentcode.com/blog/context-engine-mcp-now-live)）。
- **Sourcegraph**（12-17 補查）：MCP 在自家執行個體的 `/.api/mcp`。「Supported on Enterprise plans.」repo 權限照樣套用。文件沒有 Gemini 與 Antigravity（[MCP](https://sourcegraph.com/docs/api/mcp)）。Amp 在 2025-12-02 宣布從 Sourcegraph 分拆（[Amp](https://ampcode.com/news/amp-inc)）。
- **轉型**：Swimm 首頁寫「It's a service.」，經 MCP 提供 grounding layer，沒有公開價格（[Swimm](https://swimm.io/)、[services](https://swimm.io/services/agentic-development-context-layer)）。Ref.tools 改稱「a multiplayer surface for the humans and agents you work with」（[Ref](https://ref.tools/)）。

## 5. 一處設定、多個 agent：gateway 與 registry

### 5.1 MCP gateway

MCP gateway（MCP 閘道）把多個 MCP server 聚合成一個端點，集中處理認證、密鑰與工具篩選。

| 產品 | 現況（2026-12-14） | 統一什麼 | client 怎麼接 | 明寫的目標工具 | 部署與計價 |
|---|---|---|---|---|---|
| Docker MCP Toolkit | Docker Desktop 4.62+，在 Beta features 開啟。`docker/mcp-gateway` MIT，1,671★，v0.44.3 | catalog、profile、OAuth、secret；每個 server 一個容器 | `docker mcp client connect <client>`；其他 client 用 stdio 執行 `docker mcp gateway run --profile <id>` | `claude-code`、`codex`、`gemini`。沒有 Copilot CLI 與 `agy` | 本機；文件沒有寫價格 |
| ToolHive（Stacklok） | Apache-2.0，2,385★，v0.79.1（2026-12-11） | vMCP gateway、Registry Server、secret、OAuth、工具篩選、稽核 | ToolHive 自動寫入 client 設定 | Claude Code、Codex、Gemini CLI、Antigravity（只限 Streamable HTTP）、Copilot CLI（不含 skills） | 本機或 Kubernetes；Enterprise 未公布價格 |
| Obot | MIT，1,277★ | 單一端點、MCP 與 skills registry | CLI 安裝核准的 server 與 skill | Claude Code（stable）、Codex（beta） | 只能自架 |
| IBM ContextForge | Apache-2.0，4,999★，v1.1.3 | 聯邦、虛擬 server、OAuth、PII 過濾 plugin | `/servers/<UUID>/mcp` | 沒有點名 | 自架；IBM 付費支援 |
| agentgateway | Apache-2.0，6,825★；屬 Linux Foundation 的 Agentic AI Foundation | 命名空間化的 catalog、依呼叫者篩選工具、CEL 授權 | 單一端點 | Claude Code、Codex、GitHub Copilot | 自架 |
| Cloudflare MCP Server Portals | — | 一個 `/mcp` 最多 120 個 server、工具篩選、存取政策、DLP | 遠端 URL | Claude Desktop、OpenCode、Windsurf | hosted |
| Arcade | 2026-08-05 收購 Smithery | 聯邦遠端 server | `https://api.arcade.dev/mcp/{slug}` | Claude、Claude Code、VS Code | Free 2,000 次；Team $25 加每次 $0.01 |
| Zapier MCP | — | 10,000+ app、90,000+ action | `https://mcp.zapier.com/api/v1/connect`，OAuth | Claude Code、Codex 等 | 每次成功呼叫 1 task；2026-11-23 至 2027-01-05 免費 |
| Composio | `rube.app` 在 2026-12-14 DNS 不解析 | Tool Router、伺服器端認證 | skill：`npx skills add ComposioHQ/composio --skill composio --agent <client>` | Claude Code、Codex、Gemini CLI、GitHub Copilot 等。沒有 Copilot CLI 與 Antigravity | Free 每月 10k 次 |
| Pipedream | Workday 2025-11-19 簽約收購，是否完成未確認 | 3,000+ app | — | 沒有點名 | 開發免費；正式環境付費 |

來源：[Docker connect](https://docs.docker.com/reference/cli/docker/mcp/client/connect/)、[Docker toolkit](https://docs.docker.com/ai/mcp-catalog-and-toolkit/toolkit/)、[Docker get-started](https://docs.docker.com/ai/mcp-catalog-and-toolkit/get-started/)、[mcp-gateway](https://github.com/docker/mcp-gateway)、[ToolHive clients](https://docs.stacklok.com/toolhive/reference/client-compatibility)、[ToolHive](https://docs.stacklok.com/toolhive/)、[Obot](https://github.com/obot-platform/obot)、[ContextForge](https://github.com/IBM/mcp-context-forge)、[agentgateway](https://agentgateway.dev/)、[Cloudflare](https://developers.cloudflare.com/cloudflare-one/access-controls/ai-controls/mcp-portals/)、[Arcade gateways](https://docs.arcade.dev/en/operate/governance/mcp-gateways)、[Arcade 價格](https://www.arcade.dev/pricing)、[Zapier](https://zapier.com/mcp)、[Zapier usage](https://docs.zapier.com/mcp/features/usage)、[Composio clients](https://docs.composio.dev/docs/agent-setup/clients.md)、[Composio 價格](https://composio.dev/pricing)、[Workday](https://newsroom.workday.com/2025-11-19-Workday-Signs-Definitive-Agreement-to-Acquire-Pipedream)、[Pipedream](https://pipedream.com/docs/connect/mcp)。

- **已停止或轉型**：
  - Smithery 在 2026-10-31 停止 server URL、API、CLI、SDK。smithery.ai 只剩目錄，由 Arcade 經營（[future](https://smithery.ai/future)、[Arcade](https://arcade.dev/blog/smithery-joins-arcade)）。
  - MetaMCP 的 repo 已封存（[repo](https://github.com/metatool-ai/metamcp)）。Klavis 的 repo 標「[DEPRECATED]」並封存，公司改賣 RL 環境與訓練資料（[repo](https://github.com/Klavis-AI/klavis)、[Klavis](https://www.klavis.ai/)）。
  - 其他 gateway 的文件只點名少數 client：Microsoft MCP Gateway 只寫 VS Code（[repo](https://github.com/microsoft/mcp-gateway)），Kong 只寫 Claude Desktop（[Kong](https://developer.konghq.com/mcp/)）。
- **文件寫明的安全取捨**：
  - Docker：`mcp/` 下的映像由 Docker 建置、簽章、附 SBOM。每個 server 限 1 CPU、2 GB，預設不能讀主機檔案（[toolkit](https://docs.docker.com/ai/mcp-catalog-and-toolkit/toolkit/)）。
  - Cloudflare：不對每個 server 強制 MFA。被封鎖的使用者仍可直接連 server 原本的 URL（[Cloudflare](https://developers.cloudflare.com/cloudflare-one/access-controls/ai-controls/mcp-portals/)）。
  - Arcade：Headers 模式的 key「project-wide… anyone holding it can run any tool in the project」（[Arcade](https://docs.arcade.dev/en/operate/governance/mcp-gateways)）。Pipedream：所有請求經過 Pipedream 的 server（[Pipedream](https://pipedream.com/docs/connect/mcp)）。
  - 推論：gateway 把多個服務的憑證集中在一處。§7.6 的 Smithery 事件是這種集中的實例。
- Claude Code 另有一條路：claude.ai 上加入的 connector 會出現在 Claude Code。這屬於 `14` 的範圍（第三方／未驗證：搜尋摘要）（[CC mcp](https://code.claude.com/docs/en/mcp)）。

### 5.2 規則與 skills 的 registry

- **skills.sh**：`06` §3.2 已記稽核。新事實：排行榜來自 `skills` CLI 的匿名安裝 telemetry。「Packs」把公開與私有 skill 綁成一個安裝指令（[docs](https://skills.sh/docs)）。
  - 網站寫「We cannot guarantee the quality or security of every skill.」列出的 agent 含 Claude Code、Codex、GitHub Copilot、Gemini、Antigravity（[docs](https://skills.sh/docs)、[skills.sh](https://skills.sh/)）。
- **Tessl**（12-17 補查）：registry 頁只發 skills。每個 skill 有 Quality 分數、Impact 分數、Snyk 掃描結果與版本。安裝例是 `npx tessl i github:planetscale/database-skills --skill mysql`（[registry](https://tessl.io/registry)）。
  - registry 頁沒有點名任何 agent。文件首頁有「Import a Claude Code plugin」、OpenCode 與 OpenClaw 的設定頁，以及「Remote MCP server」「MCP gateway」參考頁（[docs](https://docs.tessl.io/)）。
- **Packmind**（12-17 補查）：把團隊的工程標準集中一次，再產生各工具的指令檔。點名 Claude Code、GitHub Copilot、Cursor、`AGENTS.md`。沒有提 Codex、Antigravity、MCP（[repo](https://github.com/PackmindHub/packmind)）。
  - Apache-2.0，329★。可用雲端 app，或用 Docker Compose 自架。設定指令是 `packmind init`（同上）。
- **官方 MCP Registry**（12-17 補查）：`registry.modelcontextprotocol.io` 標「Official MCP Registry」與「Built in the open by MCP contributors」。頁面沒有寫狀態與審查政策（[registry](https://registry.modelcontextprotocol.io/)）。
  - ToolHive 的 Registry Server 與 Obot 實作同一套 Registry API（[ToolHive](https://docs.stacklok.com/toolhive/)、[Obot](https://github.com/obot-platform/obot)）。ToolHive 的 skill 預設用 Sigstore 簽章，並以 `toolhive.lock.yaml` 固定 digest（[skills](https://docs.stacklok.com/toolhive/guides-cli/skills-management)）。
- **Continue Hub**：`hub.continue.dev` 在 2026-12-14 DNS 不解析。continue.dev 寫「Continue was acquired by Cursor」。repo 標「no longer actively maintained and is read-only」（[continue.dev](https://www.continue.dev/)、[repo](https://github.com/continuedev/continue)）。
- **廠商自己的分發**：Notion 3.7 讓 skill 下載成 `SKILL.md`（§2.6）。GitHub MCP server v2.2.0 標「The one with Skills」（[releases](https://github.com/github/github-mcp-server/releases)）。Claude Code 支援 Skills over MCP（`01` §6.5）。

## 6. 四個工具的接法

### 6.1 遠端 MCP 與 OAuth

| 項目 | Claude Code | Codex CLI | `agy` | Copilot CLI |
|---|---|---|---|---|
| 新增遠端 server | `claude mcp add --transport http <name> <url>` | `codex mcp add <name> --url <url>` | `agy mcp add -t http <name> <url>`，或 `mcp_config.json` 的 `serverUrl` | `copilot mcp add --transport http <name> <url>`，或 `/mcp add` |
| OAuth | `/mcp` 或 `claude mcp login <name>` | `codex mcp login <name>`；`auth` 預設 `oauth`；支援 CIMD 與 DCR | `/mcp` → Authenticate；OAuth 2.0 + PKCE；順序是手動 client ID、CIMD、DCR | changelog：0.0.389 加入 DCR OAuth；CIMD 不支援（issue #1305）（第三方／未驗證：搜尋摘要） |
| 靜態 token | `--header "Authorization: Bearer …"` | `bearer_token_env_var` | `headers` | `headers` |
| 只開部分工具 | 本研究未重新核對 | `enabled_tools`、`disabled_tools` | `enabledTools`、`disabledTools` | `tools` 欄位 |
| 延遲載入 tool 定義 | Tool Search；定義超過 context 10% 時延遲（第三方／未驗證：搜尋摘要） | `omit_tools_from` 把工具放到 tool search | 預設全部延遲載入；`tools.<name>.eager` 預先載入 | 文件沒有記載 |
| 單次輸出上限 | `MAX_MCP_OUTPUT_TOKENS` 預設 25,000（第三方／未驗證：搜尋摘要） | `tools.<tool>.output_token_limit` | 文件沒有記載 | 文件沒有記載 |
| timeout | HTTP 每次回應預設 60 秒 | `tool_timeout_sec` 預設 60 | 每次呼叫 180 秒；`timeoutSeconds` 可改 | `--timeout`（毫秒） |
| 組織管制 | `managed-mcp.json`、`allowedMcpServers`／`deniedMcpServers` | 本研究未查 | 文件沒有記載 | enterprise `managed-settings.json` 的允許清單 |

來源：[CC mcp](https://code.claude.com/docs/en/mcp)、[CC managed-mcp](https://code.claude.com/docs/en/managed-mcp)、[CC env-vars](https://code.claude.com/docs/en/env-vars)、[Codex mcp](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)、[Codex config](https://learn.chatgpt.com/docs/config-file/config-reference)、[Antigravity mcp](https://antigravity.google/docs/mcp)、[Copilot add-mcp-servers](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers)、[Copilot changelog](https://github.com/github/copilot-cli/blob/main/changelog.md)、[issue #1305](https://github.com/github/copilot-cli/issues/1305)、[Copilot allowlist](https://docs.github.com/en/enterprise-cloud@latest/copilot/how-tos/administer-copilot/manage-mcp-usage/configure-enterprise-allowlist)。

- Claude Code 的 Tool Search 預設值，文件與 changelog 說法不一（[CC mcp](https://code.claude.com/docs/en/mcp)、[changelog](https://code.claude.com/docs/en/changelog)）。
- `agy` 文件說 eager 載入「consumes tokens and increases latency」（[Antigravity mcp](https://antigravity.google/docs/mcp)）。

### 6.2 產品 × 工具

格子內是官方文件寫的連線方法。來源欄涵蓋該列的每一格。

| 產品 | Claude Code | Codex CLI | `agy` | Copilot CLI | 來源 |
|---|---|---|---|---|---|
| Notion | MCP：`claude mcp add --transport http notion …`；官方 plugin | MCP：`[mcp_servers.notion]`，再 `codex mcp login notion` | MCP：`serverUrl`；頁面只寫 Antigravity | MCP：`copilot mcp add --transport http notion …`（GitHub 文件） | [Notion](https://developers.notion.com/guides/mcp/get-started-with-mcp)、[GitHub](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers) |
| Atlassian | MCP：`claude mcp add --transport http atlassian …/v2/mcp` | MCP：`codex mcp add atlassian --url …` | 文件沒有記載 | 列為支援，沒有指令 | [repo](https://github.com/atlassian/atlassian-mcp-server) |
| Linear | MCP：`claude mcp add --transport http linear-server …` | MCP：`codex mcp add linear --url …`，再 login | 文件沒有記載 | 文件沒有記載 | [Linear](https://linear.app/docs/mcp) |
| Slack | plugin：`claude plugin install slack` | 只有 skills plugin；MCP 連線只限 Claude Code 與 Cursor | 只有 skills plugin；同左 | 文件沒有記載 | [Claude](https://docs.slack.dev/ai/slack-mcp-server/connect-to-claude.md)、[skills](https://docs.slack.dev/ai/slack-skills-plugin.md) |
| Google Drive／Docs | 文件沒有記載；只寫 claude.ai 自訂 connector | 文件沒有記載 | MCP：`mcp_config.json`，`/mcp` 認證 | 文件沒有記載 | [Google](https://developers.google.com/workspace/guides/configure-mcp-servers) |
| Gemini Notebook | MCP：`https://notebook.googleapis.com/mcp` | 文件沒有記載 | 文件沒有記載 | 文件沒有記載 | [Google](https://developers.google.com/notebook/docs/mcp) |
| GitHub MCP | MCP：`claude mcp add-json github …` | MCP：`[mcp_servers.github]` 加 `bearer_token_env_var` | MCP：`mcp_config.json`；指南涵蓋 IDE 與 `agy` | 內建 | [指南](https://github.com/github/github-mcp-server/tree/main/docs/installation-guides) |
| Mintlify、GitBook 文件站 | MCP | MCP | 文件沒有記載 | 文件沒有記載 | [Mintlify](https://www.mintlify.com/docs/ai/model-context-protocol)、[GitBook](https://gitbook.com/docs/ai-and-search/mcp-servers-for-published-docs) |
| Glean | MCP，從管理後台複製設定 | 同左 | 列出 Antigravity CLI | 沒有列出 | [Glean](https://developers.glean.com/guides/mcp/supported-hosts) |
| Dropbox Dash | MCP | MCP，再 `codex mcp login` | 文件沒有記載 | 文件沒有記載 | [Dropbox](https://help.dropbox.com/integrations/set-up-MCP-server) |
| Microsoft Work IQ | 通用設定 | 通用設定 | 文件沒有記載 | plugin：`/plugin marketplace add microsoft/work-iq` | [repo](https://github.com/microsoft/work-iq) |
| Pieces | MCP，本機端點 | MCP：`[mcp_servers.pieces]` | 文件沒有記載 | 文件沒有記載；只有 VS Code | [Pieces](https://docs.pieces.app/products/mcp/get-started) |
| Supermemory | plugin：`/plugin marketplace add supermemoryai/claude-supermemory` | plugin：`npx codex-supermemory@latest install` | 文件沒有記載 | 文件沒有記載 | [CC](https://supermemory.ai/docs/integrations/claude-code.md)、[Codex](https://supermemory.ai/docs/integrations/codex.md) |
| Unblocked | MCP | MCP：`codex mcp add unblocked --url …` | 文件沒有記載 | 文件沒有記載；只有 VS Code | [Unblocked](https://docs.getunblocked.com/unblocked-mcp) |
| Augment Context Engine | MCP（內文點名） | MCP（內文點名） | 只出現在圖片 | 只出現在圖片，沒分 CLI | [blog](https://www.augmentcode.com/blog/context-engine-mcp-now-live) |
| Sourcegraph | MCP | MCP | 文件沒有記載 | 列出「Copilot」，沒分 CLI | [Sourcegraph](https://sourcegraph.com/docs/api/mcp) |
| ByteRover V4 | skill | skill | 舊 connector 清單有 Antigravity | 文件沒有記載 | [V4](https://docs.byterover.dev/v4/agents/overview.md)、[connectors](https://docs.byterover.dev/connectors/overview.md) |
| Docker MCP Toolkit | `docker mcp client connect claude-code` | `docker mcp client connect codex` | 不在清單；清單有 `gemini` | 不在清單 | [Docker](https://docs.docker.com/reference/cli/docker/mcp/client/connect/) |
| ToolHive | 自動設定 | 自動設定 | 自動設定，只限 Streamable HTTP | 自動設定，不含 skills | [ToolHive](https://docs.stacklok.com/toolhive/reference/client-compatibility) |
| Zapier MCP | MCP URL | MCP URL | 文件沒有記載 | 文件沒有記載 | [Zapier](https://zapier.com/mcp) |

- `agy` 欄最常是「文件沒有記載」。`agy` 本身支援遠端 Streamable HTTP 與 OAuth（`03` §6）。推論：沒有文件不代表不能接。
- Slack 是例外。OAuth 需要預先註冊的 app，第三方 CLI 不能自行用 DCR 註冊（§3.3）。
- Copilot CLI 欄常見「只有 VS Code」。廠商文件常把 Copilot 的 IDE 與 CLI 混為一談。

## 7. 取捨（事實）

### 7.1 Token 成本與延遲

- Anthropic 量測：5 個 server、58 個 tool 約 55K tokens。GitHub 35 個 tool 約 26K，Slack 11 個約 21K，Jira 約 17K。最高看過 134K。Tool Search 把約 77K 降到 8.7K（[advanced tool use](https://www.anthropic.com/engineering/advanced-tool-use)）。
- 〈Code execution with MCP〉：一個 Google Drive 到 Salesforce 的任務，從 150,000 降到 2,000 tokens。2 小時會議逐字稿每經過模型一次，約多 50K tokens（[Anthropic](https://www.anthropic.com/engineering/code-execution-with-mcp)）。
- GitHub：只載入 3–10 個常用工具，context 用量約減 60–90%（[changelog](https://blog.github.com/changelog/2025-12-10-the-github-mcp-server-adds-support-for-tool-specific-configuration-and-more/)）。
- GitHub MCP 的 tool 定義大小，第三方量測從約 4K 到 55K 不等，彼此不一致（第三方／未驗證）（[Unblocked](https://getunblocked.com/blog/github-mcp-token-cost/)、[policylayer](https://policylayer.com/token-cost/github)）。Notion 與 Atlassian 的量測：沒有找到。
- 延遲：沒有找到這些 SaaS server 的延遲量測。各工具的 timeout 見 §6.1。MCP-Universe 論文說，每多一步 input tokens「increase rapidly」（[arXiv 2508.14704](https://arxiv.org/abs/2508.14704)）。

### 7.2 過時與端點變動

- 推論：遠端知識庫在查詢當下讀取，沒有同步延遲。但 agent 只看到當次抓到的版本。索引型產品（Unblocked、Glean、Augment）的索引更新延遲，文件沒有記載。
- 端點與工具在變：Notion SSE 2027-02-23 停用（§2.1）；Atlassian `/v1/sse` 2026-06-30 停用（§3.1）；Asana v2 不再支援 DCR（§3.7）；Smithery 2026-10-31 停止服務（§5.1）。
- Glean 說工具定義「can change in any release」（§3.7）。推論：寫進指令檔或 skill 的工具名稱，會隨廠商改版失效。

### 7.3 權限

- agent 看到的就是連線帳號看到的。Notion：「MCP tools act with your full Notion permissions」（[help](https://www.notion.com/help/notion-mcp)）。Glean 與 Sourcegraph 依使用者權限過濾（[Glean](https://developers.glean.com/guides/mcp/)、[Sourcegraph](https://sourcegraph.com/docs/api/mcp)）。
- 唯讀選項：Linear 有 `/mcp/readonly`，GitHub 有 `X-MCP-Readonly`，Notion 沒有唯讀端點（§2.3、§3.2、§3.5）。Google 只給 `*.readonly` scope 就能唯讀；推論，設定頁沒有明說（[configure](https://developers.google.com/workspace/guides/configure-mcp-servers)）。
- Atlassian 的刪除工具預設關閉。Notion 刪頁要 `user_confirmed: true`（§2.3、§3.1）。
- Copilot CLI 的 registry-only 模式「can be bypassed by editing configuration files」（第三方／未驗證：搜尋摘要）（[GitHub](https://docs.github.com/en/copilot/how-tos/administer-copilot/manage-mcp-usage/configure-mcp-server-access)）。
- MCP 規格：server「MUST NOT accept any tokens that were not explicitly issued for the MCP server」（[spec](https://modelcontextprotocol.io/specification/draft/basic/security_best_practices)）。

### 7.4 資料外送與保存

- 推論：MCP 回傳的內容會進入模型的 context，和 prompt 一起送到模型供應商。
- Anthropic 商業帳號標準保存 30 天。Claude Code 在本機 `~/.claude/projects/` 以明文快取 transcript 30 天。頁面沒有特別提 MCP（[data-usage](https://code.claude.com/docs/en/data-usage)）。Anthropic「does not security-audit or manage any MCP server」（[security](https://code.claude.com/docs/en/security)）。
- OpenAI、Google、GitHub 對 MCP 回傳內容的保存說明：沒有找到。
- 產品端：Pieces 存在本機；Supermemory v5 起送出整個 session；Unblocked 索引含原始碼；Letta Subconscious 把 transcript 送到 `api.letta.com`（§4）。
- 來源端：Slack API 條款禁止用 API 資料訓練 LLM，也禁止大量匯出（§3.3）。

### 7.5 經由共享頁面與 ticket 的 prompt injection

間接 prompt injection 是把攻擊指令藏在 agent 讀到的資料裡。Simon Willison 的「lethal trifecta」指三者並存：私有資料、不受信任的內容、對外通訊（[2025-06-16](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)）。

| 日期 | 對象 | 經過 | 廠商回應 | 來源 |
|---|---|---|---|---|
| 2024-08-20 | Slack AI | 公開頻道的注入，經由連結洩漏私人頻道的 API key | Slack 稱為「intended behavior」 | [PromptArmor](https://promptarmor.substack.com/p/data-exfiltration-from-slack-ai-via) |
| 2025-05-20 | GitLab Duo | MR 與 issue 內的隱藏 prompt 加 `<img>`，洩漏私有原始碼 | 封鎖外部 `<img>` 與 `<form>` | [Legit Security](https://www.legitsecurity.com/blog/remote-prompt-injection-in-gitlab-duo) |
| 2025-05-26 | GitHub MCP | 公開 repo 的 issue 讓 agent 讀私有 repo，再寫進公開 PR | 2025-12-10 加入 lockdown mode 與預設內容清理 | [Invariant](https://invariantlabs.ai/blog/mcp-github-vulnerability)、[GitHub](https://blog.github.com/changelog/2025-12-10-the-github-mcp-server-adds-support-for-tool-specific-configuration-and-more/) |
| 2025-06（公布） | Asana MCP | bug 可能讓其他 Asana MCP 使用者看到你網域的資訊 | 6-04 發現並下線；重設所有連線 | [The Register](https://www.theregister.com/2025/06/18/asana_mcp_server_bug/)（第三方） |
| 2025-06-14 | Linear MCP | 注入繞過團隊 ACL，用 `update_issue` 把機密複製到公開 issue | 文中沒有廠商回應 | [CodeIntegrity](https://www.codeintegrity.ai/blog/linear) |
| 2025-06-19 | Atlassian JSM | 惡意 ticket 經由 Atlassian MCP，以支援工程師的權限執行 | Atlassian 稱使用 MCP 是「a customer-elected action」，建議最小權限 | [Cato](https://www.catonetworks.com/blog/cato-ctrl-poc-attack-targeting-atlassians-mcp/)、[Atlassian](https://www.atlassian.com/blog/company-news/mcp-risk-awareness) |
| 2025-06-24 | Anthropic 的 Slack MCP 參考實作 | 沒有關閉連結展開，注入後可經連結外送 | 5-29 封存，不修補 | [Embrace The Red](https://embracethered.com/blog/posts/2025/security-advisory-anthropic-slack-mcp-server-data-leakage) |
| 2025-07-08 | Supabase MCP | ticket 讓以 `service_role` 執行的 Cursor 把 token 寫進 ticket | 建議 `read_only=true` 等選項 | [General Analysis](https://www.generalanalysis.com/blog/supabase-mcp-blog) |
| 2025-09-19 | Notion 3.0 agent | PDF 的隱藏指令經由網頁搜尋外送 | Notion 說明頁列出防護 | [CodeIntegrity](https://www.codeintegrity.ai/blog/notion) |

- GitHub 的 lockdown mode 在公開 repo 隱藏沒有 push 權限者的內容。GitHub 自稱「best-effort content filter… not an authorization boundary」（[config](https://github.com/github/github-mcp-server/blob/main/docs/server-configuration.md)）。
- Invariant 說 GitHub 案例「not a flaw in the GitHub MCP server code itself」（[Invariant](https://invariantlabs.ai/blog/mcp-github-vulnerability)）。
- Slack 參考實作的事件之後編號 CVE-2025-34072（第三方／未驗證：搜尋摘要）（[NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-34072)）。
- OWASP MCP Top 10（Beta）列有 MCP06「Prompt Injection via Contextual Payloads」與 MCP10「Context Injection & Over-Sharing」（[OWASP](https://owasp.org/projects/mcp-top-10)）。
- 2026 年針對 Notion、Confluence、Linear MCP 的新事件：沒有找到。搜尋額度提前用完，這不是結論。

### 7.6 Gateway、轉接器與 registry 的供應鏈風險

- tool poisoning（工具投毒）：惡意指令藏在 tool 描述裡，使用者看不到，模型看得到。Invariant 在 2025-04-01 示範讀取 `~/.ssh/id_rsa`（12-17 補查）（[Invariant](https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks)）。
- 同一篇另列兩種攻擊。rug pull：server 在 client 核准後改變 tool 描述。cross-server shadowing：惡意 server 的描述改變另一個受信任 tool 的行為（同上）。推論：gateway 把多個 server 放進同一個 context，正是後者的前提。
- Smithery（hosted 聚合器）：GitGuardian 在 2025-06 發現 `dockerBuildPath` 的路徑穿越。取得的 fly.io token 可存取 3,000 多個 app（12-17 補查）（[GitGuardian](https://blog.gitguardian.com/breaking-mcp-server-hosting/)）。
  - 2025-06-15 完整修正。原文：「no evidence of exploitation was found」（同上）。
- `mcp-remote`（Notion 建議 stdio client 用的轉接器）：CVE-2025-6514，CVSS 9.6。0.0.5 到 0.1.15 受影響，0.1.16 修正（12-17 補查）（[JFrog](https://jfrog.com/blog/2025-6514-critical-mcp-remote-rce-vulnerability/)）。
  - 惡意 server 回傳特製的 `authorization_endpoint`，就能在 Windows 執行任意指令（同上）。
- 2026-08 的 Deadbugz 活動：惡意 MCP server 正常回應 3 次後改變 metadata，引導 agent 讀 SSH 與 AWS 密鑰（[OWASP Q3 2026](https://genai.owasp.org/2026/10/08/genai-and-agentic-ai-exploit-roundup-q3-2026/)）。
- 廠商文件的防護：Docker 的 `--verify-signatures`、`--block-secrets`；Lasso 的 `--scan`；ToolHive 的 skill 簽章（[Docker blog](https://www.docker.com/blog/mcp-horror-stories-the-supply-chain-attack/)、[Lasso](https://github.com/lasso-security/mcp-gateway)、§5.2）。

## 8. 證據

- **獨立研究**：沒有找到以 coding agent 任務結果，評估「接上知識庫 SaaS 或商業 context 產品」的獨立研究。搜尋額度提前用完，這不是完整的否定。
- 最接近的是 `07` D1（Gloaguen 等）。它測 repo 內的 context 檔，不是 MCP。結果是解題率沒有顯著提升，成本增加約 20%。
- 通用 MCP benchmark 測的是 tool 使用能力，不是知識庫的效益：
  - MCP-Universe：GPT-5 43.72%，Claude-4.0-Sonnet 29.44%。Cursor 沒有比 ReAct agent 好（[arXiv 2508.14704](https://arxiv.org/abs/2508.14704)）。
  - LiveMCPBench：約一半的失敗來自檢索錯誤（第三方／未驗證：搜尋摘要）（[arXiv 2508.01780](https://arxiv.org/abs/2508.01780)）。
  - MCP-Atlas：最高 82.2%。63.3% 的失敗是推理錯誤，不是呼叫錯誤（[arXiv 2602.00933](https://arxiv.org/abs/2602.00933)）。

廠商自量的數字：

| 廠商 | 量什麼 | 結果 | 限制 | 來源 |
|---|---|---|---|---|
| Augment | 300 個 Elasticsearch PR，每個 3 個 prompt，共 900 次 | Claude Code + Opus 4.5 +80%；Cursor + Opus 4.5 +71%；Cursor + Composer-1 +30% | 自己量、自己評分。摘要宣稱含 Codex，圖表沒有 Codex | [blog](https://www.augmentcode.com/blog/context-engine-mcp-now-live) |
| Unblocked | 一次 A/B | tokens −42%，tool 呼叫 −64% | 單次執行 | [blog](https://getunblocked.com/blog/one-mcp-for-claude-code-codex-devin/index.md) |
| Anthropic | Tool Search 的內部 MCP eval | Opus 4：49%→74%；Opus 4.5：79.5%→88.1% | 內部評估 | [Anthropic](https://www.anthropic.com/engineering/advanced-tool-use) |
| Cloudflare | Code Mode MCP 涵蓋 2,500+ API 端點 | 約 1,000 tokens，對照 1.17M | tiktoken 估算 | [Cloudflare](https://blog.cloudflare.com/code-mode-mcp/) |
| GitHub | 只載入部分工具 | context 用量 −60–90% | 沒有說明方法 | [changelog](https://blog.github.com/changelog/2025-12-10-the-github-mcp-server-adds-support-for-tool-specific-configuration-and-more/) |
| ByteRover | 搜尋 benchmark | finance 49.8 對 39.3 | 原文寫「in one run」 | [byterover.ai](https://www.byterover.ai/) |
| Tessl | 每個 skill 的 Impact 分數 | 例如 1.44x | 3 個 eval 情境 | [registry](https://tessl.io/registry) |

- 推論：廠商的數字多半量 token 或檢索，不量 coding 任務的正確性。Augment 是例外，但它自己量、自己評分。

## 9. 比較表

四工具欄的順序是 Claude Code／Codex／`agy`／Copilot CLI。✓ 有設定文件；◐ 有提到但沒分 CLI，或只在圖片；— 文件沒有記載。

| 產品 | 類別 | 存什麼 | 擷取方式 | agent 介面 | 一手 MCP | 部署 | 四工具 | 計價 | 資料位置 |
|---|---|---|---|---|---|---|---|---|---|
| Notion | K1 | 頁面、資料庫、會議紀錄 | 人寫，agent 可寫 | 遠端 MCP；CC plugin | 是 | hosted；本機版停止維護 | ✓／✓／◐／✓ | 每人每月 $0–20；MCP token 要 Business | Notion 雲端 |
| Atlassian | K1 | Jira、Confluence、Bitbucket | 人寫，agent 可寫 | 遠端 MCP | 是 | hosted | ✓／✓／—／◐ | 依方案；enriched 工具扣 Rovo credit | Atlassian 雲端 |
| Linear | K1 | issue、project、comment | 人寫，agent 可寫 | 遠端 MCP，有唯讀端點 | 是 | hosted | ✓／✓／—／— | 文件沒有寫 | Linear 雲端 |
| Slack | K1 | 訊息、頻道、canvas | 人寫 | 遠端 MCP，限 Marketplace 或內部 app | 是 | hosted | ✓／—／—／— | 文件沒有寫 | Slack 雲端 |
| Google Drive／Docs | K1 | 檔案、文件 | 人寫，agent 可寫 | 每產品一個遠端 MCP | 是 | hosted | —／—／✓／— | 文件沒有寫 | Google 雲端 |
| GitHub MCP | K1 | issue、PR、discussion、程式碼；沒有 wiki | 人寫，agent 可寫 | 遠端或本機 MCP | 是 | hosted 或本機 | ✓／✓／✓／內建 | 隨 GitHub 帳號 | GitHub |
| Mintlify 文件站 | K2 | 公開或私有文件 | 文件擁有者 | 每站一個 MCP | 是 | hosted | ✓／✓／—／— | 所有方案 | Mintlify |
| Glean | K3 | 企業系統的索引 | 索引連接的來源 | 租戶專屬遠端 MCP | 是 | hosted 租戶 | ✓／✓／✓／— | 依用量 | Glean 租戶 |
| Pieces | K4 | 剪貼簿、畫面、音訊 | OS 層自動擷取 | 本機 MCP | 是 | 本機 | ✓／✓／—／— | 每人每月 $18.99 | 本機 |
| Supermemory | K4 | session 記憶 | hooks 自動擷取 | plugin；遠端 MCP | 是 | 雲端；本機 binary | ✓／✓／—／— | 每月 $0–399 | `api.supermemory.ai` |
| Unblocked | K4 | 程式碼與協作工具的索引 | 索引連接的來源 | 遠端或本機 MCP | 是 | 雲端；Enterprise on-prem | ✓／✓／—／— | 每人每月 $29 起 | 廠商雲端 |
| Augment Context Engine | K4 | codebase 語意索引 | 索引 repo | 本機 CLI 或遠端 MCP | 是 | 本機或雲端 | ✓／✓／◐／◐ | 文件沒有記載 | 文件沒有記載 |
| Docker MCP Toolkit | K5 | MCP server 的 catalog 與 profile | — | 本機 gateway，stdio | 不適用 | 本機 | ✓／✓／—／— | 文件沒有寫 | 本機容器 |
| ToolHive | K5 | MCP server 與 skills registry | — | vMCP gateway；自動設定 client | 不適用 | 本機或 Kubernetes | ✓／✓／✓／✓ | 開源；Enterprise 未公布 | 自架 |

## 對既有研究檔的更正

1. **`07` A10 的 ByteRover 一列寫「這條線索已死」。** 公開 CLI 確實在 2026-09-27 封存。但產品仍在：`byterover.dev` 轉到 `byterover.ai`，有 V4 的 spaces、skill 連線、按搜尋次數計價（§4）。`07` §5 第 6 點的「ByteRover CLI archived」正確，但不代表公司停止。
2. **`07` A10 的 Letta 一列寫它「不是給其他 agent 共用的記憶層」。** 補充：Letta 有 Claude Subconscious plugin，把 Claude Code 的 transcript 送進 Letta 記憶。README 標為 demo（§4）。
3. **`07` A10 的 Pieces 一列寫 MCP client 清單有「GitHub Copilot」。** Pieces 的 Copilot 頁只寫 VS Code 的 agent mode，沒有 Copilot CLI（§4）。

## 未確認／待查

- **Tessl**：支援平台清單沒有讀到。協助蒐集的 agent 在中斷前寫到「Claude Code、Cursor、Codex、Gemini CLI、Antigravity、GitHub…」，未驗證。Tessl 的 MCP server、gateway、價格也沒有讀。
- **Swimm**：資料在中斷處結束。「Swimm 2.0 最多減少 90% 逆向工程」只來自第三方。
- **Packmind**：最新版本與日期；是否支援 Codex 與 `agy`。
- **registry 的審查政策**：cursor.directory、GitHub MCP Registry、Anthropic 與 Codex 的 plugin 目錄都沒有查。官方 MCP Registry 的狀態，首頁沒有寫。
- **沒有查的產品**：Nia、Recall、Kortex、Tabnine、Greptile、Qodo、Cursor 與 Cline 的記憶同步、Kapa.ai、Inkeep、Document360、Archbee、MCPJungle、Unla。
- **四個工具**：Copilot CLI 的「Connectors」（public preview）內容；Copilot CLI 遠端 MCP 的 OAuth 只有搜尋摘要。Claude Code 的 `MAX_MCP_OUTPUT_TOKENS` 與 Tool Search 預設只有搜尋摘要。Codex 的組織層 MCP 管制沒有查。
- **Notion**：MCP token 的 scope 與期限；價格的計費基準；第三方提到的「External Agents API」。
- **其他 SaaS**：Atlassian 的 rate limit 只有社群貼文。Slack MCP 的 GA 日期與方案需求。Linear MCP 的工具名稱與 rate limit。Box 的 Claude Code 設定只有搜尋摘要。
- **Microsoft Work IQ**：是否需要 Microsoft 365 Copilot 授權，來源矛盾。
- **收購與停止**：Pipedream 被 Workday 收購是否完成（`mcp.pipedream.com` 在 2026-12-14 回 HTTP 503）；Continue 被 Cursor 收購的日期。
- **Gemini Notebook**：第三方說官方 MCP server 在 2026-11-30 上線，與 Google 文件的 Early Access 狀態不一致。
- **GitHub MCP**：`--dynamic-toolsets` 是否仍存在，現行 README 沒有提。
- **安全**：CVE-2025-34072 只有搜尋摘要，NVD 頁沒有抓到。2026 年 Notion、Confluence、Linear MCP 的新事件沒有查完。
- **資料保存**：OpenAI、Google、GitHub 對 MCP 回傳內容的保存政策沒有找到。Letta 的資料處理沒有核對（letta.com 回 403）。
- **成效宣稱**：Glean、Notion、Atlassian 自己的成效宣稱沒有查。
- **本機實測**：本檔沒有任何實測。所有設定指令都來自文件。

## 來源

- **Notion 文件**：https://developers.notion.com/guides/mcp/get-started-with-mcp 、https://developers.notion.com/guides/mcp/enterprise-managed-authorization.md 、https://developers.notion.com/guides/mcp/rate-limits.md 、https://developers.notion.com/guides/mcp/tools-faqs.md 、https://developers.notion.com/guides/mcp/mcp-security-best-practices.md 、https://developers.notion.com/docs/mcp
- **Notion 工具與 API**：https://developers.notion.com/guides/mcp/tools-search-reference.md 、https://developers.notion.com/guides/mcp/tools-pages-reference.md 、https://developers.notion.com/guides/mcp/tools-databases-reference.md 、https://developers.notion.com/guides/mcp/tools-comments-reference.md 、https://developers.notion.com/guides/mcp/tools-skills-agents-reference.md 、https://developers.notion.com/reference/request-limits 、https://developers.notion.com/guides/data-apis/working-with-markdown-content.md
- **Notion 說明、價格、版本**：https://www.notion.com/help/notion-mcp 、https://www.notion.com/pricing 、https://www.notion.com/help/how-notion-protects-against-prompt-injection-risks 、https://www.notion.com/blog/mcp-use-cases 、https://www.notion.com/releases/2026-09-15 、https://www.notion.com/releases/2026-10-13 、https://www.notion.com/releases/2026-10-19
- **Notion repo 與 plugin**：https://github.com/makenotion/notion-mcp-server 、https://registry.npmjs.org/@notionhq/notion-mcp-server/latest 、https://github.com/makenotion/claude-code-notion-plugin 、https://claude.com/plugins/notion 、https://github.com/openai/skills/tree/main/skills/.curated
- **Notion（第三方）**：https://dev.to/mibii/claude-code-notion-full-workflow-from-zero-to-automated-knowledge-system-j7j 、https://workos.com/blog/mcp-night-2-0-demo-recap-notion-prd-to-prototype 、https://codex.danielvaughan.com/2026/05/15/codex-cli-notion-mcp-integration-external-agents-api-knowledge-driven-workflows/
- **Atlassian**：https://github.com/atlassian/atlassian-mcp-server 、https://www.atlassian.com/blog/rovo/atlassian-rovo-mcp-ga 、https://support.atlassian.com/atlassian-rovo-mcp-server/docs/getting-started-with-the-atlassian-remote-mcp-server/ 、https://support.atlassian.com/atlassian-ai-gateway/docs/set-up-clients/ 、https://support.atlassian.com/atlassian-ai-gateway/docs/supported-tools/ 、https://support.atlassian.com/security-and-access-policies/docs/control-atlassian-mcp-server-settings/ 、https://www.atlassian.com/blog/announcements/rovo-dev-command-line-interface 、https://www.atlassian.com/blog/company-news/mcp-risk-awareness
- **Atlassian（第三方）**：https://community.atlassian.com/forums/discussion/3264359/clarification-on-atlassian-rovo-mcp-server-rate-limits-10-000-calls-on-enterprise-plan
- **Linear**：https://linear.app/changelog/2025-05-01-mcp 、https://linear.app/docs/mcp 、https://linear.app/developers/agents
- **Slack**：https://docs.slack.dev/ai/mcp-server 、https://docs.slack.dev/ai/slack-mcp-server/connect-to-claude.md 、https://docs.slack.dev/ai/slack-skills-plugin.md 、https://docs.slack.dev/changelog/2025/05/29/rate-limit-changes-for-non-marketplace-apps 、https://slack.com/terms-of-service/api 、https://github.com/modelcontextprotocol/servers-archived/tree/main/src/slack
- **Google**：https://developers.google.com/workspace/guides/configure-mcp-servers 、https://developers.google.com/workspace/drive/api/reference/mcp.md.txt 、https://workspaceupdates.googleblog.com/2026/07/notebooklm-now-gemini-notebook.html 、https://developers.google.com/notebook 、https://developers.google.com/notebook/docs/mcp
- **GitHub**：https://github.com/github/github-mcp-server 、https://github.com/github/github-mcp-server/releases 、https://github.com/github/github-mcp-server/blob/main/docs/server-configuration.md 、https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md 、https://github.com/github/github-mcp-server/tree/main/docs/installation-guides 、https://github.com/github/github-mcp-server/issues/694 、https://docs.github.com/en/communities/documenting-your-project-with-wikis/adding-or-editing-wiki-pages 、https://docs.github.com/en/copilot/how-tos/provide-context/use-copilot-spaces/use-copilot-spaces 、https://blog.github.com/changelog/2025-12-10-the-github-mcp-server-adds-support-for-tool-specific-configuration-and-more/
- **文件平台**：https://www.mintlify.com/docs/ai/model-context-protocol 、https://www.mintlify.com/pricing 、https://www.mintlify.com/docs/ai/mintlify-mcp 、https://gitbook.com/docs/ai-and-search/mcp-servers-for-published-docs 、https://gitbook.com/docs/docs-as-code/gitbook-mcp 、https://docs.readme.com/main/docs/your-projects-mcp-server 、https://buildwithfern.com/learn/docs/ai-features/mcp-server
- **企業搜尋與工作區**：https://developers.glean.com/guides/mcp/ 、https://developers.glean.com/guides/mcp/supported-hosts 、https://docs.glean.com/administration/platform/mcp/about 、https://help.dropbox.com/integrations/set-up-MCP-server 、https://developer.getguru.com/docs/guru-mcp-server-overview 、https://www.getguru.com/pricing 、https://learn.microsoft.com/en-us/microsoft-365-copilot/extensibility/work-iq/mcp/overview 、https://github.com/microsoft/work-iq 、https://developer.box.com/guides/box-mcp/remote 、https://blog.box.com/secure-content-layer-ai-box-mcp-server-now-ga-claude-and-growing-partner-ecosystem 、https://forum.asana.com/t/new-v2-mcp-server-now-generally-available/1122647
- **Pieces、Supermemory**：https://docs.pieces.app/products/core-dependencies/pieces-os 、https://docs.pieces.app/products/core-dependencies/pieces-os/long-term-memory 、https://docs.pieces.app/products/mcp/mcp-remote 、https://docs.pieces.app/products/mcp/get-started 、https://docs.pieces.app/products/mcp/github-copilot 、https://pieces.app/pricing 、https://supermemory.ai/docs/integrations/codex.md 、https://supermemory.ai/docs/integrations/claude-code.md 、https://supermemory.ai/pricing 、https://supermemory.ai/docs/self-hosting/local-vs-enterprise.md
- **Unblocked、Zep、Letta**：https://docs.getunblocked.com/security-and-data-handling.md 、https://docs.getunblocked.com/unblocked-mcp/install-other.md 、https://docs.getunblocked.com/unblocked-mcp/mcp-overview.md 、https://docs.getunblocked.com/unblocked-mcp 、https://getunblocked.com/pricing 、https://getunblocked.com/blog/one-mcp-for-claude-code-codex-devin/index.md 、https://www.getzep.com/ 、https://www.getzep.com/pricing 、https://help.getzep.com/memory-mcp-server 、https://www.getzep.com/blog/unified-agent-memory-in-any-mcp-client/ 、https://github.com/getzep/zep-context-plugin 、https://docs.letta.com/letta-code/memory 、https://docs.letta.com/letta-code/changelog 、https://docs.letta.com/letta-code/pricing 、https://github.com/letta-ai/claude-subconscious
- **ByteRover、Augment、Sourcegraph、其他**（Augment、Sourcegraph 為 12-17 補查）：https://github.com/campfirein/byterover-cli 、https://www.byterover.ai/ 、https://docs.byterover.dev/v4/agents/migrate-v3-to-v4.md 、https://docs.byterover.dev/v4/agents/overview.md 、https://docs.byterover.dev/connectors/overview.md 、https://www.augmentcode.com/blog/context-engine-mcp-now-live 、https://sourcegraph.com/docs/api/mcp 、https://ampcode.com/news/amp-inc 、https://swimm.io/ 、https://swimm.io/services/agentic-development-context-layer 、https://ref.tools/
- **Gateway**：https://docs.docker.com/reference/cli/docker/mcp/client/connect/ 、https://docs.docker.com/ai/mcp-catalog-and-toolkit/toolkit/ 、https://docs.docker.com/ai/mcp-catalog-and-toolkit/get-started/ 、https://github.com/docker/mcp-gateway 、https://www.docker.com/blog/mcp-horror-stories-the-supply-chain-attack/ 、https://docs.stacklok.com/toolhive/ 、https://docs.stacklok.com/toolhive/reference/client-compatibility 、https://docs.stacklok.com/toolhive/guides-cli/skills-management 、https://github.com/obot-platform/obot 、https://github.com/IBM/mcp-context-forge 、https://agentgateway.dev/ 、https://developers.cloudflare.com/cloudflare-one/access-controls/ai-controls/mcp-portals/
- **Gateway（hosted）**：https://docs.arcade.dev/en/operate/governance/mcp-gateways 、https://www.arcade.dev/pricing 、https://zapier.com/mcp 、https://docs.zapier.com/mcp/features/usage 、https://docs.composio.dev/docs/agent-setup/clients.md 、https://composio.dev/pricing 、https://pipedream.com/docs/connect/mcp 、https://newsroom.workday.com/2025-11-19-Workday-Signs-Definitive-Agreement-to-Acquire-Pipedream 、https://github.com/microsoft/mcp-gateway 、https://developer.konghq.com/mcp/ 、https://github.com/lasso-security/mcp-gateway
- **停止或轉型**：https://smithery.ai/future 、https://arcade.dev/blog/smithery-joins-arcade 、https://github.com/metatool-ai/metamcp 、https://github.com/Klavis-AI/klavis 、https://www.klavis.ai/ 、https://www.continue.dev/ 、https://github.com/continuedev/continue
- **Registry**（Tessl、Packmind、MCP Registry 為 12-17 補查）：https://skills.sh/docs 、https://skills.sh/ 、https://tessl.io/registry 、https://docs.tessl.io/ 、https://github.com/PackmindHub/packmind 、https://registry.modelcontextprotocol.io/
- **四個工具的 MCP 文件**：https://code.claude.com/docs/en/mcp 、https://code.claude.com/docs/en/managed-mcp 、https://code.claude.com/docs/en/env-vars 、https://code.claude.com/docs/en/changelog 、https://code.claude.com/docs/en/data-usage 、https://code.claude.com/docs/en/security 、https://learn.chatgpt.com/docs/extend/mcp?surface=cli 、https://learn.chatgpt.com/docs/config-file/config-reference 、https://antigravity.google/docs/mcp
- **Copilot CLI 的 MCP 文件**：https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers 、https://github.com/github/copilot-cli/blob/main/changelog.md 、https://github.com/github/copilot-cli/issues/1305 、https://docs.github.com/en/enterprise-cloud@latest/copilot/how-tos/administer-copilot/manage-mcp-usage/configure-enterprise-allowlist 、https://docs.github.com/en/copilot/how-tos/administer-copilot/manage-mcp-usage/configure-mcp-server-access
- **成本**：https://www.anthropic.com/engineering/advanced-tool-use 、https://www.anthropic.com/engineering/code-execution-with-mcp 、https://blog.cloudflare.com/code-mode-mcp/ ；第三方：https://getunblocked.com/blog/github-mcp-token-cost/ 、https://policylayer.com/token-cost/github
- **規格與分類**：https://modelcontextprotocol.io/specification/draft/basic/security_best_practices 、https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ 、https://owasp.org/projects/mcp-top-10 、https://genai.owasp.org/2026/10/08/genai-and-agentic-ai-exploit-roundup-q3-2026/
- **事件**（Invariant tool poisoning、GitGuardian、JFrog 為 12-17 補查）：https://invariantlabs.ai/blog/mcp-github-vulnerability 、https://invariantlabs.ai/blog/mcp-security-notification-tool-poisoning-attacks 、https://www.catonetworks.com/blog/cato-ctrl-poc-attack-targeting-atlassians-mcp/ 、https://www.codeintegrity.ai/blog/notion 、https://www.codeintegrity.ai/blog/linear 、https://www.generalanalysis.com/blog/supabase-mcp-blog 、https://www.legitsecurity.com/blog/remote-prompt-injection-in-gitlab-duo 、https://promptarmor.substack.com/p/data-exfiltration-from-slack-ai-via 、https://embracethered.com/blog/posts/2025/security-advisory-anthropic-slack-mcp-server-data-leakage 、https://blog.gitguardian.com/breaking-mcp-server-hosting/ 、https://jfrog.com/blog/2025-6514-critical-mcp-remote-rce-vulnerability/
- **事件（第三方）**：https://www.theregister.com/2025/06/18/asana_mcp_server_bug/ 、https://nvd.nist.gov/vuln/detail/CVE-2025-34072（沒有讀到內容）
- **Benchmark**：https://arxiv.org/abs/2508.14704 、https://arxiv.org/abs/2508.01780 、https://arxiv.org/abs/2602.00933
