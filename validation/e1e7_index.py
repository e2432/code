"""Index the sn02 experiments described in docs/sn02-E1-E7.md, retaining raw-file digests."""
import argparse
import hashlib
import json
import statistics
import subprocess
import tomllib
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    root = parser.parse_args().run.resolve()

    def read(name):
        return json.loads((root / name).read_bytes())

    def evidence(name):
        return {"path": name, "sha256": hashlib.sha256((root / name).read_bytes()).hexdigest()}

    outputs = {}
    services = read("instruments-revised/summary.json")
    controls = read("docking-final/summary.json")
    cases = read("release-final/summary.json")
    release = {"dilution": "serial-dilution-pipetting", "multiwell": "multiwell-bio",
               "microscopy": "microscopy-defect-scan", "xrd": "xrd-powder", "fixed_reaction": "fixed-reaction"}
    for task, slug in release.items():
        def stage(n, status, test, observation, limits, *files):
            row = {"scope": test, "status": status, "observation": observation, "remaining": limits,
                   "evidence": [evidence(f) for f in files]}
            outputs[task]["stages"][f"E{n}"] = row
            folder = root / "stage-audit" / task / f"e{n}"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "result.json").write_text(json.dumps({**row, "version": version}, indent=2))
        package = root / "release-final" / slug / "release/task_package"
        version = tomllib.loads((package / "task.toml").read_text())["task"]["version"]
        outputs[task] = {"version": version, "stages": {}}
        ep = f"smoke-final/{task}/episode_000000"
        if task == "dilution":
            name = "dilution-probes/actions/task1_default_feedback_state.json"
            containers = read(name)["containers"]
            vol = sum(v["volume"] for v in containers.values()) - 5000
            sol = sum(v["solute"] for v in containers.values()) - 1650000
            ok = abs(vol) < 1e-7 and abs(sol) < 1e-6
            stage(1, "pass_scoped" if ok else "failed", "standard episode terminal volume and solute balance",
                  {"volume_residual_ul": vol, "solute_residual_uM_ul": sol}, "clean-tip standard path", name)
            holdout = read("holdout-confirmed.json")
            errors = [m["measurement_error_ul"] for row in holdout for m in row["metrics"].values()]
            stage(2, "partial", "distribution of triplicate-mean measurement errors across held-out seeds",
                  {"tube_means":len(errors),"mean_error_ul":statistics.mean(errors),"sd_ul":statistics.stdev(errors)},
                  "synthetic noise only; tubes within an episode are paired", "holdout-confirmed.json")
            stage(3, "pass_scoped", "unrounded declared tolerances vs independent mass balance and volume observations",
                  {"independent_seed_count":len(holdout), "full":sum(row["score"] == 100 for row in holdout),
                   "failures":[{"index":r["index"],"penalties":r["penalties"]} for r in holdout if r["score"] != 100]},
                  "default family, frozen 1% and 5 uL targets", "holdout-confirmed.json","dilution256.json")
            probes = "dilution-probes/probes/task1/summary.json"
            p = read(probes)
            stage(4, "pass_scoped" if not p["failed"] else "failed", "scheduled failures, retry references and retry limit",
                  {"probes_passed":p["passed"], "failures":p["failed"]}, "packaged schedules and named probes", probes)
            paths = {pin:(ep if pin == "default" else ("lowstock" if pin == "low_stock" else pin) + "/episode_000000")
                     + "/verifier/afe_result.json" for pin in ("default","low_stock","failure_t3","vision_motion","position_label_error")}
            scores = {pin:read(path)["score"] for pin,path in paths.items()}
            stage(5, "pass_scoped" if all(v == 100 for v in scores.values()) else "failed",
                  "complete each packaged fixed instance including the expected stock stop", scores,
                  "five declared deterministic schedules", *paths.values())
        else:
            s = services[task]
            refs = "instruments-revised/" + task
            stage(1, "partial", "change one operation, compare scientific observations and grade",
                  {"signals_unchanged":s["same_observations_after_intervention"],"score":s["altered_process"]["score"]},
                  {"multiwell":"mixing-to-signal response absent","microscopy":"focus-to-image response absent",
                   "xrd":"preparation order enforced; sample quality to peak shape uncalibrated",
                   "fixed_reaction":"stirring time enforced; measured mixing response absent"}[task],
                  refs+"/process-control/afe_result.json",refs+"/rep-0/afe_result.json","instruments-revised/summary.json")
            stage(2, "blocked", "three independent starts with the same sample and commands",
                  {"distinct_observation_hashes":s["distinct_observation_hashes"],"runs":len(s["repeats"])},
                  "deterministic signal generator; no stochastic instrument variation to fit",
                  *(refs+f"/rep-{i}/actions.json" for i in range(3)))
            stage(3, "partial", "frozen public report, synthetic challenge cases",
                  {"cases":len(s["holdout"]),"full":s["holdout_full_scores"]},
                  "independent noise, calibrated near-limit challenges and uncertainty for scientific thresholds pending",
                  "instruments-revised/summary.json")
            stage(4, "partial" if s["budget_probe_matches"] else "failed", "HTTP fault and budget probes",
                  {"expected":s["budget_expected"],"observed":s["budget_observed"]},
                  "release probes only; design fault schedules incomplete", refs+"/budget/actions.json")
            stage(5, "blocked", "nominal reference episode and supported limits",
                  {"nominal_score":read(ep+"/verifier/afe_result.json")["score"]},
                  {"multiwell":"reader_not_ready schedule missing","microscopy":"lamp and QC retake schedules missing",
                   "xrd":"released service allows one scan, design requires five",
                   "fixed_reaction":"2400 s cumulative clock and worst recovery schedule missing"}[task],
                  ep+"/episode.json",refs+"/budget/snapshot.json")
        rows = [r for r in cases if r["package"] == slug]
        extra = ["docking-final/summary.json","dilution-probes/probes/task1/summary.json"] if task=="dilution" else []
        stage(6, "pass_scoped" if not any(r["errors"] for r in rows) else "failed", "released score/status/reward regressions",
              {"release_cases":len(rows),"mismatches":[r["case"] for r in rows if r["errors"]],
               **({"docking_scores":[r["score"] for r in controls]} if extra else {})},
              "enumerated probes only","release-final/summary.json",*extra)
        stage(7, "partial", "isolated scoring, base container UID/network, lint and deterministic headless replay",
              {"uid":read("isolation.json")["uid"],"replay_match":read(ep+"/replay.json")["match"],
               "lint":read(f"lint/{slug}.json")},
              "native Harbor no-network job pending; public dilution configuration or unsigned service snapshots",
              "isolation.json","sif.sha256",ep+"/replay.json",f"lint/{slug}.json")
    index = {"tested_on":"sn02","source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
             "run":str(root),"packages":outputs}
    (root/"stage-audit/index.json").write_text(json.dumps(index,indent=2)+"\n")


if __name__ == "__main__":
    main()
