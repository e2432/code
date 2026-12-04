import json, os
from pathlib import Path

source = Path(os.environ.get("MICROSCOPE_STATE_PATH", "/microscope_snapshot/session.json"))
if not source.exists():
    raise SystemExit("microscope state unavailable")
state = json.loads(source.read_text())
private_path = Path("/microscope_snapshot/verifier_session.json")
private_path.write_text(json.dumps(state, sort_keys=True))
public = {
    "export_schema": "microscope-public-1",
    "instance_id": state.get("instance_id"),
    "frames": state.get("frames", 0),
    "tiles": state.get("tiles", []),
    "controls": state.get("controls", []),
    "actions": state.get("actions", []),
    "frame_records": state.get("frame_records", []),
}
Path("/microscope_snapshot/exported_session.json").write_text(json.dumps(public, sort_keys=True))
print(json.dumps({"status": "exported", "path": "/microscope_snapshot/exported_session.json", "verifier_path": str(private_path)}))
