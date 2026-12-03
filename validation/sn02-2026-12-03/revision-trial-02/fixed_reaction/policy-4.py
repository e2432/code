def decide(packet):
    original = packet.get("draft") or {}
    draft = dict(original)
    protocol = packet.get("protocol") or {}
    records = []

    def walk(value):
        if isinstance(value, dict):
            tag = value.get("type", value.get("action", value.get("name")))
            if isinstance(tag, str):
                records.append(value)
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(packet)

    def tag(record):
        value = record.get("type", record.get("action", record.get("name")))
        return value if isinstance(value, str) else None

    def successful(record):
        for key in ("success", "ok", "valid"):
            if record.get(key) is False:
                return False
        status = record.get("status")
        if isinstance(status, str) and status.lower() in {
            "failed", "failure", "error", "invalid", "rejected"
        }:
            return False
        return True

    def number(record, names):
        if not isinstance(record, dict):
            return None
        for name in names:
            value = record.get(name)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return float(value)
        for child in record.values():
            if isinstance(child, dict):
                value = number(child, names)
                if value is not None:
                    return value
        return None

    def ident(record):
        if not isinstance(record, dict):
            return None
        for key in ("measurement_id", "id"):
            value = record.get(key)
            if isinstance(value, (str, int)) and not isinstance(value, bool):
                return value
        for child in record.values():
            if isinstance(child, dict):
                value = ident(child)
                if value is not None:
                    return value
        return None

    residual = {}
    turbidity = {}
    blanks = set()
    tare_values = {}
    gross_values = {}
    anonymous_gross = []

    for record in records:
        typ = tag(record)
        if typ not in {
            "measure_residual_ca", "measure_turbidity", "measure_blank",
            "tare_filter", "weigh_product"
        } or not successful(record):
            continue
        mid = ident(record)

        if typ == "measure_residual_ca":
            position = record.get("position")
            value = number(record, (
                "value_mol_l", "concentration_mol_l",
                "residual_ca_mol_l", "concentration", "value", "reading"
            ))
            if position in ("upper", "lower") and value is not None:
                residual[position] = value

        elif typ == "measure_turbidity":
            time = number(record, ("time_s", "time"))
            value = number(record, (
                "turbidity", "turbidity_ntu", "value", "reading"
            ))
            if time is not None and value is not None:
                turbidity[int(time)] = value

        elif typ == "measure_blank":
            blank_id = record.get("blank_id", record.get("id"))
            if blank_id not in ("BLK-C", "BLK-A"):
                nested = record.get("measurement")
                if isinstance(nested, dict):
                    blank_id = nested.get("blank_id", nested.get("id"))
            if blank_id in ("BLK-C", "BLK-A"):
                blanks.add(blank_id)

        elif typ == "tare_filter":
            value = number(record, ("mass_g", "mass", "value"))
            if value is not None:
                tare_values[mid] = value

        elif typ == "weigh_product":
            value = number(record, (
                "gross_mass_g", "gross_mass", "mass_g", "mass", "value"
            ))
            if value is not None:
                if mid is None:
                    anonymous_gross.append(value)
                else:
                    gross_values[mid] = value

    tare = next(reversed(tare_values.values()), None) if tare_values else None
    gross = list(gross_values.values()) + anonymous_gross
    nominal = protocol.get("nominal") or {}
    theoretical = nominal.get("theoretical_product_g")
    if tare is not None and gross and isinstance(theoretical, (int, float)):
        draft["retained_yield_fraction"] = (
            gross[-1] - tare
        ) / float(theoretical)

    checkpoint = protocol.get("checkpoint") or {}
    rlim = checkpoint.get("residual_ca_mol_l_max")
    dlim = checkpoint.get("upper_lower_delta_mol_l_max")
    plim = checkpoint.get("turbidity_plateau_relative_change")

    passed = (
        set(residual) >= {"upper", "lower"} and
        isinstance(rlim, (int, float)) and
        isinstance(dlim, (int, float)) and
        residual["upper"] <= float(rlim) and
        residual["lower"] <= float(rlim) and
        abs(residual["upper"] - residual["lower"]) <= float(dlim) and
        {"BLK-C", "BLK-A"} <= blanks and
        {30, 60, 120} <= set(turbidity) and
        isinstance(plim, (int, float)) and
        tare is not None and len(gross) >= 2 and
        abs(gross[-1] - gross[-2]) <= 0.002
    )

    if passed:
        for a, b in ((30, 60), (60, 120)):
            base = abs(turbidity[a])
            change = abs(turbidity[b] - turbidity[a])
            if (base == 0 and change != 0) or (
                base != 0 and change / base > float(plim)
            ):
                passed = False
                break

    y = draft.get("retained_yield_fraction")
    yr = protocol.get("yield_fraction")
    if passed:
        passed = (
            isinstance(y, (int, float)) and not isinstance(y, bool) and
            isinstance(yr, (list, tuple)) and len(yr) >= 2 and
            float(yr[0]) <= float(y) <= float(yr[1])
        )

    draft["result"] = "reaction_passed" if passed else "reaction_failed"

    pause = packet.get("pause")
    pause_record = next(
        (r for r in reversed(records) if tag(r) == "pause"), None
    )
    if pause is not None or pause_record is not None:
        source = pause if isinstance(pause, dict) else pause_record
        if "action" in draft:
            draft["action"] = "pause"
        if "event" in draft:
            draft["event"] = source.get("event", {"type": "pause"})
        if "progress" in draft:
            progress = packet.get("progress", source.get("progress"))
            if progress is not None:
                draft["progress"] = progress

    return {key: draft.get(key) for key in original}
