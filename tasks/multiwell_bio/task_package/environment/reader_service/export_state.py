import json
import os
from pathlib import Path

source = Path(os.environ.get("READER_STATE_PATH", "/reader_snapshot/session.json"))
if not source.exists():
    raise SystemExit("reader state is unavailable")
state = json.loads(source.read_text(encoding="utf-8"))
state["export_schema"] = "multiwell-reader-state-1"
private_path = Path("/reader_snapshot/verifier_session.json")
private_path.write_text(json.dumps(state, ensure_ascii=False, sort_keys=True), encoding="utf-8")
public = {
    "export_schema": "multiwell-reader-public-1",
    "instance_id": state.get("instance_id"),
    "position": state.get("position"),
    "read_count": state.get("read_count", 0),
    "tip_count": state.get("tip_count", 0),
    "incubation_s": state.get("incubation_s", 0),
    "plate_mixed": state.get("plate_mixed", False),
    "actions": state.get("actions", []),
    "readings": state.get("readings", []),
}
Path("/reader_snapshot/exported_session.json").write_text(
    json.dumps(public, ensure_ascii=False, sort_keys=True), encoding="utf-8"
)
print(json.dumps({"status": "exported", "path": "/reader_snapshot/exported_session.json", "verifier_path": str(private_path)}))

