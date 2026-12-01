#!/usr/bin/env bash
# Usage: run_logged.sh <logfile> <cmdlog> <cmd...>
# Runs cmd, tees combined output to logfile, and appends command/exit to cmdlog.
set -u
LOG="$1"; shift
CMD_LOG="$1"; shift
{
  echo "===== $(date -Is) ====="
  echo "cwd: $(pwd)"
  printf 'cmd:'; printf ' %q' "$@"; echo
} >> "$CMD_LOG"
set -o pipefail
"$@" 2>&1 | tee "$LOG"
rc=${PIPESTATUS[0]}
{
  echo "exit: $rc"
  echo "log: $LOG"
  echo
} >> "$CMD_LOG"
exit "$rc"
