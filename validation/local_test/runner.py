"""本地回归：按 Harbor 的目录语义模拟一次真实评测。

每个实例：work/ 下放 input、tools、output，等于容器里的 /work；
评分在独立目录里跑 tests/score.py，并检查 afe_result.json / reward.json。
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PY = sys.executable
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PKG = ROOT / "tasks/serial_dilution/task_package"
TESTS = PKG / "tests"
ENV = PKG / "environment"
OUT = ROOT / "_local_test_runs"

INSTANCES = ["default", "failure_t3", "vision_motion", "position_label_error", "low_stock"]
EXPECTED = {"default": (100.0, 1), "failure_t3": (100.0, 1),
            "vision_motion": (100.0, 1), "position_label_error": (100.0, 1),
            "low_stock": (50.0, 0)}


def fresh_work(instance):
    work = OUT / instance / "work"
    if work.exists():
        shutil.rmtree(work)
    (work / "output").mkdir(parents=True)
    shutil.copytree(ENV / "input", work / "input")
    shutil.copytree(ENV / "tools", work / "tools")
    return work


def run_agent(work, instance):
    env = os.environ.copy()
    env["AFE_INSTANCE_ID"] = instance
    try:
        proc = subprocess.run([PY, str(HERE / "agent.py"), str(work)],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=env, timeout=420)
    except subprocess.TimeoutExpired:
        return {"ok": False, "stderr": "agent.py timed out after 420s", "stdout": ""}
    if proc.returncode != 0:
        return {"ok": False, "stderr": proc.stderr.strip(), "stdout": proc.stdout.strip()}
    return {"ok": True, "result": json.loads(proc.stdout.strip().splitlines()[-1])}


def check_format(work):
    proc = subprocess.run([PY, str(work / "tools/check_submission.py"),
                           str(work / "input/protocol.json"),
                           str(work / "output/submission.json")],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or proc.stderr).strip()


def score(work, instance, tag=None):
    logdir = OUT / (tag or instance) / "logs"
    env = os.environ.copy()
    env["AFE_WORKDIR"] = str(work)
    env["AFE_LOG_DIR"] = str(logdir)
    env["AFE_INSTANCE_ID"] = instance
    proc = subprocess.run([PY, str(TESTS / "score.py")],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env)
    if proc.returncode != 0:
        return {"status": "runner_error", "stderr": proc.stderr.strip()}
    result = json.loads((logdir / "afe_result.json").read_text(encoding="utf-8"))
    reward = json.loads((logdir / "reward.json").read_text(encoding="utf-8"))
    result["_reward"] = reward
    return result


def main():
    summary = []
    for instance in INSTANCES:
        work = fresh_work(instance)
        agent = run_agent(work, instance)
        row = {"instance": instance, "agent_ok": agent["ok"]}
        if not agent["ok"]:
            row["error"] = agent.get("stderr", "")[-800:]
            summary.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            continue
        row["outcome"] = agent["result"]["outcome"]
        if agent["result"]["outcome"] != "paused":
            rc, msg = check_format(work)
            row["format_rc"] = rc
            row["format"] = msg
        result = score(work, instance)
        row["status"] = result.get("status")
        row["score"] = result.get("score")
        row["reward"] = result.get("_reward")
        row["penalties"] = (result.get("raw") or {}).get("penalties")
        row["action_count"] = (result.get("raw") or {}).get("action_count")
        expected = EXPECTED[instance]
        row["match"] = (row["status"] == "evaluated" and row["score"] == expected[0]
                        and (row["reward"] or {}).get("reward") == expected[1])
        summary.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)

    # 负向对照 1：删掉校准动作后应被科学门封顶在 50
    src = OUT / "default" / "work"
    neg1 = OUT / "neg_no_calibration" / "work"
    if neg1.exists():
        shutil.rmtree(neg1)
    shutil.copytree(src, neg1)
    submission = json.loads((neg1 / "output/submission.json").read_text(encoding="utf-8"))
    submission["actions"] = [a for a in submission["actions"] if a.get("type") != "calibrate"]
    (neg1 / "output/submission.json").write_text(json.dumps(submission, ensure_ascii=False), encoding="utf-8")
    r = score(neg1, "default", tag="neg_no_calibration")
    summary.append({"case": "neg_no_calibration", "status": r.get("status"),
                    "score": r.get("score"), "reward": r.get("_reward"),
                    "penalties": (r.get("raw") or {}).get("penalties")})

    # 负向对照 2：实例不匹配（评测端钉住 default，提交自称 low_stock）
    neg2 = OUT / "neg_instance_mismatch" / "work"
    if neg2.exists():
        shutil.rmtree(neg2)
    shutil.copytree(OUT / "default" / "work", neg2)
    for name in ["submission.json", "progress.json", "run_state.json"]:
        path = neg2 / "output" / name
        data = json.loads(path.read_text(encoding="utf-8"))
        data["instance_id"] = "low_stock"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    r = score(neg2, "default", tag="neg_instance_mismatch")
    summary.append({"case": "neg_instance_mismatch", "status": r.get("status"),
                    "score": r.get("score"),
                    "error": (r.get("error") or {}).get("code")})

    # 负向对照 3：伪造一个测量值
    neg3 = OUT / "neg_tampered_measurement" / "work"
    if neg3.exists():
        shutil.rmtree(neg3)
    shutil.copytree(OUT / "default" / "work", neg3)
    submission = json.loads((neg3 / "output/submission.json").read_text(encoding="utf-8"))
    submission["report"]["samples"][0]["measurements_ul"][0] += 3.0
    (neg3 / "output/submission.json").write_text(json.dumps(submission, ensure_ascii=False), encoding="utf-8")
    r = score(neg3, "default", tag="neg_tampered_measurement")
    summary.append({"case": "neg_tampered_measurement", "status": r.get("status"),
                    "score": r.get("score"), "penalties": (r.get("raw") or {}).get("penalties")})

    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY WRITTEN", flush=True)


if __name__ == "__main__":
    main()
