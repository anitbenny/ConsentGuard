import argparse
import asyncio
import csv
import json
import os
from pathlib import Path

from config import ROOT
from experiments.bootstrap import World, principal
from experiments.propagation import trial
from experiments.stack import Stack
from experiments.evidence import atomic_json, file_hash
from common.locking import exclusive_lock


def read_completed(path, config, window, verify_raw=True):
    with exclusive_lock(path.with_suffix(".csv.lock"), timeout=10):
        return _read_completed(path, config, window, verify_raw)


def _read_completed(path, config, window, verify_raw=True):
    completed = set()
    if not path.exists():
        return completed
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        required = {"design", "prop", "ttl", "cond", "window_s", "rep", "raw_file"}
        if not required <= set(reader.fieldnames or []):
            raise ValueError(f"Missing checkpoint columns: {path}")
        for row in reader:
            if None in row or any(row.get(k) is None for k in required):
                raise ValueError(f"Incomplete checkpoint row in {path}")
            identity = (row["design"], row["prop"], float(row["ttl"]), row["cond"], float(row["window_s"]))
            if identity != (config["design"], config["prop"], float(config["ttl"]), config["cond"], float(window)):
                continue
            raw = (ROOT / row["raw_file"]).resolve()
            if not raw.is_relative_to(ROOT / "runs") or not raw.is_file():
                raise FileNotFoundError(raw)
            if verify_raw and row.get("raw_sha256") and file_hash(raw) != row["raw_sha256"]:
                raise ValueError(f"Raw observation hash mismatch: {raw}")
            rep = int(row["rep"])
            if rep in completed:
                raise ValueError(f"Duplicate repetition in {path}: {identity}, rep={rep}")
            completed.add(rep)
    return completed


def execute_config(config, stack_id, reps, window, out):
    from types import SimpleNamespace
    window = 120.0 if config["cond"] == "offline20" else float(window)
    completed = read_completed(out, config, window)
    if all(rep in completed for rep in range(reps)):
        return
    args = SimpleNamespace(**config, stack_id=stack_id, reps=reps, window=window, out=out)
    with Stack(stack_id, mode=config["design"], ttl=config["ttl"], prop=config["prop"],
               drop=0.1 if config["cond"] == "drop10" else 0, latency=True) as stack:
        asyncio.run(run_config(args, stack, completed))


def append_row(path, row):
    with exclusive_lock(path.with_suffix(".csv.lock"), timeout=10):
        _append_row(path, row)


def _append_row(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists() and path.stat().st_size > 0
    if exists:
        with path.open(newline="", encoding="utf-8") as stream:
            if next(csv.reader(stream)) != list(row):
                raise ValueError("output CSV schema mismatch")
    with path.open("a", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        if not exists:
            writer.writeheader()
        writer.writerow(row)
        stream.flush()
        os.fsync(stream.fileno())


async def run_config(args, stack, completed):
    async with World(stack) as world:
        for rep in range(args.reps):
            if rep in completed:
                continue
            pid = principal(rep)
            await world.prepare(pid)
            a = lambda: world.analytics_client.call("analytics", pid, "analytics", ["order_history"])
            d = lambda: world.delivery_client.call("delivery", pid, "delivery", ["address"])
            g = lambda: world.agent.call("delivery", pid, "order_status", ["order_status"])
            scheduled = []
            if args.cond == "offline20":
                async def stop():
                    await asyncio.to_thread(stack.stop_service, "analytics")
                async def start():
                    await asyncio.to_thread(stack._start, "analytics")
                scheduled = [(2, stop), (22, start)]
            observations = []
            metrics = await trial(a, d, g, lambda: world.withdraw(pid), window_s=args.window,
                                  scheduled=scheduled, observations=observations)
            raw = stack.run_dir / f"trial_{rep}.json"
            atomic_json(raw, observations)
            row = dict(design=args.design, prop=args.prop, ttl=args.ttl, cond=args.cond, rep=rep,
                       stack_id=args.stack_id, raw_file=str(raw.relative_to(ROOT)), raw_sha256=file_hash(raw), **metrics)
            append_row(args.out, row)
            print(f"{args.design}/{args.prop}/ttl={args.ttl}/{args.cond} repetition {rep + 1}: {metrics}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stack-id", type=int, default=1)
    parser.add_argument("--design", choices=["h", "b1", "b2"], default="h")
    parser.add_argument("--prop", choices=["push", "poll"], default="push")
    parser.add_argument("--ttl", type=float, default=5)
    parser.add_argument("--cond", choices=["normal", "drop10", "offline20"], default="normal")
    parser.add_argument("--reps", type=int, default=30)
    parser.add_argument("--window", type=float, default=60)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    # Baseline cache/refresh policies are fixed experimental definitions.
    if args.design == "b1":
        args.ttl, args.prop = 30.0, "push"
    elif args.design == "b2":
        args.ttl, args.prop = 10.0, "poll"
    if not 1 <= args.reps <= 120:
        parser.error("reps must be between 1 and 120")
    if args.cond == "offline20":
        args.window = 120
    if args.window <= 0:
        parser.error("window must be positive")
    args.out = (args.out or ROOT / "runs" / f"propagation_stack_{args.stack_id}.csv").resolve()
    if not args.out.is_relative_to(ROOT / "runs"):
        parser.error("raw output must be below runs/")
    config = {key: getattr(args, key) for key in ("design", "prop", "ttl", "cond")}
    execute_config(config, args.stack_id, args.reps, args.window, args.out)


if __name__ == "__main__":
    main()
