"""Separate, resumable diagnostic reruns; never overwrite original campaign rows."""
import argparse
import json
import os
import sys
import time

from common.locking import exclusive_lock
from common.procutil import kill_tree, spawn
from config import ROOT
from docs.report_sources import read_json
from experiments.evidence import atomic_json, file_hash, source_hashes
from experiments.run_propagation import execute_config, read_completed


DIRECTORY = ROOT / "runs" / "hardening"


def csv_path(prop):
    return ROOT / "runs" / f"rerun_hardening_{prop}.csv"


def requested_manifest():
    investigation = read_json(ROOT / "runs" / "false_denial_investigation.json")
    configs = {e["prop"]: dict(design="h", prop=e["prop"], ttl=e["ttl"], cond=e["condition"])
               for e in investigation["events"]}
    return dict(kind="diagnostic_hardening_rerun", reps=30, window=60,
                configs=list(configs.values()), stack_ids={"push": 130, "poll": 131}, retry_count=0,
                source_sha256={**source_hashes(), "experiments/hardening.py": file_hash(ROOT / "experiments" / "hardening.py")},
                original_csv_sha256={p.relative_to(ROOT).as_posix(): file_hash(p)
                                     for kind in ("propagation", "outage")
                                     for p in sorted((ROOT / "runs" / f"{kind}_full").glob("*.csv"))},
                protocol="Only the originally affected H configurations; unchanged default fail-closed policy, "
                         "warmup, latency, request cadence and windows. Separate diagnostic source version. "
                         "Two concurrent isolated workers; host load is not matched to the original campaign.")


def verify_sources(manifest):
    current = {**source_hashes(), "experiments/hardening.py": file_hash(ROOT / "experiments" / "hardening.py")}
    if current != manifest["source_sha256"]:
        raise ValueError("Rerun sources changed; declare a new run instead of mixing versions")
    for name, digest in manifest["original_csv_sha256"].items():
        if file_hash(ROOT / name) != digest:
            raise ValueError("Original campaign CSV changed")


def status(manifest):
    rows = [dict(c, completed=len(read_completed(csv_path(c["prop"]), c, manifest["window"])))
            for c in manifest["configs"]]
    return dict(completed=sum(r["completed"] for r in rows),
                requested=len(rows) * manifest["reps"], configs=rows, checked_at=time.time())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=["push", "poll"])
    args = parser.parse_args()
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    if args.worker:
        manifest = read_json(DIRECTORY / "manifest.json")
        verify_sources(manifest)
        config = next(c for c in manifest["configs"] if c["prop"] == args.worker)
        with exclusive_lock(DIRECTORY / f"{args.worker}.lock"):
            execute_config(config, manifest["stack_ids"][args.worker], manifest["reps"], manifest["window"], csv_path(args.worker))
        return
    children = []
    with exclusive_lock(DIRECTORY / "campaign.lock"):
        manifest = requested_manifest()
        path = DIRECTORY / "manifest.json"
        if path.exists() and read_json(path) != manifest:
            raise ValueError("Existing rerun manifest differs")
        if not path.exists():
            atomic_json(path, manifest)
        verify_sources(manifest)
        try:
            for config in manifest["configs"]:
                prop = config["prop"]
                children.append(spawn([sys.executable, "-u", "-m", "experiments.hardening", "--worker", prop],
                                      dict(os.environ), DIRECTORY / f"{prop}.log", ROOT))
            atomic_json(DIRECTORY / "processes.json", dict(parent_pid=os.getpid(), worker_pids=[p.pid for p in children]))
            while True:
                if any(p.poll() not in (None, 0) for p in children):
                    raise RuntimeError("Hardening worker failed; completed rows preserved; inspect worker logs")
                current = status(manifest)
                atomic_json(DIRECTORY / "status.json", current)
                print(json.dumps(current), flush=True)
                if all(p.poll() is not None for p in children):
                    if current["completed"] != current["requested"]:
                        raise RuntimeError("Incomplete diagnostic rerun")
                    verify_sources(manifest)
                    atomic_json(DIRECTORY / "complete.json", current)
                    break
                time.sleep(15)
        finally:
            for child in children:
                kill_tree(child)


if __name__ == "__main__":
    main()
