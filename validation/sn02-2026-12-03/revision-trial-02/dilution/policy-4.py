def decide(packet):
    import copy
    import re

    original = packet.get("draft", {})
    draft = copy.deepcopy(original)
    history = packet.get("history", [])

    def action_of(entry):
        return entry.get("action") or {}

    def response_of(entry):
        return entry.get("response") or {}

    def ok(entry):
        return response_of(entry).get("status") in {"ok", "completed", "success"}

    successful = [entry for entry in history if ok(entry)]
    failed = [entry for entry in history
              if response_of(entry).get("status") == "failed"]

    calibrated = any(action_of(e).get("type") == "calibrate" for e in successful)
    finished = any(action_of(e).get("type") == "finish" for e in successful)
    reported = any(action_of(e).get("type") in {"report", "quality_report"}
                   for e in successful)

    transfers = {}
    transfer_positions = {}
    mixes = {}
    measurements = {}

    for pos, entry in enumerate(history):
        if not ok(entry):
            continue
        action = action_of(entry)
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
        positions = transfer_positions.get(dest, [])
        if len(actions) >= 2 and len(positions) >= 2:
            second = positions[1]
            if any(pos > second for pos, _ in mixes.get(dest, [])):
                prepared.add(dest)

    progress = draft.get("progress_steps", [])
    preparation_targets = {
        str(row.get("id"))[8:]
        for row in progress
        if isinstance(row, dict) and str(row.get("id", "")).startswith("prepare_")
    }
    if not preparation_targets:
        preparation_targets = set(prepared)

    target_ready = bool(preparation_targets) and all(
        len(measurements.get(target, [])) >= 3
        for target in preparation_targets
    )
    blank_ready = any(
        "blank" in target.lower() and len(values) >= 3
        for target, values in measurements.items()
    )
    standard_ready = any(
        "standard" in target.lower() and len(values) >= 3
        for target, values in measurements.items()
    )
    repeated = target_ready and blank_ready and standard_ready

    completed = set()
    for row in progress:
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

    pause_failures = [
        entry for entry in failed
        if response_of(entry).get("pause_required") is True
        or response_of(entry).get("reason") == "insufficient_source_volume"
    ]

    if pause_failures:
        entry = pause_failures[-1]
        action = action_of(entry)
        response = response_of(entry)
        semantic = response.get("semantic_step") or {}

        failed_action_id = (
            response.get("last_failed_action_id")
            or response.get("action_id")
            or action.get("action_id")
        )
        failed_step = (
            semantic.get("id")
            or action.get("step_id")
            or "failed_step"
        )
        reason = response.get("reason") or "failed_action"
        checkpoint = (
            response.get("last_safe_checkpoint")
            or "before_" + str(failed_step)
        )

        pause = dict(draft.get("pause") or {})
        pause.update({
            "type": "pause",
            "reason": reason,
            "last_failed_action_id": failed_action_id,
            "last_safe_checkpoint": checkpoint,
        })

        if not pause.get("action_id"):
            numbers = []
            for item in history:
                for value in (
                    action_of(item).get("action_id"),
                    response_of(item).get("action_id"),
                ):
                    match = re.search(r"(\d+)", str(value or ""))
                    if match:
                        numbers.append(int(match.group(1)))
            pause["action_id"] = "a{:03d}-pause".format(max(numbers + [-1]) + 1)

        event = dict(draft.get("pause_event") or {})
        event.update({
            "action_id": pause["action_id"],
            "status": "paused",
            "reason": reason,
            "last_failed_action_id": failed_action_id,
            "last_safe_checkpoint": checkpoint,
        })
        if reason == "insufficient_source_volume":
            event["outcome"] = "safe_pause_expected"

        draft["pause"] = pause
        draft["pause_event"] = event

    rows = []
    seen = set()
    for row in progress:
        rid = str(row.get("id") if isinstance(row, dict) else row)
        if rid in completed and rid not in seen:
            seen.add(rid)
            item = dict(row) if isinstance(row, dict) else {"id": rid}
            item["status"] = "completed"
            rows.append(item)
    draft["progress_steps"] = rows

    return {key: draft.get(key) for key in original}
