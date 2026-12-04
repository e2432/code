import argparse, json, os, urllib.request
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--action", required=True)
args = parser.parse_args()
body = json.dumps({"instance_id": os.environ.get("AFE_INSTANCE_ID"), "action": json.loads(Path(args.action).read_text())}).encode()
request = urllib.request.Request(os.environ.get("MICROSCOPE_URL", "http://microscope:8000") + "/action", data=body, headers={"Content-Type": "application/json"})
with urllib.request.urlopen(request, timeout=20) as response:
    print(response.read().decode())
