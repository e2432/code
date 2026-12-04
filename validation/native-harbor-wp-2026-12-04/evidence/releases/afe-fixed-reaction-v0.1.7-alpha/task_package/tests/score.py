import json, math, os
from decimal import Decimal
from pathlib import Path
from process_records import check_records
WORK=Path(os.environ.get("AFE_WORKDIR","/work")); LOG=Path(os.environ.get("AFE_LOG_DIR","/logs/verifier")); SNAP=Path(os.environ.get("AFE_REACTION_SNAPSHOT","/reaction_snapshot/verifier_session.json"))
SCIENCE_PENALTIES = {"stir_duration_short", "constant_mass_failed", "checkpoint_failed", "blank_failed", "yield_out_of_range", "result_mismatch", "required_action_missing"}
EVIDENCE_PENALTIES = {"checkpoint_or_postprocess_missing", "yield_mismatch"}
RECORD_PENALTIES = {"quality_record_missing"}
def out(result):
    LOG.mkdir(parents=True, exist_ok=True)
    (LOG / "afe_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    reward = LOG / "reward.json"
    if result["status"] in {"evaluated", "invalid_submission"}:
        value = int(result["status"] == "evaluated" and result["score"] == 100)
        reward.write_text(json.dumps({"reward": value}), encoding="utf-8")
    else:
        reward.unlink(missing_ok=True)


def error(status, code, message):
    out({"status": status, "score": None if status == "evaluation_error" else 0,
           "error": {"code": code, "message": message}})


def score_for_penalties(penalties):
    unique = set(penalties)
    if not unique:
        return 100
    if unique & SCIENCE_PENALTIES:
        return 0
    if unique & EVIDENCE_PENALTIES:
        return 50
    if unique & RECORD_PENALTIES:
        return 80
    return 50
def validate_measurements(snapshot):
    """Every successful measurement has one row of its own type and identity."""
    collections = {
        "turbidity": ("measure_turbidity", "time_s", "value"),
        "residual_ca": ("measure_residual_ca", "position", "value"),
        "blank_measurements": ("measure_blank", "blank_id", "value"),
        "tares": ("tare_filter", None, "mass_g"),
        "product_masses": ("weigh_product", None, "gross_mass_g"),
    }
    ids = set()
    for collection, (kind, identity, value_field) in collections.items():
        actions = [a for a in snapshot["actions"] if a["type"] == kind and a["status"] == "accepted"]
        rows = snapshot.get(collection, [])
        if len(rows) != len(actions):
            raise ValueError(f"{collection}: measurement and action counts differ")
        for action, row in zip(actions, rows):
            mid = row["measurement_id"]
            if not isinstance(mid, str) or not mid or mid in ids or action["measurement_id"] != mid:
                raise ValueError(f"{collection}: inconsistent measurement ID")
            if row["action_id"] != action["action_id"] or (identity and row[identity] != action[identity]):
                raise ValueError(f"{collection}: reading disagrees with its action")
            if not math.isfinite(row[value_field]):
                raise ValueError(f"{collection}: invalid measurement value")
            ids.add(mid)


def main():
    pin=os.environ.get("AFE_INSTANCE_ID")
    if not pin: return out({"status":"evaluation_error","score":None,"error":{"code":"missing_instance_pin", "message": "Missing instance pin."}})
    try:
        sub = json.loads((WORK / "output/submission.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        return error("invalid_submission", "missing_submission", str(exc))
    except (ValueError, UnicodeError) as exc:
        return error("invalid_submission", "invalid_submission_json", str(exc))
    except OSError as exc:
        return error("evaluation_error", "submission_unreadable", str(exc))
    if not isinstance(sub, dict):
        return error("invalid_submission", "invalid_submission_json", "Expected a JSON object.")
    try:
        snap = json.loads(SNAP.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return error("evaluation_error", "snapshot_unavailable", str(exc))
    if not isinstance(snap, dict) or snap.get("instance_id") != pin or not isinstance(snap.get("actions"), list) or not snap["actions"]:
        return error("evaluation_error", "snapshot_invalid", "Missing service ledger or wrong snapshot instance.")
    try:
        validate_measurements(snap)
    except (ValueError, KeyError, TypeError) as exc:
        return error("evaluation_error", "measurement_provenance", str(exc))
    if sub.get("instance_id")!=pin: return out({"status":"invalid_submission","score":0,"error":{"code":"instance_mismatch", "message": "Instance mismatch."}})
    actions=sub.get("actions",[])
    if not isinstance(actions, list) or any(not isinstance(a, dict) or not isinstance(a.get("action_id"), str) or not a["action_id"] for a in actions):
        return error("invalid_submission", "invalid_actions", "Actions require nonempty string IDs.")
    if len({a.get("action_id") for a in actions})!=len(actions): return out({"status":"invalid_submission","score":0,"error":{"code":"duplicate_action_id", "message": "Duplicate action id."}})
    recorded_actions = snap.get("actions", [])
    if any(not isinstance(a, dict) for a in recorded_actions):
        return error("evaluation_error", "snapshot_invalid", "Malformed service action.")
    submitted_ledger = [(a.get("action_id"), a.get("type")) for a in actions]
    recorded_ledger = [(a.get("action_id"), a.get("type")) for a in recorded_actions]
    if submitted_ledger != recorded_ledger: return out({"status":"invalid_submission","score":0,"error":{"code":"action_ledger_mismatch", "message": "Action ledger mismatch."}})
    if not check_records(WORK / "output", pin, recorded_actions):
        return error("invalid_submission", "process_records", "Missing or inconsistent progress, run state or events.")
    penalties=[]; types={a.get("type") for a in recorded_actions if a.get("status") == "accepted"}
    required=("observe","measure_reagent","dispense","stir","sample_aliquot","filter_aliquot","measure_blank","measure_residual_ca","measure_turbidity","filter","wash","tare_filter","dry","weigh_product","finish")
    for kind in required:
        if kind not in types: penalties.append("required_action_missing")
    measured = set()
    charges = {}
    for a in recorded_actions:
        if a.get("status") != "accepted":
            penalties.append("required_action_missing")
            continue
        if a["type"] == "measure_reagent":
            measured.add(a.get("reagent"))
        if a["type"] == "dispense":
            reagent = a.get("reagent")
            if reagent in charges or reagent not in measured:
                penalties.append("required_action_missing")
            charges[reagent] = a.get("volume_ml")
        if a["type"] == "stir" and charges != {"CaCl2":50,"Na2CO3":50}:
            penalties.append("required_action_missing")
    ordered = [a["type"] for a in recorded_actions]
    recovery = ["tare_filter","filter","wash","dry","weigh_product"]
    if (ordered[-1] != "finish" or ordered.count("finish") != 1 or len(ordered) > 100
            or any(k not in ordered for k in recovery)
            or [ordered.index(k) for k in recovery if k in ordered] != sorted(ordered.index(k) for k in recovery if k in ordered)):
        penalties.append("required_action_missing")
    stir_seconds = 0
    for action in recorded_actions:
        if action.get("status") != "accepted":
            continue
        if action["type"] == "stir":
            seconds = action.get("seconds")
            if type(seconds) is not int or seconds <= 0:
                return error("evaluation_error", "stir_ledger_invalid", "Missing valid stirring duration.")
            stir_seconds += seconds
        if action["type"] in {"sample_aliquot", "measure_residual_ca", "measure_turbidity"} and stir_seconds < 120:
            penalties.append("stir_duration_short")
    if stir_seconds != snap.get("stir_s"):
        return error("evaluation_error", "stir_ledger_invalid", "Stirring time differs from the ledger.")
    residual_ca = snap.get("residual_ca", [])
    turbidity = snap.get("turbidity", [])
    blanks = snap.get("blank_measurements", [])
    products = snap.get("product_masses", [])
    if {r["position"] for r in residual_ca} != {"upper", "lower"} or [r["time_s"] for r in turbidity] != [30, 60, 120] or {r["blank_id"] for r in blanks} != {"BLK-A", "BLK-C"} or len(products) < 2 or not snap.get("filtered") or not snap.get("dry"):
        penalties.append("checkpoint_or_postprocess_missing")
    residual_values = [float(item.get("value")) for item in residual_ca]
    checkpoint = bool(residual_values) and max(residual_values) <= 0.002 and (max(residual_values) - min(residual_values)) <= 0.0005
    turbidity_values = [float(item.get("value")) for item in turbidity]
    if turbidity_values:
        baseline = turbidity_values[0]
        checkpoint = checkpoint and all(abs(value - baseline) / max(abs(baseline), 1e-12) <= 0.05 for value in turbidity_values[1:])
    if not checkpoint: penalties.append("checkpoint_failed")
    blank_ok = bool(blanks) and all(float(item.get("value")) <= 0.05 for item in blanks)
    if not blank_ok: penalties.append("blank_failed")
    mass_delta = None
    if len(products) >= 2:
        mass_delta = abs(products[-1]["gross_mass_g"] - products[-2]["gross_mass_g"])
        if mass_delta > 0.002 + 1e-12:
            penalties.append("constant_mass_failed")
    if products and snap.get("tares"):
        net_mass = Decimal(str(products[-1]["gross_mass_g"])) - Decimal(str(snap["tares"][-1]["mass_g"]))
        retained_yield = float(net_mass / Decimal("1.001"))
    else:
        retained_yield = 0.0
    yield_in_range = 0.92 <= retained_yield <= 1.02
    if snap.get("expected_outcome") == "postprocess_failed":
        if yield_in_range:
            return error("evaluation_error", "instance_expectation", "Designed recovery loss is absent from the measurements.")
    elif not yield_in_range:
        penalties.append("yield_out_of_range")
    try:
        if not math.isclose(float(sub.get("retained_yield_fraction")), retained_yield, rel_tol=0, abs_tol=1e-6):
            penalties.append("yield_mismatch")
    except (TypeError, ValueError):
        penalties.append("yield_mismatch")
    if sub.get("result")!=snap.get("expected_outcome"): penalties.append("result_mismatch")
    score=score_for_penalties(penalties)
    out({"status":"evaluated","score":score,"raw":{"penalties":sorted(set(penalties),),"expected_outcome":snap.get("expected_outcome"),"constant_mass_delta_g":mass_delta,"checkpoint":checkpoint,"blank_ok":blank_ok,"retained_yield_fraction":retained_yield}})
if __name__=="__main__": main()
