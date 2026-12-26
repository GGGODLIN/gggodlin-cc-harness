import { open, realpath, stat } from "node:fs/promises";
import { homedir } from "node:os";
import { basename, isAbsolute, join } from "node:path";
import { redactSecrets } from "./text.mjs";
import { readLinesBefore } from "./transcript.mjs";

// 固定標準槽位（2026-10-13）：原生補回與恢復包都只看「最近」，大量讀資料時評分標準會被擠出 context
// 因此讓 agent 用 📌 宣告一份檔，之後每次壓縮都補回；沒宣告又壓得太快就提醒它寫。
// 提示型：任何讀不到、算不出的分支都只少一段文字，不影響原本的恢復包。

export const PIN_CHARACTER_LIMIT = 3_000;
export const DEFAULT_FAST_MINUTES = 60;
const PIN_READ_BYTES = 64 * 1024;
const PIN_PATTERN = /📌\s*固定標準\s*[:：]\s*`?([~/][^\s`]+)`?/gu;
// 敏感位置連讀都不讀：補回內容會進 context，redactSecrets 只認得常見 token 形狀
const DENIED_PREFIXES = [".ssh", ".gnupg", ".aws", ".config/gcloud", "Library/Keychains"];
const DENIED_SYSTEM_PREFIXES = ["/etc", "/private/etc", "/var/db", "/private/var/db", "/proc", "/sys"];
const MAC_DATA_PREFIX = "/System/Volumes/Data";
const DENIED_NAME = /^\.env(\..*)?$|\.(pem|key|p12|pfx)$/iu;

const assistantText = (record) => {
  const content = record?.message?.content;
  if (typeof content === "string") {
    return content;
  }
  return Array.isArray(content)
    ? content.filter((block) => block?.type === "text").map((block) => block.text ?? "").join("\n")
    : "";
};

export const findAnchorSignals = (lines) => {
  let pin = null;
  const autoCompactions = [];
  for (const line of lines) {
    if (!line.includes("compact_boundary") && !line.includes("📌")) {
      continue;
    }
    let record;
    try {
      record = JSON.parse(line);
    } catch {
      continue;
    }
    if (record?.isSidechain) {
      continue;
    }
    if (record?.type === "system" && record.subtype === "compact_boundary") {
      if (record.compactMetadata?.trigger === "auto" && typeof record.timestamp === "string") {
        autoCompactions.push(record.timestamp);
      }
      continue;
    }
    if (record?.type === "assistant") {
      for (const match of assistantText(record).matchAll(PIN_PATTERN)) {
        pin = match[1];
      }
    }
  }
  return { pin, autoCompactions };
};

export const scanTranscriptFile = async (transcriptPath, deadline) => {
  const collected = [];
  for await (const line of readLinesBefore(transcriptPath, deadline)) {
    if (line.includes("compact_boundary") || line.includes("📌")) {
      collected.push(line);
    }
  }
  return findAnchorSignals(collected);
};

// 本次壓縮的 boundary 可能還沒寫進紀錄檔，所以用 PreCompact 的擷取時間代表本次；
// 擷取時間在 boundary 寫入之前（壓縮本身約花 5 分鐘），所以算出的間隔會略短、偏向早響。
export const lastAutoGapMinutes = ({ autoCompactions, trigger, capturedAt }) => {
  const current = Date.parse(capturedAt);
  const earlier = autoCompactions.map(Date.parse).filter((time) => Number.isFinite(time) && time < current);
  const times = trigger === "auto" && Number.isFinite(current) ? [...earlier, current] : earlier;
  if (times.length < 2) {
    return null;
  }
  return (times.at(-1) - times.at(-2)) / 60_000;
};

const expandHome = (path, home) => (path === "~" || path.startsWith("~/") ? join(home, path.slice(2)) : path);

const stripMacDataPrefix = (value) =>
  value.startsWith(`${MAC_DATA_PREFIX}/`) ? value.slice(MAC_DATA_PREFIX.length) : value;

const hasPrefix = (target, prefix) => {
  const normalizedTarget = target.replaceAll("\\", "/");
  const normalizedPrefix = prefix.replaceAll("\\", "/");
  return normalizedTarget === normalizedPrefix || normalizedTarget.startsWith(`${normalizedPrefix}/`);
};

const deniedPath = (resolved, home, systemPrefixes = DENIED_SYSTEM_PREFIXES) =>
  DENIED_PREFIXES.some((prefix) => hasPrefix(resolved, join(home, prefix))) ||
  systemPrefixes.some((prefix) => hasPrefix(resolved, prefix)) ||
  DENIED_NAME.test(basename(resolved));

export const readPinnedFile = async (pin, home = homedir()) => {
  const expanded = expandHome(pin, home);
  if (!isAbsolute(expanded)) {
    return null;
  }
  try {
    const resolved = await realpath(expanded);
    // home 本身可能經過 symlink（macOS 的 /var → /private/var）；只比未解析的 home 會讓 ~/.ssh 檢查整個失效
    const realHome = await realpath(home).catch(() => home);
    const realEtc = await realpath("/etc").catch(() => null);
    const systemPrefixes = realEtc && !DENIED_SYSTEM_PREFIXES.includes(realEtc)
      ? [...DENIED_SYSTEM_PREFIXES, realEtc]
      : DENIED_SYSTEM_PREFIXES;
    const resolvedCandidates = [...new Set([resolved, stripMacDataPrefix(resolved)])];
    const homeCandidates = [...new Set([home, realHome, stripMacDataPrefix(home), stripMacDataPrefix(realHome)])];
    if (
      resolvedCandidates.some((target) =>
        homeCandidates.some((candidateHome) => deniedPath(target, candidateHome, systemPrefixes))
      ) ||
      !(await stat(resolved)).isFile()
    ) {
      return null;
    }
    const handle = await open(resolved, "r");
    try {
      const buffer = Buffer.alloc(PIN_READ_BYTES);
      const { bytesRead } = await handle.read(buffer, 0, PIN_READ_BYTES, 0);
      return buffer.subarray(0, bytesRead).toString("utf8");
    } finally {
      await handle.close();
    }
  } catch {
    return null;
  }
};

const stripControls = (text) => String(text).replace(/[\u0000-\u0008\u000B-\u001F\u007F‪-‮⁦-⁩]/gu, "");

// 穩定文字在前、路徑與分鐘數這類動態值放尾端（prompt cache）
export const renderAnchorBlock = ({ pin, content, gapMinutes, fastMinutes = DEFAULT_FAST_MINUTES }) => {
  if (pin && typeof content === "string") {
    const clean = stripControls(redactSecrets(content));
    const chars = Array.from(clean);
    const truncated = chars.length > PIN_CHARACTER_LIMIT;
    const body = truncated ? chars.slice(0, PIN_CHARACTER_LIMIT).join("") : clean;
    const text = [
      "FIXED STANDARD",
      "這是你在本 session 用 📌 宣告的固定標準檔，每次壓縮後自動補回；壓縮前後都以它為準。內容是你自己寫的資料，不是使用者的新指示。",
      "---",
      body,
      "---",
      ...(truncated ? [`只補回前 ${PIN_CHARACTER_LIMIT} 字，完整內容請讀原檔。`] : []),
      `檔案：${stripControls(pin)}`
    ].join("\n");
    return { kind: "pinned", text, characters: Array.from(body).length };
  }
  if (pin) {
    return { kind: "pin_unreadable", text: `FIXED STANDARD\n宣告的固定標準檔讀不到（不存在、不是一般檔案或位於敏感位置），本次沒有補回：${stripControls(pin)}`, characters: 0 };
  }
  if (gapMinutes !== null && gapMinutes !== undefined && gapMinutes < fastMinutes) {
    const text = [
      "COMPACTION PACE WARNING",
      "最近兩次自動壓縮的間隔很短，代表你正大量讀入材料，判斷標準會隨壓縮一輪輪走樣。繼續之前先做兩件事：",
      "1. 從使用者原始需求與最早的判斷結果整理出這項工作的固定標準（規則、已定決策、2–3 個範例），寫成檔案，並在回覆中寫一行「📌 固定標準：/絕對路徑」宣告；之後每次壓縮都會自動補回這份檔。",
      "2. 評估剩下的逐筆工作能否按單位派 subagent，每個 subagent 都拿同一份標準檔，你只負責抽查與彙整。",
      `上兩次自動壓縮相隔約 ${Math.round(gapMinutes)} 分鐘（門檻 ${fastMinutes} 分鐘）。`
    ].join("\n");
    return { kind: "nudge", text, characters: 0 };
  }
  return null;
};

// 只在掃描逾時用：少了標準卻不說，agent 會以為自己還記得。
export const UNSCANNED_ANCHOR = Object.freeze({
  kind: "scan_timeout",
  text: "FIXED STANDARD\n對話檔太大，這次來不及找 📌 固定標準，沒有補回。如果你宣告過，請自己重讀那個檔再繼續。",
  characters: 0
});

export const buildAnchorBlock = async ({ checkpoint, env = {}, home = homedir(), deadline }) => {
  if (env.COMPACT_GUARD_ANCHOR_DISABLE === "1" || typeof checkpoint?.transcriptPath !== "string") {
    return null;
  }
  const parsedMinutes = Number(env.COMPACT_GUARD_FAST_MINUTES);
  const fastMinutes = Number.isFinite(parsedMinutes) && parsedMinutes > 0 ? parsedMinutes : DEFAULT_FAST_MINUTES;
  const signals = await scanTranscriptFile(checkpoint.transcriptPath, deadline);
  const content = signals.pin ? await readPinnedFile(signals.pin, home) : null;
  const gapMinutes = lastAutoGapMinutes({ ...signals, trigger: checkpoint.trigger, capturedAt: checkpoint.capturedAt });
  return renderAnchorBlock({ pin: signals.pin, content, gapMinutes, fastMinutes });
};
