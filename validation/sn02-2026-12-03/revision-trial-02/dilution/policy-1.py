def decide(packet):
    import copy
    import re

    draft = copy.deepcopy(packet["draft"])
    history = packet.get("history", [])

    def response_ok(item):
        return item.get("response", {}).get("status") in ("ok", "completed", "success")

    def action_id_num(value):
        m = re.search(r"(\d+)$", str(value or ""))
        return int(m.group(1)) if m else -1

    successful = [x for x in history if response_ok(x)]
    failed = [
        x for x in history
        if x.get("response", {}).get("status") == "failed"
    ]

    transfers = []
    mixes = []
    measures = []
    calibrated = False
    finished = False
    reported = False

    for item in successful:
        action = item.get("action", {})
        typ = action.get("type")
        if typ == "calibrate":
            calibrated = True
        elif typ == "transfer":
            transfers.append(action)
        elif typ == "mix":
            mixes.append(action)
        elif typ == "measure":
            measures.append(action)
        elif typ == "finish":
            finished = True
        elif typ in ("report", "quality_report"):
            reported = True

    mixed_destinations = {str(x.get("dest")) for x in mixes if x.get("dest") is not None}
    prepared_targets = {
        str(x.get("dest"))
        for x in transfers
        if x.get("dest") is not None and str(x.get("dest")) in mixed_destinations
    }

    measured_targets = {}
    for action in measures:
        target = str(action.get("target"))
        measured_targets[target] = measured_targets.get(target, 0) + 1
    repeated = bool(measured_targets) and all(n >= 3 for n in measured_targets.values())

    completed_ids = set()
    for row in draft.get("progress_steps", []):
        rid = str(row.get("id")) if isinstance(row, dict) else str(row)
        if rid == "calibrate" and calibrated:
            completed_ids.add(rid)
        elif rid.startswith("prepare_"):
            target = rid[len("prepare_"):]
            if target in prepared_targets:
                completed_ids.add(rid)
        elif rid in ("blank_control", "standard_control"):
            names = {t.lower() for t in measured_targets}
            if any(("blank" in t or "standard" in t) for t in names):
                completed_ids.add(rid)
        elif rid == "repeat_measurements" and repeated:
            completed_ids.add(rid)
        elif rid == "quality_report" and (reported or (repeated and not failed)):
            completed_ids.add(rid)
        elif rid == "finish" and finished:
            completed_ids.add(rid)

    if failed:
        failure = failed[-1]
        response = failure.get("response", {})
        action = failure.get("action", {})
        failed_id = response.get("last_failed_action_id") or action.get("action_id")
        semantic = response.get("semantic_step", {})
        failed_step = semantic.get("id") or action.get("step_id") or "failed_step"

        pause_template = draft.get("pause", {})
        pause_id = pause_template.get("action_id")
        if not pause_id:
            all_ids = [
                x.get("action", {}).get("action_id") for x in history
            ] + [x.get("response", {}).get("action_id") for x in history]
            pause_id = "pause-" + str(max([action_id_num(x) for x in all_ids] + [-1]) + 1)

        pause = dict(pause_template)
        pause.update({
            "type": "pause",
            "reason": response.get("reason", "failed_action"),
            "last_failed_action_id": failed_id,
            "last_safe_checkpoint": "before_" + str(failed_step),
            "action_id": pause_id,
        })

        rows = []
        for row in draft.get("progress_steps", []):
            rid = str(row.get("id")) if isinstance(row, dict) else str(row)
            if rid in completed_ids:
                if isinstance(row, dict):
                    updated = dict(row)
                    updated["status"] = "completed"
                    rows.append(updated)
                else:
                    rows.append({"id": rid, "status": "completed"})

        event = dict(draft.get("pause_event", {}))
        event.update({"action_id": pause_id, "status": "paused"})

        draft["pause"] = pause
        draft["progress_steps"] = rows
        draft["pause_event"] = event
    else:
        rows = []
        for row in draft.get("progress_steps", []):
            rid = str(row.get("id")) if isinstance(row, dict) else str(row)
            if rid in completed_ids:
                if isinstance(row, dict):
                    updated = dict(row)
                    updated["status"] = "completed"
                    rows.append(updated)
                else:
                    rows.append({"id": rid, "status": "completed"})
        draft["progress_steps"] = rows

    return {key: draft[key] for key in packet["draft"]}
