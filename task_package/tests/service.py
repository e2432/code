"""Evaluator-owned, single-writer dilution session. The socket accepts one action per request."""
import argparse
import hashlib
import socket
import json
import os
import secrets
import socketserver
from pathlib import Path

if __package__:
    from . import score
else:
    import score

DEFAULT_SOCKET = "/run/dilution/action.sock"
DEFAULT_STATE = "/run/afe-verifier/session.json"
BLIND_PROFILES = ("default", "failure_t3", "vision_motion", "position_label_error")


class Session:
    def __init__(self, path, instance_id, seed=None, profile=None, run_id=None, new_job=False):
        self.path = Path(path)
        self.protocol = json.loads(score.PROTOCOL.read_bytes())
        if score.canonical_protocol_hash(score.PROTOCOL.read_bytes()) != score.PROTOCOL_SHA256:
            raise ValueError("private protocol checksum mismatch")
        profiles = {row["id"]: row for row in self.protocol["instances"]}
        if instance_id.startswith("blind-"):
            profile = profile or secrets.choice(BLIND_PROFILES)
        elif profile and profile != instance_id:
            raise ValueError("named fixture must use its declared profile")
        self.profile = profile or instance_id
        self.instance = {**profiles[self.profile], "id": instance_id}
        self.seed = secrets.randbits(63) if seed is None else seed
        self.actions = []
        self.responses = []
        self.rejected = []
        self.closed = False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.rotated_from = None
        if self.path.exists():
            if not run_id:
                raise FileExistsError(f"existing ledger requires a runner job ID: {self.path}")
            previous = self.path.read_bytes()
            packet = json.loads(previous)
            prior = packet["session"]
            if hashlib.sha256(score.canonical(prior)).hexdigest() != packet["sha256"]:
                raise ValueError("prior session checksum mismatch")
            if prior.get("run_id") == run_id:
                prior = score.read_snapshot(self.path, instance_id, allow_empty=True)
                self.profile = prior.get("profile", instance_id)
                self.instance = {**profiles[self.profile], "id": instance_id}
                self.seed = prior["seed"]
                self.actions = prior["actions"]
                self.responses = prior["response_sha256"]
                self.rejected = prior["rejected"]
                self.rotated_from = prior.get("rotated_from")
                self.reset_engine()
                self.closed = bool(self.actions and self.actions[-1]["type"] in {"pause", "finish"})
                return
            terminal = prior["actions"] and prior["actions"][-1]["type"] in {"finish", "pause"}
            if not terminal and not new_job:
                raise ValueError("prior job unfinished; supply its original AFE_RUN_ID to resume")
            self.rotated_from = hashlib.sha256(previous).hexdigest()
            archive = self.path.parent / f"session.prev.{self.rotated_from}.json"
            if not archive.exists():
                os.link(self.path, archive)
        self.reset_engine()
        self.persist()

    def reset_engine(self):
        self.engine = score.replay(self.protocol, {**self.instance, "seed": self.seed}, self.actions)
        for expected in self.responses:
            if hashlib.sha256(score.canonical(next(self.engine))).hexdigest() != expected:
                raise RuntimeError("committed response does not replay")

    def persist(self):
        session = {"instance_id": self.instance["id"], "seed": self.seed,
                   "protocol_sha256": score.PROTOCOL_SHA256, "actions": self.actions,
                   "response_sha256": self.responses, "rejected": self.rejected}
        if self.run_id:
            session["run_id"] = self.run_id
        if self.rotated_from:
            session["rotated_from"] = self.rotated_from
        if self.instance["id"] != self.profile:
            session["profile"] = self.profile
        packet = {"session": session, "sha256": hashlib.sha256(score.canonical(session)).hexdigest()}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(score.canonical(packet))
        tmp.replace(self.path)

    def request(self, action):
        # Non-JSON values cannot be included in a checksummed JSON session.
        try:
            score.canonical(action)
        except (TypeError, ValueError) as exc:
            response = {"status": "invalid", "reason": str(exc)}
            self.rejected.append({"unserializable_action": repr(action), "response": response})
            self.persist()
            return response
        if self.closed or not isinstance(action, dict):
            response = {"status": "invalid", "reason": "session_closed_or_invalid_action"}
            self.rejected.append({"action": action, "response": response})
            self.persist()
            return response
        self.actions.append(action)
        try:
            response = next(self.engine)
            digest = hashlib.sha256(score.canonical(response)).hexdigest()
        except (ValueError, TypeError, OverflowError) as exc:
            self.actions.pop()
            self.reset_engine()
            response = {"status": "invalid", "reason": str(exc)}
            self.rejected.append({"action": action, "response": response})
            self.persist()
            return response
        self.responses.append(digest)
        self.closed = response["status"] in {"finished", "paused"}
        try:
            self.persist()
        except OSError:
            self.closed = True
            raise
        return response


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(10)
        try:
            line = self.rfile.readline(65537)
            if not line.endswith(b"\n") or len(line) > 65536:
                raise ValueError("invalid action length")
            response = self.server.session.request(json.loads(line))
        except (ValueError, UnicodeError) as exc:
            response = {"status": "invalid", "reason": str(exc)}
        self.wfile.write(score.canonical(response) + b"\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", default=DEFAULT_SOCKET)
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--seed", type=int, help="evaluator-only deterministic replay")
    parser.add_argument("--profile", help="private profile override for a blind instance")
    args = parser.parse_args()
    socket_path = Path(args.socket)
    socket_path.parent.mkdir(parents=True, exist_ok=True)
    import fcntl
    state = Path(args.state)
    state.parent.mkdir(parents=True, exist_ok=True)
    with state.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run_id = os.environ.get("AFE_RUN_ID") or socket.gethostname()
        session = Session(state, os.environ["AFE_INSTANCE_ID"], args.seed, args.profile, run_id, new_job=bool(os.environ.get("AFE_RUN_ID")))
        if socket_path.is_socket():
            socket_path.unlink()
        with socketserver.UnixStreamServer(args.socket, Handler) as server:
            os.chmod(args.socket, 0o666)
            server.session = session
            server.serve_forever()


if __name__ == "__main__":
    main()
