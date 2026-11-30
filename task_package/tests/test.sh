#!/bin/sh
set -eu
AFE_INSTANCE_ID="${AFE_INSTANCE_ID:-default}" python3 /tests/score.py
