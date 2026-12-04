"""Paired release-verifier controls for a single pipette aim offset in sn02's SIF."""
import argparse
import copy
import hashlib
import json
import shutil
import sys
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, help="extracted task_package directory")
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    tests = args.release.resolve() / "tests"
    sys.path.insert(0, str(tests))
    from service import Session
    dest = args.output.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    original = json.loads((tests / "fixtures/valid_submission.json").read_bytes())
    rows = []
    cases = [("center", [0, 0, 0], 100), ("precision_warning", [2.1, 0, 0], 100),
             ("inside", [9.4, 0, 0], 100), ("outside", [9.6, 0, 0], 0),
             ("below_rim", [0, 0, 0.9], 100), ("above_rim", [0, 0, 1.1], 0),
             ("below_floor", [0, 0, -50], 0)]
    cases.extend((f"hover_{dz}", [0, 0, dz], 0) for dz in (10, 40, 49))
    for name, offset, expected in cases:
        work = dest / name / "output"
        work.mkdir(parents=True)
        logs = work.parent / "logs"
        logs.mkdir()
        sub = copy.deepcopy(original)
        action = next(a for a in sub["actions"] if a["type"] == "transfer")
        action["aim_offset_mm"] = offset
        session = Session(work.parent / "session.json", "default", 20261125)
        for command in sub["actions"]:
            session.request(command)
        (work / "submission.json").write_text(json.dumps(sub))
        for file in ("progress.json", "run_state.json", "events.jsonl"):
            shutil.copyfile(tests / "fixtures" / (file if file.endswith("jsonl") else "valid_" + file), work / file)
        cmd = ["apptainer", "exec", "--containall", "--cleanenv", "--net", "--network", "none",
               "--no-mount", "hostfs,cwd,bind-paths", "--pwd", "/tmp", "--env", "AFE_INSTANCE_ID=default",
               "-B", f"{session.path}:/run/afe-verifier/export.json:ro", "-B", f"{tests}:/tests:ro", "-B", f"{work}:/work/output:ro", "-B", f"{logs}:/logs/verifier",
               str(args.image.resolve()), "/bin/sh", "/tests/test.sh"]
        subprocess.run(cmd, check=True)
        res = json.loads((logs / "afe_result.json").read_bytes())
        reward = json.loads((logs / "reward.json").read_bytes())["reward"]
        raw = res["raw"]
        check = next(row for row in raw["motion_checks"] if row["action_id"] == action["action_id"])
        assert res["status"] == "evaluated" and res["score"] == expected and reward == int(expected == 100)
        assert check["ok"] == (expected == 100)
        assert ("pipette_outside_opening" in raw["penalties"]) == (expected == 0)
        rows.append(dict(case=name, command_mm=offset, score=res["score"], reward=reward,
                         report_sha256=hashlib.sha256(json.dumps(sub["report"], sort_keys=True).encode()).hexdigest(),
                         check=check, base=raw["base_score"], penalties=raw["penalties"]))
    (dest / "summary.json").write_text(json.dumps(rows, indent=2))
    print([(r["case"], r["score"]) for r in rows])


if __name__ == "__main__":
    main()
