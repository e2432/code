import json
import os
from pathlib import Path

source = Path(os.environ.get("READER_STATE_PATH", "/reader_snapshot/session.json"))
if not source.exists():
    raise SystemExit("reader state is unavailable")
state = json.loads(source.read_text(encoding="utf-8"))
state["export_schema"] = "multiwell-reader-state-1"
Path("/reader_snapshot/exported_session.json").write_text(
    json.dumps(state, ensure_ascii=False, sort_keys=True), encoding="utf-8"
)
print(json.dumps({"status": "exported", "path": "/reader_snapshot/exported_session.json"}))

