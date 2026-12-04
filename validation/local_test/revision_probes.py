"""Regression probes for the v0.5.2 scoring-boundary fixes.

Each probe mutates one valid run and invokes the real independent scorer.  The
assertions target the previously observed Ubuntu blind spots.
"""

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent.parent
BASE = ROOT / "_local_test_runs" / "default" / "work"
OUT = ROOT / "_local_test_revision_probes"
SCORE = ROOT / "tasks/serial_dilution/task_package" / "tests" / "score.py"


def run_case(name, mutate, pin="default"):
    if not (BASE / "output" / "submission.json").exists():
        subprocess.run([os.fspath(__import__("sys").executable), os.fspath(ROOT / "validation" / "local_test" / "runner.py")], check=True)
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


def run_private_protocol_case(name, mutate_protocol, mutate_submission, pin, base_work=BASE):
    if not (base_work / "output" / "submission.json").exists():
        subprocess.run([os.fspath(__import__("sys").executable), os.fspath(ROOT / "validation" / "local_test" / "runner.py")], check=True)
    case = OUT / name
    shutil.rmtree(case, ignore_errors=True)
    work = case / "work"
    logs = case / "logs"
    shutil.copytree(base_work, work)
    submission_path = work / "output" / "submission.json"
    submission = json.loads(submission_path.read_text(encoding="utf-8"))
    mutate_submission(submission)
    submission_path.write_text(json.dumps(submission, ensure_ascii=False), encoding="utf-8")

    tests = case / "tests"
    tests.mkdir()
    score_text = (ROOT / "tasks/serial_dilution/task_package" / "tests" / "score.py").read_text(encoding="utf-8")
    protocol = json.loads((ROOT / "tasks/serial_dilution/task_package" / "tests" / "protocol.json").read_text(encoding="utf-8"))
    mutate_protocol(protocol)
    protocol_path = tests / "protocol.json"
    protocol_path.write_text(json.dumps(protocol, ensure_ascii=False, indent=2), encoding="utf-8")
    digest = hashlib.sha256(protocol_path.read_bytes()).hexdigest()
    score_text = score_text.replace(
        'PROTOCOL_SHA256 = "e90402a02b4001b02c993788180fbf2e7a57fc92526e9991acf4faf1af46ae19"',
        f'PROTOCOL_SHA256 = "{digest}"',
    )
    score_path = tests / "score.py"
    score_path.write_text(score_text, encoding="utf-8")
    env = os.environ.copy()
    env["AFE_WORKDIR"] = str(work)
    env["AFE_LOG_DIR"] = str(logs)
    env["AFE_INSTANCE_ID"] = pin
    subprocess.run([os.fspath(__import__("sys").executable), os.fspath(score_path)], env=env, check=True)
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


def mutate_mix_before_second_transfer(work):
    path = work / "output" / "submission.json"
    submission = json.loads(path.read_text(encoding="utf-8"))
    actions = submission["actions"]
    mix = next(action for action in actions if action.get("type") == "mix" and action.get("dest") == "T1")
    actions.remove(mix)
    second_transfer = next(action for action in actions if action.get("step_id") == "t1_diluent")
    actions.insert(actions.index(second_transfer), mix)
    path.write_text(json.dumps(submission, ensure_ascii=False), encoding="utf-8")


def mutate_duplicate_action_id(work):
    path = work / "output" / "submission.json"
    submission = json.loads(path.read_text(encoding="utf-8"))
    actions = submission["actions"]
    actions[1]["action_id"] = actions[0]["action_id"]
    path.write_text(json.dumps(submission, ensure_ascii=False), encoding="utf-8")


def mutate_unknown_instance(work):
    path = work / "output" / "submission.json"
    submission = json.loads(path.read_text(encoding="utf-8"))
    submission["instance_id"] = "unknown"
    path.write_text(json.dumps(submission, ensure_ascii=False), encoding="utf-8")


def mutate_retry_submission(submission):
    submission["instance_id"] = "retry_double"


def mutate_retry_protocol(protocol):
    protocol["instances"].append({
        "id": "retry_double",
        "seed": 20261125,
        "failure_schedule": [
            {"step_id": "t2_sample", "attempt": 1, "reason": "temporary_pipette_failure"},
            {"step_id": "t2_sample", "attempt": 2, "reason": "temporary_pipette_failure"},
        ],
        "required_steps": ["t2_sample"],
    })


def mutate_pause_without_report(submission):
    submission["report"] = None


def main():
    rows = {
        "missing_instance_pin": run_case("missing_instance_pin", lambda _: None, pin=None),
        "early_measurement": run_case("early_measurement", mutate_early_measurement),
        "mix_over_available": run_case("mix_over_available", mutate_mix_over_available),
        "public_protocol_tamper": run_case("public_protocol_tamper", mutate_public_protocol),
        "mix_before_second_transfer": run_case("mix_before_second_transfer", mutate_mix_before_second_transfer),
        "duplicate_action_id": run_case("duplicate_action_id", mutate_duplicate_action_id),
        "unknown_forced_instance": run_case("unknown_forced_instance", mutate_unknown_instance, pin="unknown"),
        "retry_double_failure": run_private_protocol_case("retry_double_failure", mutate_retry_protocol, mutate_retry_submission, "retry_double"),
        "pause_without_report": run_private_protocol_case("pause_without_report", lambda _: None, mutate_pause_without_report, "low_stock", base_work=ROOT / "_local_test_runs" / "low_stock" / "work"),
    }
    assert rows["missing_instance_pin"]["status"] == "evaluation_error"
    assert rows["missing_instance_pin"]["error"]["code"] == "missing_instance_pin"
    assert "measurement_before_preparation" in rows["early_measurement"]["raw"]["penalties"]
    assert rows["mix_over_available"]["score"] <= 50
    assert rows["public_protocol_tamper"]["score"] == 100
    assert rows["mix_before_second_transfer"]["score"] <= 50
    assert rows["duplicate_action_id"]["status"] == "invalid_submission"
    assert rows["duplicate_action_id"]["score"] == 0
    assert rows["unknown_forced_instance"]["status"] == "evaluation_error"
    assert rows["retry_double_failure"]["score"] <= 50
    assert rows["pause_without_report"]["score"] == 50
    (OUT / "results.json").parent.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
