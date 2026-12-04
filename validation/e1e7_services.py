"""Run scientific-service controls using real HTTP handlers and the release scorers.

Usage: python validation/e1e7_services.py NEW_DIRECTORY
Sample settings are teacher-side interventions. All public predictions use the
frozen bridge report function, with no private snapshot argument.
"""
import argparse
import copy
import importlib
import importlib.util
import json
import os
import random
import subprocess
import sys
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from afe_sim.common.constants import TASK_INFO, public_protocol, service_server, verifier
from afe_sim.common.episode import canonical_hash, write_json
from afe_sim.common.reference import actions_from_snapshot

TASKS = ("multiwell", "microscopy", "xrd", "fixed_reaction")


def run(task, path, plan, config, protocol):
    path.mkdir()
    spec = importlib.util.spec_from_file_location("instrument", service_server(task))
    service = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(service)
    pin = "default"
    if config:
        service.PRIVATE[pin] = config
    snapshot = path / "snapshot.json"
    setattr(service, "STATE_PATH" if task == "multiwell" else "STATE", snapshot)
    ledger = []
    with HTTPServer(("127.0.0.1", 0), service.Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        try:
            for action in plan:
                data = json.dumps({"instance_id": pin, "action": action}).encode()
                req = Request(f"http://127.0.0.1:{server.server_port}/action", data=data,
                              headers={"Content-Type": "application/json"})
                with urlopen(req, timeout=10) as resp:
                    ledger.append({**action, "service": json.load(resp)})
        finally:
            server.shutdown()
            thread.join()
    write_json(path / "actions.json", ledger)
    state = json.loads(snapshot.read_bytes())
    context = SimpleNamespace(instance=pin, protocol=protocol, ledger=ledger)
    bridge = importlib.import_module(f"afe_sim.tasks.{task}.bridge").Bridge
    sub = bridge.build_submission(context, {})
    sub["actions"] = actions_from_snapshot(state)
    write_json(path / "output/submission.json", sub)
    if (verifier(task).parent / "process_records.py").is_file():
        from process_fixtures import write_process
        write_process(path / "output", sub)
    env = dict(os.environ, AFE_INSTANCE_ID=pin, AFE_WORKDIR=str(path), AFE_LOG_DIR=str(path),
               **{TASK_INFO[task]["snapshot_env"]: str(snapshot)})
    subprocess.run([sys.executable, str(verifier(task))], env=env, check=True)
    result = json.loads((path / "afe_result.json").read_bytes())
    signals = []
    for row in ledger:
        obs = row["service"]
        for key in ("readings", "pixels", "intensities", "value", "gross_mass_g"):
            if key in obs:
                signals.append(obs[key])
    return {"score": result.get("score"), "status": result["status"], "signals": canonical_hash(signals),
            "rejected": [r["service"].get("reason") for r in ledger if r["service"].get("status") == "failed"],
            "result": sub.get("phase", sub.get("result")), "penalties": result.get("raw", {}).get("penalties")}


def challenge(task, i, p):
    rng = random.Random(f"e1e7/holdout/v1/{task}/{i}")
    if task == "multiwell":
        values = [91.9, 92, 100, 108, 108.1]
        rng.shuffle(values)
        return {"expected_outcome": "completed", "unknowns": dict(zip(p["unknowns"], values))}
    if task == "microscopy":
        marks = [{"tile_id": tile, "pixel_index": rng.randrange(64)}
                 for tile in rng.sample([f"T{k}" for k in range(3, 26)], i % 4)]
        return {"expected_outcome": "nonconforming" if marks else "conforming", "defects": marks}
    if task == "xrd":
        lib = p["reference_peak_table"]
        phase = sorted(lib)[i % len(lib)]
        delta = [-.06, -.02, .02, .06][i // 4]
        return {"phase": phase, "expected_outcome": "phase_identified", "peaks": [v + delta for v in lib[phase]]}
    ratio = [.919, .921, 1.019, 1.021][i % 4] + rng.uniform(-.0004, .0004)
    return {"retained_mass_g": ratio * 1.001,
            "expected_outcome": "reaction_passed" if .92 <= ratio <= 1.02 else "postprocess_failed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    out = parser.parse_args().directory.resolve()
    out.mkdir(parents=True, exist_ok=False)
    os.environ["MUJOCO_GL"] = "disable"
    summary = {}
    config = importlib.import_module("server_feedback_2026-12-01.alpha_packages")
    for task, cases in zip(TASKS, (config.MULTIWELL, config.MICROSCOPY, config.XRD, config.FIXED)):
        dest = out / task
        dest.mkdir()
        p = json.loads(public_protocol(task).read_bytes())
        bridge = importlib.import_module(f"afe_sim.tasks.{task}.bridge").Bridge
        plan = bridge.reference_plan(SimpleNamespace(protocol=p))
        repeats = [run(task, dest / f"rep-{i}", plan, None, p) for i in range(3)]
        altered = copy.deepcopy(plan)
        if task == "multiwell":
            altered = [a for a in altered if a["type"] != "mix_plate"]
        elif task == "microscopy":
            altered = [a for a in altered if a["type"] != "focus_probe"]
        elif task == "xrd":
            altered = [a for a in altered if a["type"] != "level"]
        else:
            next(a for a in altered if a["type"] == "stir")["seconds"] = 0
        changed = run(task, dest / "process-control", altered, None, p)
        holdout = []
        for i in range(16):
            params = challenge(task, i, p)
            result = run(task, dest / f"holdout-{i:02}", plan, params, p)
            holdout.append({"parameters": params, **result})
        limits = run(task, dest / "budget", cases["probe_actions"], None, p)
        expected = [s.get("reason") for s in cases["probe_expectations"] if s["status"] == "failed"]
        summary[task] = {
            "repeats": repeats, "distinct_observation_hashes": len({r["signals"] for r in repeats}),
            "altered_process": changed, "same_observations_after_intervention": changed["signals"] == repeats[0]["signals"],
            "holdout": holdout, "holdout_full_scores": sum(r["score"] == 100 for r in holdout),
            "budget_observed": limits["rejected"], "budget_expected": expected,
            "budget_probe_matches": limits["rejected"] == expected}
        write_json(out / "summary.json", summary)


if __name__ == "__main__":
    main()
