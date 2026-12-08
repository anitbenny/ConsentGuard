"""Finite-window withdrawal metrics. Unavailability is never a policy denial."""
import asyncio
import time


async def _at(absolute, fn):
    await asyncio.sleep(max(0, absolute - time.perf_counter()))
    return await fn()


async def trial(call_analytics, call_delivery, call_agent, do_withdraw, window_s=60,
                poll_ms=20, scheduled=(), warmup=20, observations=None):
    if window_s <= 0 or poll_ms < 0:
        raise ValueError("invalid trial window")
    for _ in range(warmup):
        await asyncio.gather(call_analytics(), call_delivery(), call_agent())
    for call in (call_analytics, call_delivery, call_agent):
        if (await call()).status != 200:
            raise RuntimeError("consent not granted before withdrawal")
    t0_epoch, t0 = time.time(), time.perf_counter()
    tasks = [asyncio.create_task(_at(t0 + offset, fn)) for offset, fn in scheduled]
    async def timed_withdraw():
        await do_withdraw()
        return time.perf_counter() - t0
    withdraw = asyncio.create_task(timed_withdraw())
    first_deny = last_grant = last_analytics_status = withdraw_done = None
    counts = dict(grants_after=0, late_grants=0, false_denials=0, delivery_unavailable=0,
                  agent_denials=0, agent_unavailable=0, analytics_unavailable=0, fields_exposed=0,
                  total_analytics_requests=0, total_delivery_requests=0)
    try:
        while time.perf_counter() - t0 < window_s:
            a, d, g = await asyncio.gather(call_analytics(), call_delivery(), call_agent())
            if observations is not None:
                for label, result in (("analytics", a), ("delivery", d), ("agent", g)):
                    observations.append({"processor": label, "send_s": result.t_send - t0,
                                         "recv_s": result.t_recv - t0, "status": result.status,
                                         "fields": result.n_fields, "reason": result.body.get("error", "")})
            counts["total_analytics_requests"] += 1
            counts["total_delivery_requests"] += 1
            if a.t_send >= t0:
                elapsed = a.t_recv - t0
                last_analytics_status = a.status
                if a.status == 200:
                    counts["grants_after"] += 1
                    counts["fields_exposed"] += a.n_fields
                    last_grant = elapsed
                    if first_deny is not None:
                        counts["late_grants"] += 1
                elif a.status in (401, 403):
                    if first_deny is None:
                        first_deny = elapsed
                else:
                    counts["analytics_unavailable"] += 1
            for label, result in (("delivery", d), ("agent", g)):
                if result.status in (401, 403):
                    counts["false_denials" if label == "delivery" else "agent_denials"] += 1
                elif result.status != 200:
                    counts[label + "_unavailable"] += 1
            if withdraw.done() and withdraw_done is None:
                withdraw_done = withdraw.result()  # A failed withdrawal must fail the trial.
            for task in tasks:
                if task.done():
                    task.result()  # Fault injection failures must not be hidden.
            await asyncio.sleep(poll_ms / 1000)
        withdraw_done = await withdraw
        await asyncio.gather(*tasks)
    finally:
        for task in [withdraw, *tasks]:
            if not task.done():
                task.cancel()
        await asyncio.gather(withdraw, *tasks, return_exceptions=True)
    # No denial, or an unavailable/grant tail, cannot establish settled enforcement.
    censored = first_deny is None or last_analytics_status not in (401, 403)
    return dict(counts, t0_epoch=t0_epoch, first_deny_s=first_deny,
                settled_s=last_grant if last_grant is not None else 0.0,
                censored=censored, window_s=window_s, withdraw_done_s=withdraw_done)
