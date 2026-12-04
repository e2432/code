"""MuJoCo docking model for the synthetic P1000 bench (distances in metres)."""
import math
from functools import lru_cache

POSITIONS = {"stock": (-.14, -.12), "diluent": (-.07, -.12),
             "T1": (-.09, .04), "T2": (-.03, .04), "T3": (.03, .04), "T4": (.09, .04),
             "blank": (.04, -.12), "standard": (.11, -.12), "calibration": (-.18, .12)}
INSERTION_DEPTH_M = .001  # Nominal position inside the synthetic vessel.
PRECISION_TOLERANCE_MM = 2.0


def scene():
    stations = []
    for name, (x, y) in POSITIONS.items():
        stations.append(f'<geom name="{name}" type="cylinder" size=".01 .025" pos="{x} {y} .025"/>'
                        f'<site name="dock_{name}" pos="{x} {y} .05" size=".001"/>')
    return ('<mujoco model="serial_dilution"><option gravity="0 0 0" timestep=".002"/>'
            '<default><geom contype="0" conaffinity="0"/><joint damping="5"/></default>'
            '<worldbody><light pos="0 0 .6"/><camera name="camera_main" pos="0 0 .6"/>'
            + ''.join(stations) +
            '<body name="pipette" pos="0 0 .16">'
            '<joint name="x" type="slide" axis="1 0 0"/><joint name="y" type="slide" axis="0 1 0"/>'
            '<joint name="z" type="slide" axis="0 0 1"/>'
            '<geom name="tip" type="cylinder" fromto="0 0 0 0 0 .015" size=".0005" mass=".001"/>'
            '<geom type="capsule" fromto="0 0 .021 0 0 .045" size=".005" mass=".024"/>'
            '<site name="tool_site" size=".0015"/><camera name="camera_wrist" pos="0 0 .04"/>'
            '</body></worldbody><actuator>' +
            ''.join(f'<position name="{axis}" joint="{axis}" kp="350"/>' for axis in 'xyz') +
            '</actuator></mujoco>')


def destinations(action):
    kind = action.get("type")
    if kind == "transfer":
        return [action.get("source"), action.get("dest")]
    if kind == "mix":
        return [action.get("dest")]
    if kind in ("move", "observe", "measure"):
        return [action.get("target")]
    if kind == "calibrate":
        return ["calibration"]
    return []


def execute(model, data, action, advance):
    offset = action.get("aim_offset_mm", [0, 0, 0])
    if not isinstance(offset, list) or len(offset) != 3 or any(
        type(v) not in (int, float) or abs(v) > 50 or not math.isfinite(v) for v in offset
    ):
        raise ValueError("aim_offset_mm requires three finite numbers within +/-50 mm")
    rows = []
    for name in destinations(action):
        if not isinstance(name, str) or name not in POSITIONS:
            raise ValueError("unknown docking station")
        target = data.site("dock_" + name).xpos.copy()
        hover = action["type"] in ("observe", "move")
        if hover:
            target[2] += .045
        else:
            target[2] -= INSERTION_DEPTH_M
        command = [v + delta / 1000 for v, delta in zip(target, offset)]
        command[2] -= .16  # joint origin in world coordinates
        data.ctrl[:] = (data.qpos[0], data.qpos[1], 0)
        advance(80)
        data.ctrl[:] = (command[0], command[1], 0)
        advance(80)
        data.ctrl[:] = command
        advance(80)
        actual = data.site("tool_site").xpos.tolist()
        error = math.dist(actual, target) * 1000
        radial_error = math.dist(actual[:2], target[:2]) * 1000
        precision_passed = error <= PRECISION_TOLERANCE_MM
        radius, half_height = model.geom(name).size[:2]
        center_z = data.geom(name).xpos[2]
        depth_mm = (center_z + half_height - actual[2]) * 1000
        clearance_mm = (radius - model.geom("tip").size[0]) * 1000 - radial_error
        inside = clearance_mm >= 0 and 0 < depth_mm < 2000 * half_height
        passed = precision_passed if hover else inside
        rows.append({"station": name, "target_m": target.tolist(), "actual_m": actual,
                     "error_mm": error, "radial_error_mm": radial_error,
                     "depth_below_rim_mm": depth_mm, "radial_clearance_mm": clearance_mm,
                     "precision_passed": precision_passed, "inside_opening": bool(inside),
                     "passed": bool(passed)})
        if not passed:
            break
    return {"action_id": action.get("action_id"), "type": action.get("type"),
            "ok": all(r["passed"] for r in rows), "waypoints": rows}


@lru_cache(maxsize=1)
def bench_model():
    import mujoco
    return mujoco.MjModel.from_xml_string(scene())


class Bench:
    def __init__(self):
        import mujoco
        self.engine = mujoco
        self.model = bench_model()
        self.data = mujoco.MjData(self.model)
        mujoco.mj_forward(self.model, self.data)

    def run(self, action):
        return execute(self.model, self.data, action,
                       lambda n: self.engine.mj_step(self.model, self.data, nstep=n))
