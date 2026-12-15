#!/usr/bin/env python3
"""Count the distinct protocols Chronium has demonstrated on its RTL, from the verdict files in the repository.

    python3 tools/protocol_count.py           # print the totals and write docs/protocol-coverage.md
    python3 tools/protocol_count.py --check   # exit 1 if docs/protocol-coverage.md is out of date (no write)

A protocol counts only if a program for it PASSED its judge on the RTL (Verilator, host over SPI, model in lockstep).
Model-only, sigrok-only and board results do not count here. The sources, all read from files:

  shipped   docs/gl-programs.md "Per program" table: every job ran on the RTL in lockstep first, then on the gates
            (run 48440733149). A program counts when its row shows 0 gate mismatches and 0 RTL lockstep failures.
  test1, test2, sweep, round3, round4
            stranger/RTL-SPI-ALL-RESULTS.md (run 48439202059), stranger/results-sweep/rtl-v5-final.tsv,
            stranger/rule8-verdicts.txt (rtl rows).
  round5    stranger/results-round5/judge2-4/*.rtl.json (runs 49386267443 and rerun 49498730089).
  receive   stranger/RECEIVE-RESULTS.md per-decoder table, RTL column (run 48807536113).
  xvendor-a, xvendor-b
            stranger/results-xvendor-*/model-verdicts.txt, `[verdict]` corner. The RTL ran in lockstep with the model
            (runs 49412510915, 49504565904); stranger/XVENDOR-RESULTS.md states the RTL count per phase, and this
            script fails unless the model passes equal it, and the RTL failures it names are the model failures.
  invented  stranger/results-invented/rtl-verdicts.txt (run 49539663737) and TABLE.md (direction, grade).

The only hand-typed lists are the alias maps below (name -> canonical protocol, role, category), each with its rule.
Every name met in a source must be in a map, so a new program or decoder fails the script until someone classifies it.
Measurement decoders are not typed here: they are read from stranger/SWEEP.md, which pre-registered them.
The 10,000-variant sweep (sw/tests/sweep-protocols/record) is variants of one parametrised program, not protocols:
reported on its own line, never added.
"""
import argparse
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "protocol-coverage.md"
RUN = "https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/"

# --- Alias maps -------------------------------------------------------------------------------------------------
# Rules for what is one protocol:
# * Speeds, modes and extensions that keep the base wire format merge into the base: USB low and full speed -> USB;
#   Quad-SPI -> SPI; SMBus (I2C plus PEC and timeouts) -> I2C; CAN with or without the line decoder -> CAN.
# * A protocol with its own standard and its own sigrok decoder counts on its own even when it is framed like UART
#   (LIN, DMX512, MIDI, S.BUS) or runs on SPI-like wires (Microwire, a device's documented serial interface).
# * cJTAG (IEEE 1149.7, two wires) is separate from JTAG (IEEE 1149.1, four wires); USB Power Delivery is separate
#   from USB signalling.
# * ir_irmp is a multi-protocol IR decoder: the hand-in chooses the protocol. Both hand-ins sent NEC (checked below
#   against their NOTES.md), so ir_irmp counts as NEC, not as a protocol of its own.
# Category "format": a line code, modulation or generic signal pattern rather than a protocol (graycode, miller,
# ook, parallel, seven_segment, stepper_motor, and the shipped quadrature decoder). Listed, never counted.

# sigrok decoder name -> canonical protocol (category protocol unless in FORMATS).
DECODERS = {
    "ac97": "AC'97", "am230x": "AM2302 / DHT22", "aud": "Renesas AUD", "avr_pdi": "Atmel PDI",
    "caliper": "Digital caliper serial", "can": "CAN", "cec": "HDMI CEC", "cjtag": "cJTAG (IEEE 1149.7)",
    "dali": "DALI", "dcf77": "DCF77", "dsi": "DSI (lighting)", "em4100": "EM4100", "em4305": "EM4305",
    "flexray": "FlexRay", "i2c": "I2C", "i2s": "I2S", "ieee488": "IEEE-488 (GPIB)", "ir_irmp": "NEC IR",
    "ir_nec": "NEC IR", "ir_rc5": "RC-5 IR", "ir_rc6": "RC-6 IR", "ir_sirc": "Sony SIRC IR", "jtag": "JTAG",
    "lfast": "LFAST", "lpc": "Intel LPC", "maple_bus": "Maple Bus", "mcs48": "MCS-48 external bus",
    "mdio": "MDIO", "microwire": "Microwire", "morse": "Morse code", "onewire_link": "1-Wire",
    "pjdl": "PJON PJDL", "ps2": "PS/2", "qi": "Qi (wireless power)", "rc_encode": "PT2262 remote encoding",
    "rgb_led_ws281x": "WS2812", "sae_j1850_vpw": "SAE J1850 VPW", "sda2506": "SDA2506 EEPROM serial",
    "sdcard_sd": "SD card (SD mode)", "sdq": "TI SDQ", "sle44xx": "SLE44xx smart card", "spdif": "S/PDIF",
    "spi": "SPI", "st7735": "ST7735 display", "swd": "SWD", "swim": "ST SWIM", "t55xx": "T55xx RFID",
    "tdm_audio": "TDM audio", "tlc5620": "TLC5620 DAC serial", "uart": "UART", "usb_power_delivery":
    "USB Power Delivery", "usb_signalling": "USB", "wiegand": "Wiegand", "xy2-100": "XY2-100", "z80": "Z80 bus",
    # signal formats (not protocols)
    "graycode": "Gray code", "miller": "Miller code", "ook": "On-off keying", "parallel": "Generic parallel bus",
    "seven_segment": "Seven-segment display", "stepper_motor": "Stepper motor phases",
}
FORMATS = {"Gray code", "Miller code", "On-off keying", "Generic parallel bus", "Seven-segment display",
           "Stepper motor phases", "Quadrature encoder"}

# Shipped program -> (canonical protocol, roles). Role rule: TX when the chip sends the payload the judge checks
# (transmitter, controller), RX when it receives it (receiver, sniffer, device or responder); both where the
# program's own description says both directions. None = not a protocol (instruments, video, music, logic analyser).
PROGRAMS = {
    "uart_tx": ("UART", "TX"), "uart_rx": ("UART", "RX"), "autobaud": ("UART", "RX"),
    "spi_master": ("SPI", "TX"), "spi_fast": ("SPI", "TX"), "qspi_read": ("SPI", "TX"), "spi_device": ("SPI", "RX"),
    "i2c_master": ("I2C", "TX"), "i2c_stream": ("I2C", "TX"), "smbus_pec": ("I2C", "TX"),
    "ws2812": ("WS2812", "TX"), "ws2812_bridge": ("WS2812", "TX"), "sd_cmd": ("SD card (SD mode)", "TX"),
    "usb_ls_tx": ("USB", "TX"), "usb_ls_rx": ("USB", "RX"), "usb_fs_rx": ("USB", "RX"),
    "usb_ls_dev": ("USB", "TX,RX"), "usb_ls_hid": ("USB", "TX,RX"),
    "eth_tx": ("Ethernet 10BASE-T", "TX"), "eth_tx_fcs": ("Ethernet 10BASE-T", "TX"),
    "eth_trigger": ("Ethernet 10BASE-T", "TX"), "eth_rx": ("Ethernet 10BASE-T", "RX"),
    "eth_rx_fcs": ("Ethernet 10BASE-T", "RX"), "eth_rx_line": ("Ethernet 10BASE-T", "RX"),
    "onewire": ("1-Wire", "TX"), "nec_ir": ("NEC IR", "TX"), "ps2_host": ("PS/2", "TX,RX"), "swd": ("SWD", "TX"),
    "can_tx": ("CAN", "TX"), "can_rx": ("CAN", "RX"), "can_rx_line": ("CAN", "RX"),
    "quadrature": ("Quadrature encoder", "RX"), "dht22": ("AM2302 / DHT22", "RX"),
    "dmx_rx": ("DMX512", "RX"), "dmx_bridge_rx": ("DMX512", "RX"), "lin": ("LIN", "RX"), "sent_rx": ("SENT", "RX"),
    "dali": ("DALI", "TX"), "wiegand": ("Wiegand", "RX"), "jtag": ("JTAG", "TX"), "mdio": ("MDIO", "TX"),
    "i2s": ("I2S", "TX"), "pdm_mic": ("PDM audio", "RX"), "sbus_rx": ("S.BUS", "RX"), "dshot": ("DShot", "TX"),
    "irda_tx": ("IrDA SIR", "TX"), "irda_rx": ("IrDA SIR", "RX"), "hdlc_tx": ("HDLC", "TX"),
    "hdlc_rx": ("HDLC", "RX"), "synth": ("MIDI", "RX"),
    # not protocols
    "reflex": None, "edge_stamp": None, "record": None, "replay": None, "replay_ir": None, "vga_sync": None,
    "vga_pixels": None, "vga_plasma": None, "vga_scene": None, "vga_car": None, "conductor": None, "tone": None,
    "edges": None, "drums": None, "dac": None, "prbs_tx": None, "bert_rx": None, "pulse_bits": None,
}

# --- Readers ----------------------------------------------------------------------------------------------------


def rel(p):
    return str(Path(p).relative_to(ROOT))


def read(path):
    return (ROOT / path).read_text()


def base(attempt):
    """Attempt directory -> sigrok decoder name: drop the round suffix and rerun tags."""
    return re.sub(r"-(r4|r5)$", "", attempt)


def measurement_decoders():
    m = re.search(r"\*\*Measurement decoders \((\d+)\)[^*]*:\*\*\s*(.*?)\.", read("stranger/SWEEP.md"), re.S)
    names = [n.strip() for n in m.group(2).replace("\n", " ").split(",")]
    assert len(names) == int(m.group(1)), names
    return set(names)


def shipped():
    """(program, run, file) for every row of docs/gl-programs.md 'Per program' with 0 mismatches, 0 RTL failures."""
    text = read("docs/gl-programs.md")
    run = re.search(r"run \[(\d+)\]\(" + re.escape(RUN), text.split("## Result")[0].split("Run: ")[1]).group(1)
    table = text.split("## Per program")[1]
    out, failed = [], []
    for row in re.findall(r"^\| ([a-z0-9_]+) \| (\d+) \| [\d,]+ \| [\d,]+ \| (\d+) \| (\d+) \|", table, re.M):
        prog, jobs, mism, rtlfail = row
        (out if int(jobs) and mism == "0" and rtlfail == "0" else failed).append(prog)
    return [(p, run, "docs/gl-programs.md#per-program") for p in out], failed


def tx_rounds():
    """(round, decoder, file) for every RTL PASS of a blind transmit-side hand-in."""
    res = []
    f = "stranger/RTL-SPI-ALL-RESULTS.md"
    for rnd, att, v in re.findall(r"^\| (\w+) \| `([^`]+)` \|.*\| \*\*(PASS|FAIL)\*\* \|$", read(f), re.M):
        if v == "PASS":
            res.append((rnd, base(att), f))
    f = "stranger/results-sweep/rtl-v5-final.tsv"
    for line in read(f).splitlines()[1:]:
        c = line.split("\t")
        if c[6] == "PASS" and c[5] == "yes":
            res.append(("sweep", c[1], f))
    f = "stranger/rule8-verdicts.txt"
    for line in read(f).splitlines():
        c = line.split()
        if c and not line.startswith("#") and c[2] == "rtl" and c[3] == "PASS":
            res.append(({"v5run": "test1"}.get(c[0], c[0]), c[1], f))  # v5run: the test 1 hand-ins rerun
    for p in sorted(glob.glob(str(ROOT / "stranger/results-round5/judge2-4/*.rtl.json"))):
        d = json.loads(Path(p).read_text())
        if d["verdict"] == "PASS" and d["lockstep"]["match"]:
            res.append(("round5", base(d["protocol"]), rel(p)))
    return res


def rx_rounds():
    """(round, decoder, file) for every RTL PASS of a blind receive-side hand-in."""
    res = []
    f = "stranger/RECEIVE-RESULTS.md"
    table = read(f).split("### Per decoder")[1]
    for name, rtl in re.findall(r"^\| ([a-z0-9_\-]+) \| [^|]+ \| [^|]+ \| [^|]+ \| ([^|]+) \|", table, re.M):
        if rtl.strip().startswith("PASS"):
            res.append(("receive", name, f))
    page = read("stranger/XVENDOR-RESULTS.md")
    want = re.search(r"\| RTL in lockstep \(Verilator\) \| (\d+) of (\d+) \| (\d+) of (\d+) \|", page).groups()
    for phase, (npass, ntot) in (("a", want[0:2]), ("b", want[2:4])):
        f = f"stranger/results-xvendor-{phase}/model-verdicts.txt"
        verdicts = dict(re.findall(r"^(\S+) \[verdict\]: (PASS|FAIL)", read(f), re.M))
        passed = sorted(k for k, v in verdicts.items() if v == "PASS")
        failed = sorted(k for k, v in verdicts.items() if v != "PASS")
        assert (len(passed), len(verdicts)) == (int(npass), int(ntot)), (phase, len(passed), len(verdicts), want)
        for name in failed:  # the page must name each RTL failure, and say the model and RTL agree on it
            assert re.search(rf"On the RTL, `{name}` fails", page), name
        res += [(f"xvendor-{phase}", n, f) for n in passed]
    return res


def invented():
    """{protocol id: {"dir": rx|tx, "family": str, "pass": [vendor], "strict": [vendor]}} from the RTL verdicts."""
    table = read("stranger/results-invented/TABLE.md")
    meta = {}
    for pid, fam, d, claude, gpt in re.findall(r"^\| (f\d\d[ab]) \| ([^|]+) \| (rx|tx) \| ([^|]+) \| ([^|]+) \|",
                                                 table, re.M):
        meta[pid] = {"family": fam.strip(), "dir": d.upper(), "grade": {"claude": claude.strip(), "gpt": gpt.strip()},
                     "pass": [], "strict": []}
    for pid, vendor, v, lock in re.findall(r"^(f\d\d[ab])-(\w+): (PASS|FAIL), lockstep (\w+)",
                                           read("stranger/results-invented/rtl-verdicts.txt"), re.M):
        if v == "PASS" and lock == "match":
            meta[pid]["pass"].append(vendor)
            if meta[pid]["grade"][vendor] == "PASS":
                meta[pid]["strict"].append(vendor)
    return meta


def variants():
    rep = read("sw/tests/sweep-protocols/record/REPORT.md")
    n, ok = re.search(r"Variants: (\d+)\. PASS (\d+)", rep).groups()
    rtl = [l for l in read("sw/tests/sweep-protocols/record/rtl-sample-verdicts.txt").splitlines() if l.strip()]
    return int(n), int(ok), sum(" PASS lockstep=True" in l for l in rtl), len(rtl)


# --- Build ------------------------------------------------------------------------------------------------------


def build():
    meas = measurement_decoders()
    rows = {}  # canonical -> {"cat", "roles": set, "where": set, "files": set}

    def add(canon, cat, roles, where, f):
        r = rows.setdefault(canon, {"cat": cat, "roles": set(), "where": set(), "files": set()})
        assert r["cat"] == cat, (canon, r["cat"], cat)
        r["roles"] |= set(roles.split(","))
        r["where"].add(where)
        r["files"].add(f)

    def decoder(name):
        if name in meas:
            return name, "measurement"
        assert name in DECODERS, f"unclassified decoder {name!r}: add it to DECODERS"
        c = DECODERS[name]
        return c, "format" if c in FORMATS else "protocol"

    progs, prog_failed = shipped()
    for prog, run, f in progs:
        assert prog in PROGRAMS, f"unclassified program {prog!r}: add it to PROGRAMS"
        if PROGRAMS[prog] is None:
            continue
        canon, roles = PROGRAMS[prog]
        add(canon, "format" if canon in FORMATS else "protocol", roles, f"shipped `{prog}`", f)
    on_disk = sorted(Path(p).stem for p in glob.glob(str(ROOT / "sw/programs/*.pasm")))
    not_in_table = [p for p in on_disk if p not in {x[0] for x in progs} and not p.endswith("_min")]

    # ir_irmp: confirm the hand-ins sent NEC.
    for notes in sorted(glob.glob(str(ROOT / "stranger/ir_irmp*/NOTES.md"))):
        assert re.search(r"\*\*NEC\*\*|Protocol: NEC|^# NEC IR transmitter", Path(notes).read_text(), re.M), notes

    for rnd, name, f in tx_rounds():
        canon, cat = decoder(name)
        add(canon, cat, "TX", rnd, f)
    for rnd, name, f in rx_rounds():
        canon, cat = decoder(name)
        add(canon, cat, "RX", rnd, f)
    return rows, invented(), variants(), prog_failed, not_in_table


ROUND_ORDER = ["shipped", "test1", "test2", "sweep", "round3", "round4", "round5", "receive", "xvendor-a", "xvendor-b"]


def where_key(w):
    k = "shipped" if w.startswith("shipped") else w
    return (ROUND_ORDER.index(k), w)


def totals(rows):
    t = {}
    for cat in ("protocol", "measurement", "format"):
        sel = [r for r in rows.values() if r["cat"] == cat]
        t[cat] = (len(sel), sum("TX" in r["roles"] for r in sel), sum("RX" in r["roles"] for r in sel),
                  sum({"TX", "RX"} <= r["roles"] for r in sel))
    t["shipped-only"] = sum(all(w.startswith("shipped") for w in r["where"]) for r in rows.values()
                            if r["cat"] == "protocol")
    t["blind-only"] = sum(not any(w.startswith("shipped") for w in r["where"]) for r in rows.values()
                          if r["cat"] == "protocol")
    return t


def literal_xvendor(rows):
    """XVENDOR-RESULTS.md gives a literal reading under which some phase B passes do not count. Returns
    (names, RX roles lost, protocols lost) if those passes are dropped."""
    page = read("stranger/XVENDOR-RESULTS.md")
    names = re.search(r"hand-ins \(([a-z0-9_, \-]+)\) map an", page).group(1).split(", ")
    names += re.findall(r"The (\w+) examiner read its own", page)
    canon = {DECODERS[n] for n in names}
    rx_lost = proto_lost = 0
    for k in canon:
        r = rows[k]
        other = {w for w in r["where"] if w != "xvendor-b"}
        rx_other = any(w in ("receive", "xvendor-a") or (w.startswith("shipped") and "RX" in PROGRAMS[w.split("`")[1]][1])
                       for w in other)
        rx_lost += "RX" in r["roles"] and not rx_other
        proto_lost += not other
    return sorted(names), rx_lost, proto_lost


def render(rows, inv, var, prog_failed, not_in_table):
    t = totals(rows)
    lit = literal_xvendor(rows)
    n, tx, rx, both = t["protocol"]
    inv_n = sum(bool(v["pass"]) for v in inv.values())
    inv_strict = sum(bool(v["strict"]) for v in inv.values())
    L = []
    L.append("# Protocol coverage on the RTL")
    L.append("")
    L.append("Generated by [`tools/protocol_count.py`](../tools/protocol_count.py) from the verdict files linked "
             "below; do not edit by hand. A protocol counts only if a program for it passed its judge on the RTL "
             "(Verilator, host over SPI, model in lockstep). Model-only, sigrok-only and board results are not "
             "counted here.")
    L.append("")
    L.append("## Totals")
    L.append("")
    L.append("| what | distinct | transmit (TX) | receive (RX) | both roles |")
    L.append("|---|---:|---:|---:|---:|")
    L.append(f"| real-world protocols | **{n}** | {tx} | {rx} | {both} |")
    L.append(f"| invented protocols (own column, not real-world) | **{inv_n}** "
             f"({inv_strict} without host help) | "
             f"{sum(v['dir'] == 'TX' and bool(v['pass']) for v in inv.values())} | "
             f"{sum(v['dir'] == 'RX' and bool(v['pass']) for v in inv.values())} | 0 |")
    m = t["measurement"]
    f = t["format"]
    L.append(f"| sigrok measurement decoders (not protocols) | {m[0]} | {m[1]} | {m[2]} | {m[3]} |")
    L.append(f"| signal formats: line codes, modulation, generic patterns (not protocols) | {f[0]} | {f[1]} | "
             f"{f[2]} | {f[3]} |")
    L.append("")
    L.append(f"Of the {n} real-world protocols, {t['shipped-only']} come only from the shipped programs, "
             f"{t['blind-only']} only from blind hand-ins, and the rest from both.")
    L.append("")
    L.append(f"Not counted at all: the coverage sweep's {var[0]:,} variants (sw/tests/sweep-protocols/record: "
             f"{var[1]:,} pass on the model, {var[2]} of a {var[3]}-variant sample pass on the RTL) are settings of one "
             "parametrised program, not protocols.")
    L.append("")
    L.append("## Rules")
    L.append("")
    L.append("- One protocol, however many programs or rounds: names are normalised by the alias maps in the "
             "script (for example `uart`, `uart_tx`, `uart_rx`, `autobaud` are all UART).")
    L.append("- Speeds, modes and extensions on the same wire format merge into the base: USB low and full speed, "
             "Quad-SPI into SPI, SMBus into I2C. A protocol with its own standard and its own sigrok decoder counts "
             "on its own even if framed like UART (LIN, DMX512, MIDI, S.BUS). `ir_irmp` hand-ins sent NEC, so they "
             "count as NEC.")
    L.append("- Roles: TX when the chip sends the payload the judge checks (transmitter or controller); RX when "
             "it receives it (receiver, sniffer, device or responder). Blind rounds test1 to round5 are "
             "transmit-side; the receive and cross-vendor rounds are receive-side.")
    L.append("- Measurement decoders are the 7 that stranger/SWEEP.md pre-registered as never counting. Signal "
             "formats are listed but not counted.")
    L.append("- A host-help grade still passed its judge; the invented column also gives the count without it.")
    L.append(f"- Cross-vendor phase B uses the reviewer's rulings made before the seed, as its headline does. Under "
             f"the literal reading in stranger/XVENDOR-RESULTS.md ({', '.join(f'`{x}`' for x in lit[0])} not "
             f"passing), the receive count falls by {lit[1]} and the protocol count by {lit[2]}.")
    L.append("")
    L.append("## Real-world protocols")
    L.append("")
    L.append("| # | protocol | TX | RX | where it passed on the RTL | RTL evidence |")
    L.append("|---:|---|:-:|:-:|---|---|")
    for cat, title in (("protocol", None), ("measurement", "Measurement decoders (not protocols)"),
                       ("format", "Signal formats (not protocols)")):
        if title:
            L.append("")
            L.append(f"## {title}")
            L.append("")
            L.append("| # | name | TX | RX | where it passed on the RTL | RTL evidence |")
            L.append("|---:|---|:-:|:-:|---|---|")
        sel = sorted((k for k, r in rows.items() if r["cat"] == cat), key=str.lower)
        for i, k in enumerate(sel, 1):
            r = rows[k]
            where = ", ".join(sorted(r["where"], key=where_key))
            ev = ", ".join(f"[{Path(x.split('#')[0]).name}](../{x})" for x in
                           sorted({x if not x.startswith("stranger/results-round5/judge2-4/") else
                                   "stranger/results-round5/judge2-4/" for x in r["files"]}))
            L.append(f"| {i} | {k} | {'yes' if 'TX' in r['roles'] else ''} | {'yes' if 'RX' in r['roles'] else ''}"
                     f" | {where} | {ev} |")
    L.append("")
    L.append("## Invented protocols")
    L.append("")
    L.append("Protocols invented for the round, with no prior spec; listed apart from the real-world count. "
             "Evidence: [rtl-verdicts.txt](../stranger/results-invented/rtl-verdicts.txt).")
    L.append("")
    L.append("| protocol | family | role | passed on the RTL | without host help |")
    L.append("|---|---|:-:|---|---|")
    for pid in sorted(inv):
        v = inv[pid]
        L.append(f"| {pid} | {v['family']} | {v['dir']} | {', '.join(sorted(v['pass'])) or '-'} | "
                 f"{', '.join(sorted(v['strict'])) or '-'} |")
    L.append("")
    L.append("## Sources")
    L.append("")
    for f, what in (("docs/gl-programs.md", "shipped programs, RTL lockstep then gates"),
                    ("stranger/RTL-SPI-ALL-RESULTS.md", "test1, test2, sweep, round3, round4 on the RTL"),
                    ("stranger/results-sweep/rtl-v5-final.tsv", "sweep replay on the RTL"),
                    ("stranger/rule8-verdicts.txt", "tests 1 and 2, rule 8 RTL reruns"),
                    ("stranger/ROUND5-RESULTS.md", "round 5; per-hand-in files in results-round5/judge2-4/"),
                    ("stranger/RECEIVE-RESULTS.md", "receive round"),
                    ("stranger/XVENDOR-RESULTS.md", "cross-vendor phases A and B"),
                    ("stranger/INVENTED-RESULTS.md", "invented round")):
        runs = sorted(set(re.findall(re.escape(RUN) + r"(\d+)", read(f))))
        named = (" Runs named there: " + ", ".join(f"[{r}]({RUN}{r})" for r in runs) + ".") if runs else ""
        L.append(f"- [{f}](../{f}): {what}.{named}")
    if prog_failed or not_in_table:
        L.append("")
        L.append("Shipped programs with no clean row in the gl-programs table (not used as evidence here): "
                 + ", ".join(f"`{p}`" for p in sorted(set(prog_failed) | set(not_in_table))) + ".")
    L.append("")
    return "\n".join(L), t, inv_n, inv_strict


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="fail if docs/protocol-coverage.md is out of date")
    args = ap.parse_args()
    rows, inv, var, prog_failed, not_in_table = build()
    text, t, inv_n, inv_strict = render(rows, inv, var, prog_failed, not_in_table)
    n, tx, rx, both = t["protocol"]
    print(f"real-world protocols on the RTL: {n} (TX {tx}, RX {rx}, both {both}; shipped only {t['shipped-only']}, "
          f"blind only {t['blind-only']})")
    print(f"invented protocols on the RTL: {inv_n} ({inv_strict} without host help)")
    print(f"measurement decoders: {t['measurement'][0]}; signal formats: {t['format'][0]}")
    print(f"variants (not protocols): {var[0]} drawn, {var[1]} pass on the model, {var[2]}/{var[3]} RTL sample")
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{rel(OUT)} is out of date: run python3 tools/protocol_count.py")
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {rel(OUT)}")
    return 0


def stale():
    """For tools/check_numbers.py: a problem string if docs/protocol-coverage.md is out of date, else None."""
    text = render(*build())[0]
    if not OUT.exists() or OUT.read_text() != text:
        return "docs/protocol-coverage.md is out of date: run python3 tools/protocol_count.py"
    return None


if __name__ == "__main__":
    sys.exit(main())
