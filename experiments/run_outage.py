"""Resumable isolated workers for the prescribed full-duration outage campaign."""
import argparse
import asyncio
import csv
import json
import os
import sys
import time
from itertools import product
from pathlib import Path

from common.locking import exclusive_lock
from common.procutil import kill_tree, spawn
from config import ROOT
from experiments.bootstrap import World, principal
from experiments.evidence import atomic_json, file_hash, source_hashes
from experiments.matrix import prepare_manifest
from experiments.outage import derive_metrics, trial
from experiments.run_propagation import append_row
from experiments.stack import Stack


def make_manifest(workers, reps, start_id):
    configs = [dict(fail=fail, ttl=ttl) for fail, ttl in product(("open", "closed"), (0, 5, 30))]
    return dict(kind="outage", schema=1, workers=workers, reps=reps, window=75, start_id=start_id,
                configurations=configs, queues=[configs[i::workers] for i in range(workers)],
                source_sha256=source_hashes("outage"), total_observation_seconds=len(configs) * reps * 75)


def read_completed(path, config, verify_raw=True):
    completed = set()
    with exclusive_lock(path.with_suffix(".csv.lock"), timeout=10):
        if not path.exists():
            return completed
        with path.open(newline="", encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                if None in row or any(v is None for v in row.values()):
                    raise ValueError("Incomplete outage checkpoint row")
                if (row["fail"], float(row["ttl"]), float(row["window_s"])) != (config["fail"], config["ttl"], 75):
                    continue
                rep = int(row["rep"])
                if rep in completed:
                    raise ValueError("Duplicate outage repetition")
                raw = (ROOT / row["raw_file"]).resolve()
                if not raw.is_relative_to(ROOT / "runs") or not raw.is_file():
                    raise FileNotFoundError(raw)
                if verify_raw and file_hash(raw) != row["raw_sha256"]:
                    raise ValueError("Outage raw hash mismatch")
                completed.add(rep)
    return completed


def checkpoint_status(directory, manifest, verify_raw=False):
    details = []
    for worker, configs in enumerate(manifest["queues"]):
        path = directory / f"outage_stack_{worker + manifest['start_id']}.csv"
        for config in configs:
            completed = read_completed(path, config, verify_raw)
            if any(rep < 0 or rep >= manifest["reps"] for rep in completed):
                raise ValueError("Outage repetition outside requested range")
            details.append(dict(config, completed=len(completed), requested=manifest["reps"]))
    return dict(completed=sum(c["completed"] for c in details), requested=sum(c["requested"] for c in details), configurations=details)


async def run_config(stack, config, reps, completed, output):
    async with World(stack) as world:
        for rep in range(reps):
            if rep in completed:
                continue
            pid = principal(rep)
            await world.prepare(pid)
            # The index belongs to this exact consent event, not a guessed allocation.
            from common.crypto_utils import jws_verify
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            from common.crypto_utils import b64u_dec
            response = await world.client.get(stack.consent_url + "/.well-known/jwks.json")
            response.raise_for_status()
            key = Ed25519PublicKey.from_public_bytes(b64u_dec(response.json()["keys"]["cs-key-1"]))
            claims = jws_verify(world.analytics_client.tokens[(pid, "analytics")], {"cs-key-1": key})
            raw = await trial(world, pid, claims["status"]["index"])
            metrics = derive_metrics(raw)
            path = stack.run_dir / f"outage_{rep}.json"
            atomic_json(path, raw)
            row = dict(config, rep=rep, stack_id=stack.settings.stack_id, window_s=raw["window_s"],
                       t0_epoch=raw["t0_epoch"], raw_file=path.relative_to(ROOT).as_posix(), raw_sha256=file_hash(path), **metrics)
            append_row(output, row)
            print(json.dumps(dict(event="trial_saved", **config, rep=rep, **metrics)), flush=True)


def worker_main(directory, index):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["source_sha256"] != source_hashes("outage"):
        raise ValueError("Outage measurement sources changed")
    sid = manifest["start_id"] + index
    output = directory / f"outage_stack_{sid}.csv"
    with exclusive_lock(directory / f"worker_{index}.lock"):
        for config in manifest["queues"][index]:
            completed = read_completed(output, config)
            if completed == set(range(manifest["reps"])):
                continue
            with Stack(sid, mode="h", fail=config["fail"], ttl=config["ttl"], prop="push", latency=True) as stack:
                asyncio.run(run_config(stack, config, manifest["reps"], completed, output))


def launch(directory, manifest):
    children = []
    with exclusive_lock(directory / "campaign.lock"):
        prepare_manifest(directory, manifest)
        try:
            for index in range(manifest["workers"]):
                children.append(spawn([sys.executable, "-u", "-m", "experiments.run_outage", "--campaign-dir", str(directory),
                                       "--worker-index", str(index)], dict(os.environ), directory / f"worker_{index}.log", ROOT))
            atomic_json(directory / "processes.json", dict(parent_pid=os.getpid(), worker_pids=[p.pid for p in children]))
            while True:
                failed = [(i, p.returncode) for i, p in enumerate(children) if p.poll() not in (None, 0)]
                if failed:
                    raise RuntimeError(f"Outage worker failure: {failed}; inspect logs")
                status = checkpoint_status(directory, manifest)
                atomic_json(directory / "status.json", dict(status, checked_at=time.time()))
                print(json.dumps(status), flush=True)
                if all(p.poll() is not None for p in children):
                    status = checkpoint_status(directory, manifest, verify_raw=True)
                    if status["completed"] != status["requested"]:
                        raise ValueError("Outage workers exited without completing campaign")
                    atomic_json(directory / "complete.json", dict(status, completed_at=time.time()))
                    return
                time.sleep(30)
        finally:
            for process in children:
                kill_tree(process)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--start-id", type=int, default=0)
    parser.add_argument("--campaign-dir", type=Path, default=ROOT / "runs" / "outage_full")
    parser.add_argument("--worker-index", type=int)
    args = parser.parse_args()
    directory = args.campaign_dir.resolve()
    if not directory.is_relative_to(ROOT / "runs"):
        parser.error("campaign-dir must be below runs/")
    if args.worker_index is not None:
        worker_main(directory, args.worker_index)
        return
    if not 1 <= args.workers <= 3 or not 1 <= args.reps <= 120 or not 0 <= args.start_id <= 5741:
        parser.error("Invalid workers, repetitions or stack id")
    manifest = make_manifest(args.workers, args.reps, args.start_id)
    if args.list:
        print(json.dumps(manifest, indent=2))
    elif args.run:
        launch(directory, manifest)
    else:
        parser.error("Choose --run or --list")


if __name__ == "__main__":
    main()
