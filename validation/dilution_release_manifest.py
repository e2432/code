"""Verify an extracted dilution ZIP, run its unmodified fixture and index server evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import zipfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("sif", type=Path)
    args = parser.parse_args()
    root = args.evidence.resolve()
    release = root / "release"
    with zipfile.ZipFile(args.archive) as bundle:
        info_path = "补充材料/BUILD_INFO.json"
        if info_path not in bundle.namelist():
            info_path = "supplementary/BUILD_INFO.json"
        info = json.loads(bundle.read(info_path))
        commit = info["commit"]
        prefix = "tasks/serial_dilution/" if git("ls-tree", commit, "--", "tasks/serial_dilution") else ""
        files = {}
        for name in bundle.namelist():
            if name.startswith("task_package/"):
                data = bundle.read(name)
                if data != git("show", f"{commit}:{prefix}{name}") or data != (release / name).read_bytes():
                    raise ValueError(f"package drift: {name}")
                files[name] = digest(data)
    pkg = release / "task_package"
    protocol = json.loads((pkg / "environment/input/protocol.json").read_bytes())
    assert all(set(row) == {"id"} for row in protocol["instances"])
    assert not {"seed", "failure_schedule"} & protocol["simulation"].keys()
    fixture = pkg / "tests/fixtures"
    case = root / "package-fixture"
    out = case / "output"
    out.mkdir(parents=True, exist_ok=True)
    for name in ("submission", "progress", "run_state"):
        shutil.copyfile(fixture / f"valid_{name}.json", out / f"{name}.json")
    for name in ("events.jsonl", "rejected_actions.jsonl"):
        shutil.copyfile(fixture / name, out / name)
    env = dict(os.environ, AFE_WORKDIR=str(case), AFE_LOG_DIR=str(case / "logs"),
               AFE_DILUTION_SNAPSHOT=str(fixture / "session.json"), AFE_INSTANCE_ID="default")
    subprocess.run([sys.executable, str(pkg / "tests/score.py")], env=env, check=True)
    matches = {name: json.loads((fixture / name).read_bytes()) == json.loads((case / "logs" / name).read_bytes())
               for name in ("afe_result.json", "reward.json")}
    assert all(matches.values())
    result = json.loads((case / "logs/afe_result.json").read_bytes())
    assert result["score"] == 100 and result["raw"]["base_score"] == 88.8213
    scripts = ["validation/" + name + ".py" for name in ("dilution_session_controls", "dilution_docking_controls",
               "dilution_restart", "dilution_isolated", "dilution_tolerance", "dilution_release_manifest",
               "release_packages", "local_test/agent")]
    results = ["controls/summary.json", "geometry/summary.json", "restart/summary.json", "isolation/summary.json",
               "development.json", "holdout.json", "lint.json", "package-fixture/logs/afe_result.json",
               "package-fixture/logs/reward.json"]
    results.extend(["restart/before_kill.json", "restart/recovered/session.json",
                    "restart/recovered/logs/afe_result.json", "restart/recovered/logs/reward.json",
                    "restart/session.json", "restart/wrong_job/logs/afe_result.json"])
    for case_name in ("old_volume_note", "ledger_volume_note"):
        for filename in ("output/submission.json", "session.json", "logs/afe_result.json", "logs/reward.json"):
            results.append(f"controls/{case_name}/{filename}")
    tracked_diff = git("diff", "HEAD", "--name-only").decode().strip()
    assert not tracked_diff and git("rev-parse", "HEAD").decode().strip() == commit
    for name in scripts:
        assert Path(name).read_bytes() == git("show", f"{commit}:{name}")
    manifest = dict(host=socket.gethostname(), source_commit=commit, tracked_diff=tracked_diff, version=info["version"],
                    archive=args.archive.name, release_sha256=digest(args.archive.read_bytes()),
                    sif_sha256=digest(args.sif.read_bytes()), files=files, scripts={s:digest(Path(s).read_bytes()) for s in scripts},
                    fixture_result_equal=matches["afe_result.json"], fixture_reward_equal=matches["reward.json"],
                    agent_protocol_checked=True, results={r:digest((root / r).read_bytes()) for r in results})
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
