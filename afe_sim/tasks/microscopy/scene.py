"""Microscopy operation-layer scene: XY/Z stage, sample, objective and cameras."""

from __future__ import annotations

import math

from afe_sim.common.scene_builder import camera, floor, header, lights, pos_actuator, workbench

TILE_IDS = [f"T{index}" for index in range(1, 26)]


def tile_position(tile_id: str) -> tuple[float, float]:
    index = int(tile_id.replace("T", "")) - 1
    row, column = divmod(index, 5)
    x = (column - 2) * 0.00075
    y = (row - 2) * 0.00075
    return x, y


def _tiles() -> str:
    parts = []
    for tile_id in TILE_IDS:
        x, y = tile_position(tile_id)
        parts.append(
            f'        <geom name="tile_{tile_id}" type="cylinder" size="0.00018 0.00005" '
            f'pos="{x:.5f} {y:.5f} 0.00085" rgba="0.35 0.55 0.85 1" contype="0" conaffinity="0"/>\n'
        )
    return "".join(parts)


def build_scene() -> str:
    objects = f"""  <body name="stage_base" pos="0 0 0">
    <geom type="box" pos="0 0 0.055" size="0.03 0.03 0.045" rgba="0.18 0.20 0.24 1" contype="0" conaffinity="0"/>
    <body name="stage_xy" pos="0 0 0.10">
      <joint name="stage_x_joint" type="slide" axis="1 0 0" range="-0.002 0.002" damping="4"/>
      <geom type="box" size="0.028 0.012 0.004" rgba="0.55 0.58 0.65 1" contype="0" conaffinity="0"/>
      <body name="stage_y" pos="0 0 0">
        <joint name="stage_y_joint" type="slide" axis="0 1 0" range="-0.002 0.002" damping="4"/>
        <geom type="box" size="0.012 0.028 0.004" pos="0 0 0.004" rgba="0.62 0.65 0.72 1" contype="0" conaffinity="0"/>
        <body name="stage_z" pos="0 0 0.008">
          <joint name="stage_z_joint" type="slide" axis="0 0 1" range="-0.0003 0.0003" damping="2"/>
          <geom type="box" size="0.008 0.008 0.001" rgba="0.20 0.22 0.26 1" contype="0" conaffinity="0"/>
          <body name="sample" pos="0 0 0.0015">
            <geom name="sample_surface" type="box" size="0.005 0.005 0.0006" rgba="0.92 0.92 0.96 1" contype="0" conaffinity="0"/>
{_tiles()}            <geom name="control_positive" type="cylinder" size="0.0004 0.00015" pos="-0.0042 -0.0042 0.0008" rgba="0.95 0.25 0.25 1" contype="0" conaffinity="0"/>
            <geom name="control_negative" type="cylinder" size="0.0004 0.00015" pos="0.0042 -0.0042 0.0008" rgba="0.25 0.45 0.95 1" contype="0" conaffinity="0"/>
          </body>
        </body>
      </body>
    </body>
  </body>
  <body name="objective" pos="0 0 0.160">
    <geom type="cylinder" size="0.012 0.028" pos="0 0 0.028" rgba="0.25 0.25 0.30 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.005 0.012" pos="0 0 0.0" rgba="0.70 0.72 0.82 1" contype="0" conaffinity="0"/>
  </body>
  <body name="illumination" pos="0 0 0.215">
    <geom type="cylinder" size="0.028 0.004" rgba="1.0 1.0 0.85 1" contype="0" conaffinity="0"/>
  </body>
"""
    cameras = (
        camera("camera_overview", "0.075 -0.09 0.24", "1 0 0 0 0.7071 0.7071", "50")
        + camera("camera_objective", "0 0 0.195", "1 0 0 0 1 0", "30")
    )
    actuators = (
        pos_actuator("stage_x", "stage_x_joint", kp=600, lo=-0.002, hi=0.002)
        + pos_actuator("stage_y", "stage_y_joint", kp=600, lo=-0.002, hi=0.002)
        + pos_actuator("stage_z", "stage_z_joint", kp=600, lo=-0.0003, hi=0.0003)
    )
    return "".join([
        header("afe_microscopy"),
        "  <worldbody>\n",
        lights(),
        floor(),
        workbench(),
        objects,
        cameras,
        "  </worldbody>\n",
        "  <actuator>\n",
        actuators,
        "  </actuator>\n",
        "</mujoco>\n",
    ])
