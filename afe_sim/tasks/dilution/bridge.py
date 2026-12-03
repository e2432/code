"""Serial-dilution MuJoCo operation layer backed by the task feedback service.

The feedback tool is invoked as a local evaluator-side service.  MuJoCo records
the physical operation and the feedback state records the scientific ledger.
The verifier still scores the resulting submission independently.
"""

from __future__ import annotations

import json
import math
import os
import statistics
import subprocess
import sys
from pathlib import Path

from afe_sim.common.bridge import BaseTaskBridge
from afe_sim.common.constants import REPO_ROOT, task_package
from afe_sim.common.scene_builder import tool_ctrl
from afe_sim.common.episode import load_json

from .scene import build_scene, well_position


class DilutionService:
    """Small HTTP-equivalent adapter around the packaged feedback tool."""

    def __init__(self, episode_root: Path, instance: str):
        self.instance = instance
        self.root = Path(episode_root)
        self.state_dir = self.root / "private_services" / "dilution"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.state_dir / "session.json"
        self.feedback = task_package("dilution") / "environment" / "tools" / "feedback.py"
        self.protocol = task_package("dilution") / "environment" / "input" / "protocol.json"

    def request(self, action: dict, instance: str | None = None) -> dict:
        action_path = self.root / "service_requests" / f"{len(self._responses()) :04d}.json"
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
            return json.loads(proc.stdout.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            return {"status": "failed", "reason": "feedback_service_invalid_response",
                    "detail": proc.stdout[-2000:]}

    def _responses(self):
        directory = self.root / "service_requests"
        return list(directory.glob("*.json")) if directory.exists() else []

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
        return build_scene()

    def _move(self, x: float, y: float, z: float = 0.14, steps: int = 160):
        return self.sim.move(tool_ctrl(x, y, z), steps=steps)

    def _target_xy(self, target: str):
        positions = {
            "stock": (-0.14, -0.14), "diluent": (-0.07, -0.14),
            "blank": (0.03, -0.14), "standard": (0.10, -0.14),
            "T1": well_position("well_A1"), "T2": well_position("well_A2"),
            "T3": well_position("well_A3"), "T4": well_position("well_A4"),
        }
        return positions.get(target, (0.05, 0.0))

    def motion(self, action: dict) -> dict:
        kind = action.get("type")
        if kind == "calibrate":
            self._move(-0.20, 0.14, 0.12)
        elif kind in {"transfer", "measure", "observe", "move"}:
            target = action.get("dest") or action.get("target") or action.get("source")
            x, y = self._target_xy(target)
            self._move(x, y, 0.09 if kind == "transfer" else 0.14)
            if kind in {"measure", "observe"}:
                self.sim.hold(30)
        elif kind == "mix":
            x, y = self._target_xy(action.get("dest"))
            for index in range(3):
                angle = index * 2.0 * math.pi / 3.0
                self._move(x + 0.004 * math.cos(angle), y + 0.004 * math.sin(angle), 0.10, steps=45)
        else:
            self.sim.home(100)
        return {"operation": kind, "target": action.get("target") or action.get("dest")}

    def reference_plan(self) -> list[dict]:
        fixture = task_package("dilution") / "tests" / "fixtures" / "valid_submission.json"
        actions = load_json(fixture)["actions"]
        if self.instance == "low_stock":
            actions = actions[:2] + [{
                "type": "pause", "action_id": "pause_low_stock", "reason": "insufficient_source_volume",
                "last_failed_action_id": "t1_sample", "last_safe_checkpoint": "calibrate",
            }]
        return actions

    def _submission(self, snapshot: dict) -> dict:
        actions = [entry["logical_action"] for entry in self.ledger]
        state = snapshot or {}
        response_by_target: dict[str, list[float]] = {}
        for response in self.responses:
            if response.get("status") == "ok" and response.get("target") and "measured_volume_ul" in response:
                response_by_target.setdefault(response["target"], []).append(float(response["measured_volume_ul"]))
        protocol = self.protocol
        targets = {item["name"]: item for item in protocol["targets"]}
        samples = []
        for name, target in targets.items():
            container = state.get("containers", {}).get(name, {})
            values = response_by_target.get(name, [])
            mean = statistics.mean(values) if values else 0.0
            sd = statistics.pstdev(values) if len(values) > 1 else 0.0
            true_volume = float(container.get("volume", 0.0))
            solute = float(container.get("solute", 0.0))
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
            if response.get("last_failed_action_id"):
                event["last_failed_action_id"] = response["last_failed_action_id"]
            if response.get("last_safe_checkpoint"):
                event["last_safe_checkpoint"] = response["last_safe_checkpoint"]
            events.append(event)
        return self._write_dilution_artifacts(submission, progress, run_state, events)

    def _write_dilution_artifacts(self, submission, progress, run_state, events):
        return self.episode.write_state_artifacts(submission, progress, run_state, events)
