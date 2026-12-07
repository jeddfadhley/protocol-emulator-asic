"""sigrok's protocol decoders (code we did not write) check PEMU's pin
traces from the existing scenarios. See pemu/independent.py.

The real-speed variants of the five checks that run time-scaled here take
minutes; they run with PEMU_REAL_TIMING=1 (and in the sigrok workflow,
through `pemu.sigrok_cli export-independent --timing all`)."""

import os

import pytest

from pemu.independent import CHECKS, REAL_TIMING


def _id(c):
    return c[0].replace(" ", "_").replace("/", "")


@pytest.mark.parametrize("check", CHECKS, ids=_id)
def test_independent(check):
    proto, scenario, decoder, fn = check
    fn()


@pytest.mark.skipif(not os.environ.get("PEMU_REAL_TIMING"),
                    reason="real-speed variants take minutes: set PEMU_REAL_TIMING=1")
@pytest.mark.parametrize("check", REAL_TIMING, ids=_id)
def test_independent_real_timing(check):
    proto, scenario, decoder, fn = check
    fn()
