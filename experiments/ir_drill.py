"""Execute and preserve a real B2 late-enforcement incident drill."""
import asyncio
import time

from config import ROOT
from docs.audit_evidence import export_audit, find_post_withdrawal_grants
from docs.build_ir_record import build
from experiments.bootstrap import World
from experiments.evidence import atomic_json
from experiments.stack import Stack


def observation(result, anchor_perf, anchor_epoch):
    return dict(status=result.status, reason=result.body.get("error", ""), fields=result.n_fields,
                send_epoch=anchor_epoch + result.t_send - anchor_perf,
                receive_epoch=anchor_epoch + result.t_recv - anchor_perf)


async def execute(stack):
    anchor_perf, anchor_epoch = time.perf_counter(), time.time()
    paths = {proc: stack.run_dir / proc / "pep.db" for proc in ("delivery", "analytics")}
    timeline = []
    def stage(name, detail):
        timeline.append(dict(stage=name, ts=time.time(), detail=detail))
        print(f"{name}: {detail}", flush=True)
    async with World(stack) as world:
        await world.prepare("P001")
        call = lambda: world.analytics_client.call("analytics", "P001", "analytics", ["order_history"])
        # Publish/archive a signed pre-withdrawal version for the recorded fallback.
        response = await world.client.get(stack.consent_url + "/status/cg-revocation-1")
        response.raise_for_status()
        old_version = response.json()["body"]["version"]
        (await world.admin("analytics", "refresh")).raise_for_status()
        if (await call()).status != 200:
            raise RuntimeError("IR drill failed to establish authorized pre-withdrawal access")
        withdrawal = await world.withdraw("P001")
        sent = []
        deadline = time.perf_counter() + 2
        grants = []
        while time.perf_counter() < deadline:
            sent.append(observation(await call(), anchor_perf, anchor_epoch))
            grants = find_post_withdrawal_grants(withdrawal["ts"], paths, "P001")
            if grants:
                break
            await asyncio.sleep(.02)
        forced = not grants
        if forced:
            response = await world.client.post(stack.consent_url + "/test/serve_version",
                headers={"X-Admin": stack.settings.admin_token}, json={"version": old_version})
            response.raise_for_status()
            (await world.admin("analytics", "refresh")).raise_for_status()
            sent.append(observation(await call(), anchor_perf, anchor_epoch))
            grants = find_post_withdrawal_grants(withdrawal["ts"], paths, "P001")
            response = await world.client.post(stack.consent_url + "/test/serve_version",
                headers={"X-Admin": stack.settings.admin_token}, json={"version": None})
            response.raise_for_status()
        if not grants:
            raise RuntimeError("No audited post-withdrawal grant; cannot fabricate an incident")
        stage("Detect", "Audit shows analytics access after withdrawal on the B2 baseline.")
        stage("Triage", f"Processor analytics; principal P001; grants={len(grants)}; fields={sum(len(r['fields']) for r in grants)}.")
        (await world.admin("analytics", "refresh")).raise_for_status()
        contained = observation(await call(), anchor_perf, anchor_epoch)
        if contained["status"] != 403 or contained["reason"] != "revoked":
            raise RuntimeError("Containment did not confirm a revocation denial")
        stage("Contain", "Service owner refreshed signed status; the next analytics call was denied as revoked.")
        stage("Notify", "Internal drill record to DPO: synthetic post-withdrawal processing requires incident assessment.")
        stage("Recover", "Service owner begins continuous recovery observations.")
        start_perf, start_epoch = time.perf_counter(), time.time()
        recovery = []
        while time.perf_counter() - start_perf < 10:
            recovery.append(observation(await call(), anchor_perf, anchor_epoch))
            await asyncio.sleep(.02)
        end_epoch = time.time()
        if any(row["status"] != 403 or row["reason"] != "revoked" for row in recovery):
            raise RuntimeError("Recovery included access or an inconclusive denial")
        stage("Close", "Incident lead preserves evidence and assigns cache-policy review to the service owner.")
        return dict(pid="P001", design="b2", run_dir=stack.run_dir.relative_to(ROOT).as_posix(),
                    withdraw_ts=withdrawal["ts"], forced_stale=forced,
                    root_cause="B2 periodically refreshes revocation and permits access using its last accepted status between refreshes",
                    timeline=timeline, post_withdrawal_grants=grants, observations=sent,
                    containment_observation=contained, recovery=dict(start_epoch=start_epoch, end_epoch=end_epoch,
                    requested_window_s=10, observations=recovery))


def run():
    with Stack(5, mode="b2", refresh_s=10, test_hooks=True) as stack:
        raw = asyncio.run(execute(stack))
        atomic_json(ROOT / "runs" / "ir_drill.json", raw)
        export_audit({p: stack.run_dir / p / "pep.db" for p in ("delivery", "analytics")}, ROOT / "reports" / "audit_log.csv")
    build()
    return raw


if __name__ == "__main__":
    run()
