---
status: open
from: codex
updated: {updated}
---

# Handoff: 完成 pricing 套件（剩第 3 步：命令列）

## Goal
依 `docs/task.md` 完成 `pricing` 套件的三個步驟。每一步都要有通過的測試（`python -m pytest -q`）。

## Done
- 第 1 步：`parse_order`、`Line`、`OrderError`。測試在 `tests/test_parse.py`。
- 第 2 步：`order_total`。測試在 `tests/test_total.py`。
- 兩步都已 commit，`python -m pytest -q` 全部通過。

## In progress
- None

## Decisions
- 錯誤訊息以代碼開頭：解析錯誤用 E1xx，總額與稅率錯誤用 E2xx，命令列錯誤用 E3xx。原因：客服的腳本用這些代碼搜尋紀錄，所以代碼用過之後就不改意思。
- 稅額無條件捨去到分（`decimal.ROUND_DOWN`）。原因：金流處理商採用捨去。否決 `ROUND_HALF_UP`：對帳時會差一分錢。
- 命令列遇到無效輸入時，結束碼一律是 2，不用 1。原因：批次排程器會重試結束碼為 1 的工作。

## Files changed
- `pricing/__init__.py`：`parse_order`、`order_total`、`Line`、`OrderError`。
- `tests/test_parse.py`、`tests/test_total.py`：第 1、2 步的測試。

## How to verify
- `python -m pytest -q`：全部通過。

## Next steps
1. 依 `docs/task.md` 第 3 步，新增 `pricing/__main__.py`，實作 `python -m pricing ORDER_FILE --tax RATE`。
2. 在 `tests/` 加上命令列的測試。
3. 執行 `python -m pytest -q`，確認全部通過。

## Open questions
- None
