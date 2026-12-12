#!/usr/bin/env node
/**
 * Generic multi-persona Playwright browser daemon for `multi-qa`.
 *
 * Requires Node.js >= 20 (pure `node:http` / `node:fs`, zero Bun dependencies).
 *
 * Usage:
 *   node daemon.mjs --personas <path.json> --out <run-dir>
 *     (--url <base-url> | --static-dir <dist-dir>)
 *     [--setup-module <trusted-path>] [--playwright-from <dir>]
 *     [--allow-writes] [--settle-ms <ms>]
 *
 * Security & probe guarantees:
 *   - Loopback HTTP control API requires a per-run random Bearer token stored in mode-0600 `server.json`.
 *   - Non-loopback targets block non-GET/HEAD/OPTIONS network requests by default unless `--allow-writes` is passed.
 *   - `--setup-module` fails closed if it does not export a callable `setupPage` or `default` function.
 *   - `--static-dir` enforces `realpathSync` + `path.sep` containment and returns real 404 for missing assets/API paths.
 *   - One-time top-frame `sessionStorage` seed preserves in-app locale/theme changes across reloads.
 *   - Password inputs never expose `.value` in element names.
 *   - Layout shifts are reported by element selector and rects only, never by page text.
 *   - A persona asking for `network`/`cpuThrottle` fails closed on engines without CDP throttling.
 */
import { randomBytes } from "node:crypto";
import { chmodSync, createReadStream, existsSync, mkdirSync, readFileSync, realpathSync, statSync, writeFileSync } from "node:fs";
import http from "node:http";
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const SAFE_SLUG = /^[A-Za-z0-9._-]+$/;
const ASSET_EXT = /\.(?:js|mjs|cjs|css|map|png|jpe?g|gif|webp|svg|ico|woff2?|ttf|eot|json|webmanifest|txt|xml|wasm)$/i;

// Same numbers as DevTools' "Slow 4G" and Lighthouse mobile, so a shift found here
// lines up with the CLS those tools report. Throughput is bytes per second.
const NETWORK_PRESETS = {
  "slow-4g": { latency: 562.5, downloadThroughput: (1.6 * 1024 * 1024 * 0.9) / 8, uploadThroughput: (750 * 1024 * 0.9) / 8 },
};
const DEFAULT_NAV_TIMEOUT_MS = 15000;
const THROTTLED_NAV_TIMEOUT_MS = 50000;

function parseArgs(argv) {
  const out = { allowWrites: false };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === "--help" || a === "-h") {
      out.help = true;
    } else if (a === "--allow-writes") {
      out.allowWrites = true;
    } else if (a.startsWith("--")) {
      out[a.slice(2)] = argv[i + 1];
      i += 1;
    }
  }
  return out;
}

function assertSafeSlug(value, label) {
  if (typeof value !== "string" || !SAFE_SLUG.test(value) || value.includes("..")) {
    throw new Error(`Invalid ${label}: "${String(value)}" (must match ${SAFE_SLUG} without "..")`);
  }
  return value;
}

function isLoopbackUrl(rawUrl) {
  try {
    const h = new URL(rawUrl).hostname;
    return h === "127.0.0.1" || h === "localhost" || h === "::1" || h === "[::1]";
  } catch {
    return false;
  }
}

// Checked before any browser launches. Silently testing a fast, warm load would report
// "no shifts" for exactly the case a throttled persona exists to catch.
function assertThrottleSpec(spec) {
  if (spec.network && !NETWORK_PRESETS[spec.network]) {
    throw new Error(
      `Unknown network preset "${spec.network}" for persona "${spec.id}" (supported: ${Object.keys(NETWORK_PRESETS).join(", ")})`,
    );
  }
  if (spec.cpuThrottle !== undefined && !(typeof spec.cpuThrottle === "number" && Number.isFinite(spec.cpuThrottle) && spec.cpuThrottle >= 1)) {
    throw new Error(`cpuThrottle for persona "${spec.id}" must be a number >= 1 (got ${JSON.stringify(spec.cpuThrottle)})`);
  }
  const throttled = Boolean(spec.network) || (spec.cpuThrottle ?? 1) > 1;
  if (throttled && spec.engine === "webkit") {
    throw new Error(`Persona "${spec.id}" sets network/cpuThrottle, which needs CDP and only works on engine "chromium".`);
  }
}

async function applyThrottle(context, page, spec) {
  const preset = spec.network ? NETWORK_PRESETS[spec.network] : null;
  const cpu = typeof spec.cpuThrottle === "number" && spec.cpuThrottle > 1 ? spec.cpuThrottle : 1;
  if (!preset && cpu === 1) return { network: "none", cpu: 1, cacheDisabled: false };
  const cdp = await context.newCDPSession(page);
  if (preset) {
    await cdp.send("Network.enable");
    await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
    await cdp.send("Network.emulateNetworkConditions", { offline: false, ...preset });
  }
  if (cpu > 1) await cdp.send("Emulation.setCPUThrottlingRate", { rate: cpu });
  return { network: spec.network ?? "none", cpu, cacheDisabled: Boolean(preset) };
}

// Runs in the page before any page script. Elements are named by selector only:
// page text can be anyone's content, and the report is read by an agent.
function observeLayoutShifts() {
  if (window !== window.top) return;
  if (typeof PerformanceObserver === "undefined") return;
  if (!(PerformanceObserver.supportedEntryTypes || []).includes("layout-shift")) return;
  const selector = (el) => {
    let s = el.tagName.toLowerCase();
    if (el.id) s += `#${el.id}`;
    const cls = typeof el.className === "string" ? el.className.trim().split(/\s+/).filter(Boolean).slice(0, 2) : [];
    if (cls.length) s += `.${cls.join(".")}`;
    return s;
  };
  const describe = (node) => {
    if (!node) return "(removed)";
    let el = node.nodeType === 1 ? node : node.parentElement;
    if (!el) return node.nodeName;
    const parts = [];
    for (let i = 0; el && i < 3; i += 1, el = el.parentElement) {
      parts.unshift(selector(el));
      if (el === document.body) break;
    }
    return parts.join(" > ");
  };
  const box = (r) => (r ? `${Math.round(r.x)},${Math.round(r.y)} ${Math.round(r.width)}x${Math.round(r.height)}` : "-");
  new PerformanceObserver((list) => {
    for (const e of list.getEntries()) {
      const report = window.__mqaLayoutShift;
      if (typeof report !== "function") continue;
      report({
        path: window.location.pathname,
        t: Math.round(e.startTime),
        at: Math.round(performance.timeOrigin + e.startTime),
        doc: Math.round(performance.timeOrigin),
        value: Number(e.value.toFixed(4)),
        sources: (e.sources || []).slice(0, 3).map((src) => {
          const el = src.node && (src.node.nodeType === 1 ? src.node : src.node.parentElement);
          return {
            node: describe(src.node),
            interactive: Boolean(el && el.closest("a,button,input,select,textarea,[role=button],[role=tab],[role=link]")),
            from: box(src.previousRect),
            to: box(src.currentRect),
          };
        }),
      });
    }
  }).observe({ type: "layout-shift", buffered: true });
}

// Chromium's own `hadRecentInput` also fires on viewport-size changes, which mobile
// emulation triggers mid-load; it hid the blog's known 0.25 load shift (2026-12-03).
// So "after input" means: this persona sent a click/fill/press within 500ms before the
// shift, in the same document. Same document, not same URL: an SPA route change after a
// click is still the user's doing, while a full page load starts its own clock.
// Scroll is not input, matching how CLS scores it.
function isAfterInput(rt, s) {
  return rt.inputs.some((i) => i.doc === s.doc && s.at >= i.at && s.at - i.at <= 500);
}

// Stamp right before the input reaches the page; record it only once it was actually sent.
async function stampInput(rt) {
  const doc = await rt.page.evaluate(() => Math.round(performance.timeOrigin)).catch(() => null);
  return { at: Date.now(), doc };
}

function recordInput(rt, stamp) {
  rt.inputs.push(stamp);
  if (rt.inputs.length > 50) rt.inputs.shift();
}

async function noteInput(rt) {
  recordInput(rt, await stampInput(rt));
}

// The binding is callable by any page script, so treat what arrives as untrusted:
// keep only well-formed records with short strings.
function sanitizeShift(raw) {
  if (!raw || typeof raw !== "object") return null;
  const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
  const str = (v, max) => (typeof v === "string" ? v.slice(0, max) : "");
  const t = num(raw.t);
  const at = num(raw.at);
  const doc = num(raw.doc);
  const value = num(raw.value);
  if (t === null || at === null || doc === null || value === null) return null;
  const sources = Array.isArray(raw.sources)
    ? raw.sources.slice(0, 3).map((x) => ({
        node: str(x?.node, 160),
        interactive: x?.interactive === true,
        from: str(x?.from, 40),
        to: str(x?.to, 40),
      }))
    : [];
  return { path: str(raw.path, 160), t, at, doc, value, sources };
}

function formatShift(s) {
  const src = s.sources
    .map((x) => `${x.interactive ? "[interactive] " : ""}${x.node} (${x.from})->(${x.to})`)
    .join("; ");
  return `t=${s.t}ms score=${s.value} ${s.path}: ${src || "(no source)"}`;
}

// Throttled personas wait for `load` so the first screen after a navigation already
// holds the load-time shifts; `networkidle` stays banned (see LESSONS.md).
async function settleAfterNav(rt) {
  if (rt.throttle.cacheDisabled || rt.throttle.cpu > 1) {
    await rt.page.waitForLoadState("load", { timeout: rt.navTimeout }).catch(() => {});
  }
  await rt.page.waitForTimeout(SETTLE_MS);
}

const args = parseArgs(process.argv.slice(2));
if (args.help || !args.personas || !args.out || (!args.url && !args["static-dir"])) {
  console.log(
    "Usage: node daemon.mjs --personas <personas.json> --out <run-dir> (--url <base-url> | --static-dir <dist-dir>) [--setup-module <path>] [--playwright-from <dir>] [--allow-writes] [--settle-ms <ms>]",
  );
  process.exit(args.help ? 0 : 2);
}

const SETTLE_MS = Math.min(5000, Math.max(50, Number(args["settle-ms"] ?? 400) || 400));

async function loadPlaywright(hintDir) {
  const roots = new Set();
  const seeds = [
    hintDir,
    process.cwd(),
    path.join(process.cwd(), "web"),
    path.join(process.cwd(), "frontend"),
    path.join(process.cwd(), "apps/web"),
  ].filter(Boolean);

  for (const seed of seeds) {
    let cur = path.resolve(seed);
    for (let depth = 0; depth < 6; depth += 1) {
      roots.add(cur);
      const parent = path.dirname(cur);
      if (parent === cur) break;
      cur = parent;
    }
  }

  for (const dir of roots) {
    const pkgPath = path.join(dir, "node_modules/playwright/package.json");
    if (existsSync(pkgPath)) {
      const req = createRequire(pkgPath);
      return req(path.join(dir, "node_modules/playwright"));
    }
    const testPkgPath = path.join(dir, "node_modules/@playwright/test/package.json");
    if (existsSync(testPkgPath)) {
      const req = createRequire(testPkgPath);
      return req(path.join(dir, "node_modules/@playwright/test"));
    }
  }
  throw new Error(
    "Playwright not found in project node_modules (pass --playwright-from <dir> pointing to a repo with playwright installed)",
  );
}

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".mjs": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".ico": "image/x-icon",
  ".json": "application/json; charset=utf-8",
  ".woff2": "font/woff2",
  ".woff": "font/woff",
  ".webmanifest": "application/manifest+json",
};

function sendText(res, status, text, contentType = "text/plain; charset=utf-8") {
  res.writeHead(status, { "Content-Type": contentType });
  res.end(text);
}

function sendJson(res, status, obj) {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  res.end(JSON.stringify(obj));
}

function streamFile(res, filePath, contentType) {
  res.writeHead(200, { "Content-Type": contentType, "Cache-Control": "no-store" });
  const stream = createReadStream(filePath);
  stream.on("error", () => {
    if (!res.headersSent) res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
    res.end("Not Found");
  });
  stream.pipe(res);
}

function readJsonBody(req, maxBytes = 2 * 1024 * 1024) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on("data", (chunk) => {
      size += chunk.length;
      if (size > maxBytes) {
        reject(new Error("Request body too large"));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on("end", () => {
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString("utf8")));
      } catch (err) {
        reject(err);
      }
    });
    req.on("error", reject);
  });
}

function listenLoopback(server) {
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      server.removeListener("error", reject);
      const addr = server.address();
      const port = typeof addr === "object" && addr ? addr.port : 0;
      resolve({
        server,
        port,
        stop() {
          server.closeAllConnections?.();
          server.close();
        },
      });
    });
  });
}

async function startStaticServer(distDir) {
  const realRoot = realpathSync(path.resolve(distDir));
  const rootPrefix = realRoot.endsWith(path.sep) ? realRoot : `${realRoot}${path.sep}`;
  const indexHtml = path.join(realRoot, "index.html");

  const server = http.createServer((req, res) => {
    const url = new URL(req.url ?? "/", "http://127.0.0.1");
    let decoded;
    try {
      decoded = decodeURIComponent(url.pathname);
    } catch {
      return sendText(res, 400, "Bad Request");
    }
    const rel = decoded.replace(/^\/+/, "");
    const candidate = path.resolve(realRoot, rel || "index.html");

    if (candidate !== realRoot && !candidate.startsWith(rootPrefix)) {
      return sendText(res, 403, "Forbidden");
    }

    if (existsSync(candidate)) {
      try {
        const realCandidate = realpathSync(candidate);
        if (realCandidate !== realRoot && !realCandidate.startsWith(rootPrefix)) {
          return sendText(res, 403, "Forbidden");
        }
        let servePath = realCandidate;
        // Static site generators (Astro, Next export) emit `/blog/post/` as `blog/post/index.html`;
        // falling through to the root index would silently test the home page instead.
        if (statSync(realCandidate).isDirectory() && existsSync(path.join(realCandidate, "index.html"))) {
          servePath = realpathSync(path.join(realCandidate, "index.html"));
          if (!servePath.startsWith(rootPrefix)) {
            return sendText(res, 403, "Forbidden");
          }
        }
        if (statSync(servePath).isFile()) {
          const ext = path.extname(servePath);
          return streamFile(res, servePath, MIME[ext] ?? "application/octet-stream");
        }
      } catch {
        return sendText(res, 404, "Not Found");
      }
    }

    // Return real 404 for missing static assets or API paths instead of masking as 200 HTML
    if (decoded.startsWith("/api/") || ASSET_EXT.test(decoded)) {
      return sendText(res, 404, "Not Found");
    }

    if (existsSync(indexHtml)) {
      return streamFile(res, indexHtml, "text/html; charset=utf-8");
    }
    return sendText(res, 404, "Not Found");
  });

  return listenLoopback(server);
}

async function inspectScreen(rt, runsDir, nn) {
  const safeId = assertSafeSlug(rt.spec.id, "persona id");
  const safeNn = assertSafeSlug(nn, "screen number");
  const dir = path.join(runsDir, safeId);
  mkdirSync(dir, { recursive: true });
  const shotPath = path.join(dir, `${safeNn}.png`);
  await rt.page.screenshot({ path: shotPath, fullPage: false });

  const checkTouchTargets = rt.spec.isMobile !== false && rt.spec.hasTouch !== false;

  const data = await rt.page.evaluate(({ checkTouch }) => {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const docOverflowPx = Math.max(0, Math.round(document.documentElement.scrollWidth - vw));

    const interactiveSel =
      'a[href], button, input, textarea, select, [role="button"], [role="link"], [role="tab"], [role="switch"], [role="checkbox"], [role="radio"], [role="menuitem"], [role="option"], summary, [tabindex]:not([tabindex="-1"])';

    const els = Array.from(document.querySelectorAll(interactiveSel));
    const items = [];
    const unnamed = [];
    const smallTargets = [];
    const offscreenRight = [];
    const occluded = [];

    function isVisuallyHidden(el, style, rect) {
      if (rect.width <= 2 && rect.height <= 2) return true;
      if (style.clip === "rect(0px, 0px, 0px, 0px)") return true;
      if (style.clipPath && style.clipPath.includes("50%")) return true;
      if (el.classList?.contains("sr-only")) return true;
      return false;
    }

    function accessibleName(el) {
      const aria = el.getAttribute("aria-label")?.trim();
      if (aria) return aria;
      const labelledBy = el.getAttribute("aria-labelledby");
      if (labelledBy) {
        const txt = labelledBy
          .split(/\s+/)
          .map((id) => document.getElementById(id)?.textContent?.trim() ?? "")
          .join(" ")
          .trim();
        if (txt) return txt;
      }
      if ("labels" in el && el.labels && el.labels.length > 0) {
        const lbl = Array.from(el.labels)
          .map((l) => (l.textContent || "").replace(/\s+/g, " ").trim())
          .filter(Boolean)
          .join(" ");
        if (lbl) return lbl.slice(0, 70);
      }
      const title = el.getAttribute("title")?.trim();
      if (title) return title;
      if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) {
        const ph = el.placeholder?.trim();
        if (el instanceof HTMLInputElement && el.type === "password") {
          return ph ? `${ph} (password)` : "(password input)";
        }
        const val = el.value?.trim();
        if (val) return `${ph ? `${ph}: ` : ""}${val.slice(0, 40)}`;
        if (ph) return ph;
      }
      if (el instanceof HTMLSelectElement) {
        const opt = el.selectedOptions?.[0]?.textContent?.trim();
        if (opt) return opt.slice(0, 70);
      }
      return (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 70);
    }

    function hitsTarget(hit, target) {
      if (!hit) return false;
      if (hit === target || target.contains(hit)) return true;
      // Custom checkbox/radio/switch covered by its own associated <label> is valid, not occluded.
      if ("labels" in target && target.labels) {
        for (const lbl of Array.from(target.labels)) {
          if (hit === lbl || lbl.contains(hit)) return true;
        }
      }
      return false;
    }

    function insideHorizontalScroller(el) {
      let cur = el.parentElement;
      while (cur && cur !== document.body) {
        const st = window.getComputedStyle(cur);
        if ((st.overflowX === "auto" || st.overflowX === "scroll") && cur.scrollWidth > cur.clientWidth + 4) {
          return true;
        }
        cur = cur.parentElement;
      }
      return false;
    }

    function hasExpanded44pxHitArea(el, cx, cy, w, h) {
      // Probe ±21.5px from centre (43px inner span): catches 41-43px unexpanded boxes (half <=21.5)
      // while passing 44px+ pseudo-element hit areas (half >=22px).
      const needX = w < 44 ? 21.5 : 0;
      const needY = h < 44 ? 21.5 : 0;
      const probes = [];
      if (needX > 0) {
        probes.push([Math.max(1, cx - needX), cy], [Math.min(vw - 1, cx + needX), cy]);
      }
      if (needY > 0) {
        probes.push([cx, Math.max(1, cy - needY)], [cx, Math.min(vh - 1, cy + needY)]);
      }
      if (probes.length === 0) return true;
      return probes.every(([px, py]) => hitsTarget(document.elementFromPoint(px, py), el));
    }

    for (const el of els) {
      const style = window.getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden" || parseFloat(style.opacity) === 0) continue;
      const rect = el.getBoundingClientRect();
      if (rect.width < 1 || rect.height < 1) continue;
      if (isVisuallyHidden(el, style, rect)) continue;
      if (rect.bottom <= 0 || rect.top >= vh || rect.right <= 0 || rect.left >= vw + 200) continue;

      const role = el.getAttribute("role") || el.tagName.toLowerCase();
      const name = accessibleName(el);
      const disabled = el.hasAttribute("disabled") || el.getAttribute("aria-disabled") === "true";
      const rawCx = rect.left + rect.width / 2;
      const rawCy = rect.top + rect.height / 2;
      const cx = Math.round(Math.min(Math.max(rawCx, 2), vw - 2));
      const cy = Math.round(Math.min(Math.max(rawCy, 2), vh - 2));
      const w = Math.round(rect.width);
      const h = Math.round(rect.height);
      const inHScroll = insideHorizontalScroller(el);
      const fullyInView = rect.left >= 0 && rect.right <= vw + 2 && rect.top >= 0 && rect.bottom <= vh + 2;

      items.push({ tag: el.tagName.toLowerCase(), role, name, cx, cy, w, h, disabled });

      if (fullyInView) {
        const topEl = document.elementFromPoint(cx, cy);
        if (topEl && !hitsTarget(topEl, el) && !disabled) {
          const topDesc = `${topEl.tagName.toLowerCase()} "${(topEl.getAttribute("aria-label") || topEl.innerText || "").replace(/\s+/g, " ").trim().slice(0, 28)}"`;
          occluded.push(`${role} "${name.slice(0, 24)}" at (${cx},${cy}) covered by ${topDesc}`);
        }
      } else if (rect.right > vw + 2 && rect.top < vh && rect.bottom > 0 && !inHScroll) {
        offscreenRight.push(`${role} "${name.slice(0, 28)}" right=${Math.round(rect.right)}px (vw=${vw})`);
      }

      const area = rect.width * rect.height;
      const isBig = area > 0.4 * vw * vh;
      if (!name && !isBig && fullyInView) {
        unnamed.push(`${role} ${w}x${h} at (${cx},${cy})`);
      }
      const clippedByEdge = rect.top <= 1 || rect.bottom >= vh - 1 || rect.left <= 1 || rect.right >= vw - 1;
      if (checkTouch && !disabled && !clippedByEdge && Math.min(w, h) < 44 && fullyInView) {
        if (!hasExpanded44pxHitArea(el, rawCx, rawCy, w, h)) {
          smallTargets.push(`${role} "${name.slice(0, 24)}" ${w}x${h}px at (${cx},${cy})`);
        }
      }
    }

    const clippedText = [];
    const seenClip = new Set();
    for (const el of Array.from(document.querySelectorAll("h1,h2,h3,h4,p,span,label,button,a,div"))) {
      if (el.children.length > 0) continue;
      const txt = (el.textContent || "").trim();
      if (txt.length < 3) continue;
      const style = window.getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden") continue;
      const rect = el.getBoundingClientRect();
      if (rect.width < 10 || rect.height < 8 || rect.bottom < 0 || rect.top > vh) continue;

      let overflowPx = 0;
      const ox = style.overflowX;
      if ((ox === "hidden" || ox === "clip") && style.textOverflow !== "ellipsis" && el.scrollWidth > el.clientWidth + 3) {
        overflowPx = Math.round(el.scrollWidth - el.clientWidth);
      } else if (el.parentElement) {
        const pst = window.getComputedStyle(el.parentElement);
        if (
          (pst.overflowX === "hidden" || pst.overflowX === "clip") &&
          pst.textOverflow !== "ellipsis" &&
          el.parentElement.scrollWidth > el.parentElement.clientWidth + 3
        ) {
          overflowPx = Math.round(el.parentElement.scrollWidth - el.parentElement.clientWidth);
        }
      }
      if (overflowPx > 0) {
        const key = `${txt.slice(0, 30)}:${overflowPx}`;
        if (!seenClip.has(key)) {
          seenClip.add(key);
          clippedText.push(`"${txt.slice(0, 32)}" (+${overflowPx}px hidden)`);
        }
      }
    }

    const headings = Array.from(document.querySelectorAll("h1,h2,h3,[role='heading']"))
      .filter((h) => {
        const r = h.getBoundingClientRect();
        return r.width > 0 && r.height > 0 && r.bottom >= 0 && r.top <= vh;
      })
      .map((h) => (h.textContent || "").replace(/\s+/g, " ").trim().slice(0, 60))
      .filter(Boolean);

    return {
      url: window.location.pathname + window.location.search + window.location.hash,
      online: navigator.onLine,
      vw,
      vh,
      docOverflowPx,
      headings: headings.slice(0, 12),
      totalItems: items.length,
      items: items.slice(0, 80),
      unnamedTotal: unnamed.length,
      unnamed: unnamed.slice(0, 6),
      smallTargetsTotal: smallTargets.length,
      smallTargets: smallTargets.slice(0, 8),
      offscreenRightTotal: offscreenRight.length,
      offscreenRight: offscreenRight.slice(0, 6),
      occludedTotal: occluded.length,
      occluded: occluded.slice(0, 6),
      clippedTextTotal: clippedText.length,
      clippedText: clippedText.slice(0, 6),
      bodyTextSample: (document.body.innerText || "").replace(/\s+/g, " ").trim().slice(0, 500),
      doc: Math.round(performance.timeOrigin),
      readyState: document.readyState,
    };
  }, { checkTouch: checkTouchTargets });

  rt.refs.clear();
  const refLines = [];
  data.items.forEach((it, idx) => {
    const ref = `@e${idx + 1}`;
    rt.refs.set(ref, { ref, ...it });
    refLines.push(
      `  ${ref} [${it.role}${it.disabled ? " disabled" : ""}] "${it.name}" (${it.w}x${it.h}) centre=(${it.cx},${it.cy})`,
    );
  });

  const fmtList = (label, arr, total) => {
    const extra = total > arr.length ? ` (+${total - arr.length} more)` : "";
    return `${label}(${total}): ${arr.join("; ")}${extra}`;
  };

  const newConsole = rt.consoleErrors.slice(rt.seenConsoleIdx);
  rt.seenConsoleIdx = rt.consoleErrors.length;
  const newPageErrs = rt.pageErrors.slice(rt.seenPageErrIdx);
  rt.seenPageErrIdx = rt.pageErrors.length;

  const probeAlerts = [];
  if (data.docOverflowPx > 0) probeAlerts.push(`DOC_OVERFLOW: +${data.docOverflowPx}px`);
  if (data.offscreenRightTotal > 0) probeAlerts.push(fmtList("OFFSCREEN_RIGHT", data.offscreenRight, data.offscreenRightTotal));
  if (data.occludedTotal > 0) probeAlerts.push(fmtList("OCCLUDED", data.occluded, data.occludedTotal));
  if (data.unnamedTotal > 0) probeAlerts.push(fmtList("UNNAMED_CONTROLS", data.unnamed, data.unnamedTotal));
  if (data.smallTargetsTotal > 0) probeAlerts.push(fmtList("SMALL_TARGETS_<44px", data.smallTargets, data.smallTargetsTotal));
  if (data.clippedTextTotal > 0) probeAlerts.push(fmtList("CLIPPED_TEXT", data.clippedText, data.clippedTextTotal));
  if (newConsole.length > 0) probeAlerts.push(`CONSOLE_ERRORS(new=${newConsole.length}, total=${rt.consoleErrors.length}): ${newConsole.slice(-3).join(" | ")}`);
  if (newPageErrs.length > 0) probeAlerts.push(`PAGE_ERRORS(new=${newPageErrs.length}, total=${rt.pageErrors.length}): ${newPageErrs.slice(-3).join(" | ")}`);
  if (rt.blockedWrites.length > 0) probeAlerts.push(`BLOCKED_WRITES(${rt.blockedWrites.length}): ${rt.blockedWrites.slice(-3).join("; ")}`);

  // Report every shift of the current document, not just ones since the last screen:
  // main's Step 2 `screen 00` would otherwise consume the load shifts before the explorer looks.
  rt.layoutShifts = rt.layoutShifts.filter((s) => s.doc === data.doc);
  const byScore = (a, b) => b.value - a.value || a.t - b.t;
  const newCount = (arr) => arr.filter((s) => !s.seen).length;
  const unexpected = rt.layoutShifts.filter((s) => !isAfterInput(rt, s)).sort(byScore);
  const afterInput = rt.layoutShifts.filter((s) => isAfterInput(rt, s)).sort(byScore);
  if (unexpected.length > 0) {
    const more = unexpected.length > 3 ? ` (+${unexpected.length - 3} more)` : "";
    probeAlerts.push(`LAYOUT_SHIFT(n=${unexpected.length}, new=${newCount(unexpected)}): ${unexpected.slice(0, 3).map(formatShift).join(" | ")}${more}`);
  }
  if (afterInput.length > 0) {
    const more = afterInput.length > 2 ? ` (+${afterInput.length - 2} more)` : "";
    probeAlerts.push(`LAYOUT_SHIFT_AFTER_INPUT(n=${afterInput.length}, new=${newCount(afterInput)}): ${afterInput.slice(0, 2).map(formatShift).join(" | ")}${more}`);
  }
  for (const s of rt.layoutShifts) s.seen = true;
  if (data.readyState !== "complete") {
    probeAlerts.push(`LOAD_NOT_COMPLETE(readyState=${data.readyState}): shifts after this point are not observed yet; wait and screen again`);
  }

  const truncNote = data.totalItems > data.items.length ? `, +${data.totalItems - data.items.length} more truncated` : "";

  return [
    `screenshot: ${shotPath} (${data.vw}x${data.vh}, online=${data.online}, url=${data.url})`,
    `headings: ${data.headings.join(" | ") || "(none)"}`,
    `recent_api: ${rt.recentApi.slice(-5).map((a) => `${a.method} ${a.path} -> ${a.status}`).join(" | ") || "(none)"}`,
    `probes: ${probeAlerts.length ? probeAlerts.join(" || ") : "CLEAN"}`,
    `visible_text_sample: ${data.bodyTextSample}`,
    `elements (${refLines.length}/${data.totalItems}${truncNote}):`,
    ...refLines,
  ].join("\n");
}

async function main() {
  const outDir = path.resolve(args.out);
  const runsDir = path.join(outDir, "runs");
  const statePath = path.join(outDir, "server.json");
  mkdirSync(runsDir, { recursive: true });

  const pw = await loadPlaywright(args["playwright-from"]);
  const personas = JSON.parse(readFileSync(path.resolve(args.personas), "utf8"));
  if (!Array.isArray(personas) || personas.length === 0) {
    throw new Error("personas.json must be a non-empty JSON array");
  }
  for (const p of personas) {
    assertSafeSlug(p.id, "persona id");
    assertThrottleSpec(p);
  }

  let setupPage = null;
  if (args["setup-module"]) {
    const mod = await import(pathToFileURL(path.resolve(args["setup-module"])).href);
    const fn = mod.setupPage ?? mod.default;
    if (typeof fn !== "function") {
      throw new Error(`--setup-module ${args["setup-module"]} must export a callable setupPage or default function`);
    }
    setupPage = fn;
  }

  const staticServer = args["static-dir"] ? await startStaticServer(args["static-dir"]) : null;
  const appUrl = staticServer ? `http://127.0.0.1:${staticServer.port}` : args.url.replace(/\/$/, "");
  const readOnlyGuard = !isLoopbackUrl(appUrl) && !args.allowWrites;
  const authToken = randomBytes(24).toString("hex");

  const browsers = {};
  const runtimes = new Map();
  const startupReport = [];
  let controlServer = null;
  let shuttingDown = false;

  async function cleanup(exitCode = 0) {
    if (shuttingDown) return;
    shuttingDown = true;
    for (const b of Object.values(browsers)) {
      if (b) await b.close().catch(() => {});
    }
    if (staticServer) staticServer.stop();
    if (controlServer) controlServer.stop();
    process.exit(exitCode);
  }

  process.on("SIGINT", () => void cleanup(0));
  process.on("SIGTERM", () => void cleanup(0));

  try {
    for (const spec of personas) {
      const engine = spec.engine === "webkit" ? "webkit" : "chromium";
      if (!browsers[engine]) {
        try {
          browsers[engine] = await pw[engine].launch({ headless: true });
        } catch (err) {
          throw new Error(
            `Failed to launch Playwright engine "${engine}" for persona "${spec.id}": ${String(err)}. Install that browser binary or switch engine to "chromium".`,
          );
        }
      }
      const context = await browsers[engine].newContext({
        viewport: spec.viewport ?? { width: 390, height: 844 },
        hasTouch: spec.hasTouch ?? true,
        isMobile: spec.isMobile ?? true,
        locale: spec.browserLocale ?? spec.locale ?? "en-US",
        colorScheme: spec.colorScheme ?? "light",
        deviceScaleFactor: 1,
        extraHTTPHeaders: spec.extraHTTPHeaders,
        serviceWorkers: readOnlyGuard ? "block" : "allow",
      });
      if (Array.isArray(spec.cookies) && spec.cookies.length > 0) {
        await context.addCookies(spec.cookies);
      }

      const rt = {
        spec,
        context,
        page: null,
        refs: new Map(),
        consoleErrors: [],
        pageErrors: [],
        seenConsoleIdx: 0,
        seenPageErrIdx: 0,
        recentApi: [],
        blockedWrites: [],
        layoutShifts: [],
        inputs: [],
        throttle: { network: "none", cpu: 1, cacheDisabled: false },
        navTimeout: DEFAULT_NAV_TIMEOUT_MS,
      };

      if (readOnlyGuard) {
        await context.route("**/*", async (route) => {
          const req = route.request();
          const method = req.method().toUpperCase();
          if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS" && !isLoopbackUrl(req.url())) {
            rt.blockedWrites.push(`${method} ${new URL(req.url()).pathname}`);
            if (rt.blockedWrites.length > 20) rt.blockedWrites.shift();
            await route.fulfill({
              status: 403,
              contentType: "application/json",
              body: JSON.stringify({ error: "Blocked by multi-qa read-only guard (pass --allow-writes to permit)" }),
            });
            return;
          }
          await route.continue();
        });
      }

      const page = await context.newPage();
      rt.page = page;
      rt.throttle = await applyThrottle(context, page, spec);
      if (rt.throttle.cacheDisabled || rt.throttle.cpu > 1) rt.navTimeout = THROTTLED_NAV_TIMEOUT_MS;
      await page.exposeBinding("__mqaLayoutShift", (source, entry) => {
        if (source.frame !== page.mainFrame()) return;
        const shift = sanitizeShift(entry);
        if (!shift) return;
        rt.layoutShifts.push(shift);
        if (rt.layoutShifts.length > 200) rt.layoutShifts.shift();
      });
      await page.addInitScript(observeLayoutShifts);

      const seedStorage = spec.localStorage ?? {};
      const fontScale = typeof spec.fontScale === "number" ? spec.fontScale : 1;
      await page.addInitScript(
        ({ storage, scale }) => {
          if (window !== window.top) return;
          try {
            if (!window.sessionStorage.getItem("__persona_qa_seeded__")) {
              for (const [k, v] of Object.entries(storage)) {
                window.localStorage.setItem(k, String(v));
              }
              window.sessionStorage.setItem("__persona_qa_seeded__", "1");
            }
          } catch {}
          if (scale !== 1) {
            const applyScale = () => {
              document.documentElement.style.fontSize = `${Math.round(16 * scale)}px`;
            };
            if (document.readyState === "loading") {
              document.addEventListener("DOMContentLoaded", applyScale, { once: true });
            } else {
              applyScale();
            }
          }
        },
        { storage: seedStorage, scale: fontScale },
      );

      if (setupPage) {
        await setupPage(page, spec);
      }

      page.on("console", (msg) => {
        if (msg.type() === "error") {
          rt.consoleErrors.push(msg.text().slice(0, 140));
          if (rt.consoleErrors.length > 100) rt.consoleErrors.shift();
        }
      });
      page.on("pageerror", (err) => {
        rt.pageErrors.push(String(err).slice(0, 140));
        if (rt.pageErrors.length > 100) rt.pageErrors.shift();
      });
      page.on("response", (res) => {
        try {
          const req = res.request();
          const rtype = req.resourceType();
          const u = new URL(res.url());
          if (rtype === "fetch" || rtype === "xhr" || u.pathname.startsWith("/api/") || res.status() >= 400) {
            rt.recentApi.push({ method: req.method(), path: u.pathname + u.search, status: res.status() });
            if (rt.recentApi.length > 30) rt.recentApi.shift();
          }
        } catch {}
      });

      const startPath = spec.startPath ?? "/";
      const firstUrl = startPath.startsWith("http")
        ? startPath
        : `${appUrl}${startPath.startsWith("/") ? startPath : `/${startPath}`}`;
      let navError = null;
      const navRes = await page.goto(firstUrl, { waitUntil: "domcontentloaded", timeout: rt.navTimeout }).catch((e) => {
        navError = String(e).slice(0, 160);
        return null;
      });
      await settleAfterNav(rt);

      if (spec.offline === true) {
        await context.setOffline(true);
        await page.waitForTimeout(200);
      }

      const online = await page.evaluate(() => navigator.onLine).catch(() => false);
      const layoutShiftObserver = await page
        .evaluate(() => typeof PerformanceObserver !== "undefined" && (PerformanceObserver.supportedEntryTypes || []).includes("layout-shift"))
        .catch(() => false);
      startupReport.push({
        id: spec.id,
        engine,
        httpStatus: navRes ? navRes.status() : null,
        navError,
        expectedOffline: Boolean(spec.offline),
        offlineMode: spec.offline ? "warm_after_load" : "online",
        online,
        throttle: rt.throttle,
        layoutShiftObserver,
      });
      runtimes.set(spec.id, rt);
    }
  } catch (err) {
    console.error(err);
    await cleanup(1);
    return;
  }

  const rawControlServer = http.createServer(async (req, res) => {
    try {
      if (req.headers.authorization !== `Bearer ${authToken}`) {
        return sendText(res, 401, "Unauthorized");
      }
      const url = new URL(req.url ?? "/", "http://127.0.0.1");
      if (url.pathname === "/health") {
        return sendJson(res, 200, {
          ok: true,
          kind: "browser_startup_health",
          appUrl,
          readOnlyGuard,
          startup: startupReport,
        });
      }
      if (url.pathname === "/shutdown" && req.method === "POST") {
        setTimeout(() => void cleanup(0), 100);
        return sendJson(res, 200, { ok: true, stopping: true });
      }
      if (url.pathname === "/cmd" && req.method === "POST") {
        let body;
        try {
          body = await readJsonBody(req);
        } catch (err) {
          return sendJson(res, 400, { ok: false, error: `invalid JSON body: ${String(err)}` });
        }
        const rt = runtimes.get(body.persona);
        if (!rt) return sendJson(res, 404, { ok: false, error: `unknown persona: ${body.persona}` });
        const cmdArgs = body.args ?? [];
        try {
          if (body.op === "screen") {
            const nn = cmdArgs[0] ?? "01";
            const out = await inspectScreen(rt, runsDir, nn);
            return sendText(res, 200, out);
          }
          if (body.op === "click") {
            const force = cmdArgs.includes("--force");
            const posArgs = cmdArgs.filter((a) => a !== "--force");
            const target = posArgs[0] ?? "";
            let x;
            let y;
            let label = "";
            let expectedName = null;
            if (target.startsWith("@e")) {
              const info = rt.refs.get(target);
              if (!info) return sendJson(res, 400, { ok: false, error: `unknown ref ${target}; run screen first` });
              x = info.cx;
              y = info.cy;
              label = `${target} "${info.name}"`;
              expectedName = info.name;
            } else {
              x = Number(posArgs[0]);
              y = Number(posArgs[1]);
              label = `(${x},${y})`;
            }
            if (!Number.isFinite(x) || !Number.isFinite(y)) {
              return sendJson(res, 400, { ok: false, error: "click needs @eN or X Y [--force]" });
            }
            const hitCheck = await rt.page.evaluate(({ px, py, expName }) => {
              const hit = document.elementFromPoint(px, py);
              if (!hit) return { hitDesc: "hit=none", occluded: Boolean(expName) };
              const clickable = hit.closest('a[href],button,input,textarea,select,[role="button"],[role="link"],[role="tab"],[role="switch"],[role="checkbox"],[role="radio"],[role="menuitem"],[role="option"],summary') || hit;
              const txt = (clickable.getAttribute("aria-label") || clickable.innerText || clickable.textContent || "").replace(/\s+/g, " ").trim().slice(0, 70);
              const occluded = Boolean(expName && txt && !txt.includes(expName.slice(0, 20)) && !expName.includes(txt.slice(0, 20)));
              return { hitDesc: `hit=${clickable.tagName.toLowerCase()}[role=${clickable.getAttribute("role") || "-"}] "${txt.slice(0, 40)}"`, occluded };
            }, { px: x, py: y, expName: expectedName });
            if (hitCheck.occluded && !force) {
              return sendText(res, 409, `OCCLUDED_CLICK aborted on ${label} at (${x},${y}) | ${hitCheck.hitDesc} (re-run screen or pass --force)\n`);
            }
            await noteInput(rt);
            await rt.page.mouse.click(x, y);
            await rt.page.waitForTimeout(SETTLE_MS);
            return sendText(res, 200, `clicked ${label} at (${x},${y}) | ${hitCheck.hitDesc} | url=${rt.page.url()}\n`);
          }
          if (body.op === "fill") {
            const target = cmdArgs[0] ?? "";
            const text = cmdArgs.slice(1).join(" ");
            const info = rt.refs.get(target);
            if (!info) return sendJson(res, 400, { ok: false, error: `unknown ref ${target}; run screen first` });

            if (info.tag === "select") {
              const stamp = await stampInput(rt);
              const selected = await rt.page.evaluate(({ px, py, val }) => {
                const el = document.elementFromPoint(px, py)?.closest("select");
                if (!el) return { ok: false, reason: "select_not_at_point" };
                const match = Array.from(el.options).find((o) => o.value === val || o.text.trim() === val);
                if (!match) return { ok: false, reason: `option_not_found: ${val}` };
                el.value = match.value;
                el.dispatchEvent(new Event("input", { bubbles: true }));
                el.dispatchEvent(new Event("change", { bubbles: true }));
                return { ok: true, value: el.value, text: match.text.trim() };
              }, { px: info.cx, py: info.cy, val: text });
              if (!selected.ok) return sendJson(res, 409, { ok: false, error: selected.reason });
              recordInput(rt, stamp);
              await rt.page.waitForTimeout(SETTLE_MS);
              return sendText(res, 200, `selected ${target} -> "${selected.text}" (value=${selected.value})\n`);
            }

            await noteInput(rt);
            await rt.page.mouse.click(info.cx, info.cy);
            await rt.page.waitForTimeout(150);
            const focusCheck = await rt.page.evaluate(() => {
              const active = document.activeElement;
              const isEditable =
                active instanceof HTMLInputElement ||
                active instanceof HTMLTextAreaElement ||
                (active instanceof HTMLElement && active.isContentEditable);
              return { isEditable, tag: active?.tagName?.toLowerCase() ?? "none" };
            });
            if (!focusCheck.isEditable) {
              return sendJson(res, 409, {
                ok: false,
                error: `fill focus failed on ${target} (activeElement=${focusCheck.tag}); re-run screen to check occlusion`,
              });
            }
            await noteInput(rt);
            await rt.page.keyboard.press(process.platform === "darwin" ? "Meta+A" : "Control+A");
            await rt.page.keyboard.press("Backspace");
            if (text.length > 0) await rt.page.keyboard.insertText(text);
            await rt.page.waitForTimeout(250);
            const readback = await rt.page.evaluate(() => {
              const active = document.activeElement;
              if (active instanceof HTMLInputElement || active instanceof HTMLTextAreaElement) {
                return active.value.length;
              }
              return (active?.textContent || "").length;
            });
            return sendText(res, 200, `filled ${target} "${info.name}" (sent=${text.length}, readback_len=${readback})\n`);
          }
          if (body.op === "press") {
            const key = cmdArgs[0] ?? "Enter";
            await noteInput(rt);
            await rt.page.keyboard.press(key);
            await rt.page.waitForTimeout(300);
            return sendText(res, 200, `pressed ${key} | url=${rt.page.url()}\n`);
          }
          if (body.op === "scroll") {
            const dir = cmdArgs[0] ?? "down";
            const ref = cmdArgs[1];
            const refInfo = ref && ref.startsWith("@e") ? rt.refs.get(ref) : null;
            if (ref && ref.startsWith("@e") && !refInfo) {
              return sendJson(res, 400, { ok: false, error: `unknown ref ${ref}; run screen first` });
            }
            const resScroll = await rt.page.evaluate(
              ({ direction, targetPt }) => {
                const vw = window.innerWidth;
                const vh = window.innerHeight;
                const isHoriz = direction === "left" || direction === "right";
                const delta = isHoriz
                  ? Math.round(vw * 0.65) * (direction === "right" ? 1 : -1)
                  : Math.round(vh * 0.65) * (direction === "down" ? 1 : -1);

                let scroller = null;
                if (targetPt) {
                  let el = document.elementFromPoint(targetPt.cx, targetPt.cy);
                  while (el && el !== document.body) {
                    const st = getComputedStyle(el);
                    if (isHoriz && el.scrollWidth > el.clientWidth + 4 && /(auto|scroll)/.test(st.overflowX)) {
                      scroller = el;
                      break;
                    }
                    if (!isHoriz && el.scrollHeight > el.clientHeight + 4 && /(auto|scroll)/.test(st.overflowY)) {
                      scroller = el;
                      break;
                    }
                    el = el.parentElement;
                  }
                  if (!scroller) {
                    return { error: "NO_SCROLLABLE_ANCESTOR" };
                  }
                }
                if (!scroller) {
                  const all = Array.from(document.querySelectorAll("*")).filter((el) => {
                    const st = getComputedStyle(el);
                    return isHoriz
                      ? el.scrollWidth > el.clientWidth + 10 && /(auto|scroll)/.test(st.overflowX)
                      : el.scrollHeight > el.clientHeight + 10 && /(auto|scroll)/.test(st.overflowY);
                  });
                  scroller = all.sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0] ?? null;
                }
                if (scroller) {
                  const before = isHoriz ? scroller.scrollLeft : scroller.scrollTop;
                  if (isHoriz) scroller.scrollBy(delta, 0);
                  else scroller.scrollBy(0, delta);
                  const after = isHoriz ? scroller.scrollLeft : scroller.scrollTop;
                  return { axis: isHoriz ? "x" : "y", before: Math.round(before), after: Math.round(after), moved: Math.round(after - before) };
                }
                const before = isHoriz ? window.scrollX : window.scrollY;
                window.scrollBy(isHoriz ? delta : 0, isHoriz ? 0 : delta);
                const after = isHoriz ? window.scrollX : window.scrollY;
                return { axis: isHoriz ? "x" : "y", before: Math.round(before), after: Math.round(after), moved: Math.round(after - before) };
              },
              { direction: dir, targetPt: refInfo ? { cx: refInfo.cx, cy: refInfo.cy } : null },
            );
            if (resScroll.error) {
              return sendJson(res, 409, { ok: false, error: `${resScroll.error} for ${ref}` });
            }
            await rt.page.waitForTimeout(300);
            return sendText(res, 200, `scrolled ${dir} (axis=${resScroll.axis} ${resScroll.before}->${resScroll.after}, delta=${resScroll.moved})\n`);
          }
          if (body.op === "goto") {
            const p = cmdArgs[0] ?? "/";
            const targetUrl = p.startsWith("http") ? p : `${appUrl}${p.startsWith("/") ? p : `/${p}`}`;
            if (readOnlyGuard && new URL(targetUrl).origin !== new URL(appUrl).origin) {
              return sendJson(res, 403, { ok: false, error: `cross-origin goto blocked in read-only mode: ${targetUrl}` });
            }
            const navRes = await rt.page.goto(targetUrl, { waitUntil: "domcontentloaded", timeout: rt.navTimeout });
            await settleAfterNav(rt);
            return sendText(res, 200, `navigated to ${rt.page.url()} (status=${navRes ? navRes.status() : "none"})\n`);
          }
          if (body.op === "back") {
            const navRes = await rt.page.goBack({ waitUntil: "domcontentloaded", timeout: rt.navTimeout });
            await settleAfterNav(rt);
            return sendText(res, 200, `went back -> ${rt.page.url()} (status=${navRes ? navRes.status() : "spa_or_none"})\n`);
          }
          if (body.op === "reload") {
            const navRes = await rt.page.reload({ waitUntil: "domcontentloaded", timeout: rt.navTimeout });
            await settleAfterNav(rt);
            return sendText(res, 200, `reloaded ${rt.page.url()} (status=${navRes ? navRes.status() : "none"})\n`);
          }
          if (body.op === "wait") {
            const ms = Math.min(5000, Math.max(50, Number(cmdArgs[0] ?? 500)));
            await rt.page.waitForTimeout(ms);
            return sendText(res, 200, `waited ${ms}ms\n`);
          }
          return sendJson(res, 400, { ok: false, error: `unknown op: ${body.op}` });
        } catch (err) {
          return sendJson(res, 500, { ok: false, error: String(err) });
        }
      }
      return sendText(res, 404, "not found");
    } catch (err) {
      if (!res.headersSent) sendJson(res, 500, { ok: false, error: String(err) });
    }
  });
  rawControlServer.requestTimeout = 120000;
  rawControlServer.keepAliveTimeout = 120000;
  controlServer = await listenLoopback(rawControlServer);

  writeFileSync(
    statePath,
    JSON.stringify(
      {
        pid: process.pid,
        controlUrl: `http://127.0.0.1:${controlServer.port}`,
        token: authToken,
        appUrl,
        readOnlyGuard,
        startup: startupReport,
      },
      null,
      2,
    ),
    { mode: 0o600 },
  );
  chmodSync(statePath, 0o600);
  console.log(`READY control=http://127.0.0.1:${controlServer.port} app=${appUrl} readOnlyGuard=${readOnlyGuard} personas=${personas.length}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
