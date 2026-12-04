"""Run one release session per instance, using three offline Apptainer roles."""
import argparse
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    pkg, image, root = (p.resolve() for p in (args.package, args.image, args.output))
    root.mkdir(parents=True, exist_ok=False)
    agent = Path(__file__).resolve().parent / "local_test/agent.py"
    rows = []
    instances = json.loads((pkg / "tests/protocol.json").read_bytes())["instances"]
    instances.append({"id": "blind-01"})
    for instance in instances:
        pin = instance["id"]
        case = root / pin
        for name in ("endpoint", "state", "output", "logs"):
            (case / name).mkdir(parents=True)
        base = ["apptainer", "exec", "--containall", "--cleanenv", "--net", "--network", "none",
                "--no-mount", "hostfs,cwd,bind-paths", "--pwd", "/tmp", "--env", f"AFE_INSTANCE_ID={pin}"]
        def cmd(mounts, *args):
            return base + [arg for path in mounts for arg in ("-B", path)] + [str(image), *args]
        tests = f"{pkg}/tests:/tests:ro"
        state = f"{case}/state:/run/afe-verifier"
        solver = [f"{case}/endpoint:/run/dilution:ro", f"{pkg}/environment/tools:/work/tools:ro",
                  f"{pkg}/environment/input:/work/input:ro", f"{case}/output:/work/output", f"{agent}:/driver.py:ro"]
        options = ["--profile", instance["profile"]] if "profile" in instance else ([] if "profile" not in instance else ["--profile", instance["profile"]])
        if "profile" not in instance and "seed" in instance:
            options = ["--seed", str(instance["seed"])]
        server_command = cmd([tests, state, f"{case}/endpoint:/run/dilution"], "python3", "/tests/service.py",
                             *options)
        with (case / "service.log").open("w") as log:
            proc = subprocess.Popen(server_command, stdout=log, stderr=log)
            try:
                for _ in range(200):
                    if (case / "endpoint/action.sock").is_socket():
                        break
                    if proc.poll() is not None:
                        raise RuntimeError((case / "service.log").read_text())
                    time.sleep(.1)
                else:
                    raise TimeoutError("service did not create socket")
                probe = ("import json,os,socket\n"
                         "from pathlib import Path\n"
                         "checks=[]\n"
                         "for p in ('/run/afe-verifier/session.json','/tests/protocol.json'):\n"
                         "  try:\n"
                         "    open(p).close(); checks.append({'path':p,'accessible':True,'errno':None})\n"
                         "  except OSError as e:\n"
                         "    checks.append({'path':p,'accessible':False,'errno':e.errno})\n"
                         "assert os.getuid()!=0 and Path('/run/dilution/action.sock').is_socket()\n"
                         "assert all(not row['accessible'] for row in checks)\n"
                         "assert socket.if_nameindex()==[(1,'lo')]\n"
                         "print(json.dumps({'uid':os.getuid(),'interfaces':socket.if_nameindex(),'private_probes':checks}))")
                checks = subprocess.check_output(cmd(solver, "python3", "-c", probe), text=True).strip()
                subprocess.run(cmd(solver, "python3", "/driver.py", "/work"), check=True)
                assert not (case / "output/feedback_state.json").exists()
                subprocess.run(cmd([tests, state], "python3", "/tests/export_state.py"), check=True)
            finally:
                proc.terminate()
                proc.wait(timeout=15)
        verify = cmd([tests, state + ":ro", f"{case}/output:/work/output:ro", f"{case}/logs:/logs/verifier"],
                     "/bin/sh", "/tests/test.sh")
        subprocess.run(verify, check=True)
        result = json.loads((case / "logs/afe_result.json").read_bytes())
        assert result["status"] == "evaluated" and result["score"] == 100, (pin, result)
        assert json.loads((case / "logs/reward.json").read_bytes()) == {"reward": 1}
        rows.append({"instance": pin, "score": result["score"], "raw_base": result["raw"]["base_score"],
                     "outcome": result["raw"]["outcome"], "actions": result["raw"]["action_count"],
                     "agent_probe": checks, "service_command": server_command, "verifier_command": verify,
                     "export_sha256": hashlib.sha256((case / "state/export.json").read_bytes()).hexdigest()})
    (root / "summary.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
