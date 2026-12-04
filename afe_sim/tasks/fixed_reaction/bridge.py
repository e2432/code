"""Fixed-reaction MuJoCo SOP + reaction-service reference episode."""

from __future__ import annotations


from afe_sim.common.bridge import BaseTaskBridge
from afe_sim.common.scene_builder import tool_ctrl

from .policy import Policy
from .scene import build_scene

UPPER_SITE = (0.045, 0.0, 0.10)
LOWER_SITE = (-0.045, 0.0, 0.07)
VESSEL_TOP = (0.0, 0.0, 0.12)
FILTER_SITE = (0.15, -0.05, 0.11)
BALANCE_SITE = (0.15, -0.16, 0.09)
DRYER_SITE = (0.15, 0.12, 0.12)


class Bridge(Policy, BaseTaskBridge):
    task = "fixed_reaction"
    cameras = ["camera_main", "camera_wrist"]

    def build_scene(self) -> str:
        return build_scene()

    def _move(self, x: float, y: float, z: float, steps: int = 400):
        return self.sim.move(tool_ctrl(x, y, z), steps=steps)

    def motion(self, action: dict) -> dict:
        kind = action.get("type")
        if kind == "observe":
            pose = self._move(0.0, -0.05, 0.22)
            self.sim.hold(60)
            return {"operation": kind, "tool": pose}
        if kind == "measure_reagent":
            self._move(-0.16, -0.10, 0.13, steps=380)
            self._move(-0.16, -0.10, 0.090, steps=200)
            self.sim.hold(60)
            self._move(-0.16, -0.10, 0.13, steps=160)
            return {"operation": kind}
        if kind == "dispense":
            self._move(*VESSEL_TOP, steps=320)
            self._move(0.0, 0.0, 0.095, steps=220)
            self.sim.hold(80)
            self._move(*VESSEL_TOP, steps=200)
            return {"operation": kind}
        if kind == "stir":
            self.sim.animate([
                ({"stirrer": 0.0}, 30),
                ({"stirrer": 6.283}, 240),
                ({"stirrer": 0.0}, 120),
            ])
            return {"operation": kind, "seconds": action.get("seconds")}
        if kind == "sample_aliquot":
            position = action.get("position", "upper")
            target = UPPER_SITE if position == "upper" else LOWER_SITE
            self._move(*target, steps=280)
            self.sim.hold(70)
            return {"operation": kind, "position": position}
        if kind == "filter_aliquot":
            self._move(*FILTER_SITE, steps=320)
            self._move(0.15, -0.05, 0.090, steps=180)
            self.sim.hold(60)
            return {"operation": kind}
        if kind == "measure_residual_ca":
            position = action.get("position", "upper")
            target = UPPER_SITE if position == "upper" else LOWER_SITE
            self._move(*target, steps=300)
            self.sim.hold(70)
            return {"operation": kind, "position": position}
        if kind == "measure_blank":
            blank_id = action.get("blank_id", "BLK-C")
            x = -0.16 if blank_id == "BLK-C" else -0.09
            self._move(x, -0.10, 0.13, steps=320)
            self._move(x, -0.10, 0.105, steps=160)
            self.sim.hold(60)
            return {"operation": kind, "blank_id": blank_id}
        if kind == "measure_turbidity":
            self._move(0.0, 0.0, 0.14, steps=300)
            self.sim.hold(70)
            return {"operation": kind, "time_s": action.get("time_s")}
        if kind in ("filter", "wash"):
            self._move(*FILTER_SITE, steps=280)
            self.sim.hold(80)
            return {"operation": kind}
        if kind == "tare_filter":
            self._move(*BALANCE_SITE, steps=320)
            self.sim.hold(60)
            return {"operation": kind}
        if kind == "dry":
            self._move(*DRYER_SITE, steps=340)
            self.sim.animate([({"dryer_door": 1.2}, 90), ({"dryer_door": 1.2}, 120), ({"dryer_door": 0.0}, 90)])
            return {"operation": kind}
        if kind == "weigh_product":
            self._move(*BALANCE_SITE, steps=320)
            self.sim.hold(80)
            return {"operation": kind}
        if kind == "finish":
            self._move(0.05, 0.0, 0.24, steps=320)
            self.sim.hold(40)
            return {"operation": kind}
        self._move(0.05, 0.0, 0.22)
        return {"operation": kind}

    def stub_result(self) -> str:
        return "reaction_passed"
