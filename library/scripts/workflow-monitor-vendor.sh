#!/usr/bin/env bash
set -uo pipefail

# 這是提醒用的離線判定，不可當作已接好監看後端。
if [[ $# != 1 || "${1:-}" != may-use-claude ]]; then
  printf '%s\n' '只提供 may-use-claude。監看後端與額度來源請自行接線，見 WIRING.md。' >&2
  exit 3
fi

may_use_claude() {
  local model
  # effort 可能位於視窗後綴之前或之後，兩種原生別名都要保留提醒。
  local effort_pattern='^(.*)\([[:alnum:]_]+\)(\[1m\])?$'
  local models=(
    "${ANTHROPIC_DEFAULT_OPUS_MODEL:-}"
    "${ANTHROPIC_DEFAULT_SONNET_MODEL:-}"
    "${ANTHROPIC_DEFAULT_HAIKU_MODEL:-}"
    "${ANTHROPIC_DEFAULT_FABLE_MODEL:-}"
  )
  if [[ -n "${CLAUDE_CODE_SUBAGENT_MODEL:-}" ]]; then
    models+=("$CLAUDE_CODE_SUBAGENT_MODEL")
  fi
  for model in "${models[@]}"; do
    if [[ "$model" =~ $effort_pattern ]]; then
      model="${BASH_REMATCH[1]}${BASH_REMATCH[2]}"
    fi
    case "$model" in
      ''|claude-*|opus|sonnet|haiku|fable|default|best|opusplan|\
      opus\[*\]|sonnet\[*\]|haiku\[*\]|fable\[*\]|default\[*\]|best\[*\]|opusplan\[*\])
        return 0
        ;;
    esac
  done
  printf '%s\n' no-claude
}

may_use_claude
