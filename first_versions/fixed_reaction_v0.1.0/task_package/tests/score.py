import json, os
from pathlib import Path
WORK=Path(os.environ.get("AFE_WORKDIR","/work")); LOG=Path(os.environ.get("AFE_LOG_DIR","/logs/verifier")); SNAP=Path(os.environ.get("AFE_REACTION_SNAPSHOT","/reaction_snapshot/session.json"))
def out(result):
    LOG.mkdir(parents=True,exist_ok=True); (LOG/"afe_result.json").write_text(json.dumps(result,indent=2))
    if result.get("status")=="evaluated": (LOG/"reward.json").write_text(json.dumps({"reward":int(result.get("score")==100)}))
def main():
    pin=os.environ.get("AFE_INSTANCE_ID")
    if not pin: return out({"status":"evaluation_error","score":None,"error":{"code":"missing_instance_pin"}})
    try: sub=json.loads((WORK/"output/submission.json").read_text()); snap=json.loads(SNAP.read_text())
    except Exception as exc: return out({"status":"evaluation_error","score":None,"error":{"code":"snapshot_unavailable","message":str(exc)}})
    if sub.get("instance_id")!=pin: return out({"status":"invalid_submission","score":0,"error":{"code":"instance_mismatch"}})
    actions=sub.get("actions",[])
    if len({a.get("action_id") for a in actions})!=len(actions): return out({"status":"invalid_submission","score":0,"error":{"code":"duplicate_action_id"}})
    penalties=[]; types={a.get("type") for a in actions}
    required=("observe","measure_reagent","dispense","stir","sample_aliquot","filter_aliquot","measure_residual_ca","measure_turbidity","filter","wash","tare_filter","dry","weigh_product","finish")
    for kind in required:
        if kind not in types: penalties.append("required_action_missing")
    if len(snap.get("residual_ca",[]))<2 or len(snap.get("turbidity",[]))<3 or not snap.get("filtered") or not snap.get("dry"): penalties.append("checkpoint_or_postprocess_missing")
    if not snap.get("checkpoint"): penalties.append("checkpoint_failed")
    if not 0.92<=float(sub.get("retained_yield_fraction",0))<=1.02: penalties.append("yield_out_of_range")
    if not snap.get("blank_ok"): penalties.append("blank_failed")
    if sub.get("result")!=snap.get("expected_outcome"): penalties.append("result_mismatch")
    score=100 if not penalties else 50
    out({"status":"evaluated","score":score,"raw":{"penalties":sorted(set(penalties)),"expected_outcome":snap.get("expected_outcome")}})
if __name__=="__main__": main()
