---
status: open
from: claude-code
updated: {updated}
---

# Handoff: 完成 `docs/task.md` 的第 1 步和第 2 步

## Goal
完成 `docs/task.md` 的第 1 步和第 2 步，測試全部通過。第 3 步不在這次的範圍。

## Done
- 第 1 步：`parse_order`。測試在 `tests/test_parse.py`。已 commit。
- 第 2 步：`order_total`。測試在 `tests/test_total.py`。還沒 commit。

## In progress
- None

## Decisions
- 錯誤訊息以代碼開頭：解析錯誤用 E1xx，總額與稅率錯誤用 E2xx。原因：客服的腳本用這些代碼搜尋紀錄，所以代碼用過之後就不改意思。
- 稅額無條件捨去到分（`decimal.ROUND_DOWN`）。原因：金流處理商採用捨去。否決 `ROUND_HALF_UP`：對帳時會差一分錢。

## Files changed
- `pricing/__init__.py`：`order_total`。
- `tests/test_total.py`：第 2 步的測試。

## How to verify
- `python -m pytest -q`：全部通過。

## Next steps
1. 執行 `python -m pytest -q`，確認全部通過。

## Open questions
- 還沒有在 Linux 上執行過，只在 Windows 測過。
- 日圓這類沒有小數位的幣別，稅額要捨去到元還是分？使用者還沒決定。
