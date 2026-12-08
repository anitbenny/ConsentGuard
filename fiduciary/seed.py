"""Synthetic plaintext exists only in this seeder and inside authorized processors."""
import argparse
import os
import sqlite3

from nacl.public import PublicKey, SealedBox
from common.crypto_utils import b64u_dec, canon
from common.storage import connect
from config import Settings

CANARIES = (b"CANARY-ADDR-55X", b"CANARY-PHONE-7001", b"CANARY-PIN-918273")


def seed(settings, proc_pubs=None):
    for processor, fields in {"delivery": ["address", "order_status", "phone", "pin"], "analytics": ["order_history"]}.items():
        directory = settings.run_dir / processor
        public = proc_pubs[processor] if proc_pubs else b64u_dec((directory / "x25519_pub.b64").read_text())
        box = SealedBox(PublicKey(public))
        with connect(directory / "records.db") as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS records(pid TEXT,field TEXT,ciphertext BLOB,PRIMARY KEY(pid,field))")
            for n in range(1, 121):
                record = {"address": f"Street {n}, Kochi" + (" CANARY-ADDR-55X" if n == 1 else ""),
                          "phone": "CANARY-PHONE-7001" if n == 1 else f"SYNTHETIC-PHONE-{n}",
                          "pin": "CANARY-PIN-918273" if n == 1 else f"SYNTHETIC-PIN-{n}",
                          "order_status": "shipped", "order_history": [{"order": f"TEST-{n}-{i}", "item": "synthetic item"} for i in range(5)]}
                for field in fields:
                    ciphertext = box.encrypt(canon({"field": field, "value": record[field]}))
                    conn.execute("INSERT OR REPLACE INTO records VALUES (?,?,?)", (f"P{n:03d}", field, ciphertext))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stack-id", type=int, default=0)
    args = parser.parse_args()
    os.environ["STACK_ID"] = str(args.stack_id)
    seed(Settings.from_env())
