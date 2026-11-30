#!/bin/bash
# Prepare a test case directory under ROOT/runs.
# Usage: prep_case.sh <case_name> [with_input=1|0]
set -euo pipefail
ROOT=/home/robot/project1/agent/afe-v051-test
SRC=/home/robot/project1/agent/code/task_package
NAME="$1"
WITH_INPUT="${2:-1}"
RUN="$ROOT/runs/$NAME"
rm -rf "$RUN"
mkdir -p "$RUN/work/output" "$RUN/tests" "$RUN/logs/verifier"
cp -a "$SRC/tests/." "$RUN/tests/"
if [ "$WITH_INPUT" = "1" ]; then
  mkdir -p "$RUN/work/input" "$RUN/work/tools"
  cp -a "$SRC/environment/input/." "$RUN/work/input/"
  cp -a "$SRC/environment/tools/." "$RUN/work/tools/"
fi
echo "$RUN"
