import json
import os
import math
from decimal import Decimal
from secrets import SystemRandom
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PRIVATE = {
    "default": {"expected_outcome": "reaction_passed", "retained_mass_g": 0.981},
    "sample_b": {"expected_outcome": "postprocess_failed", "retained_mass_g": 0.850},
}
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
            pinned = os.environ.get("AFE_INSTANCE_ID")
            if pinned and instance_id != pinned:
                return self.reply(409, {"error": "instance_mismatch"})
            if pinned and pinned.startswith("blind-") and pinned not in PRIVATE:
                rng = SystemRandom()
                mass = rng.uniform(0.83,1.015)
                PRIVATE[pinned] = {"retained_mass_g":mass,"expected_outcome":"reaction_passed" if 0.92 <= mass/1.001 <= 1.02 else "postprocess_failed"}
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
                    "tares": [],
                    "measured_reagents": [],
                    "charge_ml": {},
                    "positions": [],
                    "filtered": False,
                    "dry": False,
                    "stir_s": 0,
                }
            state = self.server.state
            if instance_id != state["instance_id"]:
                return self.reply(409, {"error": "instance_mismatch"})
            kind = action.get("type")
            action_id = action.get("action_id")
            request = {"request_index": len(state["requests"]), "action_id": action_id, "type": kind, "status": "accepted", "counted": True}
            state["requests"].append(request)
            state["actions"].append(request)
            if len(state["requests"]) > 100:
                request.update({"status": "rejected", "counted": False, "error_code": "max_actions_exceeded"})
                save(state)
                return self.reply(200, {"status": "failed", "reason": "max_actions_exceeded", "action_id": action_id})
            def reject(reason):
                request.update(status="rejected", counted=False, error_code=reason)
                save(state)
                return self.reply(200, {"status":"failed","reason":reason,"action_id":action_id})

            if state.get("finished"):
                return reject("session_finished")
            allowed = {"observe","measure_reagent","dispense","stir","sample_aliquot","filter_aliquot",
                       "measure_blank","measure_residual_ca","measure_turbidity","tare_filter","filter",
                       "wash","dry","weigh_product","pause","finish"}
            if kind not in allowed:
                return reject("unknown_action")
            if state["filtered"] and kind not in {"observe","wash","dry","weigh_product","pause","finish"}:
                return reject("postprocessing_started")
            if state["product_masses"] and kind in {"wash","dry"}:
                state["weigh_since_drying"] = 0
            reagents = {"CaCl2", "Na2CO3"}
            if kind == "measure_reagent" or kind == "dispense":
                reagent = action.get("reagent")
                if reagent not in reagents or state["stir_s"]:
                    return reject("invalid_reagent_or_stage")
                request["reagent"] = reagent
                if kind == "measure_reagent":
                    state["measured_reagents"].append(reagent)
                    save(state)
                    return self.reply(200, {"status":"ok","reagent":reagent,"concentration_mol_l":0.2})
                volume = action.get("volume_ml")
                if (reagent not in state["measured_reagents"] or reagent in state["charge_ml"]
                        or type(volume) not in (int,float) or not math.isfinite(volume) or not 0 < volume <= 50):
                    return reject("invalid_charge")
                state["charge_ml"][reagent] = volume
                request["volume_ml"] = volume
            elif kind == "stir" and set(state["charge_ml"]) != reagents:
                return reject("incomplete_charge")
            elif kind == "sample_aliquot":
                if state["stir_s"] < 120 or action.get("position") not in ("upper","lower"):
                    return reject("sample_not_ready")
                request["position"] = action["position"]
                state["positions"].append(action["position"])
            elif kind == "filter_aliquot":
                if set(state["positions"]) != {"upper","lower"}:
                    return reject("samples_missing")
                state["aliquot_filtered"] = True
            elif kind in ("measure_residual_ca","measure_turbidity") and not state.get("aliquot_filtered"):
                return reject("aliquot_not_ready")
            elif kind == "tare_filter" and state["filtered"]:
                return reject("filter_already_loaded")
            elif kind == "filter" and (not state["tares"] or {r["position"] for r in state["residual_ca"]} != {"upper","lower"} or [r["time_s"] for r in state["turbidity"]] != [30,60,120] or {r["blank_id"] for r in state["blank_measurements"]} != {"BLK-A","BLK-C"}):
                return reject("postprocess_not_ready")
            elif kind == "wash":
                if not state["filtered"]:
                    return reject("filter_before_wash")
                state["washed"] = True
                state["dry"] = False
            elif kind == "dry" and not state.get("washed"):
                return reject("wash_before_dry")
            elif kind == "weigh_product" and not state["dry"]:
                return reject("dry_before_weigh")
            elif kind == "finish":
                if state.get("weigh_since_drying", 0) < 2 or not state["dry"]:
                    return reject("weigh_before_finish")
                state["finished"] = True

            def measure(collection, fields):
                record = dict(fields, action_id=action_id, measurement_id=f"m-{len(state['requests'])}")
                state[collection].append(record)
                request["measurement_id"] = record["measurement_id"]
                for field in ("time_s", "position", "blank_id"):
                    if field in fields:
                        request[field] = fields[field]
                save(state)
                return self.reply(200, dict(record, status="ok"))

            if kind == "measure_blank":
                blank_id = action.get("blank_id")
                if blank_id not in {"BLK-C", "BLK-A"}:
                    request.update({"status": "rejected", "counted": False, "error_code": "unknown_blank"})
                    save(state)
                    return self.reply(200, {"status": "failed", "reason": "unknown_blank", "action_id": action_id})
                value = 0.0
                return measure("blank_measurements", {"blank_id": blank_id, "value": value})
            if kind == "measure_residual_ca":
                position = action.get("position")
                value = 0.001 if position == "upper" else 0.0011 if position == "lower" else None
                if value is None:
                    request.update({"status": "rejected", "counted": False, "error_code": "unknown_position"})
                    save(state)
                    return self.reply(200, {"status": "failed", "reason": "unknown_position", "action_id": action_id})
                return measure("residual_ca", {"position": position, "value": value})
            if kind == "measure_turbidity":
                value = 1.0
                return measure("turbidity", {"time_s": action.get("time_s"), "value": value})
            if kind == "stir":
                seconds = action.get("seconds")
                if type(seconds) is not int or seconds <= 0:
                    request.update(status="rejected", counted=False, error_code="invalid_stir_duration")
                    save(state)
                    return self.reply(200, {"status": "failed", "reason": "invalid_stir_duration"})
                request["seconds"] = seconds
                state["stir_s"] += seconds
            if kind == "filter":
                state["filtered"] = True
            if kind == "dry":
                state["dry"] = True
            if kind == "tare_filter":
                return measure("tares", {"mass_g": 0.125})
            if kind == "weigh_product":
                state["weigh_since_drying"] = state.get("weigh_since_drying", 0) + 1
                limiting_volume = Decimal(str(min(state["charge_ml"].values())))
                mass = Decimal(str(state["retained_mass_g"])) * limiting_volume / Decimal("50")
                return measure("product_masses", {"gross_mass_g": float(Decimal("0.125")+mass), "mass_g": float(mass)})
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
