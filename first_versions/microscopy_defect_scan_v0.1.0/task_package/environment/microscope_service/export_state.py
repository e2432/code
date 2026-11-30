import json, os
from pathlib import Path

source = Path(os.environ.get("MICROSCOPE_STATE_PATH", "/microscope_snapshot/session.json"))
if not source.exists():
    raise SystemExit("microscope state unavailable")
state = json.loads(source.read_text())
state["export_schema"] = "microscope-state-1"
Path("/microscope_snapshot/exported_session.json").write_text(json.dumps(state, sort_keys=True))
