import json
import os
from pathlib import Path

WORK = Path(os.environ.get("AFE_WORKDIR", "/work"))
LOG = Path(os.environ.get("AFE_LOG_DIR", "/logs/verifier"))
SNAPSHOT = Path(os.environ.get("AFE_MICROSCOPE_SNAPSHOT", "/microscope_snapshot/session.json"))

def write_result(result):
    LOG.mkdir(parents=True, exist_ok=True)
    (LOG / "afe_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    if result.get("status") == "evaluated":
        (LOG / "reward.json").write_text(json.dumps({"reward": int(result.get("score") == 100)}), encoding="utf-8")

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
    penalties = []
    types = {a.get("type") for a in actions}
    for required in ("observe", "navigate", "focus_probe", "move_tile", "acquire", "finish"):
        if required not in types:
            penalties.append("required_action_missing")
    if snapshot.get("frames", 0) > 52 or len(set(snapshot.get("tiles", []))) < 25:
        penalties.append("coverage_or_budget")
    if not {"positive", "negative"}.issubset(set(snapshot.get("controls", []))):
        penalties.append("control_missing")
    if submission.get("result") != snapshot.get("expected_outcome"):
        penalties.append("result_mismatch")
    score = 100 if not penalties else 50
    write_result({"status": "evaluated", "score": score, "raw": {"penalties": sorted(set(penalties)), "expected_outcome": snapshot.get("expected_outcome")}})

if __name__ == "__main__":
    main()
