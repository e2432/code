def decide(packet):
    draft = packet["draft"]
    history = packet.get("history", [])
    protocol = packet.get("protocol", {})
    results = protocol.get("results", [])

    acquires = []
    detections = []
    frame_hashes = {}

    import hashlib

    for event in history:
        if event.get("type") != "acquire":
            continue
        frame_id = event.get("frame_id")
        pixels = event.get("pixels")
        if not frame_id or not isinstance(pixels, list):
            continue
        acquires.append(event)
        for index, value in enumerate(pixels):
            try:
                if int(value) >= 160:
                    detections.append({"frame_id": frame_id, "pixel_index": index})
            except (TypeError, ValueError):
                continue
        if "frame_hashes" in draft:
            try:
                frame_hashes[frame_id] = hashlib.sha256(
                    bytes(int(value) & 255 for value in pixels)
                ).hexdigest()
            except (TypeError, ValueError):
                pass

    out = dict(draft)

    if "detections" in out:
        out["detections"] = detections

    if "frame_ids" in out:
        out["frame_ids"] = [event["frame_id"] for event in acquires]

    if "frame_hashes" in out:
        out["frame_hashes"] = frame_hashes

    if "result" in out:
        paused = any(event.get("type") == "pause" for event in history)
        if paused:
            out["result"] = next(
                (value for value in results if value == "safe_stop"),
                out["result"],
            )
        elif detections:
            out["result"] = next(
                (value for value in results if value == "nonconforming"),
                out["result"],
            )
        else:
            required = protocol.get("budget", {}).get("tiles")
            complete = required is None or len(acquires) >= required
            target = "conforming" if complete else "insufficient_budget"
            out["result"] = next(
                (value for value in results if value == target),
                out["result"],
            )

    return out
