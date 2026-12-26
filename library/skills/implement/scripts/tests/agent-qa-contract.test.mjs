import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { test } from 'node:test'

// 只驗入口與交接指引；實際選擇和動作由獨立情境重播驗收。
const read = path => {
  const url = new URL(`../../../${path}/SKILL.md`, import.meta.url)
  return existsSync(url) ? readFileSync(url, 'utf8') : ''
}
const qa = read('agent-qa')
const section = (doc, number) => doc.split(`\n## ${number}. `)[1]?.split('\n## ')[0] ?? ''

test('直接驗收與父流程可共用同一個範圍選擇', () => {
  assert.match(qa, /^---\nname: agent-qa\ndescription: .*獨立.*QA/m)
  assert.doesNotMatch(qa.split('---')[1], /disable-model-invocation:\s*true/)
  const choice = section(qa, 1)
  assert.match(choice, /不跑.*本次改動.*連動.*全產品/)
  assert.match(choice, /推薦.*理由.*預估/)
  assert.match(choice, /照推薦.*唯一/)
  assert.match(choice, /畫面.*multi-qa.*角色.*複驗/)
  assert.match(section(qa, 3), /範圍外.*交給使用者決策/)
})

test('依受驗行為分流，舊入口不反向啟動送修', () => {
  const explore = section(qa, 2)
  assert.match(explore, /未參與.*實作.*agent/)
  assert.match(explore, /Skill\(multi-qa\)/)
  assert.match(explore, /公開介面.*實際.*寫入/)
  const browser = read('multi-qa')
  assert.match(browser, /--allow-writes/)
  assert.doesNotMatch(browser, /Skill\(agent-qa\)/)
})

test('核對明文、例外和對照，合理性與範圍外疑點仍交人', () => {
  const decide = section(qa, 3)
  assert.match(decide, /核准規格.*原句.*例外/)
  assert.match(decide, /重現.*實際.*正常對照/)
  assert.match(decide, /明文例外.*疑點.*交人/)
  assert.match(decide, /衝突.*原句.*位置.*缺/)
  assert.match(decide, /範圍外.*不擴驗.*不送修/)
  assert.match(qa, /合理性.*逐項.*使用者/)
})

test('送修與複驗分開；缺席不是未驗，換 session 也不能多修', () => {
  const repair = section(qa, 4)
  assert.match(section(qa, 1), /全新驗收從未用開始，續接不得初始化/)
  assert.match(repair, /已送修.*修正版.*直接.*複驗[\s\S]+首次送修.*原實作者缺席/)
  assert.match(repair, /已確認、未修復.*不另派/)
  assert.match(repair, /送修.*已用.*原實作者/)
  assert.match(repair, /獨立 QA.*重播/)
  assert.match(repair, /仍失敗.*新問題.*不再送修/)
})

const implement = read('implement')
const preflight = section(implement, 1)
const frontier = section(implement, 2)
const closeout = section(implement, 3)

test('開工在一般自動推薦裁決前分流，只有自動交付才提前問', () => {
  assert.match(preflight, /自動模式.*未指定.*不出題.*不送.*自動決策/)
  assert.match(preflight, /自動交付.*合問.*交付確認.*交付時/)
  assert.ok(preflight.indexOf('/skills/agent-qa/SKILL.md') > 0)
  assert.ok(preflight.indexOf('/skills/agent-qa/SKILL.md') < preflight.indexOf('decision.py decide'))
  assert.doesNotMatch(preflight, /Skill\(agent-qa\)/)
})

test('預檢與派工續接傳同一份選擇，不把開發盲驗當選配', () => {
  assert.match(preflight, /Verification Log.*QA 選擇.*範圍.*修復輪次/)
  assert.match(frontier, /派工.*續接.*本批.*QA 選擇.*修復輪次/)
  assert.match(frontier, /逐票必驗項照常，與選配 QA 分開計次/)
  assert.doesNotMatch(frontier, /Skill\(agent-qa\)/)
})

test('交付前才呼叫，有變更則重核後才交付', () => {
  assert.match(closeout, /Skill\(review-implement\)[\s\S]+9\. Follow the repo.*Skill\(agent-qa\).*交付[\s\S]+10\. For a started/)
  assert.match(closeout, /只在本批真人已選有效範圍時，由主控呼叫 `Skill\(agent-qa\)`/)
  assert.match(closeout, /修正.*重核.*不.*重開/)
})
