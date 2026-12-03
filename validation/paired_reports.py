"""Compare a fixed default conclusion to a conclusion computed from public readings."""
import argparse
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from afe_sim.common.constants import TASK_INFO, task_package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    dest = args.output.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    fields = {"multiwell": ("report", "result"), "xrd": ("phase", "reported_peaks"),
              "microscopy": ("result", "detections"), "fixed_reaction": ("result", "retained_yield_fraction")}
    rows = []
    for task, keys in fields.items():
        info = TASK_INFO[task]
        package = task_package(task)
        fixed = json.loads((package / "tests/fixtures/valid_submission.json").read_bytes())
        for instance in ("default", "sample_b"):
            episode = dest / task / instance
            bridge_type = importlib.import_module(f"afe_sim.tasks.{task}.bridge").Bridge
            bridge = bridge_type(episode, seed=0, instance=instance, service_mode="http", render=False)
            try:
                bridge.run(bridge.reference_plan())
                observed = bridge.finalize()["verifier"]
            finally:
                bridge.close()
            output = episode / "fixed-report/output"
            output.mkdir(parents=True)
            report = json.loads((episode / "submission.json").read_bytes())
            report.update({key: fixed[key] for key in keys})
            (output / "submission.json").write_text(json.dumps(report))
            logs = episode / "fixed-report/logs"
            snapshot = episode / "private_services" / info["service"] / "session.json"
            env = dict(os.environ, AFE_INSTANCE_ID=instance, AFE_LOG_DIR=str(logs),
                       AFE_WORKDIR=str(output.parent), **{info["snapshot_env"]: str(snapshot)})
            subprocess.run([sys.executable, str(package / "tests/score.py")], env=env, check=True)
            fixed_result = json.loads((logs / "afe_result.json").read_bytes())
            ok = (observed["status"] == fixed_result["status"] == "evaluated" and
                  observed["score"] == 100 and fixed_result["score"] == (100 if instance == "default" else 0))
            rows.append(dict(task=task, instance=instance, fixed=fixed_result["score"],
                             observed=observed["score"], passed=ok))
    (dest / "summary.json").write_text(json.dumps(rows, indent=2))
    for row in rows:
        print(row)
    return int(not all(row["passed"] for row in rows))


if __name__ == "__main__":
    sys.exit(main())
