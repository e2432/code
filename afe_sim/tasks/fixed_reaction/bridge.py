"""Fixed-reaction MuJoCo SOP + reaction-service reference episode."""

from __future__ import annotations

from decimal import Decimal

from afe_sim.common.bridge import BaseTaskBridge
from afe_sim.common.scene_builder import tool_ctrl

from .scene import build_scene

UPPER_SITE = (0.045, 0.0, 0.10)
LOWER_SITE = (-0.045, 0.0, 0.07)
VESSEL_TOP = (0.0, 0.0, 0.12)
FILTER_SITE = (0.15, -0.05, 0.11)
BALANCE_SITE = (0.15, -0.16, 0.09)
DRYER_SITE = (0.15, 0.12, 0.12)


class Bridge(BaseTaskBridge):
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

    def reference_plan(self) -> list[dict]:
        return [
            {"type": "observe", "action_id": "fr-observe", "step_id": "observe"},
            {"type": "measure_reagent", "action_id": "fr-measure_reagent-CaCl2", "step_id": "measure_reagent", "reagent": "CaCl2"},
            {"type": "dispense", "action_id": "fr-dispense-CaCl2", "step_id": "dispense", "reagent": "CaCl2", "volume_ml": 50},
            {"type": "measure_reagent", "action_id": "fr-measure_reagent-Na2CO3", "step_id": "measure_reagent", "reagent": "Na2CO3"},
            {"type": "dispense", "action_id": "fr-dispense-Na2CO3", "step_id": "dispense", "reagent": "Na2CO3", "volume_ml": 50},
            {"type": "stir", "action_id": "fr-stir", "step_id": "stir", "seconds": 120},
            {"type": "sample_aliquot", "action_id": "fr-sample-upper", "step_id": "sample_upper", "position": "upper"},
            {"type": "sample_aliquot", "action_id": "fr-sample-lower", "step_id": "sample_lower", "position": "lower"},
            {"type": "filter_aliquot", "action_id": "fr-filter-aliquot", "step_id": "filter_aliquot"},
            {"type": "measure_residual_ca", "action_id": "fr-ca-upper", "step_id": "residual_upper", "position": "upper"},
            {"type": "measure_residual_ca", "action_id": "fr-ca-lower", "step_id": "residual_lower", "position": "lower"},
            {"type": "measure_blank", "action_id": "fr-blank-c", "step_id": "blank_c", "blank_id": "BLK-C"},
            {"type": "measure_blank", "action_id": "fr-blank-a", "step_id": "blank_a", "blank_id": "BLK-A"},
            {"type": "measure_turbidity", "action_id": "fr-turb-30", "step_id": "turbidity_30s", "time_s": 30},
            {"type": "measure_turbidity", "action_id": "fr-turb-60", "step_id": "turbidity_60s", "time_s": 60},
            {"type": "measure_turbidity", "action_id": "fr-turb-120", "step_id": "turbidity_120s", "time_s": 120},
            {"type": "tare_filter", "action_id": "fr-tare", "step_id": "tare_filter"},
            {"type": "filter", "action_id": "fr-filter", "step_id": "filter"},
            {"type": "wash", "action_id": "fr-wash", "step_id": "wash"},
            {"type": "dry", "action_id": "fr-dry", "step_id": "dry"},
            {"type": "weigh_product", "action_id": "fr-weigh-1", "step_id": "weigh_product_1"},
            {"type": "weigh_product", "action_id": "fr-weigh-2", "step_id": "weigh_product_2"},
            {"type": "finish", "action_id": "fr-finish", "step_id": "finish"},
        ]

    def build_submission(self, snapshot: dict) -> dict:
        theoretical = float(self.protocol.get("nominal", {}).get("theoretical_product_g", 1.001))
        tares = [a["service"]["mass_g"] for a in self.ledger
                 if a["type"] == "tare_filter" and "mass_g" in a.get("service", {})]
        gross = [a["service"]["gross_mass_g"] for a in self.ledger
                 if a["type"] == "weigh_product" and "gross_mass_g" in a.get("service", {})]
        retained = float((Decimal(str(gross[-1])) - Decimal(str(tares[-1]))) / Decimal(str(theoretical))) if gross and tares else 0.0
        low, high = self.protocol["yield_fraction"]
        return {
            "instance_id": self.instance,
            "result": "reaction_passed" if low <= retained <= high else "postprocess_failed",
            "retained_yield_fraction": retained,
        }

    def stub_result(self) -> str:
        return "reaction_passed"
