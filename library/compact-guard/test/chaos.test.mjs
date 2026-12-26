import assert from "node:assert/strict";
import { execFile, spawnSync } from "node:child_process";
import {
  chmod,
  copyFile,
  link,
  lstat,
  mkdir,
  mkdtemp,
  readFile,
  readdir,
  realpath,
  rm,
  symlink,
  unlink,
  utimes,
  writeFile
} from "node:fs/promises";
import { tmpdir } from "node:os";
import { basename, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import test from "node:test";
import { readPinnedFile } from "../src/anchor.mjs";
import { handleHook } from "../src/hooks.mjs";
import { install, mergeHooks, removeHooks, uninstall } from "../src/install.mjs";
import {
  appendAudit,
  claimCheckpointInjection,
  markCheckpointInjected,
  readCheckpoint,
  writeCheckpoint
} from "../src/storage.mjs";
import { selectEvidence } from "../src/text.mjs";
import { extractMessages } from "../src/transcript.mjs";

const execFileAsync = promisify(execFile);
const projectDir = resolve(import.meta.dirname, "..");
const compactGuardBin = fileURLToPath(new URL("../bin/compact-guard.mjs", import.meta.url));
const fixedNow = () => new Date("2026-07-16T06:00:00.000Z");

const temporaryDirectory = async (name) => mkdtemp(join(tmpdir(), `compact-guard-chaos-${name}-`));


test("1. transcript and selectEvidence normalize non-canonical ISO, numeric, empty, and malformed timestamps", async () => {
  const root = await temporaryDirectory("timestamps");
  const stateDir = join(root, "state");
  const claudeTranscript = join(root, "claude-timestamps.jsonl");
  const records = [
    {
      type: "user",
      uuid: "u-z",
      timestamp: "2026-07-16T00:00:00Z",
      message: { role: "user", content: "Constraint: keep UTC without ms." }
    },
    {
      type: "assistant",
      uuid: "a-micro",
      timestamp: "2026-07-16T00:01:00.123456Z",
      message: { id: "m-micro", role: "assistant", content: [{ type: "text", text: "Decision: support microseconds." }] }
    },
    {
      type: "user",
      uuid: "u-tz",
      timestamp: "2026-07-16T08:02:00+08:00",
      message: { role: "user", content: "Evidence: timezone offset parsed." }
    },
    {
      type: "assistant",
      uuid: "a-empty",
      timestamp: "",
      message: { id: "m-empty", role: "assistant", content: [{ type: "text", text: "Pending: empty timestamp allowed." }] }
    },
    {
      type: "user",
      uuid: "u-num",
      timestamp: 1784160000000,
      message: { role: "user", content: "Correction: numeric epoch timestamp." }
    },
    {
      type: "assistant",
      uuid: "a-bad",
      timestamp: "not-a-timestamp",
      message: { id: "m-bad", role: "assistant", content: [{ type: "text", text: "Recent: malformed timestamp falls back to null." }] }
    }
  ];
  await writeFile(claudeTranscript, `${records.map((r) => JSON.stringify(r)).join("\n")}\n`);

  const extracted = await extractMessages({ vendor: "claude", transcriptPath: claudeTranscript });
  assert.deepEqual(
    extracted.messages.map((m) => m.timestamp),
    [
      "2026-07-16T00:00:00.000Z",
      "2026-07-16T00:01:00.123Z",
      "2026-07-16T00:02:00.000Z",
      null,
      new Date(1784160000000).toISOString(),
      null
    ]
  );

  // selectEvidence called directly with raw unnormalized timestamps must also produce valid checkpoint entries
  const directEntries = selectEvidence([
    { id: "d1", role: "user", timestamp: "2026-07-16T00:00:00Z", text: "Decision: direct ISO no ms", index: 0 },
    { id: "d2", role: "assistant", timestamp: "", text: "Constraint: direct empty", index: 1 },
    { id: "d3", role: "user", timestamp: "garbage", text: "Evidence: direct garbage", index: 2 },
    { id: "d4", role: "assistant", timestamp: 1e20, text: "Pending: overflow number", index: 3 }
  ]);
  assert.deepEqual(
    directEntries.map((e) => e.timestamp),
    ["2026-07-16T00:00:00.000Z", null, null, null]
  );

  await writeCheckpoint({
    schemaVersion: 2,
    vendor: "claude",
    sessionId: "direct-select",
    trigger: "manual",
    transcriptPath: claudeTranscript,
    checkpointId: "00000000-0000-4000-8000-000000000002",
    recordCount: extracted.recordCount,
    messageCount: 4,
    capturedAt: fixedNow().toISOString(),
    entries: directEntries
  }, { stateDir });

  // End-to-end PreCompact must succeed instead of fail-closed blocking
  const preCompact = await handleHook({
    vendor: "claude",
    input: {
      hook_event_name: "PreCompact",
      session_id: "timestamp-session",
      transcript_path: claudeTranscript,
      trigger: "auto"
    },
    env: {}
  }, { stateDir, now: fixedNow });

  assert.deepEqual(preCompact, { stdout: "", stderr: "", exitCode: 0 });
  const stored = await readCheckpoint({ vendor: "claude", sessionId: "timestamp-session" }, { stateDir });
  assert.ok(stored);
  assert.ok(stored.entries.length >= 1);
});

test("1b. Codex transcript falls back from empty/malformed record.timestamp to valid payload.timestamp", async () => {
  const root = await temporaryDirectory("codex-ts");
  const transcriptPath = join(root, "codex.jsonl");
  await writeFile(transcriptPath, [
    JSON.stringify({ type: "session_meta", payload: { id: "s1", originator: "codex-tui" } }),
    JSON.stringify({
      type: "event_msg",
      timestamp: "",
      payload: { type: "user_message", timestamp: "2026-07-16T08:00:00+08:00", message: "Decision: codex fallback." }
    })
  ].join("\n") + "\n");

  const extracted = await extractMessages({ vendor: "codex", transcriptPath });
  assert.equal(extracted.messages[0].timestamp, "2026-07-16T00:00:00.000Z");
});

test("2. readPinnedFile rejects /etc, /private/etc, symlinks to /etc, macOS firmlinks, and sensitive system paths", async () => {
  const home = await temporaryDirectory("anchor-etc");
  const linkPath = join(home, "innocent-hosts.md");
  await symlink("/etc/hosts", linkPath);
  await mkdir(join(home, ".ssh"), { recursive: true });
  await writeFile(join(home, ".ssh", "id_ed25519"), "PRIVATE");

  assert.equal(await readPinnedFile("/etc/hosts", home), null);
  assert.equal(await readPinnedFile("/private/etc/hosts", home), null);
  assert.equal(await readPinnedFile("~/innocent-hosts.md", home), null);

  const realHome = await realpath(home);
  const firmlinkHosts = "/System/Volumes/Data/private/etc/hosts";
  const firmlinkSsh = `/System/Volumes/Data${join(realHome, ".ssh", "id_ed25519")}`;
  if (await lstat(firmlinkHosts).then(() => true, () => false)) {
    assert.equal(await readPinnedFile(firmlinkHosts, home), null);
  }
  if (await lstat(firmlinkSsh).then(() => true, () => false)) {
    assert.equal(await readPinnedFile(firmlinkSsh, home), null);
  }
});

test("3a. concurrent SessionStart(compact) calls inject at most once and mark others superseded without lock residue", async () => {
  const root = await temporaryDirectory("concurrent-sessionstart");
  const stateDir = join(root, "state");
  const transcriptPath = join(root, "claude.jsonl");
  await writeFile(transcriptPath, [
    JSON.stringify({
      type: "user",
      uuid: "u1",
      timestamp: "2026-07-16T05:00:00.000Z",
      message: { role: "user", content: "Decision: concurrent test." }
    })
  ].join("\n") + "\n");

  const sessionId = "concurrent-session";
  await handleHook({
    vendor: "claude",
    input: { hook_event_name: "PreCompact", session_id: sessionId, transcript_path: transcriptPath, trigger: "auto" },
    env: {}
  }, { stateDir, now: fixedNow });

  const results = await Promise.all(
    Array.from({ length: 6 }, () => handleHook({
      vendor: "claude",
      input: { hook_event_name: "SessionStart", source: "compact", session_id: sessionId, transcript_path: transcriptPath },
      env: {}
    }, { stateDir, now: fixedNow }))
  );

  const injected = results.filter((r) => {
    if (!r.stdout) return false;
    const parsed = JSON.parse(r.stdout);
    return Boolean(parsed.hookSpecificOutput?.additionalContext);
  });
  const empty = results.filter((r) => r.stdout === "" && r.stderr === "" && r.exitCode === 0);

  assert.equal(injected.length, 1);
  assert.equal(empty.length, 5);

  const checkpointFiles = await readdir(join(stateDir, "checkpoints-v2", "claude"));
  assert.deepEqual(checkpointFiles.filter((name) => name.endsWith(".lock")), []);

  const auditLines = (await readFile(join(stateDir, "audit-v2.jsonl"), "utf8"))
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line));
  const injections = auditLines.filter((row) => row.event === "injection");
  assert.equal(injections.filter((row) => row.status === "ok").length, 1);
  assert.equal(injections.filter((row) => row.status === "superseded").length, 5);
});

test("3b. PreCompact arriving during SessionStart(compact) is never marked injected by the older SessionStart", async () => {
  const root = await temporaryDirectory("race-precompact-during-sessionstart");
  const stateDir = join(root, "state");
  const transcriptPath = join(root, "claude.jsonl");
  const sessionId = "race-session";

  await writeFile(transcriptPath, `${JSON.stringify({
    type: "user",
    uuid: "u1",
    timestamp: "2026-07-16T05:00:00.000Z",
    message: { role: "user", content: "Decision: checkpoint one." }
  })}\n`);

  await handleHook({
    vendor: "claude",
    input: { hook_event_name: "PreCompact", session_id: sessionId, transcript_path: transcriptPath, trigger: "auto" },
    env: {}
  }, { stateDir, now: () => new Date("2026-07-16T06:00:00.000Z") });

  let c2Written = false;
  const s1 = await handleHook({
    vendor: "claude",
    input: { hook_event_name: "SessionStart", source: "compact", session_id: sessionId, transcript_path: transcriptPath },
    env: {}
  }, {
    stateDir,
    now: () => new Date("2026-07-16T06:01:00.000Z"),
    buildAnchorBlock: async () => {
      if (!c2Written) {
        c2Written = true;
        await writeFile(transcriptPath, [
          JSON.stringify({
            type: "user",
            uuid: "u1",
            timestamp: "2026-07-16T05:00:00.000Z",
            message: { role: "user", content: "Decision: checkpoint one." }
          }),
          JSON.stringify({
            type: "user",
            uuid: "u2",
            timestamp: "2026-07-16T05:05:00.000Z",
            message: { role: "user", content: "Decision: checkpoint two must not be lost." }
          })
        ].join("\n") + "\n");
        await handleHook({
          vendor: "claude",
          input: { hook_event_name: "PreCompact", session_id: sessionId, transcript_path: transcriptPath, trigger: "auto" },
          env: {}
        }, { stateDir, now: () => new Date("2026-07-16T06:02:00.000Z") });
      }
      return null;
    }
  });

  assert.match(JSON.parse(s1.stdout).hookSpecificOutput.additionalContext, /checkpoint one/u);

  const storedC2 = await readCheckpoint({ vendor: "claude", sessionId }, { stateDir });
  assert.equal(storedC2.injectedAt, undefined);

  const s2 = await handleHook({
    vendor: "claude",
    input: { hook_event_name: "SessionStart", source: "compact", session_id: sessionId, transcript_path: transcriptPath },
    env: {}
  }, { stateDir, now: () => new Date("2026-07-16T06:03:00.000Z") });

  assert.match(JSON.parse(s2.stdout).hookSpecificOutput.additionalContext, /checkpoint two must not be lost/u);
});

test("3c. markCheckpointInjected CAS refuses to overwrite a newer checkpoint and recovers from stale lock", async () => {
  const root = await temporaryDirectory("cas-and-stale-lock");
  const stateDir = join(root, "state");
  const base = {
    schemaVersion: 2,
    vendor: "claude",
    sessionId: "cas-session",
    trigger: "manual",
    transcriptPath: "/private/session.jsonl",
    recordCount: 2,
    messageCount: 1,
    entries: [{
      id: "e1",
      role: "assistant",
      category: "decision",
      timestamp: "2026-07-16T05:00:00.000Z",
      text: "Decision: keep CAS.",
      index: 0
    }]
  };

  await writeCheckpoint({ ...base, checkpointId: "00000000-0000-4000-8000-00000000000a", capturedAt: "2026-07-16T06:00:00.000Z" }, { stateDir });
  await writeCheckpoint({ ...base, checkpointId: "00000000-0000-4000-8000-00000000000b", capturedAt: "2026-07-16T06:01:00.000Z" }, { stateDir });

  const staleCas = await markCheckpointInjected({
    vendor: "claude",
    sessionId: "cas-session",
    injectedAt: "2026-07-16T06:02:00.000Z",
    expectedCapturedAt: "2026-07-16T06:00:00.000Z",
    expectedCheckpointId: "00000000-0000-4000-8000-00000000000a"
  }, { stateDir });
  assert.equal(staleCas, null);

  const current = await readCheckpoint({ vendor: "claude", sessionId: "cas-session" }, { stateDir });
  assert.equal(current.injectedAt, undefined);

  // Plant stale lock file
  const dir = join(stateDir, "checkpoints-v2", "claude");
  const [jsonName] = (await readdir(dir)).filter((n) => n.endsWith(".json"));
  const lockPath = join(dir, `${jsonName}.lock`);
  await writeFile(lockPath, "stale", { mode: 0o600 });
  const past = new Date(Date.now() - 60_000);
  await utimes(lockPath, past, past);

  const validCas = await markCheckpointInjected({
    vendor: "claude",
    sessionId: "cas-session",
    injectedAt: "2026-07-16T06:02:00.000Z",
    expectedCapturedAt: "2026-07-16T06:01:00.000Z",
    expectedCheckpointId: "00000000-0000-4000-8000-00000000000b"
  }, { stateDir });

  assert.equal(validCas.injectedAt, "2026-07-16T06:02:00.000Z");
  assert.deepEqual((await readdir(dir)).filter((n) => n.endsWith(".lock") || n.endsWith(".reclaim")), []);

  // Directory at lockPath must fail-fast without spinning until lockTimeoutMs
  await mkdir(lockPath);
  const dirStart = Date.now();
  await assert.rejects(
    writeCheckpoint({ ...base, checkpointId: "00000000-0000-4000-8000-00000000000c", capturedAt: "2026-07-16T06:02:30.000Z" }, {
      stateDir,
      lockTimeoutMs: 2_000
    }),
    (error) => error?.code === "unsafe_checkpoint_file"
  );
  assert.ok(Date.now() - dirStart < 500, "directory lock must fail-fast instead of busy-waiting");
  await rm(lockPath, { recursive: true, force: true });

  // Symlink at lockPath is reclaimed without touching symlink target
  const decoy = join(root, "decoy.txt");
  await writeFile(decoy, "KEEP");
  await symlink(decoy, lockPath);
  await writeCheckpoint({ ...base, checkpointId: "00000000-0000-4000-8000-00000000000d", capturedAt: "2026-07-16T06:03:00.000Z" }, { stateDir });
  assert.equal(await readFile(decoy, "utf8"), "KEEP");
  assert.deepEqual((await readdir(dir)).filter((n) => n.endsWith(".lock") || n.endsWith(".reclaim")), []);

  // Fresh active lock times out at lockTimeoutMs without being deleted
  await writeFile(lockPath, "foreign-live-lock\n", { mode: 0o600 });
  await assert.rejects(
    writeCheckpoint({ ...base, checkpointId: "00000000-0000-4000-8000-00000000000e", capturedAt: "2026-07-16T06:04:00.000Z" }, {
      stateDir,
      lockTimeoutMs: 60,
      lockStaleMs: 10_000
    }),
    (error) => error?.code === "checkpoint_lock_timeout"
  );
  assert.equal(await readFile(lockPath, "utf8"), "foreign-live-lock\n");
  await unlink(lockPath);

  // Concurrent stale lock reclamation mutual exclusion: 6 callers race on one stale lock
  await writeCheckpoint({ ...base, checkpointId: "00000000-0000-4000-8000-00000000000f", capturedAt: "2026-07-16T06:05:00.000Z" }, { stateDir });
  await writeFile(lockPath, "concurrent-stale\n", { mode: 0o600 });
  await utimes(lockPath, past, past);
  const raceClaims = await Promise.all(
    Array.from({ length: 6 }, (_, index) => claimCheckpointInjection({
      vendor: "claude",
      sessionId: "cas-session",
      injectedAt: `2026-07-16T06:05:0${index}.000Z`
    }, { stateDir, lockStaleMs: 5_000, lockTimeoutMs: 5_000 }))
  );
  assert.equal(raceClaims.filter((result) => result.status === "claimed").length, 1);
  assert.equal(raceClaims.filter((result) => result.status === "already_injected").length, 5);
  assert.deepEqual((await readdir(dir)).filter((n) => n.endsWith(".lock") || n.endsWith(".reclaim")), []);

  // Active .reclaim lock blocks stale lock removal; stale .reclaim lock is itself reclaimed
  const reclaimPath = `${lockPath}.reclaim`;
  await writeFile(lockPath, "stale-behind-reclaim\n", { mode: 0o600 });
  await utimes(lockPath, past, past);
  await writeFile(reclaimPath, "active-reclaim\n", { mode: 0o600 });
  await assert.rejects(
    writeCheckpoint({ ...base, checkpointId: "00000000-0000-4000-8000-000000000000", capturedAt: "2026-07-16T06:06:00.000Z" }, {
      stateDir,
      lockTimeoutMs: 60,
      lockStaleMs: 10_000
    }),
    (error) => error?.code === "checkpoint_lock_timeout"
  );
  assert.equal(await readFile(lockPath, "utf8"), "stale-behind-reclaim\n");
  assert.equal(await readFile(reclaimPath, "utf8"), "active-reclaim\n");

  await utimes(reclaimPath, past, past);
  await writeCheckpoint({ ...base, checkpointId: "00000000-0000-4000-8000-000000000001", capturedAt: "2026-07-16T06:07:00.000Z" }, {
    stateDir,
    lockStaleMs: 10_000
  });
  assert.deepEqual((await readdir(dir)).filter((n) => n.endsWith(".lock") || n.endsWith(".reclaim")), []);
});

test("4. CLI cleanly rejects oversized stdin with compact_guard_invalid_input and no stack trace", async () => {
  const root = await temporaryDirectory("oversized-stdin");
  const stateDir = join(root, "state");
  const payload = JSON.stringify({
    hook_event_name: "PreCompact",
    session_id: "big-session",
    transcript_path: "/missing.jsonl",
    trigger: "manual",
    padding: "x".repeat(4096)
  });

  const result = spawnSync(process.execPath, [
    compactGuardBin,
    "--vendor",
    "claude",
    "--managed-id",
    "compact-guard/v1/claude/precompact"
  ], {
    encoding: "utf8",
    env: {
      ...process.env,
      COMPACT_GUARD_HOME: stateDir,
      COMPACT_GUARD_MAX_STDIN_BYTES: "512"
    },
    input: payload
  });

  assert.equal(result.status, 1);
  assert.equal(result.stdout, "");
  assert.equal(result.stderr, "compact_guard_invalid_input");

  // Also check invalid JSON / non-object JSON produce clean fixed failure with no stack trace
  for (const badInput of ["[]", "{not-json", ""]) {
    const res = spawnSync(process.execPath, [
      compactGuardBin,
      "--vendor",
      "claude",
      "--managed-id",
      "compact-guard/v1/claude/precompact"
    ], {
      encoding: "utf8",
      env: { ...process.env, COMPACT_GUARD_HOME: stateDir },
      input: badInput
    });
    assert.equal(res.status, 1);
    assert.equal(res.stdout, "");
    assert.equal(res.stderr, "compact_guard_invalid_input");
  }
});

test("5. install/mergeHooks/removeHooks support nodejs and node22 while rejecting non-node commands and reporting INVALID_COMMAND", async () => {
  for (const exe of ["/usr/bin/nodejs", "/opt/node22/bin/node22", "/opt/bin/node-22"]) {
    const cmd = `${exe} /opt/compact-guard/bin/compact-guard.mjs`;
    const merged = mergeHooks({}, { vendor: "claude", command: cmd });
    assert.equal(merged.hooks.PreCompact.length, 1);
    const removed = removeHooks(merged, {
      commandMarker: "compact-guard/v1/claude/precompact",
      command: cmd
    });
    assert.equal("PreCompact" in removed.hooks, false);
  }

  for (const badExe of ["/usr/bin/printf", "/bin/sh", "/usr/bin/nodemon", "/usr/bin/node-gyp"]) {
    assert.throws(
      () => mergeHooks({}, { vendor: "claude", command: `${badExe} /opt/compact-guard/bin/compact-guard.mjs` }),
      (error) => error?.code === "INVALID_COMMAND"
    );
  }

  // Real install & uninstall via an executable genuinely named `nodejs`
  const root = await temporaryDirectory("nodejs-exe");
  const fakeHome = join(root, "home");
  await mkdir(join(fakeHome, ".claude"), { recursive: true });
  await mkdir(join(fakeHome, ".codex"), { recursive: true });
  const claudeSettingsPath = join(fakeHome, ".claude", "settings.json");
  const codexHooksPath = join(fakeHome, ".codex", "hooks.json");
  await writeFile(claudeSettingsPath, "{}\n", { mode: 0o600 });
  await writeFile(codexHooksPath, "{}\n", { mode: 0o600 });

  const nodejsName = process.platform === "win32" ? "nodejs.exe" : "nodejs";
  const nodejsBin = join(root, nodejsName);
  await link(process.execPath, nodejsBin).catch(() => copyFile(process.execPath, nodejsBin));
  await chmod(nodejsBin, 0o755);
  try {
    const installScript = `
      import { readFile } from "node:fs/promises";
      import { install, uninstall } from ${JSON.stringify(join(projectDir, "src", "install.mjs"))};
      const installed = await install({ homeDir: ${JSON.stringify(fakeHome)}, projectDir: ${JSON.stringify(projectDir)} });
      const claudeSettings = JSON.parse(await readFile(${JSON.stringify(claudeSettingsPath)}, "utf8"));
      const codexHooks = JSON.parse(await readFile(${JSON.stringify(codexHooksPath)}, "utf8"));
      const uninstalled = await uninstall({ homeDir: ${JSON.stringify(fakeHome)}, projectDir: ${JSON.stringify(projectDir)} });
      process.stdout.write(JSON.stringify({ execPath: process.execPath, installed, claudeSettings, codexHooks, uninstalled }));
    `;
    const { stdout } = await execFileAsync(nodejsBin, ["--input-type=module", "-e", installScript]);
    const { execPath, installed, claudeSettings, codexHooks, uninstalled } = JSON.parse(stdout);
    assert.equal(basename(execPath), nodejsName);
    assert.equal(installed.status, "installed");
    for (const settings of [claudeSettings, codexHooks]) {
      for (const groups of Object.values(settings.hooks)) {
        const command = groups[0].hooks[0].command;
        assert.match(command, /^'[^']+'/u);
        const exe = command.slice(1, command.indexOf("'", 1));
        assert.equal(basename(exe), nodejsName);
      }
    }
    assert.equal(uninstalled.status, "uninstalled");
    assert.deepEqual(JSON.parse(await readFile(claudeSettingsPath, "utf8")), { hooks: {} });
    assert.deepEqual(JSON.parse(await readFile(codexHooksPath, "utf8")), { hooks: {} });
  } finally {
    await rm(nodejsBin, { force: true });
  }

  // Trigger INVALID_COMMAND inside installTarget and uninstallTarget and verify errorCode is INVALID_COMMAND (not IO_ERROR)
  const invalidProjHome = await temporaryDirectory("invalid-cmd-code");
  await mkdir(join(invalidProjHome, ".claude"), { recursive: true });
  await mkdir(join(invalidProjHome, ".codex"), { recursive: true });
  await writeFile(join(invalidProjHome, ".claude", "settings.json"), "{}\n");
  await writeFile(join(invalidProjHome, ".codex", "hooks.json"), "{}\n");
  const badProjectDir = join(invalidProjHome, "bad\nproject");
  const errReport = await install({ homeDir: invalidProjHome, projectDir: badProjectDir });
  assert.equal(errReport.status, "failed");
  assert.deepEqual(errReport.targets.map((t) => t.errorCode), ["INVALID_COMMAND", "INVALID_COMMAND"]);

  const uninstallErrReport = await uninstall({ homeDir: invalidProjHome, projectDir: badProjectDir });
  assert.equal(uninstallErrReport.status, "failed");
  assert.deepEqual(uninstallErrReport.targets.map((t) => t.errorCode), ["INVALID_COMMAND", "INVALID_COMMAND"]);
});

test("6a. SessionStart passes env.HOME to buildAnchorBlock so isolated HOME is respected", async () => {
  const root = await temporaryDirectory("env-home");
  const fakeHome = join(root, "fake-home");
  const stateDir = join(root, "state");
  await mkdir(fakeHome, { recursive: true });
  await writeFile(join(fakeHome, "rubric.md"), "ISOLATED_HOME_RUBRIC");

  const transcriptPath = join(root, "claude.jsonl");
  await writeFile(transcriptPath, [
    JSON.stringify({
      type: "user",
      uuid: "u1",
      timestamp: "2026-07-16T05:00:00.000Z",
      message: { role: "user", content: "Decision: test isolated home." }
    }),
    JSON.stringify({
      type: "assistant",
      uuid: "a1",
      timestamp: "2026-07-16T05:01:00.000Z",
      message: { id: "m1", role: "assistant", content: [{ type: "text", text: "📌 固定標準：~/rubric.md" }] }
    })
  ].join("\n") + "\n");

  await handleHook({
    vendor: "claude",
    input: { hook_event_name: "PreCompact", session_id: "home-session", transcript_path: transcriptPath, trigger: "manual" },
    env: { HOME: fakeHome }
  }, { stateDir, now: fixedNow });

  const start = await handleHook({
    vendor: "claude",
    input: { hook_event_name: "SessionStart", source: "compact", session_id: "home-session", transcript_path: transcriptPath },
    env: { HOME: fakeHome }
  }, { stateDir, now: fixedNow });

  const context = JSON.parse(start.stdout).hookSpecificOutput.additionalContext;
  assert.match(context, /ISOLATED_HOME_RUBRIC/u);
});

test("6b. extractMessages ignores valid JSON null/scalar lines without deducting final recordCount", async () => {
  const root = await temporaryDirectory("json-scalars");
  const transcriptPath = join(root, "scalars.jsonl");
  const lines = [
    JSON.stringify({
      type: "user",
      uuid: "u1",
      timestamp: "2026-07-16T05:00:00.000Z",
      message: { role: "user", content: "Decision: count scalar lines properly." }
    }),
    "123",
    "true",
    '"hello"',
    "[1,2]",
    "null"
  ];
  // No trailing newline! Final line is valid JSON "null"
  await writeFile(transcriptPath, lines.join("\n"));

  const extracted = await extractMessages({ vendor: "claude", transcriptPath });
  assert.equal(extracted.messages.length, 1);
  assert.equal(extracted.recordCount, 6);
});

test("6c. appendAudit refuses to follow an audit-v2.jsonl symlink", async () => {
  const root = await temporaryDirectory("audit-symlink");
  const stateDir = join(root, "state");
  await mkdir(stateDir, { recursive: true, mode: 0o700 });
  await chmod(stateDir, 0o700);
  const victim = join(root, "victim.txt");
  await writeFile(victim, "ORIGINAL\n");
  await symlink(victim, join(stateDir, "audit-v2.jsonl"));

  await assert.rejects(
    appendAudit({
      schemaVersion: 2,
      event: "checkpoint",
      vendor: "claude",
      surface: "claude-code",
      status: "ok",
      timestamp: "2026-07-16T00:00:00.000Z"
    }, { stateDir }),
    (error) => error?.code === "ELOOP" || error?.code === "unsafe_audit_file"
  );
  assert.equal(await readFile(victim, "utf8"), "ORIGINAL\n");
});
