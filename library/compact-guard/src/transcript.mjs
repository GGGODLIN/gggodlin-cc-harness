import { createReadStream } from "node:fs";
import { createInterface } from "node:readline";
import { normalizeTimestamp } from "./text.mjs";

const hasText = (text) => typeof text === "string" && text.trim().length > 0;
const isObject = (value) => value !== null && typeof value === "object" && !Array.isArray(value);

export const SUBAGENT_TRANSCRIPT_ERROR_CODE = "subagent_transcript";

const subagentTranscriptError = () => Object.assign(
  new Error(SUBAGENT_TRANSCRIPT_ERROR_CODE),
  { code: SUBAGENT_TRANSCRIPT_ERROR_CODE }
);

const createClassification = (vendor) => ({
  vendor,
  codexSubagent: false,
  codexSessionMetaCount: 0,
  claudeConversationCount: 0,
  claudeMainConversationCount: 0,
  originator: null
});

const observeClassification = (classification, record) => {
  if (!isObject(record)) {
    return;
  }
  if (classification.vendor === "claude") {
    if (record.type === "user" || record.type === "assistant") {
      classification.claudeConversationCount += 1;
      if (record.isSidechain !== true) {
        classification.claudeMainConversationCount += 1;
      }
    }
    return;
  }
  if (record.type !== "session_meta" || !isObject(record.payload)) {
    return;
  }
  classification.codexSessionMetaCount += 1;
  classification.originator ??= typeof record.payload.originator === "string"
    ? record.payload.originator
    : null;
  const hasSubagentSource = isObject(record.payload.source) &&
    Object.hasOwn(record.payload.source, "subagent");
  const hasParentThread = typeof record.payload.parent_thread_id === "string" &&
    record.payload.parent_thread_id.trim().length > 0;
  classification.codexSubagent ||= hasSubagentSource || hasParentThread;
};

const finishClassification = (classification) => {
  const isSubagent = classification.vendor === "claude"
    ? classification.claudeConversationCount > 0 &&
      classification.claudeMainConversationCount === 0
    : classification.codexSubagent;
  const isRoot = classification.vendor === "claude"
    ? classification.claudeMainConversationCount > 0
    : classification.codexSessionMetaCount > 0 && !classification.codexSubagent;
  return {
    isSubagent,
    isRoot,
    originator: classification.originator
  };
};

const DEADLINE_CHECK_LINES = 256;

export const SCAN_DEADLINE_ERROR = "scan_deadline_exceeded";

// 選配掃描用：超過期限就丟錯，由呼叫端當成「這一段沒有」。
export const readLinesBefore = async function* (path, deadline = Infinity) {
  const input = createReadStream(path, { encoding: "utf8" });
  let count = 0;
  try {
    for await (const line of createInterface({ input, crlfDelay: Infinity })) {
      if (count % DEADLINE_CHECK_LINES === 0 && Date.now() > deadline) {
        throw new Error(SCAN_DEADLINE_ERROR);
      }
      count += 1;
      yield line;
    }
  } finally {
    input.destroy();
  }
};

const requireVendor = (vendor) => {
  if (vendor !== "claude" && vendor !== "codex") {
    throw new Error(`Unsupported transcript vendor: ${vendor}`);
  }
};

const textBlocks = (content, type) =>
  Array.isArray(content)
    ? content
        .filter((block) => block?.type === type && hasText(block.text))
        .map((block) => block.text)
    : [];

// 背景任務完成通知以 user role 寫進 transcript；不排除會被當成使用者發言放進恢復內容。
// 只認來源欄位、不看文字開頭，使用者自己打出標籤字樣時才不會被誤刪。
const claudeRecordIsExcluded = (record) =>
  record.isSidechain === true ||
  record.isMeta === true ||
  record.isCompactSummary === true ||
  (record.type === "user" &&
    (record.promptSource === "system" || record.turnOrigin === "task_notification")) ||
  record.sourceToolUseID != null ||
  record.sourceToolAssistantUUID != null ||
  record.toolUseResult != null;

const claudeSourceId = (record, recordIndex) =>
  record.message?.id ?? record.requestId ?? record.uuid ?? `claude:${recordIndex}`;

const claudeUserText = (content) => {
  if (hasText(content)) {
    return content;
  }
  if (!Array.isArray(content) || content.some((block) => block?.type === "tool_result")) {
    return null;
  }
  const texts = textBlocks(content, "text");
  return texts.length > 0 ? texts.join("\n\n") : null;
};

// Claude Code 把 agent 忙碌時收到的輸入存成 attachment，不是 type=user。系統通知與其他 agent 的訊息
// 也走同一種紀錄，只能靠 origin 分辨。
export const claudeQueuedCommand = (record) => {
  const attachment = record?.type === "attachment" ? record.attachment : null;
  return attachment?.type === "queued_command" ? attachment : null;
};

export const isHumanQueuedPrompt = (record) => {
  const queued = claudeQueuedCommand(record);
  return queued?.commandMode === "prompt" && queued.origin?.kind === "human" && queued.isMeta !== true;
};

export const collectClaudeRecord = (record, recordIndex, collected, assistantGroups) => {
  if (claudeRecordIsExcluded(record)) {
    return;
  }

  const queued = isHumanQueuedPrompt(record);
  const userText = claudeUserText(queued ? record.attachment.prompt : record.message?.content);
  if ((queued || (record.type === "user" && record.message?.role === "user")) && userText != null) {
    collected.push({
      id: record.uuid ?? record.message?.id ?? record.requestId ?? `claude:${recordIndex}`,
      role: "user",
      timestamp: normalizeTimestamp(record.timestamp),
      text: userText,
      sourceIndex: recordIndex
    });
    return;
  }

  if (record.type !== "assistant" || record.message?.role !== "assistant") {
    return;
  }

  const texts = textBlocks(record.message.content, "text");
  if (texts.length === 0) {
    return;
  }

  const id = claudeSourceId(record, recordIndex);
  const existing = assistantGroups.get(id);
  if (existing) {
    existing.texts.push(...texts);
    return;
  }

  const entry = {
    id,
    role: "assistant",
    timestamp: normalizeTimestamp(record.timestamp),
    texts: [...texts],
    sourceIndex: recordIndex
  };
  assistantGroups.set(id, entry);
  collected.push(entry);
};

// Codex 0.177 起，使用者的話從 user_message 改存 item_completed 的 UserMessage；舊檔仍是前者。
const codexUserText = (payload) => {
  if (payload?.type === "user_message") {
    return payload.message;
  }
  return payload?.type === "item_completed" && payload.item?.type === "UserMessage"
    ? textBlocks(payload.item.content, "text").join("\n\n")
    : null;
};

const collectCodexRecord = (record, recordIndex, collected) => {
  const payload = record.payload;
  const userText = record.type === "event_msg" ? codexUserText(payload) : null;
  if (hasText(userText)) {
    collected.push({
      id: payload.id ?? payload.item?.id ?? record.id ?? `codex:user:${recordIndex}`,
      role: "user",
      timestamp: normalizeTimestamp(record.timestamp) ?? normalizeTimestamp(payload.timestamp),
      text: userText,
      sourceIndex: recordIndex
    });
    return;
  }
  if (
    record.type !== "response_item" ||
    payload?.type !== "message" ||
    payload.role !== "assistant"
  ) {
    return;
  }

  const texts = textBlocks(payload.content, "output_text");
  if (texts.length === 0) {
    return;
  }

  collected.push({
    id: payload.id ?? record.id ?? `codex:${recordIndex}`,
    role: "assistant",
    timestamp: normalizeTimestamp(record.timestamp) ?? normalizeTimestamp(payload.timestamp),
    text: texts.join("\n\n"),
    sourceIndex: recordIndex
  });
};

const normalizeMessages = (collected) =>
  collected
    .sort((left, right) => left.sourceIndex - right.sourceIndex)
    .map((entry, index) => ({
      id: entry.id,
      role: entry.role,
      timestamp: entry.timestamp,
      text: entry.text ?? entry.texts.join("\n\n"),
      index
    }));

export const inspectTranscript = async ({ vendor, transcriptPath }) => {
  requireVendor(vendor);
  const input = createReadStream(transcriptPath);
  const lines = createInterface({ input, crlfDelay: Infinity });
  const classification = createClassification(vendor);
  try {
    for await (const line of lines) {
      try {
        observeClassification(classification, JSON.parse(line));
      } catch {
        continue;
      }
      // 一則主線對話就足以判定；大檔不必為此整份讀完。Codex 的子代理標記可能在後面，仍要讀完。
      if (classification.claudeMainConversationCount > 0) {
        break;
      }
    }
  } finally {
    input.destroy();
  }
  return finishClassification(classification);
};

export const extractMessages = async ({ vendor, transcriptPath }) => {
  requireVendor(vendor);

  const input = createReadStream(transcriptPath);
  let endsWithLineBreak = false;
  input.on("data", (chunk) => {
    endsWithLineBreak = chunk.at(-1) === 10;
  });

  const lines = createInterface({ input, crlfDelay: Infinity });
  const collected = [];
  const assistantGroups = new Map();
  const classification = createClassification(vendor);
  let recordCount = 0;
  let finalLineWasMalformed = false;

  for await (const line of lines) {
    const recordIndex = recordCount;
    recordCount += 1;
    finalLineWasMalformed = false;
    try {
      const record = JSON.parse(line);
      observeClassification(classification, record);
      if (!isObject(record)) {
        continue;
      }
      if (vendor === "claude") {
        collectClaudeRecord(record, recordIndex, collected, assistantGroups);
      } else {
        collectCodexRecord(record, recordIndex, collected);
      }
    } catch {
      finalLineWasMalformed = true;
    }
  }

  if (finalLineWasMalformed && !endsWithLineBreak) {
    recordCount -= 1;
  }

  if (finishClassification(classification).isSubagent) {
    throw subagentTranscriptError();
  }
  const messages = normalizeMessages(collected);
  if (messages.length === 0) {
    throw new Error("No valid conversation messages found");
  }

  return {
    messages,
    recordCount
  };
};
