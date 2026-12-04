"""Exercise process death, resumption, single-writer exclusion, and archived rotation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    case = args.output.resolve()
    case.mkdir(parents=True, exist_ok=False)
    tests = args.package.resolve() / "tests"
    fixture = tests / "fixtures"
    address = case / "act.sock"
    ledger = case / "session.json"
    commands = json.loads((fixture / "valid_submission.json").read_bytes())["actions"]
    command = [sys.executable, str(tests / "service.py"), "--socket", str(address), "--state", str(ledger)]
    env = dict(os.environ, AFE_INSTANCE_ID="default", AFE_RUN_ID="first")
    def start(fresh=False):
        return subprocess.Popen(command + (["--seed", "20261125"] if fresh else []), env=env)
    def send(action):
        for _ in range(200):
            with socket.socket(socket.AF_UNIX) as client:
                try:
                    client.connect(str(address))
                except (FileNotFoundError, ConnectionRefusedError):
                    time.sleep(.02)
                    continue
                client.settimeout(10)
                client.sendall(json.dumps(action).encode() + b"\n")
                with client.makefile("rb") as stream:
                    return json.load(stream)
        raise TimeoutError("service not ready")
    service = start(True)
    try:
        for action in commands[:6]:
            send(action)
        prefix = case / "before_kill.json"
        shutil.copyfile(ledger, prefix)
        before = json.loads(prefix.read_bytes())["session"]
        assert before["actions"] == commands[:6]
        competitor = subprocess.run(command, env=env, capture_output=True, timeout=10)
        assert competitor.returncode and ledger.exists()
        service.kill()
        service.wait(timeout=10)
        service = start()
        for action in commands[6:]:
            send(action)
        after = json.loads(ledger.read_bytes())["session"]
        assert after["run_id"] == before["run_id"] == "first"
        assert not after.get("rotated_from")
        recovered = case / "recovered"
        recovered.mkdir()
        shutil.copyfile(ledger, recovered / "session.json")
        assert after["seed"] == before["seed"] and after["actions"] == commands
        assert after["response_sha256"][:6] == before["response_sha256"]
        out = case / "output"
        out.mkdir()
        for name in ("submission", "progress", "run_state"):
            shutil.copyfile(fixture / f"valid_{name}.json", out / f"{name}.json")
        shutil.copyfile(fixture / "events.jsonl", out / "events.jsonl")
        verify = dict(env, AFE_WORKDIR=str(case), AFE_LOG_DIR=str(recovered / "logs"), AFE_DILUTION_SNAPSHOT=str(recovered / "session.json"))
        subprocess.run([sys.executable, str(tests / "score.py")], env=verify, check=True)
        result_path = recovered / "logs/afe_result.json"
        recovered_score = json.loads(result_path.read_bytes())["score"]
        assert recovered_score == 100 and json.loads((recovered / "logs/reward.json").read_bytes()) == {"reward": 1}
        prior_sha = hashlib.sha256(ledger.read_bytes()).hexdigest()
        service.terminate()
        service.wait(timeout=10)
        env["AFE_RUN_ID"] = "second"
        service = start()
        send(commands[0])
        rotated = json.loads(ledger.read_bytes())["session"]
        assert len(rotated["actions"]) == 1 and rotated["rotated_from"] == prior_sha
        assert hashlib.sha256((case / f"session.prev.{prior_sha}.json").read_bytes()).hexdigest() == prior_sha
        mismatch_env = dict(verify, AFE_DILUTION_SNAPSHOT=str(ledger), AFE_LOG_DIR=str(case / "wrong_job/logs"))
        subprocess.run([sys.executable, str(tests / "score.py")], env=mismatch_env, check=True)
        wrong_job = json.loads((case / "wrong_job/logs/afe_result.json").read_bytes())
        assert wrong_job["status"] == "evaluation_error" and wrong_job["error"]["code"] == "snapshot_job_mismatch"
        assert not (case / "wrong_job/logs/reward.json").exists()
        summary = {"prefix_before_kill": len(before["actions"]), "after_resume": len(after["actions"]),
                   "recovered_score": recovered_score, "old_packet_sha256": prior_sha,
                   "prefix_snapshot": "before_kill.json", "recovered_snapshot": "recovered/session.json",
                   "recovered_result": "recovered/logs/afe_result.json", "recovered_reward": "recovered/logs/reward.json",
                   "wrong_job_result": "wrong_job/logs/afe_result.json",
                   "second_writer_exit": competitor.returncode, "wrong_job": wrong_job}
        (case / "summary.json").write_text(json.dumps(summary, indent=2))
    finally:
        service.terminate()
        service.wait(timeout=10)


if __name__ == "__main__":
    main()
