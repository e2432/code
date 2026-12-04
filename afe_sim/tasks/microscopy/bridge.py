"""Microscopy MuJoCo navigation + microscope-service reference episode."""

from __future__ import annotations

from afe_sim.common.bridge import BaseTaskBridge

from .scene import TILE_IDS, build_scene, tile_position


class Bridge(BaseTaskBridge):
    task = "microscopy"
    cameras = ["camera_overview", "camera_objective"]

    def build_scene(self) -> str:
        return build_scene()

    def _stage(self, x: float = 0.0, y: float = 0.0, z: float = 0.0, steps: int = 300):
        return self.sim.move({"stage_x": x, "stage_y": y, "stage_z": z}, steps=steps)

    def motion(self, action: dict) -> dict:
        kind = action.get("type")
        if kind == "observe":
            pose = self._stage(0.0, 0.0, 0.0)
            self.sim.hold(60)
            return {"operation": kind, "stage": pose}
        if kind == "navigate":
            x = float(action.get("x_mm", 0.0)) / 1000.0
            y = float(action.get("y_mm", 0.0)) / 1000.0
            pose = self._stage(x, y, 0.0)
            return {"operation": kind, "stage": pose}
        if kind == "focus_probe":
            self.sim.animate([
                ({"stage_x": 0.0, "stage_y": 0.0, "stage_z": -0.0002}, 120),
                ({"stage_x": 0.0, "stage_y": 0.0, "stage_z": 0.0002}, 120),
                ({"stage_x": 0.0, "stage_y": 0.0, "stage_z": 0.0}, 120),
            ])
            return {"operation": kind}
        if kind == "move_tile":
            x, y = tile_position(action.get("tile_id", "T1"))
            pose = self._stage(x, y, 0.0)
            self.sim.hold(60)
            return {"operation": kind, "tile_id": action.get("tile_id"), "stage": pose}
        if kind == "acquire":
            self.sim.hold(80)
            return {"operation": kind, "tile_id": action.get("tile_id"), "control": action.get("control")}
        if kind in ("safe_stop", "finish"):
            self.sim.hold(60)
            return {"operation": kind}
        self.sim.hold(40)
        return {"operation": kind}

    def reference_plan(self) -> list[dict]:
        actions = [
            {"type": "observe", "action_id": "ms-observe", "step_id": "observe"},
            {"type": "navigate", "action_id": "ms-navigate", "step_id": "navigate", "x_mm": 0.0, "y_mm": 0.0},
            {"type": "focus_probe", "action_id": "ms-focus", "step_id": "focus_probe"},
        ]
        for index, tile_id in enumerate(TILE_IDS, start=1):
            actions.append({
                "type": "move_tile",
                "action_id": f"ms-move-{index}",
                "step_id": f"tile_{index}",
                "tile_id": tile_id,
            })
            control = "positive" if index == 1 else ("negative" if index == 2 else None)
            acquire = {
                "type": "acquire",
                "action_id": f"ms-acquire-{index}",
                "step_id": f"tile_{index}",
            }
            if control:
                actions.append({**acquire, "control": control, "action_id": f"ms-control-{index}"})
            actions.append(acquire)
        actions.append({"type": "finish", "action_id": "ms-finish", "step_id": "finish"})
        return actions

    def build_submission(self, snapshot: dict) -> dict:
        frames = [entry["service"] for entry in self.ledger
                  if entry.get("type") == "acquire" and entry.get("service", {}).get("frame_id")]
        detections = [
            {"frame_id": frame["frame_id"], "pixel_index": index}
            for frame in frames if not frame.get("control") for index, value in enumerate(frame["pixels"]) if value >= 160
        ]
        return {
            "instance_id": self.instance,
            "frame_ids": [frame["frame_id"] for frame in frames],
            "frame_hashes": {frame["frame_id"]: frame["image_sha256"] for frame in frames},
            "detections": detections,
            "result": "nonconforming" if detections else "conforming",
        }

    def stub_result(self) -> str:
        return "conforming"
