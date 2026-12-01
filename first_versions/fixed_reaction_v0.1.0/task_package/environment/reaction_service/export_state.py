import json, os
from pathlib import Path
source=Path(os.environ.get("REACTION_STATE_PATH","/reaction_snapshot/session.json"))
if not source.exists(): raise SystemExit("reaction state unavailable")
state=json.loads(source.read_text()); state["export_schema"]="reaction-state-1"
Path("/reaction_snapshot/exported_session.json").write_text(json.dumps(state,sort_keys=True))
