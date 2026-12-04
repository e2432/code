"""Public reference decisions for the multiwell instrument."""

from afe_sim.common.reference import classify, fit_curve


class Policy:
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
