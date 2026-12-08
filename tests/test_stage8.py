import time
import pytest
from experiments.bootstrap import Result
from experiments.matrix import configurations
from experiments.propagation import trial
from experiments.stats import boot_ci


@pytest.mark.parametrize("pattern", ["settles", "late", "never", "unavailable"])
async def test_observation_semantics(pattern):
    state = {"withdrawn": None}
    def result(status):
        now = time.perf_counter()
        return Result(status, {}, now, now, 1 if status == 200 else 0)
    async def good():
        return result(200)
    async def analytics():
        if state["withdrawn"] is None:
            return result(200)
        elapsed = time.perf_counter() - state["withdrawn"]
        if pattern == "never":
            status = 200
        elif pattern == "unavailable":
            status = None
        elif pattern == "late":
            status = 200 if elapsed < 0.08 or elapsed > 0.18 else 403
        else:
            status = 200 if elapsed < 0.08 else 403
        return result(status)
    async def withdraw():
        state["withdrawn"] = time.perf_counter()
    metrics = await trial(analytics, good, good, withdraw, window_s=0.3, poll_ms=5, warmup=0)
    assert metrics["false_denials"] == 0
    if pattern == "settles":
        assert 0.04 < metrics["first_deny_s"] < 0.2
        assert 0 < metrics["settled_s"] < metrics["first_deny_s"]
        assert metrics["late_grants"] == 0 and not metrics["censored"]
    elif pattern == "late":
        assert metrics["late_grants"] > 0 and metrics["censored"]
    else:
        assert metrics["first_deny_s"] is None and metrics["censored"]
        if pattern == "unavailable":
            assert metrics["analytics_unavailable"] > 0


async def test_failed_withdrawal_is_not_a_valid_trial():
    async def good():
        now = time.perf_counter()
        return Result(200, {}, now, now, 1)
    async def withdraw():
        raise RuntimeError("withdrawal failed")
    with pytest.raises(RuntimeError, match="withdrawal failed"):
        await trial(good, good, good, withdraw, window_s=0.1, poll_ms=1, warmup=0)


def test_matrix_and_statistics():
    rows = configurations()
    assert len(rows) == 24
    assert sum(r["design"] == "h" for r in rows) == 18
    assert boot_ci([2, 2, 2], n=100) == (2, 2)
    with pytest.raises(ValueError):
        boot_ci([])
