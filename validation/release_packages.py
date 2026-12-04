"""Build or statically verify AFE ZIP files using committed Git blobs. Python 3.11+."""
import argparse
import hashlib
import io
import json
import subprocess
import tomllib
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
LEGACY_PREFIX = {
    "serial-dilution-pipetting": "",
    "multiwell-bio": "first_versions/multiwell_bio_v0.1.0/",
    "microscopy-defect-scan": "first_versions/microscopy_defect_scan_v0.1.0/",
    "xrd-powder": "first_versions/xrd_powder_v0.1.0/",
    "fixed-reaction": "first_versions/fixed_reaction_v0.1.0/",
}
PACKAGES = {
    "serial-dilution-pipetting": "tasks/serial_dilution/",
    "multiwell-bio": "tasks/multiwell_bio/",
    "microscopy-defect-scan": "tasks/microscopy_defect_scan/",
    "xrd-powder": "tasks/xrd_powder/",
    "fixed-reaction": "tasks/fixed_reaction/",
}
EXTRA = ("docs/VALIDATION_SUMMARY.md", "docs/sources.md", "docs/服务器验证回传数据清单.md")
MATERIALS = "补充材料"
INFO = MATERIALS + "/BUILD_INFO.json"


def git(*args, data=None):
    return subprocess.run(["git", *args], cwd=ROOT, input=data, stdout=subprocess.PIPE,
                          check=True).stdout


def package_files(commit, prefix):
    slug = next(name for name, directory in PACKAGES.items() if directory == prefix)
    if not git("ls-tree", commit, "--", prefix.rstrip("/")):
        prefix = LEGACY_PREFIX[slug]
    paths = [prefix + "task_package", prefix + MATERIALS, *(EXTRA if slug == "serial-dilution-pipetting" else [])]
    entries = []
    for entry in git("ls-tree", "-rz", commit, "--", *paths).split(b"\0"):
        if not entry:
            continue
        header, raw_path = entry.split(b"\t", 1)
        mode, kind, oid = header.split()
        if mode not in (b"100644", b"100755") or kind != b"blob":
            raise ValueError(f"Unexpected entry: {raw_path!r}")
        path = raw_path.decode()
        name = MATERIALS + "/" + Path(path).name if path in EXTRA else path.removeprefix(prefix)
        entries.append((name, int(mode, 8), oid))
    stream = io.BytesIO(git("cat-file", "--batch", data=b"".join(oid + b"\n" for _, _, oid in entries)))
    files = {}
    for name, mode, oid in entries:
        object_id, kind, size = stream.readline().split()
        if (object_id, kind) != (oid, b"blob"):
            raise ValueError(f"Missing source blob for {name}")
        files[name] = (mode, stream.read(int(size)))
        if stream.read(1) != b"\n":
            raise ValueError("Truncated Git batch response")
    return files


def metadata(commit, version, files):
    date = datetime.fromtimestamp(int(git("show", "-s", "--format=%ct", commit)), timezone.utc)
    result = {"commit": commit, "version": version, "built_at": date.isoformat(),
              "timestamp_basis": "source_commit_utc"}
    for field, path in [("score", "tests/score.py"), ("fixture", "tests/fixtures/valid_submission.json")]:
        result[field + "_sha256"] = hashlib.sha256(files["task_package/" + path][1]).hexdigest()
    return date, (json.dumps(result, indent=2) + "\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="write archives using HEAD")
    parser.add_argument("--package", choices=PACKAGES, help="limit to a single package")
    parser.add_argument("--list-archives", action="store_true", help="print active archive paths in release order")
    args = parser.parse_args()
    head = git("rev-parse", "HEAD").decode().strip()
    for slug, prefix in PACKAGES.items():
        if args.package and slug != args.package:
            continue
        files = package_files(head, prefix)
        version = tomllib.loads(files["task_package/task.toml"][1].decode())["task"]["version"]
        suffix = "-submission" if slug == "serial-dilution-pipetting" else ""
        archive = DIST / f"afe-{slug}-v{version}{suffix}.zip"
        if args.list_archives:
            print(archive)
            continue
        if args.build:
            date, info = metadata(head, version, files)
            with zipfile.ZipFile(archive.with_suffix(".tmp"), "w") as bundle:
                for name, (mode, data) in sorted({**files, INFO: (0o100644, info)}.items()):
                    entry = zipfile.ZipInfo(name, date.timetuple()[:6])
                    entry.create_system = 3
                    entry.external_attr = mode << 16
                    bundle.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
            archive.with_suffix(".tmp").replace(archive)
        with zipfile.ZipFile(archive) as bundle:
            commit = json.loads(bundle.read(INFO))["commit"]
            git("merge-base", "--is-ancestor", commit, head)
            if package_files(commit, prefix) != files:
                raise ValueError(f"Source drift in {archive.name}")
            _, info = metadata(commit, version, files)
            expected = {**files, INFO: (0o100644, info)}
            if sorted(bundle.namelist()) != sorted(expected):
                raise ValueError(f"Unexpected file list in {archive.name}")
            for item in bundle.infolist():
                mode, data = expected[item.filename]
                if bundle.read(item) != data or item.external_attr >> 16 != mode:
                    raise ValueError(f"Archive mismatch: {archive.name}/{item.filename}")
        print(f"{archive.name}: verified against {commit[:12]}")


if __name__ == "__main__":
    main()
