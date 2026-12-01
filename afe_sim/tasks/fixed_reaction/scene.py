"""Fixed-reaction operation-layer scene: reagents, vessel, stirrer, filter, balance, dryer."""

from __future__ import annotations

from afe_sim.common.scene_builder import assemble, camera, pos_actuator


def build_scene() -> str:
    objects = """  <body name="cacl2_source" pos="-0.16 -0.10 0.03">
    <geom type="cylinder" size="0.020 0.040" pos="0 0 0.040" rgba="0.35 0.65 0.90 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.010 0.006" pos="0 0 0.086" rgba="0.85 0.85 0.90 1" contype="0" conaffinity="0"/>
  </body>
  <body name="na2co3_source" pos="-0.09 -0.10 0.03">
    <geom type="cylinder" size="0.020 0.040" pos="0 0 0.040" rgba="0.90 0.55 0.35 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.010 0.006" pos="0 0 0.086" rgba="0.85 0.85 0.90 1" contype="0" conaffinity="0"/>
  </body>
  <body name="reaction_vessel" pos="0 0 0.03">
    <geom type="cylinder" size="0.038 0.050" pos="0 0 0.050" rgba="0.72 0.78 0.85 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.032 0.001" pos="0 0 0.098" rgba="0.65 0.85 0.95 1" contype="0" conaffinity="0"/>
    <body name="stirrer" pos="0 0 0.020">
      <joint name="stirrer_joint" type="hinge" axis="0 0 1" range="-6.3 6.3" damping="2"/>
      <geom type="box" size="0.028 0.005 0.003" rgba="0.95 0.92 0.35 1" contype="0" conaffinity="0"/>
      <geom type="cylinder" size="0.004 0.020" pos="0 0 -0.020" rgba="0.95 0.92 0.35 1" contype="0" conaffinity="0"/>
    </body>
    <body name="upper_sampling_site" pos="0.045 0 0.060">
      <geom type="cylinder" size="0.007 0.003" rgba="0.25 0.85 0.35 1" contype="0" conaffinity="0"/>
    </body>
    <body name="lower_sampling_site" pos="-0.045 0 0.020">
      <geom type="cylinder" size="0.007 0.003" rgba="0.85 0.55 0.20 1" contype="0" conaffinity="0"/>
    </body>
  </body>
  <body name="filter_unit" pos="0.15 -0.05 0.03">
    <geom type="cylinder" size="0.030 0.020" pos="0 0 0.020" rgba="0.55 0.58 0.65 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.026 0.001" pos="0 0 0.041" rgba="0.95 0.95 0.98 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.004 0.030" pos="0 0 0.070" rgba="0.55 0.58 0.65 1" contype="0" conaffinity="0"/>
  </body>
  <body name="balance" pos="0.15 -0.16 0.03">
    <geom type="box" size="0.030 0.022 0.010" pos="0 0 0.010" rgba="0.28 0.30 0.34 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.018 0.002" pos="0 0 0.023" rgba="0.82 0.84 0.90 1" contype="0" conaffinity="0"/>
  </body>
  <body name="dryer" pos="0.15 0.12 0.03">
    <geom type="box" size="0.035 0.030 0.045" pos="0 0 0.045" rgba="0.30 0.32 0.38 1" contype="0" conaffinity="0"/>
    <body name="dryer_door" pos="0 0.030 0.045">
      <joint name="dryer_door_joint" type="hinge" axis="1 0 0" range="0 1.2" damping="3"/>
      <geom type="box" size="0.030 0.003 0.035" pos="0 0.003 0" rgba="0.55 0.58 0.65 1" contype="0" conaffinity="0"/>
    </body>
  </body>
"""
    cameras = camera("camera_main", "0.55 -0.68 0.60", "1 0 0 0 0.7071 0.7071", "45")
    extra_actuators = (
        pos_actuator("stirrer", "stirrer_joint", kp=300, lo=-6.3, hi=6.3)
        + pos_actuator("dryer_door", "dryer_door_joint", kp=200, lo=0, hi=1.2)
    )
    return assemble("afe_fixed_reaction", objects, cameras, tool_name="tool",
                    extra_actuators=extra_actuators, wrist=True)
