#!/usr/bin/env bash
set -euo pipefail

usage() {
  printf '%s\n' \
    'Usage: bash scripts/ssot-review-run.sh <gen|check|render|eval> <design-dir> <evidence-dir> [ssot-options...]' \
    '       bash scripts/ssot-review-run.sh --help' \
    '' \
    'Requires an existing design-dir/structure and a preinstalled Docker runtime.' \
    'Runtime: ${SSOT_REVIEW_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/ssot-review}' \
    'Image:   ${SSOT_REVIEW_IMAGE:-ssot-review:local}' \
    'render always writes evidence-dir/render; do not supply --out.' \
    'For check, the caller supplies --samples, --steps, --seed and --deadline.' \
    'Other native arguments are forwarded unchanged; Docker exit codes are preserved.'
}

fail() {
  printf 'ssot-review-run: %s\n' "$1" >&2
  exit 2
}

if [[ $# -eq 1 && $1 == --help ]]; then
  usage
  exit 0
fi
if [[ $# -lt 3 ]]; then
  usage >&2
  exit 2
fi

action=$1
design=$2
evidence=$3
shift 3
case "$action" in
  gen|check|render|eval) ;;
  *) fail 'unknown action; expected gen, check, render or eval (see --help)' ;;
esac

if [[ $action == render ]]; then
  for arg in "$@"; do
    case "$arg" in
      --out|--out=*) fail 'render writes evidence-dir/render; remove --out (see --help)' ;;
    esac
  done
fi

runtime=${SSOT_REVIEW_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/ssot-review}
image=${SSOT_REVIEW_IMAGE:-ssot-review:local}
home_dir=$(cd -- "$HOME" && pwd -P)

validate_path() {
  [[ -n $1 ]] || fail 'mount paths must not be empty'
  case "$1" in
    *,*) fail 'mount paths containing commas are not supported' ;;
  esac
  [[ $1 != / && $1 != "$home_dir" ]] || fail 'refusing to mount / or the home directory'
}

physical_dir() {
  local path
  validate_path "$1"
  path=$(cd -- "$1" && pwd -P) || fail 'cannot resolve mount directory'
  validate_path "$path"
  printf '%s\n' "$path"
}

validate_path "$runtime"
validate_path "$design"
validate_path "$evidence"
[[ -f "$runtime/source/skills/ssot/scripts/ssot.ts" ]] || fail 'runtime source/skills/ssot/scripts/ssot.ts is missing; provision the runtime first'
[[ -d "$runtime/sandbox" ]] || fail 'runtime sandbox directory is missing; provision the runtime first'
[[ -d "$design/structure" ]] || fail 'design directory must exist and contain structure/'
source_dir=$(physical_dir "$runtime/source")
sandbox_dir=$(physical_dir "$runtime/sandbox")
design=$(physical_dir "$design")
command -v docker >/dev/null 2>&1 || fail 'docker executable is not available'

reject_source_overlap() {
  case "$1/" in
    "$source_dir/"*) fail 'writable mounts must not overlap runtime source' ;;
  esac
  case "$source_dir/" in
    "$1/"*) fail 'writable mounts must not overlap runtime source' ;;
  esac
}
reject_source_overlap "$sandbox_dir"
reject_source_overlap "$design"

mkdir -p -- "$evidence"
evidence=$(physical_dir "$evidence")
reject_source_overlap "$evidence"
mkdir -p -- "$evidence/tmp"
tmp_dir=$(physical_dir "$evidence/tmp")
case "$tmp_dir/" in
  "$evidence/"?*) ;;
  *) fail 'evidence tmp must resolve inside the evidence directory' ;;
esac
reject_source_overlap "$tmp_dir"

native_args=("$action" /design "$@")
if [[ $action == render ]]; then
  native_args+=(--out /evidence/render)
fi

# 把 /tmp 留在證據目錄，避免 --rm 移除容器時連原生 ITF 軌跡一起丟掉。
exec docker run --rm --pull=never --network none --cpus 2 --memory 3g \
  --mount "type=bind,source=$source_dir,target=/source,readonly" \
  --mount "type=bind,source=$sandbox_dir,target=/sandbox" \
  --mount "type=bind,source=$design,target=/design" \
  --mount "type=bind,source=$evidence,target=/evidence" \
  --mount "type=bind,source=$tmp_dir,target=/tmp" \
  "$image" bun /source/skills/ssot/scripts/ssot.ts "${native_args[@]}"
