"""ir_irmp as one more judge of the IR traces (NEC, RC-6, SIRC; RC-5 when exported).

sigrok's ir_irmp decoder is a thin wrapper (ctypes) around the IRMP C
library, which libsigrokdecode builds as libirmp next to itself (its
configure enables it by default, configure.ac:149-153). It needs that
native library, so only the source-built judge of sigrok.yaml can run it:
the stand-in (sigrok.py) can run it only where libirmp has been built by
hand, and Ubuntu's package does not ship it.

IRMP is a different decoder from ir_nec, ir_rc6 and ir_sirc: it detects
the protocol by itself from the leader timings (NEC, RC-5, RC-6, SIRCS and
40-odd others are compiled in) and reports protocol, address and command.
This module runs it on the traces that `sigrok_cli export-independent` and
`stranger/judge.py --export` already write, and compares its frames with
what the program sent (or, for NEC, what the bench remote sent and the
chip decoded). The expectations are computed here from the scenarios, not
copied from any decoder's output.

    cd sw
    python3 -m pemu.irmp_judge ../out --cli sigrok-cli     # the real sigrok-cli
    python3 -m pemu.irmp_judge ../out                      # the stand-in (needs libirmp)

Sample rate: the IRMP library samples at F_INTERRUPTS = 20 kHz
(irmp/irmpconfig.h:50). The decoder requires the capture rate to be an
integer multiple of it and then feeds the library every rate/20000-th
sample (ir_irmp/pd.py, decode(): `skip` by rate_factor). Our IR traces are
50 MHz samples (one per chip clock): 50e6 / 20e3 = 2500 exactly, so the
traces are judged unchanged, with no resampling. The time-scaled NEC
trace of the fast check (56,889 Hz, a fake rate) is not a multiple, so
IRMP judges the real-speed NEC trace (CLKDIV 3514, 50 MHz) instead.

Expected IRMP fields (irmp/irmpprotocols.h and irmp.c at the pinned
commit), LSB-first frames:
  NEC    address 16 bits = address byte | inverted address byte << 8
         (NEC_ADDRESS_LEN 16); command = the command byte once IRMP has
         checked its inverse (irmp_get_data); a repeat code is reported as
         the last frame with the 'repeat' flag.
  RC-6   mode 0: address 8 bits, command 8 bits (RC6_ADDRESS_OFFSET 5,
         RC6_COMMAND_OFFSET 13); the toggle bit is not part of either.
  SIRCS  command = the first 15 bits (SIRCS_COMMAND_LEN 15), address = bits
         15-19 (SIRCS_ADDRESS_OFFSET 15, LEN 5) with the number of bits
         beyond 12 in the address's upper byte (irmp.c, "store number of
         additional bits in upper byte of address").
  RC-5   address 5 bits (toggle cleared), command 6 bits, bit 6 set when
         the second start bit is 0 (RC-5X); standard frames have it 1.

A limit of IRMP, not of the chip: at the pinned commit IRMP misreads RC-6
mode-0 frames whose address MSB is 1. After toggle 0 it drops the frame;
after toggle 1 it reports wrong address and command bits. The chip's
half bits are exact (22,224 clocks = 444.5 us). The same frames written
here as an ideal waveform (ideal_rc6) decode identically wrong. So for
RC-6 the verdict also passes when the chip's trace decodes exactly as the
ideal waveform does, and the table says how many frames IRMP misread.
"""

import argparse
import importlib.util
import json
import os
import random
import re
import sys

from . import sigrok, sigrok_cli

HERE = os.path.dirname(os.path.abspath(__file__))
STRANGER = os.path.join(HERE, "..", "..", "stranger")
IRMP_RATE = 20_000          # irmp/irmpconfig.h:50, F_INTERRUPTS

TEXT = re.compile(r"Protocol: (\S+) \((\d+)\), Address 0x([0-9a-f]+), "
                  r"Command: 0x([0-9a-f]+), Flags: (.*)$")


def _beacon(proto):
    spec = importlib.util.spec_from_file_location("stranger_judge", os.path.join(STRANGER, "judge.py"))
    j = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(j)
    return j.beacon_for(proto)


def _attempt(proto):
    spec = importlib.util.spec_from_file_location(f"irmp_att_{proto}",
                                                  os.path.join(STRANGER, proto, "attempt.py"))
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    return att


def _rng(proto):
    """The generator stranger/judge.py gives the attempt (same seed)."""
    return random.Random(f"{proto}:{_beacon(proto)}")


# ----- what each program sent, as IRMP reports it: (protocol, address, command, flags) -----

def expect_nec():
    """The bench remote of scenarios_ext._nec: frame 04/08, repeat, noise,
    a frame cut short after 11 bits (no decoder may report it), frame
    EF/5A, two repeats. These are also the words the chip decoded."""
    def nec(a, c, flags="-"):
        return ("NEC", a | (~a & 0xFF) << 8, c, flags)
    return [nec(0x04, 0x08), nec(0x04, 0x08, "repeat"),
            nec(0xEF, 0x5A), nec(0xEF, 0x5A, "repeat"), nec(0xEF, 0x5A, "repeat")]


def _rc6_sent():
    """stranger/ir_rc6/attempt.py: per frame rng gives toggle, address, command."""
    att, rng = _attempt("ir_rc6"), _rng("ir_rc6")
    return [(rng.randrange(2), rng.randrange(256), rng.randrange(256)) for _ in range(att.FRAMES)]


def expect_rc6():
    return [("RC6", addr, cmd, "-") for _toggle, addr, cmd in _rc6_sent()]


def ideal_rc6(rate=2_000_000):
    """The same RC-6 mode-0 frames as an ideal envelope written here in
    Python (mark = 1, exact 444.4 us half bits, 20T gaps), not by the chip:
    leader 6T mark + 2T space, start bit 1, mode 000, double-width toggle
    bit, address and command MSB first; a 1 is mark then space."""
    t_unit = rate / 2250                    # 444.44 us
    segs = [(0, 20)]
    for toggle, addr, cmd in _rc6_sent():
        segs += [(1, 6), (0, 2), (1, 1), (0, 1)]
        bits = [(0, 1)] * 3 + [(toggle, 2)] + [(addr >> k & 1, 1) for k in range(7, -1, -1)] \
            + [(cmd >> k & 1, 1) for k in range(7, -1, -1)]
        for v, w in bits:
            segs += [(1, w), (0, w)] if v else [(0, w), (1, w)]
        segs += [(0, 20)]
    samples, t = [], 0.0
    for level, w in segs:
        n = int(round(t + w * t_unit)) - int(round(t))
        samples += [level] * n
        t += w * t_unit
    return samples, rate, "active-high"


def expect_sirc():
    """stranger/ir_sirc/attempt.py: frame(rng) gives the FIFO words (bit
    count - 1, then the bits LSB first, command 0-6, address, extended)."""
    att, rng = _attempt("ir_sirc"), _rng("ir_sirc")
    out = []
    for _ in range(att.N_MESSAGES):
        words, _fields = att.frame(rng)
        n = words[0] + 1
        bits = words[1] | (words[2] << 16 if len(words) > 2 else 0)
        out.append(("SIRCS", (bits >> 15) & 0x1F | (n - 12) << 8, bits & 0x7FFF, "-"))
    return out


def expect_rc5():
    """stranger/ir_rc5/attempt.py (catalogue sweep): toggle, address,
    command per frame, start bits 1, 1."""
    att, rng = _attempt("ir_rc5"), _rng("ir_rc5")
    out = []
    for _ in range(att.NFRAMES):
        _toggle, addr, cmd = rng.randrange(2), rng.randrange(32), rng.randrange(64)
        out.append(("RC5", addr, cmd, "-"))
    return out


# (label, manifest, entry name, expectation, required, ideal waveform or None)
# An ideal waveform is decoded too where IRMP misreads frames that were
# sent correctly: then the chip's trace must decode exactly as the ideal one.
CASES = [
    ("NEC (bench remote, chip receives)", "independent", "nec_ir_real", expect_nec, True, None),
    ("RC-6 mode 0 (chip sends)", "stranger", "ir_rc6", expect_rc6, True, ideal_rc6),
    ("SIRC 12/15/20-bit (chip sends)", "stranger", "ir_sirc", expect_sirc, True, None),
    ("RC-5 (chip sends)", "stranger", "ir_rc5", expect_rc5, False, None),
]


# ----- running ir_irmp -----

def decode(path, channel, polarity, cli=None):
    """ir_irmp's annotations on one .sr file: [ss, es, decoder, class, text]."""
    if cli:
        entry = {"P": f"ir_irmp:ir={channel}:polarity={polarity}", "A": "ir_irmp"}
        rows, info = sigrok_cli.run_cli(entry, path, cli)
        if info["rc"]:
            raise RuntimeError(f"sigrok-cli exit {info['rc']}: {info['stderr'] or info['unparsed']}")
        return rows
    samples, rate = sigrok_cli.read_sr(path)
    res = sigrok.decode("ir_irmp", samples, {"ir": sigrok_cli.CHANNELS.index(channel)}, rate,
                        {"polarity": polarity})
    return sigrok_cli.ann_rows(res)


def parse(rows):
    out = []
    for r in rows:
        m = TEXT.match(r[4])
        out.append((m.group(1), int(m.group(3), 16), int(m.group(4), 16), m.group(5))
                   if m else ("?", 0, 0, r[4]))
    return out


def fmt(f):
    return f"{f[0]} A=0x{f[1]:x} C=0x{f[2]:x} {f[3]}"


def judge(outdir, cli=None, summary=None):
    mans = {}
    # stranger/ (one export job) or stranger-p0/ ... stranger-p9/ (the export
    # split over jobs, sigrok.yaml): each entry keeps the directory of its trace
    import glob
    for kind, pattern in (("independent", "independent"), ("stranger", "stranger"),
                          ("stranger", "stranger-p[0-9]*")):
        for d in sorted(glob.glob(os.path.join(outdir, pattern))):
            p = os.path.join(d, "manifest.json")
            if os.path.exists(p):
                with open(p) as f:
                    for e in json.load(f)["entries"]:
                        e["_dir"] = d
                        mans.setdefault(kind, {})[e["name"]] = e
    lines = [f"## ir_irmp (IRMP library) on the IR traces, {'sigrok-cli' if cli else 'stand-in'}", "",
             "| trace | file | rate / 20 kHz | frames sent | frames IRMP decoded | verdict |",
             "|---|---|---|---|---|---|"]
    notes, failed = [], 0
    for label, kind, name, expect, required, ideal in CASES:
        e = mans.get(kind, {}).get(name)
        if e is None:
            if required:
                failed += 1
            lines.append(f"| {label} | `{name}.sr` | | | | {'FAIL: not exported' if required else 'not exported here'} |")
            continue
        layer = e["stack"][0]
        rate = e["samplerate"]
        if rate % IRMP_RATE:
            failed += 1
            lines.append(f"| {label} | `{e['file']}` | {rate / IRMP_RATE:g} | | | FAIL: rate not a multiple |")
            continue
        want = expect()
        try:
            rows = decode(os.path.join(e["_dir"], e["file"]), layer["channels"]["ir"],
                          layer["options"].get("polarity", "active-low"), cli)
            got = parse(rows)
            ok = got == want
            verdict = "PASS" if ok else "FAIL"
            ref = None
            if not ok and ideal:
                samples, irate, ipol = ideal()
                ipath = os.path.join(e["_dir"], name + "_ideal.sr")   # next to the trace
                sigrok_cli.write_sr(ipath, samples, irate)
                ref = parse(decode(ipath, sigrok_cli.CHANNELS[0], ipol, cli))
                if ref == got:
                    ok = True
                    miss = sum(1 for f in want if f not in got)
                    verdict = (f"PASS: same as the ideal waveform; IRMP misreads {miss} of "
                               f"{len(want)} frames on both")
        except Exception as exc:     # noqa: BLE001 - reported
            got, ok, ref, verdict = [], False, None, "FAIL"
            notes.append(f"**{name}**: {type(exc).__name__}: {exc}")
        failed += not ok
        lines.append(f"| {label} | `{e['file']}` | {rate // IRMP_RATE} | {len(want)} | {len(got)} | "
                     f"{verdict} |")
        notes.append(f"**{name}** sent: " + "; ".join(fmt(f) for f in want))
        notes.append(f"**{name}** IRMP: " + "; ".join(fmt(f) for f in got))
        if ref is not None:
            notes.append(f"**{name}** IRMP on the ideal waveform: " + "; ".join(fmt(f) for f in ref))
    text = "\n".join(lines + [""] + [n + "\n" for n in notes])
    print(text)
    if summary:
        with open(summary, "a") as f:
            f.write(text + "\n")
    return 1 if failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("outdir", help="holds independent/ and stranger/ (sigrok.yaml's out/)")
    ap.add_argument("--cli", default=None, help="sigrok-cli to run (default: the stand-in)")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    a = ap.parse_args(argv)
    return judge(a.outdir, a.cli, a.summary)


if __name__ == "__main__":
    sys.exit(main())
