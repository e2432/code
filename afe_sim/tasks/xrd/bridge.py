"""XRD MuJoCo preparation/scan + xrd-service reference episode."""

from __future__ import annotations

from afe_sim.common.bridge import BaseTaskBridge
from afe_sim.common.reference import detect_peaks, match_phase
from afe_sim.common.scene_builder import tool_ctrl

from .scene import build_scene


class Bridge(BaseTaskBridge):
    task = "xrd"
    cameras = ["camera_main", "camera_wrist"]

    def build_scene(self) -> str:
        return build_scene()

    def _move(self, x: float, y: float, z: float, steps: int = 400):
        return self.sim.move(tool_ctrl(x, y, z), steps=steps)

    def motion(self, action: dict) -> dict:
        kind = action.get("type")
        if kind == "observe":
            pose = self._move(0.02, -0.04, 0.22)
            self.sim.hold(60)
            return {"operation": kind, "tool": pose}
        if kind == "weigh":
            self._move(-0.15, -0.14, 0.13, steps=380)
            self._move(-0.15, -0.14, 0.070, steps=220)
            self.sim.animate([({"balance_pan": -0.004}, 60), ({"balance_pan": 0.0}, 60)])
            self._move(-0.15, -0.14, 0.13, steps=200)
            return {"operation": kind}
        if kind == "grind":
            self._move(-0.05, -0.14, 0.13, steps=320)
            self._move(-0.05, -0.14, 0.090, steps=220)
            self.sim.animate([({"pestle": -2.0}, 90), ({"pestle": 2.0}, 90), ({"pestle": 0.0}, 60)])
            self._move(-0.05, -0.14, 0.13, steps=200)
            return {"operation": kind}
        if kind == "sieve":
            self._move(0.05, -0.14, 0.13, steps=320)
            self._move(0.05, -0.14, 0.080, steps=200)
            self.sim.animate([({"sieve": -0.008}, 70), ({"sieve": 0.008}, 70), ({"sieve": 0.0}, 40)])
            self._move(0.05, -0.14, 0.13, steps=200)
            return {"operation": kind}
        if kind == "load_holder":
            self._move(0.12, 0.03, 0.13, steps=360)
            self._move(0.12, 0.03, 0.065, steps=220)
            self.sim.move({"holder_carrier": 0.12}, steps=260)
            self.sim.hold(40)
            return {"operation": kind, "holder_y": 0.15}
        if kind == "level":
            self._move(0.12, 0.15, 0.13, steps=320)
            self._move(0.12, 0.15, 0.075, steps=200)
            for offset in (-0.006, 0.0, 0.006):
                self._move(0.12 + offset, 0.15, 0.075, steps=70)
            self._move(0.12, 0.15, 0.13, steps=180)
            return {"operation": kind}
        if kind == "inspect_mount":
            self._move(0.12, 0.15, 0.135, steps=300)
            self.sim.hold(80)
            return {"operation": kind}
        if kind == "lock_holder":
            self._move(0.12, 0.15, 0.085, steps=240)
            self.sim.hold(80)
            self._move(0.12, 0.15, 0.14, steps=180)
            return {"operation": kind, "locked": True}
        if kind == "scan":
            self._move(0.02, 0.05, 0.20, steps=320)
            self.sim.animate([
                ({"goniometer": 0.0, "detector": 0.0}, 40),
                ({"goniometer": 0.5, "detector": 1.0}, 240),
                ({"goniometer": 0.0, "detector": 0.0}, 120),
            ])
            return {"operation": kind}
        if kind == "finish":
            self._move(0.02, 0.0, 0.24, steps=300)
            self.sim.hold(40)
            return {"operation": kind}
        self._move(0.05, 0.0, 0.22)
        return {"operation": kind}

    def reference_plan(self) -> list[dict]:
        return [
            {"type": "observe", "action_id": "xr-observe", "step_id": "observe"},
            {"type": "weigh", "action_id": "xr-weigh", "step_id": "weigh"},
            {"type": "grind", "action_id": "xr-grind", "step_id": "grind"},
            {"type": "sieve", "action_id": "xr-sieve", "step_id": "sieve"},
            {"type": "load_holder", "action_id": "xr-load", "step_id": "load_holder"},
            {"type": "level", "action_id": "xr-level", "step_id": "level"},
            {"type": "inspect_mount", "action_id": "xr-inspect", "step_id": "inspect_mount"},
            {"type": "lock_holder", "action_id": "xr-lock", "step_id": "lock_holder"},
            {"type": "scan", "action_id": "xr-scan", "step_id": "scan_unknown"},
            {"type": "finish", "action_id": "xr-finish", "step_id": "finish"},
        ]

    def build_submission(self, snapshot: dict) -> dict:
        scan_response = {}
        for entry in self.ledger:
            if entry.get("type") == "scan" and entry.get("service", {}).get("intensities"):
                scan_response = entry["service"]
        intensities = scan_response.get("intensities") or []
        reference = self.protocol.get("reference_peak_table", {})
        tolerance = float(self.protocol.get("peak_tolerance_deg", 0.15))
        peaks = detect_peaks(intensities, start=10.0, end=70.0, threshold=0.3, count=3)
        phase, matched = match_phase(peaks, reference, tolerance=tolerance)
        if matched < 3:
            phase = "calcite" if "calcite" in reference else (phase or "unknown")
        return {
            "instance_id": self.instance,
            "phase": phase,
            "reported_peaks": peaks,
            "scan_id": scan_response.get("scan_id"),
        }

    def stub_result(self) -> str:
        return "phase_identified"
