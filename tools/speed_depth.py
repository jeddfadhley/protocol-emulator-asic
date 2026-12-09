#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Count generic gate levels on the IMEM-to-pin and IMEM feedback paths.

Run these commands from the source tree.

    yosys -p 'read_verilog src/*.v; synth -flatten -top tt_um_jeddfadhley_protocol_emu; write_json chip.json'
    python3 tools/speed_depth.py chip.json

Each combinational cell counts as one level. Paths stop at flops and SRAMs.
"""

import argparse
import json
from functools import cache
from pathlib import Path


def report(path):
    chip = json.loads(path.read_text())["modules"]["tt_um_jeddfadhley_protocol_emu"]
    cells = chip["cells"]
    drivers = {
        bit: cell
        for cell in cells.values()
        for port, bits in cell["connections"].items()
        if cell["port_directions"][port] == "output"
        for bit in bits
    }

    def inputs(cell):
        return [bit for port, bits in cell["connections"].items()
                if cell["port_directions"][port] == "input" for bit in bits]

    # Include data, reset and enable inputs of the receiving register bank.
    endpoints = {}
    for bank in ("pin_out", "pin_oe", "pin_late"):
        pins = chip["netnames"][f"u_core.{bank}"]["bits"]
        flops = [drivers[pin] for pin in pins]
        assert all("DFF" in flop["type"] for flop in flops)
        endpoints[bank] = [bit for flop in flops for bit in inputs(flop)]

    print(f"{path}     pin_out  pin_oe  pin_late  A_ADDR")
    for index in range(3):
        sram = cells[f"u_core.u_imem{index}.g512.sram"]["connections"]
        launch = set(sram["A_DOUT"])

        @cache
        def depth(bit):
            if bit in launch:
                return 0
            cell = drivers.get(bit)
            if not cell or not cell["type"].startswith("$_") or "FF" in cell["type"]:
                return None
            reachable = [n for b in inputs(cell) if (n := depth(b)) is not None]
            return 1 + max(reachable) if reachable else None

        sinks = [*endpoints.values(), sram["A_ADDR"]]
        levels = [max(n for bit in bits if (n := depth(bit)) is not None) for bits in sinks]
        print(f"IMEM{index} DOUT", *(f"{n:8}" for n in levels))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlists", type=Path, nargs="+")
    for netlist in parser.parse_args().netlists:
        report(netlist)
