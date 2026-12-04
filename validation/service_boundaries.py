"""Measure deterministic decision boundaries with the science package and public reference code.

Usage: python validation/service_boundaries.py NEW_RUN_DIRECTORY
Run from the validation venv used for e1e7_services.py.
"""
import argparse
import hashlib
import itertools
import json
import subprocess
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

from e1e7_services import public_protocol, run, service_server
from importlib.util import module_from_spec, spec_from_file_location


def load_file(path):
    spec = spec_from_file_location("boundary_component", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def measure(directory):
    result = {}
    for task in ("multiwell", "fixed_reaction", "xrd"):
        protocol = json.loads(public_protocol(task).read_bytes())
        bridge = import_module(f"afe_sim.tasks.{task}.bridge").Bridge
        plan = bridge.reference_plan(SimpleNamespace(protocol=protocol))
        rows = []
        def episode(config):
            folder = directory / f"{task}-{len(rows):04d}"
            summary = run(task, folder, plan, config, protocol)
            verdict = json.loads((folder / "afe_result.json").read_bytes())
            if verdict["status"] != "evaluated":
                raise RuntimeError((config, verdict))
            return summary, verdict, json.loads((folder / "output/submission.json").read_bytes())

        if task == "multiwell":
            levels = [i / 2 for i in range(160, 241)]
            ids = list(protocol["unknowns"])
            for start in range(0, len(levels), len(ids)):
                batch = levels[start:start + len(ids)]
                concentrations = dict(zip(ids, batch + [100] * (len(ids) - len(batch))))
                _, verdict, sub = episode({"expected_outcome": "completed", "unknowns": concentrations})
                assert verdict["score"] == 100
                reports = {item["sample_id"]: item for item in sub["report"]["unknowns"]}
                for sid, level in zip(ids, batch):
                    item = reports[sid]
                    rows.append([level, item["estimated_um"], item["category"], verdict["raw"]["curve"]["rms"]])
        elif task == "fixed_reaction":
            # Decimal masses at both nominal endpoints and one microgram on either side.
            masses = sorted(set(range(850000, 1030001, 5000)) | {920919,920920,920921,1021019,1021020,1021021})
            for micrograms in masses:
                mass = micrograms / 1000000
                # Keep the normal completion objective fixed. Read its batch outcome separately from score.
                _, verdict, sub = episode({"expected_outcome": "reaction_passed", "retained_mass_g": mass})
                raw = verdict["raw"]
                rows.append([mass, raw["retained_yield_fraction"], sub["result"], verdict["score"],
                             raw["constant_mass_delta_g"], raw["checkpoint"]])
        else:
            library = protocol["reference_peak_table"]
            for phase, peaks in library.items():
                for tick in range(101):
                    delta = tick / 100
                    _, verdict, sub = episode({"phase": phase, "expected_outcome": "phase_identified",
                                               "peaks": [p + delta for p in peaks]})
                    rows.append([phase, delta, sub["phase"], len(verdict["raw"]["matched_peaks_deg"]),
                                 verdict["score"], verdict["raw"]["peak_residuals_deg"]])
            matcher = load_file(public_protocol(task).parents[2] / "tests/score.py").joint_peaks
            result["xrd_overlaps"] = [[a,b,len(matcher(pa,pa,pb,protocol["peak_tolerance_deg"]))]
                                      for (a,pa),(b,pb) in itertools.combinations(library.items(), 2)]
        result[task] = rows

    # Counterfactual pixel replacement at the detector input. Keep the positive truth index fixed.
    render = load_file(service_server("microscopy")).render_pixels
    bridge = import_module("afe_sim.tasks.microscopy.bridge").Bridge
    tile = "T12"
    index = 29
    baseline = render(12, tile, [])
    marked = render(12, tile, [{"tile_id": tile, "pixel_index": index}])
    result["microscopy"] = []
    for level in range(95, 225):
        pixels = baseline.copy() if level == 95 else marked.copy()
        if level != 95:
            pixels[index] = level
        frame = {"pixels": pixels, "frame_id": "test-frame", "image_sha256": hashlib.sha256(bytes(pixels)).hexdigest()}
        ctx = SimpleNamespace(instance="default", ledger=[{"type": "acquire", "service": frame}])
        report = bridge.build_submission(ctx, {})
        result["microscopy"].append([level if level != 95 else None, [d["pixel_index"] for d in report["detections"]]])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    out = parser.parse_args().directory.resolve()
    out.mkdir(parents=True, exist_ok=False)
    results = measure(out)
    results["source_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    (out / "points.json").write_text(json.dumps(results, separators=(",", ":")) + "\n")
