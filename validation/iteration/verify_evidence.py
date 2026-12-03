"""From the extracted reviewer package, rerun the original verifier on every archived submission."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


def read(path):
    return json.loads(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, help="also replay each generated policy in a networkless Apptainer Python image")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    score = root.parents[1] / "task_package/tests/score.py"
    index = read(root / "index.json")
    if hashlib.sha256(score.read_bytes()).hexdigest() != index["score_sha256"]:
        raise ValueError("Packaged verifier differs from evidence manifest")
    for row in index["runs"]:
        attempt = root / row["path"]
        case = attempt.parent
        decision = read(attempt / "decision.json")
        submission = read(attempt / "output/submission.json")
        if index["task"] == "dilution":
            assert submission["actions"][-1] == decision["pause"], row["path"]
            assert read(attempt / "output/progress.json")["steps"] == decision["progress_steps"], row["path"]
            assert json.loads((attempt / "output/events.jsonl").read_bytes().splitlines()[-1]) == decision["pause_event"], row["path"]
        else:
            assert all(submission[field] == value for field, value in decision.items()), row["path"]
        if args.image:
            cmd = ["apptainer", "exec", "--containall", "--cleanenv", "--net", "--network", "none",
                   "--no-mount", "hostfs,cwd,bind-paths", "--pwd", "/tmp",
                   "-B", f"{attempt / 'policy.py'}:/policy.py:ro", str(args.image.resolve()), "python3", "-I",
                   "-c", "import json,runpy,sys;print(json.dumps(runpy.run_path('/policy.py')['decide'](json.load(sys.stdin))))"]
            replayed = json.loads(subprocess.check_output(cmd, input=(case / "input.json").read_bytes(), timeout=60))
            assert replayed == decision, row["path"]
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "AFE_INSTANCE_ID": read(case / "pin.json"), "AFE_WORKDIR": str(attempt),
                   "AFE_LOG_DIR": tmp}
            if index["snapshot_env"]:
                env[index["snapshot_env"]] = str(case / "private.json")
            subprocess.run(["python3", str(score)], check=True, env=env)
            for name in ("afe_result.json", "reward.json"):
                assert read(Path(tmp) / name) == read(attempt / "logs" / name), row["path"]
            print(row["path"], read(Path(tmp) / "afe_result.json")["score"])


if __name__ == "__main__":
    main()
