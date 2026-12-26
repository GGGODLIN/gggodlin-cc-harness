require_text() {
  local source=$1 pattern=$2 label="${3:+ [$3]}"
  CHECKS=$((CHECKS + 1))
  if ! command grep -Fq -- "$pattern" <<< "$source"; then
    printf 'FAIL%s missing: %s\n' "$label" "$pattern" >&2
    FAIL=$((FAIL + 1))
  fi
}

forbid_text() {
  local source=$1 pattern=$2 label="${3:+ [$3]}" kind=stale
  [ -z "$label" ] || kind=forbidden
  CHECKS=$((CHECKS + 1))
  if command grep -Fq -- "$pattern" <<< "$source"; then
    printf 'FAIL%s %s: %s\n' "$label" "$kind" "$pattern" >&2
    FAIL=$((FAIL + 1))
  fi
}
