#!/bin/sh
set -eu
export AFE_INSTANCE_ID="${AFE_INSTANCE_ID:-default}"
exec python3 "$(dirname "$0")/agent.py" "${AFE_WORKDIR:-/work}" microscope
