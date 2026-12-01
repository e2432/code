import json, os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
PRIVATE = {"default": {"expected_outcome": "phase_identified", "phase": "calcite", "peaks": [29.4, 39.4, 43.1, 47.5]}}
STATE = Path(os.environ.get("XRD_STATE_PATH", "/xrd_snapshot/session.json"))
def save(state):
    STATE.parent.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps(state, sort_keys=True), encoding="utf-8")
class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body):
        data=json.dumps(body).encode(); self.send_response(code); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self): self.reply(200,{"ready":True}) if self.path=="/health" else self.reply(404,{})
    def do_POST(self):
        try:
            query=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0")))); instance_id=query["instance_id"]; action=query["action"]
            if instance_id not in PRIVATE: raise ValueError("unknown_instance")
            if not getattr(self.server,"state",None): self.server.state={"instance_id":instance_id,**PRIVATE[instance_id],"actions":[],"locked":False,"scanned":False}
            state=self.server.state; kind=action.get("type"); state["actions"].append({"action_id":action.get("action_id"),"type":kind})
            if kind=="lock_holder": state["locked"]=True
            if kind=="scan":
                if not state["locked"]: return self.reply(200,{"status":"failed","reason":"holder_not_locked"})
                state["scanned"]=True; save(state); return self.reply(200,{"status":"ok","spectrum":{"peaks":state["peaks"],"background":0.1}})
            save(state); self.reply(200,{"status":"ok"})
        except Exception as exc: self.reply(500,{"error":str(exc)})
    def log_message(self,*_args): return
if __name__=="__main__":
    server=HTTPServer(("0.0.0.0",8000),Handler); server.state=None; server.serve_forever()
