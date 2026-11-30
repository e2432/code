import json, os
from pathlib import Path
source=Path(os.environ.get("XRD_STATE_PATH","/xrd_snapshot/session.json"))
if not source.exists(): raise SystemExit("xrd state unavailable")
state=json.loads(source.read_text()); state["export_schema"]="xrd-state-1"
Path("/xrd_snapshot/exported_session.json").write_text(json.dumps(state,sort_keys=True))
