import hashlib
import json, os
from secrets import SystemRandom
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PRIVATE = {
    "default": {"expected_outcome": "conforming", "defects": []},
    "sample_b": {"expected_outcome": "nonconforming",
                 "defects": [{"tile_id": "T12", "pixel_index": 29}]},
}


def render_pixels(frame_number, tile_id, defects, control=None):
    """8-by-8 synthetic observation for the paired observability regression."""
    pixels = [32 + (frame_number * 17 + index * 13) % 64 for index in range(64)]
    if control == "positive":
        pixels[0] = 224
    if control:
        return pixels
    for defect in defects:
        if defect["tile_id"] == tile_id:
            pixels[defect["pixel_index"]] = 224
    return pixels

STATE = Path(os.environ.get("MICROSCOPE_STATE_PATH", "/microscope_snapshot/session.json"))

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
            pinned = os.environ.get("AFE_INSTANCE_ID")
            if pinned and instance_id != pinned:
                return self.reply(409, {"error": "instance_mismatch"})
            if pinned and pinned.startswith("blind-") and pinned not in PRIVATE:
                rng = SystemRandom()
                marks = [{"tile_id": tile, "pixel_index": rng.randrange(64)} for tile in rng.sample([f"T{i}" for i in range(1,26)],rng.randrange(4))]
                PRIVATE[pinned] = {"defects": marks,"expected_outcome": "nonconforming" if marks else "conforming"}
            if instance_id not in PRIVATE:
                raise ValueError("unknown_instance")
            if not getattr(self.server, "state", None):
                self.server.state = {"instance_id": instance_id, **PRIVATE[instance_id], "frames": 0, "tiles": [], "controls": [], "frame_records": [], "actions": [], "requests": [], "current_tile": None}
            state = self.server.state
            if state["instance_id"] != instance_id:
                return self.reply(409, {"error": "instance_mismatch"})
            kind = action.get("type")
            action_id = action.get("action_id")
            request = {"request_index": len(state["requests"]), "action_id": action_id, "type": kind, "status": "accepted", "counted": True}
            state["requests"].append(request)
            state["actions"].append(request)
            reason = None
            control = action.get("control")
            if len(state["requests"]) > 120:
                reason = "action_budget_exhausted"
            elif state.get("finished"):
                reason = "session_finished"
            elif kind not in {"observe","navigate","focus_probe","move_tile","acquire","pause","finish","safe_stop"}:
                reason = "unknown_action"
            elif kind == "move_tile" and action.get("tile_id") not in {f"T{i}" for i in range(1,26)}:
                reason = "unknown_tile"
            elif kind == "acquire" and (not state.get("focused") or not state["current_tile"]):
                reason = "focus_and_tile_required"
            elif kind == "acquire" and control not in (None,"positive","negative"):
                reason = "unknown_control"
            if reason:
                request.update(status="rejected", counted=False, error_code=reason)
                save(state)
                return self.reply(200, {"status":"failed","reason":reason})
            if kind == "focus_probe":
                state["focused"] = True
            if kind in ("finish","safe_stop"):
                state["finished"] = True
            if kind == "move_tile":
                state["current_tile"] = action.get("tile_id")
            if kind == "acquire":
                if state["frames"] >= 52:
                    request.update({"status": "rejected", "counted": False, "error_code": "frame_budget_exhausted"})
                    save(state)
                    return self.reply(200, {"status": "failed", "reason": "frame_budget_exhausted"})
                state["frames"] += 1
                frame_id = "frame-" + str(state["frames"])
                tile_id = state.get("current_tile")
                pixels = render_pixels(state["frames"], tile_id, state["defects"], control)
                image_sha256 = hashlib.sha256(bytes(pixels)).hexdigest()
                state["frame_records"].append({"frame_id": frame_id, "tile_id": tile_id, "control": action.get("control"), "image_sha256": image_sha256, "pixels": pixels, "action_id": action_id})
                if not control and tile_id and tile_id not in state["tiles"]:
                    state["tiles"].append(tile_id)
                if action.get("control"):
                    state["controls"].append(action["control"])
                save(state)
                return self.reply(200, {"status": "ok", "action_id": action_id, "frame_id": frame_id, "tile_id": tile_id, "image_sha256": image_sha256, "pixels": pixels, "control": control, "quality": {"focus": True, "saturated": False}})
            save(state)
            self.reply(200, {"status": "ok", "action_id": action_id, "frames": state["frames"], "tile_id": state.get("current_tile")})
        except Exception as exc:
            self.reply(500, {"error": str(exc)})

    def log_message(self, *_args):
        return

if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", 8000), Handler)
    server.state = None
    server.serve_forever()
