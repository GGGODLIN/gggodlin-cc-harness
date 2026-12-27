#!/usr/bin/env node
/**
 * Thin driver CLI for `multi-qa`.
 * Usage:
 *   node cli.mjs --state <server.json> health
 *   node cli.mjs --state <server.json> shutdown
 *   node cli.mjs --state <server.json> <persona> <screen|click|fill|press|scroll|goto|back|reload|wait> [args...]
 *
 * Or pass state path via env PERSONA_QA_STATE=<server.json>.
 */
import { readFileSync } from "node:fs";

const argv = process.argv.slice(2);
if (argv.length === 0 || argv[0] === "--help" || argv[0] === "-h") {
  console.log(
    "Usage: node cli.mjs --state <server.json> (health | shutdown | <persona> <screen|click|fill|press|scroll|goto|back|reload|wait> [args...])",
  );
  process.exit(argv.length === 0 ? 2 : 0);
}

let statePath = process.env.PERSONA_QA_STATE ?? "";
const rest = [];
let idx = 0;
if (argv[0] === "--state") {
  statePath = argv[1] ?? "";
  idx = 2;
}
for (; idx < argv.length; idx += 1) {
  rest.push(argv[idx]);
}

if (!statePath) {
  console.error("Missing --state <server.json> (or PERSONA_QA_STATE)");
  process.exit(2);
}

const state = JSON.parse(readFileSync(statePath, "utf8"));
const headers = {
  Authorization: `Bearer ${state.token ?? ""}`,
  "Content-Type": "application/json",
};
const [first, op, ...args] = rest;

if (first === "health") {
  const res = await fetch(`${state.controlUrl}/health`, {
    headers: { Authorization: headers.Authorization },
    signal: AbortSignal.timeout(30000),
  });
  process.stdout.write(`${await res.text()}\n`);
  process.exit(res.ok ? 0 : 1);
}

if (first === "shutdown") {
  const res = await fetch(`${state.controlUrl}/shutdown`, {
    method: "POST",
    headers: { Authorization: headers.Authorization },
    signal: AbortSignal.timeout(30000),
  });
  process.stdout.write(`${await res.text()}\n`);
  process.exit(res.ok ? 0 : 1);
}

if (!first || !op) {
  console.error("Missing <persona> <op>");
  process.exit(2);
}

const res = await fetch(`${state.controlUrl}/cmd`, {
  method: "POST",
  headers,
  body: JSON.stringify({ persona: first, op, args }),
  // Throttled personas wait up to 50s for a cold `load`; keep the client patient beyond that.
  signal: AbortSignal.timeout(120000),
});
const text = await res.text();
if (!res.ok) {
  console.error(text);
  process.exit(1);
}
process.stdout.write(text);
