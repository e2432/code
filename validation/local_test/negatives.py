"""负向对照：直接调用 score.py（同进程 runpy），不经过子进程。"""

import json
import os
import runpy
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "_local_test_runs"
TESTS = ROOT / "tasks/serial_dilution/task_package" / "tests"


def score(work, logdir, instance):
    os.environ["AFE_WORKDIR"] = str(work)
    os.environ["AFE_LOG_DIR"] = str(logdir)
    os.environ["AFE_INSTANCE_ID"] = instance
    runpy.run_path(str(TESTS / "score.py"), run_name="__main__")
    result = json.loads((logdir / "afe_result.json").read_text(encoding="utf-8"))
    reward_path = logdir / "reward.json"
    reward = json.loads(reward_path.read_text(encoding="utf-8")) if reward_path.exists() else None
    return result, reward


def copy(work, tag):
    target = OUT / tag / "work"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(work, target)
    return target


def main():
    base = OUT / "default" / "work"
    rows = []

    work = copy(base, "neg_no_calibration")
    submission = json.loads((work / "output/submission.json").read_text(encoding="utf-8"))
    submission["actions"] = [a for a in submission["actions"] if a.get("type") != "calibrate"]
    (work / "output/submission.json").write_text(json.dumps(submission, ensure_ascii=False), encoding="utf-8")
    result, reward = score(work, OUT / "neg_no_calibration" / "logs", "default")
    rows.append({"case": "neg_no_calibration", "status": result["status"], "score": result["score"],
                 "reward": reward, "penalties": result["raw"]["penalties"]})

    work = copy(base, "neg_instance_mismatch")
    for name in ["submission.json", "progress.json", "run_state.json"]:
        path = work / "output" / name
        data = json.loads(path.read_text(encoding="utf-8"))
        data["instance_id"] = "low_stock"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    result, reward = score(work, OUT / "neg_instance_mismatch" / "logs", "default")
    rows.append({"case": "neg_instance_mismatch", "status": result["status"], "score": result["score"],
                 "reward": reward, "error": result.get("error", {}).get("code")})

    work = copy(base, "neg_tampered_measurement")
    submission = json.loads((work / "output/submission.json").read_text(encoding="utf-8"))
    submission["report"]["samples"][0]["measurements_ul"][0] += 3.0
    (work / "output/submission.json").write_text(json.dumps(submission, ensure_ascii=False), encoding="utf-8")
    result, reward = score(work, OUT / "neg_tampered_measurement" / "logs", "default")
    rows.append({"case": "neg_tampered_measurement", "status": result["status"], "score": result["score"],
                 "reward": reward, "penalties": result["raw"]["penalties"]})

    (OUT / "negatives.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    for row in rows:
        print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
