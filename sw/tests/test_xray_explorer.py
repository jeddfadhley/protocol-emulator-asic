"""The X-ray explorer page (docs/xray-explorer) against the Python X-ray:
PEMU's own uart_rx mapped by the real firmware on pemu.js must give the same
map, the same predicted map and the same received bytes as the Python model
(xray_study.self_map), cell for cell and shot for shot; and the page's
simulated receivers must receive the same bytes as xray_devices.UartEcho.
Needs node."""

import asyncio
import json
import os
import shutil
import subprocess

import pytest

from pemu.bench import ModelBench
from pemu.more import xray_study
from pemu.more.xray import PemuLink
from pemu.more.xray_devices import UartEcho, drive
from pemu.more.xray_study import frame_stim, glitch_cells, self_map

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
CHECK = os.path.join(ROOT, "docs", "xray-explorer", "check.js")
NODE = shutil.which("node")


class _Log(PemuLink):
    shots = []

    async def shot(self, stim, mode="record", **kw):
        r = await super().shot(stim, mode, **kw)
        _Log.shots.append([r.bytes, r.framing])
        return r


def python_map(k, positions, widths, div=xray_study.SELF_DIV):
    _Log.shots = []
    pred = {}
    bit = 8 * (div + 1)
    res, bad, _ = asyncio.run(self_map(ModelBench(), div, glitch_cells(bit, k, positions, widths),
                                       predicted=pred))
    assert not bad
    key = lambda d: {f"{p},{w}": v for (p, w), v in d.items()}  # noqa: E731
    return dict(div=div, k=k, positions=positions, widths=widths, measured=key(res),
                predicted=key(pred), shots=list(_Log.shots))


DEVICES = [dict(n=16, taps=[7, 8, 9], verify=True), dict(n=16, taps=[8], verify=False),
           dict(n=8, taps=[4], verify=False), dict(n=16, taps=[4, 5, 6], verify=True)]


def device_cases():
    out = []
    bit = 80
    for i, spec in enumerate(DEVICES):
        for err in (-0.03, 0.0, 0.0137):
            for k in (1, 8):
                for p in range(0, 80, 7):
                    for w in (6, 9, 14, 22, 37):
                        probe = ("G", k, p / bit, w / bit)
                        try:
                            stim = frame_stim([(probe, 0)], bit)
                        except ValueError:
                            continue
                        for phase in (0.0625, 0.31, 0.9375):
                            dev = UartEcho(bit, n=spec["n"], taps=tuple(spec["taps"]), err=err,
                                           verify=spec["verify"], phase=phase)
                            drive(dev, 1, stim.edges, round(3 * bit) + round(14 * bit))
                            out.append(dict(spec=dict(spec, err=err), bit=bit, probe=list(probe),
                                            phase=phase, rx=[[b, fe] for b, fe in dev.rx_log]))
    return out


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_explorer_matches_python(tmp_path, monkeypatch):
    monkeypatch.setattr(xray_study, "PemuLink", _Log)
    widths = [6, 8, 14, 22, 30, 40]
    maps = [python_map(k, list(range(0, 80, 3)), widths) for k in (1, 8)]
    for m in maps:
        vals = list(m["measured"].values())
        assert True in vals and False in vals, "the grid should cross the boundary"
    assert None in maps[0]["measured"].values(), "and include cells replay cannot play"
    devices = device_cases()
    assert sum(d["rx"] == [[0xFF, False]] for d in devices) > len(devices) // 3
    assert any(d["rx"] and d["rx"][0][0] != 0xFF for d in devices)
    cases = tmp_path / "cases.json"
    cases.write_text(json.dumps({"maps": maps, "devices": devices}))
    r = subprocess.run([NODE, CHECK, str(cases)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and r.stdout.startswith("OK"), r.stdout + r.stderr
