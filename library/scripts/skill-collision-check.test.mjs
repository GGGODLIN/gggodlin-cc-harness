import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const checkerPath = fileURLToPath(new URL('./skill-collision-check.js', import.meta.url))

const runChecker = (descriptions, args = []) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'skill-collision-check-'))
  try {
    for (const [name, description] of Object.entries(descriptions)) {
      const dir = path.join(root, name)
      fs.mkdirSync(dir)
      fs.writeFileSync(path.join(dir, 'SKILL.md'), `---\nname: ${name}\ndescription: ${description}\n---\n`)
    }
    return execFileSync('node', [checkerPath, ...args, root], { encoding: 'utf8' }).trim()
  } finally {
    fs.rmSync(root, { recursive: true, force: true })
  }
}

const REVIEW = 'Use when reviewing a JavaScript workflow for correctness routing failures async behavior schema validation report paths channel identity and error handling'
const BAKING = 'Use when baking sourdough bread'
const SAILING = 'Use when planning sailing trips'
const SHARED_EXCLUSION = 'quarterly invoice reconciliation, payroll exports, vendor onboarding forms, expense audits, procurement approvals, warehouse inventory counts, customs paperwork, insurance claims'

const cases = {
  'pairs-only 維持 a|b|分數 三欄，每日比對靠它': () => {
    const output = runChecker({ 'workflow-review-one': REVIEW, 'workflow-review-two': REVIEW }, ['--pairs-only'])
    assert.match(output, /^workflow-review-one\|workflow-review-two\|[01]\.\d{6}$/)
  },
  '英文排除句不算相似': () => {
    const exclusion = `Do not use for ${SHARED_EXCLUSION}.`
    const output = runChecker({ alpha: `${BAKING}. ${exclusion}`, bravo: `${SAILING}. ${exclusion}` }, ['--pairs-only'])
    assert.equal(output, '')
  },
  '繁體中文排除句不算相似': () => {
    for (const cue of ['不要用於', '不要用在', '不適用於']) {
      const exclusion = `${cue}季度發票對帳、薪資匯出、供應商建檔表單、費用稽核`
      const output = runChecker({ alpha: `烘焙酸種麵包。${exclusion}`, bravo: `規劃沿海帆船航程。${exclusion}` }, ['--pairs-only'])
      assert.equal(output, '', cue)
    }
  },
  '排除句之後的觸發詞仍列入比對': () => {
    const output = runChecker({
      alpha: `Do not use for SKILL.md baking. ${REVIEW}`,
      bravo: `Do not use for sailing trips. ${REVIEW}`,
    }, ['--pairs-only'])
    assert.match(output, /^alpha\|bravo\|/)
  },
  '重疊表標出沒寫排除句的一邊': () => {
    const output = runChecker({ alpha: REVIEW, bravo: `${REVIEW}. Do not use for baking.` })
    assert.match(output, /\| alpha ↔ bravo \| \d+% \| alpha \|/)
    const bothBounded = runChecker({ alpha: `${REVIEW}. Not for sailing.`, bravo: `${REVIEW}. Do not use for baking.` })
    assert.match(bothBounded, /\| alpha ↔ bravo \| \d+% \| — \|/)
  },
  '未達重疊門檻但接近且缺排除句者另列，不進 pairs-only': () => {
    const near = {
      alpha: 'Use when reviewing workflow routing failures async schema validation plus baking sourdough bread',
      bravo: 'Use when reviewing workflow routing failures async schema validation plus sailing coastal harbours',
    }
    assert.equal(runChecker(near, ['--pairs-only']), '')
    assert.match(runChecker(near), /接近重疊[\s\S]*\| alpha ↔ bravo \| \d+% \| alpha、bravo \|/)
    const bounded = Object.fromEntries(Object.entries(near).map(([k, v]) => [k, `${v}. Do not use for payroll.`]))
    assert.doesNotMatch(runChecker(bounded), /alpha ↔ bravo/)
  },
}

const failures = Object.entries(cases).flatMap(([name, run]) => {
  try {
    run()
    return []
  } catch (error) {
    return [`✗ ${name}\n  ${error.message.split('\n').slice(0, 6).join('\n  ')}`]
  }
})
const total = Object.keys(cases).length
if (failures.length) console.error(failures.join('\n'))
console.log(`${total - failures.length}/${total} passed`)
process.exitCode = failures.length ? 1 : 0
