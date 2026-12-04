"""Multiwell MuJoCo + reader-service reference episode."""

from __future__ import annotations

import math

from afe_sim.common.bridge import BaseTaskBridge
from afe_sim.common.scene_builder import tool_ctrl

from .policy import Policy
from .scene import build_scene, well_position


class Bridge(Policy, BaseTaskBridge):
    task = "multiwell"
    cameras = ["camera_main", "camera_wrist"]

    def build_scene(self) -> str:
        return build_scene()

    def _move(self, x: float, y: float, z: float, steps: int = 400):
        return self.sim.move(tool_ctrl(x, y, z), steps=steps)

    def _plunger(self, controls: list[tuple[float, int]]):
        self.sim.animate([({"plunger": value}, steps) for value, steps in controls])

    def motion(self, action: dict) -> dict:
        kind = action.get("type")
        if kind == "observe_plate":
            pose = self._move(0.02, -0.04, 0.22)
            self.sim.hold(60)
            return {"operation": kind, "tool": pose}
        if kind == "pick_tip":
            self._move(-0.20, 0.14, 0.13, steps=400)
            self._move(-0.20, 0.14, 0.075, steps=220)
            self._move(-0.20, 0.14, 0.14, steps=220)
            return {"operation": kind}
        if kind == "dispense":
            x, y = well_position(action.get("well_id", "well_A1"))
            self._move(x, y, 0.13, steps=320)
            self._move(x, y, 0.060, steps=240)
            self._plunger([(0.0, 20), (-0.02, 60), (0.0, 40)])
            self._move(x, y, 0.13, steps=240)
            return {"operation": kind, "well_id": action.get("well_id")}
        if kind == "mix_plate":
            center_x, center_y = 0.15, 0.05
            for index in range(8):
                angle = index * math.pi / 4
                self._move(center_x + 0.025 * math.cos(angle), center_y + 0.020 * math.sin(angle), 0.14, steps=60)
            self._move(center_x, center_y, 0.14, steps=60)
            return {"operation": kind, "cycles": 3}
        if kind == "incubate":
            self._move(0.05, -0.06, 0.20, steps=320)
            self.sim.hold(150)
            return {"operation": kind, "seconds": action.get("seconds")}
        if kind == "move_plate":
            self.sim.move({"plate_carrier": -0.22}, steps=280)
            self.sim.hold(60)
            return {"operation": kind, "destination": action.get("destination", "reader")}
        if kind == "plate_read":
            self._move(0.15, -0.14, 0.16, steps=320)
            self.sim.hold(80)
            return {"operation": kind, "wells": len(action.get("wells", []))}
        if kind == "finish":
            self._move(0.05, 0.0, 0.24, steps=320)
            self.sim.hold(40)
            return {"operation": kind}
        self._move(0.10, 0.0, 0.22)
        return {"operation": kind}
