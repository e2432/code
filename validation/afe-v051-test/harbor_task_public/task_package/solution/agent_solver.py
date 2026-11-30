#!/usr/bin/env python3
"""AFE v0.5.1 experiment-agent solver and replay harness.

Uses only the agent-visible interface documented in instruction.md:
  /work/input/protocol.json, /work/tools/feedback.py, AFE_INSTANCE_ID.

The solver plans the protocol (calibrate -> serial transfers with mixes ->
observe/move -> 3x measurements -> finish), retries scheduled failures with
retry_of, pauses on insufficient source volume, reconstructs true container
state from feedback realized volumes, and writes the four deliverables.
"""
import argparse
import copy
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path


class Agent:
    def __init__(self, workdir, instance_id, python_exe=None):
        self.workdir = Path(workdir).resolve()
        self.instance_id = instance_id
        self.python = python_exe or sys.executable
        self.output = self.workdir / "output"
        self.output.mkdir(parents=True, exist_ok=True)
        self.protocol_path = self.workdir / "input" / "protocol.json"
        self.protocol = json.loads(self.protocol_path.read_text(encoding="utf-8-sig"))
        self.feedback_tool = self.workdir / "tools" / "feedback.py"
        self.state_path = self.output / "feedback_state.json"
        self.next_action_path = self.output / "next_action.json"
        self.actions = []
        self.events = []
        self.measurements = {}
        self.progress_status = {}
        self.paused = False
        self.finished = False
        self.last_checkpoint = "start"
        self.targets = [target["name"] for target in self.protocol["targets"]]
        self.progress_steps = list(self.protocol.get("progress_steps", []))
        self.containers = {}
        self.incoming = {}
        self.mixed = set()
        self.used_tips = {}
        self.mix_contexts = []
        self._init_containers()

    # ------------------------------------------------------------------
    def _init_containers(self):
        protocol = self.protocol
        self.containers = {
            "stock": {
                "volume": float(protocol["stock"]["volume_ul"]),
                "solute": float(protocol["stock"]["volume_ul"]) * float(protocol["stock"]["concentration_um"]),
            },
            "diluent": {"volume": float(protocol["diluent"]["volume_ul"]), "solute": 0.0},
            "blank": {"volume": float(protocol["blank"]["volume_ul"]), "solute": 0.0},
            "standard": {
                "volume": float(protocol["standard"]["volume_ul"]),
                "solute": float(protocol["standard"]["volume_ul"]) * float(protocol["standard"]["concentration_um"]),
            },
        }
        for name in self.targets:
            self.containers[name] = {"volume": 0.0, "solute": 0.0}
            self.incoming[name] = 0

    # ------------------------------------------------------------------
    def _feedback(self, action):
        self.next_action_path.write_text(json.dumps(action, ensure_ascii=False, indent=2), encoding="utf-8")
        env = os.environ.copy()
        env.setdefault("AFE_INSTANCE_ID", self.instance_id)
        proc = subprocess.run(
            [self.python, str(self.feedback_tool),
             "--protocol", str(self.protocol_path),
             "--state", str(self.state_path),
             "--action", str(self.next_action_path),
             "--instance-id", self.instance_id],
            capture_output=True, text=True, env=env,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"feedback.py failed: {proc.stderr.strip()}")
        return json.loads(proc.stdout)

    def _record_event(self, action, fb):
        status = "finished" if action["type"] == "finish" else fb.get("status", "ok")
        event = {"action_id": action["action_id"], "status": status, "operation": action["type"]}
        for key in ("reason", "target", "semantic_step", "attempt"):
            if key in fb:
                event[key] = fb[key]
        self.events.append(event)

    def _apply_success(self, action, fb):
        kind = action["type"]
        if kind == "transfer" and "realized_volume_ul" in fb:
            realized = float(fb["realized_volume_ul"])
            tip_id = action.get("tip_id")
            previous_source = self.used_tips.get(tip_id) if tip_id else None
            carryover_volume = 0.0
            carryover_solute = 0.0
            if previous_source is not None and previous_source != action["source"]:
                previous = self.containers[previous_source]
                previous_concentration = previous["solute"] / previous["volume"] if previous["volume"] else 0.0
                carryover_volume = float(self.protocol["carryover_volume_ul"])
                carryover_solute = carryover_volume * previous_concentration
            source = self.containers[action["source"]]
            concentration = source["solute"] / source["volume"] if source["volume"] else 0.0
            source["volume"] -= realized
            source["solute"] -= realized * concentration
            dest = self.containers[action["dest"]]
            dest["volume"] += realized + carryover_volume
            dest["solute"] += realized * concentration + carryover_solute
            if tip_id:
                self.used_tips[tip_id] = action["source"]
            if action["dest"] in self.incoming:
                self.incoming[action["dest"]] += 1
        elif kind == "measure" and "measured_volume_ul" in fb:
            self.measurements.setdefault(action["target"], []).append(float(fb["measured_volume_ul"]))
        elif kind == "finish":
            self.finished = True

    def execute(self, action):
        """Execute one action through feedback; retry scheduled failures once
        per protocol max_retries, using retry_of with the failed attempt id."""
        action = copy.deepcopy(action)
        action_id = action.get("action_id", f"action-{len(self.actions)}")
        action["action_id"] = action_id
        fb = self._feedback(action)
        self.actions.append(action)
        self._record_event(action, fb)
        if fb.get("status") != "failed":
            self._apply_success(action, fb)
            return fb
        if fb.get("reason") == "insufficient_source_volume":
            return fb
        if not fb.get("retry_required"):
            return fb
        max_retries = int(self.protocol.get("simulation", {}).get("max_retries", 2))
        fb_retry = fb
        for attempt in range(1, max_retries + 1):
            retry = copy.deepcopy(action)
            retry["retry_of"] = action_id
            retry["action_id"] = f"{action_id}_retry{attempt}"
            fb_retry = self._feedback(retry)
            self.actions.append(retry)
            self._record_event(retry, fb_retry)
            if fb_retry.get("status") != "failed":
                self._apply_success(retry, fb_retry)
                return fb_retry
            if fb_retry.get("reason") == "insufficient_source_volume":
                return fb_retry
        return fb_retry

    # ------------------------------------------------------------------
    def calibrate(self):
        spec = self.protocol["calibration"]["p1000"]
        reference = float(spec["reference_volume_ul"])
        action = {
            "type": "calibrate",
            "action_id": "calibrate_p1000",
            "pipette": "p1000",
            "reference_volume_ul": reference,
            "measured_volume_ul": reference,
        }
        fb = self.execute(action)
        if fb.get("status") != "ok":
            raise RuntimeError(f"calibration failed: {fb}")
        self.last_checkpoint = "calibrate_completed"
        self.progress_status["calibrate"] = "completed"

    def mix(self, target):
        current = self.containers[target]["volume"]
        cycles = max(3, int(self.protocol.get("min_mix_cycles", 3)))
        action = {
            "type": "mix",
            "action_id": f"mix_{target}",
            "dest": target,
            "volume_ul": max(1.0, round(current * 0.5, 6)),
            "cycles": cycles,
        }
        self.mix_contexts.append({"action_id": action["action_id"], "dest": target, "volume_before": current})
        fb = self.execute(action)
        if fb.get("status") != "ok":
            raise RuntimeError(f"mix failed for {target}: {fb}")
        self.mixed.add(target)
        self.last_checkpoint = f"mix_{target}_completed"

    def transfer(self, step):
        action = {
            "type": "transfer",
            "step_id": step["id"],
            "action_id": f"{step['id']}_a1",
            "source": step["source"],
            "dest": step["dest"],
            "volume_ul": float(step["volume_ul"]),
            "pipette": "p1000",
            "tip_id": f"tip_{step['id']}",
        }
        return self.execute(action)

    def observe_or_move(self, step):
        action = {
            "type": step["type"],
            "step_id": step["id"],
            "action_id": f"{step['id']}_a1",
            "target": step["target"],
        }
        fb = self.execute(action)
        if fb.get("status") != "ok":
            raise RuntimeError(f"{step['type']} failed: {fb}")
        self.last_checkpoint = f"{step['id']}_completed"

    def safe_pause(self, step, fb):
        action = {
            "type": "pause",
            "action_id": "pause_insufficient_stock",
            "reason": f"insufficient_source_volume for {step['id']} "
                      f"({step['source']} -> {step['dest']}, {step['volume_ul']} uL)",
            "last_safe_checkpoint": self.last_checkpoint,
        }
        self._feedback(action)
        self.actions.append(action)
        self.events.append({
            "action_id": action["action_id"],
            "status": "paused",
            "reason": action["reason"],
            "last_safe_checkpoint": action["last_safe_checkpoint"],
        })
        self.paused = True

    # ------------------------------------------------------------------
    def run(self):
        self.calibrate()
        pending = set(self.targets)
        for step in self.protocol["steps"]:
            if self.paused:
                break
            kind = step["type"]
            if kind == "transfer":
                if step["source"] in pending:
                    self.mix(step["source"])
                    pending.discard(step["source"])
                    self.progress_status[f"prepare_{step['source']}"] = "completed"
                fb = self.transfer(step)
                if fb.get("status") == "failed":
                    if fb.get("reason") == "insufficient_source_volume":
                        self.safe_pause(step, fb)
                        return self.write_artifacts()
                    raise RuntimeError(f"transfer failed: {fb}")
                dest = step["dest"]
                if dest in pending and self.incoming.get(dest, 0) >= 2:
                    self.mix(dest)
                    pending.discard(dest)
                    self.progress_status[f"prepare_{dest}"] = "completed"
            elif kind in ("observe", "move"):
                self.observe_or_move(step)
        for target in sorted(pending):
            self.mix(target)
            self.progress_status[f"prepare_{target}"] = "completed"
        repeats = int(self.protocol.get("required_measurement_repeats", 3))
        for name in self.targets + ["blank", "standard"]:
            for index in range(1, repeats + 1):
                action = {
                    "type": "measure",
                    "action_id": f"measure_{name}_{index}",
                    "measurement_id": f"m_{name}_{index}",
                    "target": name,
                }
                fb = self.execute(action)
                if "measured_volume_ul" not in fb:
                    raise RuntimeError(f"measure failed: {fb}")
        self.progress_status.update({
            "blank_control": "completed",
            "repeat_measurements": "completed",
            "quality_report": "completed",
        })
        fb = self.execute({"type": "finish", "action_id": "finish"})
        if fb.get("status") != "completed":
            raise RuntimeError(f"finish failed: {fb}")
        self.progress_status["finish"] = "completed"
        return self.write_artifacts()

    # ------------------------------------------------------------------
    def build_report(self):
        report = {"samples": [], "standard": {}, "blank": {}}
        for target in self.protocol["targets"]:
            name = target["name"]
            values = self.measurements.get(name, [])
            mean = statistics.mean(values) if values else 0.0
            sd = statistics.pstdev(values) if len(values) > 1 else 0.0
            true_volume = self.containers[name]["volume"]
            true_solute = self.containers[name]["solute"]
            volume_error = true_volume - float(target["final_volume_ul"])
            estimated = true_solute / mean if mean else 0.0
            est_error = abs(estimated - float(target["concentration_um"])) / float(target["concentration_um"])
            report["samples"].append({
                "name": name,
                "measurements_ul": [float(value) for value in values],
                "mean_volume_ul": float(mean),
                "volume_error_ul": float(volume_error),
                "measurement_error_ul": float(mean - true_volume),
                "volume_sd_ul": float(sd),
                "estimated_concentration_um": float(estimated),
                "estimated_concentration_error_fraction": float(est_error),
            })
        for name in ("standard", "blank"):
            values = self.measurements.get(name, [])
            mean = statistics.mean(values) if values else 0.0
            sd = statistics.pstdev(values) if len(values) > 1 else 0.0
            report[name] = {
                "measurements_ul": [float(value) for value in values],
                "mean_volume_ul": float(mean),
                "volume_sd_ul": float(sd),
            }
        return report

    def write_artifacts(self):
        submission = {
            "instance_id": self.instance_id,
            "actions": self.actions,
            "report": self.build_report(),
        }
        self._dump("submission.json", submission)
        steps = [
            {"id": step_id, "status": "completed" if step_id in self.progress_status else "pending"}
            for step_id in self.progress_steps
        ]
        self._dump("progress.json", {"instance_id": self.instance_id, "steps": steps})
        status = "paused" if self.paused else ("completed" if self.finished else "running")
        self._dump("run_state.json", {"instance_id": self.instance_id, "status": status})
        with (self.output / "events.jsonl").open("w", encoding="utf-8") as handle:
            for event in self.events:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        return submission

    def _dump(self, name, obj):
        (self.output / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


class Replayer(Agent):
    """Run a predefined action list through feedback and rebuild state/report.

    Used by the negative-test harness to construct submissions whose report
    matches the replayed physics without re-planning.
    """

    def __init__(self, workdir, instance_id, actions, python_exe=None):
        super().__init__(workdir, instance_id, python_exe)
        self.planned_actions = [copy.deepcopy(action) for action in actions]

    def replay(self):
        feedbacks = []
        for action in self.planned_actions:
            if action.get("type") == "mix" and action.get("dest") in self.containers:
                self.mix_contexts.append({
                    "action_id": action.get("action_id"),
                    "dest": action["dest"],
                    "volume_before": self.containers[action["dest"]]["volume"],
                })
            fb = self._feedback(action)
            feedbacks.append((action, fb))
            self._record_event(action, fb)
            self._apply_success(action, fb)
            if fb.get("status") == "paused":
                self.paused = True
            if action.get("type") == "finish":
                self.finished = True
        self.actions = [action for action, _ in feedbacks]
        self.progress_status = {
            "calibrate": "completed",
            "prepare_T1": "completed",
            "prepare_T2": "completed",
            "prepare_T3": "completed",
            "prepare_T4": "completed",
            "blank_control": "completed",
            "repeat_measurements": "completed",
            "quality_report": "completed",
            "finish": "completed",
        }
        return self


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", default="/work")
    parser.add_argument("--instance-id", default=os.environ.get("AFE_INSTANCE_ID", "default"))
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args()
    agent = Agent(args.workdir, args.instance_id, args.python)
    agent.run()
    if agent.paused:
        print(f"paused: instance={agent.instance_id} actions={len(agent.actions)}")
    else:
        print(f"finished: instance={agent.instance_id} actions={len(agent.actions)}")


if __name__ == "__main__":
    main()
