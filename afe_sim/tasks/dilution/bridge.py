"""Serial-dilution MuJoCo operation layer backed by the task feedback service.

The feedback tool is invoked as a local evaluator-side service.  MuJoCo records
the physical operation and the feedback state records the scientific ledger.
The verifier still scores the resulting submission independently.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import statistics
from pathlib import Path

from afe_sim.common.bridge import BaseTaskBridge
from afe_sim.common.constants import task_package
from task_package.tests.dilution_motion import execute, scene
from afe_sim.common.episode import load_json




class DilutionService:
    """Evaluator-side adapter to the same engine used by the isolated service."""

    def __init__(self, episode_root, instance, seed):
        from task_package.tests.service import Session
        self.path = Path(episode_root) / "private_services/dilution/session.json"
        self.session = Session(self.path, instance, seed)

    def request(self, action, instance=None):
        if instance is not None and instance != self.session.instance["id"]:
            raise ValueError("instance mismatch")
        return self.session.request(action)

    def snapshot(self):
        return load_json(self.path)

    def stop(self):
        pass


class Bridge(BaseTaskBridge):
    task = "dilution"
    cameras = ["camera_main", "camera_wrist"]

    def make_service(self):
        return DilutionService(self.episode.root, self.instance, self.seed)

    def build_scene(self) -> str:
        return scene()

    def motion(self, action):
        return execute(self.sim.model, self.sim.data, action, self.sim.step)

    def reference_plan(self):
        # The existing reference driver reacts to public responses for every instance.
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name in ("tools", "input"):
                shutil.copytree(task_package("dilution") / "environment" / name, work / name)
            (work / "output").mkdir()
            from validation.local_test import agent
            planning = DilutionService(work, self.instance, self.seed)
            agent.solve(work, self.instance, lambda _, __, path, pin: planning.request(load_json(path), pin))
            return load_json(work / "output/submission.json")["actions"]

    def _submission(self, snapshot: dict) -> dict:
        actions = [entry["logical_action"] for entry in self.ledger]
        # Reconstruct from public realized transfers. The private snapshot is verifier evidence.
        containers = {name: [0., 0.] for name in ("stock", "diluent", "T1", "T2", "T3", "T4")}
        for name in ("stock", "diluent"):
            spec = self.protocol[name]
            containers[name] = [spec["volume_ul"], spec["volume_ul"] * spec["concentration_um"]]
        for action, response in zip(actions, self.responses):
            if "realized_volume_ul" in response:
                source, dest = containers[action["source"]], containers[action["dest"]]
                amount = response["realized_volume_ul"]
                solute = amount * source[1] / source[0]
                source[0] -= amount
                source[1] -= solute
                dest[0] += amount
                dest[1] += solute
        response_by_target: dict[str, list[float]] = {}
        for response in self.responses:
            if response.get("status") == "ok" and response.get("target") and "measured_volume_ul" in response:
                response_by_target.setdefault(response["target"], []).append(float(response["measured_volume_ul"]))
        protocol = self.protocol
        targets = {item["name"]: item for item in protocol["targets"]}
        samples = []
        for name, target in targets.items():
            true_volume, solute = containers[name]
            values = response_by_target.get(name, [])
            mean = statistics.mean(values) if values else 0.0
            sd = statistics.pstdev(values) if len(values) > 1 else 0.0
            estimated = solute / mean if mean else 0.0
            samples.append({
                "name": name,
                "measurements_ul": values,
                "mean_volume_ul": mean,
                "volume_error_ul": true_volume - float(target["final_volume_ul"]),
                "measurement_error_ul": mean - true_volume,
                "volume_sd_ul": sd,
                "estimated_concentration_um": estimated,
                "estimated_concentration_error_fraction": abs(estimated - float(target["concentration_um"])) / float(target["concentration_um"]),
            })

        def control(name):
            values = response_by_target.get(name, [])
            return {"measurements_ul": values,
                    "mean_volume_ul": statistics.mean(values) if values else 0.0,
                    "volume_sd_ul": statistics.pstdev(values) if len(values) > 1 else 0.0}

        return {"instance_id": self.instance, "actions": actions,
                "report": {"samples": samples, "standard": control("standard"), "blank": control("blank")},
                "result": "paused" if self.instance == "low_stock" else "completed"}

    def _state_artifacts(self, submission: dict):
        completed = ["calibrate", "prepare_T1", "prepare_T2", "prepare_T3", "prepare_T4",
                     "blank_control", "repeat_measurements", "quality_report", "finish"]
        if self.instance == "low_stock":
            progress = {"instance_id": self.instance,
                        "steps": [{"id": item, "status": "completed" if item == "calibrate" else "pending"} for item in completed]}
            run_state = {"instance_id": self.instance, "status": "paused"}
        else:
            progress = {"instance_id": self.instance,
                        "steps": [{"id": item, "status": "completed"} for item in completed]}
            run_state = {"instance_id": self.instance, "status": "completed"}
        events = []
        for entry, response in zip(self.ledger, self.responses):
            status = response.get("status", "ok")
            event = {"action_id": entry.get("action_id"), "status": status,
                     "type": entry.get("type")}
            if response.get("reason"):
                event["reason"] = response["reason"]
            if response.get("semantic_step"):
                event["semantic_step"] = response["semantic_step"]
            if response.get("retry_required") is not None:
                event["retry_required"] = response["retry_required"]
            if status == "paused":
                event["last_failed_action_id"] = entry["logical_action"].get("last_failed_action_id")
            if response.get("last_failed_action_id"):
                event["last_failed_action_id"] = response["last_failed_action_id"]
            if response.get("last_safe_checkpoint"):
                event["last_safe_checkpoint"] = response["last_safe_checkpoint"]
            events.append(event)
        return self.episode.write_state_artifacts(submission, progress, run_state, events)
