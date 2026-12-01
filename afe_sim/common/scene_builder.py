"""Small helpers for composing the four MuJoCo operation-layer scenes."""

from __future__ import annotations

# Cartesian gantry geometry: world x = GANTRY_BASE_X + qx,
# world y = qy, tool-site world z = GANTRY_BASE_Z + qz + TOOL_TIP_OFFSET.
GANTRY_BASE_X = -0.45
GANTRY_BASE_Z = 0.75
TOOL_TIP_OFFSET = -0.09
GANTRY_X_RANGE = (-0.25, 0.75)
GANTRY_Y_RANGE = (-0.32, 0.32)
GANTRY_Z_RANGE = (-0.62, 0.08)


def tool_ctrl(x: float, y: float, z: float) -> dict[str, float]:
    """Map a desired tool-site world position to gantry actuator targets."""
    return {
        "gantry_x": x - GANTRY_BASE_X,
        "gantry_y": y,
        "gantry_z": z - (GANTRY_BASE_Z + TOOL_TIP_OFFSET),
    }


def header(model_name: str) -> str:
    return f"""<mujoco model="{model_name}">
  <compiler angle="radian" autolimits="true"/>
  <option gravity="0 0 0" timestep="0.002" integrator="Euler"/>
  <visual>
    <global offwidth="960" offheight="720"/>
    <quality shadowsize="1024"/>
  </visual>
"""


def lights() -> str:
    return """  <light name="key" directional="true" pos="0.6 -0.6 1.6" dir="-0.2 0.2 -1" diffuse="0.85 0.85 0.85"/>
  <light name="fill" directional="true" pos="-0.6 0.5 1.2" dir="0.2 -0.2 -1" diffuse="0.35 0.35 0.4"/>
"""


def floor() -> str:
    return '  <geom name="floor" type="plane" size="2 2 0.02" rgba="0.30 0.32 0.35 1" contype="0" conaffinity="0"/>\n'


def workbench() -> str:
    return (
        '  <geom name="workbench" type="box" pos="0 0 0.015" size="0.42 0.30 0.015" '
        'rgba="0.24 0.27 0.30 1" contype="0" conaffinity="0"/>\n'
    )


def camera(name: str, pos: str, xyaxes: str, fovy: str = "45") -> str:
    return f'  <camera name="{name}" pos="{pos}" xyaxes="{xyaxes}" fovy="{fovy}"/>\n'


def gantry(tool_name: str = "tool", tool_children: str = "", wrist: bool = True) -> tuple[str, str]:
    wrist_xml = (
        f'      <camera name="camera_wrist" pos="0.035 -0.035 0.055" xyaxes="1 0 0 0 1 0" fovy="60"/>\n'
        if wrist else ""
    )
    world = f"""  <body name="gantry_base" pos="{GANTRY_BASE_X} 0 0">
    <geom type="box" pos="0 0 0.03" size="0.035 0.26 0.03" rgba="0.16 0.16 0.19 1" contype="0" conaffinity="0"/>
    <body name="gantry_x" pos="0 0 {GANTRY_BASE_Z}">
      <joint name="gantry_x_joint" type="slide" axis="1 0 0" range="{GANTRY_X_RANGE[0]} {GANTRY_X_RANGE[1]}" damping="8" armature="0.1"/>
      <geom type="box" size="0.03 0.03 0.02" rgba="0.90 0.65 0.20 1" contype="0" conaffinity="0"/>
      <body name="gantry_y" pos="0 0 0">
        <joint name="gantry_y_joint" type="slide" axis="0 1 0" range="{GANTRY_Y_RANGE[0]} {GANTRY_Y_RANGE[1]}" damping="8" armature="0.1"/>
        <geom type="box" size="0.02 0.02 0.02" rgba="0.90 0.65 0.20 1" contype="0" conaffinity="0"/>
        <body name="gantry_z" pos="0 0 0">
          <joint name="gantry_z_joint" type="slide" axis="0 0 1" range="{GANTRY_Z_RANGE[0]} {GANTRY_Z_RANGE[1]}" damping="8" armature="0.1"/>
          <geom type="cylinder" size="0.012 0.045" pos="0 0 0.045" rgba="0.65 0.68 0.72 1" contype="0" conaffinity="0"/>
          <body name="{tool_name}" pos="0 0 0">
            <geom name="{tool_name}_body" type="box" size="0.022 0.022 0.035" pos="0 0 -0.035" rgba="0.90 0.30 0.22 1" contype="0" conaffinity="0"/>
{tool_children}            <site name="tool_site" pos="0 0 {TOOL_TIP_OFFSET}" size="0.004"/>
{wrist_xml}          </body>
        </body>
      </body>
    </body>
  </body>
"""
    actuators = f"""    <position name="gantry_x" joint="gantry_x_joint" kp="900" ctrlrange="{GANTRY_X_RANGE[0]} {GANTRY_X_RANGE[1]}" forcerange="-500 500"/>
    <position name="gantry_y" joint="gantry_y_joint" kp="900" ctrlrange="{GANTRY_Y_RANGE[0]} {GANTRY_Y_RANGE[1]}" forcerange="-500 500"/>
    <position name="gantry_z" joint="gantry_z_joint" kp="900" ctrlrange="{GANTRY_Z_RANGE[0]} {GANTRY_Z_RANGE[1]}" forcerange="-500 500"/>
"""
    return world, actuators


def assemble(
    model_name: str,
    objects: str,
    cameras: str = "",
    tool_name: str = "tool",
    tool_children: str = "",
    extra_actuators: str = "",
    wrist: bool = True,
    with_workbench: bool = True,
) -> str:
    gantry_world, gantry_actuators = gantry(tool_name, tool_children, wrist)
    parts = [
        header(model_name),
        "  <worldbody>\n",
        lights(),
        floor(),
        workbench() if with_workbench else "",
        gantry_world,
        objects,
        cameras,
        "  </worldbody>\n",
        "  <actuator>\n",
        gantry_actuators,
        extra_actuators,
        "  </actuator>\n",
        "</mujoco>\n",
    ]
    return "".join(parts)


def pos_actuator(name: str, joint: str, kp: float = 300, lo: float = -1, hi: float = 1) -> str:
    return f'    <position name="{name}" joint="{joint}" kp="{kp}" ctrlrange="{lo} {hi}" forcerange="-200 200"/>\n'
