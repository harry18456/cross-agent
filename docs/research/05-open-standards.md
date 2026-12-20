# 05：多個 coding agent 共用的開放標準

| 項目 | 內容 |
| --- | --- |
| 研究日期 | 2026-12-14 |
| 範圍 | 標準本身（規格、官方網站、官方 repo 的 issue／changelog、基金會公告）。各工具自己的文件由其他研究者負責，本文只記錄「標準自己的來源」怎麼說。 |
| AGENTS.md | 沒有版本號。網站 repo 最後一次 commit 在 2026-09-10（[commits](https://github.com/agentsmd/agents.md/commits/main)）。Technical Charter 於 2025-12-08 採用（[Technical_Charter.pdf](https://github.com/agentsmd/agents.md/blob/main/Technical_Charter.pdf)） |
| Agent Skills | 沒有版本號，也沒有 tag（repo 沒有 release／tag）。`docs/specification.mdx` 最後修改於 2026-08-04（[commit 紀錄](https://github.com/agentskills/agentskills/commits/main/docs/specification.mdx)）。GOVERNANCE 於 2026-11-04 採用 |
| MCP | 規格版本 `2026-07-28`，2026-07-28 正式發布（[release](https://github.com/modelcontextprotocol/modelcontextprotocol/releases/tag/2026-07-28)）。前一版是 `2025-11-25` |
| ACP | 協定 v1 為穩定版（2026-12-11 發布 `schema-v1.38.0`）；v2 處於 Preview（2026-12-11 發布 `schema-v2.0.0-beta.7`）（[releases](https://github.com/agentclientprotocol/agent-client-protocol/releases)） |
| A2A | `v1.0.1`，2026-05-28 發布（[releases](https://github.com/a2aproject/A2A/releases)） |
| Agent Plugins | Spec Version `1.0.0`，Status: Published（[specification](https://agent-plugins.org/specification)） |

---

## 0. 對跨 agent 策略最關鍵的事實（摘要）

1. **四個標準都已移交 AAIF。** AGENTS.md、MCP、Agent Skills、A2A 現在都是 Agentic AI Foundation（Linux Foundation 之下）的專案（[AAIF 2026-10-22 公告](https://aaif.io/news/agentic-ai-foundation-announces-four-new-projects)）。ACP 不在其中，由 Zed 和 JetBrains 共同治理（[ACP governance](https://agentclientprotocol.com/community/governance)）。
2. **AGENTS.md 幾乎沒有規格。** 它只規定檔名、放在 repo 根目錄、可以巢狀放置且「最近的檔案優先」，沒有必填欄位，沒有 frontmatter，沒有 import，也沒有全域檔案位置（[agents.md](https://agents.md/)）。以下提案都還沒有落地：`.agents/` 目錄、import、frontmatter、全域位置、`.agents/rules/`。
3. **Agent Skills 的規格只定義技能目錄的「內容」，不定義放在哪裡。** 不過官方的〈client 實作指南〉建議掃描 `.agents/skills/`（專案層級）與 `~/.agents/skills/`（使用者層級），作為跨 client 的慣例（[adding-skills-support](https://agentskills.io/client-implementation/adding-skills-support)）。這是目前唯一由標準官方文件背書的跨工具共用路徑。
4. **MCP 沒有 client 端設定檔標準。** SEP-2633（`mcp.json` client 設定格式）在 2026-11-27 未合併就關閉，issue #292 仍 open。唯一已發布的跨 client MCP 伺服器設定 schema 是 Agent Plugins 1.0.0 的 `mcp.json`，但它只適用於「plugin 套件內部」（[spec §4](https://agent-plugins.org/specification)）。
5. **MCP `2026-07-28` 是破壞性改版。** 它改為無狀態設計，移除 `initialize` 握手，並把 Roots、Sampling、Logging 列為 Deprecated（[changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)）。同時新增官方擴充「Skills over MCP」（`io.modelcontextprotocol/skills`，SEP-2640 已 Final），讓 MCP 伺服器可以集中提供 `SKILL.md`（[skills extension](https://modelcontextprotocol.io/extensions/skills/overview)）。
6. **出現新標準 Agent Plugins 1.0.0。** 它把 Agent Skills 與 MCP 包成一個可攜的 plugin 套件格式。但 hooks、commands、agents、rules、LSP 被明文排除在 v1 之外，marketplace 與安裝方式也不在規範內（[spec Design Decisions](https://agent-plugins.org/specification)）。
7. **以下項目沒有任何標準涵蓋：** hooks、subagent 定義、slash commands、記憶（memory）、session transcript、MCP client 設定位置、全域指令檔位置（見第 8 節）。
8. **四個標準的官方 adopter 清單對四個目標工具的覆蓋並不完整：**
   - AGENTS.md 官網清單沒有列 Claude Code 與 Antigravity。
   - Agent Skills showcase 沒有列 Antigravity。
   - MCP 官方已經沒有 client 清單。
   - ACP：Copilot CLI 原生支援；Antigravity 收錄在 ACP Registry（`antigravity-acp`，彙整階段更正）；Claude 和 Codex 要透過 adapter。
   - A2A 的來源沒有列出四個工具中的任何一個。

---

## 1. AGENTS.md

### 1.1 它標準化了什麼

| 項目 | 規定 | 來源 |
| --- | --- | --- |
| 檔名 | `AGENTS.md` | [agents.md](https://agents.md/) |
| 位置 | repo 根目錄；大型 monorepo 可在子專案再放 `AGENTS.md` | [HowToUseSection.tsx](https://github.com/agentsmd/agents.md/blob/main/components/HowToUseSection.tsx) |
| 巢狀／優先序 | 「Agents automatically read the nearest file in the directory tree, so the closest one takes precedence」 | 同上 |
| 衝突處理 | FAQ：「The closest AGENTS.md to the edited file wins; explicit user chat prompts override everything.」 | [agents.md FAQ](https://agents.md/) |
| 必填欄位 | 無。FAQ：「No. AGENTS.md is just standard Markdown. Use any headings you like」 | [agents.md FAQ](https://agents.md/) |
| frontmatter | 網站完全沒有提到 | [agents.md](https://agents.md/) |
| 遷移 | 建議 `mv AGENT.md AGENTS.md && ln -s AGENTS.md AGENT.md` | [agents.md FAQ](https://agents.md/) |
| 個別工具設定 | 網站只列出 Aider（`.aider.conf.yml` 中寫 `read: AGENTS.md`）與 Gemini CLI（`.gemini/settings.json` 中寫 `{"context":{"fileName":"AGENTS.md"}}`） | [agents.md FAQ](https://agents.md/) |

### 1.2 沒有定義的部分

正式規格文件並不存在。官方 repo 只有網站原始碼、README 與 Technical Charter（[repo 內容](https://github.com/agentsmd/agents.md)）。issue #211 指出網站連到 AAIF 公告，公告又連回網站，「It's not really a standard if no requirements are defined」（[#211，issue／討論](https://github.com/agentsmd/agents.md/issues/211)）。

以下項目都沒有定義：

- 父目錄的 `AGENTS.md` 是要串接載入還是被覆蓋（「closest wins」的語意不明）。相關 issue 仍 open：[#39](https://github.com/agentsmd/agents.md/issues/39)、[#53](https://github.com/agentsmd/agents.md/issues/53)（issue／討論）。
- 檔案大小上限、截斷行為。issue #135 的留言提到某工具預設上限是 32 KiB（[#135，issue／討論](https://github.com/agentsmd/agents.md/issues/135)），這屬於工具行為，不是標準規定。
- 使用者層級（全域）檔案位置、import／引用、條件式套用、針對特定 agent 的內容（見 1.5）。

### 1.3 治理

| 事實 | 來源 |
| --- | --- |
| 網站寫明「AGENTS.md is now stewarded by the Agentic AI Foundation under the Linux Foundation」；版權頁尾為「AGENTS.md a Series of LF Projects, LLC」 | [agents.md](https://agents.md/) |
| AAIF 於 2025-12-09 成立，創始專案是 MCP（Anthropic）、goose（Block）、AGENTS.md（OpenAI） | [LF 新聞稿](https://www.linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation) |
| Technical Charter 於 2025-12-08 採用：TSC 由 Core Maintainers 加上 Lead Core Maintainer 組成；名單「will be set forth within the CONTRIBUTING file」；程式碼授權為 MIT，文件授權為 CC-BY-4.0 | [Technical_Charter.pdf](https://github.com/agentsmd/agents.md/blob/main/Technical_Charter.pdf) |
| repo 根目錄沒有 `CONTRIBUTING` 檔，所以維護者名單沒有公開 | [repo 內容](https://github.com/agentsmd/agents.md) |
| 社群抱怨 issue 沒人分流、垃圾訊息多，並詢問「Will AAIF take that?」；留言指出維護者是兩位 OpenAI 帳號 | [#124，issue／討論](https://github.com/agentsmd/agents.md/issues/124) |
| 2026-09 的 PR 中，Vercel bot 顯示網站部署在「openai」Vercel team 之下 | [PR #243，issue／討論](https://github.com/agentsmd/agents.md/pull/243) |

### 1.4 宣稱的 adopters

依據網站原始碼的相容清單（[CompatibilitySection.tsx](https://github.com/agentsmd/agents.md/blob/main/components/CompatibilitySection.tsx)）：

> Codex（OpenAI）、Amp、Jules、Cursor、Factory、RooCode、Aider、Gemini CLI、goose、Kilo Code、opencode、Phoenix、Zed、Semgrep、Warp、Coding agent（GitHub Copilot）、VS Code、Ona、Devin、Windsurf、Autopilot & Coded Agents（UiPath）、Augment Code、Junie

- 清單**沒有** Claude Code，也**沒有** Antigravity。
- GitHub Copilot 那一項的名稱是「Coding agent」，連到 `gh.io/coding-agent-docs`，不是 Copilot CLI。
- LF 新聞稿宣稱有「60,000+ open source projects and agent frameworks」採用（[LF 新聞稿](https://www.linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation)）。

### 1.5 跨 agent 相關的 open issue／提案（截至 2026-12-14）

| # | 標題 | 狀態 | 備註 |
| --- | --- | --- | --- |
| [#9](https://github.com/agentsmd/agents.md/issues/9) | Directory support（爬 `.agents/` 目錄） | open，+1=85 | issue／討論 |
| [#71](https://github.com/agentsmd/agents.md/issues/71) | Standardize a `.agent` Directory | open | issue／討論 |
| [#11](https://github.com/agentsmd/agents.md/issues/11) | Import/reference support（`@file`） | open，+1=77 | issue／討論 |
| [#10](https://github.com/agentsmd/agents.md/issues/10) | Frontmatter support（`description`／`globs`／`alwaysApply`） | open | issue／討論 |
| [#179](https://github.com/agentsmd/agents.md/issues/179) | Standardized rule format for `.agents/rules/` | open，+1=37 | issue／討論 |
| [#91](https://github.com/agentsmd/agents.md/issues/91) | 全域檔案 `~/.config/agents/AGENTS.md`（Windows：`%APPDATA%\agents\AGENTS.md`） | 2026-12-13 由提案者本人以「completed」關閉，沒有說明。關閉後有人問「The proposal got adopted?」，沒有回覆 | issue／討論。網站與 repo 都沒有相應變更，**不能視為已採納** |
| [#185](https://github.com/agentsmd/agents.md/issues/185) | 讓不同 agent 看到不同內容 | open | issue／討論 |
| [#135](https://github.com/agentsmd/agents.md/issues/135) | AGENTS.md v1.1 草案（明確化巢狀／優先序、progressive disclosure） | 2026-08-24 由提案者關閉，沒有合併 | issue／討論 |
| [#211](https://github.com/agentsmd/agents.md/issues/211) | 制定正式 implementation specification | open | issue／討論 |
| [#1](https://github.com/agentsmd/agents.md/issues/1) | Markdown is the wrong format for agent rules | open | issue／討論 |

### 1.6 Claude Code 支援狀態（只看標準自己的 tracker）

- 官網相容清單**沒有** Claude Code（[CompatibilitySection.tsx](https://github.com/agentsmd/agents.md/blob/main/components/CompatibilitySection.tsx)）。
- 2025-08 有人提出 [#34「Support for Claude Code」](https://github.com/agentsmd/agents.md/issues/34)，30 分鐘內被關閉。之後的留言指向 Claude Code repo 的 issue #6235（issue／討論）。
- [PR #243「Add Claude Code as a compatible agent」](https://github.com/agentsmd/agents.md/pull/243) 從 2026-09-19 開到現在，**未合併**。2026-12-14 還有人追問「any news?」（issue／討論）。
- [#244「Claude Code now supports AGENTS.md」](https://github.com/agentsmd/agents.md/issues/244)（open）宣稱：自 2.1.277 起，Claude Code 在資料夾內沒有 `CLAUDE.md` 時會讀 `AGENTS.md`，而且可以在 `/config` 切換。留言補充以下行為，均標為 issue／討論、未驗證：
  - 工作目錄或其上層若有 `CLAUDE.md`、`.claude/CLAUDE.md` 或 `CLAUDE.local.md`，預設就會壓掉 `AGENTS.md`。
  - `~/.claude/CLAUDE.md` 不算在內，兩者會一起載入。
  - 使用者層級仍然只讀 `~/.claude/CLAUDE.md`。

  這些都要由 Claude Code 工具文件確認。

### 1.7 跨 agent 可攜性缺口

- 只有「檔名＋位置＋最近優先」是共通的。全域檔案、import、條件式規則、多檔目錄、大小上限、合併語意都沒有標準，每個工具各自決定。
- 治理結構雖然已在 LF 之下，但規格演進停滯：沒有公開的維護者名單，v1.1 提案被關閉，網站從 2026-09-10 起沒有新 commit。

---

## 2. Agent Skills

### 2.1 它標準化了什麼（[specification](https://agentskills.io/specification)）

**目錄結構：**`skill-name/SKILL.md`（必要），另可有選用的 `scripts/`、`references/`、`assets/`，以及其他任意檔案。

**`SKILL.md` 格式：**YAML frontmatter 加 Markdown 本文。

| 欄位 | 必填 | 限制 |
| --- | --- | --- |
| `name` | 是 | 1–64 字元。只能用 `a-z`、`0-9`、`-`。不可以連字號開頭或結尾，不可有連續 `--`。**必須等於所在的上層目錄名稱** |
| `description` | 是 | 1–1024 字元。要寫出「做什麼」以及「何時使用」 |
| `license` | 否 | 授權名稱，或指向隨附的授權檔 |
| `compatibility` | 否 | 1–500 字元，描述環境需求 |
| `metadata` | 否 | string→string map。規格本身沒有定義的屬性放在這裡 |
| `allowed-tools` | 否 | 以空白分隔的預先核准工具清單。標示為 **Experimental**，「Support for this field may vary between agent implementations」 |

**Progressive disclosure（三層載入）：**

1. metadata 約 100 tokens，啟動時載入所有技能的 metadata。
2. 本文建議少於 5000 tokens，啟用技能時才載入。
3. 資源檔案在需要時才載入。

規格另外建議 `SKILL.md` 不超過 500 行，檔案引用用相對路徑，而且只往下引用一層。

**驗證工具：**`skills-ref validate ./my-skill`（[skills-ref](https://github.com/agentskills/agentskills/tree/main/skills-ref)）。它的 README 寫明「This library is intended for demonstration purposes only. It is not meant to be used in production.」。要發布到 PyPI 的 issue [#114](https://github.com/agentskills/agentskills/issues/114) 仍 open（issue／討論）。

### 2.2 探索路徑：規格不定義，指南建議 `.agents/skills/`

規格只定義技能目錄的內容。官方〈How to add skills support to your agent〉指南（[adding-skills-support](https://agentskills.io/client-implementation/adding-skills-support)）有以下說法：

- 原文：「While the Agent Skills specification does not mandate where skill directories live (it only defines what goes inside them)」。
- 建議同時掃描以下路徑：

  | 範圍 | 路徑 | 用途 |
  | --- | --- | --- |
  | 專案 | `<project>/.<your-client>/skills/` | client 原生位置 |
  | 專案 | `<project>/.agents/skills/` | 跨 client 互通 |
  | 使用者 | `~/.<your-client>/skills/` | client 原生位置 |
  | 使用者 | `~/.agents/skills/` | 跨 client 互通 |

- 原文：「The `.agents/skills/` paths have emerged as a widely-adopted convention for cross-client skill sharing.」
- 指南提到「Some implementations also scan `.claude/skills/`」。也提到可以掃描到 git root 為止的祖先目錄、XDG 目錄，或使用者自訂路徑。
- 同名衝突：「**project-level skills override user-level skills**」；同一範圍內的衝突，先找到或後找到的勝出都可以，但要一致，並記錄警告。
- 信任：建議只在使用者已信任專案資料夾時，才載入專案層級的技能。
- 寬鬆驗證：`name` 與目錄名不符、或超過 64 字元時，只警告、照樣載入；缺少 `description` 則略過。這些規則**刻意放寬**了規格中的嚴格限制。

有一個相關 issue：[#15「include a standard folder where agent skills should be」](https://github.com/agentskills/agentskills/issues/15)，open，+1=189，130 則留言，至今沒有維護者回應（issue／討論）。

### 2.3 治理

| 事實 | 來源 |
| --- | --- |
| 由 Anthropic 開發，以開放標準形式釋出 | [home](https://agentskills.io/home) |
| 2026-10-22 宣布由 Anthropic 捐給 AAIF，同批還有 Open Responses（OpenAI）、OpenEnv（Hugging Face）、OpenSandbox（Alibaba） | [AAIF 公告](https://aaif.io/news/agentic-ai-foundation-announces-four-new-projects) |
| GOVERNANCE 於 2026-11-04 採用。專案「will be established as Agent Skills a Series of LF Projects, LLC」。TSC 由 Lead Maintainers 加 Core Maintainers 組成。規格的實質變更需要 Core Maintainers 核准，未來改走編號的 Specification Proposal。「Releases of the specification will be tagged and will carry a changelog」，但目前沒有任何 tag。規格授權為 Apache-2.0，文件授權為 CC-BY-4.0 | [GOVERNANCE.md](https://github.com/agentskills/agentskills/blob/main/GOVERNANCE.md) |
| Lead Maintainers：Mahesh Murag、David Soria Parra。Core Maintainers 5 人。TSC Representative「Not yet designated」 | [MAINTAINERS.md](https://github.com/agentskills/agentskills/blob/main/MAINTAINERS.md) |

### 2.4 宣稱的 adopters（Client Showcase）

依據 [clients.jsx](https://github.com/agentskills/agentskills/blob/main/docs/snippets/clients.jsx)（最後修改 2026-08-09），共 46 項，包括：

> Junie、ZeroClaw、Gemini CLI、Autohand Code CLI、OpenCode、OpenHands、Mux、Cursor、Amp、Letta、Firebender、Goose、**GitHub Copilot**、**VS Code**、**Claude Code**、Claude、**ChatGPT & Codex**、Piebald、Factory、pi、Databricks Genie Code、Agentman、TRAE、Spring AI、Roo Code、Mistral AI Vibe、Command Code、Ona、VT Code、Qodo、Laravel Boost、Emdash、Snowflake Cortex Code、Kiro、Workshop、Google AI Edge Gallery、nanobot、fast-agent、bub、Tabnine、Vita、Superconductor、Deep Code、Pulumi Neo、Hermes Agent、OpenClaw

- 「ChatGPT & Codex」連到 `developers.openai.com/codex/skills/`。
- 「GitHub Copilot」連到 `docs.github.com/.../about-agent-skills`。
- **Antigravity 不在清單中。**

### 2.5 跨 agent 可攜性缺口

- 安裝位置只是指南建議，不是規格要求。
- `allowed-tools` 是實驗性欄位，語法沒有跨工具統一。範例 `Bash(git:*) Read` 是特定工具的寫法。
- `metadata` 規定 string→string，但有 issue 指出某個實作會存巢狀 map 和 boolean（[#514，issue／討論](https://github.com/agentskills/agentskills/issues/514)）。
- 各 client 自己加的 frontmatter（例如把技能當 slash command 用的欄位）不在規格內（[#105，issue／討論](https://github.com/agentskills/agentskills/issues/105)）。
- 版本鎖定、依賴、遠端安裝、`.well-known` 探索都還是 open 提案（[#46](https://github.com/agentskills/agentskills/issues/46)、[#110](https://github.com/agentskills/agentskills/issues/110)、[#42](https://github.com/agentskills/agentskills/issues/42)、[#255](https://github.com/agentskills/agentskills/issues/255)，issue／討論）。

---

## 3. MCP（Model Context Protocol）

### 3.1 版本與重大變更

- 目前版本是 `2026-07-28`。RC 於 2026-05-29 發布，正式版於 2026-07-28 發布（[releases](https://github.com/modelcontextprotocol/modelcontextprotocol/releases)）。
- 版本協商範例顯示伺服器可以同時支援 `["2026-07-28", "2025-11-25"]`（[versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)）。

`2026-07-28` 的主要變更（[changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)）：

- **改為無狀態：**移除 `initialize`／`notifications/initialized` 握手。每個 request 都在 `_meta` 帶上 `io.modelcontextprotocol/protocolVersion` 與 `clientCapabilities`。新增 `server/discover`，伺服器 MUST 實作。
- 移除 protocol-level session 與 `Mcp-Session-Id` header。
- 以 `subscriptions/listen` 取代 HTTP GET endpoint 與 `resources/subscribe`。
- 引入 Multi Round-Trip Requests（`InputRequiredResult`），取代伺服器主動發出 `roots/list`、`sampling/createMessage`、`elicitation/create`。
- tasks 移出核心，改為官方擴充 `io.modelcontextprotocol/tasks`。
- **Deprecated：**Roots、Sampling、Logging（SEP-2577），以及 HTTP+SSE transport。

### 3.2 Transports 與 primitives

- **Transports：**`stdio`（由 client 啟動的子程序，以換行分隔訊息）與 Streamable HTTP（每則訊息一個 POST，回應為 JSON 或 request-scoped SSE），另允許自訂 transport（[transports](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports)）。
- **伺服器提供：**Resources（「Context and data, for the user or the AI model to use」）、Prompts（「Templated messages and workflows for users」）、Tools。
- **Client 提供：**Elicitation（[spec index](https://modelcontextprotocol.io/specification/2026-07-28)）。

| 與「分享情境」相關的功能 | `2026-07-28` 狀態 |
| --- | --- |
| Resources | Active。list／read 結果新增 `ttlMs`／`cacheScope` 快取欄位 |
| Prompts | Active |
| Elicitation | Active。URL mode 的 `elicitationId` 與 `notifications/elicitation/complete` 已移除 |
| Roots | **Deprecated**。官方建議改用 tool 參數、resource URI 或伺服器設定傳遞目錄 |
| Sampling | **Deprecated**。官方建議直接整合 LLM provider API |

### 3.3 官方擴充：Skills over MCP（與 Agent Skills 的交集）

來源：[skills extension](https://modelcontextprotocol.io/extensions/skills/overview)。

- 識別字是 `io.modelcontextprotocol/skills`。「SEP-2640 is Final」，由 Skills Over MCP Working Group 維護。
- 技能格式「following the Agent Skills specification」。
- 伺服器要實作 `skills/list`、`skills/get`，技能檔案透過 `resources/read` 提供。
- 「Reading `SKILL.md` through `resources/read` does not itself activate a skill」，是否啟用由 host 決定。
- 「SDK and host support is still being implemented」。

[Extension Support Matrix](https://modelcontextprotocol.io/extensions/client-matrix)（社群維護；勾選資料取自 [client-matrix.mdx](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/extensions/client-matrix.mdx)）的相關列：

- **Claude Code：**Skills ✓、Tasks ✓。
- **VS Code GitHub Copilot：**MCP Apps ✓、Skills ✓。
- **ChatGPT：**Skills 為 Partial。
- 矩陣中**沒有** Codex CLI、Antigravity、Copilot CLI 這三列。

### 3.4 MCP Registry

來源：[registry/about](https://modelcontextprotocol.io/registry/about)。

- 「currently in preview. Breaking changes or data resets may occur before general availability」。
- 伺服器 metadata 使用 `server.json` 格式。名稱採反向 DNS（例如 `io.github.user/server-name`），並驗證 GitHub 或網域的所有權。
- 「The MCP Registry is not intended to be directly consumed by host applications」：host 應該接下游 aggregator，或實作同一份 OpenAPI 的私有 registry。
- 不支援私有伺服器。官方 registry 程式碼「not designed for self-hosting」。

### 3.5 Client 端設定：沒有標準

- MCP 規格只規範協定，沒有規範 client 用什麼檔案設定伺服器。
- [#292「Define a Standard MCP Configuration Schema」](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/292)，2025-04 開到現在仍 **open**（issue／討論）。
- [SEP-2633「Standard Client-Side Configuration Format - mcp.json」](https://github.com/modelcontextprotocol/modelcontextprotocol/pull/2633)，2026-11-27 **未合併即關閉**。維護者留言：「Given that this has been dormant… let's take this to a potential WG discussion」（issue／討論）。
- [#2219](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/2219) 列出各工具格式的分歧，以 duplicate 關閉（issue／討論；表中各工具路徑屬於第三方整理、未驗證）：
  - 根鍵有 `mcpServers`、`servers`、`mcp_servers`、`mcp` 等不同寫法。
  - 檔案格式有 JSON 也有 TOML。
- 唯一已發布的跨 client schema 是 Agent Plugins 1.0.0 的 `mcp.json`，範圍僅限 plugin 套件內（見 6.1）。

### 3.6 治理與 adopters

- MCP 已成為「Model Context Protocol a Series of LF Projects, LLC」，授權 Apache-2.0（[GOVERNANCE.md](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/GOVERNANCE.md)），也是 AAIF 創始專案（[LF 新聞稿](https://www.linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation)）。
- 新聞稿宣稱有「10,000+ published MCP servers」。
- 舊的 `modelcontextprotocol.io/clients` 現在會導向 getting-started intro（2026-12-14 實測），官方**已經沒有 client adopter 清單**。唯一相關的清單是上述的擴充支援矩陣。

---

## 4. ACP（Agent Client Protocol）

| 項目 | 事實 | 來源 |
| --- | --- | --- |
| 標準化什麼 | 「standardizes communication between code editors/IDEs and coding agents」。類比 LSP。本機 agent 以 JSON-RPC over stdio 作為編輯器子程序運作；遠端支援「work in progress」。盡量重用 MCP 的 JSON 表示法 | [introduction](https://agentclientprotocol.com/get-started/introduction) |
| 協定內容 | initialize、authentication、session setup／list／delete、prompt、tool calls、agent plan、elicitation、slash commands、subagents、session config options 等 | [llms.txt 目錄](https://agentclientprotocol.com/llms.txt) |
| v2 | 「v2 as a whole is in Preview」。v2 移除 Client 端的 file system、terminal、session modes API，改為建議「Use client-provided MCP servers」。建議 v1 與 v2 並存 | [v2 migration](https://agentclientprotocol.com/protocol/v2/migration) |
| Subagents | Agent 可以把子 agent 以 child session 暴露給 Client。這是**執行時期的呈現方式**，不是 subagent 定義檔格式 | [subagents](https://agentclientprotocol.com/protocol/v2/subagents) |
| Session | `session/list` 列出「the sessions an Agent knows about」，只涵蓋同一個 agent 自己的 session | [session-list](https://agentclientprotocol.com/protocol/v2/session-list) |
| 治理 | 「ACP is jointly governed by Zed and JetBrains … while working toward transitioning to an independent foundation」。Lead Maintainers：Ben Brandt（Zed）、Sergey Ignatov（JetBrains） | [governance](https://agentclientprotocol.com/community/governance)、[MAINTAINERS.md](https://github.com/agentclientprotocol/agent-client-protocol/blob/main/MAINTAINERS.md) |
| 是否在 AAIF | 不在。AAIF 2026-10-22 公告列出的 10 個專案沒有 ACP | [AAIF 公告](https://aaif.io/news/agentic-ai-foundation-announces-four-new-projects) |
| ACP Registry | 「a curated set of agents, including only the ones that support authentication」 | [registry](https://agentclientprotocol.com/get-started/registry) |

**四個目標工具，依 ACP 自己的清單（[Agents](https://agentclientprotocol.com/get-started/agents)、[Registry](https://agentclientprotocol.com/get-started/registry)、[Clients](https://agentclientprotocol.com/get-started/clients)）：**

| 工具 | ACP 清單怎麼列 |
| --- | --- |
| Claude Code | 沒有原生項目。Agents 頁列的是「Claude Agent SDK」，要透過 `claude-agent-acp` adapter。Registry 列「Claude Agent」，描述為「ACP wrapper for Anthropic's Claude」 |
| Codex CLI | 透過 `codex-acp` adapter（`agentclientprotocol/codex-acp`） |
| Copilot CLI | 原生：`copilot --acp --stdio`，標示 public preview（連到 GitHub changelog 2026-01-28） |
| Antigravity | Agents 頁沒有列。**ACP Registry 有收錄**「Google Antigravity」（id `antigravity-acp`，發佈版本為 Antigravity CLI 1.5.29）（[Registry](https://agentclientprotocol.com/get-started/registry)、[registry.json](https://cdn.agentclientprotocol.com/registry/v1/latest/registry.json)；彙整階段於 2026-12-14 重新抓取後更正，原稿寫「Registry 沒有」）。Clients 頁的 Messaging 類另有社群專案 `agy-remote-wecom`（「WeCom, for Antigravity sessions」） |

---

## 5. A2A（Agent2Agent）

| 項目 | 事實 | 來源 |
| --- | --- | --- |
| 標準化什麼 | 不同框架的 agent 之間互相發現能力、協商互動模式、協作任務。核心物件有 Agent Card（放在 `/.well-known/agent-card.json`）、Task、Message、Part、Artifact。綁定方式有 JSON-RPC 2.0 over HTTP（含 SSE）、gRPC、HTTP/REST。規範的唯一依據是 `specification/a2a.proto` | [llms.txt](https://a2a-protocol.org/llms.txt) |
| 與 MCP 的分工 | 「A2A covers agent-to-agent communication; MCP covers agent-to-tool communication」 | 同上 |
| 版本 | `v1.0.0`（2026-03-12），`v1.0.1`（2026-05-28） | [releases](https://github.com/a2aproject/A2A/releases) |
| 治理 | 起源於 Google，捐給 Linux Foundation。2026-08-27 的部落格文章宣布「accepted as a Growth Stage project at the Agentic AI Foundation」。TSC 成員來自 AWS、Cisco、Google、IBM Research、Microsoft、Salesforce、SAP、ServiceNow | [a2a-joins-aaif.md](https://github.com/a2aproject/A2A/blob/main/docs/blog/posts/a2a-joins-aaif.md)、[llms-full.txt](https://a2a-protocol.org/llms-full.txt) |
| 宣稱的 adopters | 「backed by over 150 organizations」。點名的有 Google Cloud、AWS Bedrock AgentCore Runtime、Azure AI Foundry、ServiceNow、Salesforce、Atlassian、SAP、LangGraph、CrewAI、Pydantic AI、AG2、IBM BeeAI | [a2a-joins-aaif.md](https://github.com/a2aproject/A2A/blob/main/docs/blog/posts/a2a-joins-aaif.md) |
| 與四個目標工具的關係 | A2A 的來源**沒有**把四個工具中的任何一個列為 A2A 實作者。唯一提到的是：官方 `a2a-cli` 附帶一個 Agent Skill，「teaches harnesses like Claude Code, Cursor, and Codex to drive `a2a` from the command line」。這是讓 coding agent 透過 CLI 當 A2A client，不是工具本身實作 A2A | [llms-full.txt](https://a2a-protocol.org/llms-full.txt) |

---

## 6. 其他收斂

### 6.1 Agent Plugins 1.0.0（plugin 套件格式）

來源：[agent-plugins.org](https://agent-plugins.org/)、[specification](https://agent-plugins.org/specification)。

**套件結構：**一個目錄，根目錄有必要的 `plugin.json`，以及選用的 `skills/`（Agent Skills 格式）、`mcp.json`、反向網域命名的 client 擴充目錄（例如 `com.example.client/hooks/`）。

**`plugin.json`：**schema 是封閉的。只允許以下頂層欄位：`$schema`、`name`、`version`、`description`、`author`、`homepage`、`repository`、`license`、`keywords`、`extensions`。其中 `$schema` 必填，值必須是 `https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`。

**`mcp.json`：**

- 根鍵為 `mcpServers`，`type` 可以是 `stdio`、`streamable-http`、`sse`。
- client MUST 支援 `stdio` 或 `streamable-http` 至少一種，`sse` 是 OPTIONAL。
- 路徑必須以 `./` 開頭，而且不可以跳出 plugin 根目錄。
- 提供 `${PLUGIN_ROOT}`、`${PLUGIN_DATA}` 兩個佔位符。

**明確不規範：**「installation sources, registries, or marketplaces」、啟用與更新的 UX、權限提示與信任政策（[implement a client](https://agent-plugins.org/client-implementers/implement-an-agent-plugins-client)）。

**明確排除的元件（Design Decisions）：**原文是「commands, hooks, agents, rules, and LSP servers — remain too client-specific for a stable portable contract and are outside the v1 format」。

**治理：**

- 自述為「community-governed open specification project」（[GOVERNANCE.md](https://github.com/agentplugins/agent-plugins-spec/blob/main/GOVERNANCE.md)），沒有掛在 LF 或 AAIF 之下。
- 初始 TSC 的 Core Maintainers 來自 Amazon、Cursor、Microsoft、OpenAI、Vercel（[首頁](https://agent-plugins.org/)），**沒有 Anthropic，也沒有 Google**。

**相容 client 清單**（[compatible-clients.ts](https://github.com/agentplugins/agent-plugins-site/blob/main/lib/compatible-clients.ts)，最後修改 2026-12-08）：

| Client | skills | MCP transports |
| --- | --- | --- |
| GitHub Copilot | true | stdio、streamable-http、sse |
| ChatGPT & Codex | true | stdio、streamable-http |
| Google Antigravity（描述為「desktop app, IDE, and CLI」） | true | stdio、streamable-http |
| Claude Code | **不在清單** | — |

其他列名的 client 有 VS Code、Cursor、Kiro、Devin 等。

GitHub 有一則 changelog 標題為「Agent Plugins 1.0 in VS Code, Copilot CLI, and the Copilot app」（[GitHub changelog 2026-08-12](https://github.blog/changelog/2026-08-12-agent-plugins-1-0-in-vs-code-copilot-cli-and-the-copilot-app)，release notes；本次只看到搜尋結果標題，沒有讀全文）。

**實例：同一個資料夾同時是 Claude Code plugin 與 Agent Plugin**

來源：公開 repo [ASUS-Display/asus-display-control](https://github.com/ASUS-Display/asus-display-control)，commit `b991646`（2026-12-18）。2026-12-20 讀取檔案，沒有安裝，也沒有執行其中的程式。

| 檔案 | 讀它的工具 | 內容 |
| --- | --- | --- |
| `.claude-plugin/marketplace.json`（repo 根目錄） | Claude Code | marketplace 名稱 `asus-display`；plugin 的 `source` 是 `./plugins/asus-display-control` |
| `plugins/<name>/.claude-plugin/plugin.json` | Claude Code | Claude 格式的 manifest |
| `plugins/<name>/plugin.json` | Agent Plugins 的 client | 帶 `$schema` 的 manifest |
| `plugins/<name>/.mcp.json` | Claude Code | `command` 是 `${CLAUDE_PLUGIN_ROOT}/server/dwc` |
| `plugins/<name>/mcp.json` | Agent Plugins 的 client | 帶 `$schema` 與 `"type": "stdio"`；`command` 是 `./server/dwc` |
| `plugins/<name>/skills/<name>/SKILL.md`、`plugins/<name>/server/` | 兩種格式共用 | 各只有一份 |

- 兩份 manifest 只差 2 行：`$schema` 那一行，以及 `description` 的用字（本機 `diff`）。
- 根目錄的 `plugin.json` 只用本節列出的頂層欄位，`$schema` 的值也相符。`mcp.json` 的 `command` 以 `./` 開頭。這兩項是本機用腳本檢查的，依據是本節記錄的規則，沒有用官方 schema 驗證。
- 兩份 MCP 設定描述同一個 server。差別是 `command` 的寫法、`type` 與 `$schema`。
- 所以兩種格式之間重複的只有 4 個小檔。skill 與執行檔不重複。
- repo 只有一個 marketplace 檔，就是 `.claude-plugin/marketplace.json`。該 README 給 Codex 的指令用了它的名稱（`asus-display-control@asus-display`）。這和 `02` §4.5 記錄的「Codex 也認 `.claude-plugin/marketplace.json`」一致。
- `server/` 同時放 macOS 的 `dwc` 與 Windows 的 `dwc.exe`。兩份 MCP 設定的 `command` 都不寫副檔名。各工具在 Windows 是否會找到 `dwc.exe`，本專案沒有測。
- 這個 plugin 的 skill 與 MCP 是做同一件事的兩種方式。skill 執行內附的 CLI；CLI 不能執行時，改用 MCP 的工具（`SKILL.md` 的 Prerequisites；plugin 的 `README.md` 寫「The agent can use either one」）。

該 README 列出的安裝指令如下。本專案沒有執行過：

| 工具 | 指令 |
| --- | --- |
| Claude Code | `/plugin install asus-display-control --marketplace ASUS-Display/asus-display-control` |
| Codex CLI | `codex plugin marketplace add ASUS-Display/asus-display-control`，再執行 `codex plugin add asus-display-control@asus-display` |
| Copilot CLI | `copilot plugin install ASUS-Display/asus-display-control:plugins/asus-display-control` |
| `agy` | `agy plugin install https://github.com/ASUS-Display/asus-display-control/tree/main/plugins/asus-display-control` |

該 README 把 Codex、Copilot、`agy` 標為「via Agent Plugins」，並寫明「Claude uses its own plugin format」。這和上面的相容 client 清單一致。

### 6.2 Hooks

- 沒有找到任何正式、中立的 hooks 標準。
- Agent Plugins 明文把 hooks 排除在 v1 之外，只允許放在 client 自己的擴充目錄裡（見 6.1）。
- 目前只有第三方的轉接函式庫，宣稱「寫一次，套到多個 agent」，例如 [speakeasy-api/agenthooks](https://pkg.go.dev/github.com/speakeasy-api/agenthooks)、[Checkmarx/ast-cx-hooks](https://pkg.go.dev/github.com/Checkmarx/ast-cx-hooks)（第三方／未驗證）。這些函式庫的存在本身就說明各工具的事件名稱、阻擋語意、設定位置互不相同。

### 6.3 `llms.txt`

- 由 Jeremy Howard 於 2024-09-03 提出，自稱「A proposal to standardise on using an `/llms.txt` file to provide information to help agents use a website」（[llmstxt.org](https://llmstxt.org/)）。
- 格式：站點根目錄（或子路徑）放 `/llms.txt`。唯一必填是 H1；選填的有 blockquote 摘要，以及由 H2 區段組成的連結清單。頁面另提供 `.md` 版本。
- 沒有治理機構。
- 用途是讓 agent 讀網站文件，**不是**工具之間攜帶專案或個人情境的格式。
- 本次查閱的 agentskills.io、modelcontextprotocol.io、agentclientprotocol.com、a2a-protocol.org 都有提供 `llms.txt`（2026-12-14 實測）。

### 6.4 共用 agent 設定目錄（`.agents/`）

| 提案 | 狀態 | 來源 |
| --- | --- | --- |
| `.agents/skills/` | Agent Skills 官方指南建議（不是規格要求） | [adding-skills-support](https://agentskills.io/client-implementation/adding-skills-support) |
| `.agents/` 多檔指令目錄 | AGENTS.md #9、#71 open | issue／討論 |
| `.agents/rules/` 規則格式 | AGENTS.md #179 open | issue／討論 |
| `~/.config/agents/AGENTS.md` 全域檔 | AGENTS.md #91 被提案者關閉，沒有採納證據 | issue／討論 |
| `~/.agents/plugins/<name>` | 只出現在 Agent Plugins 規格 §9 的範例路徑，不是規範 | [specification](https://agent-plugins.org/specification) |
| 各種社群 `.agents/` 規格（dotagents、oh-my-agent AGENTS_SPEC、ACS 等） | 都是個人或社群草案，沒有任何標準組織背書 | [dotagents](https://awesome.ecosyste.ms/projects/github.com%2Fbgreenwell%2Fdotagents)、[oh-my-agent](https://raw.githubusercontent.com/first-fluke/oh-my-agent/HEAD/docs/AGENTS_SPEC.md)（第三方／未驗證） |

---

## 7. 標準 × 四個工具

**填表規則：**每一格只依據該標準自己的來源。標準來源沒有提到的，寫「需由工具文件確認」。〔 〕內是來源標記。

| 標準 | Claude Code | Codex CLI | Antigravity | Copilot CLI |
| --- | --- | --- | --- | --- |
| **AGENTS.md** | 官網相容清單**未列**〔[agents.md 清單](https://github.com/agentsmd/agents.md/blob/main/components/CompatibilitySection.tsx)〕；把它加進清單的 PR #243 未合併〔[PR #243](https://github.com/agentsmd/agents.md/pull/243)，issue／討論〕；#244 宣稱自 2.1.277 起支援〔[#244](https://github.com/agentsmd/agents.md/issues/244)，issue／討論〕。需由工具文件確認 | 列為「Codex（OpenAI）」，連到 `openai.com/codex`，沒有區分 CLI 或雲端〔[agents.md 清單](https://github.com/agentsmd/agents.md/blob/main/components/CompatibilitySection.tsx)〕 | 未列。需由工具文件確認 | 只列「GitHub Copilot — Coding agent」（雲端 coding agent）〔[agents.md 清單](https://github.com/agentsmd/agents.md/blob/main/components/CompatibilitySection.tsx)〕。CLI 需由工具文件確認 |
| **Agent Skills** | 列名，連到 `code.claude.com/docs/en/skills`〔[showcase](https://github.com/agentskills/agentskills/blob/main/docs/snippets/clients.jsx)〕 | 列為「ChatGPT & Codex」，連到 `developers.openai.com/codex/skills/`〔[showcase](https://github.com/agentskills/agentskills/blob/main/docs/snippets/clients.jsx)〕 | Agent Skills showcase **未列**。需由工具文件確認。另一個標準 Agent Plugins 的清單標 `skills: true`〔[AP 清單](https://github.com/agentplugins/agent-plugins-site/blob/main/lib/compatible-clients.ts)〕 | 列為「GitHub Copilot」與「VS Code」，沒有區分 CLI〔[showcase](https://github.com/agentskills/agentskills/blob/main/docs/snippets/clients.jsx)〕。CLI 需由工具文件確認 |
| **MCP client** | MCP 官方已經沒有 client 清單。擴充矩陣列 Skills ✓、Tasks ✓〔[client-matrix](https://modelcontextprotocol.io/extensions/client-matrix)〕。核心支援度需由工具文件確認 | MCP 來源未列。需由工具文件確認。Agent Plugins 清單標 stdio、streamable-http〔[AP 清單](https://github.com/agentplugins/agent-plugins-site/blob/main/lib/compatible-clients.ts)〕 | MCP 來源未列。需由工具文件確認。Agent Plugins 清單標 stdio、streamable-http〔[AP 清單](https://github.com/agentplugins/agent-plugins-site/blob/main/lib/compatible-clients.ts)〕 | MCP 矩陣只有「VS Code GitHub Copilot」一列（Apps ✓、Skills ✓）〔[client-matrix](https://modelcontextprotocol.io/extensions/client-matrix)〕。CLI 需由工具文件確認 |
| **MCP server mode**（工具本身作為 MCP server） | 需由工具文件確認 | 需由工具文件確認 | 需由工具文件確認 | 需由工具文件確認 |
| **ACP** | 不是原生支援，是透過「Claude Agent SDK」加 `claude-agent-acp` adapter〔[ACP Agents](https://agentclientprotocol.com/get-started/agents)、[Registry](https://agentclientprotocol.com/get-started/registry)〕 | 透過 `codex-acp` adapter〔[ACP Agents](https://agentclientprotocol.com/get-started/agents)〕 | Agents 頁沒有列。ACP Registry 有收錄 `antigravity-acp`（Antigravity CLI 1.5.29）〔[Registry](https://agentclientprotocol.com/get-started/registry)；彙整階段更正〕。另有社群訊息橋接專案 `agy-remote-wecom`〔[ACP Clients](https://agentclientprotocol.com/get-started/clients)〕 | 原生：`copilot --acp --stdio`，public preview〔[ACP Agents](https://agentclientprotocol.com/get-started/agents)〕 |
| **A2A** | A2A 來源沒有列為實作者。只提到 `a2a-cli` 的 Agent Skill 可以讓 Claude Code 驅動 `a2a` CLI〔[A2A llms-full](https://a2a-protocol.org/llms-full.txt)〕 | 同左，提到的是 Codex〔[A2A llms-full](https://a2a-protocol.org/llms-full.txt)〕 | 未列。需由工具文件確認 | 未列。需由工具文件確認 |

---

## 8. 標準沒有涵蓋的缺口

| 項目 | 現況 | 證據 |
| --- | --- | --- |
| 使用者層級（全域）指令檔位置 | 沒有標準 | AGENTS.md 網站沒有定義；[#91](https://github.com/agentsmd/agents.md/issues/91) 被關閉且沒有採納（issue／討論） |
| 指令檔 import／include、條件式規則（globs） | 沒有標準 | AGENTS.md [#11](https://github.com/agentsmd/agents.md/issues/11)、[#10](https://github.com/agentsmd/agents.md/issues/10)、[#179](https://github.com/agentsmd/agents.md/issues/179) 都還 open |
| 多層 `AGENTS.md` 的合併語意、大小上限 | 沒有定義 | [#135](https://github.com/agentsmd/agents.md/issues/135) 關閉、[#211](https://github.com/agentsmd/agents.md/issues/211) 仍 open（issue／討論） |
| 針對特定 agent 的指令差異化 | 沒有標準 | [#185](https://github.com/agentsmd/agents.md/issues/185) open |
| MCP client 設定檔位置與格式（含 secrets 寫法） | 沒有標準 | [#292](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/292) open；[SEP-2633](https://github.com/modelcontextprotocol/modelcontextprotocol/pull/2633) 未合併即關閉。Agent Plugins `mcp.json` 只適用於 plugin 套件內 |
| 技能安裝位置 | 只有指南建議 `.agents/skills/` | [adding-skills-support](https://agentskills.io/client-implementation/adding-skills-support)；規格明說「does not mandate」 |
| 技能版本、依賴、散布 | 沒有標準 | Agent Skills [#46](https://github.com/agentskills/agentskills/issues/46)、[#110](https://github.com/agentskills/agentskills/issues/110)、[#27](https://github.com/agentskills/agentskills/issues/27) open |
| Plugin marketplace／安裝來源格式 | 沒有標準 | Agent Plugins 明文不規範（[implement a client](https://agent-plugins.org/client-implementers/implement-an-agent-plugins-client)） |
| Hooks（事件名稱、阻擋語意、設定位置） | 沒有標準 | Agent Plugins 明文排除（[spec](https://agent-plugins.org/specification)）；目前只有第三方轉接庫 |
| Subagent／custom agent 定義檔 | 沒有標準 | Agent Plugins 排除「agents」；ACP 只規範執行時期如何把 child session 呈現給 Client（[subagents](https://agentclientprotocol.com/protocol/v2/subagents)） |
| Slash commands／prompt 檔 | 沒有檔案格式標準 | Agent Plugins 排除「commands」。MCP Prompts 是伺服器在執行時期提供的 primitive，不是本機檔案格式 |
| 工具權限／預先核准清單 | 只有一個實驗性欄位 | Agent Skills `allowed-tools`（Experimental）；AGENTS.md [#105](https://github.com/agentsmd/agents.md/issues/105)「Structured Tool Permissions」open |
| 專案檔的信任模型 | 只有非規範性建議 | Agent Skills 指南建議以信任狀態把關專案層級技能；MCP SEP-2633 的留言有實測資料（issue／討論） |
| 記憶（跨 session 累積的知識） | 沒有標準 | 本次查閱的 AGENTS.md、Agent Skills、MCP `2026-07-28`、ACP v1/v2、A2A v1.0、Agent Plugins 1.0.0 都沒有定義記憶格式或位置 |
| Session transcript／對話歷史匯出 | 沒有標準 | ACP `session/list` 只列出同一個 agent 自己知道的 session（[session-list](https://agentclientprotocol.com/protocol/v2/session-list)）；其他規格都沒有定義 transcript 格式 |
| 模型、核准模式、沙箱等 agent 執行設定 | 沒有標準 | 上述規格都沒有涵蓋；Agent Plugins 把權限與沙箱列為 client 自行處理 |

---

## 9. 提示校正

| 原提示 | 校正結果 |
| --- | --- |
| AGENTS.md 由 AAIF 治理 | **正確**。另需補充：Technical Charter 於 2025-12-08 採用，但維護者名單沒有公開，網站仍部署在 OpenAI 的 Vercel team 之下（issue／討論） |
| `github.com/agentsmd/agents.md` | **正確**。這個 repo 是網站原始碼，裡面**沒有**規格文件 |
| agentskills.io 與 `skills-ref` | **存在**。但 `skills-ref` 自述「demonstration purposes only」。另外提示沒有提到：Agent Skills 已在 2026-10-22 移交 AAIF |
| `.agents/skills` 是規格定義的路徑嗎？ | **不是**。規格明說不規定位置，`.agents/skills/` 只出現在官方的 client 實作指南中 |
| ACP「started by Zed」 | **已過時**。現在由 Zed 與 JetBrains 共同治理，目標是轉入獨立基金會，目前不在 AAIF |
| A2A（a2a-protocol.org） | 網址正確。另需補充：A2A 已從 LF 專案變成 AAIF 的 Growth Stage 專案（2026-08-27） |
| MCP 的 roots／sampling 屬於分享情境的功能 | **已過時**。`2026-07-28` 已把 Roots 與 Sampling 列為 Deprecated |

---

## 10. 未確認／待查

- **Claude Code 的 AGENTS.md 行為**只有 AGENTS.md repo 的 issue #244 作為依據，包括版本 2.1.277 與 `CLAUDE.md` 存在時的壓制規則。需要由 Claude Code 研究者用 `code.claude.com/docs/en/memory` 確認。
  - **已解決（彙整階段，2026-12-14）**：官方 memory 頁面證實了版本 2.1.277 與壓制規則（見 [01-claude-code.md](01-claude-code.md) §2）。本機實測（2.1.346）也得到相同行為（見 [09-local-verification.md](09-local-verification.md) §3）。
- **AGENTS.md #91 的關閉原因不明**（2026-12-13 由提案者關閉，沒有說明）。也沒有查到其他工具是否採用 `~/.config/agents/AGENTS.md`。
- **AGENTS.md #251 的說法沒有核實**：它說 `openai/codex` repo 已移除自己的 `AGENTS.md`，導致官網範例連結 404。
- **Agent Plugins 1.0.0 的發布日期**：第三方報導說是 2026-08-06，spec repo 沒有 release 或 tag 可以佐證。GitHub changelog「Agent Plugins 1.0 in VS Code, Copilot CLI, and the Copilot app」只看到標題，沒有讀全文。
- **AAIF 專案清單**只取自 2026-10-22 公告。`aaif.io/projects` 頁面是動態載入的，抓不到清單。
- **MCP 擴充矩陣**由社群維護，可能落後實際狀況。MCP 是否完全沒有其他官方 client 清單，只以 `/clients` 被導向為證據。
- **以下 MCP SEP 是否合併沒有查**：[#2779「Configuration-Level Credential References」](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/2779)（已關閉）、SEP-2127 MCP Server Cards。
- **ACP v2 Preview** 的實作者中，四個目標工具支援的是 v1 還是 v2，ACP 清單沒有標示。
- **Hooks 標準**只做了一輪搜尋，沒有找到正式提案，不排除存在小型草案。
- **`skills-ref` 是否已上 PyPI**：只依據 issue #114 仍 open 來推論，沒有直接查 PyPI。
- **A2A TSC 成員與「150+ organizations」**取自 A2A 自己的部落格與文件，沒有交叉驗證。
- **`llms.txt` 提案版本號**：抓取摘要提到「v2.1」，沒有在原頁面逐字核對。

---

## 11. 來源

**AGENTS.md**

- [agents.md](https://agents.md/)
- [agentsmd/agents.md repo](https://github.com/agentsmd/agents.md)、[CompatibilitySection.tsx](https://github.com/agentsmd/agents.md/blob/main/components/CompatibilitySection.tsx)、[HowToUseSection.tsx](https://github.com/agentsmd/agents.md/blob/main/components/HowToUseSection.tsx)、[Technical_Charter.pdf](https://github.com/agentsmd/agents.md/blob/main/Technical_Charter.pdf)
- Issues／PR（issue／討論）：[#1](https://github.com/agentsmd/agents.md/issues/1)、[#9](https://github.com/agentsmd/agents.md/issues/9)、[#10](https://github.com/agentsmd/agents.md/issues/10)、[#11](https://github.com/agentsmd/agents.md/issues/11)、[#34](https://github.com/agentsmd/agents.md/issues/34)、[#39](https://github.com/agentsmd/agents.md/issues/39)、[#53](https://github.com/agentsmd/agents.md/issues/53)、[#71](https://github.com/agentsmd/agents.md/issues/71)、[#91](https://github.com/agentsmd/agents.md/issues/91)、[#105](https://github.com/agentsmd/agents.md/issues/105)、[#124](https://github.com/agentsmd/agents.md/issues/124)、[#135](https://github.com/agentsmd/agents.md/issues/135)、[#179](https://github.com/agentsmd/agents.md/issues/179)、[#185](https://github.com/agentsmd/agents.md/issues/185)、[#211](https://github.com/agentsmd/agents.md/issues/211)、[PR #243](https://github.com/agentsmd/agents.md/pull/243)、[#244](https://github.com/agentsmd/agents.md/issues/244)、[#251](https://github.com/agentsmd/agents.md/issues/251)

**AAIF／Linux Foundation**

- [LF：AAIF 成立新聞稿（2025-12-09）](https://www.linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation)
- [AAIF：four new projects（2026-10-22）](https://aaif.io/news/agentic-ai-foundation-announces-four-new-projects)

**Agent Skills**

- [specification](https://agentskills.io/specification)、[home](https://agentskills.io/home)、[client showcase](https://agentskills.io/clients)、[adding-skills-support](https://agentskills.io/client-implementation/adding-skills-support)
- [agentskills/agentskills repo](https://github.com/agentskills/agentskills)、[GOVERNANCE.md](https://github.com/agentskills/agentskills/blob/main/GOVERNANCE.md)、[MAINTAINERS.md](https://github.com/agentskills/agentskills/blob/main/MAINTAINERS.md)、[clients.jsx](https://github.com/agentskills/agentskills/blob/main/docs/snippets/clients.jsx)、[skills-ref](https://github.com/agentskills/agentskills/tree/main/skills-ref)
- Issues（issue／討論）：[#15](https://github.com/agentskills/agentskills/issues/15)、[#27](https://github.com/agentskills/agentskills/issues/27)、[#42](https://github.com/agentskills/agentskills/issues/42)、[#46](https://github.com/agentskills/agentskills/issues/46)、[#105](https://github.com/agentskills/agentskills/issues/105)、[#110](https://github.com/agentskills/agentskills/issues/110)、[#114](https://github.com/agentskills/agentskills/issues/114)、[#255](https://github.com/agentskills/agentskills/issues/255)、[#514](https://github.com/agentskills/agentskills/issues/514)

**MCP**

- 規格 `2026-07-28`：[spec index](https://modelcontextprotocol.io/specification/2026-07-28)、[changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)、[versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)、[transports](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports)
- [releases](https://github.com/modelcontextprotocol/modelcontextprotocol/releases)
- 擴充：[Skills extension](https://modelcontextprotocol.io/extensions/skills/overview)、[Extension client matrix](https://modelcontextprotocol.io/extensions/client-matrix)、[client-matrix.mdx 原始檔](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/extensions/client-matrix.mdx)
- [Registry about](https://modelcontextprotocol.io/registry/about)、[GOVERNANCE.md](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/GOVERNANCE.md)
- Issues／SEP（issue／討論）：[#292](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/292)、[SEP-2633](https://github.com/modelcontextprotocol/modelcontextprotocol/pull/2633)、[#2219](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/2219)

**ACP**

- 入門：[introduction](https://agentclientprotocol.com/get-started/introduction)、[agents](https://agentclientprotocol.com/get-started/agents)、[clients](https://agentclientprotocol.com/get-started/clients)、[registry](https://agentclientprotocol.com/get-started/registry)
- 協定 v2：[v2 migration](https://agentclientprotocol.com/protocol/v2/migration)、[subagents](https://agentclientprotocol.com/protocol/v2/subagents)、[session-list](https://agentclientprotocol.com/protocol/v2/session-list)
- 治理與發布：[governance](https://agentclientprotocol.com/community/governance)、[MAINTAINERS.md](https://github.com/agentclientprotocol/agent-client-protocol/blob/main/MAINTAINERS.md)、[releases](https://github.com/agentclientprotocol/agent-client-protocol/releases)

**A2A**

- [a2a-protocol.org/latest](https://a2a-protocol.org/latest/)、[llms.txt](https://a2a-protocol.org/llms.txt)、[llms-full.txt](https://a2a-protocol.org/llms-full.txt)
- [a2a-joins-aaif.md](https://github.com/a2aproject/A2A/blob/main/docs/blog/posts/a2a-joins-aaif.md)、[releases](https://github.com/a2aproject/A2A/releases)

**Agent Plugins**

- [agent-plugins.org](https://agent-plugins.org/)、[specification](https://agent-plugins.org/specification)、[implement a client](https://agent-plugins.org/client-implementers/implement-an-agent-plugins-client)
- [compatible-clients.ts](https://github.com/agentplugins/agent-plugins-site/blob/main/lib/compatible-clients.ts)、[GOVERNANCE.md](https://github.com/agentplugins/agent-plugins-spec/blob/main/GOVERNANCE.md)
- [GitHub changelog 2026-08-12](https://github.blog/changelog/2026-08-12-agent-plugins-1-0-in-vs-code-copilot-cli-and-the-copilot-app)（release notes，未讀全文）
- [ASUS-Display/asus-display-control](https://github.com/ASUS-Display/asus-display-control)（同時提供兩種格式的實例；commit `b991646`，只讀取檔案）

**其他**

- [llmstxt.org](https://llmstxt.org/)
- 第三方／未驗證：[speakeasy-api/agenthooks](https://pkg.go.dev/github.com/speakeasy-api/agenthooks)、[Checkmarx/ast-cx-hooks](https://pkg.go.dev/github.com/Checkmarx/ast-cx-hooks)、[dotagents](https://awesome.ecosyste.ms/projects/github.com%2Fbgreenwell%2Fdotagents)、[oh-my-agent AGENTS_SPEC](https://raw.githubusercontent.com/first-fluke/oh-my-agent/HEAD/docs/AGENTS_SPEC.md)
