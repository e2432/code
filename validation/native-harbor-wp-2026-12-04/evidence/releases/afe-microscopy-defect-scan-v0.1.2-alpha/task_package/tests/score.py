import hashlib
import json
import os
from pathlib import Path
from process_records import check_records

WORK = Path(os.environ.get("AFE_WORKDIR", "/work"))
LOG = Path(os.environ.get("AFE_LOG_DIR", "/logs/verifier"))
SNAPSHOT = Path(os.environ.get("AFE_MICROSCOPE_SNAPSHOT", "/microscope_snapshot/verifier_session.json"))
SCIENCE_PENALTIES = {
    "coverage_or_budget", "control_missing", "detection_mismatch", "result_mismatch", "required_action_missing",
}
EVIDENCE_PENALTIES = {"frame_evidence_missing", "frame_hash_mismatch"}
RECORD_PENALTIES = {"quality_record_missing"}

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
    if submission.get("instance_id") != pin:
        return write_result({"status": "invalid_submission", "score": 0, "error": {"code": "instance_mismatch", "message": "Instance mismatch."}})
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
    if not check_records(WORK / "output", pin, recorded_actions):
        return error("invalid_submission", "process_records", "Missing or inconsistent progress, run state or events.")
    records = snapshot.get("frame_records")
    if not isinstance(records, list):
        return error("evaluation_error", "snapshot_invalid", "Missing frame records.")
    frames = {}
    for frame in records:
        try:
            frame_id = frame["frame_id"]
            if not isinstance(frame["pixels"], list) or any(type(x) is not int for x in frame["pixels"]):
                raise ValueError("Pixel data must be an integer array")
            if frame.get("tile_id") is not None and not isinstance(frame["tile_id"], str) or frame.get("control") not in (None, "positive", "negative"):
                raise ValueError("Invalid tile or control")
            pixels = bytes(frame["pixels"])
            if len(pixels) != 64 or not isinstance(frame_id, str) or frame_id in frames:
                raise ValueError("Invalid frame or duplicate frame ID")
            if hashlib.sha256(pixels).hexdigest() != frame["image_sha256"]:
                return error("evaluation_error", "frame_hash_mismatch", "Service pixels disagree with the recorded digest.")
        except (KeyError, TypeError, ValueError) as exc:
            return error("evaluation_error", "snapshot_invalid", str(exc))
        frames[frame_id] = frame

    penalties = []
    types = {a["type"] for a in recorded_actions if a.get("status") == "accepted"}
    required = {"observe", "navigate", "focus_probe", "move_tile", "acquire", "finish"}
    if not required.issubset(types):
        penalties.append("required_action_missing")
    ordered = [a.get("type") for a in recorded_actions]
    if (ordered[-1] != "finish" or ordered.count("finish") != 1 or
            any(a.get("status") != "accepted" for a in recorded_actions) or
            "acquire" in ordered and ("focus_probe" not in ordered or ordered.index("focus_probe") > ordered.index("acquire"))):
        penalties.append("required_action_missing")
    tiles = {frame.get("tile_id") for frame in records if frame.get("control") is None}
    if len(ordered) > 120 or len(records) != snapshot.get("frames") or snapshot.get("frames", 0) > 52 or not {f"T{i}" for i in range(1, 26)}.issubset(tiles):
        penalties.append("coverage_or_budget")
    positive = [f for f in records if f.get("control") == "positive"]
    negative = [f for f in records if f.get("control") == "negative"]
    if (not positive or not negative or any(f["pixels"][0] < 160 for f in positive)
            or any(max(f["pixels"]) >= 160 for f in negative)):
        penalties.append("control_missing")
    submitted = submission.get("frame_ids", [])
    if not isinstance(submitted, list) or any(not isinstance(fid, str) or fid not in frames for fid in submitted):
        return error("invalid_submission", "unknown_frame", "A submitted frame reference is invalid.")
    if len(set(submitted)) != len(submitted):
        return error("invalid_submission", "duplicate_frame", "A submitted frame ID is repeated.")
    if set(submitted) != set(frames):
        penalties.append("frame_evidence_missing")
    hashes = submission.get("frame_hashes")
    if hashes != {fid: frame["image_sha256"] for fid, frame in frames.items()}:
        penalties.append("frame_hash_mismatch")

    found = set()
    detections = submission.get("detections")
    if not isinstance(detections, list):
        return error("invalid_submission", "invalid_detections", "Expected a list of detections.")
    for item in detections:
        if not isinstance(item, dict) or not isinstance(item.get("frame_id"), str) or item["frame_id"] not in frames:
            return error("invalid_submission", "unknown_frame", "A detection references an unknown frame.")
        index = item.get("pixel_index")
        if type(index) is not int or not 0 <= index < 64:
            return error("invalid_submission", "invalid_detection", "Pixel index must be in [0, 63].")
        if frames[item["frame_id"]].get("control"):
            penalties.append("detection_mismatch")
        found.add((frames[item["frame_id"]]["tile_id"], index))
    defects = snapshot.get("defects")
    if not isinstance(defects, list) or any(
        not isinstance(item, dict) or not isinstance(item.get("tile_id"), str)
        or type(item.get("pixel_index")) is not int or not 0 <= item["pixel_index"] < 64
        for item in defects
    ):
        return error("evaluation_error", "snapshot_invalid", "Invalid defect truth.")
    truth = {(item["tile_id"], item["pixel_index"]) for item in defects}
    if found != truth:
        penalties.append("detection_mismatch")
    if submission.get("result") != snapshot.get("expected_outcome"):
        penalties.append("result_mismatch")
    score = score_for_penalties(penalties)
    write_result({"status": "evaluated", "score": score, "raw": {"penalties": sorted(set(penalties)), "missed_defects": len(truth - found), "false_positives": len(found - truth), "expected_outcome": snapshot.get("expected_outcome")}})

if __name__ == "__main__":
    main()
