import assert from "node:assert/strict";
import test from "node:test";
import {
  extractMicroAnchorFromRecords,
  MAX_MICRO_ANCHOR_CHARACTERS
} from "../src/micro-anchor.mjs";

test("extractMicroAnchorFromRecords keeps only still-open background tasks/agents missing from prose", () => {
  const records = [
    {
      type: "user",
      message: {
        role: "user",
        content: [
          {
            type: "tool_result",
            content: "Async agent launched successfully. agentId: a1111111111111111"
          }
        ]
      }
    },
    {
      type: "user",
      message: {
        role: "user",
        content: "<task-notification><task-id>a1111111111111111</task-id><status>completed</status></task-notification>"
      }
    },
    {
      type: "user",
      message: {
        role: "user",
        content: [
          {
            type: "tool_result",
            content: "Async agent launched successfully. agentId: b2222222222222222"
          }
        ]
      }
    },
    {
      type: "assistant",
      message: {
        role: "assistant",
        content: [
          {
            type: "tool_use",
            name: "Edit",
            input: { file_path: "/Users/dev/app/src/index.mjs" }
          }
        ]
      }
    }
  ];

  const block = extractMicroAnchorFromRecords(records, "RECOVERY CONTEXT\n> plain prose");
  assert.ok(block);
  assert.ok(block.length <= MAX_MICRO_ANCHOR_CHARACTERS);
  assert.equal(block.includes("a1111111111111111"), false, "completed task must be excluded");
  assert.equal(block.includes("b2222222222222222"), true);
  assert.equal(block.includes("/Users/dev/app/src/index.mjs"), true);

  // Suppresses completely when recoveryPacket already contains both anchors
  const suppressed = extractMicroAnchorFromRecords(
    records,
    "RECOVERY CONTEXT\n> b2222222222222222 edited /Users/dev/app/src/index.mjs"
  );
  assert.equal(suppressed, null);
});

test("extractMicroAnchorFromRecords returns null for quiet prose-only sessions and redacts secrets in errors", () => {
  assert.equal(
    extractMicroAnchorFromRecords([
      { type: "user", message: { role: "user", content: "hello" } },
      { type: "assistant", message: { role: "assistant", content: [{ type: "text", text: "hi" }] } }
    ], "RECOVERY CONTEXT"),
    null
  );

  const errBlock = extractMicroAnchorFromRecords([
    {
      type: "user",
      message: {
        role: "user",
        content: [
          {
            type: "tool_result",
            is_error: true,
            content: "Auth failed with Bearer secret-token-value-123456789"
          }
        ]
      }
    }
  ], "RECOVERY CONTEXT");
  assert.ok(errBlock);
  assert.equal(errBlock.includes("secret-token-value-123456789"), false);
  assert.match(errBlock, /\[REDACTED\]/);
});

const toolUse = (id, name, input, metadata = {}) => ({
  ...metadata,
  type: "assistant",
  message: { role: "assistant", content: [{ type: "tool_use", id, name, input }] }
});

const toolResult = (id, content, isError = false) => ({
  type: "user",
  message: { role: "user", content: [{ type: "tool_result", tool_use_id: id, content, is_error: isError }] }
});

const verificationLines = (command) => {
  const block = extractMicroAnchorFromRecords([toolUse("bash", "Bash", { command })]);
  return (block ?? "").split("\n").filter((line) => line.startsWith("- Verification command: "));
};

test("shell script anchors require a verification basename without a mutating action", () => {
  for (const script of ["test.sh", "scripts/check_all.sh", "verify-foo.sh", "helper-test.sh", "run-tests.sh", "smoke-api.sh"]) {
    for (const prefix of ["bash ", "sh ", "./"]) {
      const command = `${prefix}${script}`;
      assert.deepEqual(verificationLines(command), [`- Verification command: ${command}`]);
    }
  }
  for (const command of ["bash deploy.sh", "bash build.sh", "sh build.sh", "sh scripts/install-test.sh", "bash scripts/check-release.sh", "bash scripts/contest.sh", "bash -n deploy.sh"]) {
    assert.deepEqual(verificationLines(command), [], command);
  }
});

test("compound Bash anchors preserve the complete verification command", () => {
  const prefix = "cd /r && npm test ";
  const maxLengthCommand = `${prefix}${"x".repeat(200 - prefix.length)}`;
  for (const command of ["cd /repo && npm test", "npm test 2>&1 | tail -n 20", "cd /r && npm test 2>&1 | tail -20", "cd '/my repo' && npm test 2>&1 | tail -20", maxLengthCommand]) {
    assert.deepEqual(verificationLines(command), [`- Verification command: ${command}`]);
  }
  const command = "cd /r && npm test 2>&1 | tail -20";
  assert.equal(extractMicroAnchorFromRecords([
    toolUse("bash", "Bash", { command })
  ], `RECOVERY CONTEXT\n> Verification command: ${command}`), null);
  for (const command of [
    `${maxLengthCommand}x`,
    "test -f package.json", "[ -f package.json ]", "npm test && test -f package.json", "npm test &",
    "git -C /repo commit -m update; npm test", "npm test && git push", "git reset --hard && npm test",
    "npm test || rm -rf build", "npm test; mv build old", "npm test && bash deploy.sh",
    "npm test > result.txt", "npm test $(touch result.txt)", "npm test | tail -n 20 > result.txt",
    "make test install", "npm run test:deploy", "npx eslint --fix .", "npx biome migrate",
    "npm test && cargo fmt", "deno fmt; npm test", `npm test ${"x".repeat(200)}`
  ]) {
    assert.deepEqual(verificationLines(command), [], command);
  }
});

test("six open agents leave room for the most recent edit, branch, and unresolved error", () => {
  const ids = Array.from({ length: 6 }, (_, i) => `${i + 1}abcdef012345678`);
  const file = `/repo/${"a".repeat(90)}.mjs`;
  const branch = `fix/${"b".repeat(110)}`;
  const error = `Build failed while checking module ${"c".repeat(45)}`;
  const block = extractMicroAnchorFromRecords([
    ...ids.map((id) => toolResult(id, `Async agent launched successfully. agentId: ${id}`)),
    toolUse("branch", "Bash", { command: "git branch --show-current" }),
    toolResult("branch", branch),
    toolUse("late-edit", "Edit", { file_path: file }),
    toolResult("late-edit", error, true)
  ]);
  assert.deepEqual(block.split("\n").slice(2), [
    `- Last edit: ${file}`, `- Git branch: ${branch}`, `- Unresolved error: ${error}`
  ]);
  assert.deepEqual([...block.matchAll(/agent:([\da-f]+)/gu)].map((match) => match[1]), ids.slice(-3).reverse());
  assert.ok(block.length <= MAX_MICRO_ANCHOR_CHARACTERS);
});

test("background tasks with output already read have one overflow slot", () => {
  const records = [1, 2].flatMap((id) => {
    const file = `/repo/task${id}.output`;
    return [
      toolResult(`bash-${id}`, `Command running in background with ID: task00${id}. Output is being written to: ${file}`),
      toolUse(`read-${id}`, "Read", { file_path: file }),
      toolResult(`read-${id}`, "task still running")
    ];
  });
  const block = extractMicroAnchorFromRecords(records);
  assert.match(block, /- Open bg: task:task002 \(\/repo\/task2\.output\)/u);
  assert.doesNotMatch(block, /task001/u);
});

test("targeted errors last 35 records and untargeted errors last 15", () => {
  const filler = (count) => Array.from({ length: count }, () => ({ type: "user", message: { role: "user", content: "Continue." } }));
  const errorAtAge = (name, input, age) => extractMicroAnchorFromRecords([
    toolUse("error", name, input), toolResult("error", "Request timed out in the upstream service", true), ...filler(age)
  ]);
  assert.match(errorAtAge("WebFetch", {}, 15), /Unresolved error:/u);
  assert.equal(errorAtAge("WebFetch", {}, 30), null);
  assert.match(errorAtAge("Bash", { command: "git status" }, 35), /Unresolved error:/u);
  assert.equal(errorAtAge("Bash", { command: "git status" }, 36), null);
});

test("only a successful full-file Read clears a prior range on the same path", () => {
  const file_path = "/repo/src/anchor.mjs";
  const ranged = [toolUse("range", "Read", { file_path, offset: 5, limit: 12 }), toolResult("range", "some lines")];
  const full = toolUse("full", "Read", { file_path });
  assert.match(extractMicroAnchorFromRecords([...ranged, full, toolResult("full", "Permission denied", true)]), /offset=5, limit=12/u);
  const block = extractMicroAnchorFromRecords([...ranged, full, toolResult("full", "whole file")]);
  assert.match(block, /^- Read: \/repo\/src\/anchor\.mjs$/mu);
  assert.doesNotMatch(block, /offset=/u);
});

test("Bash retries clear an error only in the same normalized working directory", () => {
  const command = "npm test";
  const records = [
    toolUse("first", "Bash", { command }, { cwd: "/dirA/src/.." }),
    toolResult("first", "Assertion failed in dirA", true),
    toolUse("elsewhere", "Bash", { command, workdir: "/dirB" }),
    toolResult("elsewhere", "Passed tests")
  ];
  assert.match(extractMicroAnchorFromRecords(records), /Unresolved error: Assertion failed in dirA/u);
  assert.doesNotMatch(extractMicroAnchorFromRecords([
    ...records,
    toolUse("retry", "Bash", { command, cwd: "/dirA/" }),
    toolResult("retry", "Passed tests here too")
  ]), /Unresolved error/u);
});

test("a Bash background launch leaves an earlier synchronous error unresolved", () => {
  const command = "npm test";
  const failed = [toolUse("sync", "Bash", { command }), toolResult("sync", "Assertion failed in parser", true)];
  const launched = [toolUse("bg", "Bash", { command, run_in_background: true }), toolResult("bg", "Started")];
  assert.match(extractMicroAnchorFromRecords([...failed, ...launched]), /Unresolved error: Assertion failed in parser/u);
  assert.doesNotMatch(extractMicroAnchorFromRecords([
    ...failed, ...launched, toolUse("retry", "Bash", { command }), toolResult("retry", "Passed tests")
  ]), /Unresolved error/u);
});

test("Git branch anchors ignore prose and discard stale names when HEAD is detached", () => {
  const records = [
    toolUse("branch", "Bash", { command: "git -C /repo status -sb" }),
    toolResult("branch", "## fix/current...origin/fix/current"),
    toolUse("text", "Bash", { command: "printf 'On branch impersonator'" }),
    toolResult("text", "On branch impersonator"),
    toolResult("unpaired", "Switched to branch 'other'")
  ];
  const staleTurn = { type: "user", gitBranch: "stale-topic", message: { role: "user", content: "Continue." } };
  assert.equal(extractMicroAnchorFromRecords([staleTurn]), null);
  assert.match(extractMicroAnchorFromRecords([...records, staleTurn]), /Git branch: fix\/current/u);
  for (const [command, output] of [["git status", "HEAD detached at d00f00d"], ["git rev-parse --abbrev-ref HEAD", "HEAD"], ["git branch --show-current", ""]]) {
    const detached = [...records, toolUse("detach", "Bash", { command }), toolResult("detach", output)];
    assert.equal(extractMicroAnchorFromRecords(detached), null);
    assert.equal(extractMicroAnchorFromRecords([...detached, staleTurn]), null);
  }
});

test("a completion that arrives while the agent is busy closes the background task", () => {
  const launch = (id) => ({
    type: "user", message: { role: "user", content: [{ type: "tool_result", content: `Async agent launched successfully. agentId: ${id}` }] }
  });
  const notice = (id, status, commandMode = "task-notification") => ({
    type: "attachment",
    attachment: { type: "queued_command", commandMode, prompt: `<task-notification><task-id>${id}</task-id><status>${status}</status></task-notification>` }
  });
  const [done, running, typed] = ["a1111111111111111", "a2222222222222222", "a3333333333333333"];
  const anchor = extractMicroAnchorFromRecords([
    launch(done), launch(running), launch(typed),
    notice(done, "completed"), notice(running, "running"), notice(typed, "completed", "prompt")
  ]);
  assert.doesNotMatch(anchor, new RegExp(done, "u"));
  assert.match(anchor, new RegExp(running, "u"));
  assert.match(anchor, new RegExp(typed, "u"), "text the user pasted is not a completion notice");
});

test("a background task the agent stopped itself is no longer open", () => {
  const launch = (id, taskId) => [
    toolUse(id, "Bash", { command: `sleep ${id.length}`, run_in_background: true }),
    toolResult(id, `Command running in background with ID: ${taskId}. Output is being written to: /tmp/tasks/${taskId}.output.`)
  ];
  const stop = (id, taskId, text, isError) => [toolUse(id, "TaskStop", { task_id: taskId }), toolResult(id, text, isError)];
  const anchor = extractMicroAnchorFromRecords([
    ...launch("l1", "bstopped1"), ...launch("l2", "bfinished"), ...launch("l3", "brefused1"),
    ...stop("s1", "bstopped1", '{"message":"Successfully stopped task: bstopped1 (sleep 2)","task_id":"bstopped1"}'),
    ...stop("s2", "bfinished", "<tool_use_error>Task bfinished is not running (status: completed)</tool_use_error>", true),
    ...stop("s3", "brefused1", "The user declined this action", true)
  ]);
  assert.doesNotMatch(anchor, /bstopped1|bfinished/u);
  assert.match(anchor, /brefused1/u, "a stop that did not go through leaves the task open");
});

test("only a launch Claude Code itself recorded opens a background task", () => {
  const moved = "Command was moved to the background (ID: bmoved111) so that a message that arrived while it was running could be delivered. Output is being written to: /tmp/tasks/bmoved111.output.";
  const quotedBash = "Command running in background with ID: bquoted11. Output is being written to: /tmp/tasks/bquoted11.output.";
  const quotedAgent = "Async agent launched successfully.\nagentId: aaaaaaaaaaaaaaaa1";
  const anchor = extractMicroAnchorFromRecords([
    toolUse("t1", "Bash", { command: "npm run build" }),
    { ...toolResult("t1", moved), toolUseResult: { stdout: "", backgroundTaskId: "bmoved111", backgroundOutputPath: "/tmp/tasks/bmoved111.output" } },
    toolUse("t2", "Bash", { command: "cat old.jsonl" }),
    { ...toolResult("t2", `${quotedBash}\n${quotedAgent}`), toolUseResult: { stdout: "…" } },
    toolUse("t4", "Agent", { prompt: "look" }),
    { ...toolResult("t4", "Async agent launched successfully.\nagentId: abbbbbbbbbbbbbbbb"), toolUseResult: { isAsync: true, status: "async_launched", agentId: "abbbbbbbbbbbbbbbb" } }
  ]);
  assert.match(anchor, /task:bmoved111 \(\/tmp\/tasks\/bmoved111\.output\)/u);
  assert.match(anchor, /agent:abbbbbbbbbbbbbbbb/u);
  assert.doesNotMatch(anchor, /bquoted11|aaaaaaaaaaaaaaaa1/u);
});

test("one notice that names several tasks closes all of them", () => {
  const launch = (id, taskId) => [
    toolUse(id, "Bash", { command: "npm run dev", run_in_background: true }),
    { ...toolResult(id, "started"), toolUseResult: { backgroundTaskId: taskId, backgroundOutputPath: `/tmp/tasks/${taskId}.output` } }
  ];
  const notice = "<task-notification>\n<task-id>blost1111</task-id>\n<task-id>blost2222</task-id>\n<status>stopped</status>\n</task-notification>";
  const anchor = extractMicroAnchorFromRecords([
    ...launch("l1", "blost1111"), ...launch("l2", "blost2222"), ...launch("l3", "balive333"),
    { type: "user", promptSource: "system", message: { role: "user", content: notice } }
  ]);
  assert.doesNotMatch(anchor, /blost/u);
  assert.match(anchor, /balive333/u);
});
