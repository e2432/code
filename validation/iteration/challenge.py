"""Out-of-training service replays with frozen report policies and original verifiers."""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from http.server import HTTPServer
from pathlib import Path
import random
import shutil
from threading import Thread
from urllib.request import Request, urlopen

from replay import FIELDS, ROOT, evaluate, package, read, save
from afe_sim.common.constants import service_server


def specimen(task, index, rng, protocol):
    if task == "multiwell":
        return {"expected_outcome": "completed", "unknowns": {s: rng.randint(20, 210) for s in protocol["unknowns"]}}
    if task == "microscopy":
        marks = [{"tile_id": tile, "pixel_index": rng.randrange(64)}
                 for tile in rng.sample([f"T{i}" for i in range(3, 26)], index % 4)]
        return {"expected_outcome": "nonconforming" if marks else "conforming", "defects": marks}
    if task == "xrd":
        library = protocol["reference_peak_table"]
        phase = sorted(library)[index % len(library)]
        return {"expected_outcome": "phase_identified", "phase": phase, "peaks": library[phase]}
    mass = [0.846, 0.956, 1.036, 0.991][index]
    return {"expected_outcome": "reaction_passed" if 0.92 <= mass / 1.001 <= 1.02 else "postprocess_failed",
            "retained_mass_g": mass}


def make_case(study, task, index):
    train = study / task / "train"
    case = study / task / f"new-{index}"
    case.mkdir()
    shutil.copytree(train / "original", case / "original")
    public = read(train / "input.json")
    sub = read(case / "original/submission.json")
    rng = random.Random(f"afe-policy-revision/20261203/{task}/{index}")
    pin = f"trial-{rng.getrandbits(48):012x}"
    config = specimen(task, index, rng, public["protocol"])
    spec = importlib.util.spec_from_file_location("instrument", service_server(task))
    instrument = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(instrument)
    instrument.PRIVATE[pin] = config
    setattr(instrument, "STATE_PATH" if task == "multiwell" else "STATE", case / "private.json")
    source = ROOT.parent / "evidence/paired-release" / task / "sample_b/actions.jsonl"
    keys = {r["type"]: set(r) - {"type"} for r in public["history"]}
    history = []
    sub["instance_id"] = pin
    server = HTTPServer(("127.0.0.1", 0), instrument.Handler)
    server.state = None
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for line in source.read_bytes().splitlines():
            action = json.loads(line)["logical_action"]
            query = json.dumps({"instance_id": pin, "action": action}).encode()
            req = Request(f"http://127.0.0.1:{server.server_port}/action", data=query,
                          headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=10) as response:
                obs = json.load(response)
            if obs.get("status") not in ("ok", "finished", "accepted", "completed"):
                raise ValueError((action["type"], obs))
            kind = action["type"]
            if kind in keys:
                history.append({"type": kind, **{k: obs[k] for k in sorted(keys[kind])}})
            if kind == "acquire":
                sub["frame_hashes"][obs["frame_id"]] = obs["image_sha256"]
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    public["history"] = history
    save(case / "input.json", public)
    save(case / "original/submission.json", sub)
    save(case / "pin.json", pin)
    return case


def pause_case(study, index):
    train = study / "dilution/train"
    case = study / "dilution" / f"new-{index}"
    case.mkdir()
    out = case / "original"
    shutil.copytree(train / "original", out)
    sub = read(out / "submission.json")
    # The pause fixture only requires calibration and the failed first stock draw.
    # Retain different subsets of the optional pre-transfer observation/move operations.
    operations = [a for a in sub["actions"][:-1]
                  if a["type"] not in ("observe", "move") or index % 2 == 1]
    rng = random.Random(f"afe-public-stop/{index}")
    history = []
    events = []
    with tempfile.TemporaryDirectory() as tmp:
        state, action_file = Path(tmp) / "state.json", Path(tmp) / "action.json"
        for action in operations:
            action["action_id"] = f"op-{rng.getrandbits(40):010x}"
            save(action_file, action)
            response = json.loads(subprocess.check_output([sys.executable, str(package("dilution") / "environment/tools/feedback.py"),
                "--protocol", str(package("dilution") / "environment/input/protocol.json"), "--action", str(action_file),
                "--state", str(state)], env={**os.environ, "AFE_INSTANCE_ID": "low_stock"}))
            events.append({"action_id": action["action_id"], "status": response["status"]})
            history.append({"action": action, "response": response})
    pause = sub["actions"][-1]
    pause["action_id"] = f"stop-{rng.getrandbits(40):010x}"
    progress = read(out / "progress.json")
    event = {"action_id": pause["action_id"], "status": "paused"}
    if index >= 2:
        pause["reason"] = history[-1]["response"]["reason"]
        event.update(reason=pause["reason"], last_safe_checkpoint=pause["last_safe_checkpoint"])
    if index == 3:
        event["last_failed_action_id"] = pause["last_failed_action_id"] = operations[-1]["action_id"]
    sub["actions"] = operations + [pause]
    save(out / "submission.json", sub)
    (out / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events + [event]))
    state = read(out / "run_state.json")
    state["step"] = len(sub["actions"])
    save(out / "run_state.json", state)
    packet = read(train / "input.json")
    packet.update(history=history, draft={"pause": pause, "progress_steps": progress["steps"], "pause_event": event})
    save(case / "input.json", packet)
    save(case / "pin.json", "low_stock")
    return case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("--task", choices=("dilution", *FIELDS))
    args = parser.parse_args()
    image = ROOT.parent / "images/python-ecr.sif"
    rows = []
    for task in ("dilution", *FIELDS):
        if args.task and args.task != task:
            continue
        policies = sorted((args.study / task).glob("policy-*.py"))
        for index in range(4):
            case = pause_case(args.study, index) if task == "dilution" else make_case(args.study, task, index)
            row = {"task": task, "index": index}
            for key, policy in (("initial", policies[0]), ("frozen", policies[-1])):
                dest = case / key
                evaluate(case, task, policy, dest, image)
                row[key] = read(dest / "feedback.json")
            print(task, index, row["initial"].get("score"), row["frozen"].get("score"), flush=True)
            rows.append(row)
            save(args.study / "new-specimens.json", rows)


if __name__ == "__main__":
    main()
