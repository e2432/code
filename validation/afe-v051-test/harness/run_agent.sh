#!/bin/bash
# Run the experiment-agent solver inside bwrap with only documented inputs:
# /work/input (ro), /work/tools (ro), /work/output (rw), /agent (solver code only).
# No /tests, no /logs, no network.
# Usage: run_agent.sh <case_name> <instance_id>
set -euo pipefail
ROOT=/home/robot/project1/agent/afe-v051-test
NAME="$1"
INSTANCE="${2:-default}"
RUN="$ROOT/runs/$NAME"
ENVPREFIX=/home/robot/miniconda3/envs/afe-v051-test
mkdir -p "$RUN/work/output"

bwrap --unshare-all --die-with-parent \
  --ro-bind /usr /usr --ro-bind /bin /bin --ro-bind /lib /lib --ro-bind /lib64 /lib64 \
  --ro-bind /etc /etc --ro-bind "$ENVPREFIX" "$ENVPREFIX" \
  --dev /dev --proc /proc --tmpfs /tmp \
  --ro-bind "$RUN/work/input" /work/input \
  --ro-bind "$RUN/work/tools" /work/tools \
  --bind "$RUN/work/output" /work/output \
  --ro-bind "$ROOT/harness" /agent \
  --setenv PATH "$ENVPREFIX/bin:/usr/bin:/bin" \
  --setenv AFE_INSTANCE_ID "$INSTANCE" \
  --setenv PYTHONDONTWRITEBYTECODE 1 \
  --setenv HOME /tmp --chdir /work \
  "$ENVPREFIX/bin/python" /agent/solver.py --workdir /work --instance-id "$INSTANCE" \
  > "$RUN/agent.log" 2>&1
