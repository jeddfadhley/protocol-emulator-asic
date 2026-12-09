"""Build the combinational induction step from two flattened Yosys designs."""
import collections
import json
import re
import sys


TOP = "tt_um_jeddfadhley_protocol_emu"


class Design:
    def __init__(self, side):
        with open(f"{side}.json") as stream:
            self.module = json.load(stream)["modules"][TOP]
        self.side = side
        self.cells = self.module["cells"]
        self.ports = self.module["ports"]
        self.nets = self.module["netnames"]
        self.names = {}
        for name, net in self.nets.items():
            if "init" in net.get("attributes", {}):
                raise ValueError(f"{side}: state with an explicit initial value: {name}")
            if net["hide_name"]:
                continue
            for i, bit in enumerate(net["bits"], net.get("offset", 0)):
                # splitnets spells a vector bit as a scalar escaped identifier.
                label = name if len(net["bits"]) == 1 and not i else f"{name}[{i}]"
                self.names[label] = bit
                if len(net["bits"]) == 1 and not i:
                    self.names[f"{name}[0]"] = bit

        self.next_id = 1 + max(b for net in self.nets.values()
                               for b in net["bits"] if isinstance(b, int))
        clock = self.ports["clk"]["bits"][0]
        phases = {clock: 1}
        for cell in self.cells.values():
            p = cell["connections"]
            if cell["type"] in ("$_NOT_", "$not") and p["A"] == [clock]:
                phases[p["Y"][0]] = 0
        self.state = {}
        for name, cell in list(self.cells.items()):
            kind = cell["type"]
            if kind == "$scopeinfo":
                del self.cells[name]
                continue
            if kind not in ("$dff", "$_DFF_P_", "$_DFF_N_"):
                continue  # The final miter accepts only combinational AIG cells.
            p = cell["connections"]
            if kind == "$dff":
                clk, rising = p["CLK"][0], int(cell["parameters"]["CLK_POLARITY"], 2)
            else:
                clk, rising = p["C"][0], int(kind == "$_DFF_P_")
            if clk not in phases:
                raise ValueError(f"{side}: unsupported clock on {name}")
            for q, d in zip(p["Q"], p["D"]):
                self.state[q] = (d, rising == phases[clk])
            del self.cells[name]
        if not self.state:
            raise ValueError(f"{side}: no clocked state found")

    def fresh(self, width):
        bits = list(range(self.next_id, self.next_id + width))
        self.next_id += width
        return bits

    def input(self, name):
        bit, = self.fresh(1)
        self.port(name, "input", bit)
        return bit

    def port(self, name, direction, bit):
        if name in self.nets or name in self.ports:
            raise ValueError(f"Proof port collides with design name {name}")
        self.ports[name] = {"direction": direction, "bits": [bit]}
        self.nets[name] = {"hide_name": 0, "bits": [bit], "attributes": {}}

    def drive(self, q, value):
        self.cells[f"$state_driver{q}"] = {
            "hide_name": 1, "type": "$pos", "attributes": {},
            "parameters": {"A_WIDTH": "1", "Y_WIDTH": "1", "A_SIGNED": "0"},
            "port_directions": {"A": "input", "Y": "output"},
            "connections": {"A": [value], "Y": [q]},
        }

    def write(self):
        # Work with only the flattened top. Unknown instances fail hierarchy -check.
        with open(f"{self.side}_step.json", "w") as stream:
            json.dump({"modules": {self.side: self.module}}, stream)


def match_read_tag(gold, gate):
    prefix = "u_core.u_mac.rtag"
    if f"{prefix}[5]" not in gate.names or f"{prefix}[3]" in gold.names:
        return
    for design, width in ((gold, 3), (gate, 6)):
        side = design.side
        qbits = [design.names[f"{prefix}[{i}]"] for i in range(width)]
        state = [design.state.pop(q) for q in qbits]
        if not all(rising for _, rising in state):
            raise ValueError(f"{side}: read tag must be rising-edge state")
        rst = design.ports["rst_n"]["bits"]
        rst_in = design.fresh(1)
        design.ports["rst_n"]["bits"] = rst_in
        design.nets["rst_n"]["bits"] = rst_in
        connections = {"rst_in": rst_in, "rst_out": rst, f"{side}_q": qbits,
                       "gold_d": ["0"] * 3, "gate_d": ["0"] * 6}
        connections[f"{side}_d"] = [d for d, _ in state]
        for name, n in (("binary", 3), ("powerup", 6), ("startup", 1)):
            connections[name] = [design.input(f"tag_{name}_{i}") for i in range(n)]
        bits = design.fresh(7)
        for i, bit in enumerate(bits):
            design.port(f"rtag_next_{i}", "output", bit)
        connections[f"{side}_next"] = bits
        outputs = {"rst_out", f"{side}_q", f"{side}_next"}
        design.cells["$rtag_relation"] = {
            "type": "gates_eq_rtag", "hide_name": 1, "attributes": {}, "parameters": {},
            "connections": connections,
            "port_directions": {k: "output" if k in outputs else "input" for k in connections},
        }
    print("MAC rtag: 3 RTL / 6 gate bits, 7 checks (six encoded D bits and legal RTL successor)")


def main():
    gold, gate = Design("gold"), Design("gate")
    def interface(mod):
        return {n: (p["direction"], len(p["bits"])) for n, p in mod.ports.items()}
    if interface(gold) != interface(gate):
        raise ValueError("chip/SRAM port names, directions or widths differ")
    chip = [p for n, p in gold.ports.items() if ".sram." not in n and p["direction"] == "output"]
    srams = [p for n, p in gold.ports.items() if ".sram." in n]
    def bit_count(ports, direction):
        return sum(len(p["bits"]) for p in ports if p["direction"] == direction)
    print(f"Chip output bits {bit_count(chip, 'output')}; SRAM input pins checked "
          f"{bit_count(srams, 'output')}, shared SRAM read bits {bit_count(srams, 'input')}")
    print(f"State bits before matching: RTL {len(gold.state)}, gate {len(gate.state)}")
    match_read_tag(gold, gate)
    aliases = collections.defaultdict(list)
    for label, bit in gold.names.items():
        aliases[bit].append(label)
    mapped, independent = set(), 0
    gate_inputs = {}
    for q in gate.state:
        name = f"state_gate_{q}"
        gate.port(name, "input", q)
        gate_inputs[q] = gold.input(name)
    with open("points.tsv", "w") as points:
        for q, (data, rising) in gold.state.items():
            candidates = {gate.names[n] for n in aliases[q] if n in gate.names}
            # P&R may retain the low four nfield() output bits as flop names.
            # These are candidate correspondences; their D functions are proved.
            for n in aliases[q]:
                shift = re.fullmatch(r"(u_core\.u_e[012])\.shiftcfg\[(\d+)\]", n)
                if shift and 4 <= int(shift[2]) < 12:
                    i = int(shift[2]) - 4
                    thresh = "push_thresh" if i < 4 else "pull_thresh"
                    candidates.add(gate.names.get(f"{shift[1]}.{thresh}[{i % 4}]"))
            matches = [v for v in candidates if v in gate.state or v in ("0", "1")]
            if len(matches) != 1:
                # A missing/ambiguous state match is a free RTL bit. Its fanout
                # still participates in every output and matched next-state check.
                name = f"state_gold_{q}"
                gold.port(name, "input", q)
                gate.input(name)
                independent += 1
                continue
            match = matches[0]
            label = min(aliases[q], key=len)
            if match in gate.state:
                gate_data, gate_rising = gate.state[match]
                if rising != gate_rising:
                    sys.exit(f"FAIL: opposite clock edges at {label}")
                gold.drive(q, gate_inputs[match])
                mapped.add(match)
            else:
                gate_data = match
                gold.drive(q, match)
            name = f"next_{q}"
            gold.port(name, "output", data)
            gate.port(name, "output", gate_data)
            print(name, label, "rise" if rising else "fall", sep="\t", file=points)
    print(f"{len(gold.state)-independent} ordinary next-state checks, "
          f"independent state bits: RTL {independent}, gate {len(gate.state)-len(mapped)}")
    gold.write()
    gate.write()


if __name__ == "__main__":
    if sys.argv[1:] == ["--witness"]:
        with open("points.tsv") as stream:
            labels = dict(line.rstrip().split("\t", 1) for line in stream)
        with open("witness.json") as stream:
            signals = json.load(stream)["signal"]
        print("FAIL: points differing in this induction witness (witness.json)")
        for s in signals:
            if s["name"].startswith("cmp_") and s["wave"].startswith("0"):
                point = s["name"][4:]
                print(labels.get(point, point))
    else:
        main()
