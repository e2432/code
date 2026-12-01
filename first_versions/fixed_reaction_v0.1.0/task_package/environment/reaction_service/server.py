import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PRIVATE = {"default": {"expected_outcome": "reaction_passed"}}
STATE = Path(os.environ.get("REACTION_STATE_PATH", "/reaction_snapshot/session.json"))
THEORETICAL_PRODUCT_G = 1.001


def save(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, sort_keys=True), encoding="utf-8")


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
            if instance_id not in PRIVATE:
                raise ValueError("unknown_instance")
            if not getattr(self.server, "state", None):
                self.server.state = {
                    "instance_id": instance_id,
                    **PRIVATE[instance_id],
                    "actions": [],
                    "requests": [],
                    "turbidity": [],
                    "residual_ca": [],
                    "blank_measurements": [],
                    "product_masses": [],
                    "filtered": False,
                    "dry": False,
                    "stir_s": 0,
                }
            state = self.server.state
            kind = action.get("type")
            action_id = action.get("action_id")
            request = {"request_index": len(state["requests"]), "action_id": action_id, "type": kind, "status": "accepted", "counted": True}
            state["requests"].append(request)
            state["actions"].append(request)
            if len([item for item in state["actions"] if item.get("counted")]) > 100:
                request.update({"status": "rejected", "counted": False, "error_code": "max_actions_exceeded"})
                save(state)
                return self.reply(200, {"status": "failed", "reason": "max_actions_exceeded", "action_id": action_id})
            if kind == "measure_blank":
                blank_id = action.get("blank_id")
                if blank_id not in {"BLK-C", "BLK-A"}:
                    request.update({"status": "rejected", "counted": False, "error_code": "unknown_blank"})
                    save(state)
                    return self.reply(200, {"status": "failed", "reason": "unknown_blank", "action_id": action_id})
                value = 0.0
                state["blank_measurements"].append({"blank_id": blank_id, "value": value, "action_id": action_id})
                save(state)
                return self.reply(200, {"status": "ok", "action_id": action_id, "blank_id": blank_id, "value": value})
            if kind == "measure_residual_ca":
                position = action.get("position")
                value = 0.001 if position == "upper" else 0.0011 if position == "lower" else None
                if value is None:
                    request.update({"status": "rejected", "counted": False, "error_code": "unknown_position"})
                    save(state)
                    return self.reply(200, {"status": "failed", "reason": "unknown_position", "action_id": action_id})
                state["residual_ca"].append({"position": position, "value": value, "action_id": action_id})
                save(state)
                return self.reply(200, {"status": "ok", "action_id": action_id, "position": position, "value": value})
            if kind == "measure_turbidity":
                value = 1.0
                state["turbidity"].append({"time_s": action.get("time_s"), "value": value, "action_id": action_id})
                save(state)
                return self.reply(200, {"status": "ok", "action_id": action_id, "value": value})
            if kind == "stir":
                state["stir_s"] += int(action.get("seconds", 0))
            if kind == "filter":
                state["filtered"] = True
            if kind == "dry":
                state["dry"] = True
            if kind == "weigh_product":
                mass = 0.981
                state["product_masses"].append({"mass_g": mass, "action_id": action_id})
                save(state)
                return self.reply(200, {"status": "ok", "action_id": action_id, "mass_g": mass})
            save(state)
            self.reply(200, {"status": "ok", "action_id": action_id})
        except Exception as exc:
            self.reply(500, {"error": str(exc)})

    def log_message(self, *_args):
        return


if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", 8000), Handler)
    server.state = None
    server.serve_forever()
