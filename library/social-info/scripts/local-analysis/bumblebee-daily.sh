#!/bin/bash
cd /
set -euo pipefail

PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:~/.local/bin"
export PATH

REPO_DIR="${BUMBLEBEE_REPO_DIR:-~/code/social-info}"
VENDOR_DIR="$REPO_DIR/vendor/bumblebee"
BIN="$VENDOR_DIR/bin/bumblebee"
CATALOG_REPO="$VENDOR_DIR/catalog"
CATALOG_DIR="$CATALOG_REPO/threat_intel"
ARCHIVE_DIR="$VENDOR_DIR/archive"
OUT_DIR="$REPO_DIR/reports/local-analysis"
LOG_DIR="$REPO_DIR/logs"

mkdir -p "$OUT_DIR" "$LOG_DIR" "$ARCHIVE_DIR"
DATE="${LOCAL_ANALYSIS_DATE:-$(date +%Y-%m-%d)}"
OUT="$OUT_DIR/$DATE-bumblebee.md"
LOG="$LOG_DIR/local-analysis-bumblebee-$DATE.log"
FINDINGS_FILE="$ARCHIVE_DIR/$DATE-findings.ndjson"

log() { echo "[$(date -u +%FT%TZ)] $*" | tee -a "$LOG"; }

log "═══ bumblebee daily-scan start ($DATE) ═══"

if [ ! -x "$BIN" ]; then
  log "ERROR: bumblebee binary missing at $BIN"
  exit 1
fi

# 1. Pull latest catalog (track origin/main; v0.2.0 supports schema 0.2.0)
PREV_HEAD="$(git -C "$CATALOG_REPO" rev-parse HEAD)"
NEW_HEAD="$PREV_HEAD"
UPSTREAM_HEAD=""
if git -C "$CATALOG_REPO" fetch --quiet origin main; then
  TARGET_HEAD="$(git -C "$CATALOG_REPO" rev-parse origin/main)"
  if [ "$PREV_HEAD" != "$TARGET_HEAD" ] || [ -n "$(git -C "$CATALOG_REPO" status --porcelain)" ]; then
    git -C "$CATALOG_REPO" checkout --detach --force --quiet origin/main
  fi
  NEW_HEAD="$(git -C "$CATALOG_REPO" rev-parse HEAD)"
  UPSTREAM_HEAD="$(git -C "$CATALOG_REPO" rev-parse --short origin/main)"
  if [ "$PREV_HEAD" != "$NEW_HEAD" ]; then
    log "catalog updated: $(echo $PREV_HEAD | cut -c1-7) -> $(echo $NEW_HEAD | cut -c1-7)"
  else
    log "catalog up to date (HEAD=$(echo $NEW_HEAD | cut -c1-7))"
  fi
else
  log "WARN: git pull failed, using stale catalog"
fi

# 1b. Binary drift 自動偵測（比對實際安裝版本 vs upstream latest release）
#     gh 不可用或 API 失敗一律 graceful skip、絕不阻塞 scan 本身。
BIN_VERSION="$("$BIN" --version 2>/dev/null | awk '/^bumblebee v/ {print $2; exit}')"
BIN_VERSION="${BIN_VERSION:-unknown}"
LATEST_RELEASE=""
BIN_BEHIND=0
GH_BIN="${BUMBLEBEE_GH_BIN:-gh}"
if command -v "$GH_BIN" >/dev/null 2>&1; then
  LATEST_RELEASE="$("$GH_BIN" api repos/perplexityai/bumblebee/releases/latest --jq '.tag_name' 2>/dev/null || echo "")"
  if [ -n "$LATEST_RELEASE" ] && [ "$BIN_VERSION" != "unknown" ] && [ "$BIN_VERSION" != "$LATEST_RELEASE" ]; then
    BIN_BEHIND=1
    log "BINARY-BEHIND: installed $BIN_VERSION < upstream $LATEST_RELEASE — 檢查新版是否補掃描器或 schema 支援"
  else
    log "binary up to date ($BIN_VERSION = upstream ${LATEST_RELEASE:-?})"
  fi
else
  log "WARN: gh unavailable, skip binary-drift check (installed=$BIN_VERSION)"
fi

# 2. Snapshot catalog entry count
ENTRY_COUNT=$(find "$CATALOG_DIR" -name '*.json' -exec jq '.entries | length' {} \; \
  | awk '{s+=$1} END {print s}')
log "catalog entries total: $ENTRY_COUNT"

# 3. Run baseline scan with catalog (findings-only)
SCAN_START=$(date +%s)
if "$BIN" scan \
    --profile baseline \
    --exposure-catalog "$CATALOG_DIR" \
    --findings-only \
    --output file --output-file "$FINDINGS_FILE" \
    2>>"$LOG"; then
  SCAN_RC=0
else
  SCAN_RC=$?
fi
SCAN_DUR=$(( $(date +%s) - SCAN_START ))

# 4a. Loud fail：scan 非 0 退出或 findings 檔沒產生 → 醒目報告 + 桌面通知（2026-07-17 加，
#     防當日 schema mismatch 造成 silent "?" 假乾淨、digest 誤讀 findings=0）
if [ "$SCAN_RC" -ne 0 ] || [ ! -s "$FINDINGS_FILE" ]; then
  {
    echo "# Bumblebee daily scan — $DATE"
    echo ""
    echo "## 🚨 SCAN FAILED — 今日供應鏈掃描零覆蓋"
    echo ""
    echo "- exit code: \`$SCAN_RC\`；findings 檔 $([ -f "$FINDINGS_FILE" ] && echo '為空' || echo '未產生')"
    echo "- log tail："
    echo '```'
    tail -5 "$LOG"
    echo '```'
    echo ""
    echo "⚠️ findings=0 不可信（掃描未執行）。先查 binary 與 catalog schema 相容性再信結果。"
  } > "$OUT"
  [ -z "${BUMBLEBEE_NO_NOTIFY:-}" ] && osascript -e "display notification \"Bumblebee scan FAILED (exit $SCAN_RC) — 今日零掃描覆蓋\" with title \"🚨 Bumblebee scan failed\" sound name \"Sosumi\"" 2>/dev/null || true
  log "SCAN FAILED: loud report written (rc=$SCAN_RC)"
  exit 0
fi

# 4. Parse summary
FINDING_COUNT=$(jq -s '[.[] | select(.record_type=="finding")] | length' "$FINDINGS_FILE" 2>/dev/null || echo "?")
PKG_COUNT=$(jq -s '.[] | select(.record_type=="scan_summary") | .package_records_suppressed' "$FINDINGS_FILE" 2>/dev/null || echo "?")
STATUS=$(jq -s '.[] | select(.record_type=="scan_summary") | .status' "$FINDINGS_FILE" 2>/dev/null | tr -d '"' || echo "?")

log "scan complete: status=$STATUS findings=$FINDING_COUNT pkgs=$PKG_COUNT duration=${SCAN_DUR}s exit=$SCAN_RC"

# 5. Write daily review markdown to reports/local-analysis/
CATALOG_HEAD="$(echo $NEW_HEAD | cut -c1-7)"
{
  echo "# Bumblebee daily scan — $DATE"
  echo ""
  echo "| 項目 | 值 |"
  echo "|---|---|"
  echo "| Status | \`$STATUS\` |"
  echo "| Scan 時長 | ${SCAN_DUR}s |"
  echo "| Binary | \`$BIN_VERSION\`（upstream latest \`${LATEST_RELEASE:-?}\`） |"
  echo "| Catalog HEAD | \`$CATALOG_HEAD\` |"
  echo "| Catalog entries | $ENTRY_COUNT |"
  echo "| Packages 掃過 | $PKG_COUNT |"
  echo "| **Findings** | **$FINDING_COUNT** |"
  echo ""
  if [ "$BIN_BEHIND" = "1" ]; then
    echo "🔔 **本機 binary 落後**：安裝的是 \`$BIN_VERSION\`、upstream latest 是 \`$LATEST_RELEASE\`。檢視新版 release notes 是否補掃描器或調整 schema 支援，確認相容後替換 \`bin/bumblebee\`。"
    echo ""
  elif [ -z "$LATEST_RELEASE" ]; then
    echo "版本比對未執行：\`gh\` 不可用或 API 查詢失敗，本次跳過。"
    echo ""
  fi
  if [ "$PREV_HEAD" != "$NEW_HEAD" ]; then
    echo "## Catalog 變動"
    echo ""
    echo "上次 HEAD: \`$(echo $PREV_HEAD | cut -c1-7)\` → 今天 HEAD: \`$CATALOG_HEAD\`"
    echo ""
    echo "\`\`\`"
    git -C "$CATALOG_REPO" log --oneline "$PREV_HEAD..$NEW_HEAD" -- threat_intel/ 2>/dev/null || echo "(無 threat_intel/ 變動)"
    echo "\`\`\`"
    echo ""
  fi
  if [ "$FINDING_COUNT" != "0" ] && [ "$FINDING_COUNT" != "?" ]; then
    echo "## ⚠️ Findings"
    echo ""
    jq -s -r '.[] | select(.record_type=="finding") | "- **\(.package_name)@\(.version)** (\(.ecosystem))  \n  catalog: \(.catalog_name) / id=\(.catalog_id)  \n  source: \(.source_file)  \n  severity: \(.severity)\n"' "$FINDINGS_FILE"
    echo ""
    echo "完整 NDJSON：\`vendor/bumblebee/archive/$DATE-findings.ndjson\`"
  else
    echo "## 結果"
    echo ""
    echo "今天無命中。全部 catalog entries ($ENTRY_COUNT) 都跟你 $PKG_COUNT 個本機 package 對過、無 exact \`(ecosystem, name, version)\` match。"
  fi
} > "$OUT"

# 6. Alert: findings > 0 → desktop notification + ALERT.md to repo root;
#    complete 0-finding scan clears stale ALERT.md (matching vpn-precheck / run-daily).
if [ "$FINDING_COUNT" != "0" ] && [ "$FINDING_COUNT" != "?" ]; then
  log "ALERT: $FINDING_COUNT findings detected"
  cp "$OUT" "$REPO_DIR/ALERT-bumblebee.md"
  [ -z "${BUMBLEBEE_NO_NOTIFY:-}" ] && osascript -e "display notification \"Bumblebee found $FINDING_COUNT supply-chain match(es) — see $OUT\" with title \"⚠️ Bumblebee Alert\" sound name \"Sosumi\"" 2>/dev/null || true
elif [ "$SCAN_RC" -eq 0 ] && [ "$STATUS" = "complete" ] && [ "$FINDING_COUNT" = "0" ]; then
  rm -f "$REPO_DIR/ALERT-bumblebee.md"
fi

# 6b. Alert: 本機 binary 落後 upstream → 桌面通知（2026-07-26 加、2026-08-01 改比對基準；
#     報告沉在 digest 裡容易被略過，binary 落後等於掃描器停更、pin 凍太久等於防線停更，
#     兩者都值得一次主動打斷）
if [ "$BIN_BEHIND" = "1" ]; then
  log "ALERT: binary behind — installed $BIN_VERSION < upstream $LATEST_RELEASE"
  [ -z "${BUMBLEBEE_NO_NOTIFY:-}" ] && osascript -e "display notification \"本機 ${BIN_VERSION}、upstream ${LATEST_RELEASE} — 檢視新版掃描器與 schema 支援\" with title \"🔔 Bumblebee binary 落後\" sound name \"Ping\"" 2>/dev/null || true
fi

# 7. Prune archive findings.ndjson > 30 days
find "$ARCHIVE_DIR" -name '*-findings.ndjson' -mtime +30 -delete 2>/dev/null || true

log "═══ bumblebee daily-scan done ═══"
exit 0
