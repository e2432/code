#!/usr/bin/env bash
# Prepare a clean release or dispatch one native Harbor trial. See docs/native-harbor.md.
set -eu -o pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
cd "$repo"
: "${AFE_RUN_ROOT:?set AFE_RUN_ROOT to a new absolute directory, as in docs/native-harbor.md}"
[[ "$AFE_RUN_ROOT" == /* ]] || { echo "AFE_RUN_ROOT must be absolute" >&2; exit 2; }
mode=${1:-prepare}
if [[ "$mode" == prepare ]]; then
    python3 validation/release_packages.py
    mkdir -p "$AFE_RUN_ROOT"
    mkdir "$AFE_RUN_ROOT/releases"
    git rev-parse HEAD > "$AFE_RUN_ROOT/commit.txt"
    : > "$AFE_RUN_ROOT/archives.sha256"
    harbor --version | tee "$AFE_RUN_ROOT/harbor-version.txt"
    grep -Fxq '0.25.0' "$AFE_RUN_ROOT/harbor-version.txt"
    python3 validation/release_packages.py --list-archives > "$AFE_RUN_ROOT/active-archives.txt"
    while IFS= read -r archive; do
        sha256sum "$archive" >> "$AFE_RUN_ROOT/archives.sha256"
        dest="$AFE_RUN_ROOT/releases/$(basename "$archive" .zip)"
        unzip -q "$archive" -d "$dest"
        harbor lint --json "$dest/task_package" > "$dest/lint.json"
        docker compose -f "$dest/task_package/environment/docker-compose.yaml" config --quiet
    done < "$AFE_RUN_ROOT/active-archives.txt"
    exit 0
fi
slug=${2:?provide a release slug from docs/native-harbor.md}
case "$slug" in
    serial-dilution-pipetting) var=AFE_DILUTION_SNAPSHOT; snapshot=/run/afe-verifier/export.json ;;
    multiwell-bio) var=AFE_READER_SNAPSHOT; snapshot=/reader_snapshot/verifier_session.json ;;
    microscopy-defect-scan) var=AFE_MICROSCOPE_SNAPSHOT; snapshot=/microscope_snapshot/verifier_session.json ;;
    xrd-powder) var=AFE_XRD_SNAPSHOT; snapshot=/xrd_snapshot/verifier_session.json ;;
    fixed-reaction) var=AFE_REACTION_SNAPSHOT; snapshot=/reaction_snapshot/verifier_session.json ;;
    *) echo "Unknown package: $slug" >&2; exit 2 ;;
esac
packages=("$AFE_RUN_ROOT"/releases/afe-"$slug"-v*/task_package)
[[ ${#packages[@]} == 1 && -f "${packages[0]}/task.toml" ]] || { echo "Run prepare in a fresh AFE_RUN_ROOT first" >&2; exit 2; }
case "$mode" in
    nop) agent=(-a nop) ;;
    reference)
        export AFE_REFERENCE_SLUG="$slug"
        if [[ "$slug" == serial-dilution-pipetting ]]; then
            agent=(-a validation.harbor_dilution:DilutionReference)
        else
            agent=(-a validation.harbor_services:ServiceReference)
        fi ;;
    model) agent=(-a terminus-2 -m "${AFE_MODEL:?set a configured Harbor model}") ;;
    *) echo "Expected prepare, nop, reference or model" >&2; exit 2 ;;
esac
export AFE_INSTANCE_ID=default
run=$(mktemp -d "$AFE_RUN_ROOT/$mode-$slug-XXXXXX")
export AFE_RUN_ID=$(basename "$run")
export AFE_BUILD_ID="$AFE_RUN_ID"
export PYTHONPATH="$repo${PYTHONPATH:+:$PYTHONPATH}"
args=(-p "${packages[0]}" -e docker "${agent[@]}" --jobs-dir "$run/jobs" --job-name trial
      --ve AFE_INSTANCE_ID=default --ve "$var=$snapshot")
if [[ "$slug" == serial-dilution-pipetting ]]; then
    args+=(--ve "AFE_RUN_ID=$AFE_RUN_ID")
fi
if [[ "${AFE_SHARED_SIDECAR:-0}" == 1 && "$slug" != serial-dilution-pipetting ]]; then
    service=${snapshot#/}
    service=${service%%_snapshot/*}
    overlay="$run/shared-sidecar.yaml"
    cat > "$overlay" <<YAML
services:
  main:
    environment:
      ${service^^}_URL: http://127.0.0.1:8000
  $service:
    expose: !reset []
YAML
    docker compose -f "${packages[0]}/environment/docker-compose.yaml" -f "$overlay" config --quiet
    args+=(--extra-docker-compose "$overlay")
fi
echo "Evidence: $run"
harbor run "${args[@]}" --print-config > "$run/resolved.json"
docker info --format '{{.ServerVersion}}' > "$run/docker-version.txt" 2>"$run/docker-error.log" || { cat "$run/docker-error.log" >&2; exit 1; }
harbor run "${args[@]}" 2>&1 | tee "$run/harbor.log"
python3 - "$run/jobs" "$mode" "$slug" "$snapshot" <<'PY'
import json
import sys
from pathlib import Path

results = list(Path(sys.argv[1]).glob("*/*/verifier/afe_result.json"))
if len(results) != 1:
    raise SystemExit(f"Expected one verifier result, found {len(results)}. Inspect harbor.log and trial logs.")
result_path = results[0]
trial = result_path.parents[1]
trial_result = json.loads((trial / "result.json").read_bytes())
if trial_result.get("exception_info"):
    raise SystemExit(f"Harbor trial exception: {trial_result['exception_info'].get('exception_type')}")
if sys.argv[2] == "reference":
    snapshot = trial / "artifacts" / sys.argv[4].lstrip("/")
    if not snapshot.is_file() or not snapshot.stat().st_size:
        raise SystemExit(f"Missing collected service evidence: {snapshot}")
result = json.loads(result_path.read_bytes())
reward_path = result_path.with_name("reward.json")
reward = json.loads(reward_path.read_bytes())["reward"] if reward_path.exists() else None
print(result_path, result["status"], result["score"], "reward", reward, result.get("error", ""))
if sys.argv[2] == "nop":
    valid = (result["status"] == "invalid_submission" and result["score"] == 0 and reward == 0
             and result.get("error", {}).get("code") in {"missing_submission", "missing_output"})
elif sys.argv[2] == "reference" and sys.argv[3] != "serial-dilution-pipetting":
    valid = result["status"] == "evaluated" and result["score"] == 100 and reward == 1
else:
    valid = (result["status"] == "evaluated" and type(result["score"]) in (int, float)
             and 0 <= result["score"] <= 100 and reward == int(result["score"] == 100))
if not valid:
    raise SystemExit("Outcome did not meet this test's expected contract")
PY
