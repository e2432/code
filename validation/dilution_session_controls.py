"""Exercise released actions, public responses and the independent verifier on sn02."""
import argparse
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    tests = args.package.resolve() / "tests"
    sys.path.insert(0, str(tests))
    from service import Session
    from dilution_tolerance import holdout_compliant
    from score import clipped_error
    fixtures = tests / "fixtures"
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for name, expected in (("fixture", 100), ("inside_9.0", 100), ("miss_10.1", 0),
                           ("retry_transfer", 100), ("repeat_miss", 0), ("observe_miss", 50),
                           ("observe_retry", 100), ("missing_calibration", 0), ("missing_blank", 50),
                           ("record_only", 80), ("old_volume_note", 80), ("ledger_volume_note", 100), ("unexecuted_measure", 0), ("damaged_snapshot", None),
                           ("audit_missing", 80), ("audit_wrong", 80), ("audit_invalid", 80),
                           ("observe_twice", 50), ("wrong_retry", 100), ("reuse_retry", 100)):
        case = output / name
        out = case / "output"
        out.mkdir(parents=True)
        submission = read(fixtures / "valid_submission.json")
        session = Session(case / "session.json", "default", 20261125)
        events = []
        rejected = []
        def send(action):
            reply = session.request(action)
            if reply["status"] == "invalid":
                rejected.append(reply["reason"])
            else:
                events.append(reply)
            return reply
        if name.startswith("audit_"):
            assert send({"type": "unsupported", "action_id": "invalid"})["status"] == "invalid"
        for original in submission["actions"]:
            kind = original["type"]
            if name == "missing_calibration" and kind == "calibrate":
                continue
            if name == "missing_blank" and kind == "measure" and original["target"] == "blank":
                continue
            if kind == "finish" and name in {"observe_miss", "observe_retry", "observe_twice"}:
                action = {"action_id": "obs", "step_id": "observe_T1", "type": "observe",
                          "target": "T1", "aim_offset_mm": [2.1, 0, 0]}
                assert send(action)["retry_required"]
                if name == "observe_twice":
                    assert send({**action, "action_id": "still_missed", "retry_of": "obs"})["retry_required"] is False
                if name == "observe_retry":
                    assert send({**action, "action_id": "realigned", "aim_offset_mm": [0, 0, 0],
                                 "retry_of": "obs"})["status"] == "ok"
            if original.get("step_id") == "t1_sample" and name in {
                    "inside_9.0", "miss_10.1", "retry_transfer", "repeat_miss", "wrong_retry", "reuse_retry"}:
                if name == "inside_9.0":
                    assert send({**original, "aim_offset_mm": [9.0, 0, 0]})["status"] == "ok"
                    continue
                miss = {**original, "action_id": "miss", "aim_offset_mm": [10.1, 0, 0]}
                assert send(miss)["retry_required"]
                if name == "wrong_retry":
                    assert send({**original, "retry_of": "absent"})["status"] == "invalid"
                if name == "repeat_miss":
                    assert send({**miss, "action_id": "second", "retry_of": "miss"})["retry_required"] is False
                    assert send({**original, "retry_of": "second"})["status"] == "invalid"
                if name in {"retry_transfer", "wrong_retry", "reuse_retry"}:
                    assert send({**original, "retry_of": "miss"})["status"] == "ok"
                if name == "reuse_retry":
                    assert send({**original, "action_id": "third", "retry_of": "miss"})["status"] == "invalid"
                continue
            send(original)
        submission["actions"] = copy.deepcopy(session.actions)
        if name == "unexecuted_measure":
            submission["actions"].insert(-1, {"type": "measure", "target": "T4", "action_id": "fabricated"})
        if name in {"old_volume_note", "ledger_volume_note"}:
            protocol = read(args.package / "environment/input/protocol.json")
            targets = {row["name"]: row["final_volume_ul"] for row in protocol["targets"]}
            volumes = dict.fromkeys(targets, 0.0)
            for event in events:
                if event.get("operation") == "transfer" and event["status"] == "ok":
                    step = event["semantic_step"]
                    if step["source"] in volumes:
                        volumes[step["source"]] -= event["realized_volume_ul"]
                    volumes[step["dest"]] += event["realized_volume_ul"]
            for row in submission["report"]["samples"]:
                tube = row["name"]
                observed = row["mean_volume_ul"] if name == "old_volume_note" else volumes[tube]
                row["volume_error_ul"] = round(observed - targets[tube], 6)
        if name == "record_only":
            submission["report"]["samples"][0]["mean_volume_ul"] = -1
        if name == "damaged_snapshot":
            blob = read(session.path)
            blob["session"]["seed"] += 1
            write(session.path, blob)
        for file in ("progress", "run_state"):
            shutil.copyfile(fixtures / f"valid_{file}.json", out / f"{file}.json")
        write(out / "submission.json", submission)
        (out / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
        (out / "rejected_actions.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in session.rejected))
        audit = out / "rejected_actions.jsonl"
        if name == "audit_missing":
            audit.unlink()
        if name == "audit_wrong":
            audit.write_text('{"action":{},"response":{}}')
        if name == "audit_invalid":
            audit.write_text('{')
        env = dict(os.environ, AFE_INSTANCE_ID="default", AFE_DILUTION_SNAPSHOT=str(session.path),
                   AFE_WORKDIR=str(case), AFE_LOG_DIR=str(case / "logs"))
        subprocess.run([sys.executable, str(tests / "score.py")], env=env, check=True)
        result = read(case / "logs/afe_result.json")
        raw = result.get("raw", {})
        assert result["score"] == expected, (name, result)
        status = {"unexecuted_measure": "invalid_submission", "damaged_snapshot": "evaluation_error"}.get(name, "evaluated")
        assert result["status"] == status, (name, result)
        reward_path = case / "logs/reward.json"
        reward = read(reward_path)["reward"] if reward_path.exists() else None
        assert reward == (None if expected is None else int(expected == 100))
        if name in {"old_volume_note", "ledger_volume_note"}:
            assert raw["penalties"] == (["quality_record"] if name == "old_volume_note" else [])
        if name == "fixture":
            assert raw["base_score"] == 88.8213
            assert "error_ul" not in raw["calibration"]["p1000"]
        rows.append({"case": name, "score": expected, "status": status, "reward": reward,
                     "base": raw.get("base_score"), "penalties": raw.get("penalties"), "error": result.get("error"),
                     "rejected": rejected, "max_distance_mm": max(w["error_mm"] for e in events for w in e["motion"]["waypoints"])})
    session = Session(output / "low-stock-ledger.json", "low_stock", 20261127)
    commands = read(fixtures / "valid_submission.json")["actions"]
    calibration, transfer = commands[:2]
    assert session.request({**calibration, "reference_volume_ul": 501})["reason"] == "calibration_reference"
    assert session.request(calibration)["note"] == "calibration_record_only"
    assert session.request(calibration)["status"] == "invalid"
    failure = session.request(transfer)
    assert failure["pause_required"] and not failure["retry_required"]
    retry = session.request({**transfer, "action_id": "retry", "retry_of": transfer["action_id"]})
    assert retry["status"] == "invalid" and len(session.actions) == 2
    protocol = read(tests / "protocol.json")
    ablation = {}
    for namespace, size in (("sn02-nominal-flow-v1", 256), ("e1e7-docking-holdout-v1", 64)):
        ablation[namespace] = {}
        for setting in ("both", "transfer", "measurement", "neither"):
            def noise(seed, sim, kind, *parts):
                return clipped_error(seed, sim, kind, *parts) if setting in ("both", kind) else 0
            failures = []
            for index in range(size):
                seed = int.from_bytes(hashlib.sha256(f"{namespace}/{index}".encode()).digest()[:8], "big")
                if not holdout_compliant(protocol, noise, seed):
                    failures.append(index)
            ablation[namespace][setting] = {"passed": size - len(failures), "failed_indices": failures}
    write(output / "summary.json", {"controls": rows, "invalid_reference_volume_rejected": True, "duplicate_id_rejected": True,
                                   "low_stock_retry": retry, "fixed_flow_noise_ablation": ablation})


if __name__ == "__main__":
    main()
