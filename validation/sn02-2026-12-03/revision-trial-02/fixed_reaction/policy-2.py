def decide(packet):
    original = packet.get("draft", {})
    draft = dict(original)
    protocol = packet.get("protocol") or {}
    records = []

    def collect(x):
        if isinstance(x, dict):
            if isinstance(x.get("type"), str):
                records.append(x)
            for v in x.values():
                collect(v)
        elif isinstance(x, list):
            for v in x:
                collect(v)

    collect(packet)

    def successful(r):
        if r.get("success") is False:
            return False
        s = r.get("status")
        return s not in {"failed", "failure", "error", "invalid", "rejected"}

    def mid(r):
        v = r.get("measurement_id")
        return v if isinstance(v, (str, int)) and not isinstance(v, bool) else None

    def find_num(r, names):
        for n in names:
            v = r.get(n)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return float(v)
        for v in r.values():
            if isinstance(v, dict):
                z = find_num(v, names)
                if z is not None:
                    return z
        return None

    seen = set()
    residual = {}
    turbidity = {}
    blanks = set()
    tare = None
    gross = []

    for r in records:
        if not successful(r):
            continue
        ident = mid(r)
        if ident is None or ident in seen:
            continue
        seen.add(ident)
        typ = r.get("type")

        if typ == "measure_residual_ca":
            pos = r.get("position")
            val = find_num(r, (
                "value_mol_l", "concentration_mol_l",
                "residual_ca_mol_l", "concentration", "value"
            ))
            if pos in ("upper", "lower") and val is not None:
                residual[pos] = val

        elif typ == "measure_turbidity":
            t = find_num(r, ("time_s", "time"))
            val = find_num(r, ("turbidity", "value", "reading"))
            if t is not None and val is not None:
                turbidity[int(t)] = val

        elif typ == "measure_blank":
            bid = r.get("blank_id") or r.get("id")
            if bid in ("BLK-C", "BLK-A"):
                blanks.add(bid)

        elif typ == "tare_filter":
            val = find_num(r, ("mass_g", "mass", "value"))
            if val is not None:
                tare = val

        elif typ == "weigh_product":
            val = find_num(r, (
                "gross_mass_g", "gross_mass", "mass_g", "mass", "value"
            ))
            if val is not None:
                gross.append(val)

    nominal = protocol.get("nominal") or {}
    theo = float(nominal.get("theoretical_product_g", 1.001))
    if tare is not None and gross:
        draft["retained_yield_fraction"] = (gross[-1] - tare) / theo

    cp = protocol.get("checkpoint") or {}
    passed = (
        "upper" in residual and
        "lower" in residual and
        residual["upper"] <= float(cp.get("residual_ca_mol_l_max", 0.002)) and
        abs(residual["upper"] - residual["lower"]) <=
        float(cp.get("upper_lower_delta_mol_l_max", 0.0005)) and
        {"BLK-C", "BLK-A"} <= blanks and
        all(t in turbidity for t in (30, 60, 120)) and
        (abs(turbidity[60]) == 0 or
         abs(turbidity[120] - turbidity[60]) / abs(turbidity[60]) <=
         float(cp.get("turbidity_plateau_relative_change", 0.05))) and
        tare is not None and
        len(gross) >= 2 and
        abs(gross[-1] - gross[-2]) <= 0.002
    )

    y = draft.get("retained_yield_fraction")
    yr = protocol.get("yield_fraction", [0.92, 1.02])
    passed = passed and isinstance(y, (int, float)) and not isinstance(y, bool) and \
        float(yr[0]) <= float(y) <= float(yr[1])
    draft["result"] = "reaction_passed" if passed else "reaction_failed"

    pause = packet.get("pause")
    pause_record = next((r for r in reversed(records) if r.get("type") == "pause"), None)
    if pause is not None or pause_record is not None:
        if "action" in draft:
            draft["action"] = "pause"
        if "event" in draft:
            draft["event"] = (
                (pause.get("event") if isinstance(pause, dict) else None)
                or pause_record
                or {"type": "pause"}
            )
        if "progress" in draft:
            progress = packet.get("progress")
            if progress is None and isinstance(pause, dict):
                progress = pause.get("progress")
            draft["progress"] = progress if progress is not None else draft["progress"]

    return {k: draft.get(k) for k in original}
