"""Serial-dilution MuJoCo operation layer backed by the task feedback service.

The feedback tool is invoked as a local evaluator-side service.  MuJoCo records
the physical operation and the feedback state records the scientific ledger.
The verifier still scores the resulting submission independently.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import os
import statistics
import subprocess
import sys
from pathlib import Path

from afe_sim.common.bridge import BaseTaskBridge
from afe_sim.common.constants import REPO_ROOT, task_package
from task_package.tests.dilution_motion import execute, scene
from afe_sim.common.episode import load_json




class DilutionService:
    """Small HTTP-equivalent adapter around the packaged feedback tool."""

    def __init__(self, episode_root: Path, instance: str):
        self.instance = instance
        self.root = Path(episode_root)
        self.state_dir = self.root / "private_services" / "dilution"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.state_dir / "session.json"
        self.count = 0
        self.feedback = task_package("dilution") / "environment" / "tools" / "feedback.py"
        self.protocol = task_package("dilution") / "environment" / "input" / "protocol.json"

    def request(self, action: dict, instance: str | None = None) -> dict:
        action_path = self.root / "service_requests" / f"{self.count:04d}.json"
        self.count += 1
        action_path.parent.mkdir(parents=True, exist_ok=True)
        action_path.write_text(json.dumps(action, ensure_ascii=False), encoding="utf-8")
        env = os.environ.copy()
        env["AFE_INSTANCE_ID"] = instance or self.instance
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        command = [sys.executable, str(self.feedback), "--protocol", str(self.protocol),
                   "--state", str(self.state_path), "--action", str(action_path),
                   "--instance-id", instance or self.instance]
        proc = subprocess.run(command, cwd=str(REPO_ROOT), env=env,
                              capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            return {"status": "failed", "reason": "feedback_service_error",
                    "detail": (proc.stdout + proc.stderr)[-2000:]}
        try:
            return json.loads(proc.stdout)
        except (json.JSONDecodeError, IndexError):
            return {"status": "failed", "reason": "feedback_service_invalid_response",
                    "detail": proc.stdout[-2000:]}

    def snapshot(self):
        return load_json(self.state_path) if self.state_path.exists() else None

    def stop(self):
        return None


class Bridge(BaseTaskBridge):
    task = "dilution"
    cameras = ["camera_main", "camera_wrist"]

    def make_service(self):
        return DilutionService(self.episode.root, self.instance)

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
            subprocess.run([sys.executable, str(REPO_ROOT / "validation/local_test/agent.py"), str(work)],
                           env={**os.environ, "AFE_INSTANCE_ID": self.instance}, check=True,
                           stdout=subprocess.DEVNULL)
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
