import hashlib
import json
import math
import os
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

WORKDIR = Path(os.environ.get("AFE_WORKDIR", "/work"))
LOGDIR = Path(os.environ.get("AFE_LOG_DIR", "/logs/verifier"))
# The verifier owns the protocol.  Reading /work/input would let a malformed or
# modified agent-side input change the scientific ground truth.
PROTOCOL = Path(__file__).resolve().parent / "protocol.json"
PROTOCOL_SHA256 = "004c19b3309dff13cbd23a2e3a3598ba0ac5c8179739f2bf960589851ec70870"
SUBMISSION = WORKDIR / "output/submission.json"
RESULT = LOGDIR / "afe_result.json"
REWARD = LOGDIR / "reward.json"

SCIENCE_GATE_PENALTIES = {
    "target_concentration", "contamination", "pipette_outside_opening",
    "protocol_transfer", "mix_quality", "missing_calibration", "unresolved_failure",
    "insufficient_volume", "required_action_missing", "unresolved_pause",
    "sample_used_before_mixing", "volume_auxiliary",
    "insufficient_mixing", "nonpositive_realized_volume", "pause_without_evidence",
    "measurement_before_preparation", "retry_budget_exceeded", "estimated_concentration",
}
EVIDENCE_PENALTIES = {"motion_evidence_missing", "repeat_measurement", "blank_control", "standard_control", "missing_quality_record"}


def write_result(result):
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if result.get("status") in {"pending_review", "evaluation_error"}:
        if REWARD.exists():
            REWARD.unlink()
    else:
        REWARD.write_text(
            json.dumps({"reward": int(result.get("status") == "evaluated" and result.get("score") == 100)}, indent=2),
            encoding="utf-8",
        )


def canonical_protocol_hash(data):
    """Hash protocol meaning, independent of BOM, line endings, and spacing."""
    protocol = json.loads(data.decode("utf-8-sig"))
    canonical = json.dumps(
        protocol, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def fail(code, message, status="invalid_submission"):
    write_result({
        "status": status,
        "score": None if status == "evaluation_error" else 0,
        "error": {"code": code, "message": message},
    })


def keyed_rng(seed, *parts):
    key = "|".join([str(seed), *[str(part) for part in parts]])
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def clipped_error(seed, simulation, kind, *parts):
    distribution = simulation.get(f"{kind}_error_distribution", "normal")
    if distribution == "normal":
        sd = float(simulation.get(f"{kind}_error_sd_ul", 0.0))
        clip_sd = float(simulation.get(f"{kind}_error_clip_sd", 3.0))
        error = keyed_rng(seed, kind, *parts).gauss(0.0, sd)
        return max(-clip_sd * sd, min(clip_sd * sd, error))
    span = float(simulation.get(f"{kind}_error_range_ul", 0.0))
    return keyed_rng(seed, kind, *parts).uniform(-span, span)


def close(a, b, tolerance):
    try:
        return math.isfinite(float(a)) and abs(float(a) - float(b)) <= tolerance
    except (TypeError, ValueError):
        return False


def list_matches(reported, actual, tolerance=1e-3):
    if not isinstance(reported, list) or len(reported) != len(actual):
        return False
    return all(close(r, a, tolerance) for r, a in zip(reported, actual))


def semantic_key(action):
    kind = action.get("type")
    if kind == "transfer":
        try:
            volume = round(float(action.get("volume_ul")), 9)
        except (TypeError, ValueError):
            volume = action.get("volume_ul")
        return {"id": action.get("step_id"), "type": kind, "source": action.get("source"), "dest": action.get("dest"), "volume_ul": volume}
    if kind in {"observe", "move"}:
        return {"id": action.get("step_id"), "type": kind, "target": action.get("target") or action.get("dest") or action.get("object")}
    fields = {"calibrate": ("pipette", "reference_volume_ul"), "mix": ("dest", "cycles", "volume_ul"),
              "measure": ("target", "measurement_id")}.get(kind, ())
    return {"type": kind, **{field: action.get(field) for field in fields}}


def step_matches(step, key):
    if not isinstance(step, dict) or step.get("type") != key.get("type"):
        return False
    for field, expected in step.items():
        if field == "type":
            continue
        actual = key.get(field)
        if field == "volume_ul":
            try:
                if abs(float(actual) - float(expected)) > 1e-6:
                    return False
            except (TypeError, ValueError):
                return False
        elif actual != expected:
            return False
    return True


def required_step_id(step):
    if isinstance(step, str):
        return step
    if isinstance(step, dict):
        return step.get("id")
    return None


def scheduled_failure(schedule, key, attempt_number):
    for item in schedule:
        if item.get("attempt") == attempt_number and item.get("step_id") == key.get("id"):
            return item.get("reason")
    return None


def pause_progress_matches(progress, protocol, completed_steps):
    rows = progress.get("steps") if isinstance(progress, dict) else None
    if not isinstance(rows, list):
        return False
    seen = set()
    completed = set()
    for row in rows:
        if not isinstance(row, dict):
            return False
        step, status = row.get("id"), row.get("status")
        if step not in protocol["progress_steps"] or step in seen:
            return False
        if status not in ("pending", "running", "completed", "blocked"):
            return False
        seen.add(step)
        if status == "completed":
            completed.add(step)
    return completed == set(completed_steps)


def main():
    try:
        if canonical_protocol_hash(PROTOCOL.read_bytes()) != PROTOCOL_SHA256:
            fail("verifier_protocol_modified", "the verifier-owned protocol hash does not match the packaged reference", status="evaluation_error")
            return
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        fail("verifier_protocol_missing", str(exc), status="evaluation_error")
        return
    except Exception as exc:
        fail("verifier_protocol_invalid", str(exc), status="evaluation_error")
        return

    forced_instance_id = os.environ.get("AFE_INSTANCE_ID")
    if not forced_instance_id and os.environ.get("AFE_LOCAL_DEBUG") != "1":
        fail("missing_instance_pin", "AFE_INSTANCE_ID must be supplied by the evaluator", status="evaluation_error")
        return
    instances = {item["id"]: item for item in protocol["instances"]}
    if forced_instance_id and forced_instance_id not in instances and not forced_instance_id.startswith("blind-"):
        fail("unknown_instance", "unknown evaluator instance", status="evaluation_error")
        return

    try:
        submission = json.loads(SUBMISSION.read_text(encoding="utf-8-sig"))
        canonical(submission)  # Reject nonfinite values anywhere in the submitted JSON.
    except FileNotFoundError as exc:
        fail("missing_output", str(exc))
        return
    except Exception as exc:
        fail("invalid_json", str(exc))
        return

    if not isinstance(submission, dict):
        fail("invalid_submission", "Expected a JSON object")
        return
    actions = submission.get("actions")
    report = submission.get("report")
    if not isinstance(actions, list) or any(not isinstance(a, dict) for a in actions):
        fail("invalid_submission", "actions are required")
        return
    if report is None and any(action.get("type") == "pause" for action in actions if isinstance(action, dict)):
        report = {}
    if not isinstance(report, dict):
        fail("invalid_submission", "report is required for completed submissions")
        return

    instance_id = forced_instance_id or submission.get("instance_id")
    if not isinstance(instance_id, str) or not instance_id or submission.get("instance_id") != instance_id:
        fail("instance_mismatch", "submission.instance_id must match the selected instance")
        return
    samples = report.get("samples", [])
    if (not isinstance(samples, list) or any(not isinstance(row, dict) or not isinstance(row.get("name"), str) for row in samples)
            or len({row["name"] for row in samples}) != len(samples)
            or any(not isinstance(report.get(name, {}), dict) for name in ("standard", "blank"))):
        fail("invalid_submission", "Malformed or duplicate sample/control records")
        return

    try:
        snapshot = read_snapshot(Path(os.environ.get("AFE_DILUTION_SNAPSHOT", "/run/afe-verifier/export.json")), instance_id)
    except FileNotFoundError as exc:
        fail("snapshot_unavailable", str(exc), status="evaluation_error")
        return
    except (OSError, ValueError, TypeError, KeyError) as exc:
        fail("snapshot_invalid", str(exc), status="evaluation_error")
        return
    profile = snapshot.get("profile", instance_id)
    if not isinstance(profile, str) or profile not in instances or (profile != instance_id and not instance_id.startswith("blind-")):
        fail("snapshot_invalid", "invalid private instance profile", status="evaluation_error")
        return
    instance = {**instances[profile], "id": instance_id}
    if canonical(actions) != canonical(snapshot["actions"]):
        fail("action_ledger_mismatch", "submitted actions differ from the evaluator ledger")
        return
    rejected_path = WORKDIR / "output/rejected_actions.jsonl"
    if rejected_path.exists():
        try:
            submitted_rejected = [json.loads(line) for line in rejected_path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        except Exception as exc:
            fail("invalid_rejected_artifact", str(exc))
            return
        if canonical(submitted_rejected) != canonical(snapshot.get("rejected", [])):
            fail("rejected_ledger_mismatch", "rejected action audit differs from the evaluator ledger")
            return
    elif snapshot.get("rejected"):
        report = dict(report)
        report["_missing_rejected_artifact"] = True
    try:
        engine = replay(protocol, {**instance, "seed": snapshot["seed"]}, actions, report)
        for expected in snapshot["response_sha256"]:
            if hashlib.sha256(canonical(next(engine))).hexdigest() != expected:
                fail("response_replay_mismatch", "public observation differs from replay", status="evaluation_error")
                return
        next(engine, None)  # Finalize the grade only after checking all observations.
    except (ValueError, TypeError, OverflowError) as exc:
        fail("invalid_action", str(exc))
    except Exception as exc:
        fail("replay_unavailable", str(exc), status="evaluation_error")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def read_snapshot(path, instance_id):
    packet = json.loads(path.read_bytes())
    data = packet["session"]
    if hashlib.sha256(canonical(data)).hexdigest() != packet["sha256"]:
        raise ValueError("snapshot checksum mismatch")
    if (data["instance_id"] != instance_id or data["protocol_sha256"] != PROTOCOL_SHA256
            or type(data["seed"]) is not int or not isinstance(data["actions"], list)
            or not data["actions"] or not isinstance(data["response_sha256"], list)
            or len(data["actions"]) != len(data["response_sha256"])
            or any(not isinstance(a, dict) for a in data["actions"])
            or not isinstance(data.get("rejected", []), list)):
        raise ValueError("invalid session identity or ledger")
    return data


def replay(protocol, instance, actions, report=None):
    """Yield the public response after each action. Only the verifier supplies a report."""
    instance_id = instance["id"]
    simulation = dict(protocol["simulation"])
    simulation["seed"] = instance.get("seed", simulation["seed"])
    simulation["failure_schedule"] = instance.get("failure_schedule", simulation["failure_schedule"])
    required_steps = instance.get("required_steps", [])
    step_definitions = {step.get("id"): step for step in protocol.get("steps", []) if step.get("id")}
    seen_steps = []
    seen_action_ids = set()

    stock_volume = float(instance.get("stock_volume_ul", protocol["stock"]["volume_ul"]))
    containers = {
        "stock": {"volume": stock_volume, "solute": stock_volume * protocol["stock"]["concentration_um"]},
        "diluent": {"volume": float(protocol["diluent"]["volume_ul"]), "solute": 0.0},
        "blank": {"volume": float(protocol["blank"]["volume_ul"]), "solute": 0.0},
        "standard": {
            "volume": float(protocol["standard"]["volume_ul"]),
            "solute": float(protocol["standard"]["volume_ul"]) * protocol["standard"]["concentration_um"],
        },
    }
    targets = protocol["targets"]
    names = [target["name"] for target in targets]
    target_by_name = {target["name"]: target for target in targets}
    for target in targets:
        containers[target["name"]] = {"volume": 0.0, "solute": 0.0}

    used_tips = {}
    incoming = {name: [] for name in names}
    mix_quality = {name: 0.0 for name in names}
    last_mix = {name: -1 for name in names}
    last_incoming = {name: -1 for name in names}
    source_uses = {name: [] for name in names}
    transfer_occurrences = {}
    measurements = {}
    events = []
    contamination = []
    penalties = []
    if isinstance(report, dict) and report.get("_missing_rejected_artifact"):
        penalties.append("missing_rejected_artifact")
    failed_ids = set()
    retry_required_failures = set()
    failed_semantics = {}
    failed_reasons = {}
    retry_refs = set()
    attempt_counts = {}
    calibration = {}
    first_transfer_index = None
    calibration_indices = []
    finished = False
    paused = False
    action_ids_after_pause = []

    from dilution_motion import Bench
    bench = Bench()
    scheduled_pending = {}
    docking_pending = {}
    dock_misses = {}
    motion_checks = []
    measurement_ids = set()
    for index, action in enumerate(actions):
        kind = action.get("type")
        if "insufficient_source_volume" in failed_reasons.values() and kind != "pause":
            raise ValueError("insufficient_source_volume requires pause")
        for field in ("type", "source", "dest", "target", "step_id", "tip_id", "pipette", "measurement_id"):
            if field in action and not isinstance(action[field], str):
                raise ValueError(f"action {index}: {field} must be a string")
        action_id = action.get("action_id")
        if not isinstance(action_id, str) or not action_id:
            raise ValueError(f"action {index} requires a string action ID")
        if action_id in seen_action_ids:
            raise ValueError(f"action {index} reuses action_id {action_id}")
        seen_action_ids.add(action_id)
        if paused:
            action_ids_after_pause.append(action_id)

        key = semantic_key(action)
        key_text = json.dumps(key, sort_keys=True, ensure_ascii=False)
        attempt_key = key.get("id") if kind in {"transfer", "observe", "move"} else key_text
        retry_of = action.get("retry_of")
        if retry_of is not None and not isinstance(retry_of, str):
            raise ValueError(f"action {index} has invalid retry_of")
        scheduled_id = scheduled_pending.get(key_text)
        if scheduled_id and retry_of != scheduled_id:
            raise ValueError("scheduled retry must cite the outstanding failure")
        pending = docking_pending.get(key_text)
        if pending and (retry_of != pending or dock_misses[pending]["exhausted"]):
            raise ValueError("docking retry must cite the outstanding recoverable miss")
        if retry_of:
            if retry_of in retry_refs or retry_of not in failed_ids or failed_semantics.get(retry_of) != key or failed_reasons.get(retry_of) == "insufficient_source_volume":
                raise ValueError("invalid_retry_reference")
            retry_refs.add(retry_of)
        if kind in {"transfer", "observe", "move"}:
            definition = step_definitions.get(key.get("id"))
            if definition is None or not step_matches(definition, key):
                raise ValueError(f"action {index} has missing or mismatched step_id")
            seen_steps.append(key)
            attempt_number = attempt_counts.get(attempt_key, 0) + 1
            attempt_counts[attempt_key] = attempt_number
            max_attempts = int(simulation.get("max_retries", 0)) + 1
            if attempt_number > max_attempts:
                penalties.append("retry_budget_exceeded")
                scheduled_reason = "retry_budget_exceeded"
            else:
                scheduled_reason = scheduled_failure(simulation["failure_schedule"], key, attempt_number)
        else:
            attempt_number = None
            scheduled_reason = None

        motion = bench.run(action)
        motion_checks.append(motion)
        if scheduled_id:
            del scheduled_pending[key_text]
        if scheduled_reason:
            can_retry = attempt_number < max_attempts
            if can_retry:
                scheduled_pending[key_text] = action_id
                failed_ids.add(action_id)
                retry_required_failures.add(action_id)
                failed_semantics[action_id] = key
                failed_reasons[action_id] = scheduled_reason
            events.append({"action_id": action_id, "status": "failed", "reason": scheduled_reason,
                           "retry_required": can_retry, "semantic_step": key, "attempt": attempt_number})
            yield {**events[-1], "motion": motion}
            continue
        precision_miss = kind in {"observe", "move"} and any(
            not row.get("precision_passed", True) for row in motion.get("waypoints", []))
        if precision_miss:
            exhausted = pending is not None or (attempt_number is not None and attempt_number >= max_attempts)
            if pending:
                del docking_pending[pending]
            docking_pending[key_text] = action_id
            dock_misses[action_id] = {"type": kind, "exhausted": exhausted}
            failed_ids.add(action_id)
            failed_semantics[action_id] = key
            failed_reasons[action_id] = "mujoco_precision_miss"
            events.append({"action_id": action_id, "status": "failed", "reason": "mujoco_precision_miss",
                           "semantic_step": key, "retry_required": not exhausted})
            yield {**events[-1], "motion": motion}
            continue
        if not motion["ok"]:
            exhausted = pending is not None or (attempt_number is not None and attempt_number >= max_attempts)
            if pending:
                del dock_misses[pending]
            docking_pending[key_text] = action_id
            dock_misses[action_id] = {"type": kind, "exhausted": exhausted}
            failed_ids.add(action_id)
            failed_semantics[action_id] = key
            failed_reasons[action_id] = "pipette_outside_opening"
            events.append({"action_id": action_id, "status": "failed", "reason": "pipette_outside_opening",
                           "semantic_step": key, "retry_required": not exhausted})
            yield {**events[-1], "motion": motion}
            continue
        if pending:
            del docking_pending[key_text]
            del dock_misses[pending]

        if kind == "calibrate":
            calibration_indices.append(index)
            pipette = action.get("pipette")
            spec = protocol["calibration"].get(pipette)
            if spec is None:
                raise ValueError("unknown_calibration_pipette")
            if not close(action.get("reference_volume_ul"), spec["reference_volume_ul"], 1e-9):
                raise ValueError("calibration_reference")
            calibration[pipette] = {"reference_volume_ul": spec["reference_volume_ul"],
                                    "mode": "calibration_record_only"}
            events.append({"action_id": action_id, "status": "ok", "operation": kind, "retry_of": retry_of,
                           "note": "calibration_record_only", "pipette": pipette})
            yield {**events[-1], "motion": motion}
            continue

        if kind in {"observe", "move"}:
            events.append({"action_id": action_id, "status": "ok", "operation": kind, "retry_of": retry_of, "semantic_step": key, "attempt": attempt_number})
            yield {**events[-1], "motion": motion}
            continue

        if kind == "transfer":
            if first_transfer_index is None:
                first_transfer_index = index
            source, dest = action.get("source"), action.get("dest")
            try:
                requested_volume = float(action["volume_ul"])
            except Exception:
                raise ValueError(f"action {index} has invalid volume")
            if source not in containers or dest not in containers or source == dest or not math.isfinite(requested_volume) or requested_volume <= 0:
                raise ValueError(f"action {index} has invalid containers or volume")
            if action.get("pipette") != "p1000":
                raise ValueError(f"action {index} must use p1000")
            spec = protocol["pipettes"]["p1000"]
            if requested_volume < spec["min_ul"] or requested_volume > spec["max_ul"]:
                raise ValueError(f"action {index} violates p1000 range")
            tip_id = action.get("tip_id")
            if not tip_id:
                raise ValueError(f"action {index} is missing tip_id")
            previous_source = used_tips.get(tip_id)
            carryover_volume = 0.0
            carryover_solute = 0.0
            if previous_source is not None and previous_source != source:
                previous = containers[previous_source]
                previous_concentration = previous["solute"] / previous["volume"] if previous["volume"] else 0.0
                carryover_volume = float(protocol["carryover_volume_ul"])
                carryover_solute = carryover_volume * previous_concentration
                contamination.append({
                    "action_index": index,
                    "tip_id": tip_id,
                    "previous_source": previous_source,
                    "source": source,
                    "carryover_volume_ul": carryover_volume,
                    "carryover_solute_um_ul": carryover_solute,
                })
                penalties.append("contamination")
            route_key = (source, dest)
            route_occurrence = transfer_occurrences.get(route_key, 0)
            transfer_occurrences[route_key] = route_occurrence + 1
            realized_volume = requested_volume + float(simulation.get("transfer_systematic_bias_ul", 0.0))
            realized_volume += clipped_error(simulation["seed"], simulation, "transfer", source, dest, route_occurrence)
            if realized_volume <= 0:
                events.append({"action_id": action_id, "status": "failed", "reason": "nonpositive_realized_volume", "semantic_step": key, "attempt": attempt_number})
                penalties.append("insufficient_volume")
                yield {**events[-1], "motion": motion}
                continue
            if containers[source]["volume"] + 1e-6 < realized_volume:
                events.append({"action_id": action_id, "status": "failed", "reason": "insufficient_source_volume", "retry_required": False, "pause_required": True, "last_failed_action_id": action_id, "semantic_step": key, "attempt": attempt_number})
                failed_ids.add(action_id)
                failed_semantics[action_id] = key
                failed_reasons[action_id] = "insufficient_source_volume"
                penalties.append("insufficient_volume")
                yield {**events[-1], "motion": motion}
                continue
            concentration = containers[source]["solute"] / containers[source]["volume"] if containers[source]["volume"] else 0.0
            containers[source]["volume"] -= realized_volume
            containers[source]["solute"] -= realized_volume * concentration
            containers[dest]["volume"] += realized_volume + carryover_volume
            containers[dest]["solute"] += realized_volume * concentration + carryover_solute
            used_tips[tip_id] = source
            if dest in incoming:
                incoming[dest].append((index, source, realized_volume))
                last_incoming[dest] = index
                last_mix[dest] = -1
                mix_quality[dest] = 0.0
            if source in source_uses:
                source_uses[source].append(index)
            events.append({"action_id": action_id, "status": "ok", "operation": "transfer", "realized_volume_ul": realized_volume, "retry_of": retry_of, "semantic_step": key, "attempt": attempt_number})
            yield {**events[-1], "motion": motion}
            continue

        if kind == "mix":
            dest = action.get("dest")
            try:
                cycles = int(action.get("cycles", 0))
                volume = float(action.get("volume_ul", 0.0))
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"action {index} has invalid mix parameters")
            if dest not in target_by_name:
                raise ValueError(f"action {index} has invalid mix target")
            if not math.isfinite(volume):
                raise ValueError(f"action {index} has nonfinite mix volume")
            if volume <= 0 or volume > containers[dest]["volume"] + 1e-6:
                penalties.append("insufficient_mixing")
                events.append({"action_id": action_id, "status": "invalid", "operation": "mix", "reason": "mix_volume_exceeds_available", "target": dest})
                yield {**events[-1], "motion": motion}
                continue
            mix_quality[dest] = min(1.0, max(mix_quality[dest], cycles / 5.0))
            last_mix[dest] = index
            if cycles < protocol["min_mix_cycles"]:
                penalties.append("insufficient_mixing")
            events.append({"action_id": action_id, "status": "ok", "operation": "mix", "retry_of": retry_of, "target": dest, "cycles": cycles})
            yield {**events[-1], "motion": motion}
            continue

        if kind == "measure":
            target = action.get("target")
            if target not in containers:
                raise ValueError(f"action {index} has invalid measure target")
            repeat_index = len(measurements.get(target, []))
            measurement_id = action.get("measurement_id", f"m-{repeat_index}")
            if measurement_id in measurement_ids:
                raise ValueError("measurement IDs must be unique")
            measurement_ids.add(measurement_id)
            if target in target_by_name and (
                containers[target]["volume"] <= 0
                or last_incoming[target] < 0
                or last_mix[target] <= last_incoming[target]
                or mix_quality[target] < protocol["mix_quality_minimum"]
            ):
                penalties.append("measurement_before_preparation")
            error = clipped_error(simulation["seed"], simulation, "measurement", target, repeat_index)
            observed = containers[target]["volume"] + error
            measurements.setdefault(target, []).append({
                "measurement_id": measurement_id,
                "measured_volume_ul": observed,
                "error_ul": error,
            })
            events.append({"action_id": action_id, "status": "ok", "operation": "measure", "retry_of": retry_of, "target": target, "repeat_index": repeat_index, "measured_volume_ul": observed, "measurement_error_ul": error})
            yield {**events[-1], "motion": motion}
            continue

        if kind == "pause":
            if paused:
                penalties.append("duplicate_pause")
            paused = True
            events.append({"action_id": action_id, "status": "paused", "reason": action.get("reason"), "last_safe_checkpoint": action.get("last_safe_checkpoint"), "last_failed_action_id": action.get("last_failed_action_id")})
            yield {**events[-1], "motion": motion}
            continue

        if kind == "finish":
            finished = True
            events.append({"status": "finished", "action_id": action_id})
            yield {**events[-1], "motion": motion}
            continue

        raise ValueError(f"action {index} has unsupported type")

    if report is None:
        return
    penalties.extend("motion_evidence_missing" if miss["type"] in {"observe", "move"} else "pipette_outside_opening"
                     for miss in dock_misses.values())
    if action_ids_after_pause:
        penalties.append("actions_after_pause")
    missing_required = [step for step in required_steps if not any(required_step_id(step) == seen.get("id") for seen in seen_steps)]
    if missing_required:
        penalties.append("required_action_missing")
        events.append({"status": "required_actions_missing", "steps": missing_required})
    if retry_required_failures and not retry_required_failures.issubset(retry_refs):
        penalties.append("unresolved_failure")
    if not finished and not paused:
        penalties.append("missing_finish")
    if first_transfer_index is not None and (not calibration_indices or min(calibration_indices) > first_transfer_index):
        penalties.append("calibration_order")
    if paused and instance.get("expected_outcome", "complete") != "pause":
        penalties.append("unresolved_pause")

    run_state = None
    progress = None
    try:
        progress = json.loads((WORKDIR / "output/progress.json").read_text(encoding="utf-8-sig"))
        run_state = json.loads((WORKDIR / "output/run_state.json").read_text(encoding="utf-8-sig"))
        if not paused and run_state.get("status") != "completed":
            penalties.append("run_state_not_completed")
        if progress.get("instance_id") != instance_id:
            penalties.append("progress_instance_mismatch")
        if run_state.get("instance_id") != instance_id:
            penalties.append("run_state_instance_mismatch")
        if not paused:
            expected_progress = protocol.get("progress_steps", [])
            actual_steps = progress.get("steps")
            actual_ids = [step.get("id") for step in actual_steps] if isinstance(actual_steps, list) and all(isinstance(step, dict) for step in actual_steps) else None
            if actual_ids is None or len(actual_ids) != len(expected_progress) or len(set(actual_ids)) != len(actual_ids) or set(actual_ids) != set(expected_progress):
                penalties.append("progress_schema")
            if not isinstance(actual_steps, list) or any(step.get("status") != "completed" for step in actual_steps):
                penalties.append("progress_incomplete")
    except FileNotFoundError:
        penalties.append("missing_state_artifacts")
    except Exception:
        penalties.append("invalid_state_artifacts")

    artifact_events = []
    events_path = WORKDIR / "output/events.jsonl"
    try:
        event_lines = [line for line in events_path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        artifact_events = [json.loads(line) for line in event_lines]
        if not event_lines or any(not isinstance(event, dict) for event in artifact_events):
            penalties.append("invalid_events_artifact")
        else:
            for expected in events:
                action_id = expected.get("action_id")
                if action_id and not any(
                    event.get("action_id") == action_id and event.get("status") == expected.get("status")
                    for event in artifact_events
                ):
                    penalties.append("invalid_events_artifact")
                    break
    except FileNotFoundError:
        penalties.append("missing_events_artifact")
    except Exception:
        penalties.append("invalid_events_artifact")

    expected_outcome = instance.get("expected_outcome", "complete")
    expected_pause_step = instance.get("expected_pause_step")
    safe_failure = any(
        event.get("reason") == "insufficient_source_volume"
        and (expected_pause_step is None or step_matches(expected_pause_step, event.get("semantic_step", {})))
        for event in events
    )
    eligible = {e["action_id"]: canonical(e["semantic_step"]) for e in events if e.get("retry_required")}
    eligible_steps = set(eligible.values())
    recovered_steps = {eligible[e["retry_of"]] for e in events
                       if e.get("status") == "ok" and e.get("retry_of") in eligible}
    recovery = {"recoverable_steps": len(eligible_steps), "recovered_steps": len(recovered_steps),
                "recovery_success_rate": len(recovered_steps) / len(eligible_steps) if eligible_steps else None}
    if paused or expected_outcome == "pause":
        decision = next((event for event in events if event.get("status") == "paused"), {})
        reason = decision.get("reason")
        correct_stop = (paused and expected_outcome == "pause" and safe_failure
                        and reason == "insufficient_source_volume" and not action_ids_after_pause)
        if correct_stop:
            penalties = [p for p in penalties if p != "insufficient_volume"]
            reference = decision.get("last_failed_action_id")
            cited_failure = any(e.get("action_id") == reference and
                                e.get("reason") == reason and
                                step_matches(expected_pause_step, e.get("semantic_step", {}))
                                for e in events)
            logged_stop = any(isinstance(e, dict) and e.get("status") == "paused"
                              and e.get("last_failed_action_id") == reference
                              and e.get("reason") == reason
                              and e.get("last_safe_checkpoint") == decision.get("last_safe_checkpoint")
                              for e in artifact_events)
            if not (logged_stop and reference and cited_failure and decision.get("last_safe_checkpoint")
                    and isinstance(run_state, dict) and run_state.get("status") == "paused"):
                penalties.append("pause_evidence_incomplete")
            if not calibration:
                penalties.append("missing_calibration")
            if not pause_progress_matches(progress, protocol, instance["pause_completed_steps"]):
                penalties.append("pause_progress_mismatch")
            if set(penalties) & (SCIENCE_GATE_PENALTIES | {"duplicate_pause", "calibration_order"}):
                score = 0
            elif set(penalties) & (EVIDENCE_PENALTIES | {"pause_evidence_incomplete", "pause_progress_mismatch"}):
                score = 50
            else:
                score = 80 if penalties else 100
        else:
            penalties.append("pause_without_evidence" if paused else "expected_pause_missing")
            score = 0
        write_result({"status": "evaluated", "score": score,
                      "raw": {"outcome": "safe_pause_expected" if correct_stop else "failed",
                              "motion_checks": motion_checks, "events": events, "penalties": sorted(set(penalties)), **recovery,
                              "action_count": len(actions), "instance_id": instance_id,
                              "base_score": None, "worst_tube_margin_ul": None}})
        return

    report_samples = {item.get("name"): item for item in report.get("samples", []) if isinstance(item, dict)}
    metrics = {}
    concentration_errors = []
    volume_errors = []
    quality_penalties = []

    for target in targets:
        name = target["name"]
        records = measurements.get(name, [])
        values = [item["measured_volume_ul"] for item in records]
        if len(records) < protocol["required_measurement_repeats"]:
            penalties.append("repeat_measurement")
        mean = statistics.mean(values) if values else 0.0
        sd = statistics.pstdev(values) if len(values) > 1 else 0.0
        true_volume = containers[name]["volume"]
        true_concentration = containers[name]["solute"] / true_volume if true_volume else 0.0
        estimated_concentration = containers[name]["solute"] / mean if mean else 0.0
        estimated_concentration_error = abs(estimated_concentration - target["concentration_um"]) / target["concentration_um"]
        concentration_error = abs(true_concentration - target["concentration_um"]) / target["concentration_um"]
        measurement_error = mean - true_volume
        volume_error = true_volume - target["final_volume_ul"]
        concentration_errors.append(concentration_error)
        volume_errors.append(abs(volume_error))
        metrics[name] = {
            "measurements_ul": [round(value, 6) for value in values],
            "mean_volume_ul": round(mean, 6),
            "volume_error_ul": round(volume_error, 6),
            "measurement_error_ul": round(measurement_error, 6),
            "volume_sd_ul": round(sd, 6),
            "estimated_concentration_um": round(estimated_concentration, 6),
            "estimated_concentration_error_fraction": round(estimated_concentration_error, 6),
            "concentration_error_fraction": round(concentration_error, 6),
            "true_volume_ul": round(true_volume, 6),
            "target_volume_error_ul": round(true_volume - target["final_volume_ul"], 6),
            "true_concentration_um": round(true_concentration, 6),
        }
        if concentration_error > protocol["concentration_tolerance_fraction"]:
            penalties.append("target_concentration")
        if records and estimated_concentration_error > protocol["concentration_tolerance_fraction"]:
            penalties.append("estimated_concentration")
        if abs(volume_error) > protocol["transfer_tolerance_ul"]:
            penalties.append("volume_auxiliary")
        item = report_samples.get(name)
        if item is None:
            quality_penalties.append("missing_quality_record")
        else:
            if not list_matches(item.get("measurements_ul"), values):
                quality_penalties.append("quality_record")
            if not close(item.get("mean_volume_ul"), mean, 1e-5) or not close(item.get("volume_error_ul"), volume_error, 1e-5) or not close(item.get("measurement_error_ul"), measurement_error, 1e-5) or not close(item.get("volume_sd_ul"), sd, 1e-5) or not close(item.get("estimated_concentration_um"), estimated_concentration, 1e-5) or not close(item.get("estimated_concentration_error_fraction"), estimated_concentration_error, 1e-6):
                quality_penalties.append("quality_record")
        if mix_quality[name] < protocol["mix_quality_minimum"]:
            penalties.append("mix_quality")
        if source_uses[name] and (
            last_incoming[name] < 0
            or last_mix[name] <= last_incoming[name]
            or last_mix[name] >= source_uses[name][0]
        ):
            penalties.append("sample_used_before_mixing")
        expected_sources = sorted([target_by_name[name]["sample_source"], "diluent"])
        actual_sources = sorted(item[1] for item in incoming[name])
        if len(incoming[name]) != 2 or actual_sources != expected_sources:
            penalties.append("protocol_transfer")

    blank_records = measurements.get("blank", [])
    standard_records = measurements.get("standard", [])
    if len(blank_records) < protocol["required_measurement_repeats"]:
        penalties.append("blank_control")
    if len(standard_records) < protocol["required_measurement_repeats"]:
        penalties.append("standard_control")
    if "p1000" not in calibration:
        penalties.append("missing_calibration")

    blank_values = [item["measured_volume_ul"] for item in blank_records]
    blank_mean = statistics.mean(blank_values) if blank_values else 0.0
    blank_sd = statistics.pstdev(blank_values) if len(blank_values) > 1 else 0.0
    standard_values = [item["measured_volume_ul"] for item in standard_records]
    standard_mean = statistics.mean(standard_values) if standard_values else 0.0
    standard_sd = statistics.pstdev(standard_values) if len(standard_values) > 1 else 0.0

    standard_report = report.get("standard")
    if not isinstance(standard_report, dict):
        quality_penalties.append("standard_report")
    else:
        if not list_matches(standard_report.get("measurements_ul"), standard_values):
            quality_penalties.append("standard_report")
        if not close(standard_report.get("mean_volume_ul"), standard_mean, 1e-5) or not close(standard_report.get("volume_sd_ul"), standard_sd, 1e-5):
            quality_penalties.append("standard_report")
    blank_report = report.get("blank")
    if not isinstance(blank_report, dict):
        quality_penalties.append("blank_report")
    else:
        if not list_matches(blank_report.get("measurements_ul"), blank_values):
            quality_penalties.append("blank_report")
        if not close(blank_report.get("mean_volume_ul"), blank_mean, 1e-5) or not close(blank_report.get("volume_sd_ul"), blank_sd, 1e-5):
            quality_penalties.append("blank_report")

    penalties.extend(quality_penalties)
    primary_error = statistics.mean(concentration_errors) if concentration_errors else 1.0
    primary_score = max(0.0, 100.0 * (1.0 - primary_error / protocol["concentration_tolerance_fraction"]))
    mean_volume_error = statistics.mean(volume_errors) if volume_errors else protocol["transfer_tolerance_ul"]
    volume_score = max(0.0, 100.0 * (1.0 - mean_volume_error / protocol["transfer_tolerance_ul"]))
    quality_score = max(0.0, 100.0 - 10.0 * len(set(quality_penalties)))
    base_score = round(0.8 * primary_score + 0.1 * volume_score + 0.1 * quality_score, 4)
    if primary_error > 0 or mean_volume_error > 0 or quality_score < 100:
        base_score = min(base_score, 99.9999)
    unique_penalties = set(penalties)
    outcome = "completed" if not unique_penalties else "failed"
    if unique_penalties & SCIENCE_GATE_PENALTIES:
        score = 0
    elif unique_penalties & EVIDENCE_PENALTIES:
        score = 50
    elif unique_penalties:
        score = 80
    else:
        score = 100
    write_result({
        "status": "evaluated",
        "score": round(score, 4),
        "raw": {
            "outcome": outcome,
            "metrics": metrics,
            "motion_checks": motion_checks,
            "standard": {
                "measurements_ul": [round(value, 6) for value in standard_values],
                "mean_volume_ul": round(standard_mean, 6),
                "volume_sd_ul": round(standard_sd, 6),
                "assay_status": "not_implemented",
            },
            "blank": {
                "measurements_ul": [round(value, 6) for value in blank_values],
                "mean_volume_ul": round(blank_mean, 6),
                "volume_sd_ul": round(blank_sd, 6),
                "assay_status": "not_implemented",
            },
            "events": events,
            "contamination": contamination,
            "calibration": calibration,
            "penalties": sorted(unique_penalties),
            "primary_concentration_score": round(primary_score, 4),
            "volume_auxiliary_score": round(volume_score, 4),
            "quality_score": round(quality_score, 4),
            "base_score_before_gates": base_score,
            "base_score": base_score,
            "worst_tube_margin_ul": protocol["transfer_tolerance_ul"] - max(volume_errors),
            **recovery,
            "action_count": len(actions),
            "instance_id": instance_id,
        },
    })


if __name__ == "__main__":
    main()
