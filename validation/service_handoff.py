"""Replay the ZIP's declared export and default verifier file handoff in separate offline containers."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib

from qualify_service import ROOT, TASKS


def main(task):
    slug, folder = TASKS[task]
    directory = ROOT/"validation/qualified-services"/slug
    live = Path(json.loads((directory/"http.json").read_bytes())["evidence_directory"])/"reference"
    archive = Path(json.loads((directory/"offline.json").read_bytes())["evidence_directory"])
    pkg = archive/"release/task_package"
    config = tomllib.loads((pkg/"task.toml").read_text())
    private = next(x["source"] for x in config["artifacts"] if isinstance(x,dict))
    mount = str(Path(private).parent)
    service = config["verifier"]["collect"][0]["service"]
    service_dir = pkg/"environment"/(service+"_service")
    data = archive/"handoff"
    data.mkdir(exist_ok=True)
    shutil.copyfile(live/"snapshot.json",data/"session.json")
    cmd = ["apptainer","exec","--cleanenv","--containall","--net","--network","none","--no-mount","hostfs,cwd,bind-paths","--pwd","/tmp"]
    image = str(ROOT.parent/"images/python-ecr.sif")
    subprocess.run(cmd+["-B",f"{service_dir}:/service:ro","-B",f"{data}:{mount}",image,"python3","/service/export_state.py"],check=True)
    export = data/Path(private).name
    logs = data/"logs"
    logs.mkdir(exist_ok=True)
    subprocess.run(cmd+["-B",f"{export}:{private}:ro","-B",f"{pkg}/tests:/tests:ro","-B",f"{live}/output:/work/output:ro","-B",f"{logs}:/logs/verifier","--env","AFE_INSTANCE_ID=default",image,"/bin/sh","/tests/test.sh"],check=True)
    result=json.loads((logs/"afe_result.json").read_bytes())
    assert result["status"]=="evaluated" and result["score"]==100 and json.loads((logs/"reward.json").read_bytes())=={"reward":1},result
    evidence={"collected_artifact":private,"result":result,"export_sha256":hashlib.sha256(export.read_bytes()).hexdigest(),"directory":str(data)}
    (directory/"handoff.json").write_text(json.dumps(evidence,indent=2))
    print(private, result["score"])


if __name__=="__main__":
    main(sys.argv[1])
