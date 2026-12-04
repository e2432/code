def decide(packet):
    import copy
    import re

    draft = copy.deepcopy(packet.get("draft", {}))
    history = packet.get("history", [])

    def response_of(entry):
        return entry.get("response") or {}

    def succeeded(entry):
        return response_of(entry).get("status") in {"ok", "completed", "success"}

    successful = [e for e in history if succeeded(e)]
    failed = [e for e in history if response_of(e).get("status") == "failed"]

    calibrated = any(e.get("action", {}).get("type") == "calibrate" for e in successful)
    finished = any(e.get("action", {}).get("type") == "finish" for e in successful)
    reported = any(
        e.get("action", {}).get("type") in {"report", "quality_report"}
        for e in successful
    )

    transfers = {}
    transfer_positions = {}
    mixes = {}
    measurements = {}

    for pos, entry in enumerate(history):
        if not succeeded(entry):
            continue
        action = entry.get("action", {})
        typ = action.get("type")
        if typ == "transfer":
            dest = str(action.get("dest", ""))
            transfers.setdefault(dest, []).append(action)
            transfer_positions.setdefault(dest, []).append(pos)
        elif typ == "mix":
            dest = str(action.get("dest", ""))
            mixes.setdefault(dest, []).append((pos, action))
        elif typ == "measure":
            target = str(action.get("target", ""))
            measurements.setdefault(target, []).append(action)

    prepared = set()
    for dest, actions in transfers.items():
        if len(actions) < 2:
            continue
        second_pos = transfer_positions[dest][1]
        if any(pos > second_pos for pos, _ in mixes.get(dest, [])):
            prepared.add(dest)

    target_names = {"T1", "T2", "T3", "T4"}
    target_ready = all(len(measurements.get(t, [])) >= 3 for t in target_names)
    blank_ready = any(
        "blank" in name.lower() and len(vals) >= 3
        for name, vals in measurements.items()
    )
    standard_ready = any(
        "standard" in name.lower() and len(vals) >= 3
        for name, vals in measurements.items()
    )
    repeated = target_ready and blank_ready and standard_ready

    completed = set()
    for row in draft.get("progress_steps", []):
        rid = str(row.get("id") if isinstance(row, dict) else row)
        if rid == "calibrate" and calibrated:
            completed.add(rid)
        elif rid.startswith("prepare_") and rid[8:] in prepared:
            completed.add(rid)
        elif rid == "blank_control" and blank_ready:
            completed.add(rid)
        elif rid == "standard_control" and standard_ready:
            completed.add(rid)
        elif rid == "repeat_measurements" and repeated:
            completed.add(rid)
        elif rid == "quality_report" and reported:
            completed.add(rid)
        elif rid == "finish" and finished:
            completed.add(rid)

    def progress_rows():
        rows = []
        seen = set()
        for row in draft.get("progress_steps", []):
            rid = str(row.get("id") if isinstance(row, dict) else row)
            if rid in completed and rid not in seen:
                seen.add(rid)
                if isinstance(row, dict):
                    item = dict(row)
                    item["status"] = "completed"
                    rows.append(item)
                else:
                    rows.append({"id": rid, "status": "completed"})
        return rows

    pause_failures = [
        e for e in failed
        if response_of(e).get("pause_required") is True
        or response_of(e).get("reason") == "insufficient_source_volume"
    ]

    if pause_failures:
        entry = pause_failures[-1]
        response = response_of(entry)
        action = entry.get("action", {})
        semantic = response.get("semantic_step") or {}
        failed_id = (
            response.get("last_failed_action_id")
            or response.get("action_id")
            or action.get("action_id")
        )
        failed_step = (
            semantic.get("id")
            or action.get("step_id")
            or "failed_step"
        )

        pause = dict(draft.get("pause") or {})
        pause["type"] = "pause"
        pause["reason"] = response.get("reason", "failed_action")
        pause["last_failed_action_id"] = failed_id
        pause["last_safe_checkpoint"] = (
            response.get("last_safe_checkpoint")
            or "before_" + str(failed_step)
        )

        if not pause.get("action_id"):
            numbers = []
            for item in history:
                for value in (
                    item.get("action", {}).get("action_id"),
                    item.get("response", {}).get("action_id"),
                ):
                    match = re.search(r"(\d+)", str(value or ""))
                    if match:
                        numbers.append(int(match.group(1)))
            pause["action_id"] = "a{:03d}-pause".format(max(numbers + [-1]) + 1)

        event = dict(draft.get("pause_event") or {})
        event["action_id"] = pause["action_id"]
        event["status"] = "paused"
        event["reason"] = pause["reason"]
        event["last_failed_action_id"] = failed_id

        draft["pause"] = pause
        draft["pause_event"] = event

    draft["progress_steps"] = progress_rows()
    return {key: draft[key] for key in packet.get("draft", {})}
