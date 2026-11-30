#!/bin/bash
# Fallback scorer runner without bwrap (env-var path overrides).
# Usage: run_score_env.sh <case_name> [instance_id]
set -euo pipefail
ROOT=/home/robot/project1/agent/afe-v051-test
NAME="$1"
INSTANCE="${2:-}"
RUN="$ROOT/runs/$NAME"
ENVPY=/home/robot/miniconda3/envs/afe-v051-test/bin/python
mkdir -p "$RUN/logs/verifier"
export AFE_WORKDIR="$RUN/work"
export AFE_LOG_DIR="$RUN/logs/verifier"
export PYTHONDONTWRITEBYTECODE=1
if [ -n "$INSTANCE" ]; then export AFE_INSTANCE_ID="$INSTANCE"; fi
"$ENVPY" "$RUN/tests/score.py"
