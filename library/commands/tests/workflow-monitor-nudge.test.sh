#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TEST="$ROOT/hooks/workflow-monitor-nudge.test.sh"
bash "$TEST"
bash "$TEST" --standalone
printf '%s\n' 'WORKFLOW_MONITOR_NUDGE_CONTRACT_PASS'
