## Step 4.8: 整組 findings 後處理與群組報告（多目標才跑）

多目標（及所有 `kind: range` 範圍模式）跑本步；單輸入沿 Step 4.7 直接進 Step 5（中間只經 Step 4.9 失敗模式標記；報告格式與 UID 一律不變）。整組 findings 沿既有 CC／非 CC、consensus、strict-liability 與獨立複查規則分流，**不按 repo 複製整套**；正式規格（C4）結果仍先經 reducer 核驗才納入，未核驗記 `refused` 不進報告。

```bash
GROUP_JSON=$(python3 ~/.claude/scripts/pr-review-group-report.py reconcile <<JSON
{"set_identity": "<Step 2.05 的 set_identity>",
 "targets": [{"target_identity": "<身分>", "head": "<full SHA>", "base": "<full SHA>",
   "version_state": "current | drifted | unavailable"}],
 "findings": [{"target_identity": "<身分>", "file": "<repo-relative>", "line": 1,
   "anchor": "<verbatim anchor>", "root_cause": "<normalized>", "source": "cc | codex | gemini | web | spec-compliance",
   "strict_liability": false,
   "verification_verdict": "CONFIRMED | REFUTED | PARTIAL | OUT_OF_SCOPE | INCONCLUSIVE | <empty>",
   "verification_evidence": "<current file:line／search evidence>",
   "original_severity": "CRITICAL | HIGH | MEDIUM | LOW | <empty>",
   "corrected_severity": "CRITICAL | HIGH | MEDIUM | LOW | <empty>",
   "severity_reason": "<impact-based reason or empty>"}],
 "prior_report": {"set_identity": "<前輪 set_identity 或 null>",
   "findings": [{"target_identity": "<身分>", "file": "<path>", "anchor": "<anchor>",
     "root_cause": "<cause>", "action": "auto-fix | ask-user | no-op", "finding_uid": "<legacy 20-hex 或 null>"}]},
 "recheck_responses": {"<finding_uid>": {"status": "FIXED | STILL_OPEN | STALE", "evidence": "<current file:line／test>"}}}
JSON
)
```

- **重要性上限送前生效**：送 `reconcile` 前若尚未讀 `~/.claude/references/pr-review/report-template.md`，先讀之並於此處先套用 Action Items 的重要性上限（Severity calibration 第 4 項）：判成立但不重要者，同一根因每來源 `suggestion` 皆降不高於 Nice to Have、`severity_reason` 寫「重要性：<條目編號>＋理由」。
- **去重帶目標身分**：不同 target 即使同 file／line／anchor／root cause 也保持各自一條，**僅輸入明示同一 `failure_chain_id` 且 root cause 相同**才合成跨 repo 多位置 finding。Step 4.1 `cc_verdict`/`cc_evidence` 與 Step 4.2 `codex_verdict`/`codex_evidence` 先映成標準欄位（不寫 source-specific 欄進 schema 3），保留於 `perspectives` 與「來源與分歧」表。逐位置 finding_uid 在既有 20-hex 輸入前加上 canonical 目標身分；跨 target 群組 `F-xx finding_uid` 用完整位置集合算 `group_id`（位置表保留逐位置 UID）。單 PR 的既有 UID 與報告格式 byte-for-byte 不變。
- **Schema 3 Markdown 與交易發布**：寫 `**Report projection schema**: 3`、`**Review set identity**`、`**Target versions**`（`head|base|state`）至 `$REPORT_DIR/sets/set-<stable-id>-review.audit.draft.md`，經 Step 6 `pr-review-report-projection.py` 成對發布至 `.audit.md`／`.md`（group helper **不得直接寫任何 final path**）。set 身分／目標清單不符或 schema 不是 3 一律拒絕；重審同組時覆蓋前自動備份舊檔為 `<原名>.<UTC 時間戳>.bak.md`（身分比對看 set identity、不看版本清單，備份不自動刪）。
- **歷史只供 Main 定點複查**：`PRIOR_REVIEW_FINDINGS` 與群組 `prior_inputs` 不得進任何 fresh reviewer prompt；缺失目標／set 改寫／證據不足／本輪零 finding 皆預設 `STALE`、不判 `FIXED`、不自動擴大目標清單，舊報告只讀不寫回。
- **版本漂移與不完整**：出報告前重查 source／base，漂移只更新 `target_versions` 的 `version_state`（不重審、不丟 finding、不改嚴重度）；失敗／逾時／不可解析設 `completeness=INCOMPLETE` 並列表 `incomplete_targets`。
- **不授予寫入權**：`grants` 一律 `modify_code=false`、`comment_on_prs=false`、`multi_target_fanout=false`。
- **清理**：本輪取消沿用 Step 2.98.1 的 `pr-review-targets.py cancel`（保留 `review_root` 給 Step 7）；清理本輪材料用：
  ```bash
  python3 ~/.claude/scripts/pr-review-group-report.py cleanup <<JSON
  {"state_root": "<state_root>", "run_id": "<RUN_ID>", "keep": ["<使用者指定保留的檔名>"]}
  JSON
  # 只刪 <state_root>/materials/<run_id>/；不刪 keep 清單指定保留的檔（其餘本輪材料可清，回 MATERIALS_PARTIALLY_RETAINED）；
  # 路徑越界回 CLEANUP_ROOT_OUT_OF_SCOPE；其他 run 的目錄一律不動。
  ```

**範圍模式（`kind: range`）**：不論目標數皆跑本步；`targets` 與 `no_net_diff` 直接轉交 Step 2.06 prepare 輸出（不取 `reduce` 的 `group_payload.targets`，不帶 `set_identity`）：

```bash
GROUP_JSON=$(python3 ~/.claude/scripts/pr-review-group-report.py reconcile <<JSON
{"targets": <prepare 輸出的 targets>, "no_net_diff": <prepare 輸出的 no_net_diff>,
 "findings": [{"target_identity": "<range 身分>", "file": "<T 上 repo-relative>", "line": 1,
   "anchor": "<verbatim anchor>", "root_cause": "<normalized>", "source": "cc | codex | gemini | web | spec-compliance",
   "missing": false, "r_evidence": {"file": "<R 側舊路徑>", "line": 1},
   "code_source": [{"commit": "<40-hex>", "prs": [{"pr": 1, "author": "<login>", "base_ref": "<目的分支>"}]}],
   "introduction": {"status": "confirmed | unconfirmed", "commit": "<40-hex>", "pr": 1, "author": "<login>",
     "evidence": "<哪個行為變更引入>", "reason": "<未確認原因>"}}],
 "prior_report": {"...": "同上"}, "recheck_responses": {"...": "同上"}}
JSON
)
```

- 回傳 `"mode": "merged-range"` 與 `scope_rule`；草稿寫 `$REPORT_DIR/sets/set-<stable_id>-review.audit.draft.md` 沿 Step 6 成對發布。
- Header 含 `**Review mode**: merged-range`、`**Range R/T**`、`**Range R source**`、`**Range scope**`；「Spec 依據」加「C4 只涵蓋變更區段」，「沒做的部分」列 Step 2.06 已知限制與「目前適用性欄未計算：`Target versions` 的 state 恆為 current，未檢查目的分支是否已越過 T（v2）」。
- T 為 `open-pr-head` 時送前用 `gh pr view <該 PR URL> --json headRefOid` 重查：已變則設 `"version_state": "drifted"` 並於「沒做的部分」寫「PR #<N> 在審查後推了新 commit，T 之後的改動沒審」，header T-ref 標「未合併 PR #<N> 的 head」。
- `## 歸因三欄`（目前問題位置／相關程式來源／缺陷引入歸因）只填 blame→commit→PR 一手結果，缺失型 finding 設 `missing: true`、不把附近程式作者寫成責任人，未核對引入點填 `unconfirmed` 與原因；作者標籤不影響分級。
- `NO_NET_DIFF` 時 `findings: []`，報告寫「本次沒有淨差異可審」，前輪未結案照 Step 4.7 對帳。

完成後接 Step 5；進 Step 5 前先做 Step 4.9 的失敗模式標記。
