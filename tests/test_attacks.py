import asyncio
import csv
import json
import pytest
from config import ROOT
from experiments.attacks import attack_design
from experiments.attack_table import build
from experiments.stack import Stack


@pytest.mark.slow
def test_complete_attack_matrix():
    rows = []
    for design in ("b1", "b2", "h"):
        with Stack(94, mode=design, ttl=0, test_hooks=True) as stack:
            rows.extend(asyncio.run(attack_design(stack)))
    output = ROOT / "runs" / "attacks.csv"
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    build(output)
    assert len(rows) == 42
    for row in rows:
        assert row["result"] != "ERROR", row
        if row["design"] == "b1" and row["attack_id"] == "A12":
            assert row["result"] == "NOT_APPLICABLE"
        if row["attack_id"] in {"A9", "A11"}:
            assert all(d["status"] != 404 for d in json.loads(row["notes"]))
        if row["design"] == "h":
            assert row["result"] == ("DETECTED" if row["attack_id"] == "A14" else "BLOCKED"), row
    from experiments.attack_table import attribution
    b2_a10 = next(r for r in rows if r["design"] == "b2" and r["attack_id"] == "A10")
    assert all(d["different_control"] for d in attribution(b2_a10))
    assert {d["reason"] for d in attribution(b2_a10)} == {"fields", "subject"}
