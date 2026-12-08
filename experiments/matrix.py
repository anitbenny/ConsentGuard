"""Isolated campaign workers, immutable manifests and resumable evidence."""
import argparse
import json
import os
import sys
import time
from itertools import product
from pathlib import Path

from common.locking import exclusive_lock
from common.procutil import kill_tree, spawn
from config import ROOT
from experiments.evidence import atomic_json, source_hashes
from experiments.run_propagation import execute_config, read_completed


def configurations():
    rows = [dict(design="h", prop=prop, ttl=ttl, cond=cond) for prop, ttl, cond in
            product(("push", "poll"), (0, 5, 30), ("normal", "drop10", "offline20"))]
    rows += [dict(design=mode, prop="push" if mode == "b1" else "poll", ttl=30 if mode == "b1" else 10, cond=cond)
             for mode, cond in product(("b1", "b2"), ("normal", "drop10", "offline20"))]
    return rows


def observation_window(config, window):
    return 120 if config["cond"] == "offline20" else window


def assign_configs(configs, workers, window):
    # Balance observation time; naive product-order round robin concentrates all
    # offline conditions on one worker. Queues still have distinct worker IDs.
    queues, loads = [[] for _ in range(workers)], [0] * workers
    for config in sorted(configs, key=lambda c: observation_window(c, window), reverse=True):
        i = min(range(workers), key=lambda j: (loads[j], j))
        queues[i].append(config)
        loads[i] += observation_window(config, window)
    return queues


def make_manifest(configs, workers, reps, window, start_id=0):
    return {"kind": "propagation", "schema": 1, "workers": workers, "reps": reps, "window": window,
            "start_id": start_id, "configurations": configs, "queues": assign_configs(configs, workers, window),
            "source_sha256": source_hashes(), "total_observation_seconds": sum(reps * observation_window(c, window) for c in configs)}


def prepare_manifest(directory, requested):
    path = directory / "manifest.json"
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != requested:
            raise ValueError("Campaign parameters or measurement sources changed; use a new campaign directory")
    else:
        atomic_json(path, requested)
    return requested


def checkpoint_status(directory, manifest, verify_raw=False):
    details = []
    for worker, configs in enumerate(manifest["queues"]):
        path = directory / f"propagation_stack_{worker + manifest['start_id']}.csv"
        for config in configs:
            completed = read_completed(path, config, observation_window(config, manifest["window"]), verify_raw=verify_raw)
            if any(rep < 0 or rep >= manifest["reps"] for rep in completed):
                raise ValueError(f"Unexpected repetition in {path}")
            details.append(dict(config, completed=len(completed), requested=manifest["reps"]))
    return {"completed": sum(r["completed"] for r in details),
            "requested": sum(r["requested"] for r in details), "configurations": details}


def worker_main(directory, index):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["source_sha256"] != source_hashes():
        raise ValueError("Measurement sources differ from campaign manifest")
    stack_id = index + manifest["start_id"]
    with exclusive_lock(directory / f"worker_{index}.lock"):
        for config in manifest["queues"][index]:
            print(json.dumps({"event": "configuration_start", "worker": index, **config}), flush=True)
            execute_config(config, stack_id, manifest["reps"], manifest["window"],
                           directory / f"propagation_stack_{stack_id}.csv")
        print(json.dumps({"event": "worker_complete", "worker": index}), flush=True)


def launch(directory, manifest, poll_interval=30):
    children = []
    with exclusive_lock(directory / "campaign.lock"):
        prepare_manifest(directory, manifest)
        try:
            for index in range(manifest["workers"]):
                process = spawn([sys.executable, "-u", "-m", "experiments.matrix", "--campaign-dir", str(directory),
                                 "--worker-index", str(index)], dict(os.environ), directory / f"worker_{index}.log", ROOT)
                children.append(process)
            atomic_json(directory / "processes.json", {"parent_pid": os.getpid(), "worker_pids": [p.pid for p in children]})
            while True:
                failed = [(i, p.returncode) for i, p in enumerate(children) if p.poll() not in (None, 0)]
                if failed:
                    raise RuntimeError(f"Campaign worker failure: {failed}; inspect worker logs")
                status = checkpoint_status(directory, manifest)
                atomic_json(directory / "status.json", dict(status, checked_at=time.time()))
                print(json.dumps({"event": "progress", "completed": status["completed"], "requested": status["requested"]}), flush=True)
                if all(p.poll() is not None for p in children):
                    status = checkpoint_status(directory, manifest, verify_raw=True)
                    if status["completed"] != status["requested"]:
                        raise RuntimeError("Workers exited without all requested repetitions")
                    atomic_json(directory / "complete.json", dict(status, completed_at=time.time()))
                    return
                time.sleep(poll_interval)
        finally:
            for process in children:
                kill_tree(process)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--window", type=float, default=60)
    parser.add_argument("--start-id", type=int, default=0)
    parser.add_argument("--campaign-dir", type=Path, default=ROOT / "runs" / "propagation_full")
    parser.add_argument("--worker-index", type=int)
    args = parser.parse_args()
    directory = args.campaign_dir.resolve()
    if not directory.is_relative_to(ROOT / "runs"):
        parser.error("campaign-dir must be under runs/")
    if args.worker_index is not None:
        worker_main(directory, args.worker_index)
        return
    if args.status:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        print(json.dumps(checkpoint_status(directory, manifest), indent=2))
        return
    if not 1 <= args.workers <= 3 or not 1 <= args.reps <= 120 or args.window <= 0:
        parser.error("workers must be 1..3, reps 1..120, and window positive")
    manifest = make_manifest(configurations(), args.workers, args.reps, args.window, args.start_id)
    if args.list:
        print(json.dumps(manifest, indent=2))
    elif args.run:
        launch(directory, manifest)
    else:
        parser.error("choose --list, --run or --status")


if __name__ == "__main__":
    main()
