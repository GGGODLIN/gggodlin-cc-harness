import { posix } from "node:path";
import { redactSecrets } from "./text.mjs";
import { canLocateUserLine } from "./recall.mjs";
import { claudeQueuedCommand, readLinesBefore } from "./transcript.mjs";

export const MAX_MICRO_ANCHOR_CHARACTERS = 480;
const RECENT_EDIT_WINDOW = 100;
const TARGETED_ERROR_WINDOW = 35;
const UNTARGETED_ERROR_WINDOW = 15;
const MAX_UNREAD_OPEN_TASKS = 3;
const MAX_INSPECTED_OPEN_TASKS = 1;

const ASYNC_AGENT_RE = /Async agent launched successfully\.[\s\S]{0,240}?\bagentId:\s*([a-f0-9]{8,24})\b/u;
const BG_BASH_RE = /(?:Command running in background with ID:|moved to the background \(ID:)\s*([a-z0-9_-]{6,24})\)?\.\s*Output is being written to:\s*(\S+)/iu;
const TASK_NOTIF_ID_RE = /<task-id>([^<\s]+)<\/task-id>/giu;
const TASK_NOTIF_STATUS_RE = /<status>([^<\s]+)<\/status>/iu;
const NOT_RUNNING_RE = /\bis not running\b/iu;
const RUNNING_RETRIEVAL_RE = /<retrieval_status>timeout<\/retrieval_status>[\s\S]{0,120}?<task_id>([^<\s]+)<\/task_id>[\s\S]{0,120}?<status>running<\/status>/iu;

const safeSlice = (text, limit) => {
  if (text.length <= limit) {
    return text;
  }
  return text.slice(0, limit).replace(/[\uD800-\uDBFF]$/u, "").trimEnd();
};

const singleLine = (text, limit) =>
  safeSlice(
    redactSecrets(String(text ?? ""))
      .replace(/[\u0000-\u001f\u007f]+/gu, " ")
      .replace(/\s+/gu, " ")
      .trim(),
    limit
  );

const toolResultText = (content) => {
  if (typeof content === "string") {
    return content;
  }
  if (!Array.isArray(content)) {
    return "";
  }
  return content
    .filter((block) => block?.type === "text" && typeof block.text === "string")
    .map((block) => block.text)
    .join("\n");
};

const isClosedStatus = (status) => {
  const normalized = String(status ?? "").trim().toLowerCase();
  return normalized === "completed" || normalized === "failed" || normalized === "killed" || normalized === "stopped";
};

// A task the agent stops itself gets no task-notification; the TaskStop result is the only record.
const stoppedTaskId = (pairedUse, block, text) => {
  if (pairedUse?.name !== "TaskStop" || typeof pairedUse.input?.task_id !== "string") {
    return null;
  }
  return block.is_error !== true || NOT_RUNNING_RE.test(text) ? pairedUse.input.task_id.trim() : null;
};

// Claude Code records a real launch in toolUseResult. Tool output that merely quotes an old launch
// message (reading a transcript, a log, this source) has no such field, so text counts only without it.
const launchedAgentId = (record, text) => {
  const result = record.toolUseResult;
  if (result !== null && typeof result === "object") {
    return result.status === "async_launched" && typeof result.agentId === "string" ? result.agentId : null;
  }
  return result === undefined ? text.match(ASYNC_AGENT_RE)?.[1] ?? null : null;
};

const launchedBash = (record, text) => {
  const result = record.toolUseResult;
  if (result !== null && typeof result === "object") {
    return typeof result.backgroundTaskId === "string"
      ? { id: result.backgroundTaskId, outputPath: result.backgroundOutputPath ?? "" }
      : null;
  }
  const match = result === undefined ? text.match(BG_BASH_RE) : null;
  return match ? { id: match[1], outputPath: match[2] } : null;
};

const MAX_PATH_CHARACTERS = 280;
const MAX_VERIFY_COMMAND_CHARACTERS = 200;
const MAX_VERIFY_COMMANDS = 3;
const STRUCTURED_READ_RE = /^(?:Read|Read range):[ ]+(?:path=)?(\/[^\s`(),]+)(?: \(offset[=: ]+([0-9]+)[, ]+limit[=: ]+([0-9]+)\)| offset=([0-9]+) limit=([0-9]+))?$/iu;
const STRUCTURED_VERIFY_RE = /^(?:Verification(?: command)?|Test command):[ ]+(.+)$/iu;
const STRUCTURED_BRANCH_RE = /^(?:Active (?:git )?branch|Git branch|Branch|On branch)[: ]+([A-Za-z0-9_./-]+)$/u;
const VALID_BRANCH_RE = /^[A-Za-z0-9_./-]+$/u;
const STATUS_BRANCH_RE = /^(?:On branch |## (?:(?:No commits yet|Initial commit) on )?)([A-Za-z0-9_./-]+?)(?:\.\.\.| \[|$)/u;
const SWITCHED_BRANCH_RE = /^(?:Switched to(?: a new)? branch|Already on) '([A-Za-z0-9_./-]+)'$/u;
const STAR_BRANCH_RE = /^\*\s+([A-Za-z0-9_./-]+)(?:\s|$)/u;
const DETACHED_HEAD_RE = /^(?:HEAD$|HEAD (?:detached\b|is now at\b)|Not currently on any branch\.|## HEAD(?: \(no branch\)|$)|\* \((?:HEAD detached\b|no branch\b))/u;

const isValidBranchName = (name) =>
  typeof name === "string" &&
  name.length > 0 &&
  name.length <= 120 &&
  name !== "HEAD" &&
  !name.startsWith("-") &&
  !name.includes("..") &&
  VALID_BRANCH_RE.test(name);

const CLEAN_CMD_TOKEN_RE = /(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s'"|;&<>]+)/gu;
const SHELL_SEPARATOR_RE = /"[^"\r\n]*"|'[^'\r\n]*'|2>&1|(&&|\|\||[;|\n])/gu;
const VERIFY_SCRIPT_KEYWORDS = "tests?|specs?|verify|checks?|lint|audit|smoke|validate";
const VERIFY_SCRIPT_NAME_RE = new RegExp(
  `^(?:(?:[^/]*[._-])?(?:${VERIFY_SCRIPT_KEYWORDS})(?:[._-][^/]*)?\\.sh|` +
    `(?!.*\\.sh$)(?:${VERIFY_SCRIPT_KEYWORDS}|typecheck|type-check|types|build|fmt|format|tsc|vitest|jest|e2e|unit)(?:[:_-].*)?)$`,
  "iu"
);
const MUTATING_SCRIPT_RE = /(?:^|[:._-])(?:deploy|release|publish|install|migrate|nuke|rm)(?:[:._-]|$)/iu;
const MUTATING_OPTION_RE = /^(?:--(?:fix|write|in-place|output|updateSnapshot|update-snapshots|update)(?:=|$)|-i$)/u;

const isVerificationScript = (name) => VERIFY_SCRIPT_NAME_RE.test(name) && !MUTATING_SCRIPT_RE.test(name);

const isVerificationShellScript = (file) => {
  const name = posix.basename(file);
  return /\.sh$/iu.test(name) && isVerificationScript(name);
};
const DIRECT_VERIFIER_RE = /^(?:pytest|vitest|jest|mocha|ava|tap|tsc|eslint|biome|prettier|ruff|mypy|flake8|pyright|pylint|shellcheck|hadolint|yamllint|markdownlint|rspec|phpunit|ctest|tox|nox)$/iu;

const parseCleanCommandTokens = (command) => {
  if (typeof command !== "string" || /[\r\n]/u.test(command)) {
    return null;
  }
  const trimmed = command.trim();
  if (/[|;&<>`$\\#()]/u.test(trimmed)) {
    return null;
  }
  const tokens = trimmed.match(CLEAN_CMD_TOKEN_RE) ?? [];
  const clean = tokens.join(" ");
  if (!clean || clean !== trimmed.replace(/\s+/gu, " ")) {
    return null;
  }
  return tokens.map((token) => token.replace(/^(?:"([^"]*)"|'([^']*)')$/u, "$1$2"));
};

const parseShellSegments = (command) => {
  const text = command.trim();
  const segments = [];
  let start = 0;
  for (const match of text.matchAll(SHELL_SEPARATOR_RE)) {
    if (match[1]) {
      segments.push(text.slice(start, match.index));
      start = match.index + match[0].length;
    }
  }
  segments.push(text.slice(start));
  return segments.map((segment) => parseCleanCommandTokens(segment.replace(/\s+2>&1\s*$/u, "")));
};

const gitArguments = ([command, ...args]) => {
  if (posix.basename(command ?? "") !== "git") {
    return [];
  }
  let index = 0;
  while (index < args.length) {
    const option = args[index];
    if (option === "-C" || option === "-c" || option === "--git-dir" || option === "--work-tree") {
      index += 2;
    } else if (option === "--no-pager" || option === "--no-optional-locks" || /^(?:--git-dir|--work-tree)=/u.test(option)) {
      index += 1;
    } else {
      break;
    }
  }
  return args.slice(index);
};

const isShellScaffolding = ([command, ...args]) =>
  (command === "cd" && args.length === 1 && !args[0].startsWith("-")) ||
  (/^(?:head|tail)$/u.test(command) && /^(?:(?:-n )?[0-9]+|-[0-9]+)?$/u.test(args.join(" ")));

const extractBranchFromToolResult = (text, command) => {
  const segments = parseShellSegments(command);
  const git = segments.filter((segment) => segment && gitArguments(segment).length > 0);
  if (git.length !== 1 || segments.some((segment) => !segment || (segment !== git[0] && !isShellScaffolding(segment)))) {
    return undefined;
  }
  const [operation, ...args] = gitArguments(git[0]);
  const output = text.trim();
  const query = (operation === "branch" && args.join(" ") === "--show-current") ||
    (operation === "rev-parse" && args.join(" ") === "--abbrev-ref HEAD") ||
    (operation === "symbolic-ref" && args.join(" ") === "--short HEAD");
  if (query) {
    if (output === "HEAD" || (operation === "branch" && output === "")) {
      return null;
    }
    return isValidBranchName(output) ? output : undefined;
  }
  const pattern = {
    status: STATUS_BRANCH_RE,
    branch: STAR_BRANCH_RE,
    switch: SWITCHED_BRANCH_RE,
    checkout: SWITCHED_BRANCH_RE
  }[operation];
  if (!(pattern instanceof RegExp)) {
    return undefined;
  }
  for (const line of output.split(/\r?\n/u)) {
    if (DETACHED_HEAD_RE.test(line)) {
      return null;
    }
    const branch = line.match(pattern)?.[1];
    if (isValidBranchName(branch)) {
      return branch;
    }
  }
  return undefined;
};

const isVerificationCommand = (args) => {
  const [cmd, a1 = "", a2 = ""] = args;
  const base = posix.basename(cmd).toLowerCase();
  if (args.slice(1).some((arg) => MUTATING_OPTION_RE.test(arg))) {
    return false;
  }
  if (base === "biome") {
    return /^(?:check|ci|format|lint)$/u.test(a1);
  }
  if (DIRECT_VERIFIER_RE.test(base)) {
    return true;
  }
  if (base === "npm" || base === "pnpm" || base === "yarn" || base === "bun") {
    if (a1 === "test" || a1 === "t" || a1 === "check" || a1 === "lint" || a1 === "typecheck" || a1 === "build") {
      return true;
    }
    return a1 === "run" && isVerificationScript(a2);
  }
  if (base === "npx" || base === "bunx") {
    return DIRECT_VERIFIER_RE.test(posix.basename(a1)) && isVerificationCommand(args.slice(1));
  }
  if (base === "node") {
    return a1 === "--test" || a1 === "--check";
  }
  if (base === "deno") {
    return /^(?:test|check|lint)$/u.test(a1) || (a1 === "fmt" && args.includes("--check"));
  }
  if (base === "python" || base === "python3") {
    return a1 === "-m" && /^(?:pytest|unittest|py_compile|compileall|mypy|ruff|flake8)$/u.test(a2);
  }
  if (base === "cargo") {
    return /^(?:test|check|clippy|build)$/u.test(a1) || (a1 === "fmt" && args.includes("--check"));
  }
  if (base === "go") {
    return /^(?:test|vet|build)$/u.test(a1);
  }
  if (base === "make") {
    return args.length > 1 && args.slice(1).every(isVerificationScript);
  }
  if (base === "git") {
    const [operation, ...options] = gitArguments(args);
    const delimiter = options.indexOf("--");
    return operation === "diff" && options.slice(0, delimiter === -1 ? options.length : delimiter).includes("--check");
  }
  if (base === "bash" || base === "sh") {
    const script = a1 === "-n" ? a2 : a1;
    return !script.startsWith("-") && isVerificationShellScript(script);
  }
  return isVerificationShellScript(base);
};

const extractVerificationCommand = (command) => {
  const text = command.trim();
  if (text.length > MAX_VERIFY_COMMAND_CHARACTERS || /[\u0000-\u001f\u007f]/u.test(text) || redactSecrets(text) !== text) {
    return null;
  }
  let hasVerifier = false;
  for (const args of parseShellSegments(text)) {
    if (!args) {
      return null;
    }
    if (isVerificationCommand(args)) {
      hasVerifier = true;
    } else if (!isShellScaffolding(args)) {
      // Unknown siblings may mutate state, so the whole expression is ineligible.
      return null;
    }
  }
  return hasVerifier ? text : null;
};

const alreadyInPacket = (packetLower, token) => {
  if (!token) {
    return true;
  }
  const needle = token.toLowerCase();
  return needle.length > 0 && packetLower.includes(needle);
};

const readRangeKey = (path, offset, limit) => `${path}|${offset}|${limit}`;

const extractPacketAnchors = (excerptLines) => {
  const paths = new Set();
  const ranges = new Set();
  const commands = new Set();
  const branches = new Set();
  for (const line of excerptLines) {
    const read = line.match(STRUCTURED_READ_RE);
    if (read) {
      const [, path] = read;
      const offset = read[2] ?? read[4];
      const limit = read[3] ?? read[5];
      paths.add(path);
      if (offset !== undefined && limit !== undefined) {
        ranges.add(readRangeKey(path, Number(offset), Number(limit)));
      }
    }
    const verification = line.match(STRUCTURED_VERIFY_RE);
    if (verification) {
      const command = extractVerificationCommand(verification[1]);
      if (command) {
        commands.add(command);
      }
    }
    const branch = line.match(STRUCTURED_BRANCH_RE);
    if (branch) {
      branches.add(branch[1]);
    }
  }
  return { paths, ranges, commands, branches };
};

const extractReadRange = (input) => {
  const offset = input?.offset;
  const limit = input?.limit;
  if (Number.isSafeInteger(offset) && offset >= 0 && Number.isSafeInteger(limit) && limit > 0) {
    return { offset, limit };
  }
  return null;
};

const isCleanAbsolutePath = (value) =>
  typeof value === "string" &&
  value.startsWith("/") &&
  !/[\s`(),]/u.test(value);

const SESSION_SCRATCH_DIR_RE = /\/projects\/-[A-Za-z][^/]*-[^/]+\//u;
const TMP_PREFIX_RE = /^\/(?:private\/)?tmp\//u;
const SCRATCH_EXT_RE = /\.(?:txt|log|tmp|out|output|err)$/iu;
const WORKSPACE_EXT_RE = /\.(?:[jt]sx?|[cm]js|py|rs|go|java|kt|swift|rb|php|c|cc|cpp|h|hpp|cs|sh|bash|zsh|md|mdx|json|ya?ml|toml|ini|sql|css|scss|html|xml|graphql|proto)$/iu;

const isEphemeralReadPath = (filePath) => {
  if (SESSION_SCRATCH_DIR_RE.test(filePath)) {
    return true;
  }
  if (TMP_PREFIX_RE.test(filePath)) {
    return SCRATCH_EXT_RE.test(filePath) || !WORKSPACE_EXT_RE.test(filePath);
  }
  return false;
};

const isInformativeErrorLine = (line) => {
  if (line.length < 6 || /^exit code\s+\d+$/iu.test(line)) {
    return false;
  }
  const letters = line.toLowerCase().match(/[\p{L}\p{N}]/gu);
  if (!letters || letters.length < 4) {
    return false;
  }
  return new Set(letters).size >= 2;
};

const extractErrorHeadline = (text) => {
  const candidates = String(text ?? "")
    .split(/\r?\n/u)
    .map((line) => line.trim())
    .filter((line) => line.length >= 6 && !/^exit code\s+\d+$/iu.test(line))
    .slice(0, 3);
  return candidates.find(isInformativeErrorLine) ?? null;
};

const errorTargetKey = (pairedUse) => {
  if (pairedUse?.name === "Bash" && typeof pairedUse.input?.command === "string") {
    const command = pairedUse.input.command.trim();
    if (command.length > 0) {
      const cwd = [pairedUse.input.workdir, pairedUse.input.cwd, pairedUse.cwd]
        .find((value) => typeof value === "string" && value.length > 0);
      const directory = cwd === undefined ? null : posix.normalize(cwd).replace(/(?<=.)\/$/u, "");
      return JSON.stringify(["Bash", directory, command]);
    }
  }
  if (
    (pairedUse?.name === "Read" || pairedUse?.name === "Edit" || pairedUse?.name === "Write") &&
    typeof pairedUse.input?.file_path === "string"
  ) {
    const filePath = pairedUse.input.file_path.trim();
    if (filePath.length > 0) {
      return `${pairedUse.name}:${filePath}`;
    }
  }
  return null;
};

export const extractMicroAnchorFromRecords = (records, recoveryPacket = "") => {
  const total = records.length;
  if (total === 0) {
    return null;
  }

  const openTasks = new Map();
  const toolUses = new Map();
  const editedPaths = new Set();
  const bgOutputPaths = new Set();
  const inspectedPaths = new Set();
  const readCandidates = new Map();
  const verifyCommands = new Set();
  const unresolvedErrors = new Map();
  let activeBranch = null;
  let lastEditPath = null;
  let lastEditIndex = -1;

  for (let i = 0; i < total; i++) {
    const record = records[i];
    if (!record || typeof record !== "object" || Array.isArray(record)) {
      continue;
    }
    if (record.isSidechain === true || record.isMeta === true || record.isCompactSummary === true) {
      continue;
    }
    const content = record.message?.content;

    if (record.type === "assistant" && Array.isArray(content)) {
      for (const block of content) {
        if (block?.type !== "tool_use" || typeof block.name !== "string") {
          continue;
        }
        if (typeof block.id === "string" && block.id.length > 0) {
          toolUses.set(block.id, { name: block.name, input: block.input, cwd: record.cwd });
        }
        if ((block.name === "Edit" || block.name === "Write") && typeof block.input?.file_path === "string") {
          const cleaned = singleLine(block.input.file_path, 140);
          const fullPath = singleLine(block.input.file_path, MAX_PATH_CHARACTERS);
          if (fullPath.length > 0) {
            editedPaths.add(fullPath);
          }
          if (cleaned.length > 0) {
            lastEditPath = cleaned;
            lastEditIndex = i;
          }
        }
        if (block.name === "Bash" && typeof block.input?.command === "string") {
          const command = extractVerificationCommand(block.input.command);
          if (command) {
            verifyCommands.delete(command);
            verifyCommands.add(command);
          }
        }
        if (block.name === "Read" && typeof block.input?.file_path === "string") {
          const fullPath = singleLine(block.input.file_path, MAX_PATH_CHARACTERS);
          if (isCleanAbsolutePath(fullPath)) {
            const noId = typeof block.id !== "string" || block.id.length === 0;
            const existing = readCandidates.get(fullPath);
            const range = noId ? extractReadRange(block.input) : existing?.range ?? null;
            readCandidates.delete(fullPath);
            readCandidates.set(fullPath, {
              path: fullPath,
              hasSuccess: noId || existing?.hasSuccess === true,
              range
            });
          }
        }
      }
      continue;
    }

    const queued = claudeQueuedCommand(record);
    if (!queued && (record.type !== "user" || record.message?.role !== "user")) {
      continue;
    }

    // Track task-notification completion/failure to close open background tasks. One that arrives
    // while the agent is busy is stored as a queued attachment instead of a user record.
    const queuedNotice = queued?.commandMode === "task-notification" ? queued.prompt : "";
    const rawUserText = queued
      ? (typeof queuedNotice === "string" ? queuedNotice : "")
      : typeof content === "string"
      ? content
      : Array.isArray(content) && !content.some((b) => b?.type === "tool_result")
        ? toolResultText(content)
        : "";
    if (rawUserText.includes("<task-notification>")) {
      const statusMatch = rawUserText.match(TASK_NOTIF_STATUS_RE);
      if (isClosedStatus(statusMatch?.[1])) {
        // Reopening a session reports every task it lost in one notice with several ids.
        for (const [, id] of rawUserText.matchAll(TASK_NOTIF_ID_RE)) {
          openTasks.delete(id);
        }
      }
      continue;
    }

    if (!Array.isArray(content)) {
      continue;
    }

    for (const block of content) {
      if (block?.type !== "tool_result") {
        continue;
      }
      const pairedUse = toolUses.get(block.tool_use_id);
      toolUses.delete(block.tool_use_id);
      if (pairedUse?.name === "Read" && typeof pairedUse.input?.file_path === "string") {
        const fullPath = singleLine(pairedUse.input.file_path, MAX_PATH_CHARACTERS);
        const entry = readCandidates.get(fullPath);
        if (block.is_error !== true) {
          if (fullPath.length > 0) {
            inspectedPaths.add(fullPath);
          }
          if (entry) {
            entry.hasSuccess = true;
            const { offset, limit } = pairedUse.input;
            const range = extractReadRange(pairedUse.input);
            if (range || (offset === undefined && limit === undefined)) {
              entry.range = range;
            }
          }
        }
      }
      const text = toolResultText(block.content);
      const launch = launchedBash(record, text);
      const bashLaunch = pairedUse?.name === "Bash" &&
        (pairedUse.input?.run_in_background === true || launch !== null);
      if (block.is_error !== true && !bashLaunch && pairedUse?.name === "Bash" && typeof pairedUse.input?.command === "string") {
        const detectedBranch = extractBranchFromToolResult(text, pairedUse.input.command);
        if (detectedBranch !== undefined) {
          activeBranch = detectedBranch;
        }
      }
      const target = errorTargetKey(pairedUse);
      if (block.is_error === true) {
        const window = target === null ? UNTARGETED_ERROR_WINDOW : TARGETED_ERROR_WINDOW;
        if (total - 1 - i <= window) {
          const errLine = extractErrorHeadline(text);
          if (errLine) {
            const key = target ?? Symbol();
            unresolvedErrors.delete(key);
            unresolvedErrors.set(key, {
              message: singleLine(errLine, 90),
              toolName: pairedUse?.name ?? ""
            });
          }
        }
      } else if (target !== null && !bashLaunch) {
        unresolvedErrors.delete(target);
      }

      const stoppedId = stoppedTaskId(pairedUse, block, text);
      if (stoppedId) {
        openTasks.delete(stoppedId);
      }

      const agentId = launchedAgentId(record, text);
      if (agentId) {
        openTasks.delete(agentId);
        openTasks.set(agentId, { id: agentId, outputPath: null, display: `agent:${agentId}` });
      }
      if (launch) {
        const { id } = launch;
        const outPath = singleLine(launch.outputPath.replace(/[.,;:)\]]+$/u, ""), MAX_PATH_CHARACTERS);
        if (outPath.length > 0) {
          bgOutputPaths.add(outPath);
        }
        openTasks.delete(id);
        openTasks.set(id, { id, outputPath: outPath, display: outPath ? `task:${id} (${outPath})` : `task:${id}` });
      }
      const runMatch = text.match(RUNNING_RETRIEVAL_RE);
      if (runMatch?.[1]) {
        const id = runMatch[1].trim();
        const existing = openTasks.get(id);
        openTasks.delete(id);
        openTasks.set(id, existing ?? { id, outputPath: null, display: `agent:${id}` });
      }
    }
  }

  const excerptLines = String(recoveryPacket ?? "").split(/\r?\n/u)
    .filter((line) => line.startsWith("> "))
    .map((line) => line.slice(2).trim());
  const packetLower = excerptLines.join("\n").toLowerCase();
  const packetAnchors = extractPacketAnchors(excerptLines);
  const lines = [];

  const missingOpenTasks = [...openTasks.values()]
    .reverse()
    .filter((entry) => !alreadyInPacket(packetLower, entry.id));
  const unreadOpenTasks = missingOpenTasks
    .filter((entry) => !entry.outputPath || !inspectedPaths.has(entry.outputPath))
    .slice(0, MAX_UNREAD_OPEN_TASKS);
  const inspectedOpenTasks = missingOpenTasks
    .filter((entry) => inspectedPaths.has(entry.outputPath))
    .slice(0, MAX_INSPECTED_OPEN_TASKS);

  if (
    lastEditPath &&
    total - 1 - lastEditIndex <= RECENT_EDIT_WINDOW &&
    !alreadyInPacket(packetLower, lastEditPath)
  ) {
    lines.push({ text: `Last edit: ${lastEditPath}` });
  }

  if (activeBranch && !packetAnchors.branches.has(activeBranch)) {
    lines.push({ text: `Git branch: ${activeBranch}` });
  }

  const recentErrors = [...unresolvedErrors.values()]
    .reverse()
    .filter((entry) => !alreadyInPacket(packetLower, entry.message.slice(0, 32)));
  const activeError = recentErrors.find((entry) => entry.toolName !== "Read") ?? recentErrors[0] ?? null;
  if (activeError) {
    lines.push({ text: `Unresolved error: ${activeError.message}` });
  }

  if (unreadOpenTasks.length > 0) {
    const reserved = lines.reduce((length, line) => length + 3 + line.text.length, 0);
    lines.unshift({ openTasks: unreadOpenTasks, reserved });
  }

  const missingVerifies = [...verifyCommands]
    .reverse()
    .filter((command) => !packetAnchors.commands.has(command))
    .slice(0, MAX_VERIFY_COMMANDS);
  for (const command of missingVerifies) {
    lines.push({ text: `Verification command: ${command}` });
  }

  const eligibleReads = [...readCandidates.values()]
    .reverse()
    .filter((entry) => {
      if (!entry.hasSuccess || editedPaths.has(entry.path) || bgOutputPaths.has(entry.path) || entry.path.endsWith(".output")) {
        return false;
      }
      return entry.range
        ? !packetAnchors.ranges.has(readRangeKey(entry.path, entry.range.offset, entry.range.limit))
        : !packetAnchors.paths.has(entry.path);
    });
  const missingReads = [
    ...eligibleReads.filter((entry) => !isEphemeralReadPath(entry.path)),
    ...eligibleReads.filter((entry) => isEphemeralReadPath(entry.path))
  ];
  for (const entry of missingReads) {
    if (entry.range) {
      const { offset, limit } = entry.range;
      lines.push({
        text: `Read: ${entry.path} (offset=${offset}, limit=${limit})`,
        fallback: packetAnchors.paths.has(entry.path) ? null : `Read: ${entry.path}`
      });
    } else {
      lines.push({ text: `Read: ${entry.path}` });
    }
  }

  if (inspectedOpenTasks.length > 0) {
    lines.push({ openTasks: inspectedOpenTasks });
  }

  if (lines.length === 0) {
    return null;
  }

  const header = "ACTIVE ANCHORS (missing from excerpts above)";
  const kept = [header];
  let used = header.length;
  for (const item of lines) {
    if (Array.isArray(item.openTasks)) {
      const fitted = [];
      const prefix = "- Open bg: ";
      for (const entry of item.openTasks) {
        const candidate = fitted.length === 0
          ? `${prefix}${entry.display}`
          : `${prefix}${fitted.join("; ")}; ${entry.display}`;
        if (used + 1 + candidate.length + (item.reserved ?? 0) <= MAX_MICRO_ANCHOR_CHARACTERS) {
          fitted.push(entry.display);
        }
      }
      if (fitted.length > 0) {
        const bullet = `- Open bg: ${fitted.join("; ")}`;
        kept.push(bullet);
        used += 1 + bullet.length;
      }
      continue;
    }
    const bullet = `- ${item.text}`;
    if (used + 1 + bullet.length <= MAX_MICRO_ANCHOR_CHARACTERS) {
      kept.push(bullet);
      used += 1 + bullet.length;
    } else if (item.fallback) {
      const fbBullet = `- ${item.fallback}`;
      if (used + 1 + fbBullet.length <= MAX_MICRO_ANCHOR_CHARACTERS) {
        kept.push(fbBullet);
        used += 1 + fbBullet.length;
      }
    } else if (kept.length === 1) {
      const remaining = MAX_MICRO_ANCHOR_CHARACTERS - used - 1;
      if (remaining > 12) {
        kept.push(safeSlice(bullet, remaining));
      }
      break;
    }
  }

  return kept.length > 1 ? kept.join("\n") : null;
};

export const buildMicroAnchor = async ({ checkpoint, recoveryPacket = "", onUserLine, deadline } = {}) => {
  const transcriptPath = checkpoint?.transcriptPath;
  if (typeof transcriptPath !== "string" || transcriptPath.length === 0) {
    return null;
  }
  const maxRecords = Number.isSafeInteger(checkpoint?.recordCount) && checkpoint.recordCount > 0
    ? checkpoint.recordCount
    : Infinity;

  const records = [];
  let lineIndex = 0;
  for await (const line of readLinesBefore(transcriptPath, deadline)) {
    if (lineIndex >= maxRecords) {
      break;
    }
    lineIndex += 1;
    if (!line) {
      continue;
    }
    try {
      const record = JSON.parse(line);
      records.push(record);
      if (onUserLine && canLocateUserLine(record, checkpoint.sessionId)) onUserLine(lineIndex);
    } catch {
      continue;
    }
  }
  return extractMicroAnchorFromRecords(records, recoveryPacket);
};
