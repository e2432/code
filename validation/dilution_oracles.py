"""Counterfactual volume control on the same development seeds as v0.5.4."""
import argparse
import hashlib
import json
from pathlib import Path

from dilution_tolerance import PACKAGE, ROOT, load_module


def command(policy, desired, disturbance):
    if policy == "fixed":
        return 500.0
    if policy == "clair":
        desired -= disturbance
    return max(495.0, min(505.0, desired))


def simulate(policy, protocol, disturbance):
    volumes = {}
    solute = {}
    commands = []
    for target in protocol["targets"]:
        dest, source = target["name"], target["sample_source"]
        # Leave 500 uL in the upstream tube. The first stock draw is nominal.
        desired = volumes[source] - 500.0 if source in volumes else 500.0
        noise = disturbance(source, dest)
        sample_command = command(policy, desired, noise)
        sample = sample_command + noise
        concentration = solute[source] / volumes[source] if source in volumes else protocol["stock"]["concentration_um"]
        if source in volumes:
            volumes[source] -= sample
            solute[source] -= concentration * sample
        noise = disturbance("diluent", dest)
        diluent_command = command(policy, 1000.0 - sample, noise)
        volumes[dest] = sample + diluent_command + noise
        solute[dest] = sample * concentration
        commands.extend([sample_command, diluent_command])
    errors = [abs(volumes[t["name"]] - t["final_volume_ul"]) for t in protocol["targets"]]
    fractions = [abs(solute[t["name"]] / volumes[t["name"]] / t["concentration_um"] - 1)
                 for t in protocol["targets"]]
    return {"worst_tube_margin_ul": 5.0 - max(errors), "worst_true_concentration_error_fraction": max(fractions),
            "within_physical_limits": max(errors) <= 5.0 and max(fractions) <= 0.01,
            "commands_ul": commands}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    scorer = load_module("verifier", PACKAGE / "tests/score.py")
    protocol = json.loads(scorer.PROTOCOL.read_bytes())
    development = json.loads((ROOT / "validation/sn02-2026-12-03/v054-dilution-seeds.json").read_bytes())
    rows = []
    for record in development:
        index = record["index"]
        if index == -1:
            continue
        seed = int.from_bytes(hashlib.sha256(f"sn02-nominal-flow-v1/{index}".encode()).digest()[:8], "big")
        simulation = protocol["simulation"]

        def disturbance(source, dest):
            return simulation["transfer_systematic_bias_ul"] + scorer.clipped_error(
                seed, simulation, "transfer", source, dest, 0)

        row = {p: simulate(p, protocol, disturbance) for p in ("fixed", "flex", "clair")}
        assert abs(row["fixed"]["worst_tube_margin_ul"] - record["worst_tube_margin_ul"]) < 1e-9
        rows.append({"index": index, **row})
    args.output.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
