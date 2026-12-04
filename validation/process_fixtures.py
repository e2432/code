"""Write current service task's process artifacts from the test driver's public ledger."""
import json


def write_process(output, submission):
    actions = submission.get("actions", [])
    pin = submission.get("instance_id")
    run = {"status": "completed", "instance_id": pin}
    progress = {"instance_id": pin, "steps": [{"id": a["action_id"]} for a in actions]}
    events = [{"action_id": a["action_id"], "type": a["type"]} for a in actions]
    for name, value in (("run_state.json", run), ("progress.json", progress)):
        (output / name).write_text(json.dumps(value))
    (output / "events.jsonl").write_text("".join(json.dumps(row) + "\n" for row in events))
