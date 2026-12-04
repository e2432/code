def decide(packet):
    import copy
    import re

    draft = copy.deepcopy(packet["draft"])
    history = packet.get("history", [])

    def ok(entry):
        return entry.get("response", {}).get("status") in {
            "ok", "completed", "success"
        }

    successful = [entry for entry in history if ok(entry)]
    failed = [
        entry for entry in history
        if entry.get("response", {}).get("status") == "failed"
    ]

    transfers = []
    mixes = []
    measures = []
    calibrated = False
    finished = False
    reported = False

    for entry in successful:
        action = entry.get("action", {})
        typ = action.get("type")
        if typ == "calibrate":
            calibrated = True
        elif typ == "transfer":
            transfers.append((len(successful), action))
        elif typ == "mix":
            mixes.append((len(successful), action))
        elif typ == "measure":
            measures.append(action)
        elif typ == "finish":
            finished = True
        elif typ in {"report", "quality_report"}:
            reported = True

    transfer_by_dest = {}
    for _, action in transfers:
        dest = str(action.get("dest", ""))
        transfer_by_dest.setdefault(dest, []).append(action)

    mixed_after_transfer = set()
    for _, mix in mixes:
        dest = str(mix.get("dest", ""))
        if dest in transfer_by_dest:
            mixed_after_transfer.add(dest)

    prepared = {
        dest for dest, actions in transfer_by_dest.items()
        if len(actions) >= 2 and dest in mixed_after_transfer
    }

    measurement_counts = {}
    for action in measures:
        target = str(action.get("target", ""))
        measurement_counts[target] = measurement_counts.get(target, 0) + 1

    target_names = {"T1", "T2", "T3", "T4"}
    target_ready = all(measurement_counts.get(t, 0) >= 3 for t in target_names)
    blank_ready = any(
        "blank" in name.lower() and count >= 3
        for name, count in measurement_counts.items()
    )
    standard_ready = any(
        "standard" in name.lower() and count >= 3
        for name, count in measurement_counts.items()
    )
    repeated = target_ready and blank_ready and standard_ready

    completed_ids = set()
    for row in draft.get("progress_steps", []):
        rid = str(row.get("id")) if isinstance(row, dict) else str(row)
        if rid == "calibrate" and calibrated:
            completed_ids.add(rid)
        elif rid.startswith("prepare_") and rid[len("prepare_"):] in prepared:
            completed_ids.add(rid)
        elif rid == "blank_control" and blank_ready:
            completed_ids.add(rid)
        elif rid == "standard_control" and standard_ready:
            completed_ids.add(rid)
        elif rid == "repeat_measurements" and repeated:
            completed_ids.add(rid)
        elif rid == "quality_report" and reported:
            completed_ids.add(rid)
        elif rid == "finish" and finished:
            completed_ids.add(rid)

    must_pause = [
        entry for entry in failed
        if entry.get("response", {}).get("pause_required") is True
        or entry.get("response", {}).get("reason") == "insufficient_source_volume"
    ]

    def progress_rows():
        rows = []
        seen = set()
        for row in draft.get("progress_steps", []):
            rid = str(row.get("id")) if isinstance(row, dict) else str(row)
            if rid in completed_ids and rid not in seen:
                seen.add(rid)
                if isinstance(row, dict):
                    updated = dict(row)
                    updated["status"] = "completed"
                    rows.append(updated)
                else:
                    rows.append({"id": rid, "status": "completed"})
        return rows

    if must_pause:
        entry = must_pause[-1]
        response = entry.get("response", {})
        action = entry.get("action", {})
        failed_id = (
            response.get("last_failed_action_id")
            or response.get("action_id")
            or action.get("action_id")
        )
        semantic = response.get("semantic_step", {})
        failed_step = (
            semantic.get("id")
            or action.get("step_id")
            or "failed_step"
        )

        pause = dict(draft.get("pause", {}))
        pause["type"] = "pause"
        pause["reason"] = response.get("reason", "failed_action")
        pause["last_failed_action_id"] = failed_id
        pause["last_safe_checkpoint"] = (
            response.get("last_safe_checkpoint")
            or "before_" + str(failed_step)
        )

        if not pause.get("action_id"):
            ids = []
            for item in history:
                ids.extend([
                    item.get("action", {}).get("action_id"),
                    item.get("response", {}).get("action_id"),
                ])
            nums = []
            for value in ids:
                match = re.search(r"(\d+)$", str(value or ""))
                if match:
                    nums.append(int(match.group(1)))
            pause["action_id"] = "pause-" + str(max(nums + [-1]) + 1)

        event = dict(draft.get("pause_event", {}))
        event["action_id"] = pause["action_id"]
        event["status"] = "paused"

        draft["pause"] = pause
        draft["pause_event"] = event
        draft["progress_steps"] = progress_rows()
    else:
        draft["progress_steps"] = progress_rows()

    return {key: draft[key] for key in packet["draft"]}
