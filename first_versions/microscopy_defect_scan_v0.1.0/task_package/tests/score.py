import json
import os
from pathlib import Path

WORK = Path(os.environ.get("AFE_WORKDIR", "/work"))
LOG = Path(os.environ.get("AFE_LOG_DIR", "/logs/verifier"))
SNAPSHOT = Path(os.environ.get("AFE_MICROSCOPE_SNAPSHOT", "/microscope_snapshot/session.json"))
SCIENCE_PENALTIES = {
    "coverage_or_budget", "control_missing", "result_mismatch", "required_action_missing",
}
EVIDENCE_PENALTIES = {"frame_evidence_missing", "frame_hash_mismatch"}
RECORD_PENALTIES = {"quality_record_missing"}

def write_result(result):
    LOG.mkdir(parents=True, exist_ok=True)
    (LOG / "afe_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    if result.get("status") == "evaluated":
        (LOG / "reward.json").write_text(json.dumps({"reward": int(result.get("score") == 100)}), encoding="utf-8")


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
        submission = json.loads((WORK / "output" / "submission.json").read_text(encoding="utf-8"))
        snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    except Exception as exc:
        return write_result({"status": "evaluation_error", "score": None, "error": {"code": "snapshot_unavailable", "message": str(exc)}})
    if submission.get("instance_id") != pin:
        return write_result({"status": "invalid_submission", "score": 0, "error": {"code": "instance_mismatch"}})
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
    for required in ("observe", "navigate", "focus_probe", "move_tile", "acquire", "finish"):
        if required not in types:
            penalties.append("required_action_missing")
    frame_records = snapshot.get("frame_records", [])
    acquired_tiles = {frame.get("tile_id") for frame in frame_records if frame.get("tile_id")}
    if snapshot.get("frames", 0) > 52 or len(acquired_tiles) < 25:
        penalties.append("coverage_or_budget")
    if not {"positive", "negative"}.issubset({frame.get("control") for frame in frame_records if frame.get("control")}):
        penalties.append("control_missing")
    submitted_frames = submission.get("frame_ids")
    actual_frame_ids = [frame.get("frame_id") for frame in frame_records]
    if not isinstance(submitted_frames, list) or set(submitted_frames) != set(actual_frame_ids):
        penalties.append("frame_evidence_missing")
    if submission.get("result") != snapshot.get("expected_outcome"):
        penalties.append("result_mismatch")
    score = score_for_penalties(penalties)
    write_result({"status": "evaluated", "score": score, "raw": {"penalties": sorted(set(penalties)), "expected_outcome": snapshot.get("expected_outcome")}})

if __name__ == "__main__":
    main()
