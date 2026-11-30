#!/bin/bash
# Run the package's fixed verifier entry (/tests/test.sh) inside a bwrap sandbox.
# Usage: run_score.sh <case_name> [full|verifier_only] [instance_id]
set -euo pipefail
ROOT=/home/robot/project1/agent/afe-v051-test
NAME="$1"
MODE="${2:-full}"
INSTANCE="${3:-}"
RUN="$ROOT/runs/$NAME"
ENVPREFIX=/home/robot/miniconda3/envs/afe-v051-test
mkdir -p "$RUN/logs/verifier"

BWRAP=(--unshare-all --die-with-parent
  --ro-bind /usr /usr --ro-bind /bin /bin --ro-bind /lib /lib --ro-bind /lib64 /lib64
  --ro-bind /etc /etc --ro-bind "$ENVPREFIX" "$ENVPREFIX"
  --dev /dev --proc /proc --tmpfs /tmp
  --ro-bind "$RUN/tests" /tests
  --bind "$RUN/work/output" /work/output
  --bind "$RUN/logs" /logs
  --setenv PATH "$ENVPREFIX/bin:/usr/bin:/bin"
  --setenv PYTHONDONTWRITEBYTECODE 1
  --setenv HOME /tmp --chdir /work)
if [ "$MODE" = "full" ]; then
  BWRAP+=(--ro-bind "$RUN/work/input" /work/input --ro-bind "$RUN/work/tools" /work/tools)
fi
if [ -n "$INSTANCE" ]; then
  BWRAP+=(--setenv AFE_INSTANCE_ID "$INSTANCE")
fi
bwrap "${BWRAP[@]}" /bin/sh /tests/test.sh
