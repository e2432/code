"""Local regression probes for the 2026-12-01 server feedback fixes.

These probes exercise verifier contracts and negative paths. They do not claim
that the alpha scientific models are calibrated or Harbor-validated.
"""

import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


sys.path.insert(0, str(ROOT))
from tasks.serial_dilution.task_package.tests.service import Session
from validation.local_test.agent import solve


def execute_case(path, actions, pin):
    session = Session(path, pin, 20261127)
    for action in actions:
        session.request(action)
    return str(path)


def run_score(package, snapshot_name="session.json", mutate=None):
    package_root = ROOT / "tasks" / package.removesuffix("_v0.1.0") / "task_package"
    fixture = package_root / "tests" / "fixtures"
    with tempfile.TemporaryDirectory(prefix="afe-regression-") as temp:
        work = Path(temp)
        output = work / "output"
        logs = work / "logs"
        output.mkdir()
        logs.mkdir()
        submission = json.loads((fixture / "valid_submission.json").read_text(encoding="utf-8"))
        if mutate:
            mutate(submission)
        (output / "submission.json").write_text(json.dumps(submission), encoding="utf-8")
        snapshot = fixture / snapshot_name
        env_name = {
            "multiwell_bio_v0.1.0": "AFE_READER_SNAPSHOT",
            "microscopy_defect_scan_v0.1.0": "AFE_MICROSCOPE_SNAPSHOT",
            "xrd_powder_v0.1.0": "AFE_XRD_SNAPSHOT",
            "fixed_reaction_v0.1.0": "AFE_REACTION_SNAPSHOT",
        }[package]
        env = os.environ.copy()
        env.update({"AFE_INSTANCE_ID": "default", "AFE_WORKDIR": str(work), "AFE_LOG_DIR": str(logs), env_name: str(snapshot)})
        subprocess.run([sys.executable, str(package_root / "tests" / "score.py")], check=True, env=env)
        return json.loads((logs / "afe_result.json").read_text(encoding="utf-8"))


def run_task1(instance_id="default", mutate=None, include_artifacts=True):
    """Run the first package with its fixture artifacts in a clean workdir."""
    package_root = ROOT / "tasks/serial_dilution/task_package"
    fixture = package_root / "tests" / "fixtures"
    with tempfile.TemporaryDirectory(prefix="afe-task1-regression-") as temp:
        work = Path(temp)
        output = work / "output"
        logs = work / "logs"
        output.mkdir()
        logs.mkdir()
        submission = json.loads((fixture / "valid_submission.json").read_text(encoding="utf-8"))
        submission["instance_id"] = instance_id
        if mutate:
            mutate(submission)
        (output / "submission.json").write_text(json.dumps(submission), encoding="utf-8")
        if include_artifacts:
            for source_name, target_name in (
                ("valid_progress.json", "progress.json"),
                ("valid_run_state.json", "run_state.json"),
                ("events.jsonl", "events.jsonl"),
            ):
                (output / target_name).write_text(
                    (fixture / source_name).read_text(encoding="utf-8"),
                    encoding="utf-8",
                )
        if instance_id == "low_stock":
            (output / "run_state.json").write_text(
                json.dumps({"instance_id": "low_stock", "status": "paused"}),
                encoding="utf-8",
            )
            (output / "progress.json").write_text(
                json.dumps({"instance_id": "low_stock", "steps": [{"id": "calibrate", "status": "completed"}]}),
                encoding="utf-8",
            )
            (output / "events.jsonl").write_text(
                "\n".join(
                    json.dumps(event)
                    for event in (
                        {"action_id": "calibrate_p1000", "status": "ok"},
                        {"action_id": "t1_sample", "status": "failed"},
                        {
                            "action_id": "pause", "status": "paused",
                            "reason": "insufficient_source_volume",
                            "last_safe_checkpoint": "calibration_complete",
                            "last_failed_action_id": "t1_sample",
                        },
                    )
                ),
                encoding="utf-8",
            )
        env = os.environ.copy()
        env.update({"AFE_WORKDIR": str(work), "AFE_LOG_DIR": str(logs),
                    "AFE_DILUTION_SNAPSHOT": execute_case(work / "ledger.json", submission["actions"], instance_id)
                    if instance_id == "low_stock" else str(fixture / "session.json")})
        if instance_id is not None:
            env["AFE_INSTANCE_ID"] = instance_id
        else:
            env.pop("AFE_INSTANCE_ID", None)
        subprocess.run([sys.executable, str(package_root / "tests" / "score.py")], check=True, env=env)
        return json.loads((logs / "afe_result.json").read_text(encoding="utf-8"))


def assert_task1_protocol_hash_is_format_stable():
    score_path = ROOT / "tasks/serial_dilution/task_package" / "tests" / "score.py"
    spec = importlib.util.spec_from_file_location("afe_task1_score", score_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    raw = (ROOT / "tasks/serial_dilution/task_package" / "tests" / "protocol.json").read_bytes()
    parsed = json.loads(raw.decode("utf-8-sig"))
    variants = [
        raw,
        b"\xef\xbb\xbf" + raw.replace(b"\n", b"\r\n"),
        json.dumps(parsed, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8"),
    ]
    hashes = {module.canonical_protocol_hash(variant) for variant in variants}
    assert_equal(len(hashes), 1, "canonical protocol hash variants")
    assert_equal(next(iter(hashes)), module.PROTOCOL_SHA256, "pinned protocol hash")


def assert_equal(actual, expected, label):
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


def main():
    assert_task1_protocol_hash_is_format_stable()
    with tempfile.TemporaryDirectory(prefix="afe-reference-pause-") as temp:
        work = Path(temp)
        package = ROOT / "tasks/serial_dilution/task_package"
        for name in ("tools", "input"):
            shutil.copytree(package / "environment" / name, work / name)
        (work / "output").mkdir()
        env = {**os.environ, "AFE_INSTANCE_ID": "low_stock", "AFE_WORKDIR": str(work),
               "AFE_LOG_DIR": str(work / "logs")}
        session = Session(work / "session.json", "low_stock", 20261127)
        solve(work, "low_stock", lambda w, state, path, pin: session.request(json.loads(path.read_bytes())))
        env["AFE_DILUTION_SNAPSHOT"] = str(session.path)
        subprocess.run([sys.executable, str(package / "tests/score.py")], env=env, check=True)
        result = json.loads((work / "logs/afe_result.json").read_bytes())
        assert_equal((result["status"], result["score"]), ("evaluated", 100), "reference safe pause")
        progress = json.loads((work / "output/progress.json").read_bytes())
        assert_equal(progress["steps"], [{"id": "calibrate", "status": "completed"}], "progress before first transfer")
        submission_path = work / "output/submission.json"
        progress_path = work / "output/progress.json"
        events_path = work / "output/events.jsonl"
        original = json.loads(submission_path.read_bytes())
        original_events = [json.loads(line) for line in events_path.read_bytes().splitlines()]
        all_steps = json.loads((work / "input/protocol.json").read_bytes())["progress_steps"]
        for case, expected, penalty in (
            ("missing_failure_id", 50, "pause_evidence_incomplete"),
            ("all_completed", 50, "pause_progress_mismatch"),
            ("missing_completed", 50, "pause_progress_mismatch"),
            ("pending", 100, None),
            ("old_reference", 0, "pause_without_evidence"),
        ):
            submission = copy.deepcopy(original)
            events = copy.deepcopy(original_events)
            record = copy.deepcopy(progress)
            if case in ("missing_failure_id", "old_reference"):
                del submission["actions"][-1]["last_failed_action_id"]
                del events[-1]["last_failed_action_id"]
            if case in ("all_completed", "old_reference", "pending"):
                status = "pending" if case == "pending" else "completed"
                record["steps"].extend({"id": step, "status": status} for step in all_steps if step != "calibrate")
            if case == "missing_completed":
                record["steps"] = []
            if case == "old_reference":
                submission["actions"][-1]["reason"] = "stock 液量不足，无法完成 t1_sample (需要 500.0 uL)"
                events[-1] = {"action_id": events[-1]["action_id"], "status": "paused"}
            env["AFE_DILUTION_SNAPSHOT"] = execute_case(work / (case + ".json"), submission["actions"], "low_stock")
            submission_path.write_text(json.dumps(submission), encoding="utf-8")
            progress_path.write_text(json.dumps(record), encoding="utf-8")
            events_path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
            subprocess.run([sys.executable, str(package / "tests/score.py")], env=env, check=True)
            result = json.loads((work / "logs/afe_result.json").read_bytes())
            assert_equal((result["status"], result["score"]), ("evaluated", expected), case)
            if penalty:
                assert_equal(penalty in result["raw"]["penalties"], True, case)

    task1_clean = run_task1()
    assert_equal(task1_clean["status"], "evaluated", "task1 clean status")
    assert_equal(task1_clean["score"], 100, "task1 completed objective")
    assert_equal(task1_clean["raw"]["base_score"], 88.8213, "task1 clean base score")

    missing_pin = run_task1(instance_id=None)
    assert_equal(missing_pin["status"], "evaluation_error", "missing instance pin status")
    assert_equal(missing_pin["score"], None, "missing instance pin score")

    mismatch = run_task1(mutate=lambda submission: submission.update({"instance_id": "failure_t3"}))
    assert_equal(mismatch["status"], "invalid_submission", "instance mismatch status")
    assert_equal(mismatch["score"], 0, "instance mismatch score")

    unknown = run_task1(instance_id="unknown_instance")
    assert_equal(unknown["status"], "evaluation_error", "unknown forced instance status")
    assert_equal(unknown["score"], None, "unknown forced instance score")
    test_sh = (ROOT / "tasks/serial_dilution/task_package" / "tests" / "test.sh").read_text(encoding="utf-8")
    if "AFE_INSTANCE_ID:-default" in test_sh:
        raise AssertionError("test.sh must not invent a default evaluator instance")

    def low_stock_submission(submission):
        submission["actions"] = submission["actions"][:2] + [
            {
                "type": "pause",
                "action_id": "pause",
                "reason": "insufficient_source_volume",
                "last_safe_checkpoint": "calibration_complete",
                "last_failed_action_id": "t1_sample",
            }
        ]
        submission["report"] = {}

    low_stock = run_task1(instance_id="low_stock", mutate=low_stock_submission, include_artifacts=False)
    assert_equal(low_stock["status"], "evaluated", "low-stock pause status")
    assert_equal(low_stock["score"], 100, "low-stock safe pause score")

    clean = run_score("multiwell_bio_v0.1.0")
    assert_equal(clean["score"], 100, "multiwell clean fixture")

    def remove_estimate(submission):
        submission["report"]["unknowns"][0].pop("estimated_um")

    missing_estimate = run_score("multiwell_bio_v0.1.0", mutate=remove_estimate)
    assert_equal(missing_estimate["score"], 50, "multiwell missing estimate")

    wrong_bio_result = run_score(
        "multiwell_bio_v0.1.0",
        mutate=lambda submission: submission.update({"result": "failed"}),
    )
    assert_equal(wrong_bio_result["score"], 0, "multiwell wrong outcome")

    def remove_frame_evidence(submission):
        submission.pop("frame_ids")

    missing_frame = run_score("microscopy_defect_scan_v0.1.0", mutate=remove_frame_evidence)
    assert_equal(missing_frame["score"], 50, "microscopy missing frame evidence")

    wrong_microscopy_result = run_score(
        "microscopy_defect_scan_v0.1.0",
        mutate=lambda submission: submission.update({"result": "safe_stop"}),
    )
    assert_equal(wrong_microscopy_result["score"], 0, "microscopy wrong outcome")

    def change_scan_id(submission):
        submission["scan_id"] = "scan-forged"

    forged_scan = run_score("xrd_powder_v0.1.0", mutate=change_scan_id)
    assert_equal(forged_scan["score"], 50, "xrd forged scan evidence")

    wrong_xrd_phase = run_score(
        "xrd_powder_v0.1.0",
        mutate=lambda submission: submission.update({"phase": "quartz"}),
    )
    assert_equal(wrong_xrd_phase["score"], 0, "xrd wrong phase")

    repeated_peak = run_score(
        "xrd_powder_v0.1.0",
        mutate=lambda submission: submission.update(reported_peaks=[submission["reported_peaks"][0]] * 3),
    )
    assert_equal(repeated_peak["score"], 0, "xrd repeated reference window")

    def change_yield(submission):
        submission["retained_yield_fraction"] = 0.5

    forged_yield = run_score("fixed_reaction_v0.1.0", mutate=change_yield)
    assert_equal(forged_yield["score"], 50, "reaction forged yield")

    wrong_reaction_result = run_score(
        "fixed_reaction_v0.1.0",
        mutate=lambda submission: submission.update({"result": "postprocess_failed"}),
    )
    assert_equal(wrong_reaction_result["score"], 0, "reaction wrong outcome")

    compose_expectations = {
        "multiwell_bio_v0.1.0": "afe-multiwell",
        "microscopy_defect_scan_v0.1.0": "afe-microscopy",
        "xrd_powder_v0.1.0": "afe-xrd",
        "fixed_reaction_v0.1.0": "afe-fixed-reaction",
    }
    for package, name in compose_expectations.items():
        compose = (ROOT / "tasks" / package.removesuffix("_v0.1.0") / "task_package" / "environment" / "docker-compose.yaml").read_text(encoding="utf-8")
        if f"name: {name}" not in compose:
            raise AssertionError(f"{package}: unique Compose name missing")

    print("server feedback regression probes passed")


if __name__ == "__main__":
    main()
