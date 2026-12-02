#!/usr/bin/env python3
"""Harbor lint + nop trial + collect for the four alpha packages."""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPORT = Path(os.environ.get("AFE_REPORT_DIR", SCRIPT_DIR / "server_report"))
ROOT = Path(os.environ.get("AFE_CODE_ROOT", SCRIPT_DIR.parents[1]))
HARBOR = Path(os.environ.get("AFE_HARBOR", shutil.which("harbor") or "harbor"))
sys.path.insert(0, str(SCRIPT_DIR))
import alpha_validate as av  # noqa: E402
from alpha_packages import PACKAGES  # noqa: E402


def harbor_package(pkg):
    r = av.Runner(pkg)
    staging = r.out["harbor"] / "staging"
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(r.pkgroot, staging / "task_package")
    toml_path = staging / "task_package" / "task.toml"
    toml = toml_path.read_text(encoding="utf-8")
    if "[environment.env]" not in toml:
        toml += '\n[environment.env]\nAFE_INSTANCE_ID = "default"\n\n[verifier.env]\nAFE_INSTANCE_ID = "default"\n'
        toml_path.write_text(toml, encoding="utf-8")
    # Harbor's egress-control sidecar uses a container network mode; Docker rejects
    # compose `expose` together with that mode. `expose` publishes no host port, so
    # removing it in the staging copy does not weaken network isolation.
    compose_path = staging / "task_package" / "environment" / "docker-compose.yaml"
    compose_text = compose_path.read_text(encoding="utf-8")
    filtered = "\n".join(line for line in compose_text.splitlines() if not line.strip().startswith("expose:")) + "\n"
    if filtered != compose_text:
        compose_path.write_text(filtered, encoding="utf-8")
    lint = r.run([str(HARBOR), "lint", str(staging / "task_package")], log=r.out["harbor"] / "lint.txt", timeout=120)
    (r.out["harbor"] / "lint.exitcode").write_text(str(lint.returncode), encoding="utf-8")
    lint_json = r.run([str(HARBOR), "lint", str(staging / "task_package"), "--json"], timeout=120)
    (r.out["harbor"] / "lint.json").write_text(lint_json.stdout or "", encoding="utf-8")
    job_name = f"{pkg['name']}-nop-{av.RUNSTAMP}"
    jobs_dir = r.out["harbor"] / "jobs"
    jobs_dir.mkdir(exist_ok=True)
    job_config = r.out["harbor"] / "job_config.json"
    av.write_json(job_config, {
        "job_name": job_name,
        "jobs_dir": str(jobs_dir),
        "n_concurrent_trials": 1,
        "tasks": [{"path": str(staging / "task_package")}],
    })
    job = r.run([str(HARBOR), "job", "start", "-c", str(job_config), "-a", "nop", "-y"],
                log=r.out["harbor"] / "job.log", timeout=580)
    (r.out["harbor"] / "job.exitcode").write_text(str(job.returncode), encoding="utf-8")
    job_dir = jobs_dir / job_name
    job_summary = av.load_json(job_dir / "result.json") if (job_dir / "result.json").exists() else None
    if job_summary:
        shutil.copy(job_dir / "result.json", r.out["harbor"] / "job_result.json")
    trial_dirs = list(job_dir.glob("task_package__*")) if job_dir.exists() else []
    verifier_result = None
    collect = None
    if trial_dirs:
        trial = trial_dirs[0]
        for name in ("trial.log",):
            if (trial / name).exists():
                shutil.copy(trial / name, r.out["harbor"] / name)
        verifier_path = trial / "verifier" / "afe_result.json"
        if verifier_path.exists():
            verifier_result = av.load_json(verifier_path)
            shutil.copy(verifier_path, r.out["harbor"] / "verifier_afe_result.json")
        collect_proc = r.run([sys.executable,
                              str(ROOT / "references/official/AFE_task_package_template_v1.0.1/AFE_task_package_template/平台接入/afe_contract.py"),
                              "collect", str(trial / "verifier"), "--supports-over-target", "false",
                              "--output", str(r.out["harbor"] / "collected_result.json")], timeout=120)
        (r.out["harbor"] / "collect.exitcode").write_text(str(collect_proc.returncode), encoding="utf-8")
        collect = {"exit_code": collect_proc.returncode, "stdout": collect_proc.stdout, "stderr": collect_proc.stderr}
    summary = {
        "package": pkg["name"],
        "harbor_version": "0.25.0",
        "staging_env_injection": "AFE_INSTANCE_ID=default added to [environment.env] and [verifier.env] in the staging copy only",
        "staging_compose_deviation": "informational `expose: [\"8000\"]` entries removed in the staging compose because Docker rejects `expose` with Harbor's egress-control container network mode; no host port was published before or after and network_mode stays no-network",
        "task_toml_network_mode": "no-network (unchanged)",
        "lint_exit_code": lint.returncode,
        "lint_findings": av.load_json(r.out["harbor"] / "lint.json") if (r.out["harbor"] / "lint.json").exists() else None,
        "job_name": job_name,
        "job_exit_code": job.returncode,
        "job_result_stats": (job_summary or {}).get("stats"),
        "verifier_result": verifier_result,
        "collect": collect,
        "note": "nop agent performs no actions. The alpha verifier collects a service snapshot that is never created without actions, so evaluation_error or a collect failure is the expected plumbing result, not a scientific score.",
    }
    av.write_json(r.out["harbor"] / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", action="append", default=None)
    args = parser.parse_args()
    results = {}
    for name, pkg in PACKAGES.items():
        if args.only and name not in args.only:
            continue
        print(json.dumps({"running_harbor": name}, ensure_ascii=False))
        try:
            results[name] = harbor_package(pkg)
            print(json.dumps({"package": name, "harbor": "completed", "job_exit": results[name]["job_exit_code"], "verifier": (results[name].get("verifier_result") or {}).get("status")}, ensure_ascii=False))
        except Exception as exc:
            import traceback
            traceback.print_exc()
            results[name] = {"package": name, "status": "error", "error": str(exc)}
    av.write_json(REPORT / "harbor" / "alpha_summary.json", results)


if __name__ == "__main__":
    main()
