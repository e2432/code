"""Run trusted service fixtures through the public HTTP action interface (stdlib only)."""
import argparse
import copy
import importlib.util
import json
import os
import runpy
import subprocess
import sys
import tempfile
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CONFIG = runpy.run_path(str(ROOT / "validation/server_feedback_2026-12-01/alpha_packages.py"))


def service_episode(pkg, instance, plan, directory):
    package = ROOT / "tasks" / pkg["dir"].removesuffix("_v0.1.0") / "task_package"
    spec = importlib.util.spec_from_file_location("science_service", package / pkg["service_ctx"] / "server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    state_file = directory / "session.json"
    module.STATE = state_file
    frames = []
    with HTTPServer(("127.0.0.1", 0), module.Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for action in plan:
                payload = json.dumps({"instance_id": instance, "action": action}).encode()
                request = Request(f"http://127.0.0.1:{server.server_port}/action", data=payload)
                with urlopen(request, timeout=5) as response:
                    result = json.load(response)
                assert result["status"] == "ok", result
                if "pixels" in result:
                    frames.append(result)
        finally:
            server.shutdown()
            thread.join()
    submission = {"instance_id": instance, "actions": plan}
    if frames:
        detections = [{"frame_id": f["frame_id"], "pixel_index": i} for f in frames
                      for i, value in enumerate(f["pixels"]) if value >= 160]
        submission.update(frame_ids=[f["frame_id"] for f in frames],
                          frame_hashes={f["frame_id"]: f["image_sha256"] for f in frames},
                          detections=detections, result="nonconforming" if detections else "conforming")
    else:
        submission.update(result="reaction_passed", retained_yield_fraction=0.981 / 1.001)
    return json.loads(state_file.read_bytes()), submission


def verify(pkg, directory, snapshot, submission, status, score, code=None):
    package = ROOT / "tasks" / pkg["dir"].removesuffix("_v0.1.0") / "task_package"
    logs = directory / "logs"
    output = directory / "output"
    output.mkdir(exist_ok=True)
    (output / "submission.json").write_text(json.dumps(submission))
    state_file = directory / "session.json"
    state_file.write_text(json.dumps(snapshot))
    env = dict(os.environ, AFE_INSTANCE_ID=submission["instance_id"], AFE_WORKDIR=str(directory),
               AFE_LOG_DIR=str(logs), **{pkg["snapshot_env"]: str(state_file)})
    subprocess.run([sys.executable, str(package / "tests/score.py")], env=env, check=True)
    result = json.loads((logs / "afe_result.json").read_bytes())
    assert (result["status"], result["score"]) == (status, score), result
    if code:
        assert result["error"]["code"] == code and result["error"]["message"], result
    reward_path = logs / "reward.json"
    if score is None:
        assert not reward_path.exists()
    else:
        assert json.loads(reward_path.read_bytes()) == {"reward": int(score == 100)}
    return result


def save_fixture(pkg, snapshot, submission, result):
    fixtures = ROOT / "tasks" / pkg["dir"].removesuffix("_v0.1.0") / "task_package/tests/fixtures"
    for name, value in [("session", snapshot), ("valid_submission", submission), ("afe_result", result)]:
        (fixtures / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true", help="replace default fixtures with real service output")
    args = parser.parse_args()
    scope, reaction = CONFIG["MICROSCOPY"], CONFIG["FIXED"]
    act = CONFIG["act"]
    plan = [act(k, k) for k in ("observe", "navigate", "focus_probe")]
    for i in range(1, 26):
        plan.append(act("move_tile", f"move-{i}", tile_id=f"T{i}"))
        plan.append(act("acquire", f"acquire-{i}", control={1: "positive", 2: "negative"}.get(i)))
    plan.append(act("finish", "finish"))
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        clean, sub = service_episode(scope, "default", plan, directory)
        result = verify(scope, directory, clean, sub, "evaluated", 100)
        if args.refresh:
            save_fixture(scope, clean, sub, result)
        sample, detected = service_episode(scope, "sample_b", plan, directory)
        changes = [(a["tile_id"], i) for a, b in zip(clean["frame_records"], sample["frame_records"])
                   for i, (x, y) in enumerate(zip(a["pixels"], b["pixels"])) if x != y]
        assert changes == [(d["tile_id"], d["pixel_index"]) for d in sample["defects"]] and changes
        verify(scope, directory, sample, detected, "evaluated", 100)
        verify(scope, directory, sample, dict(detected, detections=[], result="conforming"), "evaluated", 0)
        bad = copy.deepcopy(sub)
        bad["frame_hashes"]["frame-1"] = "0" * 64
        verify(scope, directory, clean, bad, "evaluated", 50)
        verify(scope, directory, clean, dict(sub, frame_ids=["unknown"]), "invalid_submission", 0, "unknown_frame")
        clean["frame_records"][0]["image_sha256"] = "0" * 64
        verify(scope, directory, clean, sub, "evaluation_error", None, "frame_hash_mismatch")
        state, sub = service_episode(reaction, "default", reaction["main_actions"], directory)
        result = verify(reaction, directory, state, sub, "evaluated", 100)
        if args.refresh:
            save_fixture(reaction, state, sub, result)
        bad = copy.deepcopy(state)
        bad["product_masses"][0]["action_id"] = sub["actions"][-1]["action_id"]
        verify(reaction, directory, bad, sub, "evaluation_error", None, "measurement_provenance")
        bad = copy.deepcopy(state)
        bad["product_masses"][0]["gross_mass_g"] += 0.01
        verify(reaction, directory, bad, sub, "evaluated", 0)
        bad = copy.deepcopy(state)
        bad["actions"] = [a for a in bad["actions"] if a["action_id"] not in {"fr-turb-60", "fr-turb-120"}]
        verify(reaction, directory, bad, sub, "evaluation_error", None, "measurement_provenance")
    print("Service observations, clean/defect pair, evidence attribution and reward regressions passed.")


if __name__ == "__main__":
    main()
