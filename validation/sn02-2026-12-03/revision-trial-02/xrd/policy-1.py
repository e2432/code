def decide(packet):
    protocol = packet.get("protocol", {})
    draft = packet.get("draft", {})
    history = packet.get("history", [])

    scan = None
    for event in reversed(history):
        if isinstance(event, dict) and event.get("type") == "scan":
            scan = event
            break

    intensities = None
    if isinstance(scan, dict):
        intensities = scan.get("intensities")
        if not isinstance(intensities, list):
            result = scan.get("result")
            if isinstance(result, dict):
                intensities = result.get("intensities")

    refs = protocol.get("reference_peak_table", {})
    lo, hi = protocol.get("scan", {}).get("two_theta_deg", [10.0, 70.0])
    step = protocol.get("scan", {}).get("step_deg", 0.02)
    tolerance = protocol.get("peak_tolerance_deg", 0.15)
    minimum = protocol.get("minimum_diagnostic_peaks", 3)

    peaks = []
    if isinstance(intensities, list) and intensities:
        vals = []
        for value in intensities:
            try:
                vals.append(float(value))
            except (TypeError, ValueError):
                vals.append(0.0)
        maximum = max(vals) if vals else 0.0
        if maximum > 1.0:
            vals = [v / maximum for v in vals]
        threshold = 0.3
        candidates = []
        for i in range(1, len(vals) - 1):
            if vals[i] >= threshold and vals[i] >= vals[i - 1] and vals[i] >= vals[i + 1]:
                candidates.append(i)
        for i in candidates:
            x = lo + i * step
            if not peaks or x - peaks[-1][0] > tolerance / 2:
                peaks.append((x, vals[i]))
            elif vals[i] > peaks[-1][1]:
                peaks[-1] = (x, vals[i])

    best_phase = None
    best_matches = []
    best_score = None
    for phase, reference in refs.items():
        if phase == "blank":
            continue
        matches = []
        used = set()
        for ref in reference if isinstance(reference, list) else []:
            options = [
                (abs(x - float(ref)), strength, j)
                for j, (x, strength) in enumerate(peaks)
                if j not in used and abs(x - float(ref)) <= tolerance
            ]
            if options:
                error, strength, j = min(options, key=lambda item: (item[0], -item[1]))
                matches.append((float(ref), error, strength))
                used.add(j)
        score = (
            len(matches),
            sum(m[2] for m in matches),
            -sum(m[1] for m in matches),
        )
        if best_score is None or score > best_score:
            best_score = score
            best_phase = phase
            best_matches = matches

    if best_score is None or best_score[0] < minimum:
        phase = "blank" if "blank" in refs else draft.get("phase")
        reported = []
    else:
        phase = best_phase
        reported = sorted(m[0] for m in best_matches)

    result = dict(draft)
    if "phase" in result:
        result["phase"] = phase
    if "reported_peaks" in result:
        result["reported_peaks"] = reported
    return result
