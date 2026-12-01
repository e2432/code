"""Reference-policy helpers for the four alpha tasks."""

from __future__ import annotations

import json
import math
from pathlib import Path

from .constants import public_protocol


def load_protocol(task: str) -> dict:
    return json.loads(public_protocol(task).read_text(encoding="utf-8"))


def actions_from_snapshot(snapshot: dict) -> list[dict]:
    actions = []
    for item in snapshot.get("actions", []):
        actions.append({
            "type": item.get("type"),
            "action_id": item.get("action_id"),
            "step_id": item.get("step_id"),
        })
    return actions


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


def detect_peaks(intensities: list[float], start: float = 10.0, end: float = 70.0,
                 threshold: float = 0.3, count: int = 3) -> list[float]:
    values = [float(value) for value in intensities]
    if not values:
        return []
    step = (end - start) / (len(values) - 1)
    candidates = []
    for index in range(1, len(values) - 1):
        if values[index] >= threshold and values[index] >= values[index - 1] and values[index] >= values[index + 1]:
            angle = start + index * step
            candidates.append((values[index], angle))
    candidates.sort(reverse=True)
    selected = sorted(angle for _, angle in candidates[:count])
    return [round(angle, 3) for angle in selected]


def match_phase(peaks: list[float], reference_table: dict, tolerance: float = 0.15) -> tuple[str | None, int]:
    best_phase = None
    best_matches = -1
    for phase in sorted(reference_table):
        references = reference_table[phase]
        matches = sum(1 for peak in peaks if any(abs(peak - ref) <= tolerance for ref in references))
        if matches > best_matches:
            best_phase = phase
            best_matches = matches
    return best_phase, best_matches
