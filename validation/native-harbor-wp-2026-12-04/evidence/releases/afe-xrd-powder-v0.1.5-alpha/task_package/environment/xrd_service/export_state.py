import json, os
from pathlib import Path
source=Path(os.environ.get("XRD_STATE_PATH","/xrd_snapshot/session.json"))
if not source.exists(): raise SystemExit("xrd state unavailable")
state=json.loads(source.read_text()); state["export_schema"]="xrd-state-1"
private_path = Path("/xrd_snapshot/verifier_session.json")
private_path.write_text(json.dumps(state, sort_keys=True))
public = {
    "export_schema": "xrd-public-1",
    "instance_id": state.get("instance_id"),
    "actions": state.get("actions", []),
    "locked": state.get("locked", False),
    "scanned": state.get("scanned", False),
    "scans": state.get("scans", []),
}
Path("/xrd_snapshot/exported_session.json").write_text(json.dumps(public,sort_keys=True))
print(json.dumps({"status":"exported","path":"/xrd_snapshot/exported_session.json","verifier_path":str(private_path)}))
