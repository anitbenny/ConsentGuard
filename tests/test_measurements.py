import asyncio
import secrets
from types import SimpleNamespace

import pytest
from config import ROOT
from experiments.run_propagation import run_config
from experiments.stack import Stack
from experiments.summarize import summarize


@pytest.mark.slow
def test_live_propagation_measurements_and_generated_summary(tmp_path):
    output = ROOT / "runs" / f"propagation_smoke_{secrets.token_hex(6)}.csv"
    for mode in ("b1", "b2", "h"):
        ttl = {"b1": 30, "b2": 10, "h": 0}[mode]
        prop = "poll" if mode == "b2" else "push"
        args = SimpleNamespace(reps=1, design=mode, prop=prop, ttl=ttl, cond="normal", window=2,
                               stack_id=97, out=output)
        with Stack(97, mode=mode, ttl=ttl, prop=prop, latency=True) as stack:
            asyncio.run(run_config(args, stack, completed=set()))
    summary = summarize([output], output=tmp_path / "reports")
    assert sum(row["n"] for row in summary) == 3
    hardened = next(row for row in summary if row["design"] == "h")
    assert hardened["false_denials"] == 0
    assert hardened["late_grants"] == 0
    assert hardened["no_denial"] == 0
    assert (tmp_path / "reports" / "settled_time.png").stat().st_size > 0


def test_summary_rejects_missing_data(tmp_path):
    with pytest.raises(FileNotFoundError):
        summarize([], output=tmp_path)
    path = tmp_path / "bad.csv"
    path.write_text("design,rep\nh,0\n")
    with pytest.raises(ValueError, match="Missing columns"):
        summarize([path], output=tmp_path)
