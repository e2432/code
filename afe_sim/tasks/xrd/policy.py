"""Public reference decisions for the xrd instrument."""

from afe_sim.common.reference import detect_peaks, match_phase


class Policy:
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
            phase = "unknown"
        return {
            "instance_id": self.instance,
            "phase": phase,
            "reported_peaks": peaks,
            "scan_id": scan_response.get("scan_id"),
        }
