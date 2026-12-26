// Runs a generated retro workflow script with a recording agent() and prints {unit: prompt} as JSON,
// so a non-agent reader gets the exact seat prompt retro-workflow.js would send instead of a hand-copied one.
import { readFileSync } from 'node:fs'

const [scriptPath] = process.argv.slice(2)
if (!scriptPath) {
  console.error(JSON.stringify({ error: 'usage: retro-capture-prompts.mjs <workflow-script.js>' }))
  process.exit(2)
}
const source = readFileSync(scriptPath, 'utf8').replace(/^export const meta/m, 'const meta')
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor
const prompts = {}
const agent = async (prompt, opts) => {
  prompts[opts.label] = prompt
  return null
}
const parallel = thunks => Promise.all(thunks.map(thunk => thunk()))
const run = new AsyncFunction('args', 'agent', 'parallel', 'log', 'phase', source)
const result = await run({ confirmed: true }, agent, parallel, () => {}, () => {})
if (result?.ok === false && result.reason !== undefined && Object.keys(prompts).length === 0) {
  console.error(JSON.stringify({ error: result.reason }))
  process.exit(1)
}
console.log(JSON.stringify(prompts))
