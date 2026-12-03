"""Run five policy-revision trials using the configured Codex CLI and the sn02 replay worker."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
TASKS = {"dilution": None, "multiwell": "multiwell_bio", "microscopy": "microscopy_defect_scan",
         "xrd": "xrd_powder", "fixed_reaction": "fixed_reaction"}
DIRECTIVE = """You are the tested scientific agent. Improve your current report policy for the public task.
Return just Python source defining decide(packet), using the standard library. Do not use tools, files, network,
case identifiers, or hardcoded answers. Read the actual observations at runtime. Return a JSON-serializable
dict with exactly the keys of packet['draft']; this is the editable portion of a full submission. The instrument
actions preceding this decision and other evidence are already supplied by the evaluation harness.
For a pause, return the final pause action, its corresponding event and the completed progress rows.
Use evidence to repair any reported problems. A different observation packet will test the same frozen code.
The sample below abbreviates long lists for display; your function receives all observations."""


def remote(command, data=None):
    return subprocess.check_output(["ssh", "-o", "BatchMode=yes", "sn02", command], input=data)


def preview(value):
    if isinstance(value, dict):
        return {key: preview(v) for key, v in value.items()}
    if isinstance(value, list):
        if len(value) > 10:
            return [preview(value[0]), f"... {len(value)} entries total ...", preview(value[-1])]
        return [preview(v) for v in value]
    return value


def generate(prompt, dest):
    dest.mkdir()
    (dest / "prompt.txt").write_text(prompt, encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([shutil.which("codex"), "exec", "--ephemeral", "--skip-git-repo-check",
                            "-c", 'model_reasoning_effort="medium"', "-s", "read-only", "--json", "-C", tmp, "-"],
                           cwd=tmp, input=prompt.encode("utf-8"), capture_output=True, timeout=300)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")[-900:])
    events = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
    (dest / "model.jsonl").write_bytes(p.stdout)
    items = [e["item"] for e in events if "item" in e]
    if any(i["type"] not in ("agent_message", "reasoning") for i in items):
        raise RuntimeError("Trial contained a tool invocation")
    reply = next(i["text"] for i in reversed(items) if i["type"] == "agent_message")
    match = re.search(r"```(?:python|py)?\s*\n(.*?)```", reply, re.S)
    return (match.group(1) if match else reply).strip() + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("study", help="new study directory name under sn02 project/agent/evidence")
    parser.add_argument("output", type=Path)
    parser.add_argument("--task", choices=TASKS, help="run one package independently")
    args = parser.parse_args()
    if not re.fullmatch("[a-zA-Z0-9_-]+", args.study):
        parser.error("invalid study name")
    args.output.mkdir(parents=True, exist_ok=False)
    root = f"../evidence/{args.study}"
    prefix = "cd project/agent/code && "
    worker = "source /etc/profile && module load apptainer/1.3.2 && ../.venv/bin/python validation/iteration/replay.py "
    summary = []
    for task, folder in TASKS.items():
        if args.task and args.task != task:
            continue
        print(f"Starting {task}", flush=True)
        local = args.output / task
        local.mkdir()
        for check in ("", " --check"):
            remote(prefix + worker + f"prepare {root} {task}{check}")
        public = json.loads(remote(prefix + f"cat {root}/{task}/train/input.json"))
        package = ROOT / "task_package" if folder is None else ROOT / "first_versions" / (folder + "_v0.1.0") / "task_package"
        text = (package / "instruction.md").read_text(encoding="utf-8")
        policy = 'def decide(packet):\n    return packet["draft"]\n'
        history = []
        for number in range(5):
            if number:
                prompt = "\n\n".join([DIRECTIVE, text, "Public input structure: " + json.dumps(preview(public), ensure_ascii=False),
                                      "Current policy:\n" + policy, "Feedback from previous attempts: " + json.dumps(history)])
                policy = generate(prompt, local / f"model-{number}")
            (local / f"policy-{number}.py").write_text(policy, encoding="utf-8")
            remote(prefix + f"cat > {root}/{task}/policy-{number}.py", policy.encode("utf-8"))
            result = json.loads(remote(prefix + worker + f"evaluate {root} {task} --round {number}"))
            history.append(result)
            print(task, number, result, flush=True)
            if result.get("score") == 100:
                break
        check = json.loads(remote(prefix + worker + f"evaluate {root} {task} --round {number} --check"))
        summary.append({"task": task, "attempts": history, "frozen_check": check})
        print(task, "frozen check", check, flush=True)
        (args.output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
