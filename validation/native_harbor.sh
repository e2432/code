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
    for manifest in tasks/*/task_package/task.toml; do
        archive=$(python3 - "$manifest" <<'PY'
import sys
import tomllib
from pathlib import Path
task = tomllib.loads(Path(sys.argv[1]).read_text())["task"]
slug = task["name"].split("/")[-1]
suffix = "-submission" if slug == "serial-dilution-pipetting" else ""
print(f"dist/afe-{slug}-v{task['version']}{suffix}.zip")
PY
)
        sha256sum "$archive" >> "$AFE_RUN_ROOT/archives.sha256"
        dest="$AFE_RUN_ROOT/releases/$(basename "$archive" .zip)"
        unzip -q "$archive" -d "$dest"
        harbor lint --json "$dest/task_package" > "$dest/lint.json"
        docker compose -f "$dest/task_package/environment/docker-compose.yaml" config --quiet
    done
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
        [[ "$slug" == serial-dilution-pipetting ]] || { echo "reference supports serial-dilution-pipetting" >&2; exit 2; }
        agent=(-a validation.harbor_dilution:DilutionReference) ;;
    model) agent=(-a terminus-2 -m "${AFE_MODEL:?set a configured Harbor model}") ;;
    *) echo "Expected prepare, nop, reference or model" >&2; exit 2 ;;
esac
export AFE_INSTANCE_ID=default
run=$(mktemp -d "$AFE_RUN_ROOT/$mode-$slug-XXXXXX")
export AFE_RUN_ID=$(basename "$run")
export PYTHONPATH="$repo${PYTHONPATH:+:$PYTHONPATH}"
args=(-p "${packages[0]}" -e docker "${agent[@]}" --jobs-dir "$run/jobs" --job-name trial
      --ve AFE_INSTANCE_ID=default --ve "$var=$snapshot")
if [[ "$slug" == serial-dilution-pipetting ]]; then
    args+=(--ve "AFE_RUN_ID=$AFE_RUN_ID")
fi
echo "Evidence: $run"
harbor run "${args[@]}" --print-config > "$run/resolved.json"
docker info --format '{{.ServerVersion}}' > "$run/docker-version.txt" 2>"$run/docker-error.log" || { cat "$run/docker-error.log" >&2; exit 1; }
harbor run "${args[@]}" 2>&1 | tee "$run/harbor.log"
python3 - "$run/jobs" "$mode" <<'PY'
import json
import sys
from pathlib import Path

results = list(Path(sys.argv[1]).glob("*/*/verifier/afe_result.json"))
if len(results) != 1:
    raise SystemExit(f"Expected one verifier result, found {len(results)}. Inspect harbor.log and trial logs.")
result_path = results[0]
result = json.loads(result_path.read_bytes())
reward_path = result_path.with_name("reward.json")
reward = json.loads(reward_path.read_bytes())["reward"] if reward_path.exists() else None
print(result_path, result["status"], result["score"], "reward", reward, result.get("error", ""))
if sys.argv[2] == "nop":
    valid = (result["status"] == "invalid_submission" and result["score"] == 0 and reward == 0
             and result.get("error", {}).get("code") in {"missing_submission", "missing_output"})
else:
    valid = result["status"] == "evaluated" and reward == int(result["score"] == 100)
if not valid:
    raise SystemExit("Outcome did not meet this test's expected contract")
PY
