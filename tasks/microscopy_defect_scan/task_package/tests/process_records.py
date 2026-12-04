"""Validate the submitted progress, run state and ordered event records."""
import json


def check_records(output, pin, actions):
    try:
        progress = json.loads((output / "progress.json").read_bytes())
        run = json.loads((output / "run_state.json").read_bytes())
        events = [json.loads(line) for line in (output / "events.jsonl").read_text().splitlines()]
        expected = [(row["action_id"], row["type"]) for row in actions]
        if [(row["action_id"], row.get("type", row.get("event"))) for row in events] != expected:
            return False
        if run.get("instance_id") != pin or run.get("status") != "completed" or progress.get("instance_id") != pin:
            return False
        if "steps" in progress:
            return [step["id"] for step in progress["steps"]] == [aid for aid, _ in expected]
        return progress.get("status") == "completed" and set(progress["completed_steps"]) == {kind for _, kind in expected}
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        return False
