"""Public numerical helpers from afe_sim/common/reference.py."""

import math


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
