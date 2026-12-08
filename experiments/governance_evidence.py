"""Execute receipt/history and orphan-detection evidence on a separate H stack."""
import asyncio

from common.crypto_utils import load_or_create_sk, pub_b64
from config import ROOT
from consent_service.consent import ConsentService
from consent_service.db import Database
from docs.consent_history_builder import consent_history
from experiments.bootstrap import World
from experiments.evidence import atomic_json
from experiments.stack import Stack


async def exercise(stack):
    async with World(stack) as world:
        await world.prepare("P001")
        checks = []
        for proc, purpose, fields, holder in (("delivery", "delivery", ["address"], world.delivery_client),
                                              ("analytics", "analytics", ["order_history"], world.analytics_client)):
            result = await holder.call(proc, "P001", purpose, fields)
            checks.append(dict(purpose=purpose, status=result.status))
            if result.status != 200:
                raise RuntimeError("Authorized evidence access failed")
        await world.withdraw("P001")
        result = await world.analytics_client.call("analytics", "P001", "analytics", ["order_history"])
        if result.status != 403 or result.body.get("error") != "revoked":
            raise RuntimeError("History evidence did not observe revocation")
        checks.append(dict(purpose="analytics", status=result.status, reason=result.body["error"]))
        # The administrative hook is explicitly enabled only for this synthetic drill.
        response = await world.client.post(stack.consent_url + "/test/mint_orphan",
            headers={"X-Admin": stack.settings.admin_token}, json=dict(pid="P002", purpose="analytics", aud="analytics",
                                                                    holder_pub=pub_b64(world.analytics_client.key)))
        response.raise_for_status()
        return checks


def run():
    with Stack(5, mode="h", ttl=0, test_hooks=True) as stack:
        checks = asyncio.run(exercise(stack))
        db = Database(stack.run_dir / "consent_service.db")
        try:
            service = ConsentService(db, load_or_create_sk(stack.run_dir / "cs_key.bin"))
            orphans = service.audit_orphans()
            tokens = db.query("SELECT COUNT(*) AS n FROM tokens")[0]["n"]
            events = db.query("SELECT COUNT(*) AS n FROM consent_events")[0]["n"]
        finally:
            db.close()
        if len(orphans) != 1 or orphans[0]["event_id"] != "orphan":
            raise RuntimeError("Deliberately orphaned token was not detected")
        history = consent_history(stack.run_dir / "consent_service.db", "P001")
        raw = dict(run_dir=stack.run_dir.relative_to(ROOT).as_posix(), checks=checks, token_count=tokens,
                   consent_event_count=events, orphan_count=len(orphans), orphans=orphans,
                   injected_orphan=True, history=history)
        atomic_json(ROOT / "runs" / "governance.json", raw)
        atomic_json(ROOT / "reports" / "consent_history_P001.json", history)
        text = (f"Source: runs/governance.json; store: {raw['run_dir']}/consent_service.db\n"
                f"Stored consent events: {events}\nStored tokens: {tokens}\nDetected orphan tokens: {len(orphans)}\n"
                "The orphan was deliberately minted by the authenticated lab test hook. All other stored tokens map to consent events.\n")
        (ROOT / "reports" / "orphan_audit.txt").write_text(text, encoding="utf-8")
    print(text)
    return raw


if __name__ == "__main__":
    run()
