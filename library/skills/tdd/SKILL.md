---
name: tdd
description: "Use when the current implement batch explicitly selected tdd and has required tests, or the user explicitly asks for test-first / red-green / 先寫測試 outside a batch selected regression-closeout. Do not use for regression-closeout batches, including their late regression tests; use their selected recipe and standalone test-quality references instead. Do not use for test-suite auditing (mutation-testing) or trivial code / prose with approved test waivers."
upstream: mattpocock/skills
upstream-path: skills/engineering/tdd/SKILL.md
upstream-pinned: 6634aff3416b6cd9cc6ac825ab68349096ff35eb
---

<!-- 本檔在契約測試底下：node ~/.claude/skills/implement/scripts/tests/testing-mode-contract.test.mjs -->

# Test-Driven Development

適用條件與 description 相同：本批 implement 已明確選 `tdd` 且有 required 測試，或使用者在非回歸收尾批次外明確要求 test-first／red-green／先寫測試。保留 model-callable 與 implement → Skill(tdd) 接線及手動入口；此為選用條件，非 runtime 安全鎖。

若本批選 `regression-closeout`（含收尾補測），回到所選配方、不套用本 TDD 迴圈；[tests.md](/library/skills/tdd/tests.md) 與 [mocking.md](/library/skills/tdd/mocking.md) 可獨立讀，不因此載入本 skill（已載入正文不卸載、不聲稱清空 context）。

探索程式庫時沿用已在 context 的領域文件（`openspec/`、`CONTEXT.md`）詞彙並遵守相鄰 ADR；寫測試與決定 mock 邊界前讀 [tests.md](tests.md) 與 [mocking.md](mocking.md)。

## Seams — where tests go

**Test only at pre-agreed seams.** 沿用 `to-spec` Step 2 已確認的公開邊界；若無紀錄，動手前列出擬測邊界請使用者確認（「What's the public interface, and which seams should we test?」），未確認不寫測試。

## Anti-patterns

- **Secret-echoing assertions** — 測環境隔離／遮罩禁拿真環境 secret 或會傾印全文的容器斷言（`assertNotIn(secret, full_output)`）；改用假值＋短訊息布林斷言（`assertFalse(fake_secret in full_output, "...")`），見 [tests.md](tests.md)。
- **Vacuous negative or invariance assertions** — 斷言字串／呼叫不存在或集合未變（`not.toContain`、`not.toHaveBeenCalledWith`、`assertIsNone`、`! grep`）前必先 pre-seed 受保護狀態，並用同一 matcher 配正向對照組證明斷言能失敗，見 [tests.md](tests.md)。
- **Hollow read or envelope-only assertions** — 讀取／列表查詢禁只斷言外層狀態、長度或存在性（`res.status === "ok"`、`toHaveLength(1)`、`toBeDefined()`、`first().toBeVisible()`），必驗回傳項目的具體領域欄位，防 `[{}]` 或空列假綠，見 [tests.md](tests.md)。
- **Mock drift** — 邊界替身回傳、拋出或寫入真實依賴不會有的東西，測試就會對著不存在的行為轉綠。寫替身前先在專案與套件裡搜出真實依賴怎麼成功、怎麼失敗的來源（文件、SDK 原始碼、錄下的真實回應、契約測試；只有 `status: string` 這種寬鬆型別不算），在測試旁註明出處。搜過仍沒有才寫「假設」，並列出搜過的位置。
- **Swallowed mid-script failures in shell checks** — shell 檢查禁裸 `;` 串檢或未開 `set -euo pipefail` 把 runner pipe 進 `tail`/`head`/`cat`；必開 `set -euo pipefail` 或累積 `FAIL` 計數器，見 [tests.md](tests.md)。
- **Masked secondary invariant in property tests (`return true` on violation)** — 多不變量 `fc.property` 內任何次要不變量違規必回 `false`，禁回 `true` 靜默關閉檢查，見 [tests.md](tests.md)。
- **Speculative horizontal slicing** — 禁在實作前替票單未同意的行為預寫整套臆測測試；按 `to-spec`/`to-tickets` 已核准驗收清單一次寫齊是下方的有界驗收批次（非本反模式），實作中新發現的案例於批次後逐條補紅綠。

## Rules of the loop

- **Red before green.** 先寫失敗測試，再寫最小實作讓它過關，不預寫未約定功能。
- **One acceptance batch per ticket.** 實作前一次寫完本票已同意驗收清單的測試（通常 3–5 條、全落在宣告 seam），跑一次確認皆因「缺新行為」而紅（harness 壞或缺 import 不算基線），再實作直到整批全綠；清單外新增案例逐條各跑紅綠。
- **Three test roles when conditional PBT applies.** 若規格或 `Testing Decisions` 含條件式 PBT（`P1..Pn` 不變量），先讀 [tests.md](tests.md)「Conditional Property-Based Testing (PBT)」分流實作；上方實作前 RED 只針對 Role 1（`Concrete Capability Examples`），Role 2（`Safety Property Guardians`）與 Role 3（`Oracle Calibration & Counterexample Replay`）依 [tests.md](tests.md) 驗證。
- **Refactoring belongs to review**（`/code-review` at close-out），不塞進紅綠實作迴圈。

## Conditional TDD gate boundary

本配方僅適用於已選 `tdd` 且核准為 `required` 的票（`waived` 保留原核准理由）：宣告 seam 上驗收批次先紅後最小實作轉綠，搭配聚焦測試與 code review 即結案。`regression-closeout` 的 `required` 票非 TDD 豁免、不走本配方，依所選配方與共用收尾驗收。
