"""Full-window outage observations and explicitly simulated offline withdrawal."""
import asyncio
import sqlite3
import time
from contextlib import closing

from consent_service.status_list import LIST_ID, StatusList, check_index


def offline_revoke(db_path, status_index, *, service_stopped=False):
    if not service_stopped:
        raise ValueError("Consent service must be stopped before offline withdrawal")
    check_index(status_index)
    # mode=rw prevents an incorrect path from creating a new consent store.
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=rw", uri=True, timeout=10)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN IMMEDIATE")
        event = conn.execute("SELECT e.event_id FROM tokens t JOIN consent_events e USING(event_id) WHERE t.status_index=?", (status_index,)).fetchone()
        if event is None:
            raise ValueError("Status index has no stored consent event")
        previous = conn.execute("SELECT * FROM withdrawals WHERE event_id=?", (event[0],)).fetchone()
        if previous:
            return dict(previous)
        row = conn.execute("SELECT bits,version FROM status_list WHERE list_id=?", (LIST_ID,)).fetchone()
        status = StatusList.from_bytes(row[0], row[1])
        status.revoke(status_index)
        conn.execute("UPDATE status_list SET bits=?,version=? WHERE list_id=?", (bytes(status.bits), status.version, LIST_ID))
        timestamp = time.time()
        conn.execute("INSERT INTO withdrawals(event_id,ts,state,version) VALUES (?,?,?,?)",
                     (event[0], timestamp, "propagation_pending", status.version))
        conn.executemany("INSERT INTO withdrawal_transitions VALUES (?,?,?)",
                         [(event[0], timestamp, state) for state in ("withdrawn", "propagation_pending")])
        conn.commit()
        return dict(event_id=event[0], ts=timestamp, state="propagation_pending", version=status.version,
                    commit_perf=time.perf_counter(), commit_epoch=time.time())


def derive_metrics(raw):
    withdrawal = raw["withdrawal"]["perf_s"]
    observations = raw["observations"]
    if any(row["recv_s"] < row["send_s"] or row["send_s"] < 0 for row in observations):
        raise ValueError("Invalid outage observation time")
    analytics = [r for r in observations if r["processor"] == "analytics" and r["send_s"] >= withdrawal]
    grants = [r for r in analytics if r["status"] == 200]
    denials = [r for r in analytics if r["status"] in (401, 403)]
    delivery = [r for r in observations if r["processor"] == "delivery"]
    agent = [r for r in observations if r["processor"] == "agent"]
    first = min((r["recv_s"] for r in denials), default=None)
    return dict(analytics_grants_after_withdrawal=len(grants), fields_exposed=sum(r["fields"] for r in grants),
                delivery_denied=sum(r["status"] in (401, 403) or r["reason"] == "cm_down" for r in delivery),
                delivery_total=len(delivery), delivery_unavailable=sum(r["status"] not in (200, 401, 403) for r in delivery),
                analytics_unavailable=sum(r["status"] not in (200, 401, 403) for r in analytics),
                agent_denied=sum(r["status"] in (401, 403) for r in agent),
                agent_unavailable=sum(r["status"] not in (200, 401, 403) for r in agent),
                status_fetches_per_min=raw["status_fetches"] / (raw["window_s"] / 60),
                first_deny_s=None if first is None else first - withdrawal,
                settled_s=max((r["recv_s"] - withdrawal for r in grants), default=0),
                censored=not analytics or not denials or analytics[-1]["status"] not in (401, 403))


async def trial(world, pid, status_index):
    stack = world.stack
    calls = [lambda: world.analytics_client.call("analytics", pid, "analytics", ["order_history"]),
             lambda: world.delivery_client.call("delivery", pid, "delivery", ["address"]),
             lambda: world.agent.call("delivery", pid, "order_status", ["order_status"])]
    for _ in range(20):
        results = await asyncio.gather(*(call() for call in calls))
    if any(r.status != 200 for r in results):
        raise RuntimeError("Outage warm-up did not establish authorized access")

    async def fetches():
        response = await world.client.get(stack.consent_url + "/metrics")
        response.raise_for_status()
        return response.json()["status_fetches"]

    baseline = await fetches()
    t0, epoch = time.perf_counter(), time.time()
    raw = dict(window_s=75, t0_epoch=epoch, observations=[], timeline=[], run_dir=stack.run_dir.name)
    counts = {}

    async def at(offset, action, label):
        await asyncio.sleep(max(0, t0 + offset - time.perf_counter()))
        started = time.perf_counter() - t0
        result = await action()
        raw["timeline"].append(dict(stage=label, scheduled_s=offset, started_s=started,
                                    completed_s=time.perf_counter() - t0))
        return result

    async def stop():
        counts["before_stop"] = await fetches()
        await asyncio.to_thread(stack.stop_consent)

    async def revoke():
        if "before_stop" not in counts or stack.processes["consent"].poll() is None:
            raise RuntimeError("Consent service was not stopped before offline withdrawal")
        result = await asyncio.to_thread(offline_revoke, stack.run_dir / "consent_service.db", status_index,
                                         service_stopped=True)
        result["perf_s"] = result.pop("commit_perf") - t0
        raw["withdrawal"] = result

    async def restart():
        await asyncio.to_thread(stack.start_consent)

    tasks = [asyncio.create_task(at(offset, action, name)) for offset, action, name in
             ((10, stop, "stop_consent"), (15, revoke, "offline_withdrawal"), (70, restart, "start_consent"))]
    try:
        while time.perf_counter() - t0 < raw["window_s"]:
            for task in tasks:
                if task.done() and not task.cancelled() and task.exception():
                    raise task.exception()
            results = await asyncio.gather(*(call() for call in calls))
            for processor, result in zip(("analytics", "delivery", "agent"), results):
                raw["observations"].append(dict(processor=processor, send_s=result.t_send - t0,
                                                recv_s=result.t_recv - t0, status=result.status,
                                                fields=result.n_fields, reason=result.body.get("error", "")))
            await asyncio.sleep(.02)
        await asyncio.gather(*tasks)
        counts["after_restart"] = await fetches()
        raw["counter_snapshots"] = dict(warmup_end=baseline, **counts)
        raw["status_fetches"] = counts["before_stop"] - baseline + counts["after_restart"]
        raw["elapsed_s"] = time.perf_counter() - t0
        return raw
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
