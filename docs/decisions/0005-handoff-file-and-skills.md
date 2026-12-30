# 0005 任務交接：根目錄的 HANDOFF.md 加兩個 skill

- 狀態：已實測
- 日期：2026-12-19
- 修訂：2026-12-19。交接檔從 `.agents/HANDOFF.md` 改到 repo 根目錄的 `HANDOFF.md`（`18` §5.2）。
- 修訂：2026-12-19。`resume` 改成：做完 Next steps 並驗證通過後，先把交接檔設成 `done`，再做其他步驟；只在專案規則或使用者要求時才 commit 或 push（`18` §8）。修改後重新實測通過（`18` §8.6）。
- 修訂：2026-12-26。補上三個缺口：交接前沒有存檔點、關閉後沒解決的事會遺失、突然中斷時沒有交接檔。依據是一次真實的交接（「2026-12-26 的修訂」）。修改後實測通過（`18` §13）。
- 修訂：2026-12-30。Claude Code plugin 在 session 開始時提醒有沒有 open 的交接檔。它只提醒，不寫交接檔（「2026-12-30 的修訂」）。
- 對應：`../README.md`「開放問題」問題 5

## 決定

1. 進行中的任務狀態寫在 repo 根目錄的 `HANDOFF.md`。
2. 兩個共用 skill 放在 `.agents/skills/`：
   - `handoff`：寫交接檔。寫完之後，有沒 commit 的變更時，直接問使用者要不要 commit。關閉之前，先把沒解決的事搬進 `docs/`。
   - `resume`：讀交接檔，確認現況，然後繼續。沒有 `open` 的交接檔時，先看有沒有沒 commit 的變更；有的話，當成被中斷的工作。
3. `AGENTS.md` 規定：開始工作前，若有 `status: open` 的交接檔，先讀它。這是 skill 沒被觸發時的第二道保險。
4. 交接檔不進 git。`.gitignore` 寫 `/HANDOFF.md`。它是暫時的工作狀態，不是知識。完成的決定要寫進 `docs/`。
5. `handoff` 的完成條件包含兩項：
   - 只寫專案自己的指令。不寫個人環境的包裝指令。
   - 存成沒有 BOM 的 UTF-8。
6. `AGENTS.md` 規則 2：決定一做出來就寫進 `docs/`，早於依賴它的程式。突然中斷時沒有機會寫交接檔，留下來的只有檔案。

## 原因

| 事實 | 來源 |
|---|---|
| Anthropic 與 OpenAI 對長任務的建議相同：狀態寫進 repo 內的檔案，不依賴對話紀錄 | `08` |
| 真正的 session 轉移只找到 Claude Code 與 Codex 之間的通道。沒有找到匯入 `agy` 或 Copilot CLI 的官方通道。第三方工具 `cass` 自稱能續接 `agy`，沒有驗證 | `08` §0 第 3 點、§B2 |
| 對話紀錄的格式被官方標為不穩定 | README「Session 與互相呼叫」 |
| 多 agent 工作區的交接，也是交出一段 prompt 或一個檔案路徑 | `14` §2 |
| 四個工具都讀 `.agents/skills/`（Claude 經由 junction） | `0003` |
| Codex 的 `workspace-write` 沙盒把 `.agents/` 當成唯讀，和 `.git/` 一樣。根目錄的檔可以寫 | `18` §5.2 |

## 2026-12-26 的修訂

依據是一個真實的新專案（和 `0013` 是同一個）。Claude Code 寫完第一版，交給 Codex 驗證與補文件，再回到 Claude Code。

| 看到的事 | 改法 |
|---|---|
| 第一版沒有 commit 就交給 Codex。回來之後 `git diff` 分不出 Codex 改了什麼，只能看檔案的修改時間。Claude Code 提醒過還沒 commit，也寫進 Open questions，但沒有直接問使用者 | `handoff` 的最後一步是一個直接的問題 |
| Codex 把交接檔設成 `done`，Open questions 還有三條。其中「沒在 Mac 上執行過」等三件事當時不在 `docs/`。下一個 agent 看到 `done` 就不會再讀 | 關閉前搬進 `docs/`，Open questions 寫 `None` |
| 技術決定的文件，是使用者要求交接之後才寫的。寫程式的途中沒有寫 | 規則 2：先寫決定，再寫程式 |

- `resume` 原本規定：交接檔不存在或是 `done` 時，就沒有事要接。突然中斷之後，很可能正是這個狀態。
- commit 的問題放在最後，因為先問的話，沒有人回答或額度用完時，連交接檔都沒有。

## 2026-12-30 的修訂

`xa hook session-start` 在有 `status: open` 的交接檔時印一行提醒。Claude Code plugin 的 `SessionStart` hook 呼叫它（`0014`）。

- 提醒現在有三道：skill 被自動觸發、`AGENTS.md` 的規則、hook 的這一行。
- 沒做過 `xa init` 的專案沒有前兩道。裝了 plugin 的 Claude Code 在這種專案只有第三道。
- 這一行只說有交接檔，以及接手的步驟在哪裡。它不印交接檔的內容。它要模型先告訴使用者，使用者要接續時才照做：hook 也會在別人的 repo 執行，xa 不知道檔案是誰寫的。
- 下面「用 hook 自動存交接檔」仍然不選，原因不變：hook 不知道對話裡的決定。
- 只有 Claude Code 有這個 hook。其他三個工具沒有（`0014` 第 7 點）。

## 不選的做法

- **`.agents/HANDOFF.md`。** Codex 寫不進去（`18` §5.2）。
  - 把 `.agents` 加進 Codex 的 `writable_roots` 可以解決。
  - 代價：`.agents/skills/` 也會變成可寫，失去 Codex 對 skills 的保護。
- **其他隱藏目錄，例如 `.handoff/`。** Codex 可以寫，但人和 agent 都不容易看到。
- **session 轉換工具**，例如 Codex 的 `/import`、`continues`。
- **agent 自己 commit 當存檔點。** 要不要提交、提交什麼，由使用者決定。專案可以在 `AGENTS.md` 寫規則，讓 agent 不用問。
- **用 hook 自動存交接檔。** 四個工具的 hook 沒有共同的格式（`../README.md`「Hooks、subagent、plugin」），而且 hook 不知道對話裡的決定。
- **GitHub Issues 或 Linear 當交接載體。** 實務者有人這樣做（`15` §3）。它適合跨機器或團隊。個人在同一台機器換 agent 時，檔案比較簡單，也不需要網路與帳號。

## 代價與風險

- 交接品質取決於 agent 寫得好不好。skill 規定了格式與必要的段落。
- agent 可能不自動使用 skill。`AGENTS.md` 的規則是第二道保險。
- 交接檔可能過時。`resume` 要求先執行交接檔中的驗證指令，確認現況再繼續。
- 使用者的全域設定會影響交接檔。實測中，Codex 依全域指令把 `rtk proxy` 寫進交接檔，下一棒照抄（`18` §5.2）。完成條件因此要求只寫專案自己的指令。
- 根目錄多一個檔。它被 git 忽略，只在交接期間存在。
- 突然中斷時（當機、額度用完）沒有交接檔。留下來的只有 git 看得到的變更與 `docs/`。規則 2 只能減少遺失：決定還沒寫下來就中斷，還是會不見。
- 專案原本就有 `AGENTS.md` 或 `CLAUDE.md` 時，`xa init` 只加兩條交接規則（`0012`），不加規則 2。
- 已經執行過 `xa init` 的專案不會拿到新版的 skill，因為 `xa init` 跳過已存在的檔案。要自己複製。
- Codex 的 `workspace-write` 沙盒不能寫 `.git/`（`18` §5.2）。它不能自己 commit，所以 skill 要它把指令交給使用者。

## 驗證

`18` E3 的結果：

| 項目 | 結果 |
|---|---|
| Codex → Claude Code → `agy` 三棒接力 | 2 輪都成功。測試全過，三個約定都遵守，沒有重做前一步 |
| 對照組：只留交接檔 | 約定仍被遵守 |
| 對照組：交接檔與 `docs/` 都拿掉 | Claude Code 違反約定 |
| 隱性觸發：prompt 不提 skill 名稱 | 三個工具都用了 `handoff` |
| 隱性觸發（繁體中文）：交接與接手各 1 次 | 三個工具都用了 `handoff` 與 `resume`。`agy` 接手第 1 次自己決定 commit，被權限擋下後回合結束，交接檔沒關（`18` §8） |
| 修改 `resume` 後重測接手（繁體中文；`agy` 用同樣的窄權限） | 三個工具都先關交接檔，都沒有嘗試 commit（`18` §8.6） |
| 突然中斷，修訂前的文字（Claude Code 與 `agy` 互相接手） | 三個決定都不在檔案裡。接手的工具兩次都違反其中兩個，專案自己的測試卻全過（`18` §13.3） |
| 突然中斷，修訂後的文字（同上） | 三個決定與原因都在 `docs/`。接手後的檢查全過 |
| 帶著沒解決的事關閉（三個工具） | 都搬進 `docs/`，Open questions 是 `None`，直接問要不要 commit，沒有自己 commit（`18` §13.4） |
| 交接後問 commit（Claude Code） | 先寫好交接檔，最後才問 |

- 樣本數少：接力 2 輪；對照組 1 次；隱性觸發英文 1 次，繁體中文的交接與接手各 1 次（`18` §10）。2026-12-26 的項目每一格 1 次。
- `resume` 先看 `git status` 的修改，沒有測出差別：修訂前的文字下，兩個工具也自己看了 `git status`（`18` §13.3）。留著它，是因為原本的文字說沒有事要接，和該做的事相反。
- Copilot CLI 沒有測。這台機器登入的 GitHub 帳號不能執行 Copilot CLI（`16`）。
