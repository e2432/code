"""Multiwell operation-layer scene: 96-well plate, pipette gantry and reader slot."""

from __future__ import annotations

from afe_sim.common.scene_builder import assemble, camera, pos_actuator, tool_ctrl

PLATE_ORIGIN = (0.15, 0.05)
PLATE_Z = 0.03
ROWS = "ABCDEFGH"
COLUMNS = list(range(1, 13))
WELL_NAMES = [f"well_{row}{column}" for row in ROWS for column in COLUMNS]


def well_position(well_id: str) -> tuple[float, float]:
    suffix = well_id.replace("well_", "")
    row = ROWS.index(suffix[0])
    column = int(suffix[1:])
    x = PLATE_ORIGIN[0] + (column - 6.5) * 0.01
    y = PLATE_ORIGIN[1] + (row - 3.5) * 0.01
    return x, y


def _wells() -> str:
    parts = []
    for row in ROWS:
        for column in COLUMNS:
            x, y = well_position(f"well_{row}{column}")
            local_x = x - PLATE_ORIGIN[0]
            local_y = y - PLATE_ORIGIN[1]
            color = "0.20 0.45 0.85 1" if row == "A" else "0.20 0.65 0.45 1"
            parts.append(
                f'        <geom name="well_{row}{column}" type="cylinder" size="0.0034 0.003" '
                f'pos="{local_x:.4f} {local_y:.4f} 0.005" rgba="{color}" contype="0" conaffinity="0"/>\n'
            )
    return "".join(parts)


def build_scene() -> str:
    objects = f"""
  <body name="stock_reservoir" pos="-0.14 -0.14 0.03">
    <geom type="cylinder" size="0.022 0.045" pos="0 0 0.045" rgba="0.25 0.50 0.90 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.018 0.001" pos="0 0 0.091" rgba="0.55 0.75 1.00 1" contype="0" conaffinity="0"/>
  </body>
  <body name="diluent_reservoir" pos="-0.07 -0.14 0.03">
    <geom type="cylinder" size="0.022 0.045" pos="0 0 0.045" rgba="0.75 0.82 0.90 1" contype="0" conaffinity="0"/>
    <geom type="cylinder" size="0.018 0.001" pos="0 0 0.091" rgba="0.95 0.98 1.00 1" contype="0" conaffinity="0"/>
  </body>
  <body name="tip_rack" pos="-0.20 0.14 0.03">
    <geom type="box" size="0.045 0.035 0.012" pos="0 0 0.012" rgba="0.30 0.32 0.36 1" contype="0" conaffinity="0"/>
    {''.join(f'<geom type="cylinder" size="0.004 0.020" pos="{(col - 3.5) * 0.01:.3f} {(row - 1.5) * 0.012:.3f} 0.040" rgba="0.95 0.95 0.70 1" contype="0" conaffinity="0"/>' for row in range(4) for col in range(8))}
  </body>
  <body name="plate_96" pos="{PLATE_ORIGIN[0]} {PLATE_ORIGIN[1]} {PLATE_Z}">
    <joint name="plate_carrier_joint" type="slide" axis="0 1 0" range="-0.22 0" damping="6"/>
    <geom name="plate_base" type="box" size="0.064 0.045 0.002" pos="0 0 0.001" rgba="0.85 0.87 0.90 1" contype="0" conaffinity="0"/>
{_wells()}  </body>
  <body name="reader_slot" pos="0.15 -0.17 0.03">
    <geom type="box" size="0.075 0.045 0.022" pos="0 0 0.022" rgba="0.12 0.12 0.15 1" contype="0" conaffinity="0"/>
    <geom type="box" size="0.062 0.034 0.003" pos="0 0 0.044" rgba="0.10 0.45 0.75 1" contype="0" conaffinity="0"/>
  </body>
"""
    cameras = camera("camera_main", "0.05 -0.72 0.62", "1 0 0 0 0.7071 0.7071", "45")
    tool_children = """            <body name="pipette_plunger" pos="0 0 -0.015">
              <joint name="plunger_joint" type="slide" axis="0 0 1" range="-0.02 0.01" damping="2"/>
              <geom type="cylinder" size="0.007 0.028" pos="0 0 -0.028" rgba="0.95 0.90 0.30 1" contype="0" conaffinity="0"/>
            </body>
"""
    extra_actuators = (
        pos_actuator("plunger", "plunger_joint", kp=200, lo=-0.02, hi=0.01)
        + pos_actuator("plate_carrier", "plate_carrier_joint", kp=300, lo=-0.22, hi=0)
    )
    return assemble("afe_multiwell", objects, cameras, tool_name="pipette",
                    tool_children=tool_children, extra_actuators=extra_actuators, wrist=True)
