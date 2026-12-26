#!/usr/bin/env node
// Reports only the type-aware lint violations a change introduces. Each side (base, changed) is linted in its own
// type world — the base in a `git archive` snapshot, the changed side in the working tree or a head snapshot — by a
// child process with a deadline, and the base hits are subtracted: first by diff line mapping, then by a comment-free
// token fingerprint of the whole hit for code that moved.
// Only changed files are linted: a change in A that creates a violation in an untouched B is not reported.
// Callers: /pr-review Step 2.975 (report only) and /self-closeout step 2a (agent fixes its own new hits).
// The last stdout line is the machine-readable result: `DIFF_LINT_RESULT: ...`.
// Exit codes: 0 clean or skipped, 1 new violations, 2 error (bad args, unknown ref, not a repo, crash).
import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, lstatSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const SELF = fileURLToPath(import.meta.url);

const RULES = Object.freeze({
  // React JSX event handlers (onClick/onSubmit) commonly catch internally; keep checking arguments/returns/conditionals.
  '@typescript-eslint/no-misused-promises': ['error', { checksVoidReturn: { attributes: false } }],
  // A default branch counts as handling the rest of the union: the rule's target is a switch that silently drops a member.
  '@typescript-eslint/switch-exhaustiveness-check': ['error', { considerDefaultExhaustiveForUnions: true, allowDefaultCaseForExhaustiveSwitch: true }],
  '@typescript-eslint/no-unsafe-assignment': 'error',
});
// no-unsafe-assignment is noisy and low-yield in tests.
const TEST_GLOBS = Object.freeze([
  '**/*.{test,spec}.{ts,tsx,mts,cts}',
  '**/*.e2e-spec.ts',
  '**/__tests__/**',
  '**/test/**',
  '**/tests/**',
  '**/e2e/**',
]);
const TS_FILE = /\.(ts|tsx|mts|cts)$/;
const DECLARATION = /\.d\.(ts|mts|cts)$/;
const MAX_FILES = 200;
const DEFAULT_TIMEOUT_MS = 300000;
const NODE_MODULES_DEPTH = 8;
const EMPTY = 'EMPTY';

const USAGE = `usage: diff-lint-new.mjs --repo <dir> --base <ref|EMPTY> [--head <ref>] [--files <path>...] [--timeout-ms <n>]
  without --head the changed side is the working tree (tracked changes plus untracked files)
  --base EMPTY treats every file as new (a repo with no commit yet, or whose first commit is in scope)
  --files limits the check to these paths (changed-side names)
  node_modules come from the repo, or from the checkout its root node_modules symlink points to`;

class UsageError extends Error {}

const parseArgs = argv => {
  const opts = { files: [], timeoutMs: DEFAULT_TIMEOUT_MS };
  for (let i = 0; i < argv.length; i += 1) {
    const flag = argv[i];
    const next = () => {
      i += 1;
      if (i >= argv.length) throw new UsageError(`missing-value-for-${flag}`);
      return argv[i];
    };
    if (flag === '--repo') opts.repo = next();
    else if (flag === '--base') opts.base = next();
    else if (flag === '--head') opts.head = next();
    else if (flag === '--timeout-ms') {
      const raw = next();
      if (!/^[1-9]\d*$/.test(raw)) throw new UsageError('--timeout-ms-must-be-a-positive-integer');
      opts.timeoutMs = Number(raw);
    } else if (flag === '--files') {
      while (i + 1 < argv.length && !argv[i + 1].startsWith('--')) opts.files.push(argv[(i += 1)]);
    } else if (flag === '--help' || flag === '-h') opts.help = true;
    else throw new UsageError(`unknown-flag-${flag}`);
  }
  if (!opts.help && (!opts.repo || !opts.base)) throw new UsageError('--repo-and---base-are-required');
  return opts;
};

const git = (root, args) => execFileSync('git', ['-C', root, ...args], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 256 * 1024 * 1024 });

const resolveCommit = (root, ref) => git(root, ['rev-parse', '--verify', '--quiet', '--end-of-options', `${ref}^{commit}`]).trim();

const emptyTree = root => execFileSync('git', ['-C', root, 'hash-object', '-t', 'tree', '/dev/null'], { encoding: 'utf8' }).trim();

const isTs = f => TS_FILE.test(f) && !DECLARATION.test(f);

// Changed files as {head, base}: base is null for added files, the old name for renames. NUL-separated so quoted names survive.
const changedFiles = (root, base, head) => {
  const fields = git(root, ['diff', '-z', '--name-status', '-M', base, ...(head ? [head] : []), '--']).split('\0').filter(Boolean);
  const out = [];
  for (let i = 0; i < fields.length; i += 1) {
    const status = fields[i];
    if (status.startsWith('R') || status.startsWith('C')) {
      out.push({ base: fields[i + 1], head: fields[i + 2] });
      i += 2;
    } else {
      const path = fields[i + 1];
      i += 1;
      if (status === 'D') continue;
      out.push({ base: status === 'A' ? null : path, head: path });
    }
  }
  if (!head) {
    git(root, ['ls-files', '-z', '--others', '--exclude-standard']).split('\0').filter(Boolean).forEach(p => out.push({ base: null, head: p }));
  }
  const seen = new Set();
  return out.filter(f => isTs(f.head) && !seen.has(f.head) && seen.add(f.head)).sort((a, b) => a.head.localeCompare(b.head));
};

const generatedFiles = (root, paths) => {
  if (!paths.length) return new Set();
  const res = spawnSync('git', ['-C', root, 'check-attr', '-z', '--stdin', 'linguist-generated'], { input: paths.join('\0'), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  const fields = (res.stdout ?? '').split('\0');
  const generated = new Set();
  for (let i = 0; i + 2 < fields.length; i += 3) if (fields[i + 2] === 'true' || fields[i + 2] === 'set') generated.add(fields[i]);
  return generated;
};

// Every node_modules directory under root (not inside another node_modules), as repo-relative parent paths.
const findNodeModules = root => {
  const found = [];
  const walk = (rel, depth) => {
    let entries;
    try {
      entries = readdirSync(join(root, rel), { withFileTypes: true });
    } catch {
      return;
    }
    for (const e of entries) {
      const isDir = e.isDirectory() || (e.isSymbolicLink() && existsSync(join(root, rel, e.name)) && lstatSync(realpathSync(join(root, rel, e.name))).isDirectory());
      if (e.name === 'node_modules') {
        if (isDir) found.push(rel);
      } else if (e.isDirectory() && e.name !== '.git' && depth < NODE_MODULES_DEPTH) walk(join(rel, e.name), depth + 1);
    }
  };
  walk('', 0);
  return found;
};

// Mirrors one node_modules directory into a snapshot entry by entry. A workspace package (a link that resolves inside the
// deps checkout but outside any node_modules) is pointed at the snapshot's own copy, so each side sees its own version.
const mirrorNodeModules = (depsRoot, rel, dir) => {
  const src = join(depsRoot, rel, 'node_modules');
  const dest = join(dir, rel, 'node_modules');
  if (!existsSync(join(dir, rel)) || existsSync(dest)) return;
  mkdirSync(dest);
  const linkEntry = (srcPath, destPath) => {
    let target = srcPath;
    if (lstatSync(srcPath).isSymbolicLink()) {
      try {
        const real = realpathSync(srcPath);
        const inside = relative(depsRoot, real);
        const workspace = !inside.startsWith('..') && !inside.split(sep).includes('node_modules');
        target = workspace ? join(dir, inside) : real;
      } catch {
        return;
      }
    }
    symlinkSync(target, destPath);
  };
  for (const e of readdirSync(src, { withFileTypes: true })) {
    if (e.name.startsWith('@') && e.isDirectory()) {
      mkdirSync(join(dest, e.name));
      for (const s of readdirSync(join(src, e.name))) linkEntry(join(src, e.name, s), join(dest, e.name, s));
    } else {
      linkEntry(join(src, e.name), join(dest, e.name));
    }
  }
};

const snapshot = (root, sha, depsRoot, nodeModules, tmp, name) => {
  const dir = join(tmp, name);
  mkdirSync(dir, { recursive: true });
  const tar = join(tmp, `${name}.tar`);
  git(root, ['archive', '--format=tar', '-o', tar, sha]);
  execFileSync('tar', ['-xf', tar, '-C', dir], { stdio: 'ignore' });
  rmSync(tar, { force: true });
  nodeModules.forEach(rel => mirrorNodeModules(depsRoot, rel, dir));
  return dir;
};

// Runs the lint worker in a child process so each side gets its own type world and a hard deadline.
const lintSide = (lintRoot, files, timeoutMs, tmp, name) => {
  if (!files.length) return { results: {} };
  const input = join(tmp, `${name}-in.json`);
  const output = join(tmp, `${name}-out.json`);
  writeFileSync(input, JSON.stringify(files));
  const res = spawnSync(process.execPath, ['--max-old-space-size=8192', SELF, '--lint-worker', lintRoot, input, output], { timeout: timeoutMs, encoding: 'utf8', maxBuffer: 16 * 1024 * 1024 });
  if (res.error?.code === 'ETIMEDOUT') return { timedOut: true };
  if (res.signal) return { error: `worker killed by ${res.signal}`, killed: true };
  if (res.status !== 0 || !existsSync(output)) return { error: (res.stderr || res.stdout || `worker exit ${res.status}`).split('\n')[0] };
  return { results: JSON.parse(readFileSync(output, 'utf8')) };
};

const withLintBudget = (timeoutMs, tmp) => {
  let remainingMs = timeoutMs;
  return (lintRoot, files, name) => {
    if (remainingMs <= 0) return { timedOut: true };
    const started = performance.now();
    try {
      return lintSide(lintRoot, files, Math.ceil(remainingMs), tmp, name);
    } finally {
      // Callers set an outer timeout based on a single deadline per side.
      remainingMs -= performance.now() - started;
    }
  };
};

const messagesFor = (run, file) => {
  if (run.timedOut) throw new Error('timeout');
  if (run.error !== undefined) throw new Error(run.error);
  const result = run.results?.[file];
  if (result?.fatal !== undefined) throw new Error(result.fatal);
  if (!Array.isArray(result?.messages)) throw new Error(`missing lint result for ${file}`);
  return result.messages;
};

const runWorker = async (lintRoot, input, output) => {
  const { ESLint } = require('eslint');
  const tseslint = require('typescript-eslint');
  const eslint = new ESLint({
    cwd: lintRoot,
    overrideConfigFile: true,
    overrideConfig: [
      {
        files: ['**/*.{ts,tsx,mts,cts}'],
        languageOptions: { parser: tseslint.parser, parserOptions: { projectService: true, tsconfigRootDir: lintRoot } },
        plugins: { '@typescript-eslint': tseslint.plugin },
        // Inline disables are ignored so a new `eslint-disable` cannot hide a new violation; old ones cancel out against base.
        linterOptions: { noInlineConfig: true, reportUnusedDisableDirectives: 'off' },
        rules: RULES,
      },
      { files: TEST_GLOBS, rules: { '@typescript-eslint/no-unsafe-assignment': 'off' } },
    ],
  });
  const results = {};
  for (const rel of JSON.parse(readFileSync(input, 'utf8'))) {
    const abs = join(lintRoot, rel);
    try {
      const [res] = await eslint.lintText(readFileSync(abs, 'utf8'), { filePath: abs });
      const fatal = res.messages.find(m => m.fatal);
      results[rel] = fatal
        ? { fatal: fatal.message.split('\n')[0] }
        : { messages: res.messages.filter(m => m.ruleId && Object.hasOwn(RULES, m.ruleId)).map(({ ruleId, message, line, column, endLine, endColumn }) => ({ ruleId, message, line, column, endLine, endColumn })) };
    } catch (err) {
      results[rel] = { fatal: String(err?.message ?? err).split('\n')[0] };
    }
  }
  writeFileSync(output, JSON.stringify(results));
};

// Maps each unchanged head line to its base line, from a zero-context diff of the two texts.
const lineMap = (baseFile, headFile) => {
  const res = spawnSync('git', ['diff', '--no-index', '--no-color', '--no-ext-diff', '--no-textconv', '-U0', '--', baseFile, headFile], { encoding: 'utf8', maxBuffer: 256 * 1024 * 1024 });
  const hunks = [...(res.stdout ?? '').matchAll(/^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/gm)].map(m => ({
    bStart: Number(m[1]), bLen: m[2] === undefined ? 1 : Number(m[2]), hStart: Number(m[3]), hLen: m[4] === undefined ? 1 : Number(m[4]),
  }));
  return headLine => {
    let offset = 0;
    for (const h of hunks) {
      const hFirst = h.hLen === 0 ? h.hStart + 1 : h.hStart;
      if (h.hLen > 0 && headLine >= hFirst && headLine < hFirst + h.hLen) return null;
      if (headLine < hFirst) break;
      offset = (h.bLen === 0 ? h.bStart + 1 : h.bStart) + h.bLen - (hFirst + h.hLen);
    }
    return headLine + offset;
  };
};

// Comment- and whitespace-free tokens of the whole hit: stable across moves, trailing comments and reflowed lines.
const tokenPrint = (ts, text, m) => {
  const lines = text.split('\n');
  const endLine = m.endLine ?? m.line;
  const segment = lines.slice(m.line - 1, endLine).join('\n');
  const endCol = m.endLine ? m.endColumn - 1 + (segment.length - (lines[endLine - 1] ?? '').length) : segment.length;
  const slice = segment.slice(m.column - 1, endCol);
  const scanner = ts.createScanner(ts.ScriptTarget.Latest, true, ts.LanguageVariant.JSX, slice);
  const tokens = [];
  for (let kind = scanner.scan(); kind !== ts.SyntaxKind.EndOfFileToken; kind = scanner.scan()) tokens.push(scanner.getTokenText());
  return `${m.ruleId}\u0000${m.message}\u0000${tokens.join(' ')}`;
};

const newHits = (ts, headMsgs, headText, baseMsgs, baseText, mapLine) => {
  const remainingBase = [...baseMsgs];
  const take = pred => {
    const i = remainingBase.findIndex(pred);
    if (i < 0) return false;
    remainingBase.splice(i, 1);
    return true;
  };
  const unmatched = headMsgs.filter(m => {
    const baseLine = mapLine(m.line);
    return !(baseLine !== null && take(b => b.ruleId === m.ruleId && b.message === m.message && b.line === baseLine && b.column === m.column));
  });
  const prints = new Map();
  remainingBase.forEach(b => {
    const key = tokenPrint(ts, baseText, b);
    prints.set(key, (prints.get(key) ?? 0) + 1);
  });
  return unmatched.filter(m => {
    const key = tokenPrint(ts, headText, m);
    const left = prints.get(key) ?? 0;
    if (left > 0) {
      prints.set(key, left - 1);
      return false;
    }
    return true;
  });
};

const normalizeWanted = (root, f) => {
  const abs = resolve(root, f);
  try {
    return relative(root, realpathSync(abs));
  } catch {
    return relative(root, abs);
  }
};

const emit = (lines, result, code) => {
  lines.forEach(l => console.log(l));
  console.log(`DIFF_LINT_RESULT: ${result}`);
  process.exitCode = code;
};

const main = async () => {
  const argv = process.argv.slice(2);
  if (argv[0] === '--lint-worker') {
    await runWorker(argv[1], argv[2], argv[3]);
    return;
  }
  let opts;
  try {
    opts = parseArgs(argv);
  } catch (err) {
    if (!(err instanceof UsageError)) throw err;
    emit([USAGE], `error reason=bad-args:${err.message}`, 2);
    return;
  }
  if (opts.help) {
    console.log(USAGE);
    return;
  }
  let root;
  let baseSha;
  let headSha;
  const emptyBase = opts.base === EMPTY;
  try {
    root = realpathSync(git(resolve(opts.repo), ['rev-parse', '--show-toplevel']).trim());
    baseSha = emptyBase ? emptyTree(root) : resolveCommit(root, opts.base);
    headSha = opts.head ? resolveCommit(root, opts.head) : null;
  } catch {
    emit([], 'error reason=bad-repo-or-ref', 2);
    return;
  }

  const rootModules = join(root, 'node_modules');
  // A review worktree often links node_modules from another checkout; take every node_modules level from that checkout.
  const depsRoot = existsSync(rootModules) && lstatSync(rootModules).isSymbolicLink() ? dirname(realpathSync(rootModules)) : root;
  const nodeModules = findNodeModules(depsRoot);
  if (!nodeModules.length) {
    emit(['no node_modules anywhere in the repo: type information would be missing, so the check is skipped'], 'skipped reason=no-node-modules', 0);
    return;
  }

  const lines = [];
  const skipped = [];
  const changed = changedFiles(root, baseSha, headSha).map(f => (emptyBase ? { ...f, base: null } : f));
  const wanted = new Set(opts.files.map(f => normalizeWanted(root, f)));
  const unmatched = [...wanted].filter(w => !changed.some(f => f.head === w));
  let files = changed.filter(f => wanted.size === 0 || wanted.has(f.head));
  const generated = generatedFiles(root, files.map(f => f.head));
  files = files.filter(f => !generated.has(f.head));
  if (!headSha) {
    files = files.filter(f => {
      const abs = join(root, f.head);
      if (!existsSync(abs)) return false;
      if (lstatSync(abs).isSymbolicLink()) {
        skipped.push({ file: f.head, reason: 'symlink' });
        return false;
      }
      return true;
    });
  }
  const unchecked = Math.max(0, files.length - MAX_FILES);
  if (unchecked) {
    lines.push(`only the first ${MAX_FILES} of ${files.length} changed files were checked; ${unchecked} were not`);
    files = files.slice(0, MAX_FILES);
  }
  unmatched.forEach(u => lines.push(`unmatched ${u}: not among the changed TypeScript files`));
  const tailOf = (checked, unbaselined) => [
    `files=${checked}`,
    skipped.length && `skipped_files=${skipped.length}`,
    unchecked && `unchecked_files=${unchecked}`,
    unbaselined && `unbaselined_files=${unbaselined}`,
    generated.size && `generated_files=${generated.size}`,
    unmatched.length && `unmatched_files=${unmatched.length}`,
  ].filter(Boolean).join(' ');
  if (!files.length) {
    skipped.forEach(s => lines.push(`skipped ${s.file}: ${s.reason}`));
    emit(lines, `clean ${tailOf(0, 0)}`, 0);
    return;
  }

  const tmp = mkdtempSync(join(tmpdir(), 'diff-lint-new-'));
  try {
    const headRoot = headSha ? snapshot(root, headSha, depsRoot, nodeModules, tmp, 'head') : root;
    const lintHead = withLintBudget(opts.timeoutMs, tmp);
    const lintBase = withLintBudget(opts.timeoutMs, tmp);
    const head = lintHead(headRoot, files.map(f => f.head), 'head');
    if (head.timedOut) return emit(lines, 'skipped reason=timeout', 0);
    if (head.error) return emit([...lines, head.error], `error reason=${head.killed ? 'lint-worker-killed' : 'lint-worker'}`, 2);

    const withHits = files.filter(f => {
      const r = head.results[f.head];
      if (r?.fatal) skipped.push({ file: f.head, reason: r.fatal });
      return r && !r.fatal && r.messages.length;
    });
    const toBase = withHits.filter(f => f.base !== null);
    let base = { results: {} };
    let baseRoot = null;
    if (toBase.length) {
      baseRoot = snapshot(root, baseSha, depsRoot, nodeModules, tmp, 'base');
      base = lintBase(baseRoot, toBase.map(f => f.base), 'base');
      if (base.timedOut) return emit(lines, 'skipped reason=timeout', 0);
      if (base.error) return emit([...lines, base.error], `error reason=${base.killed ? 'lint-worker-killed' : 'lint-worker'}`, 2);
    }

    const ts = require('typescript');
    const found = [];
    const unbaselined = [];
    for (const [i, f] of withHits.entries()) {
      const headMsgs = head.results[f.head].messages;
      const baseRes = f.base === null ? null : base.results[f.base];
      const markUnbaselined = () => {
        // Without a usable baseline nothing can be called new; list the hits so a human can still look.
        unbaselined.push(f.head);
        headMsgs.forEach(m => lines.push(`unbaselined ${f.head}:${m.line}:${m.column} ${m.ruleId} ${m.message}`));
      };
      if (f.base !== null && (!baseRes || baseRes.fatal)) {
        markUnbaselined();
        continue;
      }
      const compare = (headMessages, baseMessages) => {
        if (f.base === null || !headMessages.length) return headMessages;
        const headFile = join(headRoot, f.head);
        const baseFile = join(baseRoot, f.base);
        return newHits(ts, headMessages, readFileSync(headFile, 'utf8'), baseMessages, readFileSync(baseFile, 'utf8'), lineMap(baseFile, headFile));
      };
      if (!compare(headMsgs, baseRes?.messages ?? []).length) continue;

      // Project-service state from earlier files can change diagnostics; confirm only candidates in fresh processes.
      try {
        const freshHead = messagesFor(lintHead(headRoot, [f.head], `recheck-head-${i}`), f.head);
        const freshBase = f.base === null ? [] : messagesFor(lintBase(baseRoot, [f.base], `recheck-base-${i}`), f.base);
        compare(freshHead, freshBase).forEach(m => found.push({ file: f.head, ...m }));
      } catch (err) {
        const reason = String(err?.message ?? err).split('\n')[0];
        lines.push(`unbaselined ${f.head}: recheck failed: ${reason}`);
        markUnbaselined();
      }
    }

    const checked = files.length - skipped.filter(s => files.some(f => f.head === s.file)).length;
    skipped.forEach(s => lines.push(`skipped ${s.file}: ${s.reason}`));
    found.forEach(f => lines.push(`${f.file}:${f.line}:${f.column} ${f.ruleId} ${f.message}`));
    const tail = tailOf(checked, unbaselined.length);
    return found.length ? emit(lines, `new=${found.length} ${tail}`, 1) : emit(lines, `clean ${tail}`, 0);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
};

main().catch(err => {
  console.log(String(err?.stack ?? err));
  console.log('DIFF_LINT_RESULT: error reason=crash');
  process.exitCode = 2;
});
