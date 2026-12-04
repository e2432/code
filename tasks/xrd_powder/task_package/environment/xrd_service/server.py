import hashlib
import json
import os
from secrets import SystemRandom
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PRIVATE = {
    "default": {"expected_outcome": "phase_identified", "phase": "calcite", "peaks": [29.4, 39.4, 43.1, 47.5]},
    "sample_b": {"expected_outcome": "phase_identified", "phase": "quartz", "peaks": [20.9, 26.6, 36.5, 50.1]},
}
STATE = Path(os.environ.get("XRD_STATE_PATH", "/xrd_snapshot/session.json"))
PREPARATION_ORDER = ["weigh", "grind", "sieve", "load_holder", "level", "inspect_mount", "lock_holder", "scan"]


def save(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, sort_keys=True), encoding="utf-8")


def synthetic_spectrum(peaks):
    # Inclusive public 10–70 degree grid, with a 0.02 degree step.
    points = 3001
    values = []
    for index in range(points):
        angle = 10.0 + index * (60.0 / (points - 1))
        intensity = 0.02
        for peak in peaks:
            distance = (angle - peak) / 0.18
            intensity += 0.9 * (2.718281828 ** (-(distance * distance)))
        values.append(round(min(1.0, intensity), 6))
    return values


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(200, {"ready": True}) if self.path == "/health" else self.reply(404, {})

    def do_POST(self):
        try:
            query = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
            instance_id, action = query["instance_id"], query["action"]
            pinned = os.environ.get("AFE_INSTANCE_ID")
            if pinned and instance_id != pinned:
                return self.reply(409, {"error": "instance_mismatch"})
            if pinned and pinned.startswith("blind-") and pinned not in PRIVATE:
                rng = SystemRandom()
                sample = rng.choice([PRIVATE["default"],PRIVATE["sample_b"], {"phase":"aragonite","peaks":[26.2,27.2,33.1,45.9]}, {"phase":"halite","peaks":[27.3,31.7,45.5,56.5]}])
                shift = rng.uniform(-0.06,0.06)
                PRIVATE[pinned] = {"phase":sample["phase"],"expected_outcome":"phase_identified","peaks":[peak+shift for peak in sample["peaks"]]}
            if instance_id not in PRIVATE:
                raise ValueError("unknown_instance")
            if not getattr(self.server, "state", None):
                self.server.state = {
                    "instance_id": instance_id,
                    **PRIVATE[instance_id],
                    "actions": [],
                    "requests": [],
                    "locked": False,
                    "scanned": False,
                    "prep_index": 0,
                    "tip_count": 0,
                    "grind_count": 0,
                    "scan_count": 0,
                    "scans": [],
                }
            state = self.server.state
            if instance_id != state["instance_id"]:
                return self.reply(409, {"error": "instance_mismatch"})
            kind = action.get("type")
            action_id = action.get("action_id")
            request = {"request_index": len(state["requests"]), "action_id": action_id, "type": kind, "status": "accepted", "counted": True}
            state["requests"].append(request)
            state["actions"].append(request)

            if len(state["requests"]) > 80:
                request.update({"status": "rejected", "counted": False, "error_code": "max_actions_exceeded"})
                save(state)
                return self.reply(200, {"status": "failed", "reason": "max_actions_exceeded", "action_id": action_id})

            reason = None
            if state.get("finished"):
                reason = "session_finished"
            elif kind == "finish" and not state["scanned"]:
                reason = "scan_before_finish"
            elif kind not in PREPARATION_ORDER + ["observe","finish","pick_tip"]:
                reason = "unknown_action"
            if reason:
                request.update(status="rejected", counted=False, error_code=reason)
                save(state)
                return self.reply(200, {"status":"failed","reason":reason,"action_id":action_id})
            if kind == "finish":
                state["finished"] = True
            if kind == "observe":
                save(state)
                return self.reply(200, {"status": "ok", "action_id": action_id})

            if kind == "pick_tip":
                state["tip_count"] += 1
                if state["tip_count"] > 4:
                    request.update({"status": "rejected", "counted": False, "error_code": "tip_budget_exhausted"})
                    save(state)
                    return self.reply(200, {"status": "failed", "reason": "tip_budget_exhausted", "action_id": action_id})

            expected = PREPARATION_ORDER[state["prep_index"]] if state["prep_index"] < len(PREPARATION_ORDER) else None
            if kind in PREPARATION_ORDER and kind != expected:
                request.update({"status": "rejected", "counted": False, "error_code": "preparation_order"})
                save(state)
                return self.reply(200, {"status": "failed", "reason": "preparation_order", "action_id": action_id})

            if kind == "grind":
                state["grind_count"] += 1
                if state["grind_count"] > 3:
                    request.update({"status": "rejected", "counted": False, "error_code": "grind_budget_exhausted"})
                    save(state)
                    return self.reply(200, {"status": "failed", "reason": "grind_budget_exhausted", "action_id": action_id})
            if kind == "scan":
                if state["scan_count"] >= 1:
                    request.update({"status": "rejected", "counted": False, "error_code": "scan_budget_exhausted"})
                    save(state)
                    return self.reply(200, {"status": "failed", "reason": "scan_budget_exhausted", "action_id": action_id})
                state["scan_count"] += 1
                state["scanned"] = True
                scan_id = "scan-" + str(state["scan_count"])
                intensities = synthetic_spectrum(state["peaks"])
                spectrum_sha256 = hashlib.sha256(json.dumps(intensities, separators=(",", ":")).encode()).hexdigest()
                state["scans"].append({"scan_id": scan_id, "spectrum_sha256": spectrum_sha256, "intensities": intensities, "action_id": action_id})
                save(state)
                return self.reply(200, {"status": "ok", "action_id": action_id, "scan_id": scan_id, "spectrum_sha256": spectrum_sha256, "intensities": intensities})
            if kind in PREPARATION_ORDER:
                state["prep_index"] += 1
                if kind == "lock_holder":
                    state["locked"] = True
            save(state)
            self.reply(200, {"status": "ok", "action_id": action_id, "locked": state["locked"], "scanned": state["scanned"]})
        except Exception as exc:
            self.reply(500, {"error": str(exc)})

    def log_message(self, *_args):
        return


if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", 8000), Handler)
    server.state = None
    server.serve_forever()
