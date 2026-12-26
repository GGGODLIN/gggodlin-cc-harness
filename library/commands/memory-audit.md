---
description: "Read-only ~/.claude/memory health audit (structure, clusters, dead paths, stale claims; appends ledger only). Use when /memory-audit or checking memory integrity. Do not use for editing/adding memories, rebuilding indexes, or promoting to wiki (/wiki-promote)."
---

<!-- 本檔在契約測試底下：commands/tests/memory-audit-contract.test.sh — 改動後跑 `bash ~/.claude/commands/tests/memory-audit-contract.test.sh` -->

# Memory Audit

診斷 `~/.claude/memory` 健康度（結構、cluster 指標、死路徑、冷條目、易腐宣稱與隔日 triage）；不修改或新增記憶檔、不 promote wiki。**除 append `.verification-ledger.jsonl` 與更新 `~/.claude/logs/memory-channel-settings-hooks.json` 外不動檔**，輸出結構化報告。

⚠️ **Multi-session safety**：跨 session 平行改 memory 是常態；永遠用 Bash / Read 讀**當下磁碟狀態**，**不依賴** CC session-start 注入的 `MEMORY.md` 快照。遇 mismatch 先確認是現況還是他席寫入中。

## 1. 取得 MEMORY_DIR 與動態 cluster 清單

```bash
# consolidated 大腦優先：autoMemoryDirectory（settings.local.json > settings.json）；否則退回 per-project scope
MEMORY_DIR=$(jq -r '.autoMemoryDirectory // empty' "$HOME/.claude/settings.json" "$HOME/.claude/settings.local.json" 2>/dev/null | grep . | tail -1)
MEMORY_DIR="${MEMORY_DIR/#\~/$HOME}"
if [[ -z "$MEMORY_DIR" ]]; then
  PROJECT_HASH=$(pwd | sed 's|^/|-|; s|/|-|g')
  MEMORY_DIR="$HOME/.claude/projects/$PROJECT_HASH/memory"
fi
[[ -d "$MEMORY_DIR" ]] || { echo "no memory dir ($MEMORY_DIR)"; exit 0; }
ls "$MEMORY_DIR"/_index_*.md 2>/dev/null   # 動態抓 cluster，不釘死名單
```

## 2. Audit 13 個維度

> 掃描範圍：root + `general/` + `work/` + `projects/`；`archive/` 與備份目錄一律不掃。

**每輪提「建議修法」前必先讀修復紀律正本**（歷史快照留日期不改寫、現在式改「日期＋觀察」或「去哪查」、索引只指路不寫現況值）：

```bash
R=$(sed -n '/^## 當場修邊界與修復紀律/,/^## Tier 3:/p' "$MEMORY_DIR/feedback_memory_cluster_maintenance.md" | sed '$d')
[ -n "$R" ] && printf '%s\n' "$R" || echo "REPAIR-RULES-UNAVAILABLE（規則段標題改名或檔案缺失；仍照常提修法，報告標記本輪未讀到規則段）"
```

**`[[slug]]` 四路解析規則（全維度適用，含 I 維度抽驗）** — 判任何 `[[slug]]` 為 broken 前，**必依序試完四路，任一命中即 VALID**：
1. `~/.claude/wiki/<slug>.md` 存在（wiki entity）
2. memory 樹任一檔 frontmatter `name: <slug>`（memory 互引）
3. memory 樹（含 `general/`、`work/`、`projects/`）存在檔名 `<slug>.md`
4. 帶 `#anchor` 者先 strip `#anchor` 再重跑 1–3

```bash
s="${s%%#*}"
[ -f ~/.claude/wiki/"$s".md ] \
  || grep -rql "^name: $s\$" ~/.claude/memory/ \
  || [ -n "$(find ~/.claude/memory -name "$s.md" -print -quit)" ] \
  && echo VALID || echo BROKEN
```

**四路皆不中也不報 broken 的豁免項**：
- **inline code / fenced code block 內的 `[[...]]`**（掃描前先剝除）
- **bash `[[ ]]` 測試語法**：slug 含空白、`$`, `==` 或以 `-` 開頭
- **schema 範本佔位符**：`another-entity` / `other-entity` / `wiki-entity` / `wiki-link` / `entry` / `link` / `name` / `X` / 含 `<>`
- **skill／rules 名稱**：指向 `~/.claude/skills/` 或 `~/.claude/rules/`（如 `[[brainstorm]]` / `[[to-spec]]` / `[[to-tickets]]` / `[[implement]]` / `[[dispatch-and-verify]]`）

### A. Size + lines vs CC 25 KB / 200 lines hard limit

```bash
size=$(wc -c < "$MEMORY_DIR/MEMORY.md")
lines=$(wc -l < "$MEMORY_DIR/MEMORY.md")
entries=$(grep -c '^- \[' "$MEMORY_DIR/MEMORY.md")
cd "$MEMORY_DIR"
for idx in general/_INDEX.md work/_INDEX.md projects/_INDEX.md; do
  printf '%s\t%s bytes / %s lines\n' "$idx" "$(wc -c < "$idx")" "$(wc -l < "$idx")"
done
```

判定：❌ `size >= 25000` 或 `lines >= 200`（需 trim）；⚠️ `size >= 22500` (90%)；✅ 其他。分域 `_INDEX.md` 無 hard limit，純資訊列示不進 ❌/⚠️。

### B. 結構 check

檢查 `MEMORY.md` 含 4 主段＋2 子段（`### Cluster indexes` 與 `### Standalone reference` 皆須位於 `## Reference` 段內；不含已移除的 `## Project`）且 4 個分域 drill 目標存在：

```bash
cd "$MEMORY_DIR"
for h in '## 分域路由' '## User' '## Feedback' '## Reference' '### Cluster indexes' '### Standalone reference'; do
  grep -q "^$h" MEMORY.md || echo "MISSING SECTION: $h"
done
for t in _index_personal_projects.md general/_INDEX.md work/_INDEX.md projects/_INDEX.md; do
  [ -e "$t" ] || echo "MISSING DRILL TARGET: $t"
done
```

判定：❌ 任一有輸出 / ✅ 皆無輸出。

### C. Cluster integrity（僅 root `_index_*.md`）

檢查：(1) frontmatter／正文宣告數 vs `## Entries` 實際條數；(2) entry 指向的檔案存在。分域 `_INDEX.md` 交 L 維度。

**強制跑 bash 並貼實際數字，禁 LLM 目測**；只算 `## Entries` 到下一個 `##` 之間、符合 `^- (❌ |⏸ |✅ )?\[.+\]\([^)]+\.md(#[^)]*)?\)` 的行（含 `#anchor` 與狀態前綴）。`## Cross-reference`／`## Deep research 報告`／`## Background`／`## Maintenance` 等非 `## Entries` 段的 link 一律不算；宣告數同時吃 `(N entries)` 與 `name: <slug>-N-entries`，兩者皆無則跳過機械比對，改以 `MEMORY.md` pointer 文字人工核對。

```bash
cd "$MEMORY_DIR"
for idx in _index_*.md; do
  declared=$(grep -oE '\([0-9]+ entries\)' "$idx" | head -1 | grep -oE '[0-9]+')
  [ -z "$declared" ] && declared=$(grep -oE '^name: .*-[0-9]+-entries$' "$idx" | head -1 | grep -oE '[0-9]+-entries' | grep -oE '^[0-9]+')
  [ -z "$declared" ] && continue
  actual=$(awk '
    /^## Entries/ {in_e=1; next}
    /^## / && in_e {in_e=0}
    in_e && /^- (❌ |⏸ |✅ )?\[.+\]\([^)]+\.md(#[^)]*)?\)/ {n++}
    END {print n+0}
  ' "$idx")
  if [ "$declared" != "$actual" ]; then
    echo "COUNT MISMATCH: $idx declared=$declared actual=$actual"
  fi
done
```

判定：❌ count mismatch 或 broken link / ✅ 其他。

### D. Orphan + double-ref（僅 root）

- `all_topics` = root `*.md` 排除 `MEMORY.md`、`_index_*`、`_orphan_registry.md`。
- `ref` = `MEMORY.md`＋`_index_*.md` 的 Markdown `(file.md)`（strip `#anchor`，regex 用 `[^() ]` 以涵蓋中文檔名）∪ wiki `[[name]]`（轉 `name.md`）∪ `_orphan_registry.md` 表格 `| \`file.md\``（intentional orphans）。
- **死 link 只認 Markdown `(file.md)` 或 wiki `[[name]]`**，絕不從散文純文字抓 `CLAUDE.md`／`SKILL.md`／`MEMORY.md`。
- **Double-ref** = 同時出現在 `MEMORY.md` standalone（排除 `_index_*`）與任一 `_index_*.md`。
- **強制跑下方 bash，有輸出才進 ❌，禁 LLM 目測**：

```bash
cd "$MEMORY_DIR"
ref=$( {
        grep -hoE '\([^() ]+\.md(#[^)]*)?\)' MEMORY.md _index_*.md 2>/dev/null \
          | sed -E 's/^\(//; s/\)$//; s/#.*$//';
        grep -hoE '\[\[[^][]+\]\]' MEMORY.md _index_*.md 2>/dev/null \
          | sed -E 's/^\[\[//; s/\]\]$//' | sed 's/$/.md/';
        grep -hoE '^\| `[^`]+\.md`' _orphan_registry.md 2>/dev/null \
          | sed -E 's/^\| `//; s/`$//';
      } | sort -u )
echo "--- Unregistered orphan ---"
ls *.md | grep -vE '^(MEMORY|_index_.*|_orphan_registry)\.md$' | sort -u | while read -r f; do
  printf '%s\n' "$ref" | grep -qxF "$f" || echo "UNREGISTERED ORPHAN: $f"
done
echo "--- Double-ref（同時在 MEMORY.md standalone + cluster index）---"
memref=$(grep -hoE '\([^() ]+\.md(#[^)]*)?\)' MEMORY.md | sed -E 's/^\(//; s/\)$//; s/#.*$//' | grep -vE '^_index_' | sort -u)
cluref=$(grep -hoE '\([^() ]+\.md(#[^)]*)?\)' _index_*.md | sed -E 's/^\(//; s/\)$//; s/#.*$//' | sort -u)
printf '%s\n' "$memref" | while read -r f; do
  [ -n "$f" ] && printf '%s\n' "$cluref" | grep -qxF "$f" && echo "DOUBLE-REF: $f"
done
```

判定：❌ `Unregistered orphan` 非 0（加進 cluster／`MEMORY.md`／刪檔／確定故意 prune 則 append 到 `_orphan_registry.md`）或 `Double-ref` 非 0；⚠️ `Intentional orphan`（目前無其他引用且命中 `_orphan_registry.md`）非 0（標 registry hit）；✅ 兩者皆 0。分域孤兒由 L 維度覆蓋。

### E. Cluster pointer alignment（僅 root）

比對 dir 內 `_index_*.md` 與 `MEMORY.md` pointer 集合（**`### Cluster indexes` ∪ `## 分域路由` 兩段內的 `_index_*` link**）。分域 `_INDEX.md` 走 L 維度。
判定：❌ 任一側多出或缺少 / ✅ 完全對齊。

### F. Cluster maturity（僅 root，read-only suggestion）

對每個 `_index_*.md` 取 entry 數、成員 working tree 最舊與最新 mtime（`stat -f %Sm -t %F`）、最近 git commit（若可用）並做 **Wiki coverage cross-check**：
1. 依 cluster link target 抓 `MEMORY.md` 完整 pointer 行第一個 `→` 後文字，抽出**每一個** `[[slug]]` 驗 `~/.claude/wiki/<slug>.md`（不要假設只有一個 link、不要求尾詞 `wiki`；`→ [[a]] + [[b]] wiki` 與 `→ 已併入 [[c]]` 皆合法）。
2. 任一 wiki 存在 → 列 `mature & wiki-covered`（列出**所有**命中 slug），**不列** `/wiki-promote` 候選。
3. pointer 無可用 wiki 檔時，再以 2–3 個 canonical term 搜 wiki 並讀候選判 coverage。pointer 有 slug 但無檔 → ⚠️ stale pointer（建議補建 wiki 或更新 pointer）；兩者皆無才是 promote 候選。

完成判準：每個 `mature & promotable` 必附 `pointer wiki hits=0` 與內容搜尋結果；任一現存 wiki hit 必改列 `mature & wiki-covered`。

分類標籤（純 ⚠️ suggestion，不算 ❌）：
- **mature & promotable**：`>= 3 entries` ＋最新 mtime `> 7 天前`＋偏 entity-centric＋無 wiki → 提示考慮 `/wiki-promote`。
- **mature & wiki-covered**：同上但已有 wiki → 列 slug＋`last_updated`；若新增 entry mtime > wiki `last_updated`，**先依序檢查三個凍結標記＋一道內容閘**：
  1. cluster frontmatter 有 `wiki_correspondence: none-*` → 不列 refresh 落差戶、不計落差天數，一行註明 marker 原因。
  2. wiki frontmatter 有 `graduated_to:` → 已畢業不提示 refresh；改核對對應 rule 檔是否落後，落後才提示同步 rule。
  3. wiki 內文帶 SUPERSEDED / tombstone / Archived → 不提示 refresh，一行註明接替處。
  4. **強制內容閘**：`_index_*.md` 自身 mtime 不算實質變動；(a) 找出 wiki `last_updated` 之後變動的**成員檔**；(b) 抽核心主張 grep 對應 wiki entity。搜得到 → 不提示、不計入 refresh 落差戶，一行註明已吸收（成員 X 的 Y 在 entity §Z）；查不動 → 照提示並標「未驗內容」。皆無且過閘才提示「考慮 wiki refresh」。
- **活躍**：最新 mtime `< 7 天`（繼續演進）。
- **太薄**：`< 3 entries`（觀察 dissolve 或等累積）。

### G. Standalone clustering opportunities（純 ⚠️ suggestion）

掃 `### Standalone reference` 的 filename + description，同 keyword／topic 累積 ≥3 條（且不在既有 cluster）→ 提示考慮建新 cluster。

### H. 死路徑引用偵測（verify-on-schedule）

只掃自有活工具路徑前綴（含 `general/`、`work/`、`projects/`；`archive/` 不掃），**固定原樣交 `/bin/bash` 執行**：

```bash
/bin/bash -s -- "$MEMORY_DIR" <<'BASH'
MEMORY_DIR="$1"
PATH_RE='~/(\.claude/(scripts|hooks|workflows|commands|skills|rules)|Desktop/projects|code/social-info)/[A-Za-z0-9._/+*?-]+'
cd "$MEMORY_DIR"
{ find . -maxdepth 1 -name '*.md' -print0; find general work projects -name '*.md' -print0; } \
| xargs -0 /usr/bin/grep -HnoE "$PATH_RE" 2>/dev/null \
| awk -F: '{f=$1; n=$2; p=$0; sub(/^[^:]+:[0-9]+:/, "", p); print f"\t"n"\t"p}' \
| /usr/bin/grep -vE 'YYYY|MM-DD|/[XY]\.|/[XY]/|\.\.\.|\.bak|-$|/-' \
| sort -u \
| while IFS=$'\t' read -r f n p; do
    raw_p="$p"
    p="${p%[.,)）。、:/]}"; exp="${p/#\~/$HOME}"
    if [[ "$exp" == *[\*\?]* ]]; then
      compgen -G "$exp" >/dev/null && continue
    else
      [ -e "$exp" ] && continue
    fi
    source_line=$(/usr/bin/sed -n "${n}p" "$f")
    source_segment=$(printf '%s\n' "$source_line" | /usr/bin/python3 -c 'import re, sys; p, pattern=sys.argv[1:]; line=sys.stdin.read(); matches=list(re.finditer(pattern, line)); current=next((m for m in matches if m.group(0) == p), None); start=max((line.rfind(sep, 0, current.start()) for sep in ",，;；:：。！？"), default=-1)+1 if current else 0; following=next((m.start() for m in matches if current and m.start() > current.start()), len(line)); print(line[start:following] if current else "")' "$raw_p" "$PATH_RE")
    if printf '%s\n' "$source_line" | /usr/bin/grep -q '^[[:space:]]*>[[:space:]]*更正行 ' || printf '%s\n' "$source_segment" | /usr/bin/grep -qE '已.{0,40}(刪除|移除|退役|結案)|現已不存在|歷史(記錄|紀錄|實例)|示意|若存在'; then
      printf "SELF_NOTE  %-51s ← %s:%s\n" "$p" "$f" "$n"
      continue
    fi
    printf "DEAD       %-51s ← %s:%s\n" "$p" "$f" "$n"
  done | sort -u
BASH
```

- **候選來源約束**：只認 stdout `DEAD` 行為原始候選；`SELF_NOTE` 已確定性 suppress，不得進 ledger cross-check 或 suggestion；不得另寫 regex 或把已排除項（`/X.`、`.bak`、行尾 `-`、glob 截斷）加回；glob 經 `compgen -G` 命中任一現存檔即有效。
- **ledger cross-check**：以完整 `DEAD path ← file:line` 逐條 grep `~/code/social-info/reports/local-analysis/pending-actions.jsonl` 中「死路徑 triage」`status=done` 條目 note，僅在 note 明記該路徑（或其所屬批次）的 triage 結論（修 / 留・已註記）時才 ledger suppress（只報計數與 ledger 日期）。
- **完成判準**：報告必分列 `SELF_NOTE`、`DEAD`、ledger suppress、新死路徑四數且 `新死路徑 = DEAD - ledger suppress`，各條可對回 stdout；對不上就標 H 執行失敗、不輸出建議。
- **判定**：剩餘新死路徑為純 ⚠️ suggestion（活工具搬家→修；歷史快照／示意路徑→留）。

**H-2 接線檢查（wired-but-missing / present-but-unwired）** — 固定跑 deterministic helper，只認其 stdout：

```bash
W_CHECK="$HOME/.claude/scripts/memory-wired-audit.sh"
[ -x "$W_CHECK" ] || { echo "WIRED-CHECK-UNAVAILABLE"; exit 1; }
OUT=$(mktemp -t wired); "$W_CHECK" > "$OUT"; RC=$?
[ "$RC" -eq 0 ] && { awk '{print $1}' "$OUT" | sort | uniq -c; grep -v '^OK ' "$OUT"; } || echo "WIRED-CHECK-UNAVAILABLE"
```

- stdout 格式 `<STATE> <ref> ← <file>:<line>`（`MISSING` / `UNWIRED` / `OK`）。`OK` 不進 context；`MISSING` 與 H 重疊只報計數；**只把 `UNWIRED` 當候選**，按 `<ref>` 去重（附全部出處），過與 DEAD 相同的 ledger cross-check，**每輪最多讀 10 條上下文**，其餘下輪。
- 逐條讀上下文：當現行機制 → 列 ⚠️＋建議修法；純歷史敘述 → 報告記一行、**不寫 ledger**（避免行級判定凍結整檔的 I/K 驗收）。
- 含 `WIRED-CHECK-UNAVAILABLE` 或非零退出 → 報告寫「接線檢查：本輪未查（helper 不可用）」，**不得寫 0 條**。
- 完成判準：原始三態取 helper stdout，去重、ledger suppress、判歷史、本輪已讀與新候選五數取逐條對帳結果（不靠目測）；新候選列 `<UNWIRED ref ← file:line + 證據與建議修法>`。

### I. 被讀取記憶驗證（demand-driven verify）

**Step 1 — 抽過去 24h 被讀取的 topic file**（必保留末尾 `[ -e ... ]` 存在性過濾，防散文幽靈檔名吃光名額；散文提及實檔偏高為已知可接受限制）：

```bash
cd "$HOME/.claude/projects"
find . -name '*.jsonl' -not -path '*/subagents/*' -newermt "$(date -v-24H '+%Y-%m-%d %H:%M:%S')" -print0 \
| xargs -0 /usr/bin/grep -hoE '[A-Za-z0-9_/.-]*\.claude/memory/[A-Za-z0-9_./-]+\.md' 2>/dev/null \
| sed 's|.*\.claude/memory/||' \
| /usr/bin/grep -vE '^(MEMORY\.md|_index_|_orphan_registry)' \
| sort | uniq -c | sort -rn \
| while read -r n f; do [ -e "$HOME/.claude/memory/$f" ] && printf '%7d %s\n' "$n" "$f"; done
```

**Step 2 — 對照 `$MEMORY_DIR/.verification-ledger.jsonl` 挑最多 3 條**（按讀取次數降序）：
- 每行 schema：`{"file":"<name>.md","entry_type":"leaf | index","verified_at":"YYYY-MM-DD","verdict":"ok | stale | skip","rechecked_at":"YYYY-MM-DD (optional)","note":"<一句話>"}`。`leaf` = topic 檔、`index` = `_index_*.md` cluster pointer；新 entry 必填 `entry_type`（舊缺欄預設 `leaf`），報告分開算 `leaf` vs `index` verify rate。verdict 由 `stale` 轉 `ok`（或反向）時填 `rechecked_at`。
- 資格：從未驗過，或最新 `verified_at`／`rechecked_at`（取較新者）距今 >7 天。
- **`skip` 不重驗（I/K 共用）**：最新 `verdict=skip` 且 `verified_at >= 2026-09-25`、檔案 mtime 不晚於該日則排除（2026-09-25 前舊 `skip` 不排除；檔案事後被改即重獲資格）。只對整檔為「有日期的歷史快照」或規範類記 `skip` 並於 `note` 寫明原因；H-2／M 行級判定不寫 ledger。

**Step 3 — 驗證**：讀檔查全部路徑（`test -e`）、設定／機制（grep `settings.json` 等 config）、版本與現況（不能便宜查就標「無法驗證」、不猜）。

**Step 4 — append ledger**（只 append 不改舊行，全 ok 也記）。`stale` 進 ⚠️ 附矛盾證據、**不自動改檔**；全 ok 或無候選 → ✅ 一行帶過。

### J. Cold entry 偵測（neglect-driven）

**Step 1 — 抽過去 30 天 hit=0 的 leaf file**（含分域子目錄，排 `_INDEX.md`／結構檔／`archive/`）：

```bash
cd "$MEMORY_DIR"
{ ls *.md; find general work projects -name '*.md'; } \
| /usr/bin/grep -vE '(^|/)(MEMORY|_index_.*|_orphan_registry|_INDEX)\.md$' > /tmp/memory-leaf-files.txt

CUTOFF=$(date -v-30d '+%Y-%m-%d %H:%M:%S')
find ~/.claude/projects -name '*.jsonl' -not -path '*/subagents/*' -newermt "$CUTOFF" -print0 2>/dev/null \
| xargs -0 /usr/bin/grep -hoE '\.claude/memory/[A-Za-z0-9_./-]+\.md' 2>/dev/null \
| sed 's|.*\.claude/memory/||' \
| /usr/bin/grep -vE '^(MEMORY\.md|_index_|_orphan_registry)' \
| sort | uniq -c | sort -rn > /tmp/memory-hits-30d.txt

comm -23 <(sort /tmp/memory-leaf-files.txt) <(awk '{print $2}' /tmp/memory-hits-30d.txt | sort) > /tmp/memory-cold.txt
```

**Step 2 — mtime 三層分類**（mtime ≤30 天跳過；`>30 天`=可疑觀察、`>60 天`=冷死 review 候選、`>180 天`=化石強烈建議 demote／砍／promote）：

```bash
NOW=$(date +%s)
while read -r f; do
  mtime=$(stat -f %m "$MEMORY_DIR/$f" 2>/dev/null)
  [ -z "$mtime" ] && continue
  age_d=$(( (NOW - mtime) / 86400 ))
  if [ $age_d -gt 180 ]; then tier="化石"
  elif [ $age_d -gt 60 ]; then tier="冷死"
  elif [ $age_d -gt 30 ]; then tier="可疑"
  else continue
  fi
  printf "%s\t%d天\t%s\n" "$tier" "$age_d" "$f"
done < /tmp/memory-cold.txt | sort
```

**Step 3 — 命名 pattern（不論 mtime）**：`deprecated` / `retired` / `removed` / `obsolete` / `pivot` / `pending` / `in_progress` / `_incident_` / 兩月以上 `YYYY_MM_DD`：

```bash
grep -iE '(deprecated|retired|removed|obsolete|pivot|pending|in_progress|_incident_)' /tmp/memory-cold.txt
```

與 D（unregistered orphan）、F（mature wiki-promotable）去重，僅「單純冷死＋無對應流程」進 J demote 候選。

**報告門檻**：掃描與三層統計照跑，但**僅當「化石 ≥1」或「命名 pattern 命中且非結案敘事（標題／內文未自述事件已結束，如 trial 收案／否決結論／已移除紀錄）」**才列 ⚠️ suggestion（達門檻時列「可疑 X / 冷死 Y / 化石 Z」與命名候選，化石與 pattern 同時命中者標強訊號）；皆無則只出一行統計「冷 X/Y（Z%）、化石 0、pattern 命中 N 條皆結案敘事」，不進推薦 actions。完成接 K。

### K. 易腐宣稱驗證（perishable-claim weekly sweep）

兼任 `~/.claude/hooks/memory-ripple.sh` 漏網偵測器：抓到 stale 時，反查 `~/.claude/logs/memory-ripple-audit.jsonl` 確認寫入當下 hook 是否 fire 並記 miss 計數。

- **Step 0 — 週二 gate**：`[ "$(date +%u)" = "2" ]` 不成立 → 寫一行「K: skipped（非週二）」接 L。使用者手動點名跑 K → 忽略 gate。
- **Step 1 — shortlist**：

```bash
cd "$MEMORY_DIR"
grep -rln -iE "訂閱|退訂|付費|包月|flat-rate|free tier|quota|額度|限額|trial|試用|觀察期|OPEN|未 ship|未 merge|pending|每月|monthly|已 deploy|已裝|launchd|排程|還在|仍在" \
  *.md general/*.md work/**/*.md projects/**/*.md 2>/dev/null | grep -vE '(^|/)(_index_|_INDEX)'
```

- **Step 2 — 兩段挑選（最多 5 條）**：
  1. 資格：從未驗過或最新 `verified_at` >30 天；排除符合 I 維度條件的 `skip` 檔。
  2. **只看 frontmatter `description`（`grep -m1 "^description:"`）與檔名排序，不開內文**：把主要現在式宣稱分「**操作型**（若相反會改變某個操作，如閘門／hook／前置步驟／排程）」排前、「**描述型**（星數／版本號／實作語言）」排後；同型內 `MEMORY.md`／`_index_*.md` 有 pointer 者優先。取前 5 條。
- **Step 3 — 驗證階梯**（由便宜到貴，能驗就驗、驗到哪層記哪層）：(1) `test -e` (2) `command -v`／`ls ~/.claude/plugins/cache/` (3) `launchctl list | grep -i` (4) grep `settings.json`／config (5) trial：先 grep `~/Desktop/projects/.claude/trials/active.md` H2，完全沒有索引欄位的 legacy H2 直接讀原段；新格式核對 `started`/`status`/`detail` 並按需查 `trials/active/` detail 長段與前兩行 `detail-key`/`detail-title`（索引部分缺欄或 detail 指針無檔報 `detail-missing`，身分不符報 `detail-mismatch`），最後對 `archived.md` (6) work repo：`git -C <repo> fetch origin` 後查 `git log origin/<default>` (7) 外部狀態搆不到 → 不猜，擬問句給使用者。
- **Step 4 — append `.verification-ledger.jsonl`**（全 ok 也記；遇有日期的歷史快照或規範類記 `skip` 附原因）。
- **Step 5 — 輸出**：stale 附證據進 ⚠️（不改檔）；需問使用者者彙整問題表（條目 / 宣稱 / 擬問句，local-analysis 時進 channel summary）；固定附排序指標 `K 操作型比例：<操作型條數>/<本輪實驗條數>，其中 contradicted <n>`。判定：⚠️ suggestion。

### L. 分域 `_INDEX` 對帳

覆蓋 `general/`、`work/<proj>/`、`projects/<proj>/` 之 `_INDEX.md` 存在性、檔案雙向對帳、頂層 router（`work/_INDEX.md`、`projects/_INDEX.md`）對帳。

```bash
L_CHECK="$HOME/.claude/scripts/memory-index-audit.sh"
[ -x "$L_CHECK" ] || { echo "L EXECUTION FAILED: missing $L_CHECK"; exit 1; }
"$L_CHECK" "$MEMORY_DIR"
```

只接受此 deterministic helper 的 stdout；**不得改寫成 Python**、另組 regex，或把 `[[slug]]` 當同目錄 `<slug>.md` 檢查（違反四路解析）。helper 缺失或失敗 → 標 L 執行失敗、不出修檔建議。完成判準：`LISTED-BUT-MISSING` 僅含同目錄相對 Markdown target（不含跨目錄與 `[[...]]`）。

判定：❌ `MISSING _INDEX` / `UNLISTED`（分域無 `_orphan_registry`，一律 must-fix）/ `LISTED-BUT-MISSING` / `ROUTER MISSING` / `ROUTER DEAD LINK` 任一有輸出 / ✅ 全無輸出。

### M. 隔日 triage 候選（ripple audit log ＋ settings hooks 段 diff）

**只列候選與建議修法，不改任何記憶檔**。狀態檔（`~/.claude/logs/`）：
- `memory-channel-state.json`（**任何模式皆唯讀**）：`{"last_ripple_ts":"..."}`——**唯一寫入者是 `memory-ripple`** 通道的 `commit-cursor`，本 command（含 `local-analysis` 與手動 `/memory-audit`）絕不寫入或經 `deferred_writeback` 推進 `last_ripple_ts`；缺檔則以 `2026-09-25T00:00:00+0800` 計積壓且不自建。
- `memory-channel-settings-hooks.json`（M-2 維護，**僅在報告成功寫出且 settings 讀取有效後**用 Write 更新）：`{"identifiers":[...]}`；缺檔視為首輪。

**M-1 ripple log 積壓**（`~/.claude/logs/memory-ripple-audit.jsonl`）：

```bash
STATE="$HOME/.claude/logs/memory-channel-state.json"
LOG="$HOME/.claude/logs/memory-ripple-audit.jsonl"
SINCE=$(jq -r '.last_ripple_ts // "2026-09-25T00:00:00+0800"' "$STATE" 2>/dev/null); SINCE=${SINCE:-2026-09-25T00:00:00+0800}
PENDING=$(mktemp -t ripple-pending)
jq -cR --arg since "$SINCE" 'fromjson? | select(.fired == true and (.ts // "") > $since) | [.ts, .file] | @tsv' -r "$LOG" 2>/dev/null | sort > "$PENDING"; echo "M-1 待處理清單: $PENDING"
```

- 報告先列三數：待處理事件數、不同檔數、最舊 ts（`>7 天` 列 ⚠️ 積壓）。log 缺檔或清單空 → 一行「M-1：無新 ripple 事件」（`fromjson?` 略過壞行）。
- 每日增量掃描已交獨立動態分批通道 `memory-ripple`（`~/.claude/workflows/memory-ripple-check.js`＋`memory-ripple-batches.py`），本 command 在 `local-analysis` 中**只報積壓計數與是否逾 7 天**，不掃檔、不推進 `last_ripple_ts`。
- 僅手動 `/memory-audit` 查單檔波及時，用共用詞界 BM25 規則取回兄弟檔（不另寫 grep）：

```bash
F=$(find "$MEMORY_DIR" -name "<file 欄的檔名>" -not -path '*/archive/*' | head -1)
bash "$HOME/.claude/hooks/memory-ripple.sh" --siblings "$F"
```

- 單檔排查：讀 `F` 找反轉前提，依 helper 原序取配額內最高分的 6 葉＋2 索引＝8 檔（先看葉檔再看索引），仍當現行機制 → 列 ⚠️（條目／證據／建議修法）；歷史敘述不列也不寫 ledger。超配額者附剩餘長尾數，全量清查改跑 `/deep-check`（`--siblings --with-scores`）。

**M-2 settings hooks 段 diff**（抽取每個 `.command` 字串內明寫的所有腳本檔名；純 inline shell 與直接呼二進位檔本身不另造識別字）：

```bash
SNAP="$HOME/.claude/logs/memory-channel-settings-hooks.json"
NOW=$(mktemp -t hooks-now); PREV=$(mktemp -t hooks-prev)
ids() {
  jq -e . "$1" > /dev/null 2>&1 || return 1
  jq -r '[.hooks // {} | .. | .command? // empty | strings] | .[]' "$1" \
    | grep -oE '[A-Za-z0-9._-]+\.(sh|py|mjs|js)([^A-Za-z0-9._-]|$)' | sed -E 's/[^A-Za-z0-9._-]$//' | sort -u
}
{ ids "$HOME/.claude/settings.json" || echo "M-2 UNAVAILABLE settings.json"; [ -f "$HOME/.claude/settings.local.json" ] && { ids "$HOME/.claude/settings.local.json" || echo "M-2 UNAVAILABLE settings.local.json"; }; } | sort -u > "$NOW"
if grep -q '^M-2 UNAVAILABLE' "$NOW"; then echo "M-2：本輪未查（settings 讀取失敗）"
elif [ -f "$SNAP" ]; then
  jq -r '.identifiers[]' "$SNAP" | sort -u > "$PREV"
  comm -23 "$PREV" "$NOW"
else
  echo "M-2: 首輪，建立快照、無 diff"
fi
```

- settings JSON 讀取失敗 → 寫「本輪未查」，**不得**全判拆線且不更新快照；無 `hooks` 段或缺 `settings.local.json` 視為空集合。
- 每個拆線識別字用兩字串搜尋（`command grep -rl -F --include='*.md' "<字串>" "$MEMORY_DIR" | grep -v '/archive/'`）：完整檔名，以及去副檔名與 `-wrapper`/`-gate`/`-nudge`/`-judge`/`-hook` 後的主幹（**主幹 <3 字元只用完整檔名**，如 `dcg` 3 字進、`if` 2 字不進）。命中 >30 檔只報計數；其餘逐檔判「當現行機制」才列 ⚠️、「已退役」不列；零命中記一行計數。
- 快照只存 `ids` 產生的識別字清單，不抄 hooks JSON；不擴及 hooks 目錄／launchd／commit。
- 判定：⚠️ suggestion；無候選 → ✅ 一行帶過。**dcg 重放驗收**：拆線 dcg wrapper 後 H-2 或 M-2 至少一路必命中提到 dcg 的記憶檔，否則明報維度失效。

## 3. Output 格式

固定分 ✅ / ⚠️ / ❌ 三層（無 ⚠️ 列 `(none)`；無 ❌ 整段跳過不列 `(none)`）：

```
=== Memory Audit Report ===
Memory dir: <MEMORY_DIR>
Audit time: <UTC timestamp>

✅ Healthy
  - Size: X.X KB / N lines (X% of limit) + 分域 _INDEX 尺寸
  - Cluster integrity: N/N OK
  - Unregistered orphan: 0 / Double-ref: 0
  - Cluster pointer alignment: N/N OK
  - 分域 _INDEX 對帳 (L): general + work/N + projects/N 全對齊

⚠️ Suggestions
  - Intentional orphans (registry hit, N 條): <filename + reason>
  - Cluster `<name>`: mature（≥7 天 stable, N entries）→ consider `/wiki-promote`（附 pointer wiki hits=0＋搜尋結果）
  - Standalone reference: keyword `<x>` 累積 N → consider new cluster
  - 死路徑 (H): SELF_NOTE N / DEAD N / ledger suppress N / 新死路徑 N（列出新 DEAD）
  - 接線檢查 (H-2): UNWIRED 去重 N / ledger suppress N / 歷史 N / 本輪讀 N / 新候選 N；候選列 `<UNWIRED ref ← file:line + 證據與建議修法>`（或「本輪未查（helper 不可用）」）
  - 被讀取驗證 (I): 驗 N 條（24h 被讀 M 條中 ledger 過期者，必先 append ledger）；stale: <file + 證據>（全 ok 一行）
  - Cold entry (J): 僅化石≥1或非結案命名 pattern 命中時列「可疑 X / 冷死 Y / 化石 Z」與命名候選（化石＋pattern 標強訊號）；否則一行統計
  - 易腐宣稱 (K, 週二): 驗 N 條（必先 append ledger）＋問題表＋`K 操作型比例：n/5，其中 contradicted m`（非週二一行 skipped）
  - 隔日 triage (M): M-1 積壓（事件/檔/最舊 ts，不寫 state.json）＋M-2 拆線識別字 N（候選 N 檔，每條 `<file + 證據 + 建議修法>`；首輪寫建立快照）
  (若無 suggestion 寫 "(none)")

❌ Must fix
  - 列出所有成功驗出且不合格的必修項（含 A 超限 / B 缺段或缺 drill 目標 / C count mismatch 或 broken link / D Unregistered orphan・Double-ref / E pointer 失齊 / L 輸出之 MISSING _INDEX・UNLISTED・LISTED-BUT-MISSING・ROUTER 缺列與死 link；helper 缺失或失敗僅標未查或執行失敗，不當修檔項）
  (若無 must-fix 跳過整段)
```

## 4. 不要做的事

- **除 append `.verification-ledger.jsonl`（I/K，不改舊行）與報告成功寫出且 settings 有效後更新 `memory-channel-settings-hooks.json`（M-2）外不動任何檔**；`memory-channel-state.json` 一律唯讀。
- **不改記憶檔、不替使用者拍板**：只列「條目＋證據＋建議修法」；digest 中經使用者拍板的修復，由 main session 執行並記 ledger。
- **不把 `_index_*` 當孤兒索引進 `MEMORY.md`**；不釘死 cluster 數量或名單（動態 `ls _index_*.md`）。
- **不依賴 CC inject 的 `MEMORY.md` snapshot**：永遠用 Bash / Read 讀磁碟現況。

## 5. 完成後

簡短 summary：`✅ N / ⚠️ N / ❌ N`。有 ❌ 提示手動修；僅 ⚠️ 交使用者決定；全 ✅ 報「memory 健康」。

## 6. Implementation hint

A–G／I–K 可用 Python 整合 unicode 與 frontmatter parsing；H 必逐字跑固定 `/bin/bash` pipeline，H-2 必呼 `memory-wired-audit.sh`，L 必呼 `memory-index-audit.sh`，M 兩段 bash 逐字跑。不得以 monolithic script 重寫 H／H-2／L／M 判定口徑。
