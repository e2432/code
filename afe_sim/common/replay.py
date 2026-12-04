"""Deterministic replay for a recorded afe_sim episode."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from .episode import load_json, write_json


def _compare_frames(original_dir: Path, replay_dir: Path) -> dict:
    result = {}
    for camera in ("camera_main", "camera_wrist", "camera_objective", "camera_overview"):
        first = sorted((original_dir / camera).glob("*.png"))
        second = sorted((replay_dir / camera).glob("*.png"))
        if not first and not second:
            continue
        if len(first) != len(second):
            result[camera] = {"match": False, "reason": "frame_count", "original": len(first), "replay": len(second)}
            continue
        max_diff = 0
        changed = 0
        total = 0
        for left, right in zip(first, second):
            a = np.asarray(Image.open(left), dtype=np.int16)
            b = np.asarray(Image.open(right), dtype=np.int16)
            if a.shape != b.shape:
                result[camera] = {"match": False, "reason": "frame_shape", "original": list(a.shape), "replay": list(b.shape)}
                break
            delta = np.abs(a - b)
            max_diff = max(max_diff, int(delta.max()))
            changed += int((delta > 0).sum())
            total += int(delta.size)
        else:
            fraction = changed / total if total else 0.0
            result[camera] = {
                "match": max_diff <= 1 and fraction <= 1e-3,
                "frames": len(first),
                "pixel_max_diff": max_diff,
                "changed_pixel_fraction": round(fraction, 8),
                "tolerance": "max_diff<=1 and changed_fraction<=0.001 (GPU 1-LSB tolerance)",
            }
    return result


def load_actions(episode_dir: Path) -> list[dict]:
    actions = []
    path = episode_dir / "actions.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        action = entry.get("logical_action") or {
            "type": entry.get("type"),
            "action_id": entry.get("action_id"),
            "step_id": entry.get("step_id"),
        }
        actions.append(action)
    return actions


def replay_episode(episode_dir: Path, output: Path | None = None, strict: bool = False) -> dict:
    episode_dir = Path(episode_dir)
    meta = load_json(episode_dir / "episode.json")
    task = meta["task"]
    seed = int(meta["seed"])
    service_mode = meta["service_mode"]

    replay_dir = episode_dir / "replay_run"
    if replay_dir.exists():
        shutil.rmtree(replay_dir)
    render = meta.get("render_enabled", bool(meta.get("frames", {})))
    if not render:
        os.environ["MUJOCO_GL"] = "disable"
    module = importlib.import_module(f"afe_sim.tasks.{task}.bridge")
    bridge = module.Bridge(replay_dir, seed=seed, service_mode=service_mode,
                           render=render, instance=meta.get("instance_id", "default"))
    try:
        actions = load_actions(episode_dir)
        bridge.run(actions)
        summary = bridge.finalize()
    finally:
        bridge.close()

    original_hashes = meta.get("hashes", {})
    replay_hashes = summary.get("hashes", {})
    comparisons = {}
    for key in ("initial_state_hash", "final_state_hash", "ledger_canonical_sha256",
                "service_snapshot_canonical_sha256", "trajectory_sha256", "scene_sha256"):
        comparisons[key] = {
            "original": original_hashes.get(key),
            "replay": replay_hashes.get(key),
            "match": original_hashes.get(key) == replay_hashes.get(key),
        }
    frame_comparison = _compare_frames(episode_dir, replay_dir)
    comparisons["frames"] = {
        "hash_lists_match": meta.get("frames", {}) == summary.get("frames", {}),
        "cameras": frame_comparison,
        "match": all(item.get("match") for item in frame_comparison.values()) if frame_comparison else True,
    }
    comparisons["verifier"] = {
        "original": meta.get("verifier"),
        "replay": summary.get("verifier"),
        "match": (meta.get("verifier") or {}).get("status") == (summary.get("verifier") or {}).get("status")
        and (meta.get("verifier") or {}).get("score") == (summary.get("verifier") or {}).get("score"),
    }
    mismatches = [key for key, value in comparisons.items() if not value["match"]]
    report = {
        "task": task,
        "seed": seed,
        "service_mode": service_mode,
        "episode": str(episode_dir),
        "replay_episode": str(replay_dir),
        "match": not mismatches,
        "mismatches": mismatches,
        "comparisons": comparisons,
    }
    if output is None:
        output = episode_dir / "replay.json"
    write_json(Path(output), report)
    if strict and mismatches:
        raise SystemExit(1 if not report["match"] else 0)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--episode", required=True, type=Path)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = replay_episode(args.episode, args.output, strict=args.strict)
    print(json.dumps({"match": report["match"], "mismatches": report["mismatches"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
