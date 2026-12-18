# 15 — 廣度掃描：跨 agent context 的做法全景

- 日期：2026-12-14 蒐集。之後兩次補查，項目標「12-17 補查」或「12-19 補查」。
- 範圍：找出 `01` 到 `14` 沒有涵蓋的做法家族，以及實務者實際怎麼做。已有研究檔的家族只寫一段與指標。
- 目標工具：Claude Code、Codex CLI、Antigravity CLI（`agy`）、GitHub Copilot CLI。
- 標記的意思：
  - 一手：官方文件、官方 repo、規格、論文、調查發布者自己的資料頁。
  - 第三方：部落格、討論串、清單、顧問公司的技術雷達、別家廠商寫的整合說明。可信度高也照樣標。
  - 「只見搜尋摘要」：只在搜尋結果看到，沒有打開原頁。
  - 「已有：NN」：研究檔 NN 已涵蓋。「新發現」：`01` 到 `14` 都沒有涵蓋。
- 方法的限制：2026-12-14 的 web search 額度在蒐集途中用完。之後只直接開啟已知網址。繁體中文來源都無法開啟（iThome、iT 邦幫忙、PTT 回 403）。
- 本檔只列事實與取捨。不含建議，也不做決定。

## 0. 重點

1. **找到 6 個 `01` 到 `14` 都沒有涵蓋的家族。** 模型 API gateway 與 proxy、git 原生的 session 紀錄與歸因、帶 lockfile 的 agent 套件管理、跨工具的組織政策派送、聊天產品的記憶層、交換格式草案（§2）。
2. **四個工具都能把模型流量改送到 gateway。** 接點分別是 `ANTHROPIC_BASE_URL`、Codex 的自訂 provider、Copilot CLI 的 BYOK、`GOOGLE_GEMINI_BASE_URL`。gateway 多半只做路由、計費、記錄。沒有找到為四個工具同時注入記憶的 proxy。Anthropic 文件明說不支援經 gateway 讓 Claude Code 跑非 Claude 模型（§2.1）。
3. **git 原生的做法把 transcript 放進 repo 的 refs。** Entire CLI 把 checkpoint 存成 `refs/entire/checkpoints/…` 並隨 push 上傳。Thoughtworks Radar Vol 35 把它列 Assess，並記錄有團隊成員不舒服（§2.2）。
4. **APM 把 agent 設定當成相依套件管理。** 它有 `apm.yml`、`apm.lock.yaml` 與政策檔。規格 OpenAPM v0.1 是 working draft，目標清單含 `antigravity`。JFrog 已提供對應的私有 registry（§2.3）。
5. **四家都有管理員層的設定，但格式互不相同。** `agy` 的 `admin_settings.json` 已有 Google 文件，但只記載 plugin 開關。跨工具的派送服務只找到 Databricks 的 Beta 功能，涵蓋 Claude Code、Codex、Copilot，不含 `agy`。跨工具的政策檔格式只找到 APM 的 `apm-policy.yml`（§2.4）。
6. **2026 年出現 3 份記憶交換格式草案。** MacPaw（7 月）、IETF 個人草案（6 月）、W3C 社群小組章程（6 月）。三者都沒有把 coding agent 或 MCP 列入範圍（§2.6）。
7. **Stack Overflow 2026 調查：Claude Code 65.5%、Copilot 58.7%、Codex 29.5%、Antigravity 16.0%。** 樣本 12,255 人，可複選。調查沒有公布每人用幾個工具（§3.1）。
8. **實務者最常見的配置是 `AGENTS.md` 加 `.agents/skills/`，再用連結給 Claude Code。** 回報的問題集中在：skill 太多佔 context、複本漂移、配額用完要換工具、大型 `docs/` 失控。有人改用 GitHub Issues 或 Linear 當交接載體（§3）。

## 1. 做法家族總表

「途徑」指這個家族怎麼到達四個工具：檔案、MCP、plugin、hooks、wrapper、proxy、無。

| 家族 | 一句話定義 | 代表（連結） | 解決的問題 | 途徑 | 涵蓋狀態 |
|---|---|---|---|---|---|
| F1 標準檔案 | 用各工具原生會讀的共通檔名 | [`AGENTS.md`](https://agents.md/)、`.agents/skills/` | 指令、skills | 檔案 | 已有：05、06、09 |
| F2 單一來源產生器與連結器 | 一份來源，產生或連結到各工具的原生位置 | [rulesync](https://github.com/dyoshikawa/rulesync)、[skillshare](https://github.com/runkids/skillshare) | 指令、skills、MCP、hooks | 檔案 | 已有：06 |
| F3 dotfile 與宣告式設定 | 用 dotfile 管理器或 Nix／Guix 產生使用者層設定 | chezmoi；[home-manager `programs.claude-code`](https://github.com/nix-community/home-manager/tree/master/modules/programs/claude-code) | 使用者層設定、MCP | 檔案 | 已有：06 §4.5（Nix 與 Guix 是新例） |
| F4 plugin marketplace | 把 skills、hooks、MCP 包成 plugin 發布 | Agent Plugins；`.claude-plugin/` | skills、工具 | plugin | 已有：05、06 §4.7 |
| F5 repo 當知識庫 | 把知識寫成 repo 內的 Markdown，靠紀律維護 | `docs/`、ADR、OpenSpec | 專案知識、決策 | 檔案 | 已有：07 Part B |
| F6 LLM wiki 與 vault | LLM 維護互相連結的頁面 | OpenWiki、Obsidian | 專案知識 | 檔案、MCP、skill | 已有：10 |
| F7 開源記憶 server | 自動擷取，再用 MCP 或 hooks 回填 | Hindsight、agentmemory | 記憶 | MCP、hooks | 已有：07 Part A |
| F8 商業 context 產品 | 記憶或索引的商業服務 | Supermemory、Unblocked | 記憶、知識 | MCP、plugin | 已有：13 §4 |
| F9 code graph、索引、打包 | 解析程式碼，建圖或打包成一個檔 | GitNexus、[Repomix](https://github.com/yamadashy/repomix) | 專案知識 | MCP、檔案 | 已有：11 |
| F10 外部文件當 context | 用 MCP 或 `llms.txt` 讀第三方文件 | Context7、DeepWiki | 外部知識 | MCP | 已有：07 Part C、13 K2 |
| F11 協作 SaaS 與 ticket | 知識與任務放在 Notion、Linear、GitHub Issues | Linear MCP、GitHub MCP | 專案知識、任務狀態 | MCP | 已有：13 K1、07 B5 |
| F12 MCP gateway 與 registry | 一個端點聚合多個 MCP server；集中發布 skills | ToolHive、skills.sh | 工具存取、skills | MCP、檔案 | 已有：13 §5 |
| F13 交接與 session 轉移 | 交接檔或轉換工具把進行中的任務搬到另一個 agent | `HANDOFF.md`、`continues` | session 延續 | 檔案、wrapper | 已有：08 |
| F14 跨 agent transcript 索引 | 讀各工具的對話紀錄，建索引供搜尋或回填 | `cass`、[funes](https://github.com/huggingface/funes) | 記憶、session 延續 | MCP、CLI | 已有：08 B2（funes 等是新例） |
| F15 meta-agent 與互相呼叫 | 一個 agent 或程式把廠商 CLI 當 worker 呼叫 | `codex-plugin-cc`、PAL `clink` | 任務分派 | headless、plugin、ACP | 已有：08 Part C、14 |
| F16 多 agent 工作區與廠商跨表面 | 終端機或桌面產品同時跑多個 agent | Herdr、Warp | 任務狀態、交接 | wrapper | 已有：14 |
| N1 模型 API gateway 與 proxy | 擋在 agent 與模型 API 之間，路由、記錄或改寫請求 | [LiteLLM](https://docs.litellm.ai/docs/harness/gateway)、[claude-code-router](https://github.com/musistudio/claude-code-router)、[CLIProxyAPI](https://github.com/router-for-me/CLIProxyAPI) | 計費、稽核、換模型；少數改寫 context | proxy | 新發現 |
| N2 git 原生的 session 紀錄與歸因 | 把 prompt、transcript、AI 比例存進 git refs、notes 或 trailer | [Entire CLI](https://github.com/entireio/cli)、[Agent Note](https://github.com/wasabeef/AgentNote)、[Agent Trace](https://agent-trace.dev/) | 「為什麼這樣改」、團隊共享 session | hooks、git | 新發現 |
| N3 帶 lockfile 的 agent 套件管理 | 用 manifest 與 lockfile 安裝 skills、指令、MCP、hooks | [APM](https://github.com/microsoft/apm)、[OpenAPM](https://microsoft.github.io/apm/specs/openapm-v01/)、[JFrog](https://docs.jfrog.com/artifactory/docs/agent-packages-repositories) | 指令、skills、MCP 的版本與來源 | 檔案 | 新發現（與 06、13 相鄰） |
| N4 跨工具的組織政策派送 | 管理員用 MDM、伺服器或 gateway 對多個工具下發設定 | [Databricks Unity Gateway](https://docs.databricks.com/aws/en/ai-gateway/govern-coding-agents)、各家 managed settings | 允許的 MCP、模型、skills | 檔案、MDM、CLI | 新發現（單一工具細節在 01、02、04） |
| N5 聊天產品的記憶層 | 瀏覽器擴充或匯入功能，在聊天產品之間搬記憶 | [OpenMemory 擴充](https://mem0.ai/blog/introducing-the-openmemory-chrome-extension)、Claude 記憶匯入 | 個人偏好 | 無（不到達四個工具） | 新發現 |
| N6 交換格式與規格草案 | 記憶、trajectory、歸因、套件的中立格式提案 | [MacPaw Portable Memory](https://research.macpaw.com/publications/portable-memory)、[AIMEM](https://datatracker.ietf.org/doc/html/draft-vu-aimem-bundle-00)、ATIF | 可攜性 | 無（尚未被四個工具實作） | 新發現 |
| — 語音記憶層 | 語音裝置或語音輸入攜帶記憶 | — | — | — | 排除：沒找到證據（§2.7） |

### 1.1 既有家族裡的新例子（只列指標）

- **F3**：home-manager 的 `programs.claude-code` 可寫 `CLAUDE.md`、skills、rules、hooks、MCP。`enableMcpIntegration` 會併入共用的 `programs.mcp`（[原始碼](https://raw.githubusercontent.com/nix-community/home-manager/master/modules/programs/claude-code/default.nix)，一手）。`programs.mcp` 寫出 `$XDG_CONFIG_HOME/mcp/mcp.json`（[原始碼](https://raw.githubusercontent.com/nix-community/home-manager/master/modules/programs/mcp.nix)，一手）。HN 上有人用 guix home 把一份 skills 連到 Codex、pi、Antigravity、Claude Code（[ssivark，2026-09](https://news.ycombinator.com/item?id=49589914)，第三方）。
- **F3（devcontainer）**：`anthropics/devcontainer-features` 只提供 `claude-code` 一個 feature，頁面只寫安裝 CLI（[repo](https://github.com/anthropics/devcontainer-features)，一手）。Copilot CLI 已不讀 `devcontainer.json` 的 MCP（`04`）。
- **F9**：Repomix 的 README 說它的 Explorer skill 可給 Claude Code、Cursor、Codex、GitHub Copilot 用（[repo](https://github.com/yamadashy/repomix)，一手）。`claude-context-compiler` 依任務類型遍歷相依圖，在 token 預算內回傳檔案組（[PyPI](https://pypi.org/project/claude-context-compiler/)，只見搜尋摘要）。cxpak 也做「依預算打包」（[repo](https://github.com/Barnett-Studios/cxpak)，只見清單描述）。
- **F11**：CCPM 自稱「Issue state is project state. Comments are the audit trail」。它說支援 Claude Code、Codex、OpenCode、Factory、Amp、Cursor；沒有寫 Gemini 與 Copilot（[repo](https://github.com/automazeio/ccpm)，一手；8.5k★）。
- **F13**：Skillsync（YC W26）在 Launch HN 介紹時說，開源的 Rust 引擎 txcript 在各 agent 的磁碟格式之間轉換 session，含訊息、reasoning、tool calls。貼文點名 Claude Code、Codex、Cursor；留言者說也支援 Antigravity。創辦人說轉換是決定性的，不用 AI（[HN，2026-09-17](https://news.ycombinator.com/item?id=49743049)，第三方；12-19 補查）。
- **F14**：funes 把多個 agent 的 session 寫進本機 Lance dataset，可選擇發布到 Hugging Face 私有 dataset，以 MCP 回讀。頁面主題含 antigravity（[repo](https://github.com/huggingface/funes)，一手；833★；Apache-2.0）。
- **F14**：Callimachus 索引 13 種 agent 的歷史，含 Copilot CLI；不含 `agy`。授權是 AGPL-3.0 加商業授權（[repo](https://github.com/BetaBots-LLC/callimachus)，一手；49★）。
- **F14**：SpecStory 的文件列出 `specstory run antigravity` 與 `specstory run codex`，存到 `.specstory/history/`（[docs](https://docs.specstory.com/integrations/terminal-coding-agents)，只見搜尋摘要）。
- **F14**：AgentsView 讀 Claude Code、Codex、OpenCode、Pi 的歷史，做 context profiling。Thoughtworks Radar Vol 35 列 Assess（[Radar](https://www.thoughtworks.com/radar/tools/summary/agentsview)，第三方）。
- **F15**：OpenClaw 的 `coding-agent` skill 把工作交給 Claude Code、Codex、OpenCode，要求在隔離的 checkout 執行（[SKILL.md](https://raw.githubusercontent.com/openclaw/openclaw/main/skills/coding-agent/SKILL.md)，只見搜尋摘要）。
- **F15**：LiteLLM 文件說 `litellm.agent()` 用同一個 API 驅動 Claude Code、Codex、OpenCode（[harness](https://docs.litellm.ai/docs/harness)，只見搜尋摘要）。Rivet 的 Sandbox Agent 用一個 HTTP／SSE API 控制多家 agent，事件用統一 schema（[README](https://raw.githubusercontent.com/rivet-dev/sandbox-agent/main/README.md)，只見搜尋摘要）。

### 1.2 清單本身的分類

策展清單的分類是「有哪些家族」的旁證（第三方）。

- **hesreallyhim/awesome-claude-code**：分類含「Memory & Context Persistence」（15 項）、「Providers, Runtime & Integration Infrastructure」、「Observability & Monitoring」（下分 Session Monitors、Usage & Cost）、「Agent Orchestration」（[README](https://raw.githubusercontent.com/hesreallyhim/awesome-claude-code/HEAD/README.md)，2026-12-14 讀取）。
- **Picrew/awesome-agent-harness**：9 類，其中「Context & Working-State Engineering」「Protocols, Tool Interfaces & Agent Contracts」「Guardrails, Security & Governance」。README 寫「Last verified: 2026-10-08」（[repo](https://github.com/Picrew/awesome-agent-harness)）。
- **LangGPT/awesome-claude-code**：13 類，其中有獨立的「Proxy & API Tools」，列 claude-code-proxy、claude-relay-service、y-router 等（[repo](https://github.com/LangGPT/awesome-claude-code)）。
- 三份清單都沒有「git 原生」或「組織政策」的分類。這兩類的項目散在其他分類裡。

## 2. 新發現的家族

### 2.1 N1 模型 API gateway 與 proxy

**定義**：一個程序擋在 agent 與模型 API 之間。所有請求都經過它。它可以路由、記錄、計費，也可以改寫請求內容。

**和 `13` 的差別**：`13` §5.1 的 MCP gateway 處理「工具」流量。N1 處理「模型推論」流量。agentgateway 兩種都處理（[Radar](https://www.thoughtworks.com/radar/platforms/summary/agentgateway)，第三方）。

**四個工具的接點**

| 工具 | 接點 | 來源 |
|---|---|---|
| Claude Code | `ANTHROPIC_BASE_URL` | [Other LLM gateways](https://code.claude.com/docs/en/llm-gateway)（一手，12-17 補查） |
| Codex CLI | `config.toml` 設 `model_provider` 與 `[model_providers.<name>]` 的 `base_url`、`env_key`、`wire_api = "responses"` | [LiteLLM：Codex CLI](https://docs.litellm.ai/docs/proxy/client_setup/codex_cli)（LiteLLM 文件，第三方，12-19 補查） |
| Copilot CLI | BYOK。兩頁官方文件寫法不同：一頁列 `COPILOT_PROVIDER_BASE_URL`、`COPILOT_PROVIDER_TYPE` 等環境變數；另一頁用 `providers.json` 與 `COPILOT_PROVIDERS_CONFIG` | [about Copilot CLI](https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli)、[BYOK how-to](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/use-byok-models)（一手，12-19 補查）；[changelog 2026-04-10](https://github.blog/changelog/2026-04-10-copilot-cli-now-supports-byok-and-local-models/)（只見搜尋摘要） |
| `agy` | `GOOGLE_GEMINI_BASE_URL` 指向「Gemini-compatible endpoint」 | [安裝與認證](https://antigravity.google/docs/cli/install)（一手，2026-12-14 讀取） |

- Claude Code 文件（一手，12-17 補查，同上）：
  - 原文：「doesn't support routing Claude Code to non-Claude models through any gateway」。頁面列出 gateway 提供的五項：credentials、usage tracking、cost controls、audit logging、provider switching。
  - managed settings 的 `allowedProviders` 可以只允許某個 gateway，或完全禁止 gateway。需要 v2.1.285 以上。
  - 只設 `ANTHROPIC_BASE_URL`、不設 gateway 憑證時，請求仍用 claude.ai 訂閱的額度。設了 gateway 憑證後，改成依 token 計費。
  - Anthropic 另有自架的「Claude apps gateway」，提供 SSO、依群組的模型權限、OTLP telemetry。它是給經 Bedrock、Google Cloud、Foundry 推論的組織用的（[頁面](https://code.claude.com/docs/en/claude-apps-gateway)，一手，12-19 補查）。
- Codex 的 LiteLLM 文件另有「ChatGPT subscription setup」，保留 Codex 的訂閱登入，同時經過 gateway（[LiteLLM：Codex CLI](https://docs.litellm.ai/docs/proxy/client_setup/codex_cli)，第三方）。
- Copilot BYOK how-to 頁說：要完全不連 GitHub，需設 `COPILOT_OFFLINE`，而且模型供應商也要在同一個隔離環境（[BYOK how-to](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/use-byok-models)，一手）。
- `agy` 的安裝頁另說：只設 `GEMINI_API_KEY` 沒有作用（[安裝與認證](https://antigravity.google/docs/cli/install)，一手）。
- Portkey 的文件說 `agy` 可在 `admin_settings.json` 設 `gateway.enabled`、`gateway.url`、`gateway.wireProtocol`。`wireProtocol` 必須是 `openai`，最低版本 1.2.15（[Portkey](https://portkey.ai/docs/aigw/integrations/libraries/antigravity)，第三方）。Google 的文件也記載這個檔，但只列 `pluginControls`，沒有 gateway 區塊（§2.4，12-19 補查）。

**四種子類型**

1. **路由、計費、稽核的 gateway**
   - LiteLLM：用 `x-litellm-tags: harness,<name>` 標記各 harness 的花費。頁面寫「Provider keys live on the gateway and never reach your machine」。列出的 harness 有 Claude Code、Codex、OpenCode、Pi，沒有 Copilot CLI 與 `agy`（[harness gateway](https://docs.litellm.ai/docs/harness/gateway)，一手）。
   - Thoughtworks Radar Vol 35 把 LiteLLM 列 Trial（[Radar](https://www.thoughtworks.com/radar/platforms/summary/litellm)，第三方）。
   - LangSmith LLM Gateway（beta）：說它「traces each call」。它把 session header 對應到 `thread_id`，把呼叫串成對話。列 Claude Code、Codex、Gemini CLI（[docs](https://docs.langchain.com/langsmith/llm-gateway-coding-agents)，一手）。
   - 有第三方報告：Gemini CLI 用 Google 登入時，流量直送 Vertex AI，LiteLLM 記不到（[dev.to](https://dev.to/polar3130/using-gemini-cli-through-litellm-proxy-1627)，第三方，只見搜尋摘要）。
2. **本機 router**
   - claude-code-router：本機端點 `127.0.0.1:3456`。除了 Claude Code，也列 Codex、OpenCode、Pi 等。它記錄 provider、token、成本、tool calls 與「agent traces」。沒有提到注入記憶（[repo](https://github.com/musistudio/claude-code-router)，一手；38.6k★；v3.1.6；MIT）。
   - workweave/router：用訓練過的模型把每個請求分給便宜或前沿模型，自稱「acts as an Anthropic/OpenAI endpoint」，授權 Elastic License 2.0。Show HN 在 2026-06-26，216 分（[HN](https://news.ycombinator.com/item?id=48688700)，第三方；12-19 補查）。
   - 同一串留言的質疑：換模型會讓 prompt cache 失效；經 Claude 訂閱轉送是否違反條款；hosted 版本會看到公司程式碼。作者回應 router 會考慮 cache，但條款問題沒有結論（同上）。
3. **把訂閱登入轉成 API 的 proxy**
   - CLIProxyAPI：把 Codex、Claude Code、Gemini CLI、Antigravity 的登入，轉成 OpenAI、Gemini、Claude 相容的 API（[repo](https://github.com/router-for-me/CLIProxyAPI)，一手；60.7k★；MIT）。repo 頁沒有寫服務條款的警告。
   - claude-relay-service：多帳號輪替的自架中轉。README 寫「使用本项目可能违反Anthropic的服务条款」。它也公告 v1.1.248 以前有管理員認證繞過漏洞（[repo](https://github.com/Wei-Shaw/claude-relay-service)，一手；12.9k★；MIT）。
4. **改寫 context 的 proxy**
   - Headroom：壓縮工具輸出與對話。`headroom wrap` 啟動本機 proxy 再執行 Claude Code、Codex、Copilot CLI 等（[README](https://raw.githubusercontent.com/headroomlabs-ai/headroom/main/README.md)，只見搜尋摘要）。
   - Headroom 自報省 60–95% token。一篇第三方分析引用它自己的 telemetry，壓縮中位數 4.8%、平均 11.3%（[Medium](https://medium.com/@creativeaininja/headroom-can-cut-agent-context-by-up-to-95-heres-where-that-number-actually-holds-24a04ebf54dc)，第三方，只見搜尋摘要）。
   - Supermemory Memory Router：OpenAI 相容的 proxy，取出相關記憶附加到 prompt（[docs](https://supermemory.ai/docs/memory-router/overview)，只見搜尋摘要）。沒找到它用在 coding agent 的文件。
   - `shtratos/claude-code-memory-proxy`：只針對 Claude Code 的記憶工具（[repo](https://github.com/shtratos/claude-code-memory-proxy)，只見搜尋摘要）。

**取捨（事實）**

- gateway 看得到所有 prompt 與程式碼。中文社群的「中转站」討論串直接提到金鑰外洩的責任問題（§3.2）。
- 沒有找到「同時為四個工具注入記憶」的 proxy。
- Anthropic 不支援經 gateway 跑非 Claude 模型。子類型 3 的「同一段對話換成 Codex 模型」做法，落在這個範圍之外（本節表格下方、§3.2）。
- 子類型 3 依賴訂閱登入。有實務者因服務條款把 Antigravity 排除在外（§3.2）。
- gateway 停機時，經過它的所有 agent 一起停（§3.2 的 Zenn 實例）。

### 2.2 N2 git 原生的 session 紀錄與歸因

**定義**：用 git 自己的機制（refs、notes、commit trailer）保存 agent 的 prompt、transcript 或「哪段程式碼來自 AI」。push 之後，整個團隊都拿得到。

**代表**

| 項目 | 存放位置 | 涵蓋的 agent | 讀回 agent 的方式 | 來源 |
|---|---|---|---|---|
| Entire CLI | `refs/entire/checkpoints/…`；commit 加 `Entire-Checkpoint` trailer；不在你的 branch 加 commit | Claude Code、Codex、Cursor、Copilot CLI、OpenCode、Antigravity、Factory AI Droid、Pi | `entire session resume <branch>` 恢復 branch 的 session | [README](https://raw.githubusercontent.com/entireio/cli/main/README.md)（一手；MIT） |
| Agent Note | `refs/notes/agentnote`；暫存於 `.git/agentnote/` | Claude Code（Full）、Codex、Cursor、Gemini CLI（Preview） | `agent-note why <file:line>`；附一個 Agent Skill | [repo](https://github.com/wasabeef/AgentNote)（一手；19★；MIT） |
| Selvedge | 本機 SQLite，類似 `git blame` 的「為什麼」紀錄 | 文件有 Agent Trace 對接說明 | — | [清單描述](https://raw.githubusercontent.com/hesreallyhim/awesome-claude-code/HEAD/README.md)、[interop 文件](https://raw.githubusercontent.com/masondelan/selvedge/main/docs/agent-trace-interop.md)（只見搜尋摘要） |
| git-memento、CommitLore、Saga、memgit | git notes、trailer 或 git 內的 Markdown | 多數寫 Claude Code 與 Codex | — | 只見搜尋摘要（[CommitLore](https://mcpservers.org/servers/monglong0214/commitlore)、[memgit](https://pypi.org/project/memgit/0.8.0/)） |

- Entire 的隱私說明（一手，同上）：
  - 「Session transcripts are pushed to your Git remote」。公開 repo 等於公開 transcript。
  - secret 遮蔽是「best effort」。
  - 可以用 `--checkpoint-remote` 指向另一個私有 repo，或用 `--skip-push-sessions` 不上傳。
- Thoughtworks Radar Vol 35（2026-11）把 Entire CLI 列 Assess。一個團隊用它分享 session，學同事怎麼下 prompt。有開發者對「任何有 repo 權限的人都讀得到」感到不舒服。雷達建議只在「strong culture of trust」的團隊試（[Radar](https://www.thoughtworks.com/en-au/radar/tools/entire-cli)，第三方）。

**Agent Trace（歸因格式）**

- Cursor 提出的中立 JSON 格式，把程式碼範圍連到產生它的對話。貢獻者分 human、AI、mixed、unknown（[InfoQ](https://www.infoq.com/news/2026/02/agent-trace-cursor)，第三方，只見搜尋摘要）。
- 網站寫：版本 0.1.0，狀態 RFC，日期 2026-01（[agent-trace.dev](https://agent-trace.dev/)，一手，12-17 補查）。
- 網站原文：「This spec intentionally does not define how traces are stored」。它舉的存放選項有本機檔、git notes、資料庫（同上）。
- 網站列出協助制定的夥伴：Amp、Amplitude、Cline、Cloudflare、Cognition、git-ai、Jules、OpenCode、Tapes、Vercel。網站沒有說哪些已經實作（同上）。
- Cognition 在 2026-01-29 宣布支持（[Cognition](https://cognition.ai/blog/agent-trace)，一手，只見搜尋摘要）。Thoughtworks 在 2026-04 把它列 Assess（[Radar](https://www.thoughtworks.com/radar/platforms/agent-trace)，第三方，只見搜尋摘要）。
- 網站連到 `github.com/cursor/agent-trace`。這個網址在 2026-12-14 與 12-19 都回 404。原因沒有查明。

**解決的問題**：程式碼「為什麼這樣改」、團隊共享 session、事後稽核。它不處理指令與 skills 的同步。**到四個工具**：靠各 agent 的 hooks。Entire 的清單含 Copilot CLI 與 Antigravity。Agent Note 沒有列 `agy` 與 Copilot CLI。

### 2.3 N3 帶 lockfile 的 agent 套件管理

**定義**：像 npm 一樣，用一份 manifest 宣告要裝哪些 skills、指令、MCP、hooks，再用 lockfile 固定版本。

**APM（Agent Package Manager）**

- repo 自述「dependency manager for the agent supply chain」。程式碼 Apache-2.0，文件 CC-BY-4.0（[repo](https://github.com/microsoft/apm)，一手；4.6k★，2026-12-14）。一個套件可含「skills, instructions, prompts, agents, hooks, plugins and MCP servers」（同上）。
- README 列的目標：GitHub Copilot、Claude Code、Grok Build、Cursor、OpenCode、Codex、Gemini CLI、Windsurf、Kiro、Pi。沒有列 Antigravity（同上）。README 只描述專案層安裝（`apm.yml`、`apm.lock.yaml`）。沒有提到使用者層安裝（同上）。
- 一位使用者說：lockfile 把每個相依固定到 commit SHA；生成的各工具資料夾不進版控，由 `apm install` 重建（[dev.to](https://dev.to/dantederuwe/how-i-set-up-shared-agent-config-for-our-team-with-apm-3ncb)，第三方；5 月 8 日，頁面沒有寫年份）。

**OpenAPM v0.1（規格）**

- 狀態是 editor's Working Draft。0.x 沒有向後相容保證。可見的日期只有 amendment 0.1.61，2026-11-19 採用（[spec](https://microsoft.github.io/apm/specs/openapm-v01/)，一手）。
- 範圍：manifest、lockfile、相依解析、政策檔 `apm-policy.yml`、primitive 型別與部署矩陣。registry 的線上協定「not normative in v0.1」，留給 v0.2（同上）。
- 標準 target 名稱含 `copilot`、`claude`、`cursor`、`codex`、`gemini`、`antigravity`、`opencode`、`agent-skills`（同上）。README 與規格的 target 清單不一致：規格有 `antigravity`，README 沒有。

**周邊**

- JFrog Artifactory 的「Agent Packages Repositories」：私有 registry，套件是遵循 APM protocol 的 `.zip`，需 APM 0.23.0 以上（[docs](https://docs.jfrog.com/artifactory/docs/agent-packages-repositories)，一手；頁面更新 2026-11-09）。
- Renovate 有 `apm` manager（[docs](https://docs.renovatebot.com/modules/manager/apm/)，只見搜尋摘要）。
- Thoughtworks Radar Vol 35 列 Trial。它提到 lockfile 記錄 content hash 與來源、可匯出 CycloneDX 與 SPDX 的 SBOM、會掃描隱藏 Unicode。原文說作者團隊「use it to publish versioned skills from a central repository」，並說它仍是 pre-1.0（[Radar](https://www.thoughtworks.com/radar/tools/summary/agent-package-manager)，第三方）。

**和 `06`、`13` 的差別**：`06` 的產生器把一份來源投射到各工具，沒有相依解析與 lockfile。`13` §5.2 的 registry 是發布端。APM 是安裝端，可以接 git repo、marketplace 或 JFrog。

### 2.4 N4 跨工具的組織政策派送

**定義**：管理員從中央對開發者的機器下發設定。開發者不能覆寫。內容包括允許的 MCP、模型、skills、指令。

**四個工具的管理員層**

| 工具 | 機制 | 來源 |
|---|---|---|
| Claude Code | managed settings（含 `managedMcpServers`、`claudeMd`、`allowedProviders`）；可用檔案、MDM 或 server-managed settings 派送 | `01`；[Other LLM gateways](https://code.claude.com/docs/en/llm-gateway)（一手，12-17 補查） |
| Codex CLI | `requirements.toml`、`managed_config.toml`、MDM | `02` |
| Copilot CLI | enterprise managed settings：放在企業內某個 org 的 `.github-private` repo 的 `copilot/managed-settings.json`；也可用 MDM 或本機檔案 | [how-to](https://docs.github.com/en/enterprise-cloud@latest/copilot/how-tos/administer-copilot/manage-for-enterprise/manage-agents/configure-enterprise-managed-settings)、[reference](https://docs.github.com/en/copilot/reference/enterprise-administrators/enterprise-managed-settings)（一手，12-17／12-19 補查） |
| `agy` | 管理主控台設定；加上 `admin_settings.json`（macOS `/Library/Application Support/Antigravity/`、Linux `/etc/antigravity/`、Windows `%ProgramData%\Antigravity\`），可用 MDM 部署 | [Gemini Enterprise：AI developer tools settings](https://docs.cloud.google.com/gemini/enterprise/docs/ai-developer-tools-settings)（一手，12-19 補查） |

- **Copilot**（一手，同上）：
  - server-managed 的設定約一小時內生效。重啟 client 或重新登入會立即更新。
  - 列出的鍵有 `allowedMcpServers`、`deniedMcpServers`、`model`、`enabledPlugins`、`extraKnownMarketplaces`、`strictKnownMarketplaces`。reference 頁可見的部分沒有提到 custom instructions。
  - `strictPluginOnlyCustomization` 可以要求 skills、hooks、agents、MCP server 只能來自合格的 plugin 或 managed settings。
  - 執行這些設定的 client 是 Copilot CLI、VS Code、GitHub Copilot app。部分鍵有最低版本，例如 `sandbox` 需要 Copilot CLI 1.0.93 以上。
  - MCP allowlist 的 changelog 是 2026-08-06（[changelog](https://github.blog/changelog/2026-08-06-mcp-allowlists-in-enterprise-managed-settings)，只見搜尋摘要）。registry 型 allowlist 在 2026-04-16 進入 public preview（[changelog](https://github.blog/changelog/2026-04-16-copilot-cli-supports-custom-registry-based-mcp-allowlists/)，只見搜尋摘要）。
- **`agy`**（一手，同上）：
  - 主控台可以設：模型 allowlist（預設關閉第三方 Anthropic 模型）、MCP server 開關與 allowlist JSON、agent plugins 與 plugin marketplace 的開關、`/boost` 與 `/teamwork` 的開關。
  - plugin 開關的原文：「Controls whether Antigravity can load and run agent plugins, including their MCP servers, skills, and hooks」。需要 app 2.36.0 或 CLI 1.5.16 以上。
  - 原文：「Antigravity reads the `pluginControls` object only from the administrator-owned `admin_settings.json` file」。這頁只記載 `pluginControls`。檔案格式錯誤會擋住登入。已登入 Gemini Enterprise 的使用者，以主控台的政策為準。
  - Portkey 的文件另列 `gateway` 區塊，並說 `admin_settings.json` 的優先序高於 `~/.antigravity/settings.json`（[Portkey](https://portkey.ai/docs/aigw/integrations/libraries/antigravity)，第三方）。Antigravity 自己的設定頁說 CLI 設定在 `~/.gemini/antigravity-cli/settings.json`（[settings](https://antigravity.google/docs/settings.md)，一手）。兩個路徑不一致。

**跨工具的派送**

- Databricks Unity Gateway「Managed Configuration」（Beta）：管理員在一處設定模型、MCP server、shared skills。開發者用 `ug configure` 套用；受管裝置用 `ug configure --global`（[docs](https://docs.databricks.com/aws/en/ai-gateway/govern-coding-agents)，一手；頁面更新 2026-12-08）。
  - 支援 Claude Code、Codex、GitHub Copilot。Copilot 的一個項目同時設定 Copilot CLI 與 VS Code。
  - 「agent-native managed settings」只支援 Claude Code 與 Codex：「Other agents do not support this field」。
  - 頁面沒有提到指令檔，也沒有提到 `agy`。
- APM 的 `apm-policy.yml` 是唯一找到的跨工具政策檔格式（§2.3）。
- Portkey 的部落格與 Tencent 的 `teamai-cli` 也談團隊派送（[Portkey blog](https://portkey.ai/blog/platfrom-guide-to-coding-agents/)、[teamai-cli](https://raw.githubusercontent.com/Tencent/teamai-cli/main/docs/usage-guide.md)，只見搜尋摘要）。

**事實**：四家的政策檔名稱、位置、格式都不同。沒有找到跨廠商的政策標準。

### 2.5 N5 聊天產品的記憶層

**定義**：瀏覽器擴充或產品的匯入功能，在 ChatGPT、Claude、Gemini 等聊天介面之間搬個人記憶。

- OpenMemory Chrome 擴充（Mem0）：支援 Claude、ChatGPT、Perplexity、Grok、Gemini。Claude 要手動觸發，其他自動套用。頁面說「works entirely in the browser, no server needed」，但又說和 OpenMemory dashboard 整合（[blog](https://mem0.ai/blog/introducing-the-openmemory-chrome-extension)，一手；byline 2025-06-23，更新 2026-08-25）。
- LLMemory（備份與搜尋聊天，2026-07-06 更新）、NCM Memory Plugin、RememberMyContext：只見商店頁面（[LLMemory](https://addons.mozilla.org/en-US/firefox/addon/llmemory/)、[NCM](https://addons.mozilla.org/addon/ncm-memory-plugin/)、[RememberMyContext](https://chromewebstore.google.com/detail/remembermycontext/nbejjpdcfohobpanabandnpaldklgjfn)，只見搜尋摘要）。
- Claude 的記憶匯入約在 2026-03-02 推出。做法是複製一段 prompt 到別家產品，再把輸出貼回來（[MacRumors](https://macrumors.com/2026/03/02/anthropic-memory-import-tool/)，第三方，只見搜尋摘要）。
- ChatGPT 桌面 app 從 Claude Code 匯入並自動更新，已記在 `14` §3.3。

**到四個工具**：都沒有。這些擴充只作用在瀏覽器裡的聊天頁面。四個 CLI 都不讀它們的資料。

### 2.6 N6 交換格式與規格草案

`05` 已記錄 MCP `2026-07-28`、Skills over MCP、AAIF 接手四個標準。`05` 也說記憶沒有標準。下表只列 `05` 沒有的項目。

| 名稱 | 內容 | 狀態與日期 | 提到 coding agent 或 MCP？ | 來源 |
|---|---|---|---|---|
| MacPaw Portable Memory | `.mem` bundle；位元組可重現的序列化、可攜的刪除墓碑、選用 Ed25519 簽章；有 mem0、ChatGPT、Claude 記憶的匯入 adapter | 標準提案預印本，2026-07-06；作者自述「not yet independently implemented, neutrally governed, widely adopted」 | 沒有 | [論文頁](https://research.macpaw.com/publications/portable-memory)（一手）；實作 [Python](https://github.com/MacPaw/portable-memory)、[Swift](https://github.com/MacPaw/portable-memory-swift)（MIT） |
| IETF `draft-vu-aimem-bundle-00` | JSON 記憶包，8 種記憶型別（fact、preference、decision 等）；選用 COSE 簽章 | 個人提交，2026-06-14；「not endorsed by the IETF」；2026-12-16 到期；只有 -00 | 沒有 | [datatracker](https://datatracker.ietf.org/doc/html/draft-vu-aimem-bundle-00)（一手） |
| W3C AI Agent Memory Interoperability CG | 互通 profile、使用情境、一致性測試；不重寫協定 | 章程 v1.0 於 2026-06-19 採用；產出是 Community Group Report，不是 W3C 標準 | MCP 只出現在「不在範圍」 | [章程](https://www.w3.org/community/ai-agent-memory-interop/2026/07/16/charter-ai-agent-memory-interoperability-community-group-v1-0/)（一手） |
| `draft-saihm-memory-protocol` | W3C CG 所依據的協定草案 | IETF Independent Submission | 未讀原文 | 同上章程 |
| ATIF（Agent Trajectory Interchange Format） | agent 對話與工具呼叫的 JSON trajectory | Harbor 的 RFC 0001；狀態 Active；「v1.8 (Current)」；日期 2026-04；v1.7 由 NVIDIA 人員貢獻 | 比較表列了「Gemini-CLI Trajectory」；沒有描述從各工具紀錄轉換的工具。NVIDIA NeMo Relay 可匯出 coding-agent turn | [RFC](https://github.com/harbor-framework/harbor/blob/main/rfcs/0001-trajectory-format.md)（一手，12-19 補查）；[NeMo Relay](https://docs.nvidia.com/nemo/relay/v0.11.1/configure-plugins/observability/atif.md)（只見搜尋摘要） |
| Agent Trace | 程式碼範圍的 AI 歸因 | v0.1.0 RFC，2026-01 | 見 §2.2 | §2.2 |
| OpenAPM v0.1 | agent 套件的 manifest、lockfile、政策 | Working Draft；amendment 2026-11-19 | target 含四家 | §2.3 |
| 〈Towards Portable Specification of the Agent Harness〉 | 把 harness 拆成 8 個元件的可攜規格框架 | arXiv 2610.40917，2026-10-29 | 摘要沒有點名產品 | [arXiv](https://arxiv.org/abs/2610.40917)（一手，論文） |

- 三份記憶草案的關係：W3C 章程沒有說會採用 MacPaw 或 AIMEM 的格式（同上）。沒有證據顯示四個目標工具實作了上表任何一項。

### 2.7 清單逐項的結果

| 原始清單的項目 | 結果 | 位置 |
|---|---|---|
| proxy 或 gateway 注入、記錄 context | 確認存在。記錄普遍；注入只有少數，且沒有涵蓋四個工具的 | N1 |
| wrapper 或 meta-agent | 確認存在。已有研究檔 | F15（`08`、`14`）；新例見 §1.1 |
| dotfile、套件管理、devcontainer | dotfile 已有；套件管理是新家族；devcontainer 只見安裝 CLI | F3、N3 |
| context compiler 與 prompt packer | 確認存在。已有研究檔 | F9（`11` 家族 e） |
| 共用 transcript 與跨 agent 搜尋 | 確認存在。已有研究檔；新例多 | F14 |
| git 原生（commit、notes、PR、branch） | 確認存在。新家族 | N2 |
| issue tracker 當 context | 確認存在。已有研究檔；實務者回報見 §3 | F11 |
| 團隊與組織的政策派送 | 確認存在。新家族。四家各有管理員層，沒有共通格式 | N4 |
| 語音或瀏覽器擴充的記憶 | 瀏覽器擴充確認存在，但不到達四個工具；語音沒找到 | N5 |
| 2026 年中以後的新標準與提案 | 確認存在。都是草案或社群 RFC，沒有標準組織採納 | N6 |
| 其他 | 「配額用完換工具」是實務者換 agent 的常見理由；「context profiling」被 Thoughtworks 列 Assess | §3.2；[Radar](https://www.thoughtworks.com/radar/techniques/summary/context-profiling)（第三方） |

- 語音：Antigravity 在 2026-11-06 發表 voice mode（[blog 索引](https://antigravity.google/blog)，一手）。Zenn 上有 Codex voice mode 的文章（[pirakansa](https://zenn.dev/pirakansa/articles/ea8d49e7c05303)，第三方，只讀標題）。兩者都是輸入方式，沒看到記憶功能。

### 2.8 2026 下半年的廠商一手文章

| 廠商 | 文章 | 日期 | 和本題的關係 |
|---|---|---|---|
| Anthropic | 〈The components of agent memory〉 | 2026-11-06 | 記憶分層：transcript、筆記、wiki 等表示、每次載入的 context；「dreaming」離線整理。記憶以檔案存放。沒有談跨工具可攜（[文章](https://www.anthropic.com/research/components-of-agent-memory)，一手） |
| OpenAI | 〈Rethinking skills and prompts for GPT-6 Astra〉 | 頁面沒有日期 | skill 描述要短；`AGENTS.md` 改成「依任務指向文件」；repo 指令也會被「agents running other models」讀到（[文章](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra)，一手） |
| GitHub | MCP allowlists in enterprise managed settings | 2026-08-06 | 見 N4 |
| Google | Antigravity 部落格 2026-07 到 12 月的 24 篇 | — | 標題沒有一篇談 context、記憶、`AGENTS.md` 或從別家匯入；有 Plugin Marketplace（2026-10-29）、custom agents（2026-08-12）、Gemini Enterprise（2026-08-20）（[blog](https://antigravity.google/blog)，一手） |

- Anthropic 文章的數字：CL-Bench 資料庫任務的平均 reward，Opus 5.5 從 0.655（無記憶）到 0.838（有記憶）。350,000 檔的語料上，wiki 單獨回答的達標比例在 128 次 dreaming 後從 13% 到 48%（同上）。同一篇說 Claude Code 的 auto memory 每次只載入 `MEMORY.md` 前 200 行或 25 KB（同上）。

## 3. 實務者的回報（第三方）

本節都是第三方。日期是文章或留言的發布日。

### 3.1 調查數字

- **Stack Overflow 2026 開發者調查**（一手，調查發布者的資料頁）
  - 題目：「Have you used any of the following coding agents or assistants in the past year?」，回答 12,255 人。
  - Claude Code 65.5%、GitHub Copilot 58.7%、OpenAI Codex 29.5%、Cursor 25.5%、Google Antigravity 16.0%（[資料頁](https://survey.stackoverflow.co/2026/ai/data/ai-code-agent)）。
  - 可以複選：Claude Code 與 Copilot 兩項人數相加已超過總人數（同上）。頁面沒有公布每人用幾個工具。
- **Stack Overflow 2026 年 4 月 Pulse 調查**（一手，1,100 人）
  - 69% 用單一 agent，17% 用多個分工的 agent，16% 用多個重疊或協調的 agent。68% 偏好可預期的單一 agent 配置（[部落格，2026-05-27](https://stackoverflow.blog/2026/05/27/agents-on-a-leash-agentic-ai-remains-mostly-monitored-at-work/)）。這裡的「多個 agent」沒有區分是同一產品的 subagent，還是不同廠商的工具。
  - 記憶層工具的使用率：LangMem 41%、Mem0 30%、Graphiti 19%（同上）。
- JetBrains 的工作場合使用率（Claude Code 39%、Copilot 21%、Codex 16%）只見搜尋摘要，沒有開原頁。

### 3.2 具體配置

**專案層：`AGENTS.md` 加 `.agents/skills/`**

- **jayt（Zenn，2026-12-06）**：每個專案自成一體。只放 `AGENTS.md`，不放任何 `CLAUDE.md`。`.agents/skills/` 每個 skill 是獨立 git repo。`.claude/skills` 是指向它的 symlink 或 Windows junction（[文章](https://zenn.dev/jayt/articles/claude-code-codex-project-folder)）。
  - 停用的東西：`CLAUDE.md` 系列、Claude Code plugin、複製的 skill 資料夾、claude.ai 同步的 skills。
  - 回報的問題：複本會分歧；junction 存絕對路徑，專案搬家要重連；放在子資料夾的 skill 兩個工具都找不到。
- **optimisuke（Zenn，2026-05-12）**：`CLAUDE.md` 只寫 `@AGENTS.md`。`.claude/skills`、`.codex/skills`、`.bob/skills` 都 symlink 到 `.agents/skills`。作者說把同一個 skill 複製到多處「すぐ破綻します」（[文章](https://zenn.dev/optimisuke/articles/7c68a24a032b4d)）。
- **Ohmiya-Mizuki（Qiita，2026-10-07）**：`CLAUDE.md` 開頭 `@AGENTS.md`。Claude Code 呼叫 Codex 用 `openai/codex-plugin-cc`。文章提醒 `codex mcp-server` 已從官方文件移除，舊教學會失敗（[文章](https://qiita.com/Ohmiya-Mizuki/items/499458f72be309cac704)）。
- **holidai（Zenn，2026-12-13；12-19 補查）**：一份 `AGENTS.md` 給 Codex、Grok Build、Claude Code、GitHub Copilot、Gemini CLI 五個工具。不用 symlink，只用 `@AGENTS.md` 與設定。文章沒有提到 Antigravity（[文章](https://zenn.dev/holidai/articles/5db735f5cb4748)）。
  - Copilot：雲端 agent、Copilot CLI、VS Code Chat 讀 `AGENTS.md`；GitHub.com 上的 Copilot Chat 不讀，要另放 `.github/copilot-instructions.md`。
  - Gemini CLI 要在 `settings.json` 加 `"context": { "fileName": ["AGENTS.md", "GEMINI.md"] }`。
- **quantiya（Zenn，2026-12-16；12-19 補查）**：停止讓 agent 直接改使用者的工作目錄。改成每個工作單位一份可丟棄的專案複本；Codex CLI 審查 Claude Code 的 diff；在新複本整合並跑測試後才套用。點名的 agent 是 Claude Code、Codex CLI、Antigravity（[文章](https://zenn.dev/quantiya/articles/220a0c46d0dbc3)）。
  - 之前遇到的問題：agent 互相覆蓋未 commit 的修改；配額在重構中途用完；交接時要手動把部分終端機輸出貼到另一個工具。
  - 現在卡住或額度用完時，用交接筆記把請求與歷史交給另一個 agent，從新複本開始。

**Antigravity 的使用者（12-19 補查）**

- **rejasupotaro（Zenn，2026-12-14）**：把 Antigravity 當個人 harness。規則、plugin、排程工作的範本放在 git repo，再連結到 `~/.gemini/`，不手改該目錄（[文章](https://zenn.dev/rejasupotaro/articles/e7c36e81ad799c)）。
  - 停用 5 個沒用到的 plugin（共 60 個 skill）後，plugin 的啟動 metadata 少了約 76.6%。文章沒有提到和其他三個工具併用。
- **MI-1222（Zenn，2026-12-18）**：3,000 行的 `docs/` 失控。AI 因 context 壓力漏看指示，也被過時的內容帶偏（[文章](https://zenn.dev/mi_1222/articles/202612-agent-knowledge)）。
  - 改成一個獨立的私有 git repo `.agent-knowledge/`，clone 在每個專案內，用 global gitignore 藏起來。
  - `main` 放通用知識，每個專案一條 branch 收集一手失敗。知識經 `import-from/*`、`export-to/*` 兩個方向流動。
  - 入口是 `AGENTS.md`，`CLAUDE.md` 是 symlink。點名 Claude Code 與 Antigravity。人負責決定「何を汎化するか」。
- **V2EX（2026-12-14）**：有人說若模型表現穩定，就不用「agy 和 codex 之前来回折腾」（原文用字）（[討論串](https://www.v2ex.com/t/1264497)，只讀節點列表的摘要）。

**使用者層：dotfile 式的設定 repo**

- **HN〈Ask HN: How do you manage skills files?〉（2026-09-06，320 分，299 則留言）**（[討論串](https://news.ycombinator.com/item?id=49589914)）
  - ssivark：用 guix home 把一份 skills 連到 Codex、pi、Antigravity、Claude Code 等。說這做法「more annoying for other features」。
  - yokuze：個人 config repo 加 `aix` 工具，同步 Claude、Codex、OpenCode（[留言](https://news.ycombinator.com/item?id=49601053)）。
  - jve：把自製 skills 包成 plugin，把同一個 git repo 加成 Codex 與 Claude 的 marketplace，避開 symlink。ryandsilva 用 skillshare；FailMore 用 vercel-labs/skills。
  - veb：「when I put Codex into the mix it became a bit of a hassle」。
  - 對 skills 本身的抱怨：bensyverson 覺得 skill 的遵循度低於 `AGENTS.md`；70rd 說 skills「clutter your context」；theahura 說「99.99% of skills out there are so bad」。

**issue 或 ticket 當交接載體**

- **bull（Zenn，2026-12-14）**：共用規則放 `AGENTS.md`，約 50 行 YAML。每個任務的進度與改變方向的理由寫進 GitHub Issues。交接時給：issue、起始 commit、檔案範圍、完成檢查（[文章](https://zenn.dev/bull/articles/ai-dev-environment-2026)）。
  - 停用 repo 內的規格文件。理由：過時的規格讓另一個 agent 把現行程式碼改回舊方針。
  - 依每週配額重置時間，決定一週內先用哪個工具。
- **J niwacis（Zenn，2026-12-14）**：Claude Code 與 Codex 各一個 session，共用 Linear 的狀態定義。一個 orchestrator session 每 30 分鐘查 Linear，通知被指派的 agent（[文章](https://zenn.dev/yrd/articles/7039e9b16bad70)）。
  - 155 個 issue 中，至少 134 個由 agent 建立。作者說這保存的是紀錄，不是 agent 的記憶。
  - 問題：同一台機器的 session 共用一個 Linear 帳號，身分分不開；通知最多延遲 30 分鐘；Codex 沒有通知機制，要人提醒它去看。

**配額用完時換後端（N1 的實例）**

- **Kaz.H（Zenn，2026-12-11）**：自寫約 250 行的本機 relay，Claude Code 的 `ANTHROPIC_BASE_URL` 指向它。名稱以 `claude-codex-*` 開頭的模型轉給 CLIProxyAPI，用 ChatGPT 的 Codex 登入（[文章](https://zenn.dev/kaz_hira/articles/claude-code-model-add-codex)）。
  - 「枠が尽きたら」在同一段對話裡用 `/model` 切到 Codex。
  - 作者寫「公式に保証された方法ではない」。他依 Antigravity 條款第 6 節，把 Antigravity 排除在外。relay 停機時，Claude 本身的流量也會停。
- **V2EX「开中转站需要具备哪些能力？」（2026-12-14）**：討論轉售模型 API 的中轉站（[討論串](https://www.v2ex.com/t/1264543)）。
  - walterggg：「客户密钥被泄露了谁负责」。
  - f5a599：「不掺水赚什么钱」，指中轉站可能偷換便宜模型。

**記憶**

- **arnolfjp（Zenn，2026-12-14）**：自製 N3MemoryCore，給 Claude Code 與 Codex。結論是擷取要用 hooks，不能只靠 MCP，因為 MCP 工具要模型決定才會被呼叫（[文章](https://zenn.dev/arnolfjp/articles/8d50244c426846)）。限制：每回合注入記憶會增加 context；Codex 的 hooks 要使用者先信任才執行；回想出來的記憶會送到模型供應商。
- **hwaun_dev_open（Zenn，2026-09-07）**：手寫的 `CLAUDE.md` 規則在測試專案產生 0 筆筆記。原因是觸發條件「session 結束時」agent 觀察不到（[文章](https://zenn.dev/hwaun_dev_open/articles/agents-md-does-it-work)）。
- **V2EX l5mem（2026-12-14）**：作者發表一個 Go 加 SQLite 的多 agent 共用記憶引擎，支援 MCP 與任務佇列。屬於 F7，是作者自我介紹（[討論串](https://www.v2ex.com/t/1264673)）。
- **V2EX「从 Claude Code 迁移到其他 Hermes，哪个比较好？」（2026-11-16；12-19 補查）**：樓主失去 Claude 帳號後想換 harness，擔心「迁移一次挺折腾的，还得迁移记忆」（[討論串](https://www.v2ex.com/t/1257474)）。
  - 有回覆建議自架 Hindsight 當任何 agent 都能接的記憶層；另一位用 DeepSeek 模型抽出 Claude Code 的 session 與專案記憶，匯入 Hindsight。
  - 有回覆不用 harness 的記憶功能，理由是黑盒。他把專案知識寫成文件，並在每個專案的 `agents.md` 規定只用專案文件。
  - 提到的去處：Pi、OpenCode、Codex、Antigravity。沒有人提 Copilot。
  - 抱怨：Claude Code 要求 Claude 風格的模型名稱，接多家供應商要做名稱對應。
- **matsuho（Zenn，2026-12-11；12-19 補查）**：用 Codex 讀 ChatGPT 與 Codex 的聊天歷史，找出重複的請求，做成 JSON 範本加 `SKILL.md`（[文章](https://zenn.dev/nttdata_tech/articles/6f1f0d829575e3)）。三類候選只做成一類，節省的時間沒有量測。

**session 轉移工具的爭論（12-19 補查）**

- Skillsync 的 Launch HN（2026-09-17）留言（[討論串](https://news.ycombinator.com/item?id=49743049)）：
  - pjm331 認為用 Markdown 工作日誌就能同步。創辦人回應：日誌只反映當時 prompt 問到的內容。
  - mmykola87 只傳決策與未解問題：「What's needed is a message, not a copy.」
  - Ishwar170695 問跨 agent 轉換時，reasoning 區塊與 tool-call ID 會不會被丟掉，cache 能不能保持有效。

**團隊經驗（顧問公司的技術雷達，Vol 35，2026-11）**

- Agent instruction bloat 列 Caution：指令會「long, contradictory and stale」。建議改成 hooks 或檢查、每個新模型重新評估（[Radar](https://www.thoughtworks.com/radar/techniques/summary/agent-instruction-bloat)）。
- Agent-maintained knowledge bases 列 Trial，但說生成的知識會漂移，需要人力維護（[Radar](https://www.thoughtworks.com/radar/techniques/summary/agent-maintained-knowledge-bases)）。
- Entire CLI（Assess）與 APM（Trial）見 §2.2、§2.3。

### 3.3 回報裡重複出現的事

| 事項 | 出處 |
|---|---|
| skill 複本會漂移，改用連結或 plugin | jayt、optimisuke、HN（picklenerd、jve） |
| skill 太多會佔 context、遵循度低 | HN（mpalmer、70rd、bensyverson）、Thoughtworks |
| Claude Code 有 `CLAUDE.md` 就不讀 `AGENTS.md` | jayt、Ohmiya-Mizuki；`09` 已實測 |
| 依配額換工具 | bull、Kaz.H、quantiya、[nariyuki_pdm（只讀標題）](https://zenn.dev/nariyuki_pdm/articles/5ebe03a58a5179) |
| 用 issue 而不是 repo 文件記錄進度 | bull、J niwacis |
| 大型 repo 文件失控或過時 | bull（規格文件）、MI-1222（3,000 行 `docs/`）、Thoughtworks |
| 換 harness 時記憶難搬，改用外部記憶層或專案文件 | V2EX（2026-11-16） |
| 停用的東西 | `CLAUDE.md`、Claude plugin（jayt）；repo 規格文件（bull）；agent 直接改工作目錄（quantiya）；沒用到的 plugin（rejasupotaro） |
| Copilot CLI 與 `agy` 很少出現 | Copilot CLI 只在 holidai 出現，且只談讀 `AGENTS.md`。`agy` 出現在 ssivark、quantiya、MI-1222、rejasupotaro、V2EX，但沒有人寫出它和其他工具共用 skills 或記憶的細節 |

## 4. 這份全景留下的開放問題

1. 有沒有 proxy 能在四個工具的模型流量上一致地注入或擷取 context？目前找到的都只涵蓋部分工具。
2. 用訂閱登入經 proxy 轉給別的 harness，各廠商條款怎麼看？實務者自己也說無法判斷。
3. git 原生的 transcript（Entire、Agent Note）如果 push 到共用 remote，secret 遮蔽的實際漏網率是多少？Entire 只說「best effort」。
4. Agent Trace 的 GitHub repo 為何 404？規格還有沒有人維護？
5. OpenAPM 的 `antigravity` target 實際部署到哪些路徑？README 為何沒有列它？
6. APM 能不能管理使用者層（全域）的設定？README 沒有寫。
7. `agy` 的 `admin_settings.json` 除了 `pluginControls`，還支援哪些鍵？Portkey 寫的 `gateway` 區塊沒有出現在 Google 的文件。
8. Copilot CLI 的 BYOK 為何在兩頁官方文件寫成兩種設定方式（環境變數與 `providers.json`）？兩者能否並用？
9. 三份記憶交換草案會不會收斂？有沒有任何 coding agent 打算實作？
10. 四個工具有沒有任何一個原生輸出 ATIF 或 Agent Trace？
11. Stack Overflow 的 Pulse 調查中「多個 agent」指的是什麼？主調查為何沒有公布每人使用的工具數？
12. 實務者回報多半只談 Claude Code 與 Codex。`agy` 與 Copilot CLI 的使用者怎麼處理跨工具 context？
13. Skillsync 這類「完整 transcript 轉換」和「只傳決策與未解問題」的交接，哪一種保留的資訊對下一個 agent 有用？目前只有討論串裡的意見。

## 對既有研究檔的更正

沒有。

以下是補充，不是更正：

- `01`：沒有記錄 managed settings 的 `allowedProviders`（v2.1.285 以上），也沒有記錄 Anthropic 自架的 Claude apps gateway（§2.1）。
- `03`：沒有記錄 `agy` 的管理員設定。Google 的 Gemini Enterprise 文件記載 `admin_settings.json` 的 `pluginControls` 與主控台的模型、MCP、plugin 控制（§2.4）。
- `04`：BYOK 的環境變數（`COPILOT_PROVIDER_TYPE` 等）引自 about 頁，這頁在 12-19 仍有寫。但 BYOK how-to 頁改用 `providers.json` 與 `COPILOT_PROVIDERS_CONFIG`。兩頁官方文件寫法不同（§2.1）。
- `05`：說記憶沒有標準。這仍然成立，但 2026 年已有 3 份記憶交換草案（§2.6）。
- `08` B7：說 SpecStory 的 resume 指令只從搜尋看到。本次同樣只見搜尋摘要，但摘要顯示它的 CLI 文件列出 `specstory run antigravity`（§1.1）。仍未驗證。

## 未確認／待查

1. **搜尋額度**：2026-12-14 的 web search 額度在蒐集途中用完。之後的查證只靠直接開啟已知網址。
2. **只見搜尋摘要的項目**：Copilot BYOK 的 changelog（2026-04-10）、Copilot MCP allowlist 的 changelog、Headroom、Supermemory Memory Router、OpenClaw `coding-agent` skill、`litellm.agent()`、Sandbox Agent、SpecStory、git-memento、CommitLore、memgit、Cognition 公告、Agent Trace 的 Radar 條目、Renovate `apm` manager、Claude Code 的 server-managed settings 頁。
3. **Agent Trace**：網站寫 0.1.0 RFC。網站連到的 `github.com/cursor/agent-trace` 在 2026-12-14 與 12-19 都回 404。規格是否還有人維護不明。
4. **Entire**：公司與創辦人背景沒有一手來源。README 沒有寫預設使用哪個 branch，只提到「legacy branch storage」。
5. **`agy` 的管理員設定**：Google 文件只記載 `pluginControls`。`gateway` 區塊只見於 Portkey。使用者設定路徑在兩份文件中不一致。
6. **Claude apps gateway**：只讀了頁首的摘要。它記錄哪些內容（prompt 是否進入 telemetry）沒有讀到。
7. **繁體中文來源**：iThome、iT 邦幫忙、PTT 都回 403。本檔沒有台灣作者的實務文章。
8. **簡體中文來源**：只讀到 V2EX 的節點列表與四個討論串。掘金、知乎、linux.do 沒有讀到（linux.do 回 403）。
9. **HN 討論串的日期**：Skillsync 與 workweave/router 的日期取自 HN Algolia API 的 `created_at`。討論串頁面只顯示相對時間。
10. **JetBrains 調查**：數字只見搜尋摘要。
11. **Cloudflare 與 Vercel 的 AI Gateway**：都有 coding agent 的整合頁，沒有開啟。
12. **日期不明**：developers.openai.com 的 Codex 部落格頁面沒有顯示日期。APM 的 dev.to 文章只寫 5 月 8 日。
13. **devcontainer**：沒有找到 Codex、`agy`、Copilot CLI 的官方 devcontainer feature。沒有確認是否存在。

## 來源

### 策展清單（第三方）

- https://raw.githubusercontent.com/hesreallyhim/awesome-claude-code/HEAD/README.md
- https://github.com/Picrew/awesome-agent-harness
- https://github.com/LangGPT/awesome-claude-code

### N1 模型 API gateway 與 proxy

- 一手：https://antigravity.google/docs/cli/install 、https://antigravity.google/docs/settings.md 、https://docs.litellm.ai/docs/harness/gateway 、https://docs.langchain.com/langsmith/llm-gateway-coding-agents 、https://github.com/musistudio/claude-code-router 、https://github.com/router-for-me/CLIProxyAPI 、https://github.com/Wei-Shaw/claude-relay-service
- 一手，12-17／12-19 補查：https://code.claude.com/docs/en/llm-gateway 、https://code.claude.com/docs/en/claude-apps-gateway 、https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/use-byok-models 、https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli
- 一手，只見搜尋摘要：https://docs.litellm.ai/docs/harness 、https://github.blog/changelog/2026-04-10-copilot-cli-now-supports-byok-and-local-models/ 、https://raw.githubusercontent.com/headroomlabs-ai/headroom/main/README.md 、https://supermemory.ai/docs/memory-router/overview 、https://github.com/shtratos/claude-code-memory-proxy
- 第三方：https://portkey.ai/docs/aigw/integrations/libraries/antigravity 、https://docs.litellm.ai/docs/proxy/client_setup/codex_cli （12-19 補查）、https://www.thoughtworks.com/radar/platforms/summary/litellm 、https://www.thoughtworks.com/radar/platforms/summary/agentgateway 、https://dev.to/polar3130/using-gemini-cli-through-litellm-proxy-1627 、https://medium.com/@creativeaininja/headroom-can-cut-agent-context-by-up-to-95-heres-where-that-number-actually-holds-24a04ebf54dc 、https://news.ycombinator.com/item?id=48688700

### N2 git 原生

- 一手：https://raw.githubusercontent.com/entireio/cli/main/README.md 、https://github.com/wasabeef/AgentNote
- 一手，12-17 補查：https://agent-trace.dev/
- 一手，只見搜尋摘要：https://cognition.ai/blog/agent-trace
- 第三方：https://www.infoq.com/news/2026/02/agent-trace-cursor 、https://www.thoughtworks.com/en-au/radar/tools/entire-cli 、https://www.thoughtworks.com/radar/platforms/agent-trace 、https://raw.githubusercontent.com/masondelan/selvedge/main/docs/agent-trace-interop.md 、https://mcpservers.org/servers/monglong0214/commitlore 、https://pypi.org/project/memgit/0.8.0/

### N3 套件管理

- 一手：https://github.com/microsoft/apm 、https://microsoft.github.io/apm/specs/openapm-v01/ 、https://docs.jfrog.com/artifactory/docs/agent-packages-repositories
- 第三方：https://www.thoughtworks.com/radar/tools/summary/agent-package-manager 、https://dev.to/dantederuwe/how-i-set-up-shared-agent-config-for-our-team-with-apm-3ncb 、https://docs.renovatebot.com/modules/manager/apm/

### N4 組織政策

- 一手：https://docs.databricks.com/aws/en/ai-gateway/govern-coding-agents
- 一手，12-17／12-19 補查：https://docs.github.com/en/copilot/reference/enterprise-administrators/enterprise-managed-settings 、https://docs.github.com/en/enterprise-cloud@latest/copilot/how-tos/administer-copilot/manage-for-enterprise/manage-agents/configure-enterprise-managed-settings 、https://docs.cloud.google.com/gemini/enterprise/docs/ai-developer-tools-settings
- 一手，只見搜尋摘要：https://github.blog/changelog/2026-08-06-mcp-allowlists-in-enterprise-managed-settings 、https://github.blog/changelog/2026-04-16-copilot-cli-supports-custom-registry-based-mcp-allowlists/ 、https://code.claude.com/docs/pt/server-managed-settings
- 第三方，只見搜尋摘要：https://portkey.ai/blog/platfrom-guide-to-coding-agents/ 、https://raw.githubusercontent.com/Tencent/teamai-cli/main/docs/usage-guide.md

### N5 聊天產品的記憶層

- 一手：https://mem0.ai/blog/introducing-the-openmemory-chrome-extension
- 只見搜尋摘要：https://addons.mozilla.org/en-US/firefox/addon/llmemory/ 、https://addons.mozilla.org/addon/ncm-memory-plugin/ 、https://chromewebstore.google.com/detail/remembermycontext/nbejjpdcfohobpanabandnpaldklgjfn 、https://macrumors.com/2026/03/02/anthropic-memory-import-tool/

### N6 交換格式

- 一手：https://research.macpaw.com/publications/portable-memory 、https://github.com/MacPaw/portable-memory 、https://github.com/MacPaw/portable-memory-swift 、https://datatracker.ietf.org/doc/html/draft-vu-aimem-bundle-00 、https://www.w3.org/community/ai-agent-memory-interop/2026/07/16/charter-ai-agent-memory-interoperability-community-group-v1-0/ 、https://arxiv.org/abs/2610.40917 、https://github.com/harbor-framework/harbor/blob/main/rfcs/0001-trajectory-format.md
- 只見搜尋摘要：https://docs.nvidia.com/nemo/relay/v0.11.1/configure-plugins/observability/atif.md

### 既有家族的新例子

- 一手：https://raw.githubusercontent.com/nix-community/home-manager/master/modules/programs/claude-code/default.nix 、https://raw.githubusercontent.com/nix-community/home-manager/master/modules/programs/mcp.nix 、https://github.com/anthropics/devcontainer-features 、https://github.com/yamadashy/repomix 、https://github.com/automazeio/ccpm 、https://github.com/huggingface/funes 、https://github.com/BetaBots-LLC/callimachus
- 只見搜尋摘要：https://pypi.org/project/claude-context-compiler/ 、https://github.com/Barnett-Studios/cxpak 、https://docs.specstory.com/integrations/terminal-coding-agents 、https://raw.githubusercontent.com/openclaw/openclaw/main/skills/coding-agent/SKILL.md 、https://raw.githubusercontent.com/rivet-dev/sandbox-agent/main/README.md
- 第三方：https://www.thoughtworks.com/radar/tools/summary/agentsview 、https://news.ycombinator.com/item?id=49743049

### 廠商一手文章

- https://www.anthropic.com/research/components-of-agent-memory
- https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra
- https://developers.openai.com/blog/topic/codex
- https://antigravity.google/blog

### 調查

- 一手：https://survey.stackoverflow.co/2026/ai/data/ai-code-agent 、https://stackoverflow.blog/2026/05/27/agents-on-a-leash-agentic-ai-remains-mostly-monitored-at-work/

### 實務者（第三方）

- 日文：https://zenn.dev/jayt/articles/claude-code-codex-project-folder 、https://zenn.dev/optimisuke/articles/7c68a24a032b4d 、https://zenn.dev/bull/articles/ai-dev-environment-2026 、https://zenn.dev/yrd/articles/7039e9b16bad70 、https://zenn.dev/kaz_hira/articles/claude-code-model-add-codex 、https://zenn.dev/arnolfjp/articles/8d50244c426846 、https://zenn.dev/hwaun_dev_open/articles/agents-md-does-it-work 、https://qiita.com/Ohmiya-Mizuki/items/499458f72be309cac704 、https://zenn.dev/nariyuki_pdm/articles/5ebe03a58a5179 、https://zenn.dev/pirakansa/articles/ea8d49e7c05303 、https://zenn.dev/holidai/articles/5db735f5cb4748 、https://zenn.dev/quantiya/articles/220a0c46d0dbc3 、https://zenn.dev/rejasupotaro/articles/e7c36e81ad799c 、https://zenn.dev/mi_1222/articles/202612-agent-knowledge 、https://zenn.dev/nttdata_tech/articles/6f1f0d829575e3
- 簡體中文：https://www.v2ex.com/t/1264543 、https://www.v2ex.com/t/1264673 、https://www.v2ex.com/t/1257474 、https://www.v2ex.com/t/1264497
- 英文：https://news.ycombinator.com/item?id=49589914 、https://news.ycombinator.com/item?id=49601053 、https://news.ycombinator.com/item?id=49743049 、https://news.ycombinator.com/item?id=48688700
- 技術雷達：https://www.thoughtworks.com/radar 、https://www.thoughtworks.com/radar/techniques/summary/agent-instruction-bloat 、https://www.thoughtworks.com/radar/techniques/summary/agent-maintained-knowledge-bases 、https://www.thoughtworks.com/radar/techniques/summary/context-profiling
