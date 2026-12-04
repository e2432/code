"""Harbor 0.25.0 integration driver for the public dilution action interface."""
from pathlib import Path

from harbor.agents.nop import NopAgent


class DilutionReference(NopAgent):
    @staticmethod
    def name() -> str:
        return "afe-dilution-reference"

    async def run(self, instruction, environment, context):
        driver = Path(__file__).parent / "local_test" / "agent.py"
        await environment.upload_file(driver, "/tmp/afe-dilution-reference.py")
        result = await environment.exec(
            command="python3 /tmp/afe-dilution-reference.py /work",
            cwd="/work",
            env={"AFE_INSTANCE_ID": "default"},
        )
        if result.return_code != 0:
            raise RuntimeError(f"Public dilution driver failed: {result.stdout} {result.stderr}")
