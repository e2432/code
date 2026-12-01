import json, os
from pathlib import Path
WORK=Path(os.environ.get("AFE_WORKDIR","/work")); LOG=Path(os.environ.get("AFE_LOG_DIR","/logs/verifier")); SNAP=Path(os.environ.get("AFE_REACTION_SNAPSHOT","/reaction_snapshot/session.json"))
SCIENCE_PENALTIES = {"checkpoint_failed", "blank_failed", "yield_out_of_range", "result_mismatch", "required_action_missing"}
EVIDENCE_PENALTIES = {"checkpoint_or_postprocess_missing", "yield_mismatch"}
RECORD_PENALTIES = {"quality_record_missing"}
def out(result):
    LOG.mkdir(parents=True,exist_ok=True); (LOG/"afe_result.json").write_text(json.dumps(result,indent=2))
    if result.get("status")=="evaluated": (LOG/"reward.json").write_text(json.dumps({"reward":int(result.get("score")==100)}))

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
def main():
    pin=os.environ.get("AFE_INSTANCE_ID")
    if not pin: return out({"status":"evaluation_error","score":None,"error":{"code":"missing_instance_pin"}})
    try: sub=json.loads((WORK/"output/submission.json").read_text()); snap=json.loads(SNAP.read_text())
    except Exception as exc: return out({"status":"evaluation_error","score":None,"error":{"code":"snapshot_unavailable","message":str(exc)}})
    if sub.get("instance_id")!=pin: return out({"status":"invalid_submission","score":0,"error":{"code":"instance_mismatch"}})
    actions=sub.get("actions",[])
    if len({a.get("action_id") for a in actions})!=len(actions): return out({"status":"invalid_submission","score":0,"error":{"code":"duplicate_action_id"}})
    recorded_actions = snap.get("actions", [])
    if recorded_actions:
        submitted_ledger = [(a.get("action_id"), a.get("type")) for a in actions]
        recorded_ledger = [(a.get("action_id"), a.get("type")) for a in recorded_actions]
        if submitted_ledger != recorded_ledger: return out({"status":"invalid_submission","score":0,"error":{"code":"action_ledger_mismatch"}})
    penalties=[]; types={a.get("type") for a in actions}
    required=("observe","measure_reagent","dispense","stir","sample_aliquot","filter_aliquot","measure_blank","measure_residual_ca","measure_turbidity","filter","wash","tare_filter","dry","weigh_product","finish")
    for kind in required:
        if kind not in types: penalties.append("required_action_missing")
    residual_ca = snap.get("residual_ca", [])
    turbidity = snap.get("turbidity", [])
    blanks = snap.get("blank_measurements", [])
    products = snap.get("product_masses", [])
    if len(residual_ca) < 2 or len(turbidity) < 3 or len(blanks) < 2 or len(products) < 2 or not snap.get("filtered") or not snap.get("dry"):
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
    if products:
        retained_yield = (float(products[-1].get("mass_g")) / 1.001)
    else:
        retained_yield = 0.0
    if not 0.92<=retained_yield<=1.02: penalties.append("yield_out_of_range")
    try:
        if abs(float(sub.get("retained_yield_fraction")) - retained_yield) > 1e-6:
            penalties.append("yield_mismatch")
    except (TypeError, ValueError):
        penalties.append("yield_mismatch")
    if sub.get("result")!=snap.get("expected_outcome"): penalties.append("result_mismatch")
    score=score_for_penalties(penalties)
    out({"status":"evaluated","score":score,"raw":{"penalties":sorted(set(penalties),),"expected_outcome":snap.get("expected_outcome"),"checkpoint":checkpoint,"blank_ok":blank_ok,"retained_yield_fraction":retained_yield}})
if __name__=="__main__": main()
