"""XRD MuJoCo preparation/scan + xrd-service reference episode."""

from __future__ import annotations

from afe_sim.common.bridge import BaseTaskBridge
from afe_sim.common.scene_builder import tool_ctrl

from .policy import Policy
from .scene import build_scene


class Bridge(Policy, BaseTaskBridge):
    task = "xrd"
    cameras = ["camera_main", "camera_wrist"]

    def build_scene(self) -> str:
        return build_scene()

    def _move(self, x: float, y: float, z: float, steps: int = 400):
        return self.sim.move(tool_ctrl(x, y, z), steps=steps)

    def motion(self, action: dict) -> dict:
        kind = action.get("type")
        if kind == "observe":
            pose = self._move(0.02, -0.04, 0.22)
            self.sim.hold(60)
            return {"operation": kind, "tool": pose}
        if kind == "weigh":
            self._move(-0.15, -0.14, 0.13, steps=380)
            self._move(-0.15, -0.14, 0.070, steps=220)
            self.sim.animate([({"balance_pan": -0.004}, 60), ({"balance_pan": 0.0}, 60)])
            self._move(-0.15, -0.14, 0.13, steps=200)
            return {"operation": kind}
        if kind == "grind":
            self._move(-0.05, -0.14, 0.13, steps=320)
            self._move(-0.05, -0.14, 0.090, steps=220)
            self.sim.animate([({"pestle": -2.0}, 90), ({"pestle": 2.0}, 90), ({"pestle": 0.0}, 60)])
            self._move(-0.05, -0.14, 0.13, steps=200)
            return {"operation": kind}
        if kind == "sieve":
            self._move(0.05, -0.14, 0.13, steps=320)
            self._move(0.05, -0.14, 0.080, steps=200)
            self.sim.animate([({"sieve": -0.008}, 70), ({"sieve": 0.008}, 70), ({"sieve": 0.0}, 40)])
            self._move(0.05, -0.14, 0.13, steps=200)
            return {"operation": kind}
        if kind == "load_holder":
            self._move(0.12, 0.03, 0.13, steps=360)
            self._move(0.12, 0.03, 0.065, steps=220)
            self.sim.move({"holder_carrier": 0.12}, steps=260)
            self.sim.hold(40)
            return {"operation": kind, "holder_y": 0.15}
        if kind == "level":
            self._move(0.12, 0.15, 0.13, steps=320)
            self._move(0.12, 0.15, 0.075, steps=200)
            for offset in (-0.006, 0.0, 0.006):
                self._move(0.12 + offset, 0.15, 0.075, steps=70)
            self._move(0.12, 0.15, 0.13, steps=180)
            return {"operation": kind}
        if kind == "inspect_mount":
            self._move(0.12, 0.15, 0.135, steps=300)
            self.sim.hold(80)
            return {"operation": kind}
        if kind == "lock_holder":
            self._move(0.12, 0.15, 0.085, steps=240)
            self.sim.hold(80)
            self._move(0.12, 0.15, 0.14, steps=180)
            return {"operation": kind, "locked": True}
        if kind == "scan":
            self._move(0.02, 0.05, 0.20, steps=320)
            self.sim.animate([
                ({"goniometer": 0.0, "detector": 0.0}, 40),
                ({"goniometer": 0.5, "detector": 1.0}, 240),
                ({"goniometer": 0.0, "detector": 0.0}, 120),
            ])
            return {"operation": kind}
        if kind == "finish":
            self._move(0.02, 0.0, 0.24, steps=300)
            self.sim.hold(40)
            return {"operation": kind}
        self._move(0.05, 0.0, 0.22)
        return {"operation": kind}

    def stub_result(self) -> str:
        return "phase_identified"
