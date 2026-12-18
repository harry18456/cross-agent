# 0005 任務交接：.agents/HANDOFF.md 加兩個 skill

- 狀態：已決定
- 日期：2026-12-19
- 對應：`../README.md`「開放問題」問題 5

## 決定

1. 進行中的任務狀態寫在 `.agents/HANDOFF.md`。
2. 兩個共用 skill 放在 `.agents/skills/`：
   - `handoff`：寫交接檔。
   - `resume`：讀交接檔，確認現況，然後繼續。
3. `AGENTS.md` 規定：開始工作前，若有 `status: open` 的交接檔，先讀它。這是 skill 沒被觸發時的第二道保險。
4. 交接檔不進 git。它是暫時的工作狀態，不是知識。完成的決定要寫進 `docs/`。
5. 不用 session 轉換工具，例如 Codex 的 `/import`、`continues`。
6. 不用 GitHub Issues 或 Linear 當交接載體。實務者有人這樣做（`15` §3）。它適合跨機器或團隊；個人在同一台機器換 agent 時，檔案比較簡單，也不需要網路與帳號。

## 原因

| 事實 | 來源 |
|---|---|
| Anthropic 與 OpenAI 對長任務的建議相同：狀態寫進 repo 內的檔案，不依賴對話紀錄 | `08` |
| 真正的 session 轉移只存在 Claude Code 與 Codex 之間 | `08` |
| 對話紀錄的格式被官方標為不穩定 | README「Session 與互相呼叫」 |
| 多 agent 工作區的交接，也是交出一段 prompt 或一個檔案路徑 | `14` §2 |
| 四個工具都能讀寫 repo 內的檔案，也都讀 `.agents/skills/`（Claude 經由 junction） | `0003` |

## 代價與風險

- 交接品質取決於 agent 寫得好不好。skill 規定了格式與必要的段落。
- agent 可能不自動使用 skill。`AGENTS.md` 的規則是第二道保險。
- 交接檔可能過時。`resume` 要求先執行交接檔中的驗證指令，確認現況再繼續。

## 驗證

- `18` E3：Codex → Claude Code → `agy` 三棒接力。
  - 對照組：拿掉交接檔，看約定是否仍被遵守。
  - 隱性觸發：不提 skill 名稱，看工具會不會自己用它。
