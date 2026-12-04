import json, os
from pathlib import Path
source=Path(os.environ.get("REACTION_STATE_PATH","/reaction_snapshot/session.json"))
if not source.exists(): raise SystemExit("reaction state unavailable")
state=json.loads(source.read_text()); state["export_schema"]="reaction-state-1"
private_path = Path("/reaction_snapshot/verifier_session.json")
private_path.write_text(json.dumps(state, sort_keys=True))
public = {
    "export_schema": "reaction-public-1",
    "instance_id": state.get("instance_id"),
    "actions": state.get("actions", []),
    "residual_ca": state.get("residual_ca", []),
    "turbidity": state.get("turbidity", []),
    "blank_measurements": state.get("blank_measurements", []),
    "filtered": state.get("filtered", False),
    "dry": state.get("dry", False),
    "tares": state.get("tares", []),
    "product_masses": state.get("product_masses", []),
}
Path("/reaction_snapshot/exported_session.json").write_text(json.dumps(public,sort_keys=True))
print(json.dumps({"status":"exported","path":"/reaction_snapshot/exported_session.json","verifier_path":str(private_path)}))
