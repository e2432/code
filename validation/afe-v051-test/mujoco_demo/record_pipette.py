#!/usr/bin/env python3
"""Run one AutoBio pipette episode in MuJoCo and record videos.

The AutoBio Expert controller drives both UR5e arms through the pipetting
workflow (tube pickup, pipette pickup, aspiration). We hook the task step
function to render the front and wrist cameras and encode MP4 files.
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")

AUTOBIO_DIR = Path("/home/robot/project1/agent/afe-v051-test/AutoBio/autobio")
OUT_DIR = Path("/home/robot/project1/agent/afe-v051-test/mujoco_demo")
os.chdir(AUTOBIO_DIR)
sys.path.insert(0, str(AUTOBIO_DIR))

import mujoco  # noqa: E402
mujoco.mj_loadPluginLibrary("./libmjlab.so.3.3.0")  # noqa: E402

import imageio.v2 as imageio  # noqa: E402

from evaluator import Evaluator  # noqa: E402
from mani_pipette import Pipette  # noqa: E402


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    log_root = OUT_DIR / "autobio_logs"
    if (log_root / "episode0").exists():
        import shutil
        shutil.rmtree(log_root / "episode0")
    log_root.mkdir(parents=True, exist_ok=True)

    spec = Pipette.load()
    expert = Pipette.Expert(spec)
    expert.reset(0)
    expert.set_serializer(log_root=log_root, log_name="episode0")

    evaluator = Evaluator(expert, image_height=720, image_width=1280)
    evaluator.reset()

    writers = {
        key: imageio.get_writer(
            OUT_DIR / f"pipette_{key}.mp4",
            format="mp4", mode="I", fps=20, codec="libx264",
            ffmpeg_params=["-crf", "18"],
        )
        for key in ("image", "wrist_image")
    }
    stats = {"frames": 0, "steps": 0, "success_seen": False}
    snapshots = {}

    original_step = expert.step_and_log

    def hooked_step(info):
        original_step(info)
        stats["steps"] += 1
        if expert.check():
            stats["success_seen"] = True
        if stats["steps"] % expert.period != 0:
            return
        evaluator.renderer.update_scene(expert.data)
        if evaluator.render_extra is not None:
            evaluator.render_extra(evaluator.renderer.scene, evaluator.renderer._mjr_context)
        front = evaluator.get_image("image")
        for key, writer in writers.items():
            writer.append_data(front if key == "image" else evaluator.get_image(key))
        stats["frames"] += 1
        for mark in (30, 140, 260):
            if stats["frames"] == mark:
                snapshots[mark] = front

    expert.step_and_log = hooked_step
    try:
        expert.execute()
    finally:
        expert.step_and_log = original_step
        for writer in writers.values():
            writer.close()

    success = bool(expert.check())
    for mark, image in snapshots.items():
        imageio.imwrite(OUT_DIR / f"frame_{mark:03d}.png", image)
    summary = {
        "episode": 0,
        "success_final": success,
        "success_seen_during_run": stats["success_seen"],
        "sim_steps": stats["steps"],
        "video_frames": stats["frames"],
        "fps": 20,
        "videos": {
            "front": str(OUT_DIR / "pipette_image.mp4"),
            "wrist": str(OUT_DIR / "pipette_wrist_image.mp4"),
        },
        "log_dir": str(log_root / "episode0"),
    }
    (OUT_DIR / "demo_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
