#!/usr/bin/env python3
"""Server-validation driver for the four alpha task packages.

Per package: compose config/build/up/health, minimal + probe actions, snapshot
export and hashing, permissions, isolation, fixture scoring, negative probes,
two-run determinism, F4 audit, structure check, and Harbor lint + nop trial.

Evidence is written under server_report/. Repository files are not modified;
Harbor staging copies get only AFE_INSTANCE_ID env injection.
"""

import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("AFE_CODE_ROOT", SCRIPT_DIR.parents[1]))
REPORT = Path(os.environ.get("AFE_REPORT_DIR", SCRIPT_DIR / "server_report"))
PY = Path(os.environ.get("AFE_PYTHON", sys.executable))
HARBOR = Path(os.environ.get("AFE_HARBOR", shutil.which("harbor") or "harbor"))
sys.path.insert(0, str(SCRIPT_DIR))
COMMANDS = REPORT / "commands" / "commands.txt"
COMMIT = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
COMMIT7 = COMMIT[:7]
RUNSTAMP = datetime.now().strftime("%Y%m%d%H%M%S")


def now():
    return datetime.now(timezone.utc).isoformat()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical_hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


class Runner:
    def __init__(self, pkg):
        self.pkg = pkg
        self.pkgroot = ROOT / "tasks" / pkg["dir"].removesuffix("_v0.1.0") / "task_package"
        self.out = {
            "compose": REPORT / "compose" / pkg["name"],
            "snapshots": REPORT / "snapshots" / pkg["name"],
            "permissions": REPORT / "permissions" / pkg["name"],
            "isolation": REPORT / "isolation" / pkg["name"],
            "actions": REPORT / "actions" / pkg["name"],
            "scoring": REPORT / "scoring" / pkg["name"],
            "probes": REPORT / "probes" / pkg["name"],
            "harbor": REPORT / "harbor" / pkg["name"],
        }
        for path in self.out.values():
            path.mkdir(parents=True, exist_ok=True)
        (REPORT / "commands").mkdir(parents=True, exist_ok=True)
        # every package uses a unique project to avoid cross-package collisions
        self.project = f"{pkg['base']}-{RUNSTAMP}"
        self.build_id = f"{COMMIT7}-{RUNSTAMP}"
        self.main_img = f"{pkg['base']}-main:{self.build_id}"
        self.service_img = f"{pkg['base']}-{pkg['service']}:{self.build_id}"
        self.verifier_img = f"{pkg['base']}-verifier:{self.build_id}"
        self.log_seq = 0

    def log_path(self, name):
        return self.out["compose"] / name

    def run(self, cmd, cwd=None, log=None, timeout=300, env_extra=None):
        cwd = Path(cwd or self.pkgroot)
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["AFE_BUILD_ID"] = self.build_id
        if env_extra:
            env.update(env_extra)
        started = now()
        proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        output = (proc.stdout or "") + (proc.stderr or "")
        if log:
            Path(log).write_text(output, encoding="utf-8")
        with COMMANDS.open("a", encoding="utf-8") as handle:
            handle.write(f"===== {started} =====\n")
            handle.write(f"cwd: {cwd}\n")
            handle.write("cmd:" + "".join(f" {c}" for c in cmd) + "\n")
            handle.write(f"exit: {proc.returncode}\n")
            if log:
                handle.write(f"log: {log}\n")
            handle.write("\n")
        return proc

    def compose(self, args, log=None, timeout=300, check=False):
        cmd = ["docker", "compose", "-p", self.project, "-f", "environment/docker-compose.yaml", *args]
        proc = self.run(cmd, log=log, timeout=timeout)
        if check and proc.returncode != 0:
            raise RuntimeError(f"compose command failed: {args}\n{proc.stdout}\n{proc.stderr}")
        return proc

    def wait_health(self, timeout_s=90):
        started = time.time()
        attempts = 0
        last = ""
        while time.time() - started < timeout_s:
            attempts += 1
            proc = self.compose(
                ["exec", "-T", self.pkg["service"], "python3", "-c",
                 "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health').read().decode())"],
                timeout=20,
            )
            last = (proc.stdout or "") + (proc.stderr or "")
            if proc.returncode == 0 and "ready" in proc.stdout:
                return True, attempts, last
            time.sleep(2)
        return False, attempts, last

    def send_action(self, action, env_instance="default", log_name=None):
        action_path = self.out["actions"] / "_current_action.json"
        write_json(action_path, action)
        cp = self.compose(["cp", str(action_path), "main:/work/action.json"], timeout=60)
        if cp.returncode != 0:
            return {"status": "client_error", "reason": "compose_cp_failed", "raw": cp.stdout + cp.stderr, "action": action}
        cmd = ["exec", "-T"]
        if env_instance is not None:
            cmd += ["-e", f"AFE_INSTANCE_ID={env_instance}"]
        cmd += ["main", "python3", f"/work/tools/{self.pkg['client']}", "--action", "/work/action.json"]
        log = self.log_path(log_name) if log_name else None
        proc = self.compose(cmd, log=log, timeout=60)
        text = (proc.stdout or "").strip()
        response = None
        if text:
            try:
                response = json.loads(text.splitlines()[-1])
            except Exception:
                response = {"status": "unparsed", "raw": text[:2000]}
        if response is None:
            response = {"status": "client_error", "exit_code": proc.returncode, "raw": (proc.stderr or text)[:2000]}
        response["_exit_code"] = proc.returncode
        response["_action"] = action
        return response

    def run_actions(self, actions, tag):
        responses = []
        for index, action in enumerate(actions):
            response = self.send_action(action, log_name=f"{tag}_action_{index:02d}.json")
            responses.append(response)
        write_json(self.out["actions"] / f"{tag}_responses.json", responses)
        return responses

    def export_snapshot(self, tag, copy=True):
        proc = self.compose(["exec", "-T", self.pkg["service"], "python3", "/service/export_state.py"],
                            log=self.log_path(f"export_{tag}.log"), timeout=60)
        result = {"export_exit_code": proc.returncode, "export_output": (proc.stdout or "").strip()}
        files = {}
        for name, source in (("session", "session.json"), ("exported", "exported_session.json"), ("verifier", "verifier_session.json")):
            target = self.out["snapshots"] / f"{tag}_{name}.json"
            cp = self.compose(["cp", f"{self.pkg['service']}:{self.pkg['snapshot_path']}/{source}", str(target)], timeout=60)
            if cp.returncode == 0 and target.exists():
                files[name] = {
                    "path": str(target.relative_to(REPORT)),
                    "sha256": sha256_file(target),
                    "canonical_sha256": canonical_hash(load_json(target)),
                    "keys": sorted(load_json(target).keys()),
                }
            else:
                files[name] = {"status": "missing", "detail": (cp.stdout or "") + (cp.stderr or "")}
        result["files"] = files
        if files.get("session", {}).get("path"):
            result["session_obj"] = load_json(self.out["snapshots"] / f"{tag}_session.json")
        write_json(self.out["snapshots"] / f"{tag}_summary.json", result)
        return result

    def down(self, tag):
        before = {
            "containers": self.run(["docker", "ps", "-a", "--filter", f"name={self.project}", "--format", "{{.Names}} {{.Status}}"]).stdout.strip(),
            "volumes": self.run(["docker", "volume", "ls", "--filter", f"name={self.pkg['base']}", "--format", "{{.Name}}"]).stdout.strip(),
        }
        proc = self.compose(["down", "-v"], log=self.log_path(f"down_{tag}.log"), timeout=120)
        after = {
            "containers": self.run(["docker", "ps", "-a", "--filter", f"name={self.project}", "--format", "{{.Names}} {{.Status}}"]).stdout.strip(),
            "volumes": self.run(["docker", "volume", "ls", "--filter", f"name={self.pkg['base']}", "--format", "{{.Name}}"]).stdout.strip(),
        }
        write_json(self.log_path(f"down_{tag}_volumes.json"), {"before": before, "after": after, "exit_code": proc.returncode})
        return proc.returncode

    def score_fixture(self, tag, mutate=None, pin="default"):
        case = self.out["probes"] / tag
        if case.exists():
            shutil.rmtree(case)
        (case / "work" / "output").mkdir(parents=True)
        (case / "logs").mkdir()
        fixture = self.pkgroot / "tests" / "fixtures"
        submission = load_json(fixture / "valid_submission.json")
        snapshot = load_json(fixture / "session.json")
        if mutate:
            mutate(submission, snapshot)
        write_json(case / "work" / "output" / "submission.json", submission)
        write_json(case / "session.json", snapshot)
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["AFE_WORKDIR"] = str(case / "work")
        env["AFE_LOG_DIR"] = str(case / "logs")
        env[self.pkg["snapshot_env"]] = str(case / "session.json")
        if pin is None:
            env.pop("AFE_INSTANCE_ID", None)
        else:
            env["AFE_INSTANCE_ID"] = pin
        for name in ("valid_progress.json", "valid_run_state.json", "events.jsonl"):
            if (fixture / name).exists():
                shutil.copy(fixture / name, case / "work" / "output" / ("progress.json" if "progress" in name else "run_state.json" if "run_state" in name else "events.jsonl"))
        started = now()
        proc = subprocess.run([sys.executable, str(self.pkgroot / "tests" / "score.py")], env=env, capture_output=True, text=True)
        result = load_json(case / "logs" / "afe_result.json")
        reward_path = case / "logs" / "reward.json"
        reward = load_json(reward_path) if reward_path.exists() else None
        write_json(case / "result.json", {
            "tag": tag,
            "started": started,
            "command": [sys.executable, str(self.pkgroot / "tests" / "score.py")],
            "env": {"AFE_INSTANCE_ID": pin, "snapshot_env": self.pkg["snapshot_env"]},
            "exit_code": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "afe_result": result,
            "reward": reward,
        })
        return result, reward


def check_expected(expected, result, reward):
    failures = []
    status = result.get("status")
    score = result.get("score")
    penalties = set((result.get("raw") or {}).get("penalties") or [])
    if "status" in expected and status != expected["status"]:
        failures.append(f"status {status!r} != {expected['status']!r}")
    if "score_exact" in expected and score != expected["score_exact"]:
        failures.append(f"score {score!r} != {expected['score_exact']!r}")
    if "score_max" in expected and (score is None or score > expected["score_max"]):
        failures.append(f"score {score!r} > {expected['score_max']!r}")
    if expected.get("score_null") and score is not None:
        failures.append(f"score {score!r} is not null")
    if "error_code" in expected and (result.get("error") or {}).get("code") != expected["error_code"]:
        failures.append(f"error_code {(result.get('error') or {}).get('code')!r} != {expected['error_code']!r}")
    if expected.get("reward") == 0 and reward != {"reward": 0}:
        failures.append(f"expected reward 0, got {reward!r}")
    if expected.get("reward") == "absent" and reward is not None:
        failures.append(f"reward present: {reward!r}")
    if expected.get("reward") == 100 and (result.get("score") != 100 or (reward or {}).get("reward") != 1):
        failures.append(f"expected score 100/reward 1, got score={score!r} reward={reward!r}")
    for name in expected.get("penalties_include", []):
        if name not in penalties:
            failures.append(f"missing penalty {name!r}")
    return (not failures), failures


def make_probe(name, mutate, expected):
    return {"name": name, "mutate": mutate, "expected": expected}


def run_package(pkg, do_harbor=True):
    r = Runner(pkg)
    summary = {
        "package": pkg["name"],
        "commit": COMMIT,
        "started": now(),
        "project": r.project,
        "build_id": r.build_id,
        "images": {"main": r.main_img, "service": r.service_img, "verifier": r.verifier_img},
        "steps": [],
    }

    def step(section, name, status, detail):
        summary["steps"].append({"section": section, "name": name, "status": status, "detail": detail})

    # 1. compose config + build
    config = r.compose(["config"], log=r.log_path("config.txt"), timeout=60)
    step("compose", "config", "passed" if config.returncode == 0 else "failed", "compose/config.txt")
    build = r.compose(["build", "--pull"], log=r.log_path("build.txt"), timeout=600)
    (r.log_path("build.exitcode")).write_text(str(build.returncode), encoding="utf-8")
    step("compose", "build_pull", "passed" if build.returncode == 0 else "failed", "compose/build.txt")
    if build.returncode != 0:
        fallback = r.compose(["build"], log=r.log_path("build_no_pull.txt"), timeout=600)
        (r.log_path("build_no_pull.exitcode")).write_text(str(fallback.returncode), encoding="utf-8")
        step("compose", "build_fallback", "passed" if fallback.returncode == 0 else "failed", "compose/build_no_pull.txt")
        if fallback.returncode != 0:
            write_json(r.out["compose"] / "summary.json", summary)
            return summary

    # separate context builds (tutorial requirement)
    for label, ctx, df, tag in (
        ("main_manual", "environment", "environment/Dockerfile", f"{pkg['base']}-main-manual:{r.build_id}"),
        ("service_manual", pkg["service_ctx"], f"{pkg['service_ctx']}/Dockerfile", f"{pkg['base']}-service-manual:{r.build_id}"),
        ("verifier_manual", "tests", "tests/Dockerfile", f"{pkg['base']}-verifier:{r.build_id}"),
    ):
        proc = r.run(["docker", "build", "--no-cache", "-f", df, "-t", tag, ctx],
                     log=r.log_path(f"build_{label}.txt"), timeout=600)
        (r.log_path(f"build_{label}.exitcode")).write_text(str(proc.returncode), encoding="utf-8")
        step("compose", label, "passed" if proc.returncode == 0 else "failed", f"compose/build_{label}.txt")

    # images inventory
    inventory = {}
    for label, image in (("main", r.main_img), ("service", r.service_img), ("verifier", r.verifier_img)):
        proc = r.run(["docker", "image", "inspect", image, "--format",
                      "tag={{.RepoTags}} id={{.Id}} digests={{json .RepoDigests}} created={{.Created}} size={{.Size}}"])
        inventory[label] = proc.stdout.strip() if proc.returncode == 0 else f"missing: {proc.stderr.strip()}"
    write_json(r.out["compose"] / "images.txt", inventory)
    step("compose", "images", "passed" if all("missing" not in v for v in inventory.values()) else "failed", "compose/images.txt")

    # 2. up + health
    up = r.compose(["up", "-d", "--no-build"], log=r.log_path("up.txt"), timeout=180)
    step("compose", "up", "passed" if up.returncode == 0 else "failed", "compose/up.txt")
    if up.returncode != 0:
        write_json(r.out["compose"] / "summary.json", summary)
        return summary
    ps = r.compose(["ps", "-a"], log=r.log_path("ps.txt"), timeout=60)
    step("compose", "ps", "passed" if ps.returncode == 0 else "failed", "compose/ps.txt")
    healthy, attempts, health_output = r.wait_health()
    write_json(r.log_path("health.txt"), {"healthy": healthy, "attempts": attempts, "last_output": health_output})
    step("compose", "health", "passed" if healthy else "failed", "compose/health.txt")
    runtime = {}
    for label, service in (("main", "main"), ("service", pkg["service"])):
        proc = r.run(["docker", "compose", "-p", r.project, "-f", "environment/docker-compose.yaml",
                      "ps", "-q", service], env_extra=None)
        container = proc.stdout.strip().splitlines()[0] if proc.stdout.strip() else ""
        if container:
            inspect = r.run(["docker", "inspect", container, "--format", "{{.Image}} {{.Config.User}}"])
            runtime[label] = {"container": container, "inspect": inspect.stdout.strip()}
    write_json(r.log_path("runtime_images.json"), runtime)
    logs_proc = r.compose(["logs", "--no-color"], log=r.log_path("startup.log"), timeout=60)
    write_json(r.log_path("logs_meta.json"), {"exit_code": logs_proc.returncode, "bytes": len((logs_proc.stdout or "").encode())})

    # 3. main actions
    main_responses = r.run_actions(pkg["main_actions"], "main")
    main_ok = sum(1 for x in main_responses if x.get("status") == "ok")
    step("actions", "main_sequence", "passed" if main_ok == len(main_responses) else "failed",
         f"{main_ok}/{len(main_responses)} status=ok; actions/main_responses.json")

    # 4. snapshot export
    snap = r.export_snapshot("main")
    step("snapshots", "main_export", "passed" if snap["files"].get("session", {}).get("path") else "failed", "snapshots/main_summary.json")

    # 5. permissions
    perm = {}
    for label, service in (("main", "main"), ("service", pkg["service"])):
        elem = {}
        proc = r.compose(["exec", "-T", service, "id"], timeout=30)
        elem["id"] = proc.stdout.strip() or proc.stderr.strip()
        if label == "main":
            test = r.compose(["exec", "-T", service, "sh", "-c", "touch /work/output/perm-test && rm /work/output/perm-test && echo WRITE_OK"], timeout=30)
        else:
            test = r.compose(["exec", "-T", service, "sh", "-c", f"touch {pkg['snapshot_path']}/perm-test && rm {pkg['snapshot_path']}/perm-test && echo WRITE_OK"], timeout=30)
        elem["write_test"] = test.stdout.strip() or test.stderr.strip()
        perm[label] = elem
    write_json(r.out["permissions"] / "summary.json", perm)
    main_nonroot = "uid=10001" in perm["main"]["id"]
    service_nonroot = not (perm["service"]["id"].strip().startswith("uid=0"))
    step("permissions", "main_nonroot_and_output", "passed" if main_nonroot and "WRITE_OK" in perm["main"]["write_test"] else "failed", "permissions/summary.json")
    step("permissions", "service_nonroot", "passed" if service_nonroot else "failed", "service runs as root" if not service_nonroot else "permissions/summary.json")

    # 6. isolation
    iso = {"snapshot_path": pkg["snapshot_path"]}
    proc = r.compose(["exec", "-T", "main", "sh", "-c",
                      f"for p in /tests /logs/verifier {pkg['snapshot_path']}; do if [ -e \"$p\" ]; then echo PRESENT $p; else echo ABSENT $p; fi; done"], timeout=30)
    iso["main_paths"] = proc.stdout.strip()
    proc = r.run(["docker", "run", "--rm", "--entrypoint", "sh", r.main_img, "-c",
                  'grep -RIlE "expected_outcome|PRIVATE_INSTANCE_CONFIG|\\"defects\\"" /work /tests /etc 2>/dev/null || true'], timeout=60)
    iso["main_image_private_hits"] = proc.stdout.strip()
    exported = load_json(r.out["snapshots"] / "main_exported.json") if (r.out["snapshots"] / "main_exported.json").exists() else {}
    verifier = load_json(r.out["snapshots"] / "main_verifier.json") if (r.out["snapshots"] / "main_verifier.json").exists() else {}
    private_keys = ["expected_outcome", "unknowns", "defects", "phase", "peaks", "blank_ok", "yield_fraction", "checkpoint"]
    iso["exported_keys"] = sorted(exported.keys())
    iso["verifier_keys"] = sorted(verifier.keys())
    iso["exported_private_keys"] = sorted(k for k in private_keys if k in exported)
    iso["verifier_private_keys"] = sorted(k for k in private_keys if k in verifier)
    iso["signature_files_present"] = any("signature" in (path.name.lower()) for path in r.out["snapshots"].iterdir())
    write_json(r.out["isolation"] / "summary.json", iso)
    step("isolation", "main_paths_absent", "passed" if all("ABSENT" in line for line in iso["main_paths"].splitlines()) else "failed", "isolation/summary.json")
    step("isolation", "main_image_private_markers", "passed" if not iso["main_image_private_hits"] else "failed", "isolation/summary.json")
    step("isolation", "exported_private_fields", "passed" if not iso["exported_private_keys"] else "failed", "isolation/summary.json")
    step("isolation", "snapshot_signature", "passed" if iso["signature_files_present"] else "failed", "no signature artifacts generated by export_state.py")

    # 7. fixture score
    clean, clean_reward = r.score_fixture("clean_fixture")
    step("scoring", "clean_fixture", "passed" if clean.get("score") == 100 and (clean_reward or {}).get("reward") == 1 else "failed",
         f"score={clean.get('score')} reward={clean_reward}")

    # 8. negative probes
    probe_rows = []
    for probe in pkg["probes"]:
        result, reward = r.score_fixture(f"probe_{probe['name']}", mutate=probe["mutate"], pin=probe.get("pin", "default"))
        passed, failures = check_expected(probe["expected"], result, reward)
        row = {
            "name": probe["name"],
            "expected": probe["expected"],
            "actual": {
                "status": result.get("status"),
                "score": result.get("score"),
                "reward": reward,
                "error": result.get("error"),
                "penalties": (result.get("raw") or {}).get("penalties"),
            },
            "probe_status": "passed" if passed else "failed",
            "failures": failures,
            "evidence": f"probes/{pkg['name']}/probe_{probe['name']}/result.json",
        }
        write_json(r.out["probes"] / f"probe_{probe['name']}.json", row)
        probe_rows.append(row)
    write_json(r.out["probes"] / "scorer_summary.json", probe_rows)

    # 9. service probes on a fresh state
    r.down("before_probe")
    up2 = r.compose(["up", "-d", "--no-build"], log=r.log_path("up_probe.txt"), timeout=180)
    healthy2, attempts2, health2 = r.wait_health()
    write_json(r.log_path("health_probe.txt"), {"healthy": healthy2, "attempts": attempts2, "last_output": health2})
    probe_responses = r.run_actions(pkg["probe_actions"], "probe")
    probe_expected = pkg.get("probe_expectations", [])
    service_rows = []
    for index, response in enumerate(probe_responses):
        expected = probe_expected[index] if index < len(probe_expected) else None
        if expected is None:
            ok = True
        elif expected.get("type") == "reject":
            ok = response.get("_exit_code") != 0 or response.get("status") in {"failed", "client_error"} or "unknown_instance" in str(response)
        else:
            ok = response.get("status") == expected.get("status") and (expected.get("reason") is None or response.get("reason") == expected.get("reason"))
        service_rows.append({"index": index, "action": response.get("_action"), "expected": expected, "actual": {k: v for k, v in response.items() if k != "_action"}, "probe_status": "passed" if ok else "failed"})
    write_json(r.out["probes"] / "service_summary.json", service_rows)
    probe_snap = r.export_snapshot("probe")
    write_json(r.out["snapshots"] / "probe_summary.json", probe_snap)
    # instance-unknown / missing-pin service probes
    inst_rows = []
    for label, env_instance, expect in (
        ("unknown_instance", "unknown_instance", "rejected"),
        ("missing_pin", None, "rejected"),
    ):
        action = pkg["main_actions"][0]
        response = r.send_action(action, env_instance=env_instance, log_name=f"service_{label}.log")
        text = json.dumps(response, ensure_ascii=False)
        ok = response.get("status") in {"client_error", "failed", "unparsed"} or response.get("_exit_code") != 0 or "unknown_instance" in text
        inst_rows.append({"probe": label, "expected": expect, "actual": response, "probe_status": "passed" if ok else "failed"})
    write_json(r.out["probes"] / "instance_service_summary.json", inst_rows)
    r.down("after_probe")

    # 10. determinism (fresh state, repeat main actions)
    up3 = r.compose(["up", "-d", "--no-build"], log=r.log_path("up_determinism.txt"), timeout=180)
    healthy3, attempts3, health3 = r.wait_health()
    det_responses = r.run_actions(pkg["main_actions"], "determinism")
    det_snap = r.export_snapshot("determinism")
    first_canonical = (snap["files"].get("session") or {}).get("canonical_sha256")
    second_canonical = (det_snap["files"].get("session") or {}).get("canonical_sha256")
    det = {
        "healthy": healthy3,
        "first_sha256": (snap["files"].get("session") or {}).get("sha256"),
        "second_sha256": (det_snap["files"].get("session") or {}).get("sha256"),
        "first_canonical": first_canonical,
        "second_canonical": second_canonical,
        "match": bool(first_canonical) and first_canonical == second_canonical,
        "responses_match": [x.get("status") for x in main_responses] == [x.get("status") for x in det_responses],
    }
    write_json(r.out["snapshots"] / "determinism_summary.json", det)
    step("snapshots", "deterministic_replay", "passed" if det["match"] else "failed", "snapshots/determinism_summary.json")
    r.down("final")

    # 11. structure self-check
    structure = r.run([sys.executable,
                       str(ROOT / "references/official/AFE_task_package_template_v1.0.1/AFE_task_package_template/自查工具/check_structure.py"),
                       str(r.pkgroot), "--output", str(r.out["compose"] / "structure.json"),
                       "--build-context", "environment/Dockerfile=environment",
                       "--build-context", "tests/Dockerfile=tests"], timeout=120)
    step("structure", "check_structure", "passed" if structure.returncode == 0 else "failed", "compose/structure.json")

    # 12. F4 audit
    f4 = r.run(["bash", str(SCRIPT_DIR / "f4_audit.sh"), pkg["name"],
                "environment", "environment/Dockerfile", r.main_img,
                "tests", "tests/Dockerfile", r.verifier_img,
                f"{pkg['service_ctx']}:{r.service_img}"], timeout=300, env_extra={"AFE_REPORT_DIR": str(REPORT)})
    step("f4", "audit", "passed" if f4.returncode == 0 else "failed", "compose/<pkg>/f4/summary.tsv")
    f4_rows = []
    f4_summary = r.out["compose"] / "f4" / "summary.tsv"
    if f4_summary.exists():
        for line in f4_summary.read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if len(parts) >= 3:
                f4_rows.append({"check": parts[0], "status": parts[1], "detail": parts[2]})
    write_json(r.out["compose"] / "f4_summary.json", f4_rows)

    # 13. Harbor lint + nop trial
    if do_harbor:
        staging = r.out["harbor"] / "staging"
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(r.pkgroot, staging / "task_package")
        toml_path = staging / "task_package" / "task.toml"
        toml = toml_path.read_text(encoding="utf-8")
        if "[environment.env]" not in toml:
            toml += '\n[environment.env]\nAFE_INSTANCE_ID = "default"\n\n[verifier.env]\nAFE_INSTANCE_ID = "default"\n'
            toml_path.write_text(toml, encoding="utf-8")
        lint = r.run([str(HARBOR), "lint", str(staging / "task_package")], log=r.out["harbor"] / "lint.txt", timeout=120, env_extra=None)
        (r.out["harbor"] / "lint.exitcode").write_text(str(lint.returncode), encoding="utf-8")
        json_lint = r.run([str(HARBOR), "lint", str(staging / "task_package"), "--json"], timeout=120, env_extra=None)
        (r.out["harbor"] / "lint.json").write_text(json_lint.stdout or "", encoding="utf-8")
        step("harbor", "lint", "passed" if lint.returncode == 0 else "failed", "harbor/<pkg>/lint.txt")
        job_dir = r.out["harbor"] / "jobs"
        job_dir.mkdir(exist_ok=True)
        job_config = r.out["harbor"] / "job_config.json"
        write_json(job_config, {
            "job_name": f"{pkg['name']}-nop-validation",
            "jobs_dir": str(job_dir),
            "n_concurrent_trials": 1,
            "tasks": [{"path": str(staging / "task_package")}],
        })
        job = r.run([str(HARBOR), "job", "start", "-c", str(job_config), "-a", "nop", "-y"],
                    log=r.out["harbor"] / "job.log", timeout=580, env_extra=None)
        (r.out["harbor"] / "job.exitcode").write_text(str(job.returncode), encoding="utf-8")
        job_summary = None
        job_result = job_dir / f"{pkg['name']}-nop-validation" / "result.json"
        if job_result.exists():
            job_summary = load_json(job_result)
            shutil.copy(job_result, r.out["harbor"] / "job_result.json")
        trial_dirs = list((job_dir / f"{pkg['name']}-nop-validation").glob("task_package__*")) if job_result.exists() else []
        verifier_result = None
        if trial_dirs:
            verifier_path = trial_dirs[0] / "verifier" / "afe_result.json"
            if verifier_path.exists():
                verifier_result = load_json(verifier_path)
                shutil.copy(verifier_path, r.out["harbor"] / "verifier_afe_result.json")
            if (trial_dirs[0] / "trial.log").exists():
                shutil.copy(trial_dirs[0] / "trial.log", r.out["harbor"] / "trial.log")
            collect = r.run([sys.executable,
                             str(ROOT / "references/official/AFE_task_package_template_v1.0.1/AFE_task_package_template/平台接入/afe_contract.py"),
                             "collect", str(trial_dirs[0] / "verifier"), "--supports-over-target", "false",
                             "--output", str(r.out["harbor"] / "collected_result.json")], timeout=120)
            (r.out["harbor"] / "collect.exitcode").write_text(str(collect.returncode), encoding="utf-8")
        harbor_summary = {
            "harbor_version": "0.25.0",
            "staging_env_injection": "AFE_INSTANCE_ID=default added to [environment.env] and [verifier.env] in the staging copy only",
            "lint_exit_code": lint.returncode,
            "job_exit_code": job.returncode,
            "job_result": (job_summary or {}).get("stats") if job_summary else None,
            "verifier_result": verifier_result,
            "note": "nop agent performs no actions; the alpha verifier collects a service snapshot that does not exist yet, so evaluation_error/collect failure is the expected plumbing result, not a scientific score.",
        }
        write_json(r.out["harbor"] / "summary.json", harbor_summary)
        step("harbor", "nop_trial", "passed" if job.returncode == 0 else "failed", "harbor/<pkg>/summary.json")

    summary["finished"] = now()
    summary["scorer_probes"] = probe_rows
    summary["service_probes"] = service_rows
    summary["instance_probes"] = inst_rows
    summary["determinism"] = det
    write_json(r.out["compose"] / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", action="append", default=None)
    parser.add_argument("--no-harbor", action="store_true")
    args = parser.parse_args()
    from alpha_packages import PACKAGES
    selected = [name for name in PACKAGES if not args.only or name in args.only]
    results = {}
    for name in selected:
        print(json.dumps({"running": name}, ensure_ascii=False))
        try:
            results[name] = run_package(PACKAGES[name], do_harbor=not args.no_harbor)
            print(json.dumps({"package": name, "status": "completed", "steps": len(results[name]["steps"])}, ensure_ascii=False))
        except Exception as exc:
            import traceback
            traceback.print_exc()
            results[name] = {"package": name, "status": "error", "error": str(exc)}
    write_json(REPORT / "probes" / "alpha_summary.json", results)


if __name__ == "__main__":
    main()
