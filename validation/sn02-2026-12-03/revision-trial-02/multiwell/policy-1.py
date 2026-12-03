def decide(packet):
    protocol = packet.get("protocol", {})
    draft = packet.get("draft", {})
    plate_map = protocol.get("plate_map", {})
    standard_wells = plate_map.get("standard_wells", {})
    unknown_wells = plate_map.get("unknown_wells", {})
    unknown_ids = protocol.get("unknowns", list(dict.fromkeys(unknown_wells.values())))

    candidates = []

    def scan(value):
        if isinstance(value, dict):
            if value.get("type") == "plate_read" and isinstance(value.get("readings"), (list, dict)):
                candidates.append(value.get("readings"))
            for item in value.values():
                scan(item)
        elif isinstance(value, list):
            for item in value:
                scan(item)

    scan(packet.get("history", []))
    scan(packet.get("observations", []))

    required = set(standard_wells) | set(unknown_wells)
    readings = {}
    for candidate in reversed(candidates):
        items = candidate.items() if isinstance(candidate, dict) else (
            (x.get("well_id"), x) for x in candidate if isinstance(x, dict)
        )
        current = {}
        for well, item in items:
            if isinstance(item, dict):
                signal = item.get("signal")
                saturated = item.get("saturated", False)
            else:
                signal, saturated = item, False
            if well is not None and isinstance(signal, (int, float)) and not saturated:
                current[well] = float(signal)
        if len(set(current) & required) >= len(required):
            readings = current
            break
        if not readings and current:
            readings = current

    grouped = {}
    for well, concentration in standard_wells.items():
        if well in readings:
            grouped.setdefault(float(concentration), []).append(readings[well])

    points = []
    for concentration, signals in grouped.items():
        signals.sort()
        points.append((concentration, signals[len(signals) // 2]))
    points.sort()

    if len(points) >= 2:
        n = len(points)
        sx = sum(x for x, _ in points)
        sy = sum(y for _, y in points)
        sxx = sum(x * x for x, _ in points)
        sxy = sum(x * y for x, y in points)
        den = n * sxx - sx * sx
        slope = (n * sxy - sx * sy) / den if den else 0.0
        intercept = (sy - slope * sx) / n if slope else 0.0
    else:
        slope, intercept = 1.0, 0.0

    half = float(protocol.get("indeterminate_half_width_um", 8.0))
    threshold = float(protocol.get("threshold_um", 100.0))
    results = []

    for sample_id in unknown_ids:
        signals = [
            readings[w] for w, sid in unknown_wells.items()
            if sid == sample_id and w in readings
        ]
        if signals and slope:
            signals.sort()
            signal = signals[len(signals) // 2]
            estimate = (signal - intercept) / slope
            estimate = round(estimate, 6)
            if estimate < threshold - half:
                category = "below_threshold"
            elif estimate > threshold + half:
                category = "above_threshold"
            else:
                category = "indeterminate"
        else:
            estimate = None
            category = "indeterminate"
        results.append({
            "sample_id": sample_id,
            "estimated_um": estimate,
            "category": category
        })

    return {
        "report": {"unknowns": results},
        "result": draft.get("result", "completed")
    }
