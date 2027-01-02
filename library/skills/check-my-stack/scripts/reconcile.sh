#!/bin/bash
# check-my-stack Step 1 reconcile probe: install state + self-stack references for one tool name.
# Covers CLI install managers; skill/agent adoption needs session-jsonl counts (not this script).
set -u
name="${1:-}"
if [ -z "$name" ]; then
  echo "usage: reconcile.sh <tool-name>"
  exit 1
fi

lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

echo "== install state: $name =="
found=0
similar=""
if command -v "$name" >/dev/null 2>&1; then
  echo "PATH: $(command -v "$name")"
  found=1
fi
for probe in "uv tool list" "npm ls -g --depth=0" "brew list" "pipx list"; do
  hit=""
  while IFS= read -r line; do
    # "├── @scope/pkg@1.2", "- exe", "package pkg 1.2, …", "pkg@3.14" -> the bare name
    pkg=$(printf '%s\n' "$line" | sed -E 's/^[^[:alnum:]@]*(package )?//; s/[[:space:],].*$//; s/(.)@.*$/\1/')
    if [ "$(lower "$pkg")" = "$(lower "$name")" ] || [ "$(lower "${pkg##*/}")" = "$(lower "$name")" ]; then
      hit="${hit:+$hit, }$(printf '%s' "$line" | sed -E 's/^[[:space:]]+//')"
    else
      case "$similar" in
        *"; ${probe%% *}: "*) similar="$similar, $pkg" ;;
        *) similar="$similar; ${probe%% *}: $pkg" ;;
      esac
    fi
  done < <($probe 2>/dev/null | grep -i -- "$name")
  if [ -n "$hit" ]; then
    echo "${probe%% *}: $hit"
    found=1
  fi
done
[ "$found" -eq 0 ] && echo "not installed via PATH/uv/npm/brew/pipx"
[ -n "$similar" ] && echo "similar names only, not this tool: ${similar#; }"

echo "== self-stack references (skills/commands/agents) =="
refs=$(grep -rliI --exclude-dir={node_modules,.venv,venv,site-packages,__pycache__} -- "$name" ~/.claude/skills ~/.claude/commands ~/.claude/agents 2>/dev/null | grep -v "/check-my-stack/")
if [ -n "$refs" ]; then
  echo "$refs"
else
  echo "no references found"
fi
