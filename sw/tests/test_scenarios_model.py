"""Run every protocol scenario on the Python model."""

import asyncio

import pytest

from pemu.bench import ModelBench
from pemu.scenarios import SCENARIOS


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda f: f.__name__)
def test_scenario(scenario):
    asyncio.run(scenario(ModelBench()))


@pytest.mark.parametrize("scenario", [s for s in SCENARIOS if s.__name__.startswith("eth_")],
                         ids=lambda f: f.__name__)
def test_ethernet_60mhz(scenario):
    asyncio.run(scenario(ModelBench(core_hz=60_000_000)))
