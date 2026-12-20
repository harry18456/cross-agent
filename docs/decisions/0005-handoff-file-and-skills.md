# 0005 任務交接：根目錄的 HANDOFF.md 加兩個 skill

- 狀態：已實測
- 日期：2026-12-19
- 修訂：2026-12-19。交接檔從 `.agents/HANDOFF.md` 改到 repo 根目錄的 `HANDOFF.md`（`18` §5.2）。
- 修訂：2026-12-19。`resume` 改成：做完 Next steps 並驗證通過後，先把交接檔設成 `done`，再做其他步驟；只在專案規則或使用者要求時才 commit 或 push（`18` §8）。修改後重新實測通過（`18` §8.6）。
- 對應：`../README.md`「開放問題」問題 5

## 決定

1. 進行中的任務狀態寫在 repo 根目錄的 `HANDOFF.md`。
2. 兩個共用 skill 放在 `.agents/skills/`：
   - `handoff`：寫交接檔。
   - `resume`：讀交接檔，確認現況，然後繼續。
3. `AGENTS.md` 規定：開始工作前，若有 `status: open` 的交接檔，先讀它。這是 skill 沒被觸發時的第二道保險。
4. 交接檔不進 git。`.gitignore` 寫 `/HANDOFF.md`。它是暫時的工作狀態，不是知識。完成的決定要寫進 `docs/`。
5. `handoff` 的完成條件包含兩項：
   - 只寫專案自己的指令。不寫個人環境的包裝指令。
   - 存成沒有 BOM 的 UTF-8。

## 原因

| 事實 | 來源 |
|---|---|
| Anthropic 與 OpenAI 對長任務的建議相同：狀態寫進 repo 內的檔案，不依賴對話紀錄 | `08` |
| 真正的 session 轉移只找到 Claude Code 與 Codex 之間的通道。沒有找到匯入 `agy` 或 Copilot CLI 的官方通道。第三方工具 `cass` 自稱能續接 `agy`，沒有驗證 | `08` §0 第 3 點、§B2 |
| 對話紀錄的格式被官方標為不穩定 | README「Session 與互相呼叫」 |
| 多 agent 工作區的交接，也是交出一段 prompt 或一個檔案路徑 | `14` §2 |
| 四個工具都讀 `.agents/skills/`（Claude 經由 junction） | `0003` |
| Codex 的 `workspace-write` 沙盒把 `.agents/` 當成唯讀，和 `.git/` 一樣。根目錄的檔可以寫 | `18` §5.2 |

## 不選的做法

- **`.agents/HANDOFF.md`。** Codex 寫不進去（`18` §5.2）。
  - 把 `.agents` 加進 Codex 的 `writable_roots` 可以解決。
  - 代價：`.agents/skills/` 也會變成可寫，失去 Codex 對 skills 的保護。
- **其他隱藏目錄，例如 `.handoff/`。** Codex 可以寫，但人和 agent 都不容易看到。
- **session 轉換工具**，例如 Codex 的 `/import`、`continues`。
- **GitHub Issues 或 Linear 當交接載體。** 實務者有人這樣做（`15` §3）。它適合跨機器或團隊。個人在同一台機器換 agent 時，檔案比較簡單，也不需要網路與帳號。

## 代價與風險

- 交接品質取決於 agent 寫得好不好。skill 規定了格式與必要的段落。
- agent 可能不自動使用 skill。`AGENTS.md` 的規則是第二道保險。
- 交接檔可能過時。`resume` 要求先執行交接檔中的驗證指令，確認現況再繼續。
- 使用者的全域設定會影響交接檔。實測中，Codex 依全域指令把 `rtk proxy` 寫進交接檔，下一棒照抄（`18` §5.2）。完成條件因此要求只寫專案自己的指令。
- 根目錄多一個檔。它被 git 忽略，只在交接期間存在。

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

- 樣本數少：接力 2 輪；對照組 1 次；隱性觸發英文 1 次，繁體中文的交接與接手各 1 次（`18` §10）。
- Copilot CLI 沒有測。這台機器登入的 GitHub 帳號不能執行 Copilot CLI（`16`）。
