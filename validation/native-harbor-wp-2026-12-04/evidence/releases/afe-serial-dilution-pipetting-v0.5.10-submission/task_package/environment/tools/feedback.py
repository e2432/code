"""Send one action to the runner-provided, isolated dilution session."""
import argparse
import json
import os
import socket
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--action", required=True, type=Path)
    # Accepted for existing drivers. The evaluator owns the protocol, state and instance.
    for option in ("--protocol", "--state", "--instance-id"):
        parser.add_argument(option, help=argparse.SUPPRESS)
    args = parser.parse_args()
    action = json.loads(args.action.read_text(encoding="utf-8-sig"))
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(30)
        client.connect(os.environ.get("AFE_DILUTION_SOCKET", "/run/dilution/action.sock"))
        client.sendall(json.dumps(action, allow_nan=False).encode() + b"\n")
        with client.makefile("rb") as stream:
            print(json.dumps(json.loads(stream.readline()), ensure_ascii=False))


if __name__ == "__main__":
    main()
