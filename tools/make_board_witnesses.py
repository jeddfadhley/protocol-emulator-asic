"""Turn the board evidence of 2026-12-09 into witness folders (test/board/).

One-off conversion, kept so the choice of every limit can be read. Inputs:
the former docs/board-suite-2026-12-09, docs/board-capture-2026-12-09 and
docs/board-probe-2026-12-09 folders (git history, commit 437bff42), and the
raw audio captures and WAVs of the same day (--audio DIR: audio_bits.bin,
sg_bits.bin and the three .wav files). Needs sigrok-cli with
SIGROKDECODE_DIR at the pinned libsigrokdecode commit (sw/pemu/sigrok.py).

    python3 tools/make_board_witnesses.py --old OLD --audio DIR --out test/board

The format and the checker: sw/pemu/witness.py, tools/check_witness.py.
"""

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sw"))
from pemu import sigrok, sigrok_cli, witness  # noqa: E402

DATE = "2026-12-09"
BIT = {"file": "pemu_basys3.bit",
       "sha256": "93f0369f9c9b693206c9d6dc953bd33c731ea15575ff5220d87f74a61d0b03cd",
       "built_by": "GitHub Actions run 48274166148 (workflow basys3, branch v5-final-rst, "
                   "commit 269e657bf80fe26bb7d84f7ab5f8e4e1a6d9d4af): its pemu_basys3 artifact has "
                   "this SHA-256",
       "note": "hashed on the bench computer after the runs; the file there was last written "
               "15:59 UTC, before the first run (17:16 UTC)"}
BOARD = {"name": "Digilent Basys 3 (Xilinx Artix-7 XC7A35T)",
         "chip_clock": "50.000 MHz from the 100 MHz oscillator through an MMCM (the bridge's C reply)",
         "chip_id": "0x5045, version 5 (read through the bridge)",
         "host_link": "the board's USB-UART bridge to a macOS laptop (port name not kept)"}
XIAO = "Seeed XIAO RP2040, system clock 200 MHz, PIO sampling into RAM by DMA (sw/xiao/probe.py), " \
       "levels after the RP2040's input synchroniser; no voltages or edge shapes"
DEC = {"sigrok_cli": "sigrok-cli 0.7.2 (Ubuntu 24.04 package)",
       "libsigrokdecode_commit": sigrok.COMMIT,
       "libsigrokdecode_repo": sigrok.REPO}


def W(*args, **kw):
    """A witness folder, replacing an earlier conversion."""
    return witness.Witness(*args, replace=True, **kw)


def ledger(commit, probe, **extra):
    d = {"date": DATE, "board": BOARD, "bitstream": BIT, "host_tool_commit": commit, "probe": probe}
    d.update(extra)
    return d


# ------------------------------------------------------------------ suite

SUITE_OK = [  # (log, command, commit)
    ("check.log", "check", "d01c38e5"),
    ("selftest.log", "selftest", "d01c38e5"),
    ("bringup.log", "bringup", "d01c38e5"),
    ("replay-selftest.log", "replay-selftest", "d01c38e5"),
    ("usb-selftest.log", "usb-selftest", "d01c38e5"),
    ("eth-selftest.log", "eth-selftest", "d01c38e5"),
    ("xray_self_quick_fixed.log", "xray self --quick", "3da348f2"),
    ("xray_self_full_fixed.log", "xray self", "3da348f2"),
    ("xray_self_clkdiv15.log", "xray self --clkdiv 15", "3da348f2"),
    ("xray_self_clkdiv31.log", "xray self --clkdiv 31", "3da348f2"),
    ("demo-all_fixed.log", "demo-all", "3da348f2"),
    ("wire_demo_prbs.log", "wire --demo prbs", "3da348f2"),
    ("bert_prbs7_10M.log", "bert --bits 10000000", "3da348f2"),
    ("bert_prbs15_10M.log", "bert --bits 10000000 --prbs 15", "3da348f2"),
]
FULL = {"d01c38e5": "d01c38e54d80d1f8ea8390c6ce6e63e9deb806", "3da348f2": "3da348f26eef92d86ba6f2d739fee8b04bf0d1e5"}
CMD_SRC = "the command's own result line (sw/pemu/fpga.py)"


def _commands(rows):
    out, cur = ["cd sw"], None
    for log, cmd, c in rows:
        if c != cur:
            out.append(f"git checkout {FULL[c] if c in FULL else c}")
            cur = c
        out.append(f"python3 -m pemu.fpga {cmd} > ../logs/{log} 2>&1")
    return out


def suite(old, out):
    src = os.path.join(old, "board-suite-2026-12-09")
    w = W(
        os.path.join(out, f"{DATE}-suite"),
        "Board suite on a Basys 3: self-tests, X-ray, lockstep, BERT, 2026-12-09",
        "The no-wiring commands of `python3 -m pemu.fpga` on a Basys 3 running the Chronium bitstream. "
        "Nothing was connected to the Pmods except a XIAO RP2040 with every pin an input. Each log "
        "is the command's terminal output plus the shell's `time` line; the program prints the code "
        "name PEMU.",
        ledger({"d01c38e5": "branch vga-board-fix (check, selftest, bringup, replay-selftest, "
                            "usb-selftest, eth-selftest)",
                "3da348f2": "branch board-suite (X-ray, demo-all, wire, BERT): after the posted-write "
                            "fix, see 2026-12-09-suite-hostbug"},
               "none (all checks run inside the chip; nothing wired)"),
        _commands(SUITE_OK),
        ["BERT `--bits` is a lower bound: the loop counts the sleep time the host asks for, so 10M "
         "requested bits ran 7.8 min and checked 65M.",
         "lockstep in demo-all compares engines 0 and 1 only (sw/pemu/hwcheck.py SNAPSHOT); its "
         "programs are labelled v4 in the output.",
         "Not run (need wiring): xray calibrate/ws2812/uart, bert --external, wire on a real signal, "
         "music, dac, midi, ir-learn, usb-sniff, eth-send, eth-serve, lab."])
    for log, _, _ in SUITE_OK:
        w.add_file(os.path.join(src, log), "logs/" + log)

    def L(param, log, regex, lo=None, hi=None, stat=None, source=CMD_SRC, unit=""):
        m = {"kind": "log_regex", "file": "logs/" + log, "regex": regex}
        if stat:
            m["stat"] = stat
        w.limit(param, lo, hi, unit, source, m)

    L("chip version (check)", "check.log", r"chip ID 0x5045, version (\d+)", 5, 5,
      source="the v5 chip's ID 0x5045 and VERSION register")
    L("bridge clock (check)", "check.log", r"clocked at ([\d.]+) MHz", unit="MHz",
      source="the bridge's C reply (informational)")
    for log in ("selftest.log", "replay-selftest.log", "usb-selftest.log", "eth-selftest.log"):
        L(f"PASSED lines ({log[:-4]})", log, r"self-test PASSED", 1, None, "count")
    L("bring-up: self-tests passed", "bringup.log", r"self-test PASSED", 4, 4, "count")
    L("replay intervals exact (edges)", "replay-selftest.log", r"PASSED \((\d+) edges, every interval exact\)",
      1, None)
    for log in ("xray_self_quick_fixed.log", "xray_self_full_fixed.log", "xray_self_clkdiv15.log",
                "xray_self_clkdiv31.log"):
        L(f"X-ray shots that differ from the prediction ({log[:-4]})", log, r"(\d+) shots differ", 0, 0,
          source="prediction from uart_rx's instruction timing (sw/pemu/xray.py)")
        L(f"X-ray cells of the glitch map ({log[:-4]})", log, r"(\d+) cells of the glitch map",
          source="informational")
    L("demo-all checks PASS", "demo-all_fixed.log", r"^  PASS ", 7, 7, "count")
    L("demo-all checks FAIL", "demo-all_fixed.log", r"^  FAIL ", 0, 0, "count")
    L("lockstep ticks, every register equal to the model", "demo-all_fixed.log",
      r"lockstep PASSED: ([\d,]+) ticks", 240, None, source="demo-all: 4 programs x 60 ticks")
    L("wire demo PASSED", "wire_demo_prbs.log", r"wire demo PASSED", 1, 1, "count")
    for log, prbs in (("bert_prbs7_10M.log", 7), ("bert_prbs15_10M.log", 15)):
        L(f"BERT PRBS-{prbs} bits checked", log, r"bits checked\s+([\d,]+)", 10_000_000, None,
          source="--bits 10000000 (a lower bound, see notes)")
        L(f"BERT PRBS-{prbs} bit errors", log, r"^\s+errors\s+(\d+)$", 0, 0)
        L(f"BERT PRBS-{prbs} BER, 95 % upper bound", log, r"95 % upper bound: ([\d.e+-]+)\)",
          source="3 / bits checked, printed by the command (informational)")
    return w.finish()


def suite_hostbug(old, out):
    src = os.path.join(old, "board-suite-2026-12-09")
    rows = [("demo-all_verbose.log", "demo-all --verbose", "d01c38e5"),
            ("xray_self_quick.log", "xray self --quick", "d01c38e5")]
    w = W(
        os.path.join(out, f"{DATE}-suite-hostbug"),
        "Board suite, first X-ray runs: failed on a host-tool bug (kept on purpose), 2026-12-09",
        "The first `demo-all` and `xray self --quick` on the board failed: every X-ray shot lost "
        "bytes. Cause: the host's register writes are posted, and `SerialLink.sleep()` began timing "
        "at once, so the stop write could land just after the start write and cut each shot short. "
        "Fixed in sw/pemu/fpga.py at 3da348f2 (`sleep()` drains posted writes first; regression "
        "test `test_sleep_waits_for_posted_writes`). The runs after the fix are in "
        "2026-12-09-suite. No chip fault was found.",
        ledger("d01c38e54d80d1f8ea8390c6ce6e63e9deb806 (branch vga-board-fix, before the fix)",
               "none (nothing wired)"),
        _commands(rows))
    for log, _, _ in rows:
        w.add_file(os.path.join(src, log), "logs/" + log)
    w.limit("X-ray shots that differ from the prediction (xray self --quick)", 0, 0, "",
            "prediction from uart_rx's instruction timing (sw/pemu/xray.py)",
            {"kind": "log_regex", "file": "logs/xray_self_quick.log", "regex": r"(\d+) shots differ"})
    w.limit("demo-all checks FAIL", 0, 0, "", CMD_SRC,
            {"kind": "log_regex", "file": "logs/demo-all_verbose.log", "regex": r"^  FAIL ", "stat": "count"})
    return w.finish()


# ------------------------------------------------------------------ captures

UART_TOL = 0.023
UART_SRC = ("8N1 with 16x oversampling: the stop bit's middle is 9.5 bits after the start edge, "
            "so the total mismatch must stay under (0.5 - 1/16) / 9.5 = 4.6 %; half of it, 2.3 %, "
            "to the sender")


def _caps():
    """name -> (rate the receiver expects, classes, want from what was sent, warnings, limits)."""
    def can_want(d):
        ident, data, _ = d["decoders"][0]["want"][0]
        b = bytes.fromhex(data)
        return ([f"Identifier: {ident} (0x{ident:x})", f"Data length code: {len(b)}"] +
                [f"Data byte {i}: 0x{x:02x}" for i, x in enumerate(b)])
    return {
        "uart_slow_pin7": ("uart_slow", ["uart=tx-data"], None, 0),
        "uart_fast_pin7": ("uart_fast", ["uart=tx-data"], None, 0),
        "uart_mbd_pin7": ("uart_mbd", ["uart=tx-data"], None, 0),
        "ws2812": ("ws2812", ["rgb_led_ws281x=rgb"], None, 0),
        "can_1m": ("can_1m", ["can=id", "can=dlc", "can=data"], can_want, 0),
        "can_500k": ("can_500k", ["can=id", "can=dlc", "can=data"], can_want, 0),
        "dmx": ("dmx", ["dmx512=break", "dmx512=startcode", "dmx512=chan_data"], None, 2),
        "onewire": ("onewire", ["onewire_network=text"], None, 0),
        "nec": ("nec", ["ir_nec=addr", "ir_nec=addr-inv", "ir_nec=cmd", "ir_nec=cmd-inv",
                        "ir_nec=repeat-code"], None, 0),
        "dali": ("dali", ["dali=raw"], None, 0),
    }


def capture(old, out):
    src = os.path.join(old, "board-capture-2026-12-09")
    man = json.load(open(os.path.join(src, "manifest.json")))
    cmds = ["cd sw", "git checkout 8ebe6938c808c8c945fb90877c42b23327a6f376   # branch board-capture",
            "PEMU_CAPTURE_ONE_PIN=1 python3 -m pemu.boardcapture run uart_slow uart_fast uart_mbd ws2812 "
            "can_1m can_500k dmx onewire nec dali --out ../docs/board-capture-2026-12-09",
            "# then, on Linux, for each capture (the check below does the same):"]
    for e in man["entries"]:
        cmds.append(f"sigrok-cli -i captures/{e['file']} -P {e['P']} -A {e['A']} "
                    "--protocol-decoder-samplenum -l 4")
    w = W(
        os.path.join(out, f"{DATE}-capture"),
        "Ten protocols from the board, decoded by sigrok-cli, 2026-12-09",
        "Chronium on a Basys 3 sends ten protocols on pin 7 (Pmod JA10); a XIAO RP2040 on GP3 "
        "records it at up to 200 MHz (sample period 5 ns to 1 us by protocol). Each capture is a "
        "sigrok session file; sigrok-cli decodes it with the decoders at the pinned commit, and "
        "the decoded payload must equal what was sent. Every timing limit below is measured from "
        "the raw samples.",
        ledger("8ebe6938c808c8c945fb90877c42b23327a6f376 (branch board-capture)",
               XIAO + "; Chronium pin 7 (JA10) to XIAO GP3 (D10), one wire plus ground",
               decoders=DEC),
        cmds,
        ["Push-pull copies: 1-Wire and DALI normally drive the bus open-drain (PIN_OE); these runs use "
         "copies with pindirs turned into pins and the levels inverted. No device answered: no ACK, "
         "no presence pulse, CAN's ACK slot is recessive.",
         "Replayed waveforms: NEC and DMX have no transmit program on the chip. replay.pasm plays a "
         "host-computed edge list: the chip places each edge, the waveform comes from the host.",
         "64 idle samples are added in front of each trace (the capture starts at the trigger edge); "
         "they are the only samples not measured.",
         "SPI and I2C need two pins; the second probe wire (JB8 to GP1) gave no edges, so they were not run.",
         "analysis/*.json: each edge against the Python model's edge (from the trigger, after a "
         "straight-line ppm fit); 1,615 of 1,616 edges within one sample. stand-in/manifest.json: "
         "the stand-in decoder's annotations (sw/pemu/sigrok.py), identical to sigrok-cli's in run "
         "48370602267."])
    names = {e["name"]: e for e in man["entries"]}
    for e in man["entries"]:
        w.add_file(os.path.join(src, e["file"]), "captures/" + e["file"])
        e2 = dict(e, file="../captures/" + e["file"])
        names[e["name"]] = e2
    man2 = dict(man, entries=[names[e["name"]] for e in man["entries"]])
    w.add_text("stand-in/manifest.json", json.dumps(man2, indent=1) + "\n")
    for spec in _caps().values():
        w.add_file(os.path.join(src, spec[0] + ".json"), f"analysis/{spec[0]}.json")
    for name, (js, classes, want_fn, warns) in _caps().items():
        e = names[name]
        d = json.load(open(os.path.join(src, js + ".json")))
        want = want_fn(d) if want_fn else list(d["decoders"][0]["want"])
        cap = w.capture("captures/" + os.path.basename(e["file"]), e["P"], e["A"], classes, want, warns,
                        d["setting"])
        assert cap["verdict"] == "PASS", (name, cap["got"], want)
        w.limit(f"{name}: largest edge error against the model, after the ppm fit", None, None, "ns",
                f"analysis/{js}.json (informational; sample period {d['ts_ns']:g} ns)",
                {"kind": "json_values", "file": f"analysis/{js}.json", "path": ["timing", "resid_max_ns"]})
    C = lambda f: "captures/" + f  # noqa: E731
    for f, nominal, std in (("uart_slow_pin7.sr", 115741, 115200), ("uart_fast_pin7.sr", 231481, 230400),
                            ("uart_mbd_pin7.sr", 1562500, 1562500)):
        w.limit(f"UART bit rate ({f[:-3]}) vs {std:,} Bd +-2.3 %", round(std * (1 - UART_TOL), 1),
                round(std * (1 + UART_TOL), 1), "bit/s", UART_SRC,
                {"kind": "sr_bitrate", "file": C(f), "channel": "uio7", "nominal": nominal, "max_units": 10})
    ws = "WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): " \
         "0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns"
    for param, lvl, lo_ns, hi_ns, lo, hi in (("T0H, 0-bit high", 1, 100, 500, 200, 500),
                                             ("T1H, 1-bit high", 1, 600, 1000, 550, 850),
                                             ("T0L, 0-bit low", 0, 700, 1200, 650, 950),
                                             ("T1L, 1-bit low", 0, 100, 600, 450, 750)):
        w.limit(f"WS2812 {param}", lo, hi, "ns", ws,
                {"kind": "sr_pulses", "file": C("ws2812.sr"), "channel": "uio7", "level": lvl,
                 "lo_ns": lo_ns, "hi_ns": hi_ns})
    for f, br in (("can_1m.sr", 1_000_000), ("can_500k.sr", 500_000)):
        w.limit(f"CAN bit rate ({f[:-3]}) vs {br:,} bit/s +-1.58 %", round(br * (1 - 0.0158), 1),
                round(br * (1 + 0.0158), 1), "bit/s",
                "largest oscillator tolerance any CAN bit timing allows, 1.58 % (Bosch, The "
                "Configuration of the CAN Bit Timing, 1999)",
                {"kind": "sr_bitrate", "file": C(f), "channel": "uio7", "nominal": br, "max_units": 11})
    dmx = "ANSI E1.11 (DMX512-A) transmitter timing"
    w.limit("DMX break", 92_000, None, "ns", dmx + ": break >= 92 us",
            {"kind": "sr_pulses", "file": C("dmx.sr"), "channel": "uio7", "level": 0, "lo_ns": 50_000})
    w.limit("DMX mark after break", 12_000, None, "ns", dmx + ": MAB >= 12 us",
            {"kind": "sr_pulses", "file": C("dmx.sr"), "channel": "uio7", "level": 1,
             "after": [50_000, 10 ** 9]})
    w.limit("DMX bit rate vs 250 kbit/s (bit 3.92-4.08 us)", 245_098.0, 255_102.0, "bit/s", dmx,
            {"kind": "sr_bitrate", "file": C("dmx.sr"), "channel": "uio7", "nominal": 250_000, "max_units": 11})
    ow = "Maxim DS18B20 datasheet, AC electrical characteristics (standard speed)"
    for param, lvl, lo_ns, hi_ns, lo, hi, after in (
            ("1-Wire tLOW1, write-1/read low", 0, 0, 30_000, 1_000, 15_000, None),
            ("1-Wire tLOW0, write-0 low", 0, 30_000, 200_000, 60_000, 120_000, None),
            ("1-Wire tRSTL, reset low", 0, 300_000, 10 ** 9, 480_000, None, None),
            ("1-Wire tRSTH, high after reset", 1, 0, 10 ** 9, 480_000, None, [300_000, 10 ** 9]),
            ("1-Wire tREC, recovery high", 1, 0, 300_000, 1_000, None, None)):
        m = {"kind": "sr_pulses", "file": C("onewire.sr"), "channel": "uio7", "level": lvl,
             "lo_ns": lo_ns, "hi_ns": hi_ns}
        if after:
            m["after"] = after
        w.limit(param, lo, hi, "ns", ow, m)
    nec = "NEC timing (9 ms + 4.5 ms leader, 562.5 us unit) with the 8 % tolerance of sigrok's " \
          "ir_nec decoder (the decoder calls it arbitrary: no tolerance is published)"
    for param, lvl, lo_ns, hi_ns, nom in (("NEC leader burst", 0, 5e6, 2e7, 9e6),
                                          ("NEC leader space", 1, 3.5e6, 6e6, 4.5e6),
                                          ("NEC repeat space", 1, 2e6, 3e6, 2.25e6),
                                          ("NEC bit burst", 0, 3e5, 9e5, 562.5e3),
                                          ("NEC 0-bit space", 1, 3e5, 9e5, 562.5e3),
                                          ("NEC 1-bit space", 1, 1.2e6, 2e6, 1687.5e3)):
        w.limit(param, round(nom * 0.92), round(nom * 1.08), "ns", nec,
                {"kind": "sr_pulses", "file": C("nec.sr"), "channel": "uio7", "level": lvl,
                 "lo_ns": lo_ns, "hi_ns": hi_ns})
    dali = "IEC 62386-101: 1200 bit/s +-10 %, so a half bit of 416.7 us +-10 %"
    for param, lvl in (("DALI half bit, low", 0), ("DALI half bit, high", 1)):
        w.limit(param, 375_000, 458_333, "ns", dali,
                {"kind": "sr_pulses", "file": C("dali.sr"), "channel": "uio7", "level": lvl,
                 "lo_ns": 300_000, "hi_ns": 600_000})
    return w.finish()


# ------------------------------------------------------------------ audio

def audio(old, adir, out):
    src = os.path.join(old, "board-capture-2026-12-09")
    w = W(
        os.path.join(out, f"{DATE}-audio"),
        "Music and sound-card stream from the board, recorded on pin 7, 2026-12-09",
        "Chronium on a Basys 3 plays music on pin 7 (Pmod JA10); a XIAO RP2040 on GP3 records the pin. "
        "Two runs of the tone engine (`pemu.fpga music`) are kept as raw captures; the pitch of every "
        "note is measured from them. The sound-card run (`pemu.fpga dac`, a 1-bit stream from the "
        "PC) is kept as the rendered WAV and the analysis numbers only.",
        ledger({"music": "d01c38e54d80d1f8ea8390c6ce6e63e9deb806 (branch vga-board-fix: pemu.fpga music); "
                         "capture scripts at bb31742b143fd57b7b9dac5b3d39155a1597b60f (branch board-capture)",
                "dac": "4777d9f121826205f31e9e3b16865150b107f953 (branch board-capture: after the "
                       "padding fix)"},
               XIAO + "; Chronium pin 7 (JA10) to XIAO GP3 (D10)"),
        ["git checkout bb31742b143fd57b7b9dac5b3d39155a1597b60f   # branch board-capture",
         "cd docs/board-capture-2026-12-09/scripts",
         "OUT=2026-12-09-ode-to-joy-board.wav python3 audio.py   # runs `python3 -m pemu.fpga music "
         "--song ode-to-joy`, XIAO capture 20 us/sample, 7.2 s",
         "# smooth grooves, one voice: audio.py with --song smooth-grooves and DIV = 8000 (40 us/sample), 14.4 s",
         "git checkout 4777d9f121826205f31e9e3b16865150b107f953   # the dac padding fix",
         "python3 dac_stream.py && python3 dac_analyse.py   # `pemu.fpga dac`, XIAO stream mode, 1.28 us/sample"],
        ["captures/*.sr hold the XIAO's raw samples (one bit per sample, channel uio7), converted "
         "from the capture script's bit dump without change.",
         "The sound-card run's raw bit dump was not kept (the file was empty after the run). Its "
         "correlation numbers (analysis/dac_stream_result.json: median 0.981, minimum 0.965 over 19 "
         "one-second windows, against the stream the PC rendered) cannot be recomputed from this "
         "folder; only the WAV length can.",
         "wav/*.wav are rendered from the captures (low-pass and resampled to 48 kHz); they are for "
         "listening, the limits use the raw captures."])
    for name, fn, rate in (("ode-to-joy", "audio_bits.bin", 50_000), ("smooth-grooves", "sg_bits.bin", 25_000)):
        bits = open(os.path.join(adir, fn), "rb").read()
        sigrok_cli.write_sr(w.path(f"captures/{name}.sr"), [b << 7 for b in bits], rate)
    for f in ("2026-12-09-ode-to-joy-board.wav", "2026-12-09-smooth-grooves-board.wav",
              "2026-12-09-smooth-grooves-dac-board.wav"):
        w.add_file(os.path.join(adir, f), "wav/" + f)
    for f in ("dac_stream_meta.json", "dac_stream_result.json"):
        w.add_file(os.path.join(src, f), "analysis/" + f)
    for f in ("audio.py", "dac_stream.py", "dac_analyse.py"):
        w.add_file(os.path.join(src, "scripts", f), "scripts/" + f)
    bar = "A4 = 440 Hz (ISO 16), equal temperament; no tolerance is standardised, 5 cents is the " \
          "bar chosen here (about the smallest pitch step listeners notice)"
    for name in ("ode-to-joy", "smooth-grooves"):
        w.limit(f"{name}: note pitch error", -5, 5, "cents", bar,
                {"kind": "sr_tones", "file": f"captures/{name}.sr", "channel": "uio7"})
    w.limit("dac stream: XIAO buffer overruns", 0, 0, "", "the XIAO's stream mode reports each lost buffer",
            {"kind": "json_values", "file": "analysis/dac_stream_meta.json", "path": ["xiao", "overruns"]})
    w.limit("dac stream: music length in the recording", 20.0, None, "s",
            "the song is 20.1 s (analysis/dac_stream_result.json music_s)",
            {"kind": "wav_seconds", "file": "wav/2026-12-09-smooth-grooves-dac-board.wav"})
    w.limit("dac stream: correlation with the PC's stream, worst window", None, None, "",
            "recorded only (raw dump not kept)",
            {"kind": "json_values", "file": "analysis/dac_stream_result.json", "path": ["corr_min"]})
    return w.finish()


# ------------------------------------------------------------------ probe

def probe(old, out):
    src = os.path.join(old, "board-probe-2026-12-09")
    w = W(
        os.path.join(out, f"{DATE}-probe"),
        "Reflex latency band and DMX-to-WS2812 bridge window on the board, 5 ns samples, 2026-12-09",
        "A XIAO RP2040 at 200 MHz drives Chronium's inputs and times its outputs in whole 5 ns "
        "samples. Reflex: IN falls (JC3, pin 11) to OUT rises (JB2, pin 9), 5,000 to 20,000 edges "
        "under three kinds of host traffic. Bridge: DMX start bit in (JC2, pin 10) to the WS2812 "
        "output's first edge (JB8, pin 13), 5,000 frames. Method and wiring: docs/board-probe.md.",
        ledger("ca01aff5b51b1b4fd5a8d3add538cf1a9524223e (branch board-probe)",
               XIAO + "; GND-JC5, D8(GP2)-JC3, D10(GP3)-JB2, D9(GP4)-JC2, D7(GP1)-JB8; the XIAO "
               "drives only Basys inputs"),
        ["cd sw", "git checkout ca01aff5b51b1b4fd5a8d3add538cf1a9524223e   # branch board-probe",
         "python3 -m pemu.probe_preflight", "python3 -m pemu.boardprobe all > ../logs/run.log"],
        ["Absolute times are +-1 sample; the XIAO's own pad delays are not measured. The band sits "
         "12.4 ns after the chip's 60-80 ns: the Basys 3's pad and routing delay and the wires.",
         "imem traffic: 8 of 20,000 edges are one clock late (100-115 ns), all within the band "
         "moved by one clock.",
         "The bridge run checks timing only; the WS2812 bytes were not decoded."])
    for f in ("reflex.json", "reflex.txt", "bridge.json", "bridge.txt", "reflex.png", "bridge.png"):
        w.add_file(os.path.join(src, f), "results/" + f)
    w.add_file(os.path.join(src, "run.log"), "logs/run.log")
    claim = "one 50 MHz clock (20 ns) wide: the input is sampled once a clock (docs/reflex-bench.md)"
    for t in ("none", "hammer", "imem"):
        w.limit(f"reflex delay, traffic {t}", None, None, "ns", "informational: chip 60-80 ns plus the "
                "board's fixed pad delay",
                {"kind": "json_hist", "file": "results/reflex.json", "path": ["results", t, "hist"], "bin_ns": 5})
        w.limit(f"reflex band width in whole samples, traffic {t}", 0, 20 if t != "imem" else 40, "ns",
                claim if t != "imem" else claim + "; imem conflicts can add one clock (docs/reflex-bench.md)",
                {"kind": "json_hist", "file": "results/reflex.json", "path": ["results", t, "hist"],
                 "bin_ns": 5, "stat": "span"})
    win = "docs/board-probe.md: 1,982-1,988 clocks (39.64-39.76 us) plus up to 15 ns pad delay, +-1 sample"
    w.limit("bridge latency, DMX start bit to WS2812 edge", 39_635, 39_780, "ns", win,
            {"kind": "json_hist", "file": "results/bridge.json", "path": ["result", "hist"], "bin_ns": 5})
    w.limit("bridge window width in whole samples", 0, 125, "ns",
            "6 clocks (120 ns) plus one sample (docs/bridge.md)",
            {"kind": "json_hist", "file": "results/bridge.json", "path": ["result", "hist"], "bin_ns": 5,
             "stat": "span"})
    return w.finish()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--old", required=True, help="folder holding the former docs/board-*-2026-12-09")
    ap.add_argument("--audio", required=True, help="folder with the raw audio dumps and WAVs")
    ap.add_argument("--out", default=os.path.join(ROOT, "test", "board"))
    a = ap.parse_args(argv)
    for name, fn in (("suite", lambda: suite(a.old, a.out)), ("suite-hostbug", lambda: suite_hostbug(a.old, a.out)),
                     ("capture", lambda: capture(a.old, a.out)), ("audio", lambda: audio(a.old, a.audio, a.out)),
                     ("probe", lambda: probe(a.old, a.out))):
        print(f"{DATE}-{name}: {fn()}")


if __name__ == "__main__":
    main()
