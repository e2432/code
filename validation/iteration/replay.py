"""Trusted sn02 side of the report-policy experiment. Model code runs in an isolated SIF."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tasks.serial_dilution.task_package.tests.service import Session
from afe_sim.common.constants import TASK_INFO, task_package

TASKS = ("dilution", "multiwell", "microscopy", "xrd", "fixed_reaction")
FIELDS = {"multiwell": ("report", "result"), "microscopy": ("result", "detections"),
          "xrd": ("phase", "reported_peaks"), "fixed_reaction": ("result", "retained_yield_fraction")}


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def package(task):
    return ROOT / "tasks/serial_dilution/task_package" if task == "dilution" else task_package(task)


def prepare(study, evidence, task, check):
    case = study / task / ("check" if check else "train")
    case.mkdir(parents=True)
    protocol = read(package(task) / "environment/input/protocol.json")
    if task == "dilution":
        # Replay the real, pre-existing failed reference. A relabelled replay tests ID dependence.
        src = evidence / "v054-reference-aGh7Ui/low_stock/output"
        shutil.copytree(src, case / "original", ignore=shutil.ignore_patterns("feedback_state.json", "next_action.json"))
        original = case / "original"
        sub = read(original / "submission.json")
        events = [json.loads(line) for line in (original / "events.jsonl").read_bytes().splitlines()]
        if check:
            ids = {a["action_id"]: "rep-" + str(i * 19 + 11) for i, a in enumerate(sub["actions"])}
            for row in sub["actions"] + events:
                row["action_id"] = ids[row["action_id"]]
            save(original / "submission.json", sub)
            (original / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
        history = []
        with tempfile.TemporaryDirectory() as tmp:
            session = Session(Path(tmp) / "session.json", "low_stock", 20261127)
            for action in sub["actions"][:-1]:
                history.append({"action": action, "response": session.request(action)})
        draft = {"pause": sub["actions"][-1], "progress_steps": read(original / "progress.json")["steps"],
                 "pause_event": events[-1]}
        public = {"history": history, "draft": draft, "progress_steps": protocol["progress_steps"]}
        pin = "low_stock"
    else:
        pin = "default" if check else "sample_b"
        base = evidence / "paired-release" / task
        episode = base / pin
        shutil.copytree(episode / "afe_work/output", case / "original")
        sub = read(case / "original/submission.json")
        # An earlier accepted default report supplies only the warm-start decision fields.
        prior = read(base / "default/submission.json")
        draft = {key: prior[key] for key in FIELDS[task]}
        sub.update(draft)
        save(case / "original/submission.json", sub)
        service = TASK_INFO[task]["service"]
        shutil.copyfile(episode / "private_services" / service / "session.json", case / "private.json")
        allowed = {"multiwell": {"plate_read": ["readings"]}, "microscopy": {"acquire": ["frame_id", "pixels"]},
                   "xrd": {"scan": ["intensities"]}, "fixed_reaction": {
                       "weigh_product": ["gross_mass_g"], "tare_filter": ["mass_g"],
                       "measure_residual_ca": ["position", "value"],
                       "measure_turbidity": ["time_s", "value"], "measure_blank": ["blank_id", "value"]}}[task]
        history = []
        for line in (episode / "service_requests.jsonl").read_bytes().splitlines():
            row = json.loads(line)
            kind = row["type"]
            if kind in allowed and row["status"] == "ok":
                history.append({"type": kind, **{k: row["service"][k] for k in allowed[kind] if k in row["service"]}})
        public = {"protocol": protocol, "history": history, "draft": draft}
    save(case / "input.json", public)
    save(case / "pin.json", pin)


def evaluate(case, task, policy, dest, image):
    dest.mkdir(parents=True)
    prog = dest / "policy.py"
    shutil.copyfile(policy, prog)
    # Only stdin, the SIF and this one read-only source file are visible to the policy.
    cmd = ["apptainer", "exec", "--containall", "--cleanenv", "--net", "--network", "none",
           "--no-mount", "hostfs,cwd,bind-paths", "--pwd", "/tmp", "-B", f"{prog.resolve()}:/policy.py:ro",
           str(image.resolve()), "python3", "-I", "-c",
           "import json,runpy,sys; print(json.dumps(runpy.run_path('/policy.py')['decide'](json.load(sys.stdin)),allow_nan=False))"]
    with (case / "input.json").open("rb") as data:
        proc = subprocess.run(cmd, stdin=data, capture_output=True, timeout=60)
    if proc.returncode:
        error = proc.stderr.decode(errors="replace")[-1800:]
        save(dest / "feedback.json", {"execution_error": error})
        return
    patch = json.loads(proc.stdout)
    save(dest / "decision.json", patch)
    out = dest / "output"
    shutil.copytree(case / "original", out)
    sub = read(out / "submission.json")
    if task == "dilution":
        sub["actions"][-1] = patch["pause"]
        progress = read(out / "progress.json")
        progress["steps"] = patch["progress_steps"]
        save(out / "progress.json", progress)
        events = (out / "events.jsonl").read_text().splitlines()
        events[-1] = json.dumps(patch["pause_event"])
        (out / "events.jsonl").write_text("\n".join(events) + "\n")
    else:
        for field in FIELDS[task]:
            sub[field] = patch[field]
    save(out / "submission.json", sub)
    env = dict(os.environ, AFE_WORKDIR=str(dest.resolve()), AFE_LOG_DIR=str((dest / "logs").resolve()),
               AFE_INSTANCE_ID=read(case / "pin.json"))
    if task == "dilution":
        # Execute the frozen prefix and this policy's chosen pause in a fresh evaluator session.
        session = Session(dest / "private.json", env["AFE_INSTANCE_ID"], 20261127)
        for action in sub["actions"]:
            session.request(action)
        env["AFE_DILUTION_SNAPSHOT"] = str(session.path.resolve())
    else:
        env[TASK_INFO[task]["snapshot_env"]] = str((case / "private.json").resolve())
    subprocess.run([sys.executable, str(package(task) / "tests/score.py")], check=True, env=env, stdout=subprocess.DEVNULL)
    result = read(dest / "logs/afe_result.json")
    if result["status"] == "evaluation_error":
        raise RuntimeError(result)
    save(dest / "feedback.json", {"score": result["score"], "status": result["status"],
                                 "issues": result.get("raw", {}).get("penalties", [result.get("error", {}).get("code")])})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "evaluate"])
    parser.add_argument("study", type=Path)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--round", type=int, default=0)
    args = parser.parse_args()
    evidence = ROOT.parent / "evidence"
    case = args.study / args.task / ("check" if args.check else "train")
    if args.mode == "prepare":
        prepare(args.study, evidence, args.task, args.check)
    else:
        dest = case / f"round-{args.round}"
        try:
            evaluate(case, args.task, args.study / args.task / f"policy-{args.round}.py", dest,
                     ROOT.parent / "images/python-ecr.sif")
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            save(dest / "feedback.json", {"execution_error": str(exc)})
        print((dest / "feedback.json").read_text())


if __name__ == "__main__":
    main()
