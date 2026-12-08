"""Count generic gate levels in a flattened Yosys JSON netlist of the chip.

Generate the netlist with read_verilog -DSYNTHESIS src/*.v, synth -flatten
-top tt_um_jeddfadhley_protocol_emu, and write_json /path/to/chip.json.
Run on both revisions with the same Yosys/ABC build. A macro or flop is a
timing boundary. The result is structural depth, independent of cell delay.
"""

import argparse
import json
from collections import defaultdict
from functools import lru_cache


def measure(module):
    nets = module["netnames"]
    drivers = {}
    sinks = defaultdict(list)
    origins = {"IMEM": set(), "PRAM": set(), "IQ": set(), "register": set()}
    pin_regs = set(nets["u_core.pin_out"]["bits"] + nets["u_core.pin_oe"]["bits"])
    pad_controls = {bit for name in ("u_core.pad_if_low", "u_core.pad_if_high")
                    for bit in nets.get(name, {}).get("bits", [])}
    pad_outputs = set(module["ports"]["uio_out"]["bits"] + module["ports"]["uo_out"]["bits"][:7])
    ends = {"pin register": set(), "pad control": set(), "pad output": pad_outputs,
            "IMEM address": set(), "PRAM address": set(), "any register": set()}
    for name, net in nets.items():
        if name.endswith(".iq"):
            origins["IQ"].update(net["bits"])
    for cell in module["cells"].values():
        kind = cell["type"]
        conn = cell["connections"]
        inputs = [bit for port, bits in conn.items()
                  if cell["port_directions"][port] == "input" for bit in bits
                  if isinstance(bit, int)]
        for port, bits in conn.items():
            if cell["port_directions"][port] == "input":
                for bit in bits:
                    if isinstance(bit, int):
                        sinks[bit].append((kind, port))
        if kind.startswith("RM_IHPSG13"):
            imem = "512x16" in kind
            origins["IMEM" if imem else "PRAM"].update(conn["A_DOUT"])
            ends["IMEM address" if imem else "PRAM address"].update(conn["A_ADDR"])
        elif "DFF" in kind:
            origins["register"].update(conn["Q"])
            data_inputs = {bit for port, bits in conn.items()
                           if port not in ("C", "Q") for bit in bits if isinstance(bit, int)}
            ends["any register"].update(data_inputs)
            if pin_regs.intersection(conn["Q"]):
                ends["pin register"].update(data_inputs)
            if pad_controls.intersection(conn["Q"]):
                ends["pad control"].update(data_inputs)
        elif kind.startswith("$_"):
            for bit in conn["Y"]:
                drivers[bit] = inputs
        elif kind != "$scopeinfo":
            raise ValueError(f"unrecognized cell {kind}")

    # A port can also drive the outside of the design without traversing a cell.
    for name, port in module["ports"].items():
        if port["direction"] == "output":
            for bit in port["bits"]:
                sinks[bit].append(("output", name))
    packet = origins["PRAM"]
    direct = sum(len(sinks[bit]) == 1 and "DFF" in sinks[bit][0][0] and sinks[bit][0][1] == "D"
                 for bit in packet)
    print(f"{len(origins['register'])} register bits, {len(drivers)} combinational gates")
    print(f"Packet SRAM output bits driving only one register D: {direct}/{len(packet)}")

    for label, sources in origins.items():
        @lru_cache(None)
        def depth(bit):
            if bit in sources:
                return 0
            paths = [depth(i) for i in drivers.get(bit, ())]
            longest = max(paths, default=-1)
            return longest + 1 if longest >= 0 else -1

        for destination, endpoints in ends.items():
            levels = max(map(depth, endpoints), default=-1)
            print(f"{label:10s} -> {destination:14s}  {levels if levels >= 0 else 'no path'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlist")
    args = parser.parse_args()
    with open(args.netlist) as stream:
        chip = json.load(stream)["modules"]["tt_um_jeddfadhley_protocol_emu"]
    measure(chip)
