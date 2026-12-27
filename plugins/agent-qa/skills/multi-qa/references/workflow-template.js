// Workflow template for multi-qa (plain JS, compliant with subagent-routing.md §B).
// Copy into inline Workflow({ script }) after replacing RUN_DIR, CLI_PATH, APP_NAME, STUB_IGNORE_NOTE, PERSONAS, and (data axis only) VALUE_MAP_PATH / PREVIOUS_ROUND_VALUES_PATH.
// Note: Subagents return structured data / concise summary (<=600 words) and never Write report .md files; main writes <RUN_DIR>/REPORT.md.

export const meta = {
  name: 'multi-qa-run',
  description: 'Parallel multi-persona exploratory QA followed by cross-locale clustering and screenshot verification',
  phases: [
    { title: 'Parallel Persona QA', detail: 'Independent agents explore distinct viewports, locales, font scales, engines, and roles' },
    { title: 'Cluster & Verify', detail: 'Deduplicate findings, visually inspect every PNG screenshot, and classify real bugs vs false positives' },
  ],
}

const RUN_DIR = '__RUN_DIR__'
const CLI_PATH = '__SKILL_DIR__/scripts/cli.mjs' // e.g. $HOME/.claude/skills/multi-qa/scripts/cli.mjs (expanded by caller)
const CLI = `node "${CLI_PATH}" --state "${RUN_DIR}/server.json"`
const APP_NAME = '__APP_NAME__'
const STUB_IGNORE_NOTE = '__STUB_IGNORE_NOTE__' // e.g. "Ignore expected HTTP 501 stub endpoints unless UI crashes"
const PERSONAS = [] // Fill with { id, summary, mission } per personas.json entry: summary <- profile, mission <- goal (goal names the entities to watch)
const VALUE_MAP_PATH = '' // Data axis: path to <RUN_DIR>/value-map.md; leave '' when SKILL.md Step 1.4 does not apply
const PREVIOUS_ROUND_VALUES_PATH = '' // Second round only: JSON file holding round-1 `values` from every persona

const FINDING_SCHEMA = {
  type: 'object',
  properties: {
    persona: { type: 'string' },
    stepsTaken: { type: 'number' },
    screensVisited: { type: 'array', items: { type: 'string' } },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          severity: { type: 'string', enum: ['blocker', 'major', 'minor', 'cosmetic'] },
          category: {
            type: 'string',
            enum: [
              'layout_overflow',
              'i18n_locale',
              'state_flow',
              'a11y_touch',
              'contrast_visual',
              'engine_specific',
              'auth_permission',
              'form_validation',
              'data_integrity',
              'data_plausibility',
              'offline_network',
              'layout_shift',
              'other',
            ],
          },
          detectedBy: { type: 'string', enum: ['static_probe', 'llm_visual_exploration', 'both'] },
          screenshotPath: { type: 'string' },
          url: { type: 'string' },
          reproSteps: { type: 'string' },
          actual: { type: 'string' },
          expected: { type: 'string' },
        },
        required: ['title', 'severity', 'category', 'detectedBy', 'screenshotPath', 'url', 'reproSteps', 'actual', 'expected'],
      },
    },
    values: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          entity: { type: 'string' },
          label: { type: 'string' },
          location: { type: 'string' },
          value: { type: 'string' },
          capturedAt: { type: 'string' },
          screenshotPath: { type: 'string' },
        },
        required: ['entity', 'label', 'location', 'value', 'capturedAt', 'screenshotPath'],
      },
    },
    notes: { type: 'string' },
  },
  required: ['persona', 'stepsTaken', 'screensVisited', 'findings', 'notes'],
}
if (VALUE_MAP_PATH) FINDING_SCHEMA.required.push('values')

function buildPersonaPrompt(p) {
  return `You are an independent QA tester playing persona "${p.id}" (${p.summary}) against ${APP_NAME}.
Do NOT modify any repo files or Write .md report files. Only interact with your assigned persona "${p.id}" via Bash CLI and inspect screenshots via Read. Keep notes concise (<=150 words).

CLI commands (only use persona "${p.id}"):
- ${CLI} ${p.id} screen <NN>
- ${CLI} ${p.id} click <@eN | X Y> [--force]
- ${CLI} ${p.id} fill <@eN> <text>
- ${CLI} ${p.id} press <Key>
- ${CLI} ${p.id} scroll <up|down|left|right> [@eN]
- ${CLI} ${p.id} goto <path>
- ${CLI} ${p.id} back
- ${CLI} ${p.id} reload
- ${CLI} ${p.id} wait <ms>  (one call waits 50-5000 ms; the reply says how long it waited, so call it again for longer)

Mission:
${p.mission}

Anti-false-positive rules:
1. Run screen <NN> after key actions and Read the PNG screenshot before reporting any finding.
2. Budget: up to 14 interactive steps (stop early once mission + at least 2 edge cases are covered; do not pad steps on simple pages).
3. ${STUB_IGNORE_NOTE}
4. Before claiming a setting did not persist, leave the screen and re-enter (or reload). For in-place locale switches, record both immediate and after re-entering.
5. Before claiming a horizontal toolbar hides buttons, test \`scroll right @eN\` first. If click returns OCCLUDED_CLICK, record the occlusion and re-run screen instead of blind retrying.
6. Static probe alerts (OCCLUDED, OFFSCREEN_RIGHT, SMALL_TARGETS_<44px, CLIPPED_TEXT) must be visually confirmed on the PNG screenshot; group repeated instances of the same component into ONE finding.
7. Set detectedBy accurately: "static_probe" (DOM probe alone caught it), "llm_visual_exploration" (required interaction or visual/semantic judgment), or "both" (probe flagged a symptom AND exploration/vision confirmed or deepened it).
8. A layout shift is over before the screenshot is taken, so the PNG cannot confirm it. LAYOUT_SHIFT lists every shift on the current page that no input of yours explains (time since navigation, score, moved element, box before -> after; "new" counts ones not shown by an earlier screen). If LOAD_NOT_COMPLETE appears, wait and screen again before calling the page clean. To confirm a shift, repeat the step that triggered it (reload for a load shift, redo the action for a later one) and check it recurs; record the moved element and its boxes. Name a cause only with independent evidence (source code, or the element above or beside it visibly changing size); otherwise write the cause as unknown. Report it with category "layout_shift" even if it did not recur, and say so. Grade by impact: major when a control moved while a user would likely be tapping it, minor for small or off-target movement. LAYOUT_SHIFT_AFTER_INPUT is movement within 500ms of your own click/fill/press on the same page: report it only if the movement is not what that action asked for (a label change resizing its button, an error message pushing the submit button).
9. Return ONLY valid JSON matching the schema.${VALUE_MAP_PATH ? `

Data plausibility checks (Read ${VALUE_MAP_PATH} first; it lists the values to watch, where each appears, and how to recompute them):
1. For every listed value you see, add one "values" entry: entity, label, location (page + component + viewport; append "data as of <time>" if the page shows one), the value exactly as displayed, capturedAt (the clock time you observed it), and the screenshot path. If you see none, return "values": [] and say in notes what you could not see.
2. Where your mission covers a second location showing the same entity + value, compare them. Recompute derived values from other numbers on screen when every input is visible. Before calling a mismatch, check locale number format, unit, period, and data time; if they cannot be aligned, note it as unverified instead of a finding.
3. Check that related values make sense together, for example a value next to its target or its change: same unit, same time basis, same period.
4. Report anything a user would find odd even when the spec says it is intended: prefix the title with "LOOKS_ODD:", write "spec says intended: <where>" in "expected", and use category "data_plausibility".` : ''}`
}

phase('Parallel Persona QA')
const rawReports = await parallel(
  PERSONAS.map(p => () =>
    agent(buildPersonaPrompt(p), {
      label: `qa:${p.id}`,
      phase: 'Parallel Persona QA',
      agentType: 'routed-judge',
      schema: FINDING_SCHEMA,
    })
  )
)

const completedReports = []
const missingPersonas = []
PERSONAS.forEach((p, i) => {
  if (rawReports[i]) completedReports.push(rawReports[i])
  else missingPersonas.push(p.id)
})

phase('Cluster & Verify')
const verification = await agent(
  `You are an adversarial QA triage and visual verification judge. Do NOT Write any .md files (return your summary directly; main will persist REPORT.md). Keep response concise (<=600 words) and ground every verdict in actual PNG screenshots and source code when relevant.

Completed personas (${completedReports.length}/${PERSONAS.length}): ${completedReports.map(r => r.persona).join(', ') || 'none'}
Missing/failed personas: ${missingPersonas.join(', ') || 'none'}

Raw reports:
${JSON.stringify(completedReports, null, 2)}

Tasks:
1. Cluster duplicate or cross-locale findings sharing the same root cause.
2. Visually verify EVERY cluster by calling Read on its screenshotPath PNG (and check source code if needed to separate intentional design tradeoffs from bugs). For "layout_shift" clusters the PNG cannot show the movement: verify against whether the triggering step reproduced it and the moved element's source code instead, and send a single unrepeated sighting to UNVERIFIED_NEED_RETEST.
3. Classify every cluster into:
   - CONFIRMED_BUG
   - DESIGN_TRADEOFF_OR_MINOR
   - FALSE_POSITIVE
   - UNVERIFIED_NEED_RETEST (when evidence is insufficient — do not force-fit)
4. Report:
   - Raw count -> Unique clusters -> counts per verdict + cluster false-positive rate
   - Honest attribution of CONFIRMED_BUG clusters: probe-detectable (static_probe or probe-flagged half of both) vs pure llm_visual_exploration
   - Per-persona unique confirmed bugs + missingPersonas impact
   - Exact screenshot paths, repro steps, and falsification conditions for every CONFIRMED_BUG
   - Unverified scope (e.g. real iOS keyboard, Shadow DOM/iframe, PWA cold-offline, live backend).${VALUE_MAP_PATH ? `
5. Data plausibility (Read ${VALUE_MAP_PATH}${PREVIOUS_ROUND_VALUES_PATH ? ` and the round-1 values in ${PREVIOUS_ROUND_VALUES_PATH}` : ''}): cross-check every persona's "values". Flag the same entity + value differing across locations${PREVIOUS_ROUND_VALUES_PATH ? ' or drifting between rounds in a way the value map does not explain' : ''}, values that cannot be recomputed from on-screen numbers, and related values that do not make sense together. Before flagging, check locale format, unit, period, and capturedAt against each value's update cycle; anything that cannot be aligned goes to UNVERIFIED_NEED_RETEST. List value-map locations no persona covered as unverified. Classify spec-intended but odd-looking items as DESIGN_TRADEOFF_OR_MINOR, keep the "LOOKS_ODD:" title prefix with the spec location, and list them in a separate "Looks odd to users" section.` : ''}`,
  {
    label: 'cluster-and-verify',
    phase: 'Cluster & Verify',
    agentType: 'routed-judge',
  }
)

return {
  personasScheduled: PERSONAS.length,
  personasCompleted: completedReports.length,
  missingPersonas,
  rawReports: completedReports,
  verification,
}
