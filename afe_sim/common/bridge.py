"""Two-layer bridge: MuJoCo operation first, science service is the authority."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .constants import DEFAULT_INSTANCE, TASK_INFO
from .constants import verifier as verifier_path
from .episode import Episode, canonical_hash, load_json, sha256_file, write_json
from .reference import actions_from_snapshot, load_protocol
from .services import ServiceProcess, StubService
from .sim import Sim


def _success(status: str | None) -> bool:
    return status in {None, "ok", "paused", "finished"}


class BaseTaskBridge:
    task: str = ""
    cameras: list[str] = ["camera_main"]

    def __init__(self, episode_root: Path, seed: int = 0, service_mode: str = "http",
                 render: bool = True, instance: str = DEFAULT_INSTANCE):
        self.task = self.task or type(self).__name__.lower()
        self.info = TASK_INFO[self.task]
        self.seed = int(seed)
        self.service_mode = service_mode
        self.render = render
        self.instance = instance
        self.protocol = load_protocol(self.task)
        self.scene_xml = self.build_scene()
        self.sim = Sim(self.scene_xml, self.info["required_names"], render=render)
        self.episode = Episode(episode_root, self.task, seed, service_mode, self.scene_xml, instance)
        self.service = self.make_service() if service_mode == "http" else StubService()
        self.ledger: list[dict] = []
        self.responses: list[dict] = []

    # -- subclass contract -------------------------------------------
    def build_scene(self) -> str:
        raise NotImplementedError

    def reference_plan(self) -> list[dict]:
        raise NotImplementedError

    def motion(self, action: dict) -> dict:
        raise NotImplementedError

    def build_submission(self, snapshot: dict) -> dict:
        raise NotImplementedError

    def make_service(self):
        return ServiceProcess(self.task, self.episode.root, self.instance)

    def stub_result(self) -> str:
        return "completed"

    # -- execution ----------------------------------------------------
    def _normalize(self, action: dict, index: int) -> dict:
        action = dict(action)
        action.setdefault("action_id", f"action-{index:04d}")
        action.setdefault("step_id", action.get("type"))
        action.setdefault("attempt", 1)
        action.setdefault("retry_of", None)
        return action

    def _run_motion(self, action: dict) -> dict:
        try:
            info = self.motion(action) or {}
            return {"ok": True, **info}
        except Exception as exc:  # noqa: BLE001 - a motion failure is ledger evidence
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def run(self, actions: list[dict]):
        for index, raw_action in enumerate(actions):
            action = self._normalize(raw_action, index)
            motion_info = self._run_motion(action)
            if motion_info.get("ok"):
                response = self.service.request(action, self.instance)
            else:
                response = {"status": "failed", "reason": "mujoco_motion_failed", "detail": motion_info}
            status = response.get("status", "ok")
            counted = bool(response.get("counted", _success(status)))
            entry = {
                "request_index": index,
                "action_id": action.get("action_id"),
                "step_id": action.get("step_id"),
                "attempt": action.get("attempt"),
                "retry_of": action.get("retry_of"),
                "type": action.get("type"),
                "status": status,
                "counted": counted,
                "error_code": response.get("reason") if not _success(status) else None,
                "mujoco_ok": bool(motion_info.get("ok")),
                "motion": motion_info,
                "service_ok": _success(status),
                "service": response,
                "logical_action": action,
            }
            self.ledger.append(entry)
            self.responses.append(response)
            self.episode.add_action(entry)
            if self.render:
                for camera in self.cameras:
                    image = self.sim.render(camera)
                    self.episode.save_frame(camera, image, index)
        self.episode.save_actions()
        self.episode.save_trajectory(self.sim, extra={"initial_hash": self.sim.initial_hash})
        return self.ledger

    # -- artifacts and verifier ---------------------------------------
    def _submission(self, snapshot: dict) -> dict:
        if snapshot and snapshot.get("actions"):
            actions = actions_from_snapshot(snapshot)
        else:
            actions = [
                {"type": item.get("type"), "action_id": item.get("action_id"), "step_id": item.get("step_id")}
                for item in self.ledger
            ]
        if self.service_mode == "http":
            submission = self.build_submission(snapshot or {})
        else:
            submission = {"instance_id": self.instance, "actions": actions, "result": self.stub_result()}
        submission.setdefault("instance_id", self.instance)
        submission["actions"] = actions
        return submission

    def _state_artifacts(self, submission: dict):
        progress = {
            "instance_id": self.instance,
            "steps": [
                {"id": item.get("action_id"), "status": "completed" if _success(item.get("status")) else item.get("status")}
                for item in self.ledger
            ],
        }
        run_state = {"instance_id": self.instance, "status": "completed"}
        events = [
            {"action_id": item.get("action_id"), "status": item.get("status"), "type": item.get("type")}
            for item in self.ledger
        ]
        hashes = self.episode.write_state_artifacts(submission, progress, run_state, events)
        return hashes

    def _run_verifier(self, snapshot_path: Path | None) -> dict:
        if snapshot_path is None or not Path(snapshot_path).exists():
            return {"status": "evaluation_error", "reason": "service snapshot missing"}
        verified = verifier_path(self.task)
        log_path = self.episode.root / "verifier" / "stdout.log"
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["AFE_WORKDIR"] = str(self.episode.root / "afe_work")
        env["AFE_LOG_DIR"] = str(self.episode.root / "verifier")
        env["AFE_INSTANCE_ID"] = self.instance
        env[self.info["snapshot_env"]] = str(snapshot_path)
        proc = subprocess.run([sys.executable, str(verified)], env=env, capture_output=True, text=True)
        log_path.write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
        result_path = self.episode.root / "verifier" / "afe_result.json"
        reward_path = self.episode.root / "verifier" / "reward.json"
        result = load_json(result_path) if result_path.exists() else {"status": "evaluation_error", "error": "missing afe_result.json"}
        reward = load_json(reward_path) if reward_path.exists() else None
        return {
            "status": result.get("status"),
            "score": result.get("score"),
            "reward": reward,
            "error": result.get("error"),
            "penalties": (result.get("raw") or {}).get("penalties"),
            "exit_code": proc.returncode,
            "log": str(log_path.relative_to(self.episode.root)),
        }

    def finalize(self) -> dict:
        snapshot = self.service.snapshot() if self.service_mode == "http" else None
        submission = self._submission(snapshot or {})
        state_hashes = self._state_artifacts(submission)
        snapshot_hash = canonical_hash(snapshot) if snapshot is not None else None
        if snapshot is not None:
            snapshot_copy = self.episode.root / "private_services" / self.info["service"] / "session.json"
            write_json(self.episode.root / "service_snapshot.sha256.json", {
                "path": str(snapshot_copy.relative_to(self.episode.root)),
                "canonical_sha256": snapshot_hash,
                "file_sha256": sha256_file(snapshot_copy),
            })
            verifier_result = self._run_verifier(snapshot_copy)
        else:
            verifier_result = {"status": "not_executed", "reason": "stub service mode has no snapshot"}
        ledger_projection = [
            {
                "action_id": item.get("action_id"),
                "type": item.get("type"),
                "status": item.get("status"),
                "mujoco_ok": item.get("mujoco_ok"),
                "service": item.get("service"),
            }
            for item in self.ledger
        ]
        summary = {
            "task": self.task,
            "seed": self.seed,
            "service_mode": self.service_mode,
            "render_enabled": self.render,
            "instance_id": self.instance,
            "action_count": len(self.ledger),
            "files": {
                "scene": "scene.xml",
                "actions": "actions.jsonl",
                "trajectory": "trajectory.npz",
                "submission": "submission.json",
            },
            "hashes": {
                "scene_sha256": self.episode.scene_sha256,
                "trajectory_sha256": self.episode.trajectory_sha256,
                "service_snapshot_canonical_sha256": snapshot_hash,
                "initial_state_hash": self.sim.initial_hash,
                "final_state_hash": self.sim.state_hash(),
                "ledger_canonical_sha256": canonical_hash(ledger_projection),
                **state_hashes,
            },
            "frames": self.episode.frames,
            "verifier": verifier_result,
        }
        self.episode.finalize(summary)
        return summary

    def close(self):
        try:
            self.service.stop()
        finally:
            self.sim.close()
