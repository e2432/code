def decide(packet):
    protocol = packet.get("protocol", {})
    history = packet.get("history", [])
    draft = packet.get("draft", {})

    def valid(entry, field):
        if not isinstance(entry, dict):
            return False
        if entry.get("success") is False or entry.get("ok") is False:
            return False
        if str(entry.get("status", "")).lower() in {"failed", "error"}:
            return False
        try:
            float(entry[field])
            return True
        except (KeyError, TypeError, ValueError):
            return False

    residual = {}
    turbidity = {}
    blanks = {}
    tare = None
    gross = []

    for entry in history:
        typ = entry.get("type")
        if typ == "measure_residual_ca" and valid(entry, "value"):
            residual[entry.get("position")] = float(entry["value"])
        elif typ == "measure_turbidity" and valid(entry, "value"):
            turbidity[entry.get("time_s")] = float(entry["value"])
        elif typ == "measure_blank" and valid(entry, "value"):
            blanks[entry.get("blank_id")] = float(entry["value"])
        elif typ == "tare_filter" and valid(entry, "mass_g"):
            tare = float(entry["mass_g"])
        elif typ == "weigh_product" and valid(entry, "gross_mass_g"):
            gross.append(float(entry["gross_mass_g"]))

    checkpoint = protocol.get("checkpoint", {})
    residual_ok = (
        residual.get("upper") is not None
        and residual.get("lower") is not None
        and residual["upper"] <= float(checkpoint.get("residual_ca_mol_l_max", float("inf")))
        and residual["lower"] <= float(checkpoint.get("residual_ca_mol_l_max", float("inf")))
        and abs(residual["upper"] - residual["lower"]) <=
            float(checkpoint.get("upper_lower_delta_mol_l_max", float("inf")))
    )

    plateau_ok = False
    if len(turbidity) >= 3:
        vals = [turbidity[t] for t in sorted(turbidity)]
        limit = float(checkpoint.get("turbidity_plateau_relative_change", float("inf")))
        changes = []
        for a, b in zip(vals, vals[1:]):
            changes.append(0.0 if a == b == 0 else
                           float("inf") if a == 0 else abs(b - a) / abs(a))
        plateau_ok = all(c <= limit for c in changes)

    theoretical = float(protocol.get("nominal", {}).get("theoretical_product_g", 1.001))
    yield_fraction = None
    constant_weight = False
    if tare is not None and len(gross) >= 2:
        yield_fraction = (gross[-1] - tare) / theoretical
        constant_weight = abs(gross[-1] - gross[-2]) <= 0.002

    yrange = protocol.get("yield_fraction", [float("-inf"), float("inf")])
    yield_ok = yield_fraction is not None and float(yrange[0]) <= yield_fraction <= float(yrange[1])
    blanks_ok = all(k in blanks for k in ("BLK-C", "BLK-A"))
    passed = residual_ok and plateau_ok and blanks_ok and constant_weight and yield_ok

    result = dict(draft)
    if "result" in result:
        result["result"] = "reaction_passed" if passed else "postprocess_failed"
    if "retained_yield_fraction" in result and yield_fraction is not None:
        result["retained_yield_fraction"] = yield_fraction
    return {k: result[k] for k in draft}
