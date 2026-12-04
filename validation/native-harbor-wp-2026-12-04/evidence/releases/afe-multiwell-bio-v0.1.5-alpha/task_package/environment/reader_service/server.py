import math
import json
import os
from secrets import SystemRandom
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PRIVATE = {
    "default": {"expected_outcome": "completed", "unknowns": {"U1": 40, "U2": 160, "U3": 160, "U4": 40, "U5": 160}},
    "sample_b": {"expected_outcome": "completed", "unknowns": {"U1": 160, "U2": 40, "U3": 40, "U4": 160, "U5": 40}},
}
PUBLIC_CONCENTRATIONS = {"A1": 0, "A2": 0, "A3": 20, "A4": 20, "A5": 40, "A6": 40,
                         "A7": 80, "A8": 80, "A9": 160, "A10": 160, "A11": 240, "A12": 240}
STATE_PATH = Path(os.environ.get("READER_STATE_PATH", "/reader_snapshot/session.json"))

def initial_state(instance_id):
    return {
        "instance_id": instance_id, "expected_outcome": PRIVATE[instance_id]["expected_outcome"],
        "unknowns": PRIVATE[instance_id]["unknowns"], "position": "workbench", "read_count": 0,
        "tip_count": 0, "incubation_s": 0, "plate_mixed": False, "actions": [], "readings": [],
        "well_volumes": {}, "sample_wells": {}, "requests": [],
    }

def save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, sort_keys=True), encoding="utf-8")

class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body):
        payload = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/health":
            self.reply(200, {"ready": True})
        else:
            self.reply(404, {})

    def do_POST(self):
        try:
            query = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
            instance_id, action = query["instance_id"], query["action"]
            pinned = os.environ.get("AFE_INSTANCE_ID")
            if pinned and instance_id != pinned:
                return self.reply(409, {"error": "instance_mismatch"})
            if pinned and pinned.startswith("blind-") and pinned not in PRIVATE:
                rng = SystemRandom()
                PRIVATE[pinned] = {"expected_outcome": "completed", "unknowns": {f"U{i}": rng.choice(range(80, 121)) for i in range(1, 6)}}
            if instance_id not in PRIVATE:
                raise ValueError("unknown_instance")
            if not getattr(self.server, "state", None):
                self.server.state = initial_state(instance_id)
            state = self.server.state
            if instance_id != state["instance_id"]:
                return self.reply(409, {"error": "instance_mismatch"})
            action_type, action_id = action.get("type"), action.get("action_id")
            if not action_id:
                raise ValueError("missing_action_id")
            if len(state["actions"]) >= 120:
                state["budget_exceeded"] = True
                save_state(state)
                return self.reply(200, {"status":"failed","reason":"action_budget_exhausted"})
            if any(a["type"] == "finish" and a["status"] == "accepted" for a in state["actions"]):
                return self.reply(200, {"status":"failed","reason":"session_finished"})
            if action_type == "dispense":
                well = action.get("well_id")
                sample = action.get("sample_id")
                volume = action.get("volume_ul")
                if (not isinstance(well, str) or not well or not isinstance(sample, str) or not sample
                        or type(volume) not in (int, float) or not math.isfinite(volume) or volume <= 0):
                    return self.reply(400, {"status": "invalid", "reason": "invalid_dispense"})
            request = {
                "request_index": len(state["requests"]),
                "action_id": action_id,
                "step_id": action.get("step_id"),
                "type": action_type,
                "status": "accepted",
                "counted": True,
            }
            state["requests"].append(request)
            state["actions"].append(request)
            def reject(reason):
                request.update(status="failed", error_code=reason)
                save_state(state)
                return self.reply(200, {"status":"failed", "reason":reason})

            if action_type == "incubate":
                seconds = action.get("seconds")
                if not state["plate_mixed"] or type(seconds) is not int or seconds <= 0:
                    return reject("invalid_incubation")
                request["seconds"] = seconds
            if action_type == "finish" and not state["read_count"]:
                return reject("read_required")
            if action_type == "plate_read" and state["position"] == "reader":
                if not state["plate_mixed"] or state["incubation_s"] < 600:
                    return reject("prepare_before_read")
            if action_type == "move_plate":
                state["position"] = action.get("destination", "reader")
            elif action_type == "pick_tip":
                state["tip_count"] += 1
            elif action_type == "dispense":
                state.update(plate_mixed=False, incubation_s=0)
                request.update(well_id=well, sample_id=sample, volume_ul=volume)
                state["well_volumes"][well] = state["well_volumes"].get(well, 0) + volume
                if action.get("sample_id"):
                    state["sample_wells"][well] = action["sample_id"]
            elif action_type == "mix_plate":
                state.update(plate_mixed=True, incubation_s=0)
            elif action_type == "incubate":
                state["incubation_s"] += float(action.get("seconds", 0))
            elif action_type == "plate_read":
                if state["position"] != "reader":
                    request.update({"status": "failed", "error_code": "plate_not_in_reader"})
                    save_state(state)
                    return self.reply(200, {"status": "failed", "reason": "plate_not_in_reader"})
                if state["read_count"] >= 2:
                    request.update({"status": "rejected", "counted": False, "error_code": "read_budget_exhausted"})
                    save_state(state)
                    return self.reply(200, {"status": "failed", "reason": "read_budget_exhausted"})
                state["read_count"] += 1
                rows = []
                for well in action.get("wells", []):
                    sample_id = state["sample_wells"].get(well, well)
                    concentration = PUBLIC_CONCENTRATIONS.get(well, state["unknowns"].get(sample_id, 0))
                    rows.append({"well_id": well, "signal": 100 + 10 * concentration, "saturated": False})
                read_id = "read-" + str(state["read_count"])
                state["readings"].append({"read_id": read_id, "readings": rows})
                request.update({"read_id": read_id})
                save_state(state)
                return self.reply(200, {"status": "ok", "read_id": read_id, "readings": rows, "action_id": action_id})
            save_state(state)
            self.reply(200, {"status": "ok", "action_id": action_id, "state": {"position": state["position"], "read_count": state["read_count"], "tip_count": state["tip_count"]}})
        except Exception as exc:
            self.reply(500, {"error": str(exc)})

    def log_message(self, *_args):
        return

if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", 8000), Handler)
    server.state = None
    server.serve_forever()

