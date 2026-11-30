"""Regression probes for the v0.5.2 scoring-boundary fixes.

Each probe mutates one valid run and invokes the real independent scorer.  The
assertions target the previously observed Ubuntu blind spots.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent.parent
BASE = ROOT / "_local_test_runs" / "default" / "work"
OUT = ROOT / "_local_test_revision_probes"
SCORE = ROOT / "task_package" / "tests" / "score.py"


def run_case(name, mutate, pin="default"):
    work = OUT / name / "work"
    logs = OUT / name / "logs"
    shutil.rmtree(OUT / name, ignore_errors=True)
    shutil.copytree(BASE, work)
    mutate(work)
    env = os.environ.copy()
    env["AFE_WORKDIR"] = str(work)
    env["AFE_LOG_DIR"] = str(logs)
    if pin is None:
        env.pop("AFE_INSTANCE_ID", None)
    else:
        env["AFE_INSTANCE_ID"] = pin
    subprocess.run([os.fspath(__import__("sys").executable), os.fspath(SCORE)], env=env, check=True)
    return json.loads((logs / "afe_result.json").read_text(encoding="utf-8"))


def mutate_early_measurement(work):
    path = work / "output" / "submission.json"
    submission = json.loads(path.read_text(encoding="utf-8"))
    actions = submission["actions"]
    calibrate = [a for a in actions if a.get("type") == "calibrate"]
    measurements = [a for a in actions if a.get("type") == "measure"]
    rest = [a for a in actions if a.get("type") not in {"calibrate", "measure", "finish"}]
    finish = [a for a in actions if a.get("type") == "finish"]
    submission["actions"] = calibrate + measurements + rest + finish
    path.write_text(json.dumps(submission, ensure_ascii=False), encoding="utf-8")


def mutate_mix_over_available(work):
    path = work / "output" / "submission.json"
    submission = json.loads(path.read_text(encoding="utf-8"))
    for action in submission["actions"]:
        if action.get("type") == "mix":
            action["volume_ul"] = 2000.0
    path.write_text(json.dumps(submission, ensure_ascii=False), encoding="utf-8")


def mutate_public_protocol(work):
    protocol = work / "input" / "protocol.json"
    data = json.loads(protocol.read_text(encoding="utf-8"))
    data["stock"]["concentration_um"] = 1.0
    for target in data["targets"]:
        target["concentration_um"] /= 1000.0
    protocol.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def main():
    rows = {
        "missing_instance_pin": run_case("missing_instance_pin", lambda _: None, pin=None),
        "early_measurement": run_case("early_measurement", mutate_early_measurement),
        "mix_over_available": run_case("mix_over_available", mutate_mix_over_available),
        "public_protocol_tamper": run_case("public_protocol_tamper", mutate_public_protocol),
    }
    assert rows["missing_instance_pin"]["error"]["code"] == "missing_instance_pin"
    assert "measurement_before_preparation" in rows["early_measurement"]["raw"]["penalties"]
    assert rows["mix_over_available"]["score"] <= 50
    assert rows["public_protocol_tamper"]["score"] == 100
    (OUT / "results.json").parent.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
