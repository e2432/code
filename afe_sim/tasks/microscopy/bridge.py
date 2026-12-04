"""Microscopy MuJoCo navigation + microscope-service reference episode."""

from __future__ import annotations

from afe_sim.common.bridge import BaseTaskBridge

from .policy import Policy
from .scene import build_scene, tile_position


class Bridge(Policy, BaseTaskBridge):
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

    def stub_result(self) -> str:
        return "conforming"
