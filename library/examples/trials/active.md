# Active Trials（範例）

> mock 範例：trial 帳本的格式照真實的寫，這筆 trial 是虛構的。實際使用時帳本放在 `~/Desktop/projects/.claude/trials/active.md`，由 trial-review hook 讀 H2 日期提醒到期。

格式：每筆 trial 保留一個 H2，標題格式為 `## <name> (YYYY-MM-DD)`，括號內是複查日期。三個固定索引欄位依序為 `started`、`status`、`detail`。長文放在 `trials/active/<slug>-<started>.md`。目錄、檔案追蹤狀態和復原方式等環境事實要當場驗，不沿用過期描述。

### 開場建議

在[明細](/library/examples/trials/active/demo-linter-2026-01-05.md)的 `detail-key`、`detail-title` 兩行之後，每行放一個欄位，先寫開場建議，再放其他欄位。這份範例沒填建議，到期提醒會顯示「一般起手（尚未標記）」。

- `review-start: general` 表示一般起手。若需強模型，填 `review-start: strong`，下一行寫理由，例如 `review-start-reason: 兩次測量結果互相矛盾`。缺理由時顯示「建議資料待補」。
- 可另寫 `review-start-gap: 缺下一輪樣本`。資料缺口本身不代表需要強模型，提醒也不會自動切換模型。

### 本人親看

如果本人點名要親自決定，在明細檔頭加 `review-owner: human`。`review-owner-quote` 只記錄點名原話。即使其他項目交給 agent 自決，[檢討指令](/library/folder-level/.claude/commands/trial-review.md)仍要求把這一項標成「本人親看」，留給本人逐題拍板。到期提醒不代為判定或結案。

### 格式與時間鎖規範

- 認領時先核對明細身分，再在 H2 下一行放時間鎖。交接時將這個 marker 原位替換成指針，放在固定欄位之前；接手者重新認領後才可續查。
- 時間鎖格式為 `<!-- trial-review-lock:v1 session=<session> claimed_at=<起始> expires_at=<到期> -->`。用整秒 UTC，期限為起始後 24 小時。同一項只能有一個有效認領者。
- 交接要先寫完整 checkpoint，重查自己仍持有有效時間鎖，再用同一次精確修改把 marker 換成 `` - review-handoff: `review-evidence/<YYYY-MM-DD>-<session 前 8 碼>.md#trial-<slug>-<started>` ``。失敗時保留原鎖，不先釋放再補指針。
- 延期時總表的 `review-log` 只留最新一行。先將舊行依原順序逐字保存到核對過的明細檔 `## review-log 歷史（自 active.md 搬入 2026-12-12）` 段，再用認領時的快照執行 `extend`。若無法核對明細，不改總表。

## demo-linter (2026-01-12)
- started: 2026-01-05
- status: active
- detail: `active/demo-linter-2026-01-05.md`

## 結案 SOP

以下是自己的帳本接好後的操作，不要在範例上做正式結案。依[檢討指令](/library/folder-level/.claude/commands/trial-review.md)在認領後、研究前用 `snapshot` 保存本項原文。讀者明確同意結案後，先用 `validate` 核對同一份快照、認領者和期限。任一不符就停，不重取快照套用原決定。

1. **Verdict 段**：先讀 `detail` 指針，在長段檔開頭加 `### ✅ [結案 YYYY-MM-DD · <一句結論>] <原標題> (原 review YYYY-MM-DD)` 標題 + verdict 段。
2. **封存後才移除**：確認 `~/Desktop/projects/.claude/trials/archived.md` 尚無這筆封存，再追加完整段落。若已存在，先核對內容，不重複追加。確認封存相符後，才用[寫回工具](/library/folder-level/.claude/hooks/trial-writeback.py)的 `close` 和原快照從 `active.md` 移除本項。工具不會代查封存檔或索引。
3. **核對索引**：缺行時才用 `python3 ~/.claude/scripts/ledger-lifecycle/ledger-index.py append` 補入封存項目。執行 `reconcile`，差異為零才搬資源。
4. **資源資料夾搬遷**：執行 `python3 ~/Desktop/projects/.claude/hooks/trial-archive-resources.py <trial-slug>` 搬移試用資源，再把新格式長段檔從 `active/` 搬到 `archive/<trial-slug>/closed-detail.md`。
5. **配套 memory promote（選做）**：有跨任務可轉移的規則才 append 進對應 memory。

---

## 缺少明細的反例

下列引文只示範錯誤情形。第二個工具沒有明細檔。如果把這四行去掉引用符號後放進試跑帳本，到了複查日就會看到 `detail-missing`。

> ## demo-formatter (2026-01-19)
> - started: 2026-01-12
> - status: active
> - detail: `active/demo-formatter-2026-01-12.md`
