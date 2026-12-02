import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'

const root = fileURLToPath(new URL('../../../../', import.meta.url))
const read = path => readFileSync(resolve(root, path), 'utf8')
const implement = read('skills/implement/SKILL.md')
const tickets = read('skills/to-tickets/SKILL.md')
const tdd = read('skills/tdd/SKILL.md')
const regression = read('skills/implement/references/regression-closeout.md')

test('本批模式在同一開工詢問取得，不能從 required 代選', () => {
  assert.match(implement, /同一輪再問本批尚未取得答案的.*測試模式/)
  assert.match(implement, /a\. 原 TDD.*b\. 回歸收尾/)
  assert.match(implement, /不從 `required` 代選/)
  assert.match(implement, /答案前不建立 started manifest/)
  assert.ok(implement.indexOf('Then one question round') < implement.indexOf('--testing-mode <tdd|regression-closeout>'))
})

test('同批續接沿用真實選擇，並保留舊 manifest 相容性', () => {
  assert.match(implement, /續接沿用、不逐票重問/)
  assert.match(implement, /started manifest 缺模式欄時相容為原 TDD/)
  assert.match(implement, /新 run 的續接用真正的新身分/)
  assert.match(implement, /已結束的另一批選擇不沿用/)
})

test('共用正文不再帶原先的完整 TDD 執行配方', () => {
  assert.doesNotMatch(implement, /write a failing behavioural test first, make the minimum production change/)
  assert.doesNotMatch(implement, /If any ticket is required, explicitly invoke/)
  assert.match(implement, /只有 `testing_mode=tdd` 且有 required 票時/)
  assert.match(implement, /配方只按已選路線載入/)
  assert.match(implement, /唯一所選配方/)
})

test('已載入舊正文的 context 不宣稱能卸載', () => {
  assert.match(implement, /回歸收尾不能復用該 context 作 Inline 執行/)
  assert.match(implement, /fresh worker 或新 session/)
  assert.match(implement, /不把選模式當成另起 Herdr 的授權/)
})

test('回歸收尾只讀品質 reference，允許必要案例提前留下', () => {
  assert.match(regression, /testing_mode=regression-closeout/)
  assert.match(regression, /可直接留下可重複執行的測試/)
  assert.match(regression, /不呼叫 `Skill\(tdd\)` 或讀它的 SKILL\.md/)
  assert.match(regression, /不從目前輸出反推/)
  assert.match(regression, /不普遍強制/)
  assert.doesNotMatch(regression, /Write the failing tests first|Red before green|先寫失敗測試/)
  for (const path of ['skills/tdd/tests.md', 'skills/tdd/mocking.md']) {
    assert.ok(existsSync(resolve(root, path)))
    assert.ok(regression.includes(`/${path}`))
  }
  const testsRef = read('skills/tdd/tests.md')
  assert.match(testsRef, /Secret-echoing assertions/)
  assert.match(testsRef, /assertFalse\(fake_key in full_env_output/)
  assert.match(testsRef, /Vacuous negative or invariance assertions/)
  assert.match(testsRef, /Hollow read or envelope-only assertions/)
  assert.match(testsRef, /Swallowed mid-script failures in shell test runners/)
  assert.match(testsRef, /Conditional Property-Based Testing \(PBT\)/)
  assert.match(testsRef, /Oracle Calibration & Counterexample Replay/)
  assert.match(testsRef, /Never add a `FAULTY_PRESET` or fault-injection switch to production code/)
  assert.match(testsRef, /Masked secondary invariant in property tests/)
  assert.doesNotMatch(testsRef, /must fail \(RED\) before implementation|Write the failing tests first|Red before green/)
  assert.match(tdd, /Secret-echoing assertions/)
  assert.match(tdd, /Vacuous negative or invariance assertions/)
  assert.match(tdd, /Hollow read or envelope-only assertions/)
  assert.match(tdd, /Swallowed mid-script failures in shell checks/)
  assert.match(tdd, /Masked secondary invariant in property tests/)
  assert.match(tdd, /Three test roles when conditional PBT applies/)
  assert.match(regression, /正向觸發對照組/)
  assert.match(regression, /防回傳 `\[\{\}\]` 空物件/)
  assert.match(regression, /set -euo pipefail/)
  assert.match(regression, /Conditional Property-Based Testing \(PBT\)/)
})

test('核票保留義務、回歸範圍與豁免，模式留到 implement', () => {
  for (const field of ['Tests', 'Test seam', 'Regression scope', 'Test waiver', 'Test waiver approved']) {
    assert.ok(tickets.includes(`**${field}:**`))
  }
  assert.match(tickets, /模式只由 implement 開頭選本批一次|原 TDD／回歸收尾只由 implement 開頭選本批一次/)
  assert.match(tickets, /這裡不另問、不預填模式/)
  assert.match(tickets, /單票不能混用兩族/)
  assert.match(tickets, /Testing Decisions.*P1\.\.Pn.*Regression scope/)
  assert.doesNotMatch(tickets, /Classify TDD before the ticket is approved/)
})

test('新 description 與正文排除回歸收尾但保留 TDD 入口', () => {
  assert.match(tdd, /description:.*Do not use for regression-closeout batches/)
  assert.match(tdd, /適用條件與 description 相同/)
  assert.match(tdd, /保留 model-callable 與 implement → Skill\(tdd\) 接線/)
  assert.doesNotMatch(tdd, /disable-model-invocation:/)
  assert.match(tdd, /\*\*Red before green\.\*\*/)
})

test('兩路保留原共用驗證與收尾，補測在最後 review 前', () => {
  assert.match(implement, /有缺口就仍未達驗收，不進最後 review/)
  assert.match(implement, /Run the full test suite once/)
  assert.match(implement, /Run typechecking regularly and single test files regularly/)
  assert.match(implement, /Skill\(review-implement\)/)
  assert.match(implement, /For a started implement run in either testing mode/)
  assert.match(implement, /不是人類選擇或測試品質的機器證明/)
})

test('收尾第 1 步的修正還原檢查兩路共用，排除全新功能與已同意保護的既有行為', () => {
  const check = implement.indexOf('修正還原檢查')
  assert.ok(check > implement.indexOf('兩路到這裡才合流'))
  assert.ok(check < implement.indexOf('Run the full test suite once'))
  assert.match(implement, /git apply -R/)
  assert.match(implement, /git stash push -- <非測試檔>/)
  assert.match(implement, /還原後仍綠的測試分不出有修與沒修/)
  assert.match(implement, /全新功能的測試/)
  assert.match(implement, /票上已同意要保護的既有行為/)
  assert.match(implement, /用同一份 patch 復原並確認 `git status --short` 與檢查前一致/)
  assert.match(implement, /只斷言 mock/)
  assert.match(regression, /修正還原檢查兩種模式都要做/)
})

test('收尾第 1 步要求刪除／合併既有測試前逐斷言列接手並實證覆蓋未掉', () => {
  const handoff = implement.indexOf('重複／已覆蓋')
  assert.ok(handoff > implement.indexOf('修正還原檢查'))
  assert.ok(handoff < implement.indexOf('Run the full test suite once'))
  assert.match(implement, /不能只憑讀碼判斷加上全套綠燈就保留刪除/)
  assert.match(implement, /對每一條被刪斷言寫明由哪一條留下的測試接手保護/)
  assert.match(implement, /將被刪測試對應的所有源碼檔全數納入變異測試/)
  assert.match(implement, /因預期值差異變紅（排除編譯錯誤或無關斷言造成的假紅燈）/)
  assert.match(implement, /缺接手實證的既有測試先保留/)
})

test('收尾第 1 步要求重構／移植原地改寫既有測試斷言前逐條對帳並防改鬆', () => {
  const rewrite = implement.indexOf('原地改寫既有測試而改動既有斷言')
  assert.ok(rewrite > implement.indexOf('缺接手實證的既有測試先保留'))
  assert.ok(rewrite < implement.indexOf('Run the full test suite once'))
  assert.match(implement, /舊行為斷言 → 新斷言（或票面明訂的規格變更依據）/)
  assert.match(implement, /新斷言檢查範圍變窄、變鬆/)
  assert.match(implement, /須補回同等強度斷言，或依前項改壞目標行為實證覆蓋未掉，無法實證前不得放行/)
})


