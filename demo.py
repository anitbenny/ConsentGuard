"""One-command demonstration using real processes and synthetic records."""
import asyncio
import json
import time

from common.request_sig import signed_headers
from config import ROOT
from experiments.bootstrap import World
from experiments.evidence import atomic_json
from experiments.stack import Stack


async def demonstrate(stack):
    results = []
    async with World(stack) as world:
        print("\nLogin, notices and affirmative purpose-specific consent", flush=True)
        for purpose in ("delivery", "analytics", "order_status"):
            consent = await world.give_consent("P001", purpose)
            print(f"{purpose}: event={consent['event']['event_id']}; receipt={consent['receipt']}; "
                  f"event hash={consent['event_hash']}", flush=True)

        def record(label, result, expected):
            row = {"check": label, "status": result.status, "reason": result.body.get("error", "allowed"), "expected": expected}
            results.append(row)
            print(f'{label}: HTTP {row["status"]} ({row["reason"]})', flush=True)
            assert result.status == expected, row

        record("Delivery consent permits address", await world.delivery_client.call("delivery", "P001", "delivery", ["address"]), 200)
        record("Analytics consent permits order history", await world.analytics_client.call("analytics", "P001", "analytics", ["order_history"]), 200)
        record("Agent consent permits order status", await world.agent.call("delivery", "P001", "order_status", ["order_status"]), 200)
        print("\nAgent scope, subject and request-binding checks", flush=True)
        agent_token = world.agent.tokens[("P001", "order_status")]
        record("Agent cannot access analytics", await world.agent.call("analytics", "P001", "analytics", ["order_history"], token=agent_token), 403)
        token = world.delivery_client.tokens[("P001", "delivery")]
        record("P001 token cannot access P002", await world.delivery_client.call("delivery", "P002", "delivery", ["address"], token=token), 403)
        headers = signed_headers(world.delivery_client.key, "GET", "/data/P001", {"purpose": "delivery", "fields": "address"}, b"", token)
        record("Tampered request is rejected", await world.delivery_client.call("delivery", "P001", "delivery", ["pin"], headers=headers), 403)
        print("\nWithdraw analytics while delivery and order status continue", flush=True)
        await world.withdraw("P001")
        record("Withdrawn analytics is denied", await world.analytics_client.call("analytics", "P001", "analytics", ["order_history"]), 403)
        record("Delivery continues after analytics withdrawal", await world.delivery_client.call("delivery", "P001", "delivery", ["address"]), 200)
        record("Agent order status continues", await world.agent.call("delivery", "P001", "order_status", ["order_status"]), 200)
    output = stack.run_dir / "demo.json"
    evidence = {"recorded_at": time.time(), "checks": results, "run_dir": stack.run_dir.relative_to(ROOT).as_posix()}
    atomic_json(output, evidence)
    print(f"Raw demonstration evidence: {output}")
    return evidence


def main():
    with Stack(0, ttl=0) as stack:
        evidence = asyncio.run(demonstrate(stack))
    atomic_json(ROOT / "runs" / "final_demo.json", evidence)
    print(f"\nSettled-time chart: {ROOT / 'reports' / 'settled_time.png'}")
    print(f"Outage decision: {ROOT / 'reports' / 'decision_table.md'}")
    incident = ROOT / "docs" / "ir_drill_record.md"
    print(f"Incident drill record: {incident}")
    if incident.exists():
        print(incident.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
