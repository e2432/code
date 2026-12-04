"""Generic episode runner used by the four task entry points."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import shutil
from pathlib import Path

from .episode import write_json


def run_task(task: str, output: Path, seed: int = 0, episodes: int = 1,
             service_mode: str = "http", render: bool = True, instance: str = "default"):
    if not render:
        # MuJoCo selects its GL backend on first import.
        os.environ["MUJOCO_GL"] = "disable"
    module = importlib.import_module(f"afe_sim.tasks.{task}.bridge")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for index in range(episodes):
        episode_dir = output / f"episode_{index:06d}"
        if episode_dir.exists():
            shutil.rmtree(episode_dir)
        bridge = module.Bridge(episode_dir, seed=seed + index, service_mode=service_mode, render=render, instance=instance)
        try:
            actions = bridge.reference_plan()
            bridge.run(actions)
            summary = bridge.finalize()
        finally:
            bridge.close()
        results.append(summary)
    write_json(output / "summary.json", {
        "task": task,
        "seed": seed,
        "episodes": episodes,
        "service_mode": service_mode,
        "results": results,
    })
    return results


def main_for(task: str):
    parser = argparse.ArgumentParser(description=f"Run a {task} MuJoCo episode")
    parser.add_argument("--headless", action="store_true", help="accepted for tutorial compatibility; rendering is always offscreen")
    parser.add_argument("--instance", default="default")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--episodes", type=int, default=1)
    parser.add_argument("--output", type=Path, default=Path("afe_sim") / "runs" / f"{task}-seed0")
    parser.add_argument("--service-mode", choices=["http", "stub"], default="http")
    parser.add_argument("--no-render", action="store_true")
    args = parser.parse_args()
    results = run_task(task, args.output, seed=args.seed, episodes=args.episodes,
                       service_mode=args.service_mode, render=not args.no_render, instance=args.instance)
    print(json.dumps({"task": task, "episodes": len(results),
                      "verifier": [result.get("verifier") for result in results]}, ensure_ascii=False, indent=2))
