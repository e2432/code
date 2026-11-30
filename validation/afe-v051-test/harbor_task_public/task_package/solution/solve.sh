#!/bin/bash
set -euo pipefail
cd /work
python3 /solution/agent_solver.py --workdir /work --instance-id "${AFE_INSTANCE_ID:-default}"
