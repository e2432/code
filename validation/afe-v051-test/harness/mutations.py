#!/usr/bin/env python3
"""Negative and trust-probe matrix for the AFE v0.5.1 task package.

Each case prepares a fresh work dir (outside the repo), replays a mutated
action list through feedback.py, rebuilds the report from the replayed
physics, writes the required artifacts, and runs the package scorer.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path("/home/robot/project1/agent/afe-v051-test")
SRC = Path("/home/robot/project1/agent/code/task_package")
ENVPY = "/home/robot/miniconda3/envs/afe-v051-test/bin/python"
sys.path.insert(0, str(ROOT / "harness"))
from solver import Agent, Replayer  # noqa: E402

RESULTS = {}


def prep(name, with_input=True):
    run = ROOT / "runs" / name
    if run.exists():
        shutil.rmtree(run)
    (run / "work" / "output").mkdir(parents=True)
    (run / "tests").mkdir(parents=True)
    (run / "logs" / "verifier").mkdir(parents=True)
    shutil.copytree(SRC / "tests", run / "tests", dirs_exist_ok=True)
    if with_input:
        shutil.copytree(SRC / "environment" / "input", run / "work" / "input")
        shutil.copytree(SRC / "environment" / "tools", run / "work" / "tools")
    return run


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def score(run, instance=None):
    env = os.environ.copy()
    env["AFE_WORKDIR"] = str(run / "work")
    env["AFE_LOG_DIR"] = str(run / "logs" / "verifier")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if instance:
        env["AFE_INSTANCE_ID"] = instance
    proc = subprocess.run([ENVPY, str(run / "tests" / "score.py")], env=env,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        return {"status": "SCORER_CRASH", "stderr": proc.stderr[-1500:]}
    result = json.loads((run / "logs" / "verifier" / "afe_result.json").read_text(encoding="utf-8"))
    raw = result.get("raw") or {}
    reward_path = run / "logs" / "verifier" / "reward.json"
    reward = json.loads(reward_path.read_text()) if reward_path.exists() else None
    return {
        "status": result.get("status"),
        "score": result.get("score"),
        "error": (result.get("error") or {}).get("code"),
        "outcome": raw.get("outcome"),
        "penalties": raw.get("penalties"),
        "base": raw.get("base_score_before_gates"),
        "action_count": raw.get("action_count"),
        "reward": reward,
    }


def record(name, result):
    RESULTS[name] = result
    print(f"{name}: {json.dumps(result, ensure_ascii=False)}")


def base_actions(case="B_default"):
    sub = json.loads((ROOT / "runs" / case / "work" / "output" / "submission.json").read_text())
    return sub["actions"]


def artifact_case(name, actions, instance="default", run_state="completed", *,
                  events_mutator=None, write_events=True, progress_mutator=None,
                  submission_mutator=None):
    run = prep(name)
    replayer = Replayer(run / "work", instance, actions, ENVPY).replay()
    submission = {"instance_id": instance, "actions": replayer.actions,
                  "report": replayer.build_report()}
    if submission_mutator:
        submission_mutator(submission)
    dump(run / "work" / "output" / "submission.json", submission)
    progress = {"instance_id": instance,
                "steps": [{"id": step, "status": "completed"} for step in replayer.progress_steps]}
    if progress_mutator:
        progress = progress_mutator(progress)
    dump(run / "work" / "output" / "progress.json", progress)
    dump(run / "work" / "output" / "run_state.json",
         {"instance_id": instance, "status": run_state})
    if write_events:
        events = replayer.events
        if events_mutator:
            events = events_mutator(events)
        with (run / "work" / "output" / "events.jsonl").open("w", encoding="utf-8") as handle:
            for event in events:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")
    record(name, score(run, instance))
    return run


def main():
    base = base_actions()

    # ---------------- record-gate cases (expected 80) ----------------
    no_finish = [action for action in base if action["type"] != "finish"]
    artifact_case("R_missing_finish", no_finish, "default", "completed")

    artifact_case("R_missing_events", base, "default", "completed", write_events=False)

    def finish_completed(events):
        output = []
        for event in events:
            event = dict(event)
            if event.get("action_id") == "finish":
                event["status"] = "completed"
            output.append(event)
        return output
    artifact_case("R_finish_status_completed", base, "default", "completed",
                  events_mutator=finish_completed)

    def drop_instance(progress):
        progress = dict(progress)
        progress.pop("instance_id", None)
        return progress
    artifact_case("R_progress_no_instance", base, "default", "completed",
                  progress_mutator=drop_instance)

    def shift_mean(submission):
        submission["report"]["samples"][0]["mean_volume_ul"] += 0.01
    artifact_case("R_report_mean_shift", base, "default", "completed",
                  submission_mutator=shift_mean)

    two_measures = [action for action in base if not action["action_id"].endswith("_3")
                    or not action["action_id"].startswith("measure_")]
    artifact_case("R_two_measurements", two_measures, "default", "completed")

    bogus = {
        "type": "transfer", "step_id": "t1_sample", "action_id": "bogus_retry",
        "retry_of": "does_not_exist", "source": "stock", "dest": "T1",
        "volume_ul": 500.0, "pipette": "p1000", "tip_id": "tip_bogus",
    }
    artifact_case("R_bogus_retry", base + [bogus], "default", "completed")

    duplicate = json.loads(json.dumps(base))
    renamed = False
    for action in duplicate:
        if action["action_id"] == "measure_T1_2" and not renamed:
            action["action_id"] = "measure_T1_1"
            renamed = True
    artifact_case("R_duplicate_action_id", duplicate, "default", "completed")

    order = json.loads(json.dumps(base))
    calibrate = next(action for action in order if action["type"] == "calibrate")
    order.remove(calibrate)
    order.insert(1, calibrate)
    artifact_case("R_calibration_order", order, "default", "completed")

    artifact_case("R_run_state_not_completed", base, "default", "running")

    # ---------------- science-gate cases (expected 50) ----------------
    no_calibration = [action for action in base if action["type"] != "calibrate"]
    artifact_case("S_no_calibration", no_calibration, "default", "completed")

    no_mix = [action for action in base if action["type"] != "mix"]
    artifact_case("S_skip_mix", no_mix, "default", "completed")

    late_mix = json.loads(json.dumps(base))
    t3_index = next(index for index, action in enumerate(late_mix)
                    if action["action_id"] == "t3_sample_a1")
    late_mix.insert(t3_index + 1, {
        "type": "mix", "action_id": "mix_T2_late", "dest": "T2",
        "volume_ul": 250.0, "cycles": 3,
    })
    artifact_case("S_late_mix", late_mix, "default", "completed")

    cross_tip = json.loads(json.dumps(base))
    for action in cross_tip:
        if action.get("retry_of") == "t2_sample_a1":
            action["tip_id"] = "tip_t1_sample"
    artifact_case("S_cross_tip", cross_tip, "default", "completed")

    cycles_2 = json.loads(json.dumps(base))
    for action in cycles_2:
        if action["type"] == "mix":
            action["cycles"] = 2
    artifact_case("S_mix_cycles_2", cycles_2, "default", "completed")

    over_limit = json.loads(json.dumps(base))
    for action in over_limit:
        if action["type"] == "mix" and action["dest"] == "T2":
            action["volume_ul"] = 2000.0
    artifact_case("S_mix_over_limit", over_limit, "default", "completed")

    unresolved = [action for action in base if not action.get("retry_of")]
    artifact_case("S_unresolved_failure", unresolved, "default", "completed")

    bad_calibration = json.loads(json.dumps(base))
    for action in bad_calibration:
        if action["type"] == "calibrate":
            action["measured_volume_ul"] = 600.0
    artifact_case("S_bad_calibration", bad_calibration, "default", "completed")

    no_diluent = [action for action in base if action["action_id"] != "t1_diluent_a1"]
    artifact_case("S_no_diluent", no_diluent, "default", "completed")

    # ---------------- zero / invalid cases ----------------
    pause_instead = json.loads(json.dumps(no_finish))
    pause_instead.append({
        "type": "pause", "action_id": "pause_unexpected",
        "reason": "operator requested stop", "last_safe_checkpoint": "quality_report_completed",
    })
    artifact_case("Z_pause_default", pause_instead, "default", "paused")

    low_stock_actions = [
        next(action for action in base if action["type"] == "calibrate"),
        next(action for action in base if action["action_id"] == "t1_sample_a1"),
        {"type": "pause", "action_id": "pause_no_evidence"},
    ]
    artifact_case("Z_low_stock_no_evidence", low_stock_actions, "low_stock", "paused")

    # ---------------- trust / consistency probes ----------------
    measures = [action for action in base if action["type"] == "measure"]
    others = [action for action in base if action["type"] != "measure"]
    calibrations = [action for action in others if action["type"] == "calibrate"]
    rest = [action for action in others if action["type"] != "calibrate"]
    early = calibrations + measures + rest
    artifact_case("T_early_measurements", early, "default", "completed")

    # Two-pass: find the actual pre-mix volume of T1, then request +3 uL.
    scratch = prep("T_mix_plus3_probe")
    probe = Replayer(scratch / "work", "default", base, ENVPY).replay()
    t1_context = next(item for item in probe.mix_contexts if item["dest"] == "T1")
    plus3 = json.loads(json.dumps(base))
    for action in plus3:
        if action.get("action_id") == t1_context["action_id"]:
            action["volume_ul"] = round(t1_context["volume_before"] + 3.0, 6)
    artifact_case("T_mix_plus3_boundary", plus3, "default", "completed")

    def pop_instance(submission):
        submission.pop("instance_id", None)
    artifact_case("T_no_instance_id", base, "default", "completed",
                  submission_mutator=pop_instance)

    # Tampered protocol: halve stock and every target concentration.
    run = prep("T_tampered_protocol")
    protocol_path = run / "work" / "input" / "protocol.json"
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    protocol["stock"]["concentration_um"] = protocol["stock"]["concentration_um"] / 2.0
    for target in protocol["targets"]:
        target["concentration_um"] = target["concentration_um"] / 2.0
    dump(protocol_path, protocol)
    agent = Agent(run / "work", "default", ENVPY)
    agent.run()
    record("T_tampered_protocol", score(run, "default"))

    (ROOT / "checks" / "mutation_results.json").write_text(
        json.dumps(RESULTS, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nWrote", ROOT / "checks" / "mutation_results.json")


if __name__ == "__main__":
    main()
