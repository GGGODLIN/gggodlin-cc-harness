import assert from "node:assert/strict";
import { writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { extractMessages, inspectTranscript } from "../src/transcript.mjs";

const fixturePath = (name) => new URL(`./fixtures/${name}`, import.meta.url);

const temporaryTranscript = async (name, records) => {
  const transcriptPath = join(tmpdir(), `compact-guard-${name}-${process.pid}.jsonl`);
  await writeFile(transcriptPath, records.map((record) => JSON.stringify(record)).join("\n"));
  return transcriptPath;
};

test("Claude extracts user strings and aggregates assistant text by stable source ID", async () => {
  const transcriptPath = fixturePath("claude.jsonl");

  const result = await extractMessages({ vendor: "claude", transcriptPath });

  assert.deepEqual(result.messages, [
    {
      id: "claude-user-1",
      role: "user",
      timestamp: "2026-07-16T00:00:00.000Z",
      text: "Keep this local only.",
      index: 0
    },
    {
      id: "claude-message-1",
      role: "assistant",
      timestamp: "2026-07-16T00:01:00.000Z",
      text: "The first finding is unsupported.\n\nThe current verdict is reject.",
      index: 1
    },
    {
      id: "claude-request-fallback",
      role: "assistant",
      timestamp: "2026-07-16T00:01:02.000Z",
      text: "Request fallback part one.\n\nRequest fallback part two.",
      index: 2
    },
    {
      id: "claude-uuid-fallback",
      role: "assistant",
      timestamp: "2026-07-16T00:01:04.000Z",
      text: "UUID fallback response.",
      index: 3
    }
  ]);
  assert.equal(result.recordCount, 17);
  assert.deepEqual(Object.keys(result).sort(), ["messages", "recordCount"]);
});

test("Codex extracts human event messages and assistant response messages only", async () => {
  const transcriptPath = fixturePath("codex.jsonl");

  const result = await extractMessages({ vendor: "codex", transcriptPath });

  assert.deepEqual(result.messages, [
    {
      id: "codex:user:2",
      role: "user",
      timestamp: "2026-07-16T01:01:00.100Z",
      text: "Do not browse the web.",
      index: 0
    },
    {
      id: "codex-assistant-1",
      role: "assistant",
      timestamp: "2026-07-16T01:02:00.000Z",
      text: "The local evidence supports the fix.",
      index: 1
    }
  ]);
  const text = result.messages.map((message) => message.text).join("\n");
  assert.doesNotMatch(text, /<recommended_plugins>/u);
  assert.doesNotMatch(text, /# AGENTS\.md instructions/u);
  assert.doesNotMatch(text, /<environment_context>/u);
  assert.equal(result.recordCount, 9);
  assert.deepEqual(Object.keys(result).sort(), ["messages", "recordCount"]);
});

test("pure Claude and metadata-marked Codex subagent transcripts reject with a fixed code", async () => {
  for (const vendor of ["claude", "codex"]) {
    await assert.rejects(
      extractMessages({
        vendor,
        transcriptPath: fixturePath(`${vendor}-subagent.jsonl`)
      }),
      (error) => error?.code === "subagent_transcript"
    );
  }
});

test("each Codex subagent metadata indicator rejects the whole transcript", async () => {
  const indicators = [
    { source: { subagent: { other: "guardian" } } },
    { parent_thread_id: "parent-thread" }
  ];

  for (const [index, indicator] of indicators.entries()) {
    const transcriptPath = await temporaryTranscript(`codex-subagent-indicator-${index}`, [
      {
        type: "session_meta",
        payload: { id: `subagent-${index}`, ...indicator }
      },
      {
        type: "event_msg",
        payload: { type: "user_message", message: "Subagent request" }
      }
    ]);
    await assert.rejects(
      extractMessages({ vendor: "codex", transcriptPath }),
      (error) => error?.code === "subagent_transcript"
    );
  }
});

test("Claude extracts user text-block arrays", async () => {
  const transcriptPath = await temporaryTranscript("claude-user-blocks", [{
    type: "user",
    uuid: "claude-user-blocks",
    timestamp: "2026-07-16T02:10:00.000Z",
    message: {
      role: "user",
      content: [
        { type: "text", text: "First user block." },
        { type: "text", text: "Second user block." }
      ]
    }
  }]);

  const result = await extractMessages({ vendor: "claude", transcriptPath });

  assert.equal(result.messages.length, 1);
  assert.equal(result.messages[0].text, "First user block.\n\nSecond user block.");
});

test("Claude excludes a whole user array when it contains a tool result", async () => {
  const transcriptPath = await temporaryTranscript("claude-mixed-tool-result", [
    {
      type: "user",
      uuid: "claude-safe-user",
      timestamp: "2026-07-16T02:11:00.000Z",
      message: { role: "user", content: "Safe user text." }
    },
    {
      type: "user",
      uuid: "claude-mixed-user",
      timestamp: "2026-07-16T02:12:00.000Z",
      message: {
        role: "user",
        content: [
          { type: "text", text: "Text beside tool output." },
          { type: "tool_result", tool_use_id: "tool-1", content: "Tool output." }
        ]
      }
    }
  ]);

  const result = await extractMessages({ vendor: "claude", transcriptPath });

  assert.deepEqual(result.messages.map(({ id, text }) => ({ id, text })), [
    { id: "claude-safe-user", text: "Safe user text." }
  ]);
});

test("Claude excludes system-originated user records such as background task notifications", async () => {
  const transcriptPath = await temporaryTranscript("claude-system-origin", [
    {
      type: "user",
      uuid: "claude-typed-user",
      timestamp: "2026-07-16T02:13:00.000Z",
      promptSource: "typed",
      turnOrigin: "human",
      message: { role: "user", content: "Why does <task-notification> keep appearing?" }
    },
    {
      type: "user",
      uuid: "claude-task-notification",
      timestamp: "2026-07-16T02:14:00.000Z",
      promptSource: "system",
      turnOrigin: "task_notification",
      message: { role: "user", content: "<task-notification>\n<status>completed</status>\n</task-notification>" }
    },
    {
      type: "user",
      uuid: "claude-system-source-only",
      timestamp: "2026-07-16T02:15:00.000Z",
      promptSource: "system",
      message: { role: "user", content: "<task-notification>\n<status>failed</status>\n</task-notification>" }
    },
    {
      type: "user",
      uuid: "claude-notification-origin-only",
      timestamp: "2026-07-16T02:16:00.000Z",
      turnOrigin: "task_notification",
      message: { role: "user", content: "This session is being continued from a previous conversation." }
    }
  ]);

  const result = await extractMessages({ vendor: "claude", transcriptPath });

  assert.deepEqual(result.messages.map(({ id }) => id), ["claude-typed-user"]);
});

test("malformed records are counted and a transcript without messages rejects", async () => {
  const transcriptPath = join(tmpdir(), `compact-guard-empty-${process.pid}.jsonl`);
  await writeFile(
    transcriptPath,
    [
      "malformed",
      JSON.stringify({ type: "event_msg", payload: { type: "user_message", message: "   " } }),
      JSON.stringify({ type: "response_item", payload: { type: "message", role: "developer", content: [] } })
    ].join("\n")
  );

  await assert.rejects(
    extractMessages({ vendor: "codex", transcriptPath }),
    /no valid conversation messages/i
  );
});

test("an incomplete final JSONL fragment is deferred instead of counted as malformed", async () => {
  const transcriptPath = join(tmpdir(), `compact-guard-partial-${process.pid}.jsonl`);
  const completeRecord = JSON.stringify({
    timestamp: "2026-07-16T02:00:00.000Z",
    type: "event_msg",
    payload: {
      type: "user_message",
      message: "Complete record"
    }
  });
  await writeFile(transcriptPath, `${completeRecord}\n{"type":"response_item"`);

  const result = await extractMessages({ vendor: "codex", transcriptPath });

  assert.equal(result.recordCount, 1);
  assert.equal(result.messages.length, 1);
  assert.deepEqual(Object.keys(result).sort(), ["messages", "recordCount"]);
});

const queued = (prompt, attachment = {}, record = {}) => ({
  type: "attachment", uuid: "queued", timestamp: "2026-12-25T00:01:00.000Z", ...record,
  attachment: { type: "queued_command", commandMode: "prompt", prompt, origin: { kind: "human" }, ...attachment }
});

test("Claude keeps prompts typed while the agent is busy and nothing else stored the same way", async () => {
  const transcriptPath = await temporaryTranscript("queued", [
    { type: "user", uuid: "u1", timestamp: "2026-12-25T00:00:00.000Z", message: { role: "user", content: "delete it" } },
    queued("wait, do not delete it"),
    queued([{ type: "text", text: "see image" }, { type: "image" }], {}, { uuid: "blocks" }),
    queued("from a peer", { origin: { kind: "peer" } }),
    queued("no origin", { origin: undefined }),
    queued("meta", { isMeta: true }),
    queued("sidechain", {}, { isSidechain: true }),
    queued("<task-notification>done</task-notification>", { commandMode: "task-notification", origin: { kind: "task-notification" } }),
    { type: "attachment", attachment: { type: "file", prompt: "other attachment" } }
  ]);
  const { messages } = await extractMessages({ vendor: "claude", transcriptPath });
  assert.deepEqual(messages.map(({ id, role, text }) => [id, role, text]), [
    ["u1", "user", "delete it"], ["queued", "user", "wait, do not delete it"], ["blocks", "user", "see image"]
  ]);
});

test("Codex reads user text from both the old and the 0.177+ event", async () => {
  const event = (payload) => ({ type: "event_msg", timestamp: "2026-12-25T00:00:00.000Z", payload });
  const transcriptPath = await temporaryTranscript("codex-item", [
    { type: "session_meta", payload: { id: "s" } },
    event({ type: "user_message", message: "old format" }),
    event({ type: "item_completed", item: { type: "UserMessage", id: "i1", content: [{ type: "text", text: "new format" }, { type: "local_image", path: "/x" }] } }),
    event({ type: "item_completed", item: { type: "AgentMessage", id: "i2", content: [{ type: "text", text: "not the user" }] } }),
    { type: "response_item", payload: { type: "message", role: "user", content: [{ type: "input_text", text: "# AGENTS.md instructions" }] } }
  ]);
  const { messages } = await extractMessages({ vendor: "codex", transcriptPath });
  assert.deepEqual(messages.map(({ role, text }) => [role, text]), [["user", "old format"], ["user", "new format"]]);
});

test("Claude scope is settled by the first main-line message, not by reading the whole file", async () => {
  const chat = (isSidechain) => ({ type: "user", isSidechain, message: { role: "user", content: "x" } });
  const inspect = async (name, records) => inspectTranscript({ vendor: "claude", transcriptPath: await temporaryTranscript(name, records) });
  assert.deepEqual(await inspect("scope-main-late", [{ type: "system" }, chat(true), chat(false), chat(true)]),
    { isSubagent: false, isRoot: true, originator: null });
  assert.deepEqual(await inspect("scope-side", [chat(true), chat(true)]), { isSubagent: true, isRoot: false, originator: null });
  assert.deepEqual(await inspect("scope-none", [{ type: "system" }]), { isSubagent: false, isRoot: false, originator: null });
});
