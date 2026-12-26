### 2.98.1 Multi-target finalize：整組一次選席與容量裁決（多目標才跑）

Step 2.05 已備妥目標與材料，整組只選一次角度（不因目標數增加複製審查）；使用者回覆後把選席與容量裁決寫回同一份 `$PREPARATION_PATH`，**不必重跑整份 prepare**：

```bash
PREPARATION_JSON=$(python3 ~/.claude/scripts/pr-review-targets.py finalize <<JSON
{"preparation_path": "$PREPARATION_PATH",
 "selection": [{"seat": "<matrix cell>", "angle": "<matrix column>"}],
 "adjudication": {"review_set": "accept-incomplete",
                  "<target_identity>": "accept-incomplete"}}
JSON
)
```

- **容量門檻**：沿 `FILE_COUNT > 15` OR `DIFF_LINES > 800` 同時計算逐目標（`capacity.targets`，以 `target_identity` 裁決）與整組加總（`capacity.review_set`，以固定 key `review_set` 裁決；檔數只算 source，但 `diff_lines` 含 non-source 故偏保守）。**任一超界先由使用者裁定**；沒有裁決就不啟動應等待該裁決的席位（以 `capacity.unresolved` 非空為阻擋），也不能把未執行的角度標成通過。
- `division_of_labor` 逐席分列主責材料、額外 context 與共用材料體積。
- 僅準備狀態為 `READY` 時接受 finalize；`BLOCKED`／`NEEDS_INPUT`／已取消回 `PREPARATION_NOT_READY`。

**派工授權與確認**（每階段派工前跑同一道閘；`/pr-review` 不套用共用原則的兩層授權，不分 Claude 側或外部席）：
- **使用者本輪明確確認**（`confirmation` 帶當則 message）且無未裁決容量超界 → `allowed:true`、`reason: confirmed`。
- **沒有確認**：不論選的是哪一種席位，一律回 `awaiting-confirmation`，不放行；容量超界未裁決 → 不論選的是哪一層席位都回 `awaiting-adjudication`（確認不能代替裁決；需要等裁決的席位不派、報告「這次審查範圍」把它們列為未完成）。
- 其餘狀態依狀態回對應原因碼（`cancelled`／`preparation-blocked`／`no-net-diff`／`selection-required`），不放行；若讀到舊版狀態檔缺 `selection` 或 `capacity` 資料時回 `awaiting-confirmation`，不放行。

```bash
python3 ~/.claude/scripts/pr-review-targets.py authorize-dispatch <<JSON
{"preparation_path": "$PREPARATION_PATH", "confirmation": null}
JSON
# allowed:true: confirmed
# allowed:false: awaiting-confirmation / awaiting-adjudication / selection-required / preparation-blocked / cancelled / no-net-diff
```

使用者取消本輪時：

```bash
python3 ~/.claude/scripts/pr-review-targets.py cancel <<JSON
{"preparation_path": "$PREPARATION_PATH"}
JSON
# 只刪 helper 自己建立、且經 resolve containment 證明位於 <state_root>/materials/<run_id>/ 的材料；
# review_root 一律不刪（留給 Step 7 git worktree remove）；被竄改指向外部回 STATE_MATERIALS_OUT_OF_SCOPE。
```

`authorize-dispatch` 回 `allowed:true` 前不得進入 Step 3；沒有使用者本輪的明確確認，授權程式不會放行。完成後接 Step 3 dispatch checklist。
