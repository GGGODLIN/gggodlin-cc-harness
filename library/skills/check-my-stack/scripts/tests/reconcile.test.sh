#!/bin/bash
# reconcile.sh must not report a similarly named package as an install of the tool.
set -u
SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../reconcile.sh"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/bin" "$WORK/home/.claude/skills" "$WORK/home/.claude/commands" "$WORK/home/.claude/agents"
stub() { printf '#!/bin/bash\ncat <<"OUT"\n%s\nOUT\n' "$2" > "$WORK/bin/$1"; chmod +x "$WORK/bin/$1"; }
stub uv $'aider-chat v0.86.2\n- aider\nruff v0.9.0\n- ruff'
stub npm $'/opt/lib\n├── @fission-ai/openspec@1.2.0\n├── npm-check@6.0.0\n└── typescript@5.9.2'
stub brew $'cmake\nlibunibreak\nlibunistring\npython@3.14'
stub pipx $'venvs are in /x\n   package poetry 2.1.0, installed using Python 3.14\n    - poetry'
FAIL=0
check() {
  local out
  out=$(HOME="$WORK/home" PATH="$WORK/bin:/usr/bin:/bin" bash "$SCRIPT" "$1" 2>&1)
  if [[ "$out" == *"$2"* ]] && { [ -z "${3:-}" ] || [[ "$out" != *"$3"* ]]; }; then
    printf 'PASS: %s\n' "$4"
  else
    printf 'FAIL: %s\n%s\n' "$4" "$out"; FAIL=1
  fi
}
check mak 'not installed via' $'\nbrew: cmake' 'a substring is not an install'
check mak 'similar names only, not this tool: brew: cmake' '' 'similar names are listed apart'
check libuni 'similar names only, not this tool: brew: libunibreak, libunistring' '' 'every similar name carries its source'
check openspec 'npm: ├── @fission-ai/openspec@1.2.0' 'not installed' 'a scoped npm package matches by its own name'
check @fission-ai/openspec 'npm: ├── @fission-ai/openspec@1.2.0' 'not installed' 'the full scoped name matches'
check aider 'uv: - aider' 'not installed' 'an executable of another package matches'
check python 'brew: python@3.14' 'not installed' 'a versioned formula matches'
check Poetry 'pipx: ' 'not installed' 'pipx lines match, any case'
check nosuchtool 'not installed via' 'similar names' 'no match stays plain'
exit "$FAIL"
