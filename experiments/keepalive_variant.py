"""Resumable full-duration H variant; CSVs never join the original campaigns."""
import argparse
import asyncio
import inspect
import json
import os
import sys
import time
from importlib.metadata import version
from types import SimpleNamespace

import httpx
import uvicorn

from common.locking import exclusive_lock
from common.procutil import kill_tree, spawn
from config import ROOT
from docs.report_sources import read_json
from experiments.evidence import atomic_json
from experiments.keepalive_processor import KEEPALIVE_EXPIRY_S
from experiments.keepalive_support import DIRECTORY, measurement_sources, preserve_before, verify_preserved
from experiments.propagation import trial
from experiments.run_propagation import read_completed, run_config
from experiments.stack import Stack


def csv_path(prop):
    return ROOT / "runs" / f"rerun_keepalive_{prop}.csv"


def requested_manifest():
    limits = inspect.signature(httpx.Client).parameters["limits"].default
    server_expiry = inspect.signature(uvicorn.Config).parameters["timeout_keep_alive"].default
    if not 0 < KEEPALIVE_EXPIRY_S < server_expiry:
        raise ValueError("Variant expiry must be below the unchanged server timeout")
    return dict(kind="keepalive_expiry_variant", configs=[dict(design="h", prop=p, ttl=5, cond="normal") for p in ("push", "poll")],
                reps=30, window=60, stack_ids={"push": 140, "poll": 141}, workers=2,
                keepalive_expiry_s=KEEPALIVE_EXPIRY_S, baseline_keepalive_expiry_s=limits.keepalive_expiry,
                server_keepalive_timeout_s=server_expiry, max_connections=limits.max_connections,
                max_keepalive_connections=limits.max_keepalive_connections, retry_count=0, fail_mode="closed",
                warmup=inspect.signature(trial).parameters["warmup"].default,
                poll_ms=inspect.signature(trial).parameters["poll_ms"].default,
                versions={p: version(p) for p in ("httpx", "httpcore", "uvicorn", "fastapi")},
                source_sha256=measurement_sources(),
                hypothesis="An equal client/server idle connection lifetime can race on status fetch. "
                           "Only the variant's status-client connection expiry changes. Historical data stays separate; "
                           "independent runs are not randomized or paired and cannot prove causality.")


def verify_manifest(manifest):
    if manifest != requested_manifest():
        raise ValueError("Keepalive protocol or source bytes changed; use a separately declared variant")


def status(manifest):
    rows = []
    for config in manifest["configs"]:
        completed = read_completed(csv_path(config["prop"]), config, manifest["window"])
        if not completed <= set(range(manifest["reps"])):
            raise ValueError("Unexpected variant repetition")
        rows.append(dict(config, completed=len(completed)))
    return dict(completed=sum(r["completed"] for r in rows), requested=len(rows)*manifest["reps"],
                configs=rows, checked_at=time.time())


def worker(prop):
    manifest = read_json(DIRECTORY / "manifest.json")
    verify_manifest(manifest)
    config = next(c for c in manifest["configs"] if c["prop"] == prop)
    with exclusive_lock(DIRECTORY / f"{prop}.lock"):
        completed = read_completed(csv_path(prop), config, manifest["window"])
        if completed == set(range(manifest["reps"])):
            return
        sid = manifest["stack_ids"][prop]
        with Stack(sid, mode="h", ttl=config["ttl"], prop=prop, latency=True,
                   processor_app="experiments.keepalive_processor:app") as stack:
            for processor in ("delivery", "analytics"):
                recorded = read_json(stack.run_dir / processor / "status_transport.json")
                for key in ("keepalive_expiry_s", "max_connections", "max_keepalive_connections", "retry_count"):
                    if recorded[key] != manifest[key]:
                        raise ValueError("Effective status transport differs from declared variant")
            args = SimpleNamespace(**config, reps=manifest["reps"], window=manifest["window"], stack_id=sid, out=csv_path(prop))
            asyncio.run(run_config(args, stack, completed))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=["push", "poll"])
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
        return
    before = preserve_before()
    verify_preserved(before)
    children = []
    with exclusive_lock(DIRECTORY / "campaign.lock"):
        manifest = requested_manifest()
        path = DIRECTORY / "manifest.json"
        if path.exists() and read_json(path) != manifest:
            raise ValueError("Existing keepalive manifest differs")
        if not path.exists():
            atomic_json(path, manifest)
        try:
            for prop in ("push", "poll"):
                children.append(spawn([sys.executable, "-u", "-m", "experiments.keepalive_variant", "--worker", prop],
                                      dict(os.environ), DIRECTORY / f"{prop}.log", ROOT))
            atomic_json(DIRECTORY / "processes.json", dict(parent_pid=os.getpid(), worker_pids=[p.pid for p in children]))
            while True:
                if any(p.poll() not in (None, 0) for p in children):
                    raise RuntimeError("Keepalive worker failed; completed rows and logs retained")
                current = status(manifest)
                atomic_json(DIRECTORY / "status.json", current)
                print(json.dumps(current), flush=True)
                if all(p.poll() is not None for p in children):
                    if current["completed"] != current["requested"]:
                        raise RuntimeError("Variant repetitions incomplete")
                    verify_manifest(manifest)
                    verify_preserved(before)
                    atomic_json(DIRECTORY / "complete.json", current)
                    break
                time.sleep(15)
        finally:
            for child in children:
                kill_tree(child)


if __name__ == "__main__":
    main()
