def decide(packet):
    original = packet.get("draft") or {}
    draft = dict(original)
    protocol = packet.get("protocol") or {}
    records = []

    def collect(value):
        if isinstance(value, dict):
            if isinstance(value.get("type"), str):
                records.append(value)
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)

    collect(packet)

    def ok(record):
        if record.get("success") is False:
            return False
        return record.get("status") not in {
            "failed", "failure", "error", "invalid", "rejected"
        }

    def number(record, names):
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

    def identifier(record):
        value = record.get("measurement_id")
        if isinstance(value, (str, int)) and not isinstance(value, bool):
            return value
        for child in record.values():
            if isinstance(child, dict):
                value = identifier(child)
                if value is not None:
                    return value
        return None

    seen = set()
    residual = {}
    turbidity = {}
    blanks = set()
    tare = None
    gross = []

    for index, record in enumerate(records):
        if not ok(record):
            continue
        ident = identifier(record)
        key = ("id", ident) if ident is not None else ("record", index)
        if key in seen:
            continue
        seen.add(key)

        typ = record.get("type")

        if typ == "measure_residual_ca":
            position = record.get("position")
            value = number(record, (
                "value_mol_l", "concentration_mol_l",
                "residual_ca_mol_l", "concentration", "value"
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
            blank_id = record.get("blank_id") or record.get("id")
            if blank_id in ("BLK-C", "BLK-A"):
                blanks.add(blank_id)

        elif typ == "tare_filter":
            value = number(record, ("mass_g", "mass", "value"))
            if value is not None:
                tare = value

        elif typ == "weigh_product":
            value = number(record, (
                "gross_mass_g", "gross_mass", "mass_g", "mass", "value"
            ))
            if value is not None:
                gross.append(value)

    nominal = protocol.get("nominal") or {}
    theoretical = nominal.get("theoretical_product_g")
    if tare is not None and gross and isinstance(theoretical, (int, float)):
        draft["retained_yield_fraction"] = (gross[-1] - tare) / float(theoretical)

    checkpoint = protocol.get("checkpoint") or {}
    residual_limit = checkpoint.get("residual_ca_mol_l_max")
    delta_limit = checkpoint.get("upper_lower_delta_mol_l_max")
    plateau_limit = checkpoint.get("turbidity_plateau_relative_change")

    passed = (
        "upper" in residual and "lower" in residual and
        isinstance(residual_limit, (int, float)) and
        isinstance(delta_limit, (int, float)) and
        residual["upper"] <= float(residual_limit) and
        residual["lower"] <= float(residual_limit) and
        abs(residual["upper"] - residual["lower"]) <= float(delta_limit) and
        {"BLK-C", "BLK-A"} <= blanks and
        all(t in turbidity for t in (30, 60, 120)) and
        isinstance(plateau_limit, (int, float))
    )

    if passed:
        for earlier, later in ((30, 60), (60, 120)):
            base = abs(turbidity[earlier])
            change = abs(turbidity[later] - turbidity[earlier])
            if (change > 0 and base == 0) or (
                base != 0 and change / base > float(plateau_limit)
            ):
                passed = False
                break

    if passed:
        passed = (
            tare is not None and len(gross) >= 2 and
            abs(gross[-1] - gross[-2]) <= 0.002
        )

    yield_value = draft.get("retained_yield_fraction")
    yield_range = protocol.get("yield_fraction")
    if passed:
        passed = (
            isinstance(yield_value, (int, float)) and
            not isinstance(yield_value, bool) and
            isinstance(yield_range, (list, tuple)) and len(yield_range) >= 2 and
            float(yield_range[0]) <= float(yield_value) <= float(yield_range[1])
        )

    draft["result"] = "reaction_passed" if passed else "reaction_failed"

    pause = packet.get("pause")
    pause_record = next(
        (record for record in reversed(records) if record.get("type") == "pause"),
        None
    )
    if pause is not None or pause_record is not None:
        source = pause if isinstance(pause, dict) else pause_record
        if "action" in draft:
            draft["action"] = "pause"
        if "event" in draft:
            event = source.get("event") if isinstance(source, dict) else None
            draft["event"] = event if event is not None else {"type": "pause"}
        if "progress" in draft:
            progress = packet.get("progress")
            if progress is None and isinstance(source, dict):
                progress = source.get("progress")
            if progress is not None:
                draft["progress"] = progress

    return {key: draft.get(key) for key in original}
