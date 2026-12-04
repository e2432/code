"""Run the same public instrument policy in Harbor and the MuJoCo bridge."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from harbor.agents.nop import NopAgent

ROOT = Path(__file__).resolve().parents[1]
SERVICES = {
    "multiwell-bio": ("multiwell", "reader"),
    "microscopy-defect-scan": ("microscopy", "microscope"),
    "xrd-powder": ("xrd", "xrd"),
    "fixed-reaction": ("fixed_reaction", "reaction"),
}


def build_driver(slug, target):
    task, service = SERVICES[slug]
    with ZipFile(target, "w") as bundle:
        bundle.write(ROOT / "validation/service_reference.py", "__main__.py")
        bundle.write(ROOT / "validation/process_fixtures.py", "process_fixtures.py")
        bundle.write(ROOT / f"afe_sim/tasks/{task}/policy.py", "policy.py")
        for path in ("afe_sim/__init__.py", "afe_sim/common/__init__.py"):
            bundle.writestr(path, "")
        for module in ("reference", "constants"):
            path = f"afe_sim/common/{module}.py"
            bundle.write(ROOT / path, path)
    return service


class ServiceReference(NopAgent):
    @staticmethod
    def name():
        return "afe-instrument-reference"

    async def run(self, instruction, environment, context):
        with TemporaryDirectory() as workspace:
            driver = Path(workspace) / "instrument.pyz"
            service = build_driver(os.environ["AFE_REFERENCE_SLUG"], driver)
            await environment.upload_file(driver, "/tmp/afe-instrument.pyz")
        result = await environment.exec(
            command=f"python3 /tmp/afe-instrument.pyz /work {service}",
            cwd="/work", env={"AFE_INSTANCE_ID": "default"},
        )
        if result.return_code:
            raise RuntimeError(f"Instrument reference failed: {result.stdout} {result.stderr}")
