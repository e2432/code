"""Export one coherent ledger after the runner has stopped the solving agent."""
import json
import os
from pathlib import Path

from score import read_snapshot

if __name__ == "__main__":
    source = Path("/run/afe-verifier/session.json")
    target = source.with_name("export.json")
    data = source.read_bytes()
    tmp = target.with_suffix(".tmp-export")
    tmp.write_bytes(data)
    read_snapshot(tmp, os.environ["AFE_INSTANCE_ID"])
    tmp.replace(target)
