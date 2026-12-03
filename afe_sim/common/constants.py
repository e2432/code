"""Paths and per-task contracts for the four alpha packages."""

from pathlib import Path

SIM_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = SIM_ROOT.parent
DEFAULT_INSTANCE = "default"

TASK_INFO = {
    "dilution": {
        "package_dir": "task_package",
        "service_dir": "dilution_service",
        "service": "dilution",
        "state_env": "DILUTION_STATE_PATH",
        "snapshot_env": "AFE_DILUTION_SNAPSHOT",
        "scene_module": "scene",
        "required_names": [
            "stock_reservoir", "diluent_reservoir", "plate_96",
            "tip_rack", "pipette", "reader_slot",
            "camera_main", "camera_wrist",
        ],
        "well_prefix": None,
    },
    "multiwell": {
        "package_dir": "multiwell_bio_v0.1.0",
        "service_dir": "reader_service",
        "service": "reader",
        "state_env": "READER_STATE_PATH",
        "snapshot_env": "AFE_READER_SNAPSHOT",
        "scene_module": "scene",
        "required_names": [
            "stock_reservoir", "diluent_reservoir", "plate_96",
            "tip_rack", "pipette", "reader_slot",
            "camera_main", "camera_wrist",
        ],
        "well_prefix": "well_",
    },
    "microscopy": {
        "package_dir": "microscopy_defect_scan_v0.1.0",
        "service_dir": "microscope_service",
        "service": "microscope",
        "state_env": "MICROSCOPE_STATE_PATH",
        "snapshot_env": "AFE_MICROSCOPE_SNAPSHOT",
        "scene_module": "scene",
        "required_names": [
            "sample", "stage_xy", "stage_z", "objective", "illumination",
            "camera_overview", "camera_objective",
            "control_positive", "control_negative",
        ],
        "well_prefix": None,
    },
    "xrd": {
        "package_dir": "xrd_powder_v0.1.0",
        "service_dir": "xrd_service",
        "service": "xrd",
        "state_env": "XRD_STATE_PATH",
        "snapshot_env": "AFE_XRD_SNAPSHOT",
        "scene_module": "scene",
        "required_names": [
            "balance", "grinder", "sieve", "holder", "level_tool",
            "diffractometer", "sample", "camera_main",
        ],
        "well_prefix": None,
    },
    "fixed_reaction": {
        "package_dir": "fixed_reaction_v0.1.0",
        "service_dir": "reaction_service",
        "service": "reaction",
        "state_env": "REACTION_STATE_PATH",
        "snapshot_env": "AFE_REACTION_SNAPSHOT",
        "scene_module": "scene",
        "required_names": [
            "cacl2_source", "na2co3_source", "reaction_vessel", "stirrer",
            "upper_sampling_site", "lower_sampling_site", "filter_unit",
            "balance", "dryer", "camera_main",
        ],
        "well_prefix": None,
    },
}


def task_package(task: str) -> Path:
    if task == "dilution":
        return REPO_ROOT / "task_package"
    return REPO_ROOT / "first_versions" / TASK_INFO[task]["package_dir"] / "task_package"


def service_server(task: str) -> Path:
    if task == "dilution":
        raise ValueError("dilution uses the feedback-backed local service")
    return task_package(task) / "environment" / TASK_INFO[task]["service_dir"] / "server.py"


def verifier(task: str) -> Path:
    return task_package(task) / "tests" / "score.py"


def public_protocol(task: str) -> Path:
    return task_package(task) / "environment" / "input" / "protocol.json"


def task_scene(task: str) -> Path:
    return SIM_ROOT / "tasks" / task / "scene.xml"
