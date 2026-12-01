import json
import math
import os
from pathlib import Path

WORK = Path(os.environ.get("AFE_WORKDIR", "/work"))
LOG = Path(os.environ.get("AFE_LOG_DIR", "/logs/verifier"))
SNAPSHOT = Path(os.environ.get("AFE_READER_SNAPSHOT", "/reader_snapshot/session.json"))
PROTOCOL = Path(__file__).resolve().parent / "protocol.json"
CANDIDATE_BAND_HALF_WIDTH_UM = 8.0
SCIENCE_PENALTIES = {
    "classification", "estimate_mismatch", "curve_qc_failed", "result_mismatch",
    "plate_not_in_reader", "budget_exceeded", "required_action_missing",
}
EVIDENCE_PENALTIES = {
    "missing_unknown", "estimated_concentration", "curve_incomplete", "incomplete_readings",
}
RECORD_PENALTIES = {"quality_record", "read_id_missing"}

def write_result(result):
    LOG.mkdir(parents=True, exist_ok=True)
    (LOG / "afe_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if result.get("status") == "evaluated":
        (LOG / "reward.json").write_text(json.dumps({"reward": int(result.get("score") == 100)}), encoding="utf-8")

def fit_curve(readings, standard_wells):
    by_well = {row.get("well_id"): row for row in readings}
    points = [(c, by_well[w]["signal"]) for w, c in standard_wells.items() if w in by_well]
    if len(points) < 8:
        return None
    mean_c = sum(c for c, _ in points) / len(points)
    mean_s = sum(s for _, s in points) / len(points)
    denom = sum((c - mean_c) ** 2 for c, _ in points)
    slope = sum((c - mean_c) * (s - mean_s) for c, s in points) / denom if denom else 0
    intercept = mean_s - slope * mean_c
    residual = (sum((s - (intercept + slope * c)) ** 2 for c, s in points) / len(points)) ** 0.5
    return intercept, slope, residual, by_well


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
    pin = os.environ.get("AFE_INSTANCE_ID")
    if not pin:
        return write_result({"status": "evaluation_error", "score": None, "error": {"code": "missing_instance_pin"}})
    try:
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        submission = json.loads((WORK / "output" / "submission.json").read_text(encoding="utf-8"))
        snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    except Exception as exc:
        return write_result({"status": "evaluation_error", "score": None, "error": {"code": "snapshot_unavailable", "message": str(exc)}})
    if submission.get("instance_id") != pin:
        return write_result({"status": "invalid_submission", "score": 0, "error": {"code": "instance_mismatch"}})
    plate_map = protocol.get("plate_map", {})
    standard_wells = plate_map.get("standard_wells", {})
    unknown_wells = plate_map.get("unknown_wells", {})
    if not standard_wells or not unknown_wells:
        return write_result({"status": "evaluation_error", "score": None, "error": {"code": "protocol_plate_map_missing"}})
    actions = submission.get("actions", [])
    if len({a.get("action_id") for a in actions}) != len(actions):
        return write_result({"status": "invalid_submission", "score": 0, "error": {"code": "duplicate_action_id"}})
    recorded_actions = snapshot.get("actions", [])
    if recorded_actions:
        submitted_ledger = [(a.get("action_id"), a.get("type")) for a in actions]
        recorded_ledger = [(a.get("action_id"), a.get("type")) for a in recorded_actions]
        if submitted_ledger != recorded_ledger:
            return write_result({"status": "invalid_submission", "score": 0, "error": {"code": "action_ledger_mismatch"}})
    penalties = []
    types = {a.get("type") for a in actions}
    for required in ("observe_plate", "mix_plate", "incubate", "move_plate", "plate_read", "finish"):
        if required not in types:
            penalties.append("required_action_missing")
    if snapshot.get("position") != "reader":
        penalties.append("plate_not_in_reader")
    if snapshot.get("read_count", 0) > 2 or snapshot.get("tip_count", 0) > 24:
        penalties.append("budget_exceeded")
    readings = snapshot.get("readings", [{}])[-1].get("readings", [])
    curve = fit_curve(readings, standard_wells)
    if curve is None:
        penalties.append("curve_incomplete")
        curve_summary = None
    else:
        intercept, slope, residual, by_well = curve
        if slope <= 0 or residual > 5:
            penalties.append("curve_qc_failed")
        estimates = {}
        for well, sample_id in unknown_wells.items():
            if well in by_well and slope > 0:
                estimates.setdefault(sample_id, []).append((by_well[well]["signal"] - intercept) / slope)
        estimate_by_sample = {sid: sum(values) / len(values) for sid, values in estimates.items()}
        report = {item.get("sample_id"): item for item in submission.get("report", {}).get("unknowns", [])}
        for sample_id in sorted(set(unknown_wells.values())):
            estimate = estimate_by_sample.get(sample_id)
            if estimate is None:
                penalties.append("missing_unknown")
                continue
            recomputed = "indeterminate" if abs(estimate - 100) <= CANDIDATE_BAND_HALF_WIDTH_UM else ("above_threshold" if estimate > 100 + CANDIDATE_BAND_HALF_WIDTH_UM else "below_threshold")
            item = report.get(sample_id, {})
            if item.get("category") != recomputed:
                penalties.append("classification")
            if "estimated_um" not in item:
                penalties.append("estimated_concentration")
            else:
                try:
                    reported_estimate = float(item["estimated_um"])
                except (TypeError, ValueError):
                    penalties.append("estimated_concentration")
                    reported_estimate = None
                if reported_estimate is not None and not math.isfinite(reported_estimate):
                    penalties.append("estimated_concentration")
                elif reported_estimate is not None and abs(reported_estimate - estimate) > 1.0:
                    penalties.append("estimate_mismatch")
        curve_summary = {"intercept": intercept, "slope": slope, "rms": residual, "estimates_um": estimate_by_sample}
    if len(readings) < 27:
        penalties.append("incomplete_readings")
    if submission.get("result", "completed") != snapshot.get("expected_outcome", "completed"):
        penalties.append("result_mismatch")
    score = score_for_penalties(penalties)
    return write_result({"status": "evaluated", "score": score, "raw": {"outcome": submission.get("result", "completed") if score == 100 else "failed", "penalties": sorted(set(penalties)), "curve": curve_summary, "expected_outcome": snapshot.get("expected_outcome"), "band_half_width_um": CANDIDATE_BAND_HALF_WIDTH_UM, "band_status": "pending_calibration"}})

if __name__ == "__main__":
    main()

