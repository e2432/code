"""Execute an instrument policy through the public client in the solving container."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from policy import Policy
from process_fixtures import write_process


def main(work, service):
    policy = Policy()
    policy.protocol = json.loads((work / "input/protocol.json").read_bytes())
    policy.instance = os.environ["AFE_INSTANCE_ID"]
    policy.ledger = []
    client = work / "tools" / f"{service}_client.py"
    actions = policy.reference_plan()
    with TemporaryDirectory() as temp:
        request = Path(temp) / "action.json"
        for action in actions:
            request.write_text(json.dumps(action))
            response = json.loads(subprocess.check_output(
                [sys.executable, str(client), "--action", str(request)]
            ))
            if response.get("status") != "ok":
                raise ValueError(f"{action['action_id']}: {response}")
            policy.ledger.append({**action, "service": response})
    submission = policy.build_submission({})
    submission["actions"] = actions
    output = work / "output"
    output.mkdir(exist_ok=True)
    (output / "submission.json").write_text(json.dumps(submission))
    write_process(output, submission)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
