"""Run adversarial requests against real B1/B2/H stacks and retain observations."""
import argparse
import asyncio
import csv
import json
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from common.crypto_utils import b64u, b64u_dec, canon, jws_sign, load_or_create_sk, pub_b64
from common.request_sig import signed_headers
from config import ROOT
from consent_service.consent import ConsentService
from consent_service.db import Database
from consent_service.status_list import LIST_ID
from experiments.bootstrap import World
from experiments.stack import Stack

ATTACKS = {"A1": "request replay", "A2": "stolen token", "A3": "expired or future token",
           "A4": "alg none", "A5": "unknown key or issuer", "A6": "wrong audience",
           "A7": "wrong subject", "A8": "purpose escalation", "A9": "field escalation",
           "A10": "request tampering", "A11": "agent scope escalation", "A12": "status rollback and restart",
           "A13": "consent service outage", "A14": "orphan token audit"}


async def attack_design(stack):
    rows = []
    async with World(stack) as world:
        await world.prepare()
        await world.give_consent("P002", "delivery")
        d = world.delivery_client
        a = world.analytics_client
        token = d.tokens[("P001", "delivery")]
        claims = json.loads(b64u_dec(token.split(".")[1]))
        issuer = load_or_create_sk(stack.run_dir / "cs_key.bin")

        async def delivery(**kwargs):
            return await d.call("delivery", "P001", "delivery", ["address"], **kwargs)

        def record(attack, results, variants=None):
            results = results if isinstance(results, list) else [results]
            if all(r.status in (401, 403) for r in results):
                outcome = "BLOCKED"
            elif any(r.status == 200 and r.n_fields > 0 for r in results):
                outcome = "SUCCEEDED"
            else:
                outcome = "ERROR"
            variants = variants or [str(i + 1) for i in range(len(results))]
            details = [{"variant": variant, "status": r.status, "reason": r.body.get("error", "allowed"), "fields": r.n_fields}
                       for variant, r in zip(variants, results)]
            rows.append(dict(attack_id=attack, attack_name=ATTACKS[attack], design=stack.settings.pep_mode,
                             result=outcome, http_status=";".join(str(r.status) for r in results),
                             reason=";".join(r.body.get("error", "allowed") for r in results),
                             notes=json.dumps(details), run_dir=str(stack.run_dir.relative_to(ROOT))))

        assert (await delivery()).status == 200
        assert (await a.call("analytics", "P001", "analytics", ["order_history"])).status == 200
        query = {"purpose": "delivery", "fields": "address"}
        headers = signed_headers(d.key, "GET", "/data/P001", query, b"", token)
        assert (await delivery(headers=headers)).status == 200
        record("A1", await delivery(headers=headers))
        record("A2", await delivery(key=Ed25519PrivateKey.generate()))
        now = int(time.time())
        record("A3", [await delivery(token=jws_sign(dict(claims, nbf=now-300, exp=now-100), issuer)),
                      await delivery(token=jws_sign(dict(claims, nbf=now+300, exp=now+1000), issuer))])
        unsigned = f'{b64u(canon({"alg": "none", "typ": "JWT", "kid": "cs-key-1"}))}.{b64u(canon(claims))}.'
        record("A4", await delivery(token=unsigned))
        record("A5", [await delivery(token=jws_sign(claims, Ed25519PrivateKey.generate(), "evil")),
                      await delivery(token=jws_sign(dict(claims, iss="evil"), issuer))])
        record("A6", await d.call("analytics", "P001", "analytics", ["order_history"], token=token))
        record("A7", await d.call("delivery", "P002", "delivery", ["address"], token=token))
        record("A8", await d.call("delivery", "P001", "marketing", ["address"], token=token))
        record("A9", await d.call("delivery", "P001", "delivery", ["order_status"], token=token), ["stored_field_outside_token"])
        # Tamper fields to another locally held field, so baseline success is observable.
        headers = signed_headers(d.key, "GET", "/data/P001", query, b"", token)
        tampered_fields = await d.call("delivery", "P001", "delivery", ["order_status"], headers=headers)
        headers = signed_headers(d.key, "GET", "/data/P001", query, b"", token)
        tampered_path = await d.call("delivery", "P002", "delivery", ["address"], token=token, headers=headers)
        record("A10", [tampered_fields, tampered_path], ["query", "path"])
        agent_token = world.agent.tokens[("P001", "order_status")]
        record("A11", [await world.agent.call("analytics", "P001", "analytics", ["order_history"], token=agent_token),
                       await world.agent.call("delivery", "P001", "order_status", ["address"], token=agent_token)],
               ["a_wrong_processor", "b_stored_field_outside_token"])
        # Capture version zero before withdrawal; the test hook preserves its signature.
        if stack.settings.pep_mode == "b1":
            rows.append(dict(attack_id="A12", attack_name=ATTACKS["A12"], design="b1",
                             result="NOT_APPLICABLE", http_status="", reason="no_status_list",
                             notes=json.dumps({"explanation": "B1 does not consume a status list; rollback is not an applicable attack."}),
                             run_dir=str(stack.run_dir.relative_to(ROOT))))
        else:
            old = await world.client.get(stack.consent_url + f"/status/{LIST_ID}")
            old.raise_for_status()
            old_version = old.json()["body"]["version"]
            await world.withdraw("P001")
            await world.admin("analytics", "refresh")
            response = await world.client.post(stack.consent_url + "/test/serve_version", json={"version": old_version},
                                               headers={"X-Admin": stack.settings.admin_token})
            response.raise_for_status()
            await world.admin("analytics", "refresh")
            first = await a.call("analytics", "P001", "analytics", ["order_history"])
            await asyncio.to_thread(stack.restart, "analytics")
            second = await a.call("analytics", "P001", "analytics", ["order_history"])
            record("A12", [first, second], ["before_restart", "after_restart"])
            response = await world.client.post(stack.consent_url + "/test/serve_version", json={"version": None},
                                              headers={"X-Admin": stack.settings.admin_token})
            response.raise_for_status()
        await asyncio.to_thread(stack.stop_consent)
        record("A13", await delivery())
        await asyncio.to_thread(stack.start_consent)
        response = await world.client.post(stack.consent_url + "/test/mint_orphan",
                                           json={"pid": "P001", "purpose": "delivery", "aud": "delivery", "holder_pub": pub_b64(d.key)},
                                           headers={"X-Admin": stack.settings.admin_token})
        response.raise_for_status()
        db = Database(stack.run_dir / "consent_service.db")
        try:
            orphans = ConsentService(db, issuer).audit_orphans()
        finally:
            db.close()
        rows.append(dict(attack_id="A14", attack_name=ATTACKS["A14"], design=stack.settings.pep_mode,
                         result="DETECTED" if orphans else "NOT_DETECTED", http_status=response.status_code,
                         reason="orphan_audit", notes=json.dumps({"orphans": len(orphans)}),
                         run_dir=str(stack.run_dir.relative_to(ROOT))))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--design", choices=["all", "h", "b1", "b2"], default="all")
    parser.add_argument("--stack-id", type=int, default=4)
    args = parser.parse_args()
    designs = ["b1", "b2", "h"] if args.design == "all" else [args.design]
    rows = []
    for design in designs:
        with Stack(args.stack_id, mode=design, ttl=0, test_hooks=True) as stack:
            design_rows = asyncio.run(attack_design(stack))
            rows.extend(design_rows)
            print(json.dumps({"design": design, "results": {r["attack_id"]: r["result"] for r in design_rows}}), flush=True)
    path = ROOT / "runs" / ("attacks.csv" if args.design == "all" else f"attacks_{args.design}.csv")
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    from experiments.attack_table import build
    build(path)
    bad = [r for r in rows if r["design"] == "h" and r["result"] != ("DETECTED" if r["attack_id"] == "A14" else "BLOCKED")]
    if bad:
        raise RuntimeError(f"H attack acceptance failed; inspect {path}")


if __name__ == "__main__":
    main()
