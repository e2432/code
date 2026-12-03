def decide(packet):
    draft = dict(packet.get("draft", {}))
    protocol = packet.get("protocol", {})
    records = []

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("type"), str):
                records.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(packet)

    def ok(r):
        return r.get("success", r.get("status", "success")) not in (
            False, "failed", "failure", "error"
        )

    def number(r, names):
        for n in names:
            v = r.get(n)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return float(v)
        for v in r.values():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return float(v)
            if isinstance(v, dict):
                z = number(v, names)
                if z is not None:
                    return z
        return None

    residual = {}
    turbidity = {}
    blanks = set()
    tare = None
    gross = []

    for r in records:
        if not ok(r):
            continue
        typ = r.get("type")
        if typ == "measure_residual_ca":
            pos = r.get("position")
            val = number(r, ("value_mol_l", "concentration_mol_l", "residual_ca_mol_l", "value"))
            if pos in ("upper", "lower") and val is not None:
                residual[pos] = val
        elif typ == "measure_turbidity":
            t = number(r, ("time_s", "time"))
            val = number(r, ("turbidity", "value", "reading"))
            if t is not None and val is not None:
                turbidity[int(t)] = val
        elif typ == "measure_blank":
            bid = r.get("blank_id") or r.get("id")
            if bid:
                blanks.add(bid)
        elif typ == "tare_filter":
            v = number(r, ("mass_g", "value", "mass"))
            if v is not None:
                tare = v
        elif typ == "weigh_product":
            v = number(r, ("gross_mass_g", "mass_g", "gross_mass", "value", "mass"))
            if v is not None:
                gross.append(v)

    theo = float(protocol.get("nominal", {}).get("theoretical_product_g", 1.001))
    if tare is not None and gross:
        draft["retained_yield_fraction"] = (gross[-1] - tare) / theo

    passed = True
    if set(("upper", "lower")) - set(residual):
        passed = False
    else:
        cp = protocol.get("checkpoint", {})
        passed &= residual["upper"] <= float(cp.get("residual_ca_mol_l_max", 0.002))
        passed &= abs(residual["upper"] - residual["lower"]) <= float(
            cp.get("upper_lower_delta_mol_l_max", 0.0005)
        )

    if set(("BLK-C", "BLK-A")) - blanks:
        passed = False

    if 60 not in turbidity or 120 not in turbidity:
        passed = False
    else:
        limit = float(protocol.get("checkpoint", {}).get("turbidity_plateau_relative_change", 0.05))
        base = abs(turbidity[60])
        passed &= base == 0 or abs(turbidity[120] - turbidity[60]) / base <= limit

    if len(gross) < 2 or tare is None:
        passed = False
    elif abs(gross[-1] - gross[-2]) > 0.002:
        passed = False

    y = draft.get("retained_yield_fraction")
    yr = protocol.get("yield_fraction", [0.92, 1.02])
    if not isinstance(y, (int, float)) or not (float(yr[0]) <= y <= float(yr[1])):
        passed = False

    draft["result"] = "reaction_passed" if passed else "reaction_failed"

    pause = packet.get("pause")
    if pause or any(r.get("type") == "pause" for r in records):
        if isinstance(pause, dict):
            for k in draft:
                if k in pause:
                    draft[k] = pause[k]
        for k in ("action", "event", "progress"):
            if k in draft and k not in (pause or {}):
                if k == "action":
                    draft[k] = "pause"
                elif k == "event":
                    draft[k] = next((r for r in records if r.get("type") == "pause"), {"type": "pause"})
                elif k == "progress":
                    draft[k] = packet.get("progress", draft[k])

    return {k: draft.get(k) for k in packet.get("draft", {})}
