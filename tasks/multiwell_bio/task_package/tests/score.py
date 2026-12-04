import json
import math
import os
from pathlib import Path
from process_records import check_records

WORK = Path(os.environ.get("AFE_WORKDIR", "/work"))
LOG = Path(os.environ.get("AFE_LOG_DIR", "/logs/verifier"))
SNAPSHOT = Path(os.environ.get("AFE_READER_SNAPSHOT", "/reader_snapshot/verifier_session.json"))
PROTOCOL = Path(__file__).resolve().parent / "protocol.json"
CANDIDATE_BAND_HALF_WIDTH_UM = 8.0
SCIENCE_PENALTIES = {
    "loading_incomplete", "classification", "estimate_mismatch", "curve_qc_failed", "result_mismatch",
    "plate_not_in_reader", "budget_exceeded", "required_action_missing",
}
EVIDENCE_PENALTIES = {
    "missing_unknown", "estimated_concentration", "curve_incomplete", "incomplete_readings",
}
RECORD_PENALTIES = {"quality_record", "read_id_missing"}

def write_result(result):
    LOG.mkdir(parents=True, exist_ok=True)
    (LOG / "afe_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    reward = LOG / "reward.json"
    if result["status"] in {"evaluated", "invalid_submission"}:
        value = int(result["status"] == "evaluated" and result["score"] == 100)
        reward.write_text(json.dumps({"reward": value}), encoding="utf-8")
    else:
        reward.unlink(missing_ok=True)


def error(status, code, message):
    write_result({"status": status, "score": None if status == "evaluation_error" else 0,
           "error": {"code": code, "message": message}})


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

def loaded_before_read(actions, required_wells, final_read_id):
    loaded = set()
    contaminated = set()
    has_tip = False
    for action in actions:
        if action.get("status") != "accepted":
            continue
        kind = action.get("type")
        if kind == "pick_tip":
            has_tip = True
        elif kind == "dispense":
            well = action.get("well_id")
            if not isinstance(well, str) or well not in required_wells:
                continue
            volume = action.get("volume_ul")
            if (has_tip and action.get("sample_id") == required_wells[well]
                    and type(volume) in (float, int) and math.isfinite(volume) and volume > 0):
                loaded.add(well)
            else:
                contaminated.add(well)
        elif kind == "plate_read" and final_read_id and action.get("read_id") == final_read_id:
            return loaded - contaminated
    return set()


def main():
    pin = os.environ.get("AFE_INSTANCE_ID")
    if not pin:
        return write_result({"status": "evaluation_error", "score": None, "error": {"code": "missing_instance_pin", "message": "Missing instance pin."}})
    try:
        submission = json.loads((WORK / "output/submission.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        return error("invalid_submission", "missing_submission", str(exc))
    except (ValueError, UnicodeError) as exc:
        return error("invalid_submission", "invalid_submission_json", str(exc))
    except OSError as exc:
        return error("evaluation_error", "submission_unreadable", str(exc))
    if not isinstance(submission, dict):
        return error("invalid_submission", "invalid_submission_json", "Expected a JSON object.")
    try:
        snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return error("evaluation_error", "snapshot_unavailable", str(exc))
    if not isinstance(snapshot, dict) or snapshot.get("instance_id") != pin or not isinstance(snapshot.get("actions"), list) or not snapshot["actions"]:
        return error("evaluation_error", "snapshot_invalid", "Missing service ledger or wrong snapshot instance.")
    try:
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return error("evaluation_error", "protocol_unavailable", str(exc))
    if submission.get("instance_id") != pin:
        return write_result({"status": "invalid_submission", "score": 0, "error": {"code": "instance_mismatch", "message": "Instance mismatch."}})
    plate_map = protocol.get("plate_map", {})
    standard_wells = plate_map.get("standard_wells", {})
    unknown_wells = plate_map.get("unknown_wells", {})
    if not standard_wells or not unknown_wells:
        return write_result({"status": "evaluation_error", "score": None, "error": {"code": "protocol_plate_map_missing", "message": "Protocol plate map missing."}})
    actions = submission.get("actions", [])
    if not isinstance(actions, list) or any(not isinstance(a, dict) or not isinstance(a.get("action_id"), str) or not a["action_id"] for a in actions):
        return error("invalid_submission", "invalid_actions", "Actions require nonempty string IDs.")
    if len({a.get("action_id") for a in actions}) != len(actions):
        return write_result({"status": "invalid_submission", "score": 0, "error": {"code": "duplicate_action_id", "message": "Duplicate action id."}})
    recorded_actions = snapshot.get("actions", [])
    if any(not isinstance(a, dict) for a in recorded_actions):
        return error("evaluation_error", "snapshot_invalid", "Malformed service action.")
    submitted_ledger = [(a.get("action_id"), a.get("type")) for a in actions]
    recorded_ledger = [(a.get("action_id"), a.get("type")) for a in recorded_actions]
    if submitted_ledger != recorded_ledger:
        return write_result({"status": "invalid_submission", "score": 0, "error": {"code": "action_ledger_mismatch", "message": "Action ledger mismatch."}})
    penalties = []
    types = {a.get("type") for a in recorded_actions if a.get("status") == "accepted"}
    for required in ("observe_plate", "mix_plate", "incubate", "move_plate", "plate_read", "finish"):
        if required not in types:
            penalties.append("required_action_missing")
    if snapshot.get("position") != "reader":
        penalties.append("plate_not_in_reader")
    if snapshot.get("read_count", 0) > 2 or snapshot.get("tip_count", 0) > 24:
        penalties.append("budget_exceeded")
    if len(recorded_actions) > 120 or snapshot.get("budget_exceeded"):
        penalties.append("budget_exceeded")
    accepted = [a for a in recorded_actions if a.get("status") == "accepted"]
    if not accepted or accepted[-1].get("type") != "finish" or sum(a.get("type") == "finish" for a in accepted) != 1:
        penalties.append("required_action_missing")
    mixed = False
    seconds = 0
    for action in accepted:
        kind = action.get("type")
        if kind in {"dispense", "mix_plate"}:
            mixed, seconds = kind == "mix_plate", 0
        elif kind == "incubate":
            duration = action.get("seconds")
            if not mixed or type(duration) is not int or duration <= 0:
                penalties.append("required_action_missing")
            else:
                seconds += duration
        elif kind == "plate_read" and (not mixed or seconds < 600):
            penalties.append("required_action_missing")
    reads = snapshot.get("readings")
    if not isinstance(reads, list):
        return error("evaluation_error", "snapshot_invalid", "Missing reader acquisition ledger.")
    readings = []
    if reads:
        if not isinstance(reads[-1], dict) or not isinstance(reads[-1].get("readings"), list):
            return error("evaluation_error", "snapshot_invalid", "Malformed reader acquisition.")
        readings = reads[-1]["readings"]
    if any(not isinstance(row, dict) or not isinstance(row.get("well_id"), str)
           or type(row.get("signal")) not in (int, float) or not math.isfinite(row["signal"])
           for row in readings):
        return error("evaluation_error", "snapshot_invalid", "Malformed well signal.")
    loaded = loaded_before_read(recorded_actions, unknown_wells, reads[-1].get("read_id") if reads else None)
    if loaded != set(unknown_wells):
        penalties.append("loading_incomplete")
    well_ids = [row["well_id"] for row in readings]
    required_wells = set(standard_wells) | set(unknown_wells)
    if not required_wells.issubset(well_ids) or len(set(well_ids)) != len(well_ids):
        penalties.append("incomplete_readings")
    report_data = submission.get("report", {})
    if not isinstance(report_data, dict) or not isinstance(report_data.get("unknowns", []), list):
        return error("invalid_submission", "invalid_report", "Expected an object with an unknowns list.")
    report = {}
    for item in report_data.get("unknowns", []):
        if not isinstance(item, dict) or not isinstance(item.get("sample_id"), str) or item["sample_id"] in report:
            return error("invalid_submission", "invalid_report", "Expected unique, named unknown records.")
        report[item["sample_id"]] = item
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
    if submission.get("result", "completed") != snapshot.get("expected_outcome", "completed"):
        penalties.append("result_mismatch")
    if not check_records(WORK / "output", pin, actions):
        return error("invalid_submission", "process_records", "Missing or inconsistent progress, run state or events.")
    score = score_for_penalties(penalties)
    return write_result({"status": "evaluated", "score": score, "raw": {"outcome": submission.get("result", "completed") if score == 100 else "failed", "penalties": sorted(set(penalties)), "curve": curve_summary, "expected_outcome": snapshot.get("expected_outcome"), "band_half_width_um": CANDIDATE_BAND_HALF_WIDTH_UM, "band_status": "pending_calibration", "loaded_unknown_wells": sorted(loaded)}})

if __name__ == "__main__":
    main()

