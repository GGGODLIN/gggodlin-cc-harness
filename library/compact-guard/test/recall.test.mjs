import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdir, mkdtemp, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { renderRecoveryPacket, withUserLines } from "../src/text.mjs";
import { canLocateUserLine, recall } from "../src/recall.mjs";

const script = fileURLToPath(new URL("../bin/recall.mjs", import.meta.url));
const sessionId = "fixture-main";
const user = (content, overrides = {}) => ({
  sessionId, type: "user", promptSource: "typed", turnOrigin: "human",
  message: { role: "user", content }, ...overrides
});
const assistant = (text) => ({
  sessionId, type: "assistant", message: { role: "assistant", content: [{ type: "text", text }] }
});

const fixture = async (t, records) => {
  const home = await mkdtemp(join(tmpdir(), "compact-guard-recall-"));
  t.after(() => rm(home, { recursive: true, force: true }));
  const dir = join(home, "projects", "project");
  await mkdir(dir, { recursive: true });
  const path = join(dir, `${sessionId}.jsonl`);
  await writeFile(path, records.map(r => typeof r === "string" ? r : JSON.stringify(r)).join("\n"));
  const run = (args = [path], id = sessionId, env = {}) => spawnSync(process.execPath, [script, ...args], {
    encoding: "utf8", env: { HOME: home, CLAUDE_CONFIG_DIR: home, CLAUDE_CODE_SESSION_ID: id, ...env }
  });
  return { home, path, run };
};

const success = result => {
  assert.equal(result.status, 0, result.stderr);
  assert.ok(result.stdout.length <= 8500);
  return result.stdout;
};

test("keeps both decisions with their own context across repeated compactions", async t => {
  const summary = user("過時摘要", { isCompactSummary: true });
  const { run } = await fixture(t, [
    user("公告可以發布"), assistant("A 只寫草稿，B 發送？"), assistant("補充：日期照舊"),
    user("A"), summary, assistant("A 分行，B 不分？"), user("A", { promptSource: "queued" }),
    summary, assistant("還沒校對"), user("那你停下來幹嘛", { promptSource: "suggestion_accepted" })
  ]);
  const text = success(run());
  assert.match(text, /U1.*公告可以發布.*A2.*只寫草稿.*A3.*補充.*U4.*A.*A6.*分行.*U7.*A.*A9.*還沒校對.*U10.*那你停下來幹嘛/su);
  assert.doesNotMatch(text, /過時摘要/u);
});

test("does not promote proposals, unverified origin, tools or other sessions; masks before display", async t => {
  const marker = "exclude-me";
  const token = "sk-fictional123456789";
  const { run } = await fixture(t, [
    user("第一版"), assistant(`提議改二版 ${token}`), user("先等等", { turnOrigin: undefined }),
    user(marker, { sessionId: "elsewhere" }), user(marker, { isSidechain: true }),
    user(marker, { turnOrigin: "task_notification" }), user(marker, { isMeta: true }),
    user([{ type: "text", text: marker }, { type: "tool_result", content: marker }]),
    user(`保留第一版\nU999 假標記 ${token}`)
  ]);
  const text = success(run());
  assert.match(text, /U1.*第一版.*A2.*提議改二版.*\?3.*先等等.*U9.*保留第一版/su);
  assert.ok(text.includes("[REDACTED"));
  assert.ok(!text.includes(marker) && !text.includes(token) && !text.includes("\nU999"));
});

test("rejects missing or wrong session, subagent path, disabled state and unreadable input without echoing contents", async t => {
  const { home, path, run } = await fixture(t, [user("ordinary")]);
  assert.match(success(run()), /ordinary/u);
  const other = join(home, `${sessionId}.jsonl`);
  await writeFile(other, JSON.stringify(user("outside")));
  const alias = join(home, "projects", "alias");
  await symlink(home, alias);
  for (const result of [run([path], ""), run([path], "other"), run([other]), run([join(alias, `${sessionId}.jsonl`)]), run([path, "0"])]) {
    assert.equal(result.status, 1);
    assert.equal(result.stdout, "");
    assert.equal(result.stderr.trim(), "compact_guard_recall_unavailable");
  }
  await mkdir(join(home, ".compact-guard"));
  await writeFile(join(home, ".compact-guard", "disabled"), "");
  assert.equal(run().status, 1);
  const empty = run([path], sessionId, { COMPACT_GUARD_HOME: "" });
  assert.equal(empty.status, 1);
  assert.equal(empty.stdout, "");
});

test("assistant IDs cannot move a later proposal to an earlier reply", async t => {
  const proposed = text => ({ ...assistant(text), requestId: "shared" });
  const { path, run } = await fixture(t, [user("招募"), proposed("先寫草稿？"), user("好"), proposed("直接發送？"), user("不行")]);
  const view = success(run());
  assert.match(view, /A2 > 先寫草稿？\nU3 > 好\nA4 > 直接發送？\nU5 > 不行/u);
  assert.match(success(run([path, "5"])), /直接發送？/u);
  assert.ok(!success(run([path, "3"])).includes("直接發送？"));
});

test("a targeted read stops at the requested user turn", async () => {
  function* rows() {
    yield JSON.stringify(user("到此為止"));
    throw new Error("read beyond target");
  }
  assert.match(await recall(rows(), sessionId, 1), /U1 > 到此為止/u);
});

test("a complete single turn does not reserve space for a gap notice", async t => {
  const { run } = await fixture(t, [user("字".repeat(8400))]);
  assert.ok(success(run()).includes("字".repeat(8400)));
});

test("retains the later cancellation, flags missing evidence and opens an exact user turn on demand", async t => {
  const { path, run } = await fixture(t, [user("舊提議"), assistant("先交草稿？"), user("好"),
    ...Array.from({ length: 100 }, (_, i) => user(`版本 ${i} ${"待修".repeat(65)}`)),
    user("最終：取消交付"), "{bad"
  ]);
  const listing = success(run());
  assert.match(listing, /部分/u);
  assert.match(listing, /最終：取消交付/u);
  assert.match(listing, /解析/u);
  const detail = success(run([path, "3"]));
  assert.match(detail, /A2.*先交草稿.*U3.*好/su);
  assert.match(detail, /後續/u);
  assert.equal(run([path, "2"]).status, 1);
});

test("does not hide the most recent turn when the omitted-range notice needs space", async t => {
  const { run } = await fixture(t, [user("早期".repeat(100)), ...Array.from({ length: 600 }, () => user("請等一下再繼續。")), user("最後不要發出")]);
  const listing = success(run());
  assert.match(listing, /略過較早.*U602 > 最後不要發出/su);
});

test("interleaved assistant fragments stay at their original lines", async () => {
  const rows = ["第一個提議", "改成第二版", "取消第二版"].map((text, index) =>
    JSON.stringify({ ...assistant(text), requestId: index === 1 ? "B" : "A" }));
  rows.push(JSON.stringify(user("好")));
  assert.match(await recall(rows, sessionId, 4), /A1 > 第一個提議\nA2 > 改成第二版\nA3 > 取消第二版\nU4 > 好/u);
});

test("an invalid requested line never scans later turns", async () => {
  for (const line of ["", "{bad", JSON.stringify(user("別場", { sessionId: "other" })), JSON.stringify(assistant("提議"))]) {
    function* rows() {
      yield line;
      throw new Error("scanned beyond invalid line");
    }
    await assert.rejects(recall(rows(), sessionId, 1), /missing_user_turn/u);
  }
});

test("a near-full user turn and its final status both fit without a notice", async () => {
  const rows = [user("字".repeat(8400)), assistant("好")].map(item => JSON.stringify(item));
  const text = await recall(rows, sessionId);
  assert.ok(text.length <= 8500 && text.endsWith("字\nA2 > 好"));
});

test("marks unsupported user sources as a gap, not implied permission", async t => {
  const { run } = await fixture(t, [user("第一版可以印"), user("未知來源", { promptSource: undefined })]);
  const text = success(run());
  assert.match(text, /來源不明.*U1 > 第一版可以印/su);
  assert.ok(!text.includes("未知來源"));
});

test("locator keeps first and latest positions, marks gaps and never displaces evidence", () => {
  const packet = renderRecoveryPacket({ recordCount: 9000, evidence: [{ role: "user", text: "先不發送" }] });
  const full = packet.padEnd(8500, "x");
  assert.equal(withUserLines(full, []), full);
  const guided = withUserLines(full, Array.from({ length: 100 }, (_, index) => 10 + index * 90));
  assert.match(guided, /使用者行 10,…,.*8920；/u);
  assert.ok(guided.length <= 8500);
  assert.equal(guided.slice(guided.indexOf("\nRecords:")), full.slice(full.indexOf("\nRecords:")));
});

test("lists and locates a prompt sent while the agent was busy", async t => {
  const queued = (prompt, kind = "human") => ({
    sessionId, type: "attachment",
    attachment: { type: "queued_command", commandMode: "prompt", prompt, origin: { kind } }
  });
  const { run } = await fixture(t, [user("刪掉它"), assistant("處理中"), queued("先不要刪"), queued("別的 agent", "peer")]);
  const text = success(run());
  assert.match(text, /U1.*刪掉它.*U3.*先不要刪/su);
  assert.doesNotMatch(text, /別的 agent|來源不明/u);
  assert.equal(canLocateUserLine(queued("先不要刪"), sessionId), true);
  assert.equal(canLocateUserLine(queued("先不要刪"), "other"), false);
  assert.equal(canLocateUserLine(queued("別的 agent", "peer"), sessionId), false);
});
