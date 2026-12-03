"""Multiwell MuJoCo + reader-service reference episode."""

from __future__ import annotations

import math

from afe_sim.common.bridge import BaseTaskBridge
from afe_sim.common.scene_builder import tool_ctrl
from afe_sim.common.reference import classify, fit_curve

from .scene import build_scene, well_position


class Bridge(BaseTaskBridge):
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

    def reference_plan(self) -> list[dict]:
        plate_map = self.protocol["plate_map"]
        standard_wells = sorted(plate_map["standard_wells"], key=_well_sort_key)
        unknown_wells = sorted(plate_map["unknown_wells"], key=_well_sort_key)
        read_wells = sorted(set(standard_wells) | set(unknown_wells), key=_well_sort_key)
        actions = [
            {"type": "observe_plate", "action_id": "mw-observe", "step_id": "observe_plate"},
            {"type": "pick_tip", "action_id": "mw-pick-tip", "step_id": "pick_tip"},
        ]
        for well in unknown_wells:
            actions.append({
                "type": "dispense",
                "action_id": f"mw-dispense-{well}",
                "step_id": f"dispense_{well}",
                "well_id": well,
                "sample_id": plate_map["unknown_wells"][well],
                "volume_ul": 100.0,
            })
        actions += [
            {"type": "mix_plate", "action_id": "mw-mix", "step_id": "mix_plate"},
            {"type": "incubate", "action_id": "mw-incubate", "step_id": "incubate", "seconds": 600},
            {"type": "move_plate", "action_id": "mw-move", "step_id": "move_plate", "destination": "reader"},
            {"type": "plate_read", "action_id": "mw-read", "step_id": "plate_read", "wells": read_wells},
            {"type": "finish", "action_id": "mw-finish", "step_id": "finish"},
        ]
        return actions

    def build_submission(self, snapshot: dict) -> dict:
        plate_map = self.protocol["plate_map"]
        threshold = float(self.protocol.get("threshold_um", 100.0))
        half_width = float(self.protocol.get("indeterminate_half_width_um", 8.0))
        readings = []
        for entry in self.ledger:
            if entry["type"] == "plate_read" and "readings" in entry.get("service", {}):
                readings = entry["service"]["readings"]
        curve = fit_curve(readings, plate_map["standard_wells"])
        estimates: dict[str, list[float]] = {}
        if curve:
            intercept, slope, _ = curve
            by_well = {row.get("well_id"): float(row.get("signal", 0.0)) for row in readings}
            if slope > 0:
                for well, sample_id in plate_map["unknown_wells"].items():
                    if well in by_well:
                        estimates.setdefault(sample_id, []).append((by_well[well] - intercept) / slope)
        unknowns = []
        sample_ids = self.protocol.get("unknowns") or sorted(set(plate_map["unknown_wells"].values()))
        for sample_id in sorted(sample_ids):
            values = estimates.get(sample_id, [])
            estimate = sum(values) / len(values) if values else 0.0
            unknowns.append({
                "sample_id": sample_id,
                "estimated_um": round(estimate, 6),
                "category": classify(estimate, threshold, half_width),
            })
        return {
            "instance_id": self.instance,
            "report": {"unknowns": unknowns},
            "result": "completed",
        }


def _well_sort_key(well: str):
    suffix = well.replace("well_", "")
    return (suffix[0], int(suffix[1:]))
