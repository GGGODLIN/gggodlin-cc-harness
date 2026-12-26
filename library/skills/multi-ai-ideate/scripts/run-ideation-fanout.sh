#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  run-ideation-fanout.sh (--prompt-file <path> | --prompt-dir <dir>) --out-dir <dir> [--prefix <slug>] [--seats <csv>] [--effort <level>] [--min-bytes <n>] [--dry-run]

Options:
  --prompt-file <path>  Shared self-contained prompt markdown file fed to all seats (Track B 6+0 mode)
  --prompt-dir <dir>    Directory containing per-seat <seat>.md prompt files, e.g. opus.md, fable.md (Track A 2+4 mode)
  --out-dir <dir>       Output directory for per-seat markdown files (required)
  --prefix <slug>       Filename prefix: <out-dir>/<prefix>-<seat>.md (default: ideas)
  --seats <csv>         Comma-separated seat keys (default: opus,fable,astra,sol,grok,wonder)
  --effort <level>      Reasoning effort level across all seats (default: max)
  --min-bytes <n>       Minimum valid output size in bytes before triggering 1 retry (default: 800)
  --probe-timeout <sec> Max seconds for preflight 1-token model probe (default: 12)
  --no-probe            Skip the preflight 1-token probe before launching claude -p
  --dry-run             Print resolved seats, models, prompt inputs, and output paths without calling models
  -h, --help            Show this help message
EOF
}

PROMPT_FILE=""
PROMPT_DIR=""
OUT_DIR=""
PREFIX="ideas"
SEATS_CSV="opus,fable,astra,sol,grok,wonder"
EFFORT="max"
MIN_BYTES=800
PROBE_TIMEOUT=12
NO_PROBE=0
DRY_RUN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prompt-file)
      PROMPT_FILE="${2:-}"
      shift 2
      ;;
    --prompt-dir)
      PROMPT_DIR="${2:-}"
      shift 2
      ;;
    --out-dir)
      OUT_DIR="${2:-}"
      shift 2
      ;;
    --prefix)
      PREFIX="${2:-}"
      shift 2
      ;;
    --seats)
      SEATS_CSV="${2:-}"
      shift 2
      ;;
    --effort)
      EFFORT="${2:-max}"
      shift 2
      ;;
    --min-bytes)
      MIN_BYTES="${2:-200}"
      shift 2
      ;;
    --probe-timeout)
      PROBE_TIMEOUT="${2:-12}"
      shift 2
      ;;
    --no-probe)
      NO_PROBE=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -z "$OUT_DIR" ]] || { [[ -z "$PROMPT_FILE" && -z "$PROMPT_DIR" ]]; } || { [[ -n "$PROMPT_FILE" && -n "$PROMPT_DIR" ]]; }; then
  echo "Error: specify exactly one of --prompt-file or --prompt-dir, plus --out-dir." >&2
  usage >&2
  exit 2
fi

if [[ -n "$PROMPT_FILE" && ! -f "$PROMPT_FILE" ]]; then
  echo "Error: prompt file not found: $PROMPT_FILE" >&2
  exit 2
fi

if [[ -n "$PROMPT_DIR" && ! -d "$PROMPT_DIR" ]]; then
  echo "Error: prompt directory not found: $PROMPT_DIR" >&2
  exit 2
fi

MODEL_LAUNCHER_BIN="${MODEL_LAUNCHER_BIN:-}"
if [[ "$DRY_RUN" -eq 0 && ( -z "$MODEL_LAUNCHER_BIN" || ! -x "$MODEL_LAUNCHER_BIN" ) ]]; then
  printf '%s\n' 'harness: wiring point "跨模型後端" is not provided in this public copy; see WIRING.md' >&2; exit 1
fi

mkdir -p "$OUT_DIR"

source "$HOME/.claude/config/gpt-models.env"

resolve_effort() {
  local seat="$1"
  if [[ "$seat" == "fable" && "$EFFORT" == "max" ]]; then
    echo "xhigh"
  elif [[ "$seat" == "wonder" && ( "$EFFORT" == "max" || "$EFFORT" == "xhigh" ) ]]; then
    # LiveKit 在 Wonder 開始輸出前約 60 秒就回 503；2026-12-11 同一份發想題 max 失敗、high 119 秒完成
    echo "high"
  else
    echo "$EFFORT"
  fi
}

resolve_model() {
  local seat="$1"
  local seat_effort="$2"
  case "$seat" in
    opus)  echo "${IDEATION_MODEL_OPUS:-opus[1m]}" ;;
    fable) echo "${IDEATION_MODEL_FABLE:-claude-fable}:${seat_effort}" ;;
    astra)
      if [[ "$GPT_ASTRA" == group/* ]]; then echo "${GPT_ASTRA}:${seat_effort}"; else echo "${GPT_ASTRA}(${seat_effort})"; fi ;;
    sol)
      if [[ "$GPT_SOL" == group/* ]]; then echo "${GPT_SOL}:${seat_effort}"; else echo "${GPT_SOL}(${seat_effort})"; fi ;;
    grok)  echo "${IDEATION_MODEL_GROK:-grok}:${seat_effort}" ;;
    wonder) echo "livekit/meta/muse-wonder-1.0:${seat_effort}" ;;
    *)
      echo "Error: unknown seat '$seat' (expected one of: opus,fable,astra,sol,grok,wonder)" >&2
      return 1
      ;;
  esac
}

probe_seat() {
  local recipe="$1"
  local out_file="$2"
  local dry_json="" dry_err="" attempt=1
  while [[ "$attempt" -le 3 ]]; do
    if dry_json=$("$MODEL_LAUNCHER_BIN" --recipe "$recipe" --dry-run 2>"${out_file}.dryerr"); then
      rm -f "${out_file}.dryerr"
      break
    fi
    dry_err=$(cat "${out_file}.dryerr" 2>/dev/null || echo "")
    rm -f "${out_file}.dryerr"
    if [[ "$attempt" -lt 3 ]]; then
      sleep "0.$((attempt * 5))"
    fi
    attempt=$((attempt + 1))
  done
  if [[ -z "$dry_json" ]]; then
    printf "[probe_failed] launcher --dry-run failed for recipe: %s stderr: %s\n" "$recipe" "$dry_err" > "$out_file"
    return 1
  fi

  local base_url resolved_model probe_model
  base_url=$(printf '%s' "$dry_json" | python3 -I -c 'import json,sys; v=json.load(sys.stdin)["env"]["ANTHROPIC_BASE_URL"]; print(v.strip() if isinstance(v,str) else "")' 2>/dev/null || echo "")
  resolved_model=$(printf '%s' "$dry_json" | python3 -I -c 'import json,sys; v=json.load(sys.stdin)["env"]["ANTHROPIC_MODEL"]; print(v.strip() if isinstance(v,str) else "")' 2>/dev/null || echo "")

  if [[ -z "$resolved_model" ]]; then
    printf '%s\n' '[probe_failed] 未接線：缺模型設定' > "$out_file"
    return 1
  fi

  case "$resolved_model" in
    claude-*|opus*|sonnet*|fable*|haiku*)
      return 0
      ;;
  esac

  # Strip [1m] window tag and clamp effort to low so deep-thinking :max models do not spend >15s on a health ping
  probe_model=$(python3 -I -c '
import re, sys
m = sys.argv[1]
if m.endswith("[1m]"):
    m = m[:-4]
m = re.sub(r":(low|medium|high|xhigh|max)$", ":low", m)
m = re.sub(r"\((low|medium|high|xhigh|max)\)$", "(low)", m)
print(m)
' "$resolved_model")

  local probe_payload probe_resp
  probe_payload=$(python3 -I -c 'import json,sys; print(json.dumps({"model":sys.argv[1],"max_tokens":8,"messages":[{"role":"user","content":"reply ok"}]}))' "$probe_model")
  local probe_key
  if ! probe_key=$(printf '%s' "$dry_json" | python3 -I -c '
import json, re, sys
from pathlib import Path
p = Path(json.load(sys.stdin)["env"]["KURA_PROBE_KEY_FILE"])
if not p.is_absolute() or not p.is_file():
    sys.exit(1)
value = p.read_bytes()
if not re.fullmatch(rb"[!-~]+(?:\r?\n)?", value):
    sys.exit(1)
sys.stdout.buffer.write(value.rstrip(b"\r\n"))
' 2>/dev/null) || [[ -z "$probe_key" || -z "$base_url" ]]; then
    printf '%s\n' '[probe_failed] 未接線：檢查端點及 KURA_PROBE_KEY_FILE' > "$out_file"
    return 1
  fi
  if ! probe_resp=$(printf 'x-api-key: %s\n' "$probe_key" | curl -q -fsS --max-time "$PROBE_TIMEOUT" -X POST "${base_url%/}/v1/messages" \
    -H "Content-Type: application/json" \
    -H "anthropic-version: 2023-06-01" \
    -H @- \
    -d "$probe_payload" 2>&1); then
    printf '%s\n' '[probe_failed] 預檢請求失敗' > "$out_file"
    return 1
  fi

  if printf '%s' "$probe_resp" | python3 -I -c '
import json, sys
raw = sys.stdin.read()
try:
    obj = json.loads(raw)
except Exception:
    sys.exit(0)
if obj.get("type") == "error" or "error" in obj:
    sys.exit(1)
sys.exit(0)
'; then
    return 0
  else
    printf '%s\n' '[probe_failed] 預檢回覆錯誤' > "$out_file"
    return 1
  fi
}

run_one_seat() {
  local seat="$1"
  local model="$2"
  local seat_effort="$3"
  local seat_prompt="$4"
  local out_file="$5"
  local recipe
  recipe=$(printf '{"main":"%s","fable":"","opus":"","sonnet":"","subagent":""}' "$model")

  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf "SEAT_RESULT\t%s\t%s\tdry_run\t0\t%s\t%s\n" "$seat" "$model" "$out_file" "$seat_prompt"
    return 0
  fi

  if [[ "$NO_PROBE" -eq 0 ]]; then
    if ! probe_seat "$recipe" "$out_file"; then
      local pbytes
      pbytes=$(wc -c < "$out_file" 2>/dev/null | tr -d ' ' || echo 0)
      printf "SEAT_RESULT\t%s\t%s\tskipped_probe\t%s\t%s\n" "$seat" "$model" "$pbytes" "$out_file"
      return 0
    fi
  fi

  local attempt=1
  local status="failed"
  local bytes=0
  local err_file="${out_file}.stderr"
  local headless_prompt="You are running in a non-interactive single-turn ideation fanout with zero tools. Do NOT attempt to call any MCP tools, browser tools, or file-writing tools. Output all candidate proposals in full directly to stdout in a single response."

  while [[ "$attempt" -le 2 ]]; do
    if env -u HERDR_PANE_ID -u HC_TERMINAL_ID -u CLAUDECODE -u CLAUDE_EFFORT -u CLAUDE_CODE_MAX_OUTPUT_TOKENS -u CLAUDE_CODE_MAX_CONTEXT_TOKENS -u CLAUDE_CODE_AUTO_COMPACT_WINDOW \
      "$MODEL_LAUNCHER_BIN" --recipe "$recipe" -p --effort "$seat_effort" --strict-mcp-config --tools "" --append-system-prompt "$headless_prompt" < "$seat_prompt" > "$out_file" 2>"$err_file"; then
      bytes=$(wc -c < "$out_file" | tr -d ' ')
      if [[ "$bytes" -ge "$MIN_BYTES" ]]; then
        rm -f "$err_file"
        if [[ "$attempt" -eq 1 ]]; then
          status="completed"
        else
          status="completed_retry"
        fi
        break
      fi
    fi
    if [[ -s "$err_file" && ! -s "$out_file" ]]; then
      cp "$err_file" "$out_file"
    fi
    rm -f "$err_file"
    attempt=$((attempt + 1))
  done

  bytes=$(wc -c < "$out_file" 2>/dev/null | tr -d ' ' || echo 0)
  printf "SEAT_RESULT\t%s\t%s\t%s\t%s\t%s\n" "$seat" "$model" "$status" "$bytes" "$out_file"
}

IFS=',' read -r -a SEATS <<< "$SEATS_CSV"

if [[ -n "$PROMPT_DIR" ]]; then
  for seat in "${SEATS[@]}"; do
    seat_trimmed=$(echo "$seat" | tr -d '[:space:]')
    [[ -z "$seat_trimmed" ]] && continue
    if [[ ! -f "$PROMPT_DIR/${seat_trimmed}.md" ]]; then
      echo "Error: missing per-seat prompt file: $PROMPT_DIR/${seat_trimmed}.md" >&2
      exit 2
    fi
  done
fi

PIDS=()
STATUS_FILES=()

for seat in "${SEATS[@]}"; do
  seat_trimmed=$(echo "$seat" | tr -d '[:space:]')
  [[ -z "$seat_trimmed" ]] && continue
  seat_effort=$(resolve_effort "$seat_trimmed")
  model=$(resolve_model "$seat_trimmed" "$seat_effort")
  if [[ -n "$PROMPT_DIR" ]]; then
    seat_prompt="$PROMPT_DIR/${seat_trimmed}.md"
  else
    seat_prompt="$PROMPT_FILE"
  fi
  out_file="$OUT_DIR/${PREFIX}-${seat_trimmed}.md"
  status_file="$OUT_DIR/.${PREFIX}-${seat_trimmed}.status"
  STATUS_FILES+=("$status_file")
  (
    run_one_seat "$seat_trimmed" "$model" "$seat_effort" "$seat_prompt" "$out_file" > "$status_file"
  ) &
  PIDS+=("$!")
done

for pid in "${PIDS[@]}"; do
  wait "$pid" || true
done

for sf in "${STATUS_FILES[@]}"; do
  if [[ -f "$sf" ]]; then
    cat "$sf"
    rm -f "$sf"
  fi
done
