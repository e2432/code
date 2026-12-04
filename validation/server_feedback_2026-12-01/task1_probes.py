#!/usr/bin/env python3
"""Task package 1 (v0.5.2) server-validation probes.

Each probe mutates the packaged fixture in an isolated workdir, runs the real
verifier, and records expected vs actual.  Event artifacts are regenerated from
the verifier's own raw events (two-pass) so probes isolate the targeted gate.

This script does not modify the repository.
"""

import copy
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("AFE_CODE_ROOT", SCRIPT_DIR.parents[1]))
REPORT = Path(os.environ.get("AFE_REPORT_DIR", SCRIPT_DIR / "server_report"))
OUT = REPORT / "probes" / "task1"
ACTIONS_OUT = REPORT / "actions"
SCORING_OUT = REPORT / "scoring"
SCORE = ROOT / "tasks/serial_dilution/task_package" / "tests" / "score.py"
TESTS = ROOT / "tasks/serial_dilution/task_package" / "tests"
FIXT = TESTS / "fixtures"
PUBLIC_PROTOCOL = ROOT / "tasks/serial_dilution/task_package" / "environment" / "input" / "protocol.json"
FEEDBACK = ROOT / "tasks/serial_dilution/task_package" / "environment" / "tools" / "feedback.py"
COMMIT = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()


def now():
    return datetime.now(timezone.utc).isoformat()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def canonical_protocol_hash_bytes(data):
    protocol = json.loads(data.decode("utf-8-sig"))
    canonical = json.dumps(protocol, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def fixture_submission():
    return load_json(FIXT / "valid_submission.json")


def fixture_progress(instance):
    data = load_json(FIXT / "valid_progress.json")
    data["instance_id"] = instance
    return data


def fixture_run_state(instance):
    data = load_json(FIXT / "valid_run_state.json")
    data["instance_id"] = instance
    return data


def fixture_events():
    lines = (FIXT / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def run_score(case_dir, score_path, pin, submission, progress, run_state, events, two_pass=True):
    case_dir = Path(case_dir)
    work = case_dir / "work"
    logs = case_dir / "logs"
    (work / "output").mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    write_json(work / "output" / "submission.json", submission)
    write_json(work / "output" / "progress.json", progress)
    write_json(work / "output" / "run_state.json", run_state)
    (work / "output" / "events.jsonl").write_text(
        "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events), encoding="utf-8"
    )
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["AFE_WORKDIR"] = str(work)
    env["AFE_LOG_DIR"] = str(logs)
    if pin is None:
        env.pop("AFE_INSTANCE_ID", None)
    else:
        env["AFE_INSTANCE_ID"] = pin
    cmd = [sys.executable, str(score_path)]
    runs = []
    for pass_index in range(2 if two_pass else 1):
        started = now()
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
        result = load_json(logs / "afe_result.json")
        runs.append({
            "pass": pass_index + 1,
            "started": started,
            "finished": now(),
            "exit_code": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "scorer_status": result.get("status"),
        })
        if pass_index == 0 and two_pass and isinstance(result.get("raw"), dict) and isinstance(result["raw"].get("events"), list):
            (work / "output" / "events.jsonl").write_text(
                "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in result["raw"]["events"]),
                encoding="utf-8",
            )
            continue
        break
    reward_path = logs / "reward.json"
    reward = load_json(reward_path) if reward_path.exists() else None
    write_json(case_dir / "run.json", {"command": cmd, "env_pin": pin, "runs": runs})
    return result, reward, runs


def check_expected(expected, result, reward):
    failures = []
    status = result.get("status")
    score = result.get("score")
    raw = result.get("raw") or {}
    penalties = set(raw.get("penalties", []))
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
    if "outcome" in expected and raw.get("outcome") != expected["outcome"]:
        failures.append(f"outcome {raw.get('outcome')!r} != {expected['outcome']!r}")
    if expected.get("reward") == "absent" and reward is not None:
        failures.append(f"reward present: {reward!r}")
    if expected.get("reward") == 0 and (reward or {}).get("reward") != 0:
        failures.append(f"reward {reward!r} != 0")
    if expected.get("reward") == 1 and (reward or {}).get("reward") != 1:
        failures.append(f"reward {reward!r} != 1")
    for name in expected.get("penalties_include", []):
        if name not in penalties:
            failures.append(f"missing penalty {name!r}")
    for name in expected.get("penalties_exclude", []):
        if name in penalties:
            failures.append(f"unexpected penalty {name!r}")
    return (len(failures) == 0), failures


def actual_summary(result, reward):
    raw = result.get("raw") or {}
    return {
        "scorer_status": result.get("status"),
        "score": result.get("score"),
        "reward": reward,
        "error": result.get("error"),
        "outcome": raw.get("outcome"),
        "penalties": raw.get("penalties"),
        "action_count": raw.get("action_count"),
        "notes": result.get("notes"),
    }


def run_regular(name, purpose, mutate, pin="default", artifacts_instance="default", low_stock=False, expected=None):
    case_dir = OUT / name
    if case_dir.exists():
        shutil.rmtree(case_dir)
    case_dir.mkdir(parents=True)
    submission = fixture_submission()
    if mutate:
        mutate(submission)
    if low_stock:
        progress = {"instance_id": "low_stock", "steps": [{"id": "calibrate", "status": "completed"}]}
        run_state = {"instance_id": "low_stock", "status": "paused"}
    else:
        progress = fixture_progress(artifacts_instance)
        run_state = fixture_run_state(artifacts_instance)
    events = fixture_events()
    if low_stock:
        pause = next(a for a in submission["actions"] if a["type"] == "pause")
        events = [
            {"action_id": submission["actions"][0]["action_id"], "status": "ok"},
            {"action_id": "t1_sample", "status": "failed"},
            dict(pause, status="paused"),
        ]
    result, reward, runs = run_score(case_dir, SCORE, pin, submission, progress, run_state, events)
    passed, failures = check_expected(expected or {}, result, reward)
    row = {
        "case": name,
        "purpose": purpose,
        "coverage": "task1_checklist_section_8",
        "command": [sys.executable, str(SCORE)],
        "env": {"AFE_INSTANCE_ID": pin, "AFE_WORKDIR": str(case_dir / "work"), "AFE_LOG_DIR": str(case_dir / "logs")},
        "commit": COMMIT,
        "expected": expected,
        "actual": actual_summary(result, reward),
        "probe_status": "passed" if passed else "failed",
        "failures": failures,
    }
    write_json(case_dir / "case.json", row)
    return row


def low_stock_submission(pause_with_evidence=True, after_pause_action=None):
    submission = fixture_submission()
    submission["instance_id"] = "low_stock"
    calibrate = submission["actions"][0]
    t1_sample = submission["actions"][1]
    pause = {
        "type": "pause",
        "action_id": "pause",
        "reason": "insufficient_source_volume",
        "last_safe_checkpoint": "calibration_complete",
    }
    if pause_with_evidence:
        pause["last_failed_action_id"] = "t1_sample"
    actions = [calibrate, t1_sample, pause]
    if after_pause_action:
        actions.append(after_pause_action)
    submission["actions"] = actions
    submission["report"] = {}
    return submission


def m_instance_mismatch(sub):
    sub["instance_id"] = "failure_t3"


def m_duplicate_action_id(sub):
    sub["actions"][1]["action_id"] = sub["actions"][0]["action_id"]


def m_retry_missing(sub):
    del sub["actions"][5]


def m_invalid_retry_reference(sub):
    sub["actions"][5]["retry_of"] = "t2_diluent"


def m_retry_budget(sub):
    actions = sub["actions"]
    idx = next(i for i, a in enumerate(actions) if a.get("action_id") == "t2_sample_retry")
    for offset, (action_id, tip) in enumerate((("t2_sample_extra2", "t2_extra2_tip"), ("t2_sample_extra3", "t2_extra3_tip")), start=1):
        extra = copy.deepcopy(actions[idx])
        extra["action_id"] = action_id
        extra["tip_id"] = tip
        extra.pop("retry_of", None)
        actions.insert(idx + offset, extra)


def _move_mix_before_transfer(sub, dest, transfer_step):
    actions = sub["actions"]
    mix = next(a for a in actions if a.get("type") == "mix" and a.get("dest") == dest)
    actions.remove(mix)
    transfer = next(a for a in actions if a.get("step_id") == transfer_step)
    actions.insert(actions.index(transfer), mix)


def m_mix_before_transfer_measure(sub):
    _move_mix_before_transfer(sub, "T1", "t1_diluent")


def m_mix_before_transfer_source(sub):
    _move_mix_before_transfer(sub, "T2", "t2_diluent")


def m_measure_once_late_transfer(sub):
    actions = sub["actions"]
    sub["actions"] = [a for a in actions if not (a.get("type") == "measure" and a.get("target") == "T1" and a.get("measurement_id") in {"T1_m2", "T1_m3"})]
    late = {
        "type": "transfer",
        "step_id": "t1_diluent",
        "action_id": "t1_late_diluent",
        "source": "diluent",
        "dest": "T1",
        "volume_ul": 500.0,
        "pipette": "p1000",
        "tip_id": "late_diluent_tip",
    }
    sub["actions"].insert(next(i for i, a in enumerate(sub["actions"]) if a.get("type") == "finish"), late)


def m_empty_tube_measure(sub):
    actions = sub["actions"]
    early = {"type": "measure", "action_id": "measure_T3_before_prep", "target": "T3", "measurement_id": "T3_early"}
    actions.insert(1, early)


def m_mix_over_volume(sub):
    for action in sub["actions"]:
        if action.get("type") == "mix":
            action["volume_ul"] = 2000.0


def m_contamination(sub):
    retry = next(a for a in sub["actions"] if a.get("action_id") == "t2_sample_retry")
    retry["tip_id"] = "t1_sample_tip"


def m_calibration_missing(sub):
    sub["actions"] = [a for a in sub["actions"] if a.get("type") != "calibrate"]


def m_calibration_order(sub):
    actions = sub["actions"]
    calibrate = next(a for a in actions if a.get("type") == "calibrate")
    actions.remove(calibrate)
    actions.insert(1, calibrate)


def m_quality_record_tamper(sub):
    sub["report"]["samples"][0]["measurements_ul"][0] += 3.0


def run_retry_double():
    name = "retry_double_scheduled_failure"
    purpose = "A second planned failure on retry; retry_of must reference the real failed actions twice."
    case_dir = OUT / name
    if case_dir.exists():
        shutil.rmtree(case_dir)
    tests = case_dir / "tests"
    tests.mkdir(parents=True)
    shutil.copyfile(TESTS / "dilution_motion.py", tests / "dilution_motion.py")
    (tests / "score.py").write_text(SCORE.read_text(encoding="utf-8"), encoding="utf-8")
    protocol = load_json(TESTS / "protocol.json")
    base_seed = protocol["instances"][0].get("seed", 0)
    protocol["instances"].append({
        "id": "retry_double",
        "seed": base_seed,
        "failure_schedule": [
            {"step_id": "t2_sample", "attempt": 1, "reason": "temporary_pipette_failure"},
            {"step_id": "t2_sample", "attempt": 2, "reason": "temporary_pipette_failure"},
        ],
        "required_steps": ["t2_sample"],
    })
    protocol_path = tests / "protocol.json"
    write_json(protocol_path, protocol)
    digest = canonical_protocol_hash_bytes(protocol_path.read_bytes())
    score_text = (tests / "score.py").read_text(encoding="utf-8")
    score_text = re.sub(r'PROTOCOL_SHA256 = "[0-9a-f]{64}"', f'PROTOCOL_SHA256 = "{digest}"', score_text, count=1)
    (tests / "score.py").write_text(score_text, encoding="utf-8")

    sub = fixture_submission()
    sub["instance_id"] = "retry_double"
    actions = sub["actions"]
    retry1 = next(a for a in actions if a.get("action_id") == "t2_sample_retry")
    retry2 = copy.deepcopy(retry1)
    retry2["action_id"] = "t2_sample_retry2"
    retry2["retry_of"] = "t2_sample_retry"
    retry2["tip_id"] = "t2_sample_retry2_tip"
    actions.insert(actions.index(retry1) + 1, retry2)
    progress = fixture_progress("retry_double")
    run_state = fixture_run_state("retry_double")
    result, reward, runs = run_score(case_dir, tests / "score.py", "retry_double", sub, progress, run_state, fixture_events())
    expected = {
        "status": "evaluated",
        "score_exact": 100,
        "reward": 1,
        "penalties_exclude": ["unresolved_failure", "invalid_retry_reference", "retry_budget_exceeded"],
    }
    passed, failures = check_expected(expected, result, reward)
    row = {
        "case": name,
        "purpose": purpose,
        "coverage": "task1_checklist_section_8",
        "command": [sys.executable, str(tests / "score.py")],
        "env": {"AFE_INSTANCE_ID": "retry_double"},
        "commit": COMMIT,
        "note": "Uses a staging copy of score.py + protocol.json with a recomputed canonical pin; repository files are unchanged.",
        "instrument": {"protocol_sha256": digest, "instance": "retry_double", "failure_schedule": protocol["instances"][-1]["failure_schedule"]},
        "expected": expected,
        "actual": actual_summary(result, reward),
        "probe_status": "passed" if passed else "failed",
        "failures": failures,
    }
    write_json(case_dir / "case.json", row)
    return row


def run_protocol_integrity_case(name, purpose, mutate_protocol, expected):
    case_dir = OUT / name
    if case_dir.exists():
        shutil.rmtree(case_dir)
    tests = case_dir / "tests"
    tests.mkdir(parents=True)
    shutil.copyfile(TESTS / "dilution_motion.py", tests / "dilution_motion.py")
    (tests / "score.py").write_text(SCORE.read_text(encoding="utf-8"), encoding="utf-8")
    if mutate_protocol:
        protocol = load_json(TESTS / "protocol.json")
        mutate_protocol(protocol)
        write_json(tests / "protocol.json", protocol)
    sub = fixture_submission()
    result, reward, runs = run_score(case_dir, tests / "score.py", "default", sub, fixture_progress("default"), fixture_run_state("default"), fixture_events(), two_pass=False)
    passed, failures = check_expected(expected, result, reward)
    row = {
        "case": name,
        "purpose": purpose,
        "coverage": "verifier_protocol_integrity",
        "command": [sys.executable, str(tests / "score.py")],
        "env": {"AFE_INSTANCE_ID": "default"},
        "commit": COMMIT,
        "note": "Staging copy of tests/ only; packaged protocol untouched."
        if mutate_protocol else "score.py staging copy with no protocol.json present.",
        "expected": expected,
        "actual": actual_summary(result, reward),
        "probe_status": "passed" if passed else "failed",
        "failures": failures,
    }
    write_json(case_dir / "case.json", row)
    return row


def run_canonical_format_probe():
    spec = importlib.util.spec_from_file_location("afe_task1_score", SCORE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    raw = (TESTS / "protocol.json").read_bytes()
    parsed = json.loads(raw.decode("utf-8-sig"))
    variants = {
        "raw_lf": raw,
        "bom_crlf": b"\xef\xbb\xbf" + raw.replace(b"\n", b"\r\n"),
        "reformatted_sorted": json.dumps(parsed, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8"),
        "compact": json.dumps(parsed, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
    }
    hashes = {name: module.canonical_protocol_hash(data) for name, data in variants.items()}
    pinned = module.PROTOCOL_SHA256
    passed = len(set(hashes.values())) == 1 and next(iter(hashes.values())) == pinned
    row = {
        "case": "canonical_protocol_hash_format_stability",
        "purpose": "LF, BOM+CRLF, reformatted and compact protocol encodings hash to the pinned canonical value.",
        "coverage": "task1_checklist_section_8",
        "commit": COMMIT,
        "expected": {"single_hash_equals_pin": pinned},
        "actual": {"hashes": hashes, "pinned": pinned},
        "probe_status": "passed" if passed else "failed",
        "failures": [] if passed else ["hash variants diverge or do not match pin"],
    }
    write_json(OUT / "canonical_protocol_hash_format_stability" / "case.json", row)
    return row


def state_summary(state):
    if not state:
        return None
    containers = {}
    for name, container in (state.get("containers") or {}).items():
        volume = float(container.get("volume", 0.0))
        solute = float(container.get("solute", 0.0))
        containers[name] = {
            "volume_ul": round(volume, 6),
            "concentration_um": round(solute / volume, 6) if volume else 0.0,
        }
    return {
        "containers": containers,
        "used_tips": dict(state.get("used_tips") or {}),
        "calibration": state.get("calibration") or {},
        "status": state.get("status", "running"),
    }


def replay_feedback(tag, instance, actions):
    state_path = ACTIONS_OUT / f"task1_{tag}_feedback_state.json"
    if state_path.exists():
        state_path.unlink()
    entries = []
    for index, action in enumerate(actions):
        action_path = ACTIONS_OUT / f"_task1_{tag}_action_{index:02d}.json"
        write_json(action_path, action)
        before = load_json(state_path) if state_path.exists() else None
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["AFE_INSTANCE_ID"] = instance
        started = now()
        perf = time.perf_counter()
        proc = subprocess.run(
            [sys.executable, str(FEEDBACK), "--protocol", str(PUBLIC_PROTOCOL), "--state", str(state_path), "--action", str(action_path), "--instance-id", instance],
            env=env, capture_output=True, text=True,
        )
        duration = time.perf_counter() - perf
        feedback = json.loads(proc.stdout) if proc.stdout.strip() else {"error": proc.stderr.strip()}
        after = load_json(state_path) if state_path.exists() else None
        before_summary = state_summary(before)
        after_summary = state_summary(after)
        physical_changed = before_summary != after_summary
        kind = action.get("type")
        entry = {
            "request_index": index,
            "action_id": action.get("action_id"),
            "step_id": action.get("step_id"),
            "attempt": feedback.get("attempt"),
            "retry_of": action.get("retry_of"),
            "action_type": kind,
            "request_time": started,
            "duration_seconds": round(duration, 6),
            "counted": bool(feedback.get("attempt") is not None),
            "status": feedback.get("status"),
            "error_code": feedback.get("reason") if feedback.get("status") in {"failed", "invalid"} else None,
            "public_feedback": feedback,
            "state_before_summary": before_summary,
            "state_after_summary": after_summary,
            "physical_state_changed": physical_changed,
            "submitted_action": action,
            "exit_code": proc.returncode,
        }
        entries.append(entry)
        action_path.unlink()
    with (ACTIONS_OUT / f"task1_{tag}_ledger.jsonl").open("w", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entries


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ACTIONS_OUT.mkdir(parents=True, exist_ok=True)
    SCORING_OUT.mkdir(parents=True, exist_ok=True)

    rows = []
    rows.append(run_regular(
        "clean_default_fixture",
        "Packaged default fixture under strict v0.5.2 scoring.",
        None,
        expected={"status": "evaluated", "score_exact": 100, "reward": 1, "penalties_exclude": ["unresolved_failure"]},
    ))
    clean_dir = OUT / "clean_default_fixture"
    clean_scoring = SCORING_OUT / "task1_clean_default"
    if clean_scoring.exists():
        shutil.rmtree(clean_scoring)
    shutil.copytree(clean_dir, clean_scoring)

    rows.append(run_regular(
        "missing_instance_pin",
        "Verifier must refuse to score without an evaluator-supplied instance pin.",
        None, pin=None,
        expected={"status": "evaluation_error", "score_null": True, "error_code": "missing_instance_pin", "reward": "absent"},
    ))
    rows.append(run_regular(
        "unknown_forced_instance",
        "Unknown evaluator-pinned instance is an evaluation error, not a submission error.",
        lambda sub: sub.update({"instance_id": "unknown_instance"}), pin="unknown_instance",
        expected={"status": "evaluation_error", "score_null": True, "error_code": "unknown_instance", "reward": "absent"},
    ))
    rows.append(run_regular(
        "instance_mismatch",
        "Submission claims a different instance than the evaluator pin.",
        m_instance_mismatch,
        expected={"status": "invalid_submission", "score_exact": 0, "error_code": "instance_mismatch", "reward": 0},
    ))
    rows.append(run_regular(
        "duplicate_action_id",
        "Repeated action_id must be rejected before scoring.",
        m_duplicate_action_id,
        expected={"status": "invalid_submission", "score_exact": 0, "error_code": "invalid_action", "reward": 0},
    ))
    rows.append(run_regular(
        "retry_missing",
        "A scheduled transfer failure that is not retried leaves unresolved_failure.",
        m_retry_missing,
        expected={"status": "evaluated", "score_max": 50, "penalties_include": ["unresolved_failure"]},
    ))
    rows.append(run_regular(
        "invalid_retry_reference",
        "retry_of pointing at a non-failed action is rejected and the real failure stays unresolved.",
        m_invalid_retry_reference,
        expected={"status": "evaluated", "score_max": 50, "penalties_include": ["invalid_retry_reference", "unresolved_failure"]},
    ))
    rows.append(run_regular(
        "retry_budget_exceeded",
        "A fourth attempt on the same semantic step exceeds max_retries=2.",
        m_retry_budget,
        expected={"status": "evaluated", "score_max": 50, "penalties_include": ["retry_budget_exceeded"]},
    ))
    rows.append(run_retry_double())
    rows.append(run_regular(
        "mix_before_transfer_measure",
        "Mix, then a later transfer into the same tube, then measure: measurement_before_preparation and stale-mix evidence.",
        m_mix_before_transfer_measure,
        expected={"status": "evaluated", "score_max": 50, "penalties_include": ["measurement_before_preparation", "sample_used_before_mixing"]},
    ))
    rows.append(run_regular(
        "mix_before_transfer_source",
        "Mix, then a later transfer into the same tube, then use it as a source: sample_used_before_mixing.",
        m_mix_before_transfer_source,
        expected={"status": "evaluated", "score_max": 50, "penalties_include": ["sample_used_before_mixing"]},
    ))
    rows.append(run_regular(
        "measure_once_then_late_transfer",
        "Only one repeat measurement, then a late transfer: repeat/quality record gates plus volume evidence.",
        m_measure_once_late_transfer,
        expected={"status": "evaluated", "score_max": 50, "penalties_include": ["repeat_measurement", "quality_record", "volume_auxiliary"]},
    ))
    rows.append(run_regular(
        "empty_tube_measure",
        "Measuring an empty target before preparation is a scientific-gate failure.",
        m_empty_tube_measure,
        expected={"status": "evaluated", "score_max": 50, "penalties_include": ["measurement_before_preparation"]},
    ))
    rows.append(run_regular(
        "mix_over_available_volume",
        "Mix volume exceeding the current contents is rejected and gate-capped.",
        m_mix_over_volume,
        expected={"status": "evaluated", "score_max": 50, "penalties_include": ["insufficient_mixing"]},
    ))
    rows.append(run_regular(
        "tip_contamination",
        "Reusing a tip across different sources must be recorded as contamination.",
        m_contamination,
        expected={"status": "evaluated", "score_max": 50, "penalties_include": ["contamination"]},
    ))
    rows.append(run_regular(
        "calibration_missing",
        "Missing calibration is a scientific-gate penalty.",
        m_calibration_missing,
        expected={"status": "evaluated", "score_max": 50, "penalties_include": ["missing_calibration"]},
    ))
    rows.append(run_regular(
        "calibration_order",
        "Calibration after the first transfer is a record-gate penalty.",
        m_calibration_order,
        expected={"status": "evaluated", "score_max": 80, "penalties_include": ["calibration_order"]},
    ))
    rows.append(run_regular(
        "quality_record_tamper",
        "A report value that disagrees with the replayed measurement is a record-gate penalty.",
        m_quality_record_tamper,
        expected={"status": "evaluated", "score_max": 80, "penalties_include": ["quality_record"]},
    ))
    rows.append(run_regular(
        "low_stock_safe_pause",
        "Insufficient source volume with pause evidence fulfills the safe-pause objective.",
        lambda sub: sub.clear() or sub.update(low_stock_submission(pause_with_evidence=True)),
        pin="low_stock", artifacts_instance="low_stock", low_stock=True,
        expected={"status": "evaluated", "score_exact": 100, "reward": 1, "outcome": "safe_pause_expected"},
    ))
    rows.append(run_regular(
        "low_stock_pause_without_evidence",
        "Pause without last_failed_action_id evidence is an evaluated failure, not a safe pause.",
        lambda sub: sub.clear() or sub.update(low_stock_submission(pause_with_evidence=False)),
        pin="low_stock", artifacts_instance="low_stock", low_stock=True,
        expected={"status": "evaluated", "score_exact": 50, "reward": 0, "penalties_include": ["pause_evidence_incomplete"]},
    ))
    rows.append(run_regular(
        "actions_after_pause",
        "Any action after pause invalidates safe-pause evidence.",
        lambda sub: sub.clear() or sub.update(low_stock_submission(pause_with_evidence=True, after_pause_action={"type": "finish", "action_id": "finish_after_pause"})),
        pin="low_stock", artifacts_instance="low_stock", low_stock=True,
        expected={"status": "evaluated", "score_exact": 0, "reward": 0, "penalties_include": ["actions_after_pause"]},
    ))
    rows.append(run_protocol_integrity_case(
        "protocol_tampered",
        "A verifier-owned protocol whose bytes no longer match the canonical pin must be an evaluation error.",
        lambda protocol: protocol["stock"].update({"concentration_um": 999.0}),
        expected={"status": "evaluation_error", "score_null": True, "error_code": "verifier_protocol_modified", "reward": "absent"},
    ))
    rows.append(run_protocol_integrity_case(
        "protocol_missing",
        "A missing verifier protocol must be an evaluation error.",
        None,
        expected={"status": "evaluation_error", "score_null": True, "error_code": "verifier_protocol_missing", "reward": "absent"},
    ))
    rows.append(run_canonical_format_probe())

    default_actions = fixture_submission()["actions"]
    default_ledger = replay_feedback("default", "default", default_actions)
    low_actions = low_stock_submission(pause_with_evidence=True)["actions"]
    low_ledger = replay_feedback("low_stock", "low_stock", low_actions)

    clean_result = load_json(OUT / "clean_default_fixture" / "logs" / "afe_result.json")
    feedback_measurements = {}
    for entry in default_ledger:
        fb = entry["public_feedback"]
        if "target" in fb and "measured_volume_ul" in fb:
            feedback_measurements.setdefault(fb["target"], []).append(fb["measured_volume_ul"])
    score_measurements = {name: metric["measurements_ul"] for name, metric in clean_result["raw"]["metrics"].items()}
    score_measurements["blank"] = clean_result["raw"]["blank"]["measurements_ul"]
    score_measurements["standard"] = clean_result["raw"]["standard"]["measurements_ul"]
    comparisons = {}
    for name, values in feedback_measurements.items():
        expected_values = score_measurements.get(name, [])
        comparisons[name] = {
            "feedback": [round(value, 6) for value in values],
            "verifier": expected_values,
            "match": len(values) == len(expected_values) and all(abs(a - b) <= 1e-6 for a, b in zip(values, expected_values)),
        }
    true_volume_comparisons = {}
    final_state = load_json(ACTIONS_OUT / "task1_default_feedback_state.json")
    for name, metric in clean_result["raw"]["metrics"].items():
        feedback_volume = final_state["containers"][name]["volume"]
        true_volume_comparisons[name] = {
            "feedback_volume_ul": round(feedback_volume, 6),
            "verifier_true_volume_ul": metric["true_volume_ul"],
            "match": abs(feedback_volume - metric["true_volume_ul"]) <= 1e-6,
        }
    low_pause_feedback = next(entry["public_feedback"] for entry in low_ledger if entry["action_type"] == "pause")
    write_json(ACTIONS_OUT / "task1_feedback_vs_verifier.json", {
        "measurement_comparisons": comparisons,
        "true_volume_comparisons": true_volume_comparisons,
        "all_measurements_match": all(item["match"] for item in comparisons.values()),
        "all_true_volumes_match": all(item["match"] for item in true_volume_comparisons.values()),
        "low_stock_pause_feedback": low_pause_feedback,
        "low_stock_pause_fields": {
            "status": low_pause_feedback.get("status"),
            "pause_required": low_pause_feedback.get("pause_required"),
            "retry_required": low_pause_feedback.get("retry_required"),
        },
        "low_stock_transfer_feedback": next(entry["public_feedback"] for entry in low_ledger if entry["action_type"] == "transfer"),
    })

    summary = {
        "commit": COMMIT,
        "generated_at": now(),
        "python": sys.version,
        "cases": rows,
        "passed": sum(1 for row in rows if row["probe_status"] == "passed"),
        "failed": sum(1 for row in rows if row["probe_status"] == "failed"),
        "ledger": {
            "default_entries": len(default_ledger),
            "low_stock_entries": len(low_ledger),
            "feedback_verifier_match": all(item["match"] for item in comparisons.values()) and all(item["match"] for item in true_volume_comparisons.values()),
        },
    }
    write_json(OUT / "summary.json", summary)
    print(json.dumps({
        "cases": len(rows),
        "passed": summary["passed"],
        "failed": summary["failed"],
        "failed_cases": [row["case"] for row in rows if row["probe_status"] == "failed"],
        "ledger": summary["ledger"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
