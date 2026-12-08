"""Give and withdraw consent through the live lab APIs."""
import argparse
import json
import os
import re
import time

import httpx
from common.crypto_utils import load_or_create_sk, pub_b64
from config import PURPOSES, Settings

GIVE_STEPS = ("Log in", "View current notice", "Give consent")
WITHDRAW_STEPS = ("Log in", "Withdraw consent")


def flow(settings, pid, purpose, action, emit=print):
    if not re.fullmatch(r"P\d{3}", pid) or not 1 <= int(pid[1:]) <= 120:
        raise ValueError("unknown synthetic principal")
    if purpose not in PURPOSES or action not in {"give", "withdraw"}:
        raise ValueError("invalid consent operation")
    state_path = settings.run_dir / "cli" / f"{pid}_{purpose}.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    with httpx.Client(base_url=settings.consent_url, timeout=5, trust_env=False) as client:
        emit("1. Log in")
        response = client.post("/login", json={"pid": pid})
        response.raise_for_status()
        sid = response.json()["sid"]
        if action == "give":
            emit("2. View current notice")
            response = client.get(f"/notice/{purpose}")
            response.raise_for_status()
            notice = response.json()
            emit(notice["text"])
            key = load_or_create_sk(settings.run_dir / "cli" / f"{pid}_{purpose}.bin")
            emit("3. Give consent")
            aud, fields = PURPOSES[purpose]
            response = client.post("/consent", json={"sid": sid, "purpose": purpose, "aud": aud,
                                                     "categories": fields, "notice_version": notice["version"],
                                                     "action": "agree", "holder_pub": pub_b64(key)})
            response.raise_for_status()
            result = response.json()
            history = json.loads(state_path.read_text()) if state_path.exists() else []
            history.append(result)
            state_path.write_text(json.dumps(history, indent=2))
            steps = len(GIVE_STEPS)
            emit(f'Receipt event: {result["event"]["event_id"]}; hash: {result["event_hash"]}')
        else:
            if not state_path.exists():
                raise ValueError("No consent created by this CLI for that principal and purpose in this run")
            emit("2. Withdraw consent")
            history = json.loads(state_path.read_text())
            for event in history:
                response = client.post(f'/consent/{event["event"]["event_id"]}/withdraw', json={"sid": sid})
                response.raise_for_status()
            steps = len(WITHDRAW_STEPS)
            emit("Withdrawal recorded for the selected purpose.")
        seconds = time.perf_counter() - started
        client.post("/ux/log", json={"action": action, "steps": steps, "seconds": seconds}).raise_for_status()
        return {"action": action, "steps": steps, "seconds": seconds}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["give", "withdraw"])
    parser.add_argument("--pid", default="P001")
    parser.add_argument("--purpose", choices=list(PURPOSES), default="analytics")
    parser.add_argument("--stack-id", type=int, default=0)
    parser.add_argument("--run-dir", required=True, help="Evidence directory printed by experiments.stack up")
    args = parser.parse_args()
    os.environ["STACK_ID"], os.environ["RUN_DIR"] = str(args.stack_id), args.run_dir
    flow(Settings.from_env(), args.pid, args.purpose, args.action)


if __name__ == "__main__":
    main()
