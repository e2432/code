"""Public reference decisions for the fixed_reaction instrument."""

from decimal import Decimal


class Policy:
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
