"""Run public HTTP workflow controls and independent offline ZIP replays, one task per call."""
import argparse
import hashlib
import importlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path
from types import SimpleNamespace

import apptainer_verify
import e1e7_services as services

ROOT = Path(__file__).resolve().parents[1]
TASKS = {"multiwell": ("multiwell-bio", "multiwell_bio"), "microscopy": ("microscopy-defect-scan", "microscopy_defect_scan"),
         "xrd": ("xrd-powder", "xrd_powder"), "fixed_reaction": ("fixed-reaction", "fixed_reaction")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    task = args.task
    slug, folder = TASKS[task]
    pkg = ROOT / "tasks" / folder / "task_package"
    version = tomllib.loads((pkg / "task.toml").read_text())["task"]["version"]
    archive = ROOT / "dist" / f"afe-{slug}-v{version}.zip"
    out = Path(tempfile.mkdtemp(prefix=slug+"-", dir=ROOT.parent/"evidence"))
    print(out, flush=True)
    report = {"task": slug, "version": version, "evidence_directory": str(out),
              "commit": subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()}
    if args.offline:
        subprocess.run([sys.executable, str(ROOT/"validation/release_packages.py"), "--package", slug],check=True)
        with zipfile.ZipFile(archive) as z:
            z.extractall(out / "release")
        config = apptainer_verify.SERVICES[folder]
        cases = [{"name":"clean", "expected":{"status":"evaluated","score_exact":100}}, *config["probes"]]
        if (pkg/"tests/process_records.py").exists():
            for name in ("progress.json","run_state.json","events.jsonl"):
                cases.append({"name":"missing-"+name,"omit_artifact":name,
                              "expected":{"status":"invalid_submission","score_exact":0,"error_code":"process_records"}})
        rows = [apptainer_verify.run_case(out/"release/task_package",config,case,out/case["name"],
                                         ROOT.parent/"images/python-ecr.sif") for case in cases]
        report.update(sha256=hashlib.sha256(archive.read_bytes()).hexdigest(), cases=rows)
        failures = [r for r in rows if r["errors"]]
    else:
        protocol = json.loads((pkg/"environment/input/protocol.json").read_bytes())
        bridge = importlib.import_module("afe_sim.tasks."+task+".bridge").Bridge
        plan = bridge.reference_plan(SimpleNamespace(protocol=protocol))
        controls = importlib.import_module("workflow_controls."+task)
        scenarios = [("reference", plan, None, 100)]
        for i in range(16):
            scenarios.append((f"challenge-{i}",plan,services.challenge(task,i,protocol),100))
        scenarios.extend(controls.cases(plan, protocol))
        rows = []
        for name, actions, config, expected in scenarios:
            actual = services.run(task,out/name,actions,config,protocol)
            rows.append({"case":name,"expected_score":expected, **actual})
        failures = [r for r in rows if r["score"] != r["expected_score"] or r["status"]!="evaluated"]
        report.update(cases=rows)
        if args.refresh and not failures:
            for src,dest in [("snapshot.json","session.json"),("output/submission.json","valid_submission.json"),("afe_result.json","afe_result.json")]:
                (pkg/"tests/fixtures"/dest).write_bytes((out/"reference"/src).read_bytes())
    (out/"summary.json").write_text(json.dumps(report,indent=2))
    print(f"{len(rows)-len(failures)}/{len(rows)}",failures,flush=True)
    if failures: return 1
    target=ROOT/"validation/qualified-services"/slug
    target.mkdir(parents=True,exist_ok=True)
    (target/("offline.json" if args.offline else "http.json")).write_bytes((out/"summary.json").read_bytes())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
