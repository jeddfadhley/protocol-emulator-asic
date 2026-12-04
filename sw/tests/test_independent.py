"""sigrok's protocol decoders (code we did not write) check PEMU's pin
traces from the existing scenarios. See pemu/independent.py."""

import pytest

from pemu.independent import CHECKS


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c[0].replace(" ", "_").replace("/", ""))
def test_independent(check):
    proto, scenario, decoder, fn = check
    fn()
