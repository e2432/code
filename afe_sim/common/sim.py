"""Deterministic MuJoCo operation-layer wrapper."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import mujoco
import numpy as np


class Sim:
    def __init__(self, xml: str, required_names: list[str], render: bool = True, size=(320, 240)):
        self.model = mujoco.MjModel.from_xml_string(xml)
        self.data = mujoco.MjData(self.model)
        self.required_names = list(required_names)
        self.size = size
        self.render_enabled = render
        self.renderer = None
        self._missing = self._validate_names()
        if self._missing:
            raise ValueError(f"scene is missing required names: {self._missing}")
        self.actuators = {
            self._name(mujoco.mjtObj.mjOBJ_ACTUATOR, index)
            for index in range(self.model.nu)
        }
        self.site_id = self._object_id(mujoco.mjtObj.mjOBJ_SITE, "tool_site")
        self.cameras = {
            self._name(mujoco.mjtObj.mjOBJ_CAMERA, index)
            for index in range(self.model.ncam)
        }
        self.trajectory = {"time": [], "qpos": [], "qvel": [], "ctrl": [], "tool_pos": [], "tool_mat": []}
        mujoco.mj_forward(self.model, self.data)
        self.initial_qpos = self.data.qpos.copy()
        self.initial_hash = self.state_hash()

    # -- name helpers -------------------------------------------------
    def _object_id(self, obj_type, name: str) -> int:
        return mujoco.mj_name2id(self.model, obj_type, name)

    def _name(self, obj_type, index: int) -> str:
        return mujoco.mj_id2name(self.model, obj_type, index) or ""

    def _validate_names(self) -> list[str]:
        missing = []
        object_types = (
            mujoco.mjtObj.mjOBJ_BODY,
            mujoco.mjtObj.mjOBJ_GEOM,
            mujoco.mjtObj.mjOBJ_SITE,
            mujoco.mjtObj.mjOBJ_CAMERA,
            mujoco.mjtObj.mjOBJ_JOINT,
            mujoco.mjtObj.mjOBJ_ACTUATOR,
        )
        for name in self.required_names:
            if all(self._object_id(obj_type, name) < 0 for obj_type in object_types):
                missing.append(name)
        return missing

    def actuator_id(self, name: str) -> int:
        actuator = self._object_id(mujoco.mjtObj.mjOBJ_ACTUATOR, name)
        if actuator < 0:
            raise KeyError(f"unknown actuator {name!r}")
        return actuator

    def joint_adr(self, name: str) -> int:
        joint = self._object_id(mujoco.mjtObj.mjOBJ_JOINT, name)
        if joint < 0:
            raise KeyError(f"unknown joint {name!r}")
        return int(self.model.jnt_qposadr[joint])

    def joint_value(self, name: str) -> float:
        return float(self.data.qpos[self.joint_adr(name)])

    def require_actuators(self, names: list[str]):
        missing = [name for name in names if name not in self.actuators]
        if missing:
            raise ValueError(f"scene is missing actuators: {missing}")

    # -- stepping -----------------------------------------------------
    def set_ctrl(self, controls: dict[str, float]):
        for name, value in controls.items():
            self.data.ctrl[self.actuator_id(name)] = float(value)

    def record(self):
        self.trajectory["time"].append(float(self.data.time))
        self.trajectory["qpos"].append(self.data.qpos.copy())
        self.trajectory["qvel"].append(self.data.qvel.copy())
        self.trajectory["ctrl"].append(self.data.ctrl.copy())
        pose = self.tool_pose()
        self.trajectory["tool_pos"].append(np.asarray(pose["position"], dtype=float))
        self.trajectory["tool_mat"].append(np.asarray(pose["matrix"], dtype=float))

    def step(self, count: int = 1, record: bool = True):
        for _ in range(max(0, int(count))):
            mujoco.mj_step(self.model, self.data)
            if record:
                self.record()

    def move(self, controls: dict[str, float], steps: int = 400):
        """Set actuator targets and step a fixed number of times (deterministic)."""
        self.set_ctrl(controls)
        self.step(steps)
        return self.tool_pose()

    def animate(self, controls_sequence: list[tuple[dict[str, float], int]]):
        for controls, steps in controls_sequence:
            self.set_ctrl(controls)
            self.step(steps)
        return self.tool_pose()

    def hold(self, steps: int = 80):
        self.step(steps)
        return self.tool_pose()

    def home(self, steps: int = 300):
        return self.move({"gantry_x": 0.35, "gantry_y": 0.0, "gantry_z": 0.02}, steps=steps)

    # -- observations -------------------------------------------------
    def tool_pose(self) -> dict:
        if self.site_id < 0:
            return {"position": [0.0, 0.0, 0.0], "matrix": np.eye(3).tolist()}
        position = [float(value) for value in self.data.site_xpos[self.site_id]]
        matrix = self.data.site_xmat[self.site_id].reshape(3, 3)
        return {"position": position, "matrix": [[float(v) for v in row] for row in matrix]}

    def state_hash(self) -> str:
        digest = hashlib.sha256()
        digest.update(np.asarray(self.data.qpos, dtype=np.float64).tobytes())
        digest.update(np.asarray(self.data.qvel, dtype=np.float64).tobytes())
        return digest.hexdigest()

    def render(self, camera_name: str) -> np.ndarray:
        if not self.render_enabled:
            raise RuntimeError("rendering is disabled for this Sim")
        camera_id = self._object_id(mujoco.mjtObj.mjOBJ_CAMERA, camera_name)
        if camera_id < 0:
            raise KeyError(f"unknown camera {camera_name!r}")
        if self.renderer is None:
            self.renderer = mujoco.Renderer(self.model, height=self.size[1], width=self.size[0])
        self.renderer.update_scene(self.data, camera=camera_id)
        return np.asarray(self.renderer.render()).copy()

    def save_trajectory(self, path: Path, extra: dict | None = None):
        path = Path(path)
        arrays = {}
        for key, values in self.trajectory.items():
            arrays[key] = np.stack(values) if values else np.empty((0,))
        if extra:
            for key, value in extra.items():
                arrays[key] = np.asarray(value)
        np.savez_compressed(path, **arrays)

    def trajectory_hash(self) -> str:
        digest = hashlib.sha256()
        for key in ("time", "qpos", "qvel", "ctrl", "tool_pos", "tool_mat"):
            values = self.trajectory[key]
            if values:
                digest.update(np.asarray(values, dtype=np.float64).tobytes())
        return digest.hexdigest()

    def close(self):
        if self.renderer is not None:
            self.renderer.close()
            self.renderer = None
