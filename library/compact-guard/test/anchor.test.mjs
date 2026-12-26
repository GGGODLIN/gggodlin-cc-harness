import assert from "node:assert/strict";
import { mkdir, readFile, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import {
  buildAnchorBlock,
  findAnchorSignals,
  lastAutoGapMinutes,
  PIN_CHARACTER_LIMIT,
  readPinnedFile,
  renderAnchorBlock
} from "../src/anchor.mjs";
import { handleHook } from "../src/hooks.mjs";
import { writeCheckpoint } from "../src/storage.mjs";

const temporaryDirectory = async (name) => {
  const path = join(tmpdir(), `compact-guard-anchor-${name}-${process.pid}-${Date.now()}-${Math.random().toString(16).slice(2)}`);
  await mkdir(path, { recursive: true });
  return path;
};

const user = (text, timestamp) => ({ type: "user", uuid: `u-${timestamp}`, timestamp, message: { role: "user", content: text } });
const assistant = (text, timestamp, extra = {}) => ({
  type: "assistant",
  uuid: `a-${timestamp}`,
  timestamp,
  message: { id: `m-${timestamp}`, role: "assistant", content: [{ type: "text", text }] },
  ...extra
});
const boundary = (timestamp, trigger = "auto") => ({
  type: "system",
  subtype: "compact_boundary",
  uuid: `b-${timestamp}`,
  timestamp,
  compactMetadata: { trigger }
});
const lines = (records) => records.map((record) => JSON.stringify(record));

test("latest main-session 📌 wins; sidechain markers and manual boundaries are ignored", () => {
  const signals = findAnchorSignals(lines([
    assistant("📌 固定標準：/tmp/old.md", "2026-10-12T09:00:00.000Z"),
    boundary("2026-10-12T10:00:00.000Z"),
    boundary("2026-10-12T10:30:00.000Z", "manual"),
    assistant("改用新版\n📌 固定標準：`/tmp/new.md`", "2026-10-12T11:00:00.000Z"),
    assistant("📌 固定標準：/tmp/sidechain.md", "2026-10-12T11:30:00.000Z", { isSidechain: true })
  ]));
  assert.equal(signals.pin, "/tmp/new.md");
  assert.deepEqual(signals.autoCompactions, ["2026-10-12T10:00:00.000Z"]);
});

test("a 📌 typed by the user does not count as a declaration", () => {
  const signals = findAnchorSignals(lines([user("📌 固定標準：/tmp/user.md", "2026-10-12T09:00:00.000Z")]));
  assert.equal(signals.pin, null);
});

test("gap uses the PreCompact capture time for the current auto compaction", () => {
  const autoCompactions = ["2026-10-12T14:24:00.000Z", "2026-10-12T14:51:00.000Z"];
  assert.equal(lastAutoGapMinutes({ autoCompactions, trigger: "auto", capturedAt: "2026-10-12T15:13:00.000Z" }), 22);
  // 本次 boundary 已寫入（時間晚於擷取）時不重複計入
  assert.equal(lastAutoGapMinutes({
    autoCompactions: [...autoCompactions, "2026-10-12T15:19:00.000Z"],
    trigger: "auto",
    capturedAt: "2026-10-12T15:13:00.000Z"
  }), 22);
  // 手動壓縮不算本次，只比較先前兩次自動壓縮
  assert.equal(lastAutoGapMinutes({ autoCompactions, trigger: "manual", capturedAt: "2026-10-12T15:13:00.000Z" }), 27);
  assert.equal(lastAutoGapMinutes({ autoCompactions: [], trigger: "auto", capturedAt: "2026-10-12T15:13:00.000Z" }), null);
});

test("nudge fires below the threshold and stays quiet at or above it", () => {
  assert.equal(renderAnchorBlock({ pin: null, content: null, gapMinutes: 59.9 }).kind, "nudge");
  assert.equal(renderAnchorBlock({ pin: null, content: null, gapMinutes: 60 }), null);
  assert.equal(renderAnchorBlock({ pin: null, content: null, gapMinutes: null }), null);
  assert.equal(renderAnchorBlock({ pin: null, content: null, gapMinutes: 50, fastMinutes: 45 }), null);
  const nudge = renderAnchorBlock({ pin: null, content: null, gapMinutes: 22 });
  assert.match(nudge.text, /📌 固定標準：\/絕對路徑/u);
  assert.match(nudge.text, /約 22 分鐘（門檻 60 分鐘）。$/u);
});

test("pinned content is re-injected, truncated at the limit, redacted and stripped of control characters", () => {
  const long = `規則一‮evil\u001b[31m sk-${"a".repeat(24)}\n${"字".repeat(PIN_CHARACTER_LIMIT + 50)}`;
  const block = renderAnchorBlock({ pin: "/tmp/rubric.md", content: long, gapMinutes: 10 });
  assert.equal(block.kind, "pinned");
  assert.equal(block.characters, PIN_CHARACTER_LIMIT);
  assert.match(block.text, /只補回前 3000 字/u);
  assert.match(block.text, /檔案：\/tmp\/rubric\.md$/u);
  assert.doesNotMatch(block.text, /‮|\u001b|sk-a{24}/u);
  const short = renderAnchorBlock({ pin: "/tmp/rubric.md", content: "五維各 1–5 分", gapMinutes: null });
  assert.doesNotMatch(short.text, /只補回前/u);
  assert.match(short.text, /五維各 1–5 分/u);
});

test("an unreadable pin reports itself instead of nudging", () => {
  const block = renderAnchorBlock({ pin: "/tmp/missing.md", content: null, gapMinutes: 10 });
  assert.equal(block.kind, "pin_unreadable");
  assert.match(block.text, /\/tmp\/missing\.md$/u);
});

test("pinned file reads refuse sensitive locations, secrets-shaped names and non-files", async () => {
  const home = await temporaryDirectory("home");
  await mkdir(join(home, ".ssh"), { recursive: true });
  await writeFile(join(home, ".ssh", "id_ed25519"), "PRIVATE");
  await writeFile(join(home, "rubric.md"), "評分規則");
  await writeFile(join(home, ".env"), "TOKEN=x");
  await symlink(join(home, ".ssh", "id_ed25519"), join(home, "innocent.md"));
  assert.equal(await readPinnedFile("~/rubric.md", home), "評分規則");
  assert.equal(await readPinnedFile(join(home, "rubric.md"), home), "評分規則");
  assert.equal(await readPinnedFile("~/.ssh/id_ed25519", home), null);
  assert.equal(await readPinnedFile("~/innocent.md", home), null, "symlink into ~/.ssh must not leak");
  assert.equal(await readPinnedFile("~/.env", home), null);
  assert.equal(await readPinnedFile(home, home), null);
  assert.equal(await readPinnedFile("~/missing.md", home), null);
});

const writeTranscript = async (directory, records) => {
  const path = join(directory, "session.jsonl");
  await writeFile(path, `${lines(records).join("\n")}\n`);
  return path;
};

test("buildAnchorBlock reads the transcript, honours the disable switch and the threshold variable", async () => {
  const root = await temporaryDirectory("build");
  const transcriptPath = await writeTranscript(root, [
    user("開始評分", "2026-10-12T09:00:00.000Z"),
    boundary("2026-10-12T14:24:00.000Z"),
    boundary("2026-10-12T14:51:00.000Z")
  ]);
  const checkpoint = { transcriptPath, trigger: "auto", capturedAt: "2026-10-12T15:13:00.000Z" };
  assert.equal((await buildAnchorBlock({ checkpoint, env: {}, home: root })).kind, "nudge");
  assert.equal(await buildAnchorBlock({ checkpoint, env: { COMPACT_GUARD_ANCHOR_DISABLE: "1" }, home: root }), null);
  assert.equal(await buildAnchorBlock({ checkpoint, env: { COMPACT_GUARD_FAST_MINUTES: "20" }, home: root }), null);
  assert.equal((await buildAnchorBlock({ checkpoint, env: { COMPACT_GUARD_FAST_MINUTES: "nonsense" }, home: root })).kind, "nudge");
});

const mainTranscriptRecords = (extra) => [
  user("Constraint: keep this local only.", "2026-07-16T05:00:00.000Z"),
  assistant("Decision: use the verified checkpoint.", "2026-07-16T05:01:00.000Z"),
  ...extra
];

const sessionStart = async (name, extraRecords, { buildAnchorBlock: override, entries, optionalScanDeadline } = {}) => {
  const root = await temporaryDirectory(name);
  const stateDir = join(root, "state");
  const transcriptPath = await writeTranscript(root, mainTranscriptRecords(extraRecords(root)));
  await writeCheckpoint({
    schemaVersion: 2,
    vendor: "claude",
    sessionId: `${name}-session`,
    trigger: "auto",
    transcriptPath,
    checkpointId: "00000000-0000-4000-8000-00000000000a",
    recordCount: 3,
    messageCount: 2,
    capturedAt: "2026-07-16T05:59:00.000Z",
    entries: entries ?? [{
      id: "decision",
      role: "assistant",
      category: "decision",
      timestamp: "2026-07-16T05:58:00.000Z",
      text: "Decision: preserve this verified conclusion.",
      index: 1
    }]
  }, { stateDir });
  const result = await handleHook({
    vendor: "claude",
    input: { hook_event_name: "SessionStart", source: "compact", session_id: `${name}-session`, transcript_path: transcriptPath },
    env: {}
  }, { stateDir, now: () => new Date("2026-07-16T06:00:00.000Z"), home: root, optionalScanDeadline, ...(override ? { buildAnchorBlock: override } : {}) });
  const audit = (await readFile(join(stateDir, "audit-v2.jsonl"), "utf8")).trim().split("\n").map((line) => JSON.parse(line));
  return { root, result, audit: audit.at(-1) };
};

test("SessionStart(compact) appends the pinned standard after the recovery packet and audits its kind", async () => {
  const { result, audit } = await sessionStart("pinned", (root) => {
    return [assistant(`📌 固定標準：${join(root, "rubric.md")}`, "2026-07-16T05:02:00.000Z")];
  }, {});
  // rubric 檔在 sessionStart 之前不存在 → 先驗 pin_unreadable 路徑
  const context = JSON.parse(result.stdout).hookSpecificOutput.additionalContext;
  assert.match(context, /^RECOVERY CONTEXT/u);
  assert.match(context, /宣告的固定標準檔讀不到/u);
  assert.equal(audit.anchor, "pin_unreadable");
  assert.equal(audit.anchorCharacters, 0);
});

test("SessionStart(compact) injects readable pinned content", async () => {
  const dir = await temporaryDirectory("pinned-ok");
  await writeFile(join(dir, "rubric.md"), "五維各 1–5 分；不外包評判。");
  const { result, audit } = await sessionStart("pinned-ok", () => [
    assistant(`📌 固定標準：${join(dir, "rubric.md")}`, "2026-07-16T05:02:00.000Z")
  ]);
  const context = JSON.parse(result.stdout).hookSpecificOutput.additionalContext;
  assert.ok(context.indexOf("RECOVERY CONTEXT") < context.indexOf("FIXED STANDARD"));
  assert.match(context, /五維各 1–5 分；不外包評判。/u);
  assert.equal(audit.anchor, "pinned");
  assert.equal(audit.anchorCharacters, Array.from("五維各 1–5 分；不外包評判。").length);
  assert.equal(audit.packetCharacters, context.length);
  assert.equal(JSON.stringify(audit).includes("rubric"), false, "audit must not carry the pinned path");
});

test("a failing anchor builder still injects the original recovery packet without anchor fields", async () => {
  const { result, audit } = await sessionStart("anchor-throws", () => [], {
    buildAnchorBlock: async () => {
      throw new Error("boom");
    }
  });
  const context = JSON.parse(result.stdout).hookSpecificOutput.additionalContext;
  assert.match(context, /^RECOVERY CONTEXT/u);
  assert.doesNotMatch(context, /FIXED STANDARD|COMPACTION PACE WARNING/u);
  assert.equal(audit.status, "ok");
  assert.equal("anchor" in audit, false);
});

test("quiet sessions get the unchanged recovery packet", async () => {
  const { result, audit } = await sessionStart("quiet", () => []);
  const context = JSON.parse(result.stdout).hookSpecificOutput.additionalContext;
  assert.doesNotMatch(context, /FIXED STANDARD|COMPACTION PACE WARNING/u);
  assert.equal("anchor" in audit, false);
});

// 每段都不同，才不會被去重；長度接近單段上限，塞滿整包。
const manyEntries = Array.from({ length: 18 }, (_, index) => {
  const text = `Decision ${index}: ${`理由${index} `.repeat(90)}`;
  return {
    id: `entry-${index}`, role: index % 2 ? "assistant" : "user", category: "decision",
    timestamp: "2026-07-16T05:58:00.000Z", text, index
  };
});

test("a full recovery packet makes room for the pinned standard instead of overflowing the inline limit", async () => {
  const dir = await temporaryDirectory("pinned-full");
  await writeFile(join(dir, "rubric.md"), "評分規則😀".repeat(1_000));
  const plain = await sessionStart("full-plain", () => [], { entries: manyEntries });
  const pinned = await sessionStart("full-pinned", () => [
    assistant(`📌 固定標準：${join(dir, "rubric.md")}`, "2026-07-16T05:02:00.000Z")
  ], { entries: manyEntries });
  const read = ({ result }) => JSON.parse(result.stdout).hookSpecificOutput.additionalContext;
  assert.ok(read(plain).length > 7_500, "fixture must fill the packet");
  assert.ok(read(pinned).length <= 9_500, `got ${read(pinned).length}`);
  assert.match(read(pinned), /只補回前 3000 字/u);
  assert.match(read(pinned), /Excerpt 16:/u, "the latest user turn survives");
  const count = (text) => text.match(/^Excerpt /gmu).length;
  assert.ok(count(read(pinned)) >= 4 && count(read(pinned)) < count(read(plain)));
});

test("scans past their deadline are dropped and the recovery packet still goes out", async () => {
  const extra = () => [assistant("📌 固定標準：~/rubric.md", "2026-07-16T05:02:00.000Z")];
  const run = async (name, optionalScanDeadline) => {
    const { result, audit } = await sessionStart(name, extra, { optionalScanDeadline });
    return { context: JSON.parse(result.stdout).hookSpecificOutput.additionalContext, audit };
  };
  const late = await run("deadline-passed", Date.now() - 1);
  assert.match(late.context, /^RECOVERY CONTEXT[\s\S]*preserve this verified conclusion/u);
  assert.match(late.context, /來不及找 📌 固定標準/u);
  assert.equal(late.audit.status, "ok");
  assert.equal(late.audit.anchor, "scan_timeout");
  const inTime = await run("deadline-ahead", Date.now() + 60_000);
  assert.equal(inTime.audit.anchor, "pin_unreadable");
});
