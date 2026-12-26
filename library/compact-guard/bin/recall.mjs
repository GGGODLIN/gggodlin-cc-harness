#!/usr/bin/env node

import { constants } from "node:fs";
import { open, realpath } from "node:fs/promises";
import { homedir } from "node:os";
import { basename, dirname, join } from "node:path";
import { recall } from "../src/recall.mjs";
import { isDisabled } from "../src/storage.mjs";

const main = async ([path, at, ...extra]) => {
  const id = process.env.CLAUDE_CODE_SESSION_ID;
  const config = process.env.CLAUDE_CONFIG_DIR ?? join(homedir(), ".claude");
  const focus = at === undefined ? undefined : Number(at);
  if (!id || !path || extra.length || (at !== undefined && (!Number.isSafeInteger(focus) || focus < 1))) {
    throw new Error("invalid_request");
  }
  const override = process.env.COMPACT_GUARD_HOME;
  if (await isDisabled(override ? { stateDir: override } : {})) throw new Error("disabled");
  const root = await realpath(join(config, "projects"));
  const file = await realpath(path);
  if (dirname(dirname(file)) !== root || basename(file) !== `${id}.jsonl`) throw new Error("wrong_session");
  const handle = await open(file, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    if (!(await handle.stat()).isFile()) throw new Error("not_file");
    return await recall(handle.readLines({ autoClose: false }), id, focus);
  } finally {
    await handle.close();
  }
};

try {
  process.stdout.write(await main(process.argv.slice(2)));
} catch {
  process.stderr.write("compact_guard_recall_unavailable\n");
  process.exitCode = 1;
}
