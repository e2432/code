"""Public numerical helpers from afe_sim/common/reference.py."""

import math


def fit_curve(readings: list[dict], standard_wells: dict) -> tuple[float, float, float] | None:
    by_well = {row.get("well_id"): float(row.get("signal", 0.0)) for row in readings}
    points = [(float(concentration), by_well[well]) for well, concentration in standard_wells.items() if well in by_well]
    if len(points) < 2:
        return None
    mean_c = sum(c for c, _ in points) / len(points)
    mean_s = sum(s for _, s in points) / len(points)
    denominator = sum((c - mean_c) ** 2 for c, _ in points)
    if not denominator:
        return None
    slope = sum((c - mean_c) * (s - mean_s) for c, s in points) / denominator
    intercept = mean_s - slope * mean_c
    residual = math.sqrt(sum((s - (intercept + slope * c)) ** 2 for c, s in points) / len(points))
    return intercept, slope, residual


def classify(estimate: float, threshold: float, half_width: float) -> str:
    if abs(estimate - threshold) <= half_width:
        return "indeterminate"
    return "above_threshold" if estimate > threshold else "below_threshold"
