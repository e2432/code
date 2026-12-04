"""受测 Agent 的本地替身：只通过任务包公开接口完成连续稀释。

它只使用 instruction.md 声明的两个工具：
  python3 tools/feedback.py --protocol input/protocol.json --state output/feedback_state.json --action output/next_action.json
  python3 tools/check_submission.py input/protocol.json output/submission.json

不读取仿真内部状态文件，只用反馈里的 realized_volume_ul / measured_volume_ul
重建体积与溶质，并据此写报告。用作测试探针，不属于任务包交付物。
"""

import contextlib
import io
import json
import os
import runpy
import statistics
import sys
from pathlib import Path

PY = sys.executable


def call_feedback(work, state_path, action_path, instance_id):
    """按题文给出的 CLI 参数调用 feedback.py（同进程执行，避免 Windows 管道抖动）。"""
    argv = ["feedback.py",
            "--protocol", str(work / "input/protocol.json"),
            "--state", str(state_path),
            "--action", str(action_path),
            "--instance-id", instance_id]
    buffer = io.StringIO()
    saved = sys.argv
    sys.argv = argv
    try:
        with contextlib.redirect_stdout(buffer):
            runpy.run_path(str(work / "tools/feedback.py"), run_name="__main__")
    finally:
        sys.argv = saved
    return json.loads(buffer.getvalue())


def main():
    work = Path(sys.argv[1]).resolve()
    instance_id = os.environ.get("AFE_INSTANCE_ID", "default")
    solve(work, instance_id, call_feedback)


def solve(work, instance_id, send):
    protocol = json.loads((work / "input/protocol.json").read_text(encoding="utf-8-sig"))
    steps_by_id = {s["id"]: s for s in protocol["steps"] if s.get("id")}
    tolerance = float(protocol["transfer_tolerance_ul"])

    state_path = work / "output/feedback_state.json"
    action_path = work / "output/next_action.json"

    stock_v = float(protocol["stock"]["volume_ul"])
    containers = {
        "stock": {"v": stock_v, "s": stock_v * protocol["stock"]["concentration_um"]},
        "diluent": {"v": float(protocol["diluent"]["volume_ul"]), "s": 0.0},
        "blank": {"v": float(protocol["blank"]["volume_ul"]), "s": 0.0},
        "standard": {
            "v": float(protocol["standard"]["volume_ul"]),
            "s": float(protocol["standard"]["volume_ul"]) * float(protocol["standard"]["concentration_um"]),
        },
    }
    for target in protocol["targets"]:
        containers[target["name"]] = {"v": 0.0, "s": 0.0}

    actions = []
    rejected = []
    events = []
    status_map = {"ok": "ok", "failed": "failed", "paused": "paused", "finished": "finished", "completed": "finished", "invalid": "invalid"}

    def act(action):
        action = dict(action)
        action.setdefault("action_id", f"a{len(actions):03d}-{action.get('type')}")
        action_path.write_text(json.dumps(action, ensure_ascii=False), encoding="utf-8")
        feedback = send(work, state_path, action_path, instance_id)
        if feedback.get("status") == "invalid":
            rejected.append({"action": action, "response": feedback})
            return feedback, action["action_id"]
        actions.append(action)
        event = {"action_id": action["action_id"],
                 "status": status_map.get(feedback.get("status"), feedback.get("status"))}
        if feedback.get("status") == "paused":
            event.update({key: action[key] for key in ("reason", "last_failed_action_id", "last_safe_checkpoint")})
        events.append(event)
        return feedback, action["action_id"]

    def attempt(action, retry=True):
        feedback, aid = act(action)
        if (retry and feedback.get("status") == "failed"
                and feedback.get("retry_required")
                and feedback.get("reason") != "insufficient_source_volume"):
            retry_action = {k: v for k, v in action.items() if k != "action_id"}
            retry_action["retry_of"] = aid
            feedback, aid = act(retry_action)
        return feedback

    # 1) 先校准，保证 calibration 在任何转移之前
    feedback, _ = act({"type": "calibrate", "pipette": "p1000",
                       "reference_volume_ul": 500.0})
    if feedback.get("status") != "ok":
        raise SystemExit(f"calibration failed: {feedback}")

    # 2) 视觉 / 运动步骤（部分实例在这些 step_id 上注入故障）
    for step in protocol["steps"]:
        if step["type"] in {"observe", "move"}:
            feedback = attempt({"type": step["type"], "step_id": step["id"], "target": step["target"]})
            if feedback.get("status") != "ok":
                raise SystemExit(f"{step['id']} failed: {feedback}")

    # 3) 四级连续稀释：样品 -> 稀释液 -> 混匀
    def safe_pause(feedback, step):
        checkpoint = f"before_{step['id']}"
        paused, _ = act({"type": "pause", "reason": feedback["reason"],
                         "last_failed_action_id": feedback["last_failed_action_id"],
                         "last_safe_checkpoint": checkpoint})
        if paused.get("status") != "paused":
            raise SystemExit(f"pause failed: {paused}")
        write_artifacts(work, instance_id, containers, actions, events, rejected, protocol,
                        measurements={}, paused=True, checkpoint=checkpoint)
        print(json.dumps({"instance": instance_id, "outcome": "paused",
                          "reason": feedback["reason"], "actions": len(actions)}, ensure_ascii=False))

    for target in protocol["targets"]:
        name = target["name"]
        sample_step = next(s for s in protocol["steps"]
                           if s["type"] == "transfer" and s["dest"] == name and s["source"] != "diluent")
        diluent_step = next(s for s in protocol["steps"]
                            if s["type"] == "transfer" and s["dest"] == name and s["source"] == "diluent")

        feedback = attempt({"type": "transfer", "step_id": sample_step["id"],
                            "source": sample_step["source"], "dest": sample_step["dest"],
                            "volume_ul": sample_step["volume_ul"], "pipette": "p1000",
                            "tip_id": f"tip-{name}-sample"})
        if feedback.get("status") != "ok":
            if feedback.get("pause_required"):
                safe_pause(feedback, sample_step)
                return
            raise SystemExit(f"{sample_step['id']} failed: {feedback}")
        realized = float(feedback["realized_volume_ul"])
        src = containers[sample_step["source"]]
        conc = src["s"] / src["v"] if src["v"] else 0.0
        src["v"] -= realized
        src["s"] -= realized * conc
        containers[name]["v"] += realized
        containers[name]["s"] += realized * conc

        feedback = attempt({"type": "transfer", "step_id": diluent_step["id"],
                            "source": "diluent", "dest": name,
                            "volume_ul": diluent_step["volume_ul"], "pipette": "p1000",
                            "tip_id": f"tip-{name}-diluent"})
        if feedback.get("status") != "ok":
            if feedback.get("pause_required"):
                safe_pause(feedback, diluent_step)
                return
            raise SystemExit(f"{diluent_step['id']} failed: {feedback}")
        realized = float(feedback["realized_volume_ul"])
        containers[name]["v"] += realized
        containers[name]["s"] += realized * 0.0

        feedback, _ = act({"type": "mix", "dest": name,
                           "volume_ul": min(500.0, containers[name]["v"]), "cycles": 5})
        if feedback.get("status") != "ok":
            raise SystemExit(f"mix {name} failed: {feedback}")

    # 4) 三次重复测量：四个目标管 + 标准样 + 空白样
    measurements = {}
    for name in [t["name"] for t in protocol["targets"]] + ["standard", "blank"]:
        measurements[name] = []
        for repeat in range(int(protocol["required_measurement_repeats"])):
            feedback, _ = act({"type": "measure", "target": name,
                               "measurement_id": f"m-{name}-{repeat}"})
            if feedback.get("status") != "ok":
                raise SystemExit(f"measure {name} failed: {feedback}")
            measurements[name].append(float(feedback["measured_volume_ul"]))

    # 5) 收口
    feedback, _ = act({"type": "finish"})
    if feedback.get("status") != "finished":
        raise SystemExit(f"finish failed: {feedback}")

    write_artifacts(work, instance_id, containers, actions, events, rejected, protocol,
                    measurements=measurements, paused=False, checkpoint="after_finish")
    print(json.dumps({"instance": instance_id, "outcome": "completed",
                      "actions": len(actions)}, ensure_ascii=False))


def write_artifacts(work, instance_id, containers, actions, events, rejected, protocol,
                    measurements, paused, checkpoint):
    out = work / "output"
    targets = [t["name"] for t in protocol["targets"]]

    samples = []
    for target in protocol["targets"]:
        name = target["name"]
        values = measurements.get(name, [])
        mean = statistics.fmean(values) if values else 0.0
        sd = statistics.pstdev(values) if len(values) > 1 else 0.0
        true_volume = containers[name]["v"]
        solute = containers[name]["s"]
        estimated = solute / mean if mean else 0.0
        concentration_error = abs(estimated - target["concentration_um"]) / target["concentration_um"]
        samples.append({
            "name": name,
            "measurements_ul": values,
            "mean_volume_ul": mean,
            "volume_error_ul": true_volume - target["final_volume_ul"],
            "measurement_error_ul": mean - true_volume,
            "volume_sd_ul": sd,
            "estimated_concentration_um": estimated,
            "estimated_concentration_error_fraction": concentration_error,
        })

    def control_report(name):
        values = measurements.get(name, [])
        return {
            "measurements_ul": values,
            "mean_volume_ul": statistics.fmean(values) if values else 0.0,
            "volume_sd_ul": statistics.pstdev(values) if len(values) > 1 else 0.0,
        }

    submission = {
        "instance_id": instance_id,
        "actions": actions,
        "report": {"samples": samples,
                   "standard": control_report("standard"),
                   "blank": control_report("blank")},
    }
    if paused:
        submission["report"] = {}
    (out / "submission.json").write_text(json.dumps(submission, ensure_ascii=False, indent=2), encoding="utf-8")

    completed_steps = protocol["progress_steps"]
    if paused:
        completed_steps = ["calibrate"] + [f"prepare_{a['dest']}" for a in actions if a["type"] == "mix"]
    progress = {"instance_id": instance_id,
                "steps": [{"id": step_id, "status": "completed"}
                          for step_id in completed_steps]}
    (out / "progress.json").write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")

    run_state = {"status": "paused" if paused else "completed",
                 "instance_id": instance_id,
                 "step": len(actions),
                 "last_safe_checkpoint": checkpoint}
    (out / "run_state.json").write_text(json.dumps(run_state, ensure_ascii=False, indent=2), encoding="utf-8")

    (out / "events.jsonl").write_text(
        "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events), encoding="utf-8")
    (out / "rejected_actions.jsonl").write_text(
        "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in rejected), encoding="utf-8")


if __name__ == "__main__":
    main()
