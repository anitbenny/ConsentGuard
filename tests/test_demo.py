import asyncio
import pytest
from demo import demonstrate
from experiments.stack import Stack


@pytest.mark.slow
def test_demo():
    with Stack(95, ttl=0) as stack:
        asyncio.run(demonstrate(stack))
        assert (stack.run_dir / "demo.json").is_file()
