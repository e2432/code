import math
import hashlib
import json, os
from pathlib import Path
from process_records import check_records
WORK=Path(os.environ.get("AFE_WORKDIR","/work")); LOG=Path(os.environ.get("AFE_LOG_DIR","/logs/verifier")); SNAP=Path(os.environ.get("AFE_XRD_SNAPSHOT","/xrd_snapshot/verifier_session.json"))
SCIENCE_PENALTIES = {"diagnostic_peaks", "phase_mismatch", "scan_not_ready", "required_action_missing", "budget_exceeded"}
EVIDENCE_PENALTIES = {"scan_evidence_missing", "spectrum_evidence_missing"}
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
def valid_peak_list(values):
    return isinstance(values, list) and all(type(x) in (float, int) and math.isfinite(x) for x in values)


def joint_peaks(reported, observed, reference, tolerance):
    """Match sorted triples once each; advance the lowest angle if the span is too large."""
    groups = [sorted(set(values)) for values in (reported, observed, reference)]
    indices = [0, 0, 0]
    matches = []
    while all(index < len(group) for index, group in zip(indices, groups)):
        triple = [group[index] for group, index in zip(groups, indices)]
        if max(triple) - min(triple) <= tolerance + 1e-12:
            matches.append(dict(zip(("reported", "observed", "reference"), triple)))
            indices = [index + 1 for index in indices]
        else:
            indices[triple.index(min(triple))] += 1
    return matches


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
    penalties=[]; types={a.get("type") for a in actions}
    ordered = [a.get("type") for a in recorded_actions]
    preparation = ["weigh", "grind", "sieve", "load_holder", "level", "inspect_mount", "lock_holder", "scan"]
    if (ordered[0] != "observe" or ordered[-1] != "finish" or ordered.count("finish") != 1
            or [kind for kind in ordered if kind in preparation] != preparation
            or any(a.get("status") != "accepted" for a in recorded_actions)):
        penalties.append("required_action_missing")
    if len(ordered) > 80:
        penalties.append("budget_exceeded")
    for required in ("observe","weigh","grind","sieve","load_holder","level","inspect_mount","lock_holder","scan","finish"):
        if required not in types: penalties.append("required_action_missing")
    if not snap.get("locked") or not snap.get("scanned"): penalties.append("scan_not_ready")
    peaks=sub.get("reported_peaks",[])
    if not valid_peak_list(peaks):
        return error("invalid_submission", "invalid_peaks", "Expected finite numeric peak positions.")
    protocol = json.loads(Path(__file__).with_name("protocol.json").read_bytes())
    references = protocol["reference_peak_table"].get(snap.get("phase"), [])
    matches = []
    if sub.get("phase")!=snap.get("phase"): penalties.append("phase_mismatch")
    scans = snap.get("scans", [])
    if len(scans) != 1 or not sub.get("scan_id") or sub.get("scan_id") != scans[-1].get("scan_id"):
        penalties.append("scan_evidence_missing")
    if len(scans) == 1:
        scan = scans[0]
        signal = scan.get("intensities")
        if not valid_peak_list(signal) or len(signal) != 3001:
            return error("evaluation_error", "spectrum_grid", "Expected 3001 finite intensities on the declared grid.")
        digest = hashlib.sha256(json.dumps(signal, separators=(",", ":")).encode()).hexdigest()
        if scan.get("spectrum_sha256") != digest:
            return error("evaluation_error", "spectrum_digest", "Intensity data disagree with the service digest.")
        observed = [10 + i * 0.02 for i in range(1, len(signal) - 1)
                    if signal[i] >= 0.3 and signal[i] > signal[i-1] and signal[i] >= signal[i+1]]
        matches = joint_peaks(peaks, observed, references, protocol["peak_tolerance_deg"])
        if len(matches) < protocol["minimum_diagnostic_peaks"]:
            penalties.append("diagnostic_peaks")
    if snap.get("scan_count", len(scans)) > 1 or snap.get("grind_count", 0) > 3 or snap.get("tip_count", 0) > 4:
        penalties.append("budget_exceeded")
    score=score_for_penalties(penalties)
    out({"status":"evaluated","score":score,"raw":{"matched_peaks_deg":matches,"peak_residuals_deg":[m["observed"] - m["reference"] for m in matches],"penalties":sorted(set(penalties)),"expected_outcome":snap.get("expected_outcome")}})
if __name__=="__main__": main()
