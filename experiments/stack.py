"""Own and clean up a local three-process stack; preserve every run's evidence."""
import argparse
import json
import os
import secrets
import socket
import sys
import time
from dataclasses import replace

import httpx
from common.procutil import kill_tree, spawn
from config import HOST, ROOT, Settings
from fiduciary.seed import seed


class Stack:
    def __init__(self, stack_id=0, mode="h", fail="closed", ttl=5, prop="push", drop=0.0,
                 refresh_s=10, latency=False, test_hooks=False, processor_app="proc.server:app"):
        if not 0 <= stack_id <= 5743:
            raise ValueError("stack_id")
        base = Settings.from_env()
        run_dir = ROOT / "runs" / f"stack_{stack_id}" / secrets.token_hex(6)
        cp = 8000 + stack_id * 10
        pp = {"delivery": 8101 + stack_id * 10, "analytics": 8102 + stack_id * 10}
        self.settings = replace(base, stack_id=stack_id, run_dir=run_dir, consent_port=cp,
                                proc_ports=pp, consent_url=f"http://{HOST}:{cp}", pep_mode=mode,
                                fail_mode=fail, cache_ttl=ttl, propagation=prop, drop_rate=drop,
                                refresh_s=refresh_s, latency_mean_ms=40 if latency else 0,
                                test_hooks=test_hooks, admin_token=secrets.token_urlsafe(32),
                                processor_tokens={p: secrets.token_urlsafe(32) for p in pp})
        self.processes = {}
        self.processor_app = processor_app
        self.run_dir = run_dir
        self.env = dict(os.environ, STACK_ID=str(stack_id), RUN_DIR=str(run_dir), PEP_MODE=mode,
                        FAIL_MODE=fail, CACHE_TTL=str(ttl), PROPAGATION=prop, DROP_RATE=str(drop),
                        REFRESH_S=str(refresh_s), LATENCY_MEAN_MS="40" if latency else "0", LATENCY_SD_MS="15",
                        TEST_HOOKS="1" if test_hooks else "0", ADMIN_TOKEN=self.settings.admin_token,
                        **{f"{p.upper()}_TOKEN": v for p, v in self.settings.processor_tokens.items()})

    @property
    def consent_url(self):
        return self.settings.consent_url

    def url(self, proc_id):
        return self.settings.proc_url(proc_id)

    def _start(self, name):
        if name in self.processes and self.processes[name].poll() is None:
            raise RuntimeError(f"{name} already running")
        port = self.settings.consent_port if name == "consent" else self.settings.proc_ports[name]
        with socket.socket() as probe:
            probe.bind((HOST, port))  # Fail before accepting another stack's health response.
        module = "consent_service.app:app" if name == "consent" else self.processor_app
        log = self.run_dir / f"{name}.out.log"
        process = spawn([sys.executable, "-m", "uvicorn", module, "--host", HOST, "--port", str(port),
                         "--log-level", "warning", "--no-access-log"], dict(self.env, PROC_ID=name), log, ROOT)
        self.processes[name] = process
        deadline = time.monotonic() + 25
        with httpx.Client(timeout=0.5, trust_env=False) as client:
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    break
                try:
                    response = client.get(f"http://{HOST}:{port}/health")
                    if response.status_code == 200:
                        return
                except httpx.HTTPError:
                    pass
                time.sleep(0.1)
        raise RuntimeError(f"{name} failed to start: {log.read_text(errors='replace')[-4000:]}")

    def start(self):
        self.run_dir.mkdir(parents=True, exist_ok=False)
        metadata = {"stack_id": self.settings.stack_id, "mode": self.settings.pep_mode,
                    "fail": self.settings.fail_mode, "ttl": self.settings.cache_ttl,
                    "prop": self.settings.propagation, "drop": self.settings.drop_rate,
                    "refresh_s": self.settings.refresh_s, "latency_mean_ms": self.settings.latency_mean_ms,
                    "processor_app": self.processor_app}
        (self.run_dir / "metadata.json").write_text(json.dumps(metadata, indent=2))
        try:
            self._start("consent")
            for proc_id in self.settings.proc_ports:
                self._start(proc_id)
            seed(self.settings)
            return self
        except BaseException:
            self.stop()
            raise

    def stop_service(self, name):
        kill_tree(self.processes.get(name))

    def restart(self, name):
        self.stop_service(name)
        self._start(name)

    def stop_consent(self):
        self.stop_service("consent")

    def start_consent(self):
        self._start("consent")

    def stop(self):
        errors = []
        for process in reversed(list(self.processes.values())):
            try:
                kill_tree(process)
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise RuntimeError("failed to stop stack children") from errors[0]

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["up"])
    parser.add_argument("--stack-id", type=int, default=0)
    parser.add_argument("--mode", choices=["h", "b1", "b2"], default="h")
    parser.add_argument("--ttl", type=float, default=5)
    parser.add_argument("--prop", choices=["push", "poll"], default="push")
    args = parser.parse_args()
    try:
        with Stack(args.stack_id, mode=args.mode, ttl=args.ttl, prop=args.prop) as stack:
            print(f"ConsentGuard ready: {stack.consent_url}/docs\nEvidence: {stack.run_dir}\nPress Ctrl+C to stop.", flush=True)
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
