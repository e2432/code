"""XRD operation-layer scene: balance, grinder, sieve, holder and diffractometer."""

from __future__ import annotations

from afe_sim.common.scene_builder import assemble, camera, pos_actuator


def build_scene() -> str:
    objects = """  <body name="balance" pos="-0.15 -0.14 0.03">
    <geom type="box" size="0.035 0.025 0.010" pos="0 0 0.010" rgba="0.28 0.30 0.34 1" contype="0" conaffinity="0"/>
    <body name="balance_pan" pos="0 0 0.024">
      <joint name="balance_pan_joint" type="slide" axis="0 0 1" range="-0.006 0" damping="3"/>
      <geom type="cylinder" size="0.022 0.002" rgba="0.80 0.82 0.88 1" contype="0" conaffinity="0"/>
    </body>
  </body>
  <body name="grinder" pos="-0.05 -0.14 0.03">
    <geom type="cylinder" size="0.030 0.022" pos="0 0 0.022" rgba="0.45 0.44 0.40 1" contype="0" conaffinity="0"/>
    <body name="pestle" pos="0 0 0.040">
      <joint name="pestle_joint" type="hinge" axis="0 0 1" range="-3.2 3.2" damping="3"/>
      <geom type="capsule" size="0.006 0.035" pos="0.018 0 0.020" rgba="0.72 0.70 0.65 1" contype="0" conaffinity="0"/>
    </body>
  </body>
  <body name="sieve" pos="0.05 -0.14 0.03">
    <joint name="sieve_joint" type="slide" axis="1 0 0" range="-0.010 0.010" damping="3"/>
    <geom type="cylinder" size="0.026 0.006" pos="0 0 0.006" rgba="0.62 0.64 0.68 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.022 0.001" pos="0 0 0.013" rgba="0.86 0.84 0.72 1" contype="0" conaffinity="0"/>
  </body>
  <body name="holder" pos="0.12 0.03 0.03">
    <joint name="holder_carrier_joint" type="slide" axis="0 1 0" range="0 0.12" damping="5"/>
    <geom type="cylinder" size="0.018 0.010" pos="0 0 0.010" rgba="0.55 0.57 0.62 1" contype="0" conaffinity="0"/>
    <body name="sample" pos="0 0 0.020">
      <geom type="cylinder" size="0.014 0.002" rgba="0.92 0.90 0.80 1" contype="0" conaffinity="0"/>
    </body>
  </body>
  <body name="level_tool" pos="0.00 0.15 0.03">
    <geom type="box" size="0.030 0.004 0.003" pos="0 0 0.003" rgba="0.85 0.55 0.20 1" contype="0" conaffinity="0"/>
  </body>
  <body name="diffractometer" pos="0.12 0.17 0.03">
    <geom type="box" size="0.045 0.035 0.012" pos="0 0 0.012" rgba="0.20 0.22 0.28 1" contype="0" conaffinity="0"/>
    <body name="goniometer" pos="0 0 0.028">
      <joint name="goniometer_theta_joint" type="hinge" axis="0 1 0" range="-0.6 0.6" damping="4"/>
      <geom type="cylinder" size="0.034 0.004" pos="0 0 0.004" rgba="0.62 0.64 0.70 1" contype="0" conaffinity="0"/>
      <geom type="box" size="0.006 0.006 0.020" pos="0.030 0 0.020" rgba="0.75 0.75 0.80 1" contype="0" conaffinity="0"/>
    </body>
    <body name="detector_arm" pos="0 0 0.036">
      <joint name="detector_joint" type="hinge" axis="0 1 0" range="0 1.0" damping="4"/>
      <geom type="box" size="0.008 0.012 0.045" pos="0 0 0.045" rgba="0.30 0.55 0.75 1" contype="0" conaffinity="0"/>
    </body>
  </body>
"""
    cameras = camera("camera_main", "0.58 -0.62 0.62", "1 0 0 0 0.7071 0.7071", "45")
    extra_actuators = (
        pos_actuator("balance_pan", "balance_pan_joint", kp=300, lo=-0.006, hi=0)
        + pos_actuator("pestle", "pestle_joint", kp=300, lo=-3.2, hi=3.2)
        + pos_actuator("sieve", "sieve_joint", kp=300, lo=-0.010, hi=0.010)
        + pos_actuator("holder_carrier", "holder_carrier_joint", kp=300, lo=0, hi=0.12)
        + pos_actuator("goniometer", "goniometer_theta_joint", kp=300, lo=-0.6, hi=0.6)
        + pos_actuator("detector", "detector_joint", kp=300, lo=0, hi=1.0)
    )
    return assemble("afe_xrd", objects, cameras, tool_name="tool",
                    extra_actuators=extra_actuators, wrist=True)
