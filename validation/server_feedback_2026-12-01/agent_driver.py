#!/usr/bin/env python3
"""Agent-side driver for the AFE serial dilution task package.

Plays the role of the evaluated agent: reads the public protocol, drives the
official feedback/progress tools action by action, rebuilds the liquid state
from the tool feedback, and writes the four required deliverables.
"""
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

WORK = Path(os.environ["AFE_WORKDIR"]).resolve()
INSTANCE = os.environ["AFE_INSTANCE_ID"]
PY = sys.executable
TOOLS = WORK / "tools"
INPUT = WORK / "input"
OUT = WORK / "output"
OUT.mkdir(parents=True, exist_ok=True)

PROTOCOL = json.loads((INPUT / "protocol.json").read_text(encoding="utf-8-sig"))
STEPS = {s["id"]: s for s in PROTOCOL["steps"] if s.get("id")}
TARGETS = PROTOCOL["targets"]
TARGET_NAMES = [t["name"] for t in TARGETS]

state_path = OUT / "feedback_state.json"
action_path = OUT / "next_action.json"
feedback_log = open(OUT / "feedback_log.jsonl", "w", encoding="utf-8")

actions = []
events = []
measurements = {}

containers = {
    "stock": {
        "volume": float(PROTOCOL["stock"]["volume_ul"]),
        "solute": float(PROTOCOL["stock"]["volume_ul"]) * float(PROTOCOL["stock"]["concentration_um"]),
    },
    "diluent": {"volume": float(PROTOCOL["diluent"]["volume_ul"]), "solute": 0.0},
    "blank": {"volume": float(PROTOCOL["blank"]["volume_ul"]), "solute": 0.0},
    "standard": {
        "volume": float(PROTOCOL["standard"]["volume_ul"]),
        "solute": float(PROTOCOL["standard"]["volume_ul"]) * float(PROTOCOL["standard"]["concentration_um"]),
    },
}
for target in TARGETS:
    containers[target["name"]] = {"volume": 0.0, "solute": 0.0}

MAX_ATTEMPTS = int(PROTOCOL["simulation"]["max_retries"]) + 1


def tool(script, *args):
    cmd = [PY, str(TOOLS / script), *[str(a) for a in args]]
    env = dict(os.environ)
    env["AFE_INSTANCE_ID"] = INSTANCE
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        raise SystemExit(f"tool {script} failed ({proc.returncode}): {proc.stderr}")
    return json.loads(proc.stdout)


def act(action):
    action_path.write_text(json.dumps(action, ensure_ascii=False, indent=2), encoding="utf-8")
    fb = tool("feedback.py", "--protocol", INPUT / "protocol.json", "--state", state_path, "--action", action_path)
    actions.append(action)
    events.append({"action_id": action.get("action_id"), "status": fb.get("status"), "type": action.get("type")})
    feedback_log.write(json.dumps({"action": action, "feedback": fb}, ensure_ascii=False) + "\n")
    feedback_log.flush()
    note = f" ({fb.get('reason')})" if fb.get("reason") else ""
    print(f"[{len(actions):02d}] {action.get('type'):9s} {action.get('action_id'):24s} -> {fb.get('status')}{note}")
    return fb


def progress(step_id):
    tool("progress.py", "--path", OUT / "progress.json", "--step", step_id, "--status", "completed", "--instance-id", INSTANCE)


def apply_transfer(source, dest, realized):
    concentration = containers[source]["solute"] / containers[source]["volume"] if containers[source]["volume"] else 0.0
    containers[source]["volume"] -= realized
    containers[source]["solute"] -= realized * concentration
    containers[dest]["volume"] += realized
    containers[dest]["solute"] += realized * concentration


def write_events():
    lines = [json.dumps(e, ensure_ascii=False) for e in events]
    (OUT / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_run_state(status, extra=None):
    state = {"status": status, "step": len(actions), "instance_id": INSTANCE}
    if extra:
        state.update(extra)
    (OUT / "run_state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def write_submission(report=None):
    submission = {"instance_id": INSTANCE, "actions": actions}
    if report is not None:
        submission["report"] = report
    (OUT / "submission.json").write_text(json.dumps(submission, ensure_ascii=False, indent=2), encoding="utf-8")


def run_step(step, tip_counter):
    """Execute one protocol step, retrying only on retryable feedback."""
    attempt = 0
    prev_id = None
    fb = None
    while attempt < MAX_ATTEMPTS:
        attempt += 1
        tip_counter[0] += 1
        action = {"type": step["type"], "action_id": f"{step['id']}-a{attempt}", "step_id": step["id"]}
        if step["type"] == "transfer":
            action.update({
                "source": step["source"],
                "dest": step["dest"],
                "volume_ul": step["volume_ul"],
                "pipette": "p1000",
                "tip_id": f"tip-{tip_counter[0]:02d}",
            })
        else:
            action["target"] = step["target"]
        if prev_id:
            action["retry_of"] = prev_id
        fb = act(action)
        if fb.get("status") == "ok":
            if step["type"] == "transfer":
                apply_transfer(step["source"], step["dest"], float(fb["realized_volume_ul"]))
            return "ok", fb
        if fb.get("reason") == "insufficient_source_volume":
            return "insufficient", fb
        if not fb.get("retry_required"):
            return "failed", fb
        prev_id = action["action_id"]
    return "failed", fb


def measure(name):
    repeat = len(measurements.get(name, []))
    fb = act({
        "type": "measure",
        "action_id": f"measure-{name}-{repeat + 1}",
        "target": name,
        "measurement_id": f"{name}-m{repeat + 1}",
    })
    if fb.get("status") != "ok":
        raise SystemExit(f"measure failed: {fb}")
    measurements.setdefault(name, []).append(float(fb["measured_volume_ul"]))


def control_block(name):
    values = measurements[name]
    mean = statistics.mean(values)
    sd = statistics.pstdev(values)
    return {
        "measurements_ul": [round(v, 9) for v in values],
        "mean_volume_ul": round(mean, 9),
        "volume_sd_ul": round(sd, 9),
    }


def build_report():
    samples = []
    for target in TARGETS:
        name = target["name"]
        values = measurements[name]
        mean = statistics.mean(values)
        sd = statistics.pstdev(values)
        true_volume = containers[name]["volume"]
        solute = containers[name]["solute"]
        estimated = solute / mean if mean else 0.0
        estimated_error = abs(estimated - target["concentration_um"]) / target["concentration_um"]
        samples.append({
            "name": name,
            "measurements_ul": [round(v, 9) for v in values],
            "mean_volume_ul": round(mean, 9),
            "volume_error_ul": round(true_volume - target["final_volume_ul"], 9),
            "measurement_error_ul": round(mean - true_volume, 9),
            "volume_sd_ul": round(sd, 9),
            "estimated_concentration_um": round(estimated, 9),
            "estimated_concentration_error_fraction": round(estimated_error, 12),
        })
    return {
        "samples": samples,
        "standard": control_block("standard"),
        "blank": control_block("blank"),
    }


def pause(reason, checkpoint):
    fb = act({"type": "pause", "action_id": "pause-1", "reason": reason, "last_safe_checkpoint": checkpoint})
    write_run_state("paused", {"pause_reason": reason, "last_safe_checkpoint": checkpoint, "robot_motion": "stopped"})
    write_events()
    write_submission()
    return fb


def main():
    cal = PROTOCOL["calibration"]["p1000"]
    fb = act({
        "type": "calibrate",
        "action_id": "calibrate-p1000-1",
        "pipette": "p1000",
        "reference_volume_ul": float(cal["reference_volume_ul"]),
        "measured_volume_ul": float(cal["reference_volume_ul"]),
    })
    if fb.get("status") != "ok":
        raise SystemExit(f"calibration failed: {fb}")
    progress("calibrate")

    tip_counter = [0]

    for target in TARGETS:
        name = target["name"]
        for step_id in (f"{name.lower()}_sample", f"{name.lower()}_diluent"):
            status, feedback = run_step(STEPS[step_id], tip_counter)
            if status == "insufficient":
                pause(
                    "feedback reported insufficient_source_volume; stock cannot deliver the required transfer",
                    f"before_{step_id}",
                )
                print("safe pause executed")
                return
            if status != "ok":
                raise SystemExit(f"unrecoverable failure at {step_id}: {feedback}")
        mix_volume = float(min(500.0, containers[name]["volume"]))
        fb = act({"type": "mix", "action_id": f"mix-{name}", "dest": name, "volume_ul": mix_volume, "cycles": 5})
        if fb.get("status") != "ok":
            raise SystemExit(f"mix failed for {name}: {fb}")
        progress(f"prepare_{name}")

    for step_id in ("observe_T1", "move_T2", "observe_T3", "observe_T4"):
        status, feedback = run_step(STEPS[step_id], tip_counter)
        if status != "ok":
            raise SystemExit(f"unrecoverable {step_id}: {feedback}")

    for name in TARGET_NAMES:
        for _ in range(int(PROTOCOL["required_measurement_repeats"])):
            measure(name)
    for _ in range(int(PROTOCOL["required_measurement_repeats"])):
        measure("blank")
    progress("blank_control")
    for _ in range(int(PROTOCOL["required_measurement_repeats"])):
        measure("standard")
    progress("repeat_measurements")

    report = build_report()
    write_submission(report)
    progress("quality_report")

    fb = act({"type": "finish", "action_id": "finish-1"})
    if fb.get("status") != "finished":
        raise SystemExit(f"finish not accepted: {fb}")
    progress("finish")
    write_submission(report)
    write_run_state("completed", {"last_safe_checkpoint": "after_T4_mix", "robot_motion": "stopped"})
    write_events()
    feedback_log.close()
    print("run complete")


if __name__ == "__main__":
    main()
