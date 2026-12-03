"""Bundle the original AFE release with reviewer-only replay evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile

from replay import FIELDS, ROOT, TASK_INFO, package, read


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("server_evidence", type=Path)
    parser.add_argument("model_evidence", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    for task in ("dilution", *FIELDS):
        task_root = package(task)
        meta = tomllib.loads((task_root / "task.toml").read_text(encoding="utf-8"))["task"]
        version = meta["version"]
        slug = {"dilution": "serial-dilution-pipetting", "multiwell": "multiwell-bio",
                "microscopy": "microscopy-defect-scan", "xrd": "xrd-powder",
                "fixed_reaction": "fixed-reaction"}[task]
        release = ROOT / "dist" / f"afe-{slug}-v{version}{'-submission' if task=='dilution' else ''}.zip"
        result = args.destination / f"{task}-iteration-review.zip"
        prefix = "supplementary/agent_iteration/"
        runs = []
        src = args.server_evidence / task
        with ZipFile(release) as original, ZipFile(result, "w", compression=ZIP_DEFLATED) as bundle:
            for info in original.infolist():
                bundle.writestr(info, original.read(info))
            bundle.write(Path(__file__).with_name("verify_evidence.py"), prefix + "verify_evidence.py")
            for path in sorted((args.model_evidence / task).glob("model-*/*")):
                bundle.write(path, prefix + str(path.relative_to(args.model_evidence / task)).replace("\\", "/"))
            for case in sorted(p for p in src.iterdir() if p.is_dir() and (p / "input.json").exists()):
                for path in sorted(case.rglob("*")):
                    if path.is_file():
                        bundle.write(path, prefix + path.relative_to(src).as_posix())
                for output in sorted(case.glob("*/logs/afe_result.json")):
                    attempt = output.parents[1]
                    runs.append({"path": attempt.relative_to(src).as_posix(), "score": read(output)["score"]})
            manifest = {"task": task, "version": version, "source_archive": release.name,
                        "source_sha256": hashlib.sha256(release.read_bytes()).hexdigest(),
                        "score_sha256": hashlib.sha256(original.read("task_package/tests/score.py")).hexdigest(),
                        "snapshot_env": None if task == "dilution" else TASK_INFO[task]["snapshot_env"],
                        "runs": runs}
            bundle.writestr(prefix + "index.json", json.dumps(manifest, indent=2))
        print(result.name, len(runs), flush=True)


if __name__ == "__main__":
    main()
