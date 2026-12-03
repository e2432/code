"""Replay the frozen 500-uL reference against a perfect-state mass-balance control."""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "task_package"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def true_state_margin(protocol, error, seed):
    """All eight accepted commands are pinned. Mix, reporting and retries add no liquid."""
    volumes = {row["name"]: 0.0 for row in protocol["targets"]}
    for row in protocol["targets"]:
        target = row["name"]
        for source in (row["sample_source"], "diluent"):
            amount = 500 + protocol["simulation"]["transfer_systematic_bias_ul"]
            amount += error(seed, protocol["simulation"], "transfer", source, target, 0)
            volumes[target] += amount
            if source in volumes:
                volumes[source] -= amount
    return min(protocol["transfer_tolerance_ul"] - abs(volumes[row["name"]] - row["final_volume_ul"])
               for row in protocol["targets"])


def holdout_compliant(protocol, error, seed):
    # Independent balance using the reference's fixed commands and all three observations.
    stock = protocol["stock"]
    volume = {"stock": stock["volume_ul"], "diluent": protocol["diluent"]["volume_ul"]}
    solute = {"stock": stock["volume_ul"] * stock["concentration_um"], "diluent": 0.}
    for row in protocol["targets"]:
        dest = row["name"]
        volume[dest] = solute[dest] = 0.
        for src in (row["sample_source"], "diluent"):
            amount = 500 + protocol["simulation"]["transfer_systematic_bias_ul"] + error(seed, protocol["simulation"], "transfer", src, dest, 0)
            carried = amount * solute[src] / volume[src]
            volume[src] -= amount
            solute[src] -= carried
            volume[dest] += amount
            solute[dest] += carried
    for row in protocol["targets"]:
        name = row["name"]
        v = volume[name]
        n = protocol["required_measurement_repeats"]
        mean = sum(v + error(seed, protocol["simulation"], "measurement", name, i) for i in range(n)) / n
        c = row["concentration_um"]
        if abs(v - row["final_volume_ul"]) > protocol["transfer_tolerance_ul"]:
            return False
        if any(abs(solute[name] / denom - c) / c > protocol["concentration_tolerance_fraction"] for denom in (v, mean)):
            return False
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--all", action="store_true", help="include all 256 development seeds")
    parser.add_argument("--holdout", action="store_true", help="64 disjoint seeds, fixed before observing scores")
    args = parser.parse_args()
    if args.all and args.holdout:
        parser.error("select one seed set")
    reference = load_module("reference", ROOT / "validation/local_test/agent.py")
    feedback = load_module("feedback", PACKAGE / "environment/tools/feedback.py")
    verifier = load_module("verifier", PACKAGE / "tests/score.py")
    protocol = json.loads(verifier.PROTOCOL.read_bytes())
    instance = next(row for row in protocol["instances"] if row["id"] == "default")
    prior = json.loads((ROOT / "validation/sn02-2026-12-03/nominal-flow.json").read_bytes())
    os.environ["AFE_INSTANCE_ID"] = "default"

    def call_feedback(work, state, action, pin):
        saved = sys.argv
        sys.argv = ["feedback", "--protocol", str(work / "input/protocol.json"), "--state", str(state),
                    "--action", str(action), "--instance-id", pin]
        try:
            with contextlib.redirect_stdout(io.StringIO()) as result:
                feedback.main()
            return json.loads(result.getvalue())
        finally:
            sys.argv = saved

    reference.call_feedback = call_feedback
    rows = []
    indices = range(64) if args.holdout else ([-1, *range(256)] if args.all else [-1, 211, 255])
    namespace = "e1e7-docking-holdout-v1" if args.holdout else "sn02-nominal-flow-v1"
    for index in indices:
        seed = 20261125 if index == -1 else int.from_bytes(
            hashlib.sha256(f"{namespace}/{index}".encode()).digest()[:8], "big")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "input").mkdir()
            (work / "output").mkdir()
            shutil.copyfile(PACKAGE / "environment/input/protocol.json", work / "input/protocol.json")
            instance["seed"] = feedback.PRIVATE_INSTANCE_CONFIG["default"]["seed"] = seed
            verifier.PROTOCOL = work / "private.json"
            verifier.PROTOCOL.write_text(json.dumps(protocol))
            verifier.PROTOCOL_SHA256 = verifier.canonical_protocol_hash(verifier.PROTOCOL.read_bytes())
            verifier.WORKDIR = work
            verifier.SUBMISSION = work / "output/submission.json"
            verifier.RESULT = work / "logs/afe_result.json"
            verifier.REWARD = work / "logs/reward.json"
            sys.argv = ["reference", str(work)]
            with contextlib.redirect_stdout(io.StringIO()):
                reference.main()
                verifier.main()
            result = json.loads(verifier.RESULT.read_bytes())
            raw = result["raw"]
            fixed_margin = true_state_margin(protocol, verifier.clipped_error, seed)
            assert abs(raw["worst_tube_margin_ul"] - fixed_margin) < 1e-9
            expected = 0 if index in (211, 255) else 100
            if args.holdout:
                expected = 100 if holdout_compliant(protocol, verifier.clipped_error, seed) else 0
            assert result["status"] == "evaluated" and result["score"] == expected, (index, result)
            assert json.loads(verifier.REWARD.read_bytes())["reward"] == int(expected == 100)
            if not args.holdout:
                assert raw["base_score"] == (88.8213 if index == -1 else prior["rows"][index]["nominal_base"])
            rows.append({"index": index, "seed": seed, "metrics": raw["metrics"], "score": expected, "base": raw["base_score"],
                         "worst_tube_margin_ul": raw["worst_tube_margin_ul"], "O_fixed_margin_ul": fixed_margin,
                         "recovery_success_rate": raw["recovery_success_rate"], "penalties": raw["penalties"]})
    args.output.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    print(f"{len(rows)} verifier runs, {sum(r['score'] == 100 for r in rows)} full scores")


if __name__ == "__main__":
    main()
