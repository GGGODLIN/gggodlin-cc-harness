#!/bin/bash
# install.sh [install|uninstall] — keep guard.py running through launchd and put memcap on the PATH.
# It never edits Claude Code settings: the hook lines are printed for you to add.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd -P)"
label="${MEM_GUARD_LABEL:-local.mem-guard}"
plist="$HOME/Library/LaunchAgents/$label.plist"
link="${MEM_GUARD_BIN:-$HOME/.local/bin}/memcap"
state="${MEM_GUARD_STATE:-$HOME/.local/state/mem-guard}"
domain="gui/$(id -u)"

stop() {
  launchctl bootout "$domain/$label" 2>/dev/null || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    launchctl print "$domain/$label" >/dev/null 2>&1 || return 0
    sleep 0.5
  done
  echo "launchd still holds $label; try again in a moment" >&2; exit 1
}

case "${1:-install}" in
  install)
    [ "$(uname)" = Darwin ] || { echo "macOS only" >&2; exit 1; }
    python="$(command -v python3)" || { echo "python3 not found" >&2; exit 1; }
    "$python" -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "Python 3.9 or later is needed" >&2; exit 1; }
    if [ -e "$link" ] || [ -L "$link" ]; then
      [ "$(readlink "$link" || true)" = "$here/memcap.py" ] || { echo "$link already exists and is not ours; move it first" >&2; exit 1; }
    fi
    mkdir -p "$(dirname "$plist")" "$(dirname "$link")" "$state"
    stop
    "$python" - "$plist" "$label" "$python" "$here/guard.py" "$state" <<'PY'
import plistlib, sys
path, label, python, guard, state = sys.argv[1:]
with open(path, "wb") as handle:
  plistlib.dump({"Label": label, "ProgramArguments": [python, guard, "run"], "RunAtLoad": True, "KeepAlive": True,
                 "ThrottleInterval": 10, "EnvironmentVariables": {"MEM_GUARD_STATE": state},
                 "StandardErrorPath": f"{state}/guard.err.log"}, handle)
PY
    ln -sfn "$here/memcap.py" "$link"
    launchctl bootstrap "$domain" "$plist"
    echo "running: $label (observe mode, it only warns)"
    echo "linked:  $link"
    echo "next:    add the hook, see README.md in $here"
    ;;
  uninstall)
    stop
    rm -f "$plist"
    if [ "$(readlink "$link" 2>/dev/null || true)" = "$here/memcap.py" ]; then rm "$link"; fi
    echo "removed $label. Take the mem-guard-notice.py lines out of ~/.claude/settings.json yourself; records stay in $state"
    ;;
  *) sed -n 2,3p "$0" >&2; exit 2 ;;
esac
