import json, os
from pathlib import Path
WORK=Path(os.environ.get("AFE_WORKDIR","/work")); LOG=Path(os.environ.get("AFE_LOG_DIR","/logs/verifier")); SNAP=Path(os.environ.get("AFE_XRD_SNAPSHOT","/xrd_snapshot/session.json"))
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
    for required in ("observe","weigh","grind","sieve","load_holder","level","lock_holder","scan","finish"):
        if required not in types: penalties.append("required_action_missing")
    if not snap.get("locked") or not snap.get("scanned"): penalties.append("scan_not_ready")
    peaks=sub.get("reported_peaks",[])
    if len([peak for peak in peaks if any(abs(peak-ref)<=0.15 for ref in snap.get("peaks",[]))])<3: penalties.append("diagnostic_peaks")
    if sub.get("phase")!=snap.get("phase"): penalties.append("phase_mismatch")
    score=100 if not penalties else 50
    out({"status":"evaluated","score":score,"raw":{"penalties":sorted(set(penalties)),"expected_outcome":snap.get("expected_outcome")}})
if __name__=="__main__": main()
