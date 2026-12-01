"""Episode directory, action ledger, frames and hashes."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

from .constants import REPO_ROOT


def _commit() -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except Exception:
        return "unknown"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def canonical_hash(obj) -> str:
    return sha256_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def write_json(path: Path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


class Episode:
    def __init__(self, root: Path, task: str, seed: int, service_mode: str, scene_xml: str, instance: str = "default"):
        self.root = Path(root)
        self.task = task
        self.seed = int(seed)
        self.service_mode = service_mode
        self.instance = instance
        self.root.mkdir(parents=True, exist_ok=True)
        for name in ("camera_main", "camera_wrist", "camera_objective", "camera_overview",
                     "private_services", "verifier", "service_logs", "afe_work/output"):
            (self.root / name).mkdir(parents=True, exist_ok=True)
        self.scene_path = self.root / "scene.xml"
        self.scene_path.write_text(scene_xml, encoding="utf-8")
        self.scene_sha256 = sha256_bytes(scene_xml.encode("utf-8"))
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.actions: list[dict] = []
        self.frames: dict[str, list[str]] = {}
        self.trajectory_sha256 = None
        self.meta = {
            "task": task,
            "seed": self.seed,
            "service_mode": service_mode,
            "instance_id": instance,
            "commit": _commit(),
            "scene_sha256": self.scene_sha256,
            "created_at": self.created_at,
            "status": "running",
        }
        self.write_metadata()

    def write_metadata(self, extra: dict | None = None):
        if extra:
            self.meta.update(extra)
        write_json(self.root / "episode.json", self.meta)

    def save_frame(self, camera: str, image: np.ndarray, index: int) -> str:
        directory = self.root / camera
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{index:04d}.png"
        Image.fromarray(np.asarray(image, dtype=np.uint8)).save(path)
        digest = sha256_file(path)
        self.frames.setdefault(camera, []).append(digest)
        return digest

    def add_action(self, entry: dict):
        self.actions.append(entry)

    def save_actions(self):
        path = self.root / "actions.jsonl"
        with path.open("w", encoding="utf-8") as handle:
            for entry in self.actions:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        requests_path = self.root / "service_requests.jsonl"
        with requests_path.open("w", encoding="utf-8") as handle:
            for entry in self.actions:
                handle.write(json.dumps({
                    "request_index": entry.get("request_index"),
                    "action_id": entry.get("action_id"),
                    "type": entry.get("type"),
                    "status": entry.get("status"),
                    "service": entry.get("service"),
                }, ensure_ascii=False) + "\n")
        return sha256_file(path)

    def save_trajectory(self, sim, extra: dict | None = None):
        path = self.root / "trajectory.npz"
        sim.save_trajectory(path, extra=extra)
        self.trajectory_sha256 = sha256_file(path)
        return self.trajectory_sha256

    def write_state_artifacts(self, submission: dict, progress: dict, run_state: dict, events: list[dict]):
        write_json(self.root / "submission.json", submission)
        write_json(self.root / "progress.json", progress)
        write_json(self.root / "run_state.json", run_state)
        events_path = self.root / "events.jsonl"
        events_path.write_text("".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events), encoding="utf-8")
        work = self.root / "afe_work" / "output"
        work.mkdir(parents=True, exist_ok=True)
        write_json(work / "submission.json", submission)
        write_json(work / "progress.json", progress)
        write_json(work / "run_state.json", run_state)
        (work / "events.jsonl").write_text(events_path.read_text(encoding="utf-8"), encoding="utf-8")
        return {
            "submission_sha256": sha256_file(self.root / "submission.json"),
            "progress_sha256": sha256_file(self.root / "progress.json"),
            "run_state_sha256": sha256_file(self.root / "run_state.json"),
            "events_sha256": sha256_file(events_path),
        }

    def finalize(self, extra: dict | None = None):
        self.meta.update({
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "action_count": len(self.actions),
            "frame_hashes": self.frames,
            "trajectory_sha256": self.trajectory_sha256,
        })
        if extra:
            self.meta.update(extra)
        self.write_metadata()
