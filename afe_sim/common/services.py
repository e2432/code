"""Start and call the existing science services as local processes."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from .constants import REPO_ROOT, TASK_INFO, service_server
from .episode import canonical_hash, load_json


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class ServiceProcess:
    def __init__(self, task: str, episode_root: Path, instance: str = "default"):
        self.task = task
        self.instance = instance
        self.info = TASK_INFO[task]
        self.root = Path(episode_root)
        self.service_name = self.info["service"]
        self.state_dir = self.root / "private_services" / self.service_name
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.state_dir / "session.json"
        self.port = free_port()
        self.log_path = self.root / "service_logs" / f"{self.service_name}.log"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env[self.info["state_env"]] = str(self.state_path)
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        self._log_handle = self.log_path.open("wb")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "afe_sim.common.service_launcher",
             "--server", str(service_server(task)), "--port", str(self.port)],
            cwd=str(REPO_ROOT), env=env, stdout=self._log_handle, stderr=subprocess.STDOUT,
        )
        self._wait_health()

    def _wait_health(self, timeout_s: float = 20.0):
        deadline = time.time() + timeout_s
        last_error = None
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(self._failure("service exited before health check"))
            try:
                with urllib.request.urlopen(self._url("/health"), timeout=1.0) as response:
                    if response.status == 200:
                        return
            except Exception as exc:  # noqa: BLE001 - startup polling
                last_error = exc
            time.sleep(0.15)
        raise RuntimeError(self._failure(f"service did not become healthy: {last_error}"))

    def _failure(self, message: str) -> str:
        try:
            tail = self.log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
        except Exception:
            tail = ""
        return f"{message}; log={self.log_path}; tail={tail}"

    def _url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def request(self, action: dict, instance: str | None = None) -> dict:
        body = json.dumps({
            "instance_id": instance or self.instance,
            "action": action,
        }).encode("utf-8")
        request = urllib.request.Request(
            self._url("/action"), data=body, headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = {"error": raw}
            parsed.setdefault("status", "failed")
            parsed.setdefault("http_status", exc.code)
            return parsed
        except Exception as exc:  # noqa: BLE001 - report service failure to the ledger
            return {"status": "failed", "reason": "service_unavailable", "error": str(exc)}

    def snapshot(self) -> dict | None:
        if not self.state_path.exists():
            return None
        return load_json(self.state_path)

    def snapshot_hash(self) -> str | None:
        snapshot = self.snapshot()
        return canonical_hash(snapshot) if snapshot is not None else None

    def stop(self):
        try:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
        finally:
            self._log_handle.close()


class StubService:
    """Deterministic no-op client used for MuJoCo-only smoke runs."""

    instance = "default"
    state_path = None

    def request(self, action: dict, instance: str | None = None) -> dict:
        return {"status": "ok", "action_id": action.get("action_id"), "stub": True}

    def snapshot(self):
        return None

    def snapshot_hash(self):
        return None

    def stop(self):
        return None
