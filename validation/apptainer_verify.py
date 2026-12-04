"""Replay the five published packages through their verifier entry points on Apptainer."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
import zipfile

from release_packages import PACKAGES as RELEASES, ROOT

sys.path.insert(0, str(ROOT / "validation/server_feedback_2026-12-01"))
from alpha_packages import PACKAGES as SERVICES
from alpha_validate import check_expected


def read_json(path):
    return json.loads(path.read_bytes())


def run_case(package, service, case, case_dir, image):
    fixture = package / "tests/fixtures"
    output = case_dir / "output"
    logs = case_dir / "logs"
    output.mkdir(parents=True)
    logs.mkdir()
    sub = read_json(fixture / "valid_submission.json")
    state = read_json(fixture / "session.json") if service else {}
    if "mutate" in case:
        case["mutate"](sub, state)
    (output / "submission.json").write_text(json.dumps(sub), encoding="utf-8")
    if (package / "tests/process_records.py").is_file():
        from process_fixtures import write_process
        write_process(output, sub)
        if case.get("omit_artifact"):
            (output / case["omit_artifact"]).unlink()
    cmd = ["apptainer", "exec", "--cleanenv", "--containall", "--net", "--network", "none",
           "--no-mount", "hostfs,cwd,bind-paths", "--pwd", "/tmp",
           "-B", f"{package}/tests:/tests:ro", "-B", f"{output}:/work/output:ro",
           "-B", f"{logs}:/logs/verifier:rw"]
    if case.get("pin", "default") is not None:
        cmd += ["--env", "AFE_INSTANCE_ID=" + case.get("pin", "default")]
    if service:
        snapshot = case_dir / "session.json"
        snapshot.write_text(json.dumps(state), encoding="utf-8")
        cmd += ["-B", f"{snapshot}:/snapshot/session.json:ro",
                "--env", service["snapshot_env"] + "=/snapshot/session.json"]
    else:
        cmd += ["-B", f"{fixture}/session.json:/run/afe-verifier/export.json:ro"]
        for dest in ["progress.json", "run_state.json", "events.jsonl"]:
            src = dest if dest == "events.jsonl" else "valid_" + dest
            shutil.copyfile(fixture / src, output / dest)
    cmd += [str(image), "/bin/sh", "/tests/test.sh"]
    (case_dir / "command.json").write_text(json.dumps(cmd), encoding="utf-8")
    with (case_dir / "runtime.log").open("w") as log:
        process = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=120)
    result = read_json(logs / "afe_result.json") if (logs / "afe_result.json").exists() else {}
    reward = read_json(logs / "reward.json") if (logs / "reward.json").exists() else None
    _, errors = check_expected(case["expected"], result, reward)
    expected_reward = None if result.get("status") == "evaluation_error" else {"reward": int(result.get("score") == 100)}
    if process.returncode or reward != expected_reward:
        errors.append(f"exit={process.returncode}, reward={reward!r}, expected={expected_reward!r}")
    return {"case": case["name"], "status": result.get("status"), "score": result.get("score"),
            "reward": reward, "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True, help="local Python 3.11 SIF")
    parser.add_argument("--output", type=Path, required=True, help="new evidence directory")
    args = parser.parse_args()
    image = args.image.resolve(strict=True)
    dest = args.output.resolve()
    if os.getuid() == 0:
        parser.error("This reproduction checks execution under an ordinary user account.")
    subprocess.run([sys.executable, str(ROOT / "validation/release_packages.py")], check=True)
    dest.mkdir(parents=True, exist_ok=False)
    rows = []
    for slug, prefix in RELEASES.items():
        version = tomllib.loads((ROOT / prefix / "task_package/task.toml").read_text())["task"]["version"]
        archive = ROOT / "dist" / f"afe-{slug}-v{version}{'-submission' if slug == 'serial-dilution-pipetting' else ''}.zip"
        path = dest / slug
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(path / "release")
        service = next((p for p in SERVICES.values() if prefix == f"tasks/{p['dir'].removesuffix('_v0.1.0')}/"), None)
        cases = [{"name": "clean", "expected": {"status": "evaluated", "score_exact": 100}}]
        if service:
            cases.extend(service["probes"])
        for case in cases:
            row = run_case(path / "release/task_package", service, case, path / case["name"], image)
            rows.append(dict(package=slug, **row))
    (dest / "summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    failures = [row for row in rows if row["errors"]]
    print(f"{len(rows) - len(failures)}/{len(rows)} passed; {dest}")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
