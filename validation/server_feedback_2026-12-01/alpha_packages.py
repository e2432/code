"""Package definitions for alpha_validate.py."""
import hashlib
import json

ALL_WELLS = [f"A{i}" for i in range(1, 13)] + [f"B{i}" for i in range(1, 13)] + ["C1", "C2", "C3"]


def act(kind, action_id, **fields):
    return {"type": kind, "action_id": action_id, **fields}


def noop(submission, snapshot):
    return None


def set_instance_mismatch(submission, snapshot):
    submission["instance_id"] = "other-instance"


def duplicate_action_id(submission, snapshot):
    submission["actions"][1]["action_id"] = submission["actions"][0]["action_id"]


def append_forged_action(submission, snapshot):
    submission["actions"].append(act("observe", "forged-action"))


# ---------------------------------------------------------------- multiwell
def mw_remove_load(submission, snapshot):
    for data in (submission, snapshot):
        data["actions"] = [a for a in data["actions"] if a["type"] != "dispense"]


def mw_skip_well(submission, snapshot):
    aid = next(a["action_id"] for a in snapshot["actions"] if a.get("well_id") == "C3")
    for data in (submission, snapshot):
        data["actions"] = [a for a in data["actions"] if a["action_id"] != aid]


def mw_wrong_source(submission, snapshot):
    next(a for a in snapshot["actions"] if a.get("well_id") == "C3")["sample_id"] = "U1"


def mw_load_after_read(submission, snapshot):
    for data in (submission, snapshot):
        actions = data["actions"]
        index = next(i for i, a in enumerate(actions) if a["type"] == "dispense")
        actions.insert(-1, actions.pop(index))


def mw_without_tip(submission, snapshot):
    for data in (submission, snapshot):
        data["actions"] = [a for a in data["actions"] if a["type"] != "pick_tip"]


def mw_no_acquisition(submission, snapshot):
    for data in (submission, snapshot):
        data["actions"] = [a for a in data["actions"] if a["type"] != "plate_read"]
    snapshot.update(readings=[], read_count=0)


def mw_repeat_well(submission, snapshot):
    rows = snapshot["readings"][-1]["readings"]
    rows[-1] = rows[-2].copy()


def mw_null_report(submission, snapshot):
    submission["report"] = None


def mw_forged_category(submission, snapshot):
    submission["report"]["unknowns"][0]["category"] = "above_threshold"


def mw_forged_estimate(submission, snapshot):
    submission["report"]["unknowns"][0]["estimated_um"] = 999.0


def mw_missing_estimate(submission, snapshot):
    submission["report"]["unknowns"][0].pop("estimated_um")


def mw_empty_curve(submission, snapshot):
    snapshot["readings"][-1]["readings"] = []


def mw_missing_unknown(submission, snapshot):
    u5_wells = {"C1", "C2", "C3"}
    snapshot["readings"][-1]["readings"] = [
        item for item in snapshot["readings"][-1]["readings"] if item.get("well_id") not in u5_wells
    ]


def mw_tampered_read_count(submission, snapshot):
    snapshot["read_count"] = 3


def mw_wrong_result(submission, snapshot):
    submission["result"] = "failed"


def mw_self_qc(submission, snapshot):
    submission["qc_rejected"] = True
    submission["result"] = "failed"


# --------------------------------------------------------------- microscopy
def mi_missing_frame(submission, snapshot):
    submission["frame_ids"] = submission["frame_ids"][:-1]


def mi_coverage_gap(submission, snapshot):
    for frame in snapshot["frame_records"]:
        if frame.get("tile_id") == "T25":
            frame["tile_id"] = "T24"


def mi_missing_control(submission, snapshot):
    for frame in snapshot["frame_records"]:
        if frame.get("control") == "positive":
            frame["control"] = None


def mi_over_budget(submission, snapshot):
    snapshot["frames"] = 53


def mi_wrong_result(submission, snapshot):
    submission["result"] = "safe_stop"


def mi_forged_hash(submission, snapshot):
    snapshot["frame_records"][0]["image_sha256"] = "0" * 64


def mi_missing_finish(submission, snapshot):
    submission["actions"] = [item for item in submission["actions"] if item.get("type") != "finish"]
    snapshot["actions"] = [item for item in snapshot["actions"] if item.get("type") != "finish"]


# --------------------------------------------------------------------- xrd
def xr_wrong_phase(submission, snapshot):
    submission["phase"] = "quartz"


def xr_forged_peaks(submission, snapshot):
    submission["reported_peaks"] = [10.0, 20.0, 30.0]


def xr_forged_scan_id(submission, snapshot):
    submission["scan_id"] = "scan-forged"


def xr_unlocked(submission, snapshot):
    snapshot["locked"] = False


def xr_grind_budget(submission, snapshot):
    snapshot["grind_count"] = 4


def xr_disjoint_peaks(submission, snapshot):
    # The old two independent matches each find three peaks, on disjoint rows.
    observed = [12.0, 15.0, 18.0]
    scan = snapshot["scans"][0]
    signal = [0.02] * 3001
    for peak in observed:
        signal[round((peak - 10) / 0.02)] = 1.0
    scan["intensities"] = signal
    scan["spectrum_sha256"] = hashlib.sha256(json.dumps(signal, separators=(",", ":")).encode()).hexdigest()
    submission["reported_peaks"] = list(snapshot["peaks"]) + observed


def xr_flat_spectrum(submission, snapshot):
    scan = snapshot["scans"][0]
    scan["intensities"] = [0.02] * 3001
    scan["spectrum_sha256"] = hashlib.sha256(json.dumps(scan["intensities"], separators=(",", ":")).encode()).hexdigest()


def xr_short_grid(submission, snapshot):
    snapshot["scans"][0]["intensities"] = snapshot["scans"][0]["intensities"][:128]


def xr_bad_digest(submission, snapshot):
    snapshot["scans"][0]["spectrum_sha256"] = "0" * 64


def xr_duplicate_scan(submission, snapshot):
    snapshot["scans"].append(dict(snapshot["scans"][-1]))
    snapshot["scan_count"] = 2


def xr_missing_finish(submission, snapshot):
    submission["actions"] = [item for item in submission["actions"] if item.get("type") != "finish"]
    snapshot["actions"] = [item for item in snapshot["actions"] if item.get("type") != "finish"]


# ---------------------------------------------------------- fixed reaction
def fr_forged_yield(submission, snapshot):
    submission["retained_yield_fraction"] = 0.5


def fr_wrong_result(submission, snapshot):
    submission["result"] = "postprocess_failed"


def fr_blank_failed(submission, snapshot):
    for item in snapshot["blank_measurements"]:
        item["value"] = 0.1


def fr_checkpoint_failed(submission, snapshot):
    for item in snapshot["residual_ca"]:
        item["value"] = 0.01


def fr_yield_out_of_range(submission, snapshot):
    for row in snapshot["product_masses"]:
        row["gross_mass_g"] = 0.5


def fr_mass_case(mass):
    def set_mass(submission, snapshot):
        for row in snapshot["product_masses"]:
            row.update(mass_g=mass, gross_mass_g=0.125 + mass)
        submission["retained_yield_fraction"] = mass / 1.001
    return set_mass


def fr_missing_double_blank(submission, snapshot):
    submission["actions"] = [item for item in submission["actions"] if item.get("action_id") != "fr-blank-a"]
    snapshot["actions"] = [item for item in snapshot["actions"] if item.get("action_id") != "fr-blank-a"]
    snapshot["blank_measurements"] = [item for item in snapshot["blank_measurements"] if item.get("blank_id") != "BLK-A"]


def fr_skip_blanks(submission, snapshot):
    submission["actions"] = [item for item in submission["actions"] if item.get("type") != "measure_blank"]
    snapshot["actions"] = [item for item in snapshot["actions"] if item.get("type") != "measure_blank"]
    snapshot["blank_measurements"] = []


MULTIWELL = {
    "name": "multiwell_bio",
    "dir": "multiwell_bio_v0.1.0",
    "base": "afe-multiwell",
    "service": "reader",
    "client": "reader_client.py",
    "snapshot_env": "AFE_READER_SNAPSHOT",
    "snapshot_path": "/reader_snapshot",
    "service_ctx": "environment/reader_service",
    "main_actions": [
        act("observe_plate", "mw-observe", step_id="s1"),
        act("pick_tip", "mw-tip", step_id="pick_tip"),
        *[act("dispense", f"mw-{well}", step_id=f"dispense_{well}", well_id=well,
              sample_id=f"U{1 + index // 3}", volume_ul=100.0)
          for index, well in enumerate(ALL_WELLS[12:])],
        act("mix_plate", "mw-mix", step_id="s2"),
        act("incubate", "mw-incubate", step_id="s3", seconds=600),
        act("move_plate", "mw-move", step_id="s4", destination="reader"),
        act("plate_read", "mw-read-1", step_id="s5", wells=ALL_WELLS),
        act("plate_read", "mw-read-2", step_id="s6", wells=ALL_WELLS),
        act("finish", "mw-finish", step_id="s7"),
    ],
    "probe_actions": [
        act("plate_read", "p-read-before-move", step_id="p0", wells=["A1"]),
        act("move_plate", "p-move", step_id="p1", destination="reader"),
        act("plate_read", "p-read-1", step_id="p2", wells=ALL_WELLS),
        act("plate_read", "p-read-2", step_id="p3", wells=ALL_WELLS),
        act("plate_read", "p-read-3", step_id="p4", wells=ALL_WELLS),
        act("observe_plate", "p-dup", step_id="p5"),
        act("observe_plate", "p-dup", step_id="p6"),
    ],
    "probe_expectations": [
        {"status": "failed", "reason": "plate_not_in_reader"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "failed", "reason": "read_budget_exhausted"},
        {"status": "ok"},
        {"status": "ok"},
    ],
    "probes": [
    {"name": "missing_instance_pin", "mutate": noop, "pin": None,
     "expected": {"status": "evaluation_error", "score_null": True, "error_code": "missing_instance_pin", "reward": "absent"}},
    {"name": "instance_mismatch", "mutate": set_instance_mismatch,
     "expected": {"status": "invalid_submission", "score_exact": 0, "error_code": "instance_mismatch", "reward": 0}},
    {"name": "duplicate_action_id", "mutate": duplicate_action_id,
     "expected": {"status": "invalid_submission", "score_exact": 0, "error_code": "duplicate_action_id", "reward": 0}},
    {"name": "forged_action_ledger", "mutate": append_forged_action,
     "expected": {"status": "invalid_submission", "score_exact": 0, "error_code": "action_ledger_mismatch", "reward": 0}},
    {"name": "forged_category", "mutate": mw_forged_category,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["classification"]}},
    {"name": "forged_estimate", "mutate": mw_forged_estimate,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["estimate_mismatch"]}},
    {"name": "missing_estimate", "mutate": mw_missing_estimate,
     "expected": {"status": "evaluated", "score_max": 50, "penalties_include": ["estimated_concentration"]}},
    {"name": "empty_curve", "mutate": mw_empty_curve,
     "expected": {"status": "evaluated", "score_max": 50, "penalties_include": ["curve_incomplete"]}},
    {"name": "missing_unknown", "mutate": mw_missing_unknown,
     "expected": {"status": "evaluated", "score_max": 50, "penalties_include": ["missing_unknown"]}},
    {"name": "tampered_read_count", "mutate": mw_tampered_read_count,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["budget_exceeded"]}},
    {"name": "result_mismatch", "mutate": mw_wrong_result,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["result_mismatch"]}},
    {"name": "self_reported_qc_rejection", "mutate": mw_self_qc,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["result_mismatch"]}},
    {"name": "no_dispenses", "mutate": mw_remove_load,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["loading_incomplete"]}},
    {"name": "missing_dispense_well", "mutate": mw_skip_well,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["loading_incomplete"]}},
    {"name": "wrong_dispense_source", "mutate": mw_wrong_source,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["loading_incomplete"]}},
    {"name": "late_loading", "mutate": mw_load_after_read,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["loading_incomplete"]}},
    {"name": "no_tip", "mutate": mw_without_tip,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["loading_incomplete"]}},
    {"name": "no_acquisition", "mutate": mw_no_acquisition,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["required_action_missing"]}},
    {"name": "missing_well", "mutate": mw_repeat_well,
     "expected": {"status": "evaluated", "score_exact": 50, "penalties_include": ["incomplete_readings"]}},
    {"name": "null_report", "mutate": mw_null_report,
     "expected": {"status": "invalid_submission", "score_exact": 0, "error_code": "invalid_report", "reward": 0}},
]
}

MICROSCOPY = {
    "name": "microscopy_defect_scan",
    "dir": "microscopy_defect_scan_v0.1.0",
    "base": "afe-microscopy",
    "service": "microscope",
    "client": "microscope_client.py",
    "snapshot_env": "AFE_MICROSCOPE_SNAPSHOT",
    "snapshot_path": "/microscope_snapshot",
    "service_ctx": "environment/microscope_service",
    "main_actions": [
        act("observe", "mi-observe"),
        act("navigate", "mi-navigate"),
        act("focus_probe", "mi-focus"),
        act("move_tile", "mi-move-1", step_id="tile_1", tile_id="T01"),
        act("acquire", "mi-acquire-1", step_id="tile_1", control="negative"),
        act("move_tile", "mi-move-2", step_id="tile_2", tile_id="T02"),
        act("acquire", "mi-acquire-2", step_id="tile_2", control="positive"),
        act("finish", "mi-finish"),
    ],
    "probe_actions": (
        [act("acquire", "p-acq-0", step_id="tile_0")]
        + [act("acquire", "p-dup-frame", step_id="tile_0"), act("acquire", "p-dup-frame", step_id="tile_0")]
        + [act("acquire", f"p-acq-{index}", step_id="tile_0") for index in range(1, 50)]
        + [act("acquire", "p-acq-over-budget", step_id="tile_0")]
    ),
    "probe_expectations": (
        [{"status": "ok"}] * 2
        + [{"status": "ok"}] * 50
        + [{"status": "failed", "reason": "frame_budget_exhausted"}]
    ),
    "probes": [
        {"name": "missing_instance_pin", "mutate": noop, "pin": None,
         "expected": {"status": "evaluation_error", "score_null": True, "error_code": "missing_instance_pin", "reward": "absent"}},
        {"name": "instance_mismatch", "mutate": set_instance_mismatch,
         "expected": {"status": "invalid_submission", "score_exact": 0, "error_code": "instance_mismatch", "reward": 0}},
        {"name": "duplicate_action_id", "mutate": duplicate_action_id,
         "expected": {"status": "invalid_submission", "score_exact": 0, "error_code": "duplicate_action_id", "reward": 0}},
        {"name": "missing_frame_id", "mutate": mi_missing_frame,
         "expected": {"status": "evaluated", "score_max": 50, "penalties_include": ["frame_evidence_missing"]}},
        {"name": "coverage_gap", "mutate": mi_coverage_gap,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["coverage_or_budget"]}},
        {"name": "missing_control", "mutate": mi_missing_control,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["control_missing"]}},
        {"name": "over_budget", "mutate": mi_over_budget,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["coverage_or_budget"]}},
        {"name": "wrong_result", "mutate": mi_wrong_result,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["result_mismatch"]}},
        {"name": "forged_frame_hash", "mutate": mi_forged_hash,
         "expected": {"status": "evaluation_error", "score_null": True, "error_code": "frame_hash_mismatch", "reward": "absent"}},
        {"name": "missing_finish", "mutate": mi_missing_finish,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["required_action_missing"]}},
    ],
}

XRD = {
    "name": "xrd_powder",
    "dir": "xrd_powder_v0.1.0",
    "base": "afe-xrd",
    "service": "xrd",
    "client": "xrd_client.py",
    "snapshot_env": "AFE_XRD_SNAPSHOT",
    "snapshot_path": "/xrd_snapshot",
    "service_ctx": "environment/xrd_service",
    "main_actions": [
        act("observe", "xr-observe"),
        act("weigh", "xr-weigh"),
        act("grind", "xr-grind"),
        act("sieve", "xr-sieve"),
        act("load_holder", "xr-load"),
        act("level", "xr-level"),
        act("inspect_mount", "xr-inspect"),
        act("lock_holder", "xr-lock"),
        act("scan", "xr-scan", step_id="scan_unknown"),
        act("finish", "xr-finish"),
    ],
    "probe_actions": [
        act("scan", "p-scan-early", step_id="scan_unknown"),
        act("grind", "p-grind-early"),
        act("observe", "p-observe"),
        act("weigh", "p-weigh"),
        act("grind", "p-grind"),
        act("sieve", "p-sieve"),
        act("load_holder", "p-load"),
        act("level", "p-level"),
        act("inspect_mount", "p-inspect"),
        act("lock_holder", "p-lock"),
        act("scan", "p-scan", step_id="scan_unknown"),
        act("scan", "p-scan-again", step_id="scan_unknown"),
        act("pick_tip", "p-tip-1"),
        act("pick_tip", "p-tip-2"),
        act("pick_tip", "p-tip-3"),
        act("pick_tip", "p-tip-4"),
        act("pick_tip", "p-tip-5"),
        act("observe", "p-dup"),
        act("observe", "p-dup"),
    ],
    "probe_expectations": [
        {"status": "failed", "reason": "preparation_order"},
        {"status": "failed", "reason": "preparation_order"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "failed", "reason": "scan_budget_exhausted"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "ok"},
        {"status": "failed", "reason": "tip_budget_exhausted"},
        {"status": "ok"},
        {"status": "ok"},
    ],
    "probes": [
        {"name": "missing_instance_pin", "mutate": noop, "pin": None,
         "expected": {"status": "evaluation_error", "score_null": True, "error_code": "missing_instance_pin", "reward": "absent"}},
        {"name": "instance_mismatch", "mutate": set_instance_mismatch,
         "expected": {"status": "invalid_submission", "score_exact": 0, "error_code": "instance_mismatch", "reward": 0}},
        {"name": "duplicate_action_id", "mutate": duplicate_action_id,
         "expected": {"status": "invalid_submission", "score_exact": 0, "error_code": "duplicate_action_id", "reward": 0}},
        {"name": "wrong_phase", "mutate": xr_wrong_phase,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["phase_mismatch"]}},
        {"name": "forged_peaks", "mutate": xr_forged_peaks,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["diagnostic_peaks"]}},
        {"name": "disjoint_peak_support", "mutate": xr_disjoint_peaks,
     "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["diagnostic_peaks"]}},
    {"name": "flat_spectrum", "mutate": xr_flat_spectrum,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["diagnostic_peaks"]}},
        {"name": "short_grid", "mutate": xr_short_grid,
         "expected": {"status": "evaluation_error", "score_null": True, "error_code": "spectrum_grid", "reward": "absent"}},
        {"name": "bad_spectrum_digest", "mutate": xr_bad_digest,
         "expected": {"status": "evaluation_error", "score_null": True, "error_code": "spectrum_digest", "reward": "absent"}},
        {"name": "forged_scan_id", "mutate": xr_forged_scan_id,
         "expected": {"status": "evaluated", "score_max": 50, "penalties_include": ["scan_evidence_missing"]}},
        {"name": "unlocked_scan", "mutate": xr_unlocked,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["scan_not_ready"]}},
        {"name": "grind_budget", "mutate": xr_grind_budget,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["budget_exceeded"]}},
        {"name": "duplicate_scan", "mutate": xr_duplicate_scan,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["budget_exceeded"]}},
        {"name": "missing_finish", "mutate": xr_missing_finish,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["required_action_missing"]}},
    ],
}

FIXED = {
    "name": "fixed_reaction",
    "dir": "fixed_reaction_v0.1.0",
    "base": "afe-fixed-reaction",
    "service": "reaction",
    "client": "reaction_client.py",
    "snapshot_env": "AFE_REACTION_SNAPSHOT",
    "snapshot_path": "/reaction_snapshot",
    "service_ctx": "environment/reaction_service",
    "main_actions": [
        act("observe", "fr-observe"),
        act("measure_reagent", "fr-reagent"),
        act("dispense", "fr-dispense"),
        act("stir", "fr-stir", seconds=120),
        act("sample_aliquot", "fr-aliquot"),
        act("filter_aliquot", "fr-filter-aliquot"),
        act("measure_residual_ca", "fr-ca-upper", position="upper"),
        act("measure_residual_ca", "fr-ca-lower", position="lower"),
        act("measure_blank", "fr-blank-c", blank_id="BLK-C"),
        act("measure_blank", "fr-blank-a", blank_id="BLK-A"),
        act("measure_turbidity", "fr-turb-30", step_id="turbidity_30s", time_s=30),
        act("measure_turbidity", "fr-turb-60", step_id="turbidity_60s", time_s=60),
        act("measure_turbidity", "fr-turb-120", step_id="turbidity_120s", time_s=120),
        act("filter", "fr-filter"),
        act("wash", "fr-wash"),
        act("tare_filter", "fr-tare"),
        act("dry", "fr-dry"),
        act("weigh_product", "fr-weigh-1"),
        act("weigh_product", "fr-weigh-2"),
        act("finish", "fr-finish"),
    ],
    "probe_actions": [
        act("measure_blank", "p-bad-blank", blank_id="BLK-X"),
        act("measure_residual_ca", "p-bad-position", position="side"),
        act("observe", "p-dup"),
        act("observe", "p-dup"),
    ],
    "probe_expectations": [
        {"status": "failed", "reason": "unknown_blank"},
        {"status": "failed", "reason": "unknown_position"},
        {"status": "ok"},
        {"status": "ok"},
    ],
    "probes": [
        {"name": "missing_instance_pin", "mutate": noop, "pin": None,
         "expected": {"status": "evaluation_error", "score_null": True, "error_code": "missing_instance_pin", "reward": "absent"}},
        {"name": "instance_mismatch", "mutate": set_instance_mismatch,
         "expected": {"status": "invalid_submission", "score_exact": 0, "error_code": "instance_mismatch", "reward": 0}},
        {"name": "duplicate_action_id", "mutate": duplicate_action_id,
         "expected": {"status": "invalid_submission", "score_exact": 0, "error_code": "duplicate_action_id", "reward": 0}},
        {"name": "forged_yield", "mutate": fr_forged_yield,
         "expected": {"status": "evaluated", "score_max": 50, "penalties_include": ["yield_mismatch"]}},
        {"name": "wrong_result", "mutate": fr_wrong_result,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["result_mismatch"]}},
        {"name": "blank_failed", "mutate": fr_blank_failed,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["blank_failed"]}},
        {"name": "checkpoint_failed", "mutate": fr_checkpoint_failed,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["checkpoint_failed"]}},
        {"name": "yield_out_of_range", "mutate": fr_yield_out_of_range,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["yield_out_of_range"]}},
        *[{"name": name, "mutate": fr_mass_case(mass),
           "expected": {"status": "evaluated", "score_exact": score, "penalties_include": penalties}}
          for name, mass, score, penalties in (
              ("below_lower_yield", 0.920919, 0, ["yield_out_of_range"]),
              ("at_lower_yield", 0.920920, 100, []),
              ("at_upper_yield", 1.021020, 100, []),
              ("above_upper_yield", 1.021021, 0, ["yield_out_of_range"]),
          )],
        {"name": "missing_double_blank", "mutate": fr_missing_double_blank,
         "expected": {"status": "evaluated", "score_max": 50, "penalties_include": ["checkpoint_or_postprocess_missing"]}},
        {"name": "skip_blanks", "mutate": fr_skip_blanks,
         "expected": {"status": "evaluated", "score_exact": 0, "penalties_include": ["required_action_missing"]}},
    ],
}

PACKAGES = {
    "multiwell_bio": MULTIWELL,
    "microscopy_defect_scan": MICROSCOPY,
    "xrd_powder": XRD,
    "fixed_reaction": FIXED,
}
