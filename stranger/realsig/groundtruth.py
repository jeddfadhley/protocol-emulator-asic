"""Ground truth for a real-signal recording, from sigrok and the device.

The receivers are judged against what the WIRE carried. That is decided
here without any Chronium code and without any decoder of ours:

1. **sigrok-cli** (third-party C library + sigrok's own Python decoders)
   decodes the recording at its own sample rate, from the original .sr
   file (not the replay). The messages are read from its annotations by
   the rules below, one per protocol. The round's ground truth is the run
   on GitHub with sigrok-cli 0.7.2 / libsigrokdecode at the pinned commit;
   the Ubuntu 24.04 package and the Mac build must give the same list.
2. **Protocol self-checks** that need no decoder of ours: CAN's CRC-15
   recomputed from the decoded fields, the NEC inverted bytes, the
   DS18B20's CRC-8 over the ROM code and the scratchpad, PS/2 parity (as
   sigrok reports it).
3. **The device's own record** (devrecord JSON, written at the lab or from
   the pinned source): see `DEVICE_RECORDS`. Where the record states
   something exactly, it must agree; where it is a person's note (keys
   typed, buttons pressed), it must agree in structure.

A recording whose checks do not all pass has no valid ground truth: it is
published as "no valid test", and nothing is repaired.

    python3 stranger/realsig/groundtruth.py REC.sr --device D [--record R.json]
                                            [--cli sigrok-cli] [--out gt.json]
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import devices                                  # noqa: E402
import srfile                                   # noqa: E402

LINE = re.compile(r'^(\d+)-(\d+) ([\w-]+?)(?:-\d+)?: ([\w-]+): "(.*?)"')

# What a device's own record can say (the file the owner or the lab script
# writes; every key optional). Checked by `device_record_checks`.
DEVICE_RECORDS = {
    "can": "frames: [{id, ext, rtr, dlc, data}] the sender or a second CAN controller logged "
           "(Teensy listen-only log, Blue Pill serial); the bus list must contain them in order",
    "ps2": "typed: the text the owner typed, in order (letters and spaces only are checked: "
           "their make codes must appear in this order; auto-repeat count is not checked)",
    "spi": "pattern: 'pico-examples-spi_master' (every page is bytes 0x00..0xFF in order; a page "
           "cut by the recording's start or end is checked for the part inside)",
    "onewire": "rom: the 8 ROM bytes a second reader read from the same DS18B20",
    "nec": "presses: the buttons pressed, in order, e.g. ['vol+', 'ch1', ...], 'hold' marking a "
           "held button; distinct names must give distinct commands, equal names equal commands",
    "uart": "bytes: the bytes sent",
}


def find_cli(cli=None):
    return cli or os.environ.get("SIGROK_CLI") or shutil.which("sigrok-cli")


def run_cli(cli, sr, P, A):
    cmd = [cli, "-i", sr, "-P", P, "-A", A, "--protocol-decoder-samplenum", "-l", "4"]
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    rows = []
    for ln in p.stdout.splitlines():
        m = LINE.match(ln)
        if m:
            rows.append((int(m.group(1)), int(m.group(2)), m.group(3), m.group(4), m.group(5)))
    if p.returncode:
        raise RuntimeError(f"sigrok-cli exit {p.returncode}: {p.stderr[-400:]}")
    return rows, cmd


def _num(text):
    m = re.search(r"0x([0-9a-fA-F]+)", text)
    return int(m.group(1), 16) if m else int(re.search(r"(\d+)", text).group(1))


# ---------------------------------------------------------------- per protocol: sigrok setup + messages

def setup(protocol, chans, params):
    """(-P, -A) for sigrok-cli; chans = the recording's channel names of the
    protocol's lines, in devices.DEVICES order."""
    if protocol == "can":
        return f"can:can_rx={chans[0]}:nominal_bitrate={params['bitrate']}", "can=fields:warnings"
    if protocol == "ps2":
        return f"ps2:clk={chans[0]}:data={chans[1]}", "ps2=fields:bits"
    if protocol == "spi":
        return (f"spi:clk={chans[0]}:mosi={chans[1]}:cs={chans[2]}:cpol={params['cpol']}:cpha={params['cpha']}"
                f":bitorder={params['bitorder']}:wordsize={params['wordsize']}:cs_polarity=active-low",
                "spi=mosi-data:other")
    if protocol == "nec":
        return f"ir_nec:ir={chans[0]}:polarity=active-low", "ir_nec=fields:warnings"
    if protocol == "onewire":
        return f"onewire_link:owr={chans[0]}", "onewire_link"
    if protocol == "uart":
        return f"uart:rx={chans[0]}:baudrate={params['baud']}", "uart=rx-data:rx-warnings"
    raise KeyError(protocol)


def _can(rows):
    msgs, problems, cur = [], [], None
    for ss, es, dec, cls, text in sorted(rows, key=lambda r: (r[0], r[1])):
        if cls == "sof":
            if cur is not None:
                problems.append(f"frame at sample {cur['_ss']} has no end of frame")
            cur = {"_ss": ss, "data": [], "_warn": []}
        elif cur is None:
            if cls == "warning":
                problems.append(f"warning outside a frame at {ss}: {text}")
            continue
        elif cls == "id":
            cur["_id"] = _num(text)
        elif cls == "full-id":
            cur["_full"] = _num(text)
        elif cls == "ide":
            cur["ext"] = "extended" in text
        elif cls == "rtr":
            cur["rtr"] = "remote" in text
        elif cls == "dlc":
            cur["dlc"] = _num(text)
        elif cls == "data":
            cur["data"].append(int(text.rsplit("0x", 1)[1], 16))
        elif cls == "crc-sequence":
            cur["_crc"] = int(text.rsplit("0x", 1)[1], 16)
        elif cls == "ack-slot":
            cur["_ack"] = text
        elif cls == "warning":
            cur["_warn"].append(text)
        elif cls == "eof":
            m = {"id": cur.get("_full") if cur.get("ext") else cur.get("_id"), "ext": bool(cur.get("ext")),
                 "rtr": bool(cur.get("rtr")), "dlc": cur.get("dlc"), "data": cur["data"]}
            crc = can_crc(m)
            if cur["_warn"]:
                problems.append(f"frame at {cur['_ss']}: sigrok warned {cur['_warn']}")
            elif None in (m["id"], m["dlc"]) or cur.get("_crc") is None:
                problems.append(f"frame at {cur['_ss']}: incomplete fields")
            elif crc != cur["_crc"]:
                problems.append(f"frame at {cur['_ss']}: CRC-15 {cur['_crc']:#06x}, fields give {crc:#06x}")
            else:
                m["_ss"] = cur["_ss"]
                msgs.append(m)
            cur = None
    return msgs, problems


def can_crc(m):
    from synth import can_crc15, can_frame_bits
    bits = can_frame_bits(m)[:-15]
    return can_crc15(bits)


def _ps2(rows):
    msgs, problems = [], []
    rows = sorted(rows, key=lambda r: (r[0], r[1]))
    words = [r for r in rows if r[3] == "word"]
    for ss, es, _, _, text in words:
        par = [r for r in rows if r[3] in ("parity-ok", "parity-err") and r[0] >= es - 1][:1]
        stop = [r for r in rows if r[3] == "stop-bit" and r[0] >= es - 1][:1]
        b = int(text.split(":")[1].strip(), 16)
        if not par or par[0][3] != "parity-ok":
            problems.append(f"byte at {ss}: parity error")
        elif stop and "error" in stop[0][4].lower():
            problems.append(f"byte at {ss}: stop bit error")
        else:
            msgs.append({"_ss": ss, "v": b})
    return [m["v"] for m in msgs], problems, [m["_ss"] for m in msgs]


def _spi(rows):
    data = sorted((r for r in rows if r[3] == "mosi-data"), key=lambda r: r[0])
    problems = [f"{r[0]}: {r[4]}" for r in rows if r[3] not in ("mosi-data", "mosi-transfer", "miso-transfer")]
    return [int(r[4], 16) for r in data], problems


def _nec(rows):
    msgs, problems, frame = [], [], {}
    for ss, es, dec, cls, text in sorted(rows, key=lambda r: (r[0], r[1])):
        if cls == "leader-code":
            frame = {"_ss": ss}
        elif cls in ("addr", "addr-inv", "cmd", "cmd-inv"):
            frame[cls] = _num(text)
        elif cls == "repeat-code":
            msgs.append({"repeat": True})
        elif cls == "warning":
            problems.append(f"{ss}: {text}")
        if cls == "cmd-inv":
            f = frame
            if any(k not in f for k in ("addr", "addr-inv", "cmd")):
                problems.append(f"frame at {f.get('_ss')}: incomplete")
            elif f["cmd"] ^ f["cmd-inv"] != 0xFF:
                problems.append(f"frame at {f['_ss']}: command {f['cmd']:#04x} and inverse {f['cmd-inv']:#04x} disagree")
            else:
                addr = f["addr"] if f["addr"] ^ f["addr-inv"] == 0xFF else f["addr"] | f["addr-inv"] << 8
                msgs.append({"address": addr, "command": f["cmd"], "repeat": False})
            frame = {}
    return msgs, problems


def _onewire(rows):
    msgs, problems, bits = [], [], []
    for ss, es, dec, cls, text in sorted(rows, key=lambda r: (r[0], r[1])):
        if cls == "reset":
            bits = []
            msgs.append({"reset": True, "presence": False})
        elif cls == "presence":
            if msgs and "reset" in msgs[-1]:
                msgs[-1]["presence"] = "true" in text.lower() or "detected" in text.lower()
        elif cls == "bit":
            bits.append(int(text.split()[-1]))
            if len(bits) == 8:
                msgs.append({"byte": sum(b << i for i, b in enumerate(bits))})
                bits = []
        elif cls == "warning" and "presence detect" not in text.lower():
            problems.append(f"{ss}: {text}")
    return msgs, problems


def _uart(rows):
    data = sorted((r for r in rows if r[3] == "rx-data"), key=lambda r: r[0])
    return [int(r[4], 16) for r in data], [f"{r[0]}: {r[4]}" for r in rows if r[3] == "rx-warnings"]


def messages(protocol, rows):
    if protocol == "can":
        m, p = _can(rows)
        return [{k: v for k, v in x.items() if not k.startswith("_")} for x in m], p
    if protocol == "ps2":
        m, p, _ = _ps2(rows)
        return m, p
    return {"spi": _spi, "nec": _nec, "onewire": _onewire, "uart": _uart}[protocol](rows)


# ---------------------------------------------------------------- checks beyond the decoder

def crc8_maxim(data):
    from synth import crc8_maxim as c
    return c(data)


def self_checks(protocol, msgs):
    """Protocol checks that need no decoder of ours. (CAN CRC and NEC
    inverses are checked while reading the annotations.)"""
    out = []
    if protocol == "onewire":
        seq = [m.get("byte") for m in msgs]
        for i, m in enumerate(msgs):
            if m.get("byte") == 0x33 and i + 8 < len(msgs) + 1:
                rom = [x for x in seq[i + 1:i + 9] if x is not None]
                if len(rom) == 8:
                    out.append(("ROM CRC-8", crc8_maxim(rom[:7]) == rom[7], f"{bytes(rom).hex()}"))
            if m.get("byte") == 0xBE:
                pad = [x for x in seq[i + 1:i + 10] if x is not None]
                if len(pad) == 9:
                    out.append(("scratchpad CRC-8", crc8_maxim(pad[:8]) == pad[8], bytes(pad).hex()))
    return out


def device_record_checks(protocol, msgs, rec, extra=None):
    """[(name, ok, detail)] for what the device's record states."""
    out = []
    if not rec:
        return out
    if protocol == "can" and "frames" in rec:
        it = iter(msgs)
        ok = all(any(f == m for m in it) for f in rec["frames"])
        out.append(("frames logged by the device are on the bus, in order", ok, f"{len(rec['frames'])} logged"))
    if protocol == "spi" and rec.get("pattern") == "pico-examples-spi_master":
        ok = all(b == (msgs[0] + i) % 256 for i, b in enumerate(msgs)) if msgs else False
        out.append(("bytes follow the source's 0x00..0xFF pages", ok, f"{len(msgs)} bytes"))
    if protocol == "onewire" and "rom" in rec:
        roms = [c[2] for c in self_checks(protocol, msgs) if c[0] == "ROM CRC-8"]
        out.append(("ROM equals the second reader's", bytes(rec["rom"]).hex() in roms, str(roms)))
    if protocol == "nec" and "presses" in rec:
        frames = [m for m in msgs if not m.get("repeat")]
        names = [p for p in rec["presses"] if p != "hold"]
        ok = len(frames) == len(names)
        if ok:
            pairs = {}
            for n, f in zip(names, frames):
                pairs.setdefault(n, set()).add(f["command"])
            ok = all(len(v) == 1 for v in pairs.values()) and \
                len({next(iter(v)) for v in pairs.values()}) == len(pairs)
        out.append(("one frame per press; same button same command, different buttons different", ok,
                    f"{len(frames)} frames, {len(names)} presses"))
    if protocol == "ps2" and "typed" in rec:
        from ps2codes import MAKE
        want = [MAKE[c] for c in rec["typed"].lower() if c in MAKE]
        makes = [b for i, b in enumerate(msgs) if b in MAKE.values() and (i == 0 or msgs[i - 1] != 0xF0)]
        dedup = [b for i, b in enumerate(makes) if i == 0 or b != makes[i - 1]]
        it = iter(dedup)
        ok = all(any(w == d for d in it) for w in want)
        out.append(("typed letters appear as make codes, in order", ok, f"{len(want)} letters"))
    if protocol == "uart" and "bytes" in rec:
        out.append(("bytes equal the sender's", msgs == rec["bytes"], ""))
    return out


def can_cross(cli, sr, chans, params):
    """CAN: the bus line must carry exactly the frames of the sender's TX line
    and of Chronium's TX line, merged by time (lines: bus, sender_tx,
    chronium_tx). A CAN controller's own TX pin is the device's record of
    what it sent."""
    lists = []
    for ch in chans:
        P, A = setup("can", [ch], params)
        rows, _ = run_cli(cli, sr, P, A)
        m, p = _can(rows)
        lists.append(m)
    bus, merged = lists[0], sorted(lists[1] + lists[2], key=lambda m: m["_ss"])
    strip = lambda L: [{k: v for k, v in m.items() if not k.startswith("_")} for m in L]  # noqa: E731
    return [("bus = sender TX + Chronium TX, in time order", strip(bus) == strip(merged),
             f"bus {len(bus)}, sender {len(lists[1])}, chronium {len(lists[2])}")]


def ground_truth(sr, device, record=None, cli=None):
    d = devices.DEVICES[device]
    cli = find_cli(cli)
    if not cli:
        raise SystemExit("no sigrok-cli (set SIGROK_CLI)")
    meta_path = os.path.splitext(sr)[0] + ".json"
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
    chans = meta.get("channels") or [f"D{k + 2}" for k in range(len(d["lines"]))]
    p = d["protocol"]
    P, A = setup(p, chans, d["params"])
    rows, cmd = run_cli(cli, sr, P, A)
    msgs, problems = messages(p, rows)
    checks = [(n, ok, det) for n, ok, det in self_checks(p, msgs)]
    if p == "can" and len(chans) >= 3:
        checks += can_cross(cli, sr, chans[:3], d["params"])
    checks += device_record_checks(p, msgs, record)
    if meta.get("truncated"):
        problems.append("the recording is flagged truncated")
    valid = not problems and all(ok for _, ok, _ in checks) and bool(msgs)
    ver = subprocess.run([cli, "--version"], capture_output=True, text=True).stdout.splitlines()[:1]
    return {"device": device, "recording": os.path.basename(sr), "sr_sha256": srfile.sha256(sr),
            "sigrok_cli": ver, "command": cmd[1:], "messages": msgs, "count": len(msgs),
            "problems": problems, "checks": [list(c) for c in checks],
            "valid": valid, "verdict": "valid ground truth" if valid else "no valid test"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sr")
    ap.add_argument("--device", required=True, choices=sorted(devices.DEVICES))
    ap.add_argument("--record")
    ap.add_argument("--cli")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    rec = json.load(open(a.record)) if a.record else None
    gt = ground_truth(a.sr, a.device, rec, a.cli)
    text = json.dumps(gt, indent=1)
    if a.out:
        open(a.out, "w").write(text + "\n")
    print(f"{gt['device']}: {gt['count']} messages, {gt['verdict']}"
          + (f"; problems: {gt['problems'][:3]}" if gt["problems"] else "")
          + "".join(f"\n  check {'OK  ' if ok else 'FAIL'} {n} ({det})" for n, ok, det in gt["checks"]))
    return 0 if gt["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
