"""Four-task MuJoCo + science-service + verifier + replay smoke."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .common.episode import write_json
from .common.replay import replay_episode
from .common.runner import run_task

TASKS = ["dilution", "multiwell", "microscopy", "xrd", "fixed_reaction"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("afe_sim") / "runs" / "smoke")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--no-render", action="store_true")
    parser.add_argument("--skip-replay", action="store_true")
    args = parser.parse_args()
    if args.no_render:
        os.environ.setdefault("MUJOCO_GL", "glfw")
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    results = {}
    all_ok = True
    for task in TASKS:
        task_output = output / task
        summaries = run_task(task, task_output, seed=args.seed, episodes=1,
                             service_mode="http", render=not args.no_render)
        summary = summaries[0]
        episode = task_output / "episode_000000"
        replay = None if args.skip_replay else replay_episode(episode, episode / "replay.json", strict=False)
        verifier = summary.get("verifier") or {}
        verifier_ok = verifier.get("status") == "evaluated" and verifier.get("score") == 100
        replay_ok = True if replay is None else replay.get("match", False)
        all_ok = all_ok and verifier_ok and replay_ok
        results[task] = {
            "episode": str(episode),
            "verifier": verifier,
            "replay": None if replay is None else {
                "match": replay.get("match"),
                "mismatches": replay.get("mismatches"),
            },
            "ok": verifier_ok and replay_ok,
        }
        print(json.dumps({"task": task, "verifier": verifier.get("status"),
                          "score": verifier.get("score"),
                          "replay_match": None if replay is None else replay.get("match")}, ensure_ascii=False))
    report = {
        "seed": args.seed,
        "tasks": results,
        "ok": all_ok,
        "evidence_note": "Verifier score 100 is an interface baseline for the alpha packages, not E1-E7 scientific validation.",
    }
    write_json(output / "smoke_summary.json", report)
    print(json.dumps({"ok": all_ok, "output": str(output)}, ensure_ascii=False))
    raise SystemExit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
