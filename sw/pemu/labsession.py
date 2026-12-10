"""The lab session runner: `python3 -m pemu.lab <step>` (one entry point).

One command per step of the lab plan (bench oscilloscope, signal generator,
soldering station), in the plan's order:

    check                 preflight: board, XIAO, Teensy, bitstream, tools, disk
    grid [uart|contrast]  A: uart-random on JB7 (edges on a grid), then the
                          flagged `tone` program (music) on JA10 (edges smear)
    amp                   E: I2S into the MAX98357A amp (audio-shield branch)
    synth                 the MIDI keyboard plays; pads hot-load programs
    teensy-wipe           the guided wipe of the Teensy 4.0, then the float check
    shield mclk|id|lineout|rx   F and the SGTL5000 tests (audio-shield branch)
    reflex none|hammer|imem     B: generator into JC3, scope on JB2, under host traffic
    i2c                   the XIAO as an I2C target with clock stretching (xiao-i2c branch)
    eth [flash|ping]      the XIAO's lwIP stack answers Chronium's 10BASE-T frames
    clock                 C: 25 MHz on JB4 (optional)
    ws2812, uart          D: WS2812 bit times and a 1.5625 MBd UART (optional)

and the bookkeeping:

    status                which steps ran, their result, which scope files are missing
    record STEP k=v ...   type in what the scope shows (statistics, verdict, notes)
    import STEP DIR       copy the owner's scope files (exact names) into the step
    witness STEP          turn a finished step into a test/board/ witness folder
    card [STEP]           print a step's card (what to probe, settings, pass) only
    fetch                 download the lock bitstream and the XIAO firmware, check SHA-256

Every step prints, from docs in private/drafts/plan-lab-session.md: what to
probe, the scope settings, what to expect and the pass criterion. Then it
runs the board side, saves its log into the session folder
(<session>/<step>/log.txt, result.json, results.txt), and names the scope
files the owner should save.

`--sim` runs any step against the Python model instead of the board (the
same register writes; no board, XIAO or scope needed). The sim session
folder is separate (lab-<date>-sim). Steps that run another branch's tool
(audio-shield, xiao-i2c) call that tool's own `sim`.

Non-interactive by design: Claude runs these from the Mac, and the owner
does the physical part. Steps that would run until Ctrl-C take --seconds.
"""

import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.dirname(HERE)
REPO = os.path.dirname(SW)
PARENT = os.path.dirname(REPO)
NOMINAL_HZ = 50_000_000
LOCK_RUN = "48342849115"          # basys3 workflow run of the lock commit
FIRMWARE_RUN = "48425063917"      # eth-pico workflow: eth_pico.uf2 + MicroPython for the XIAO
GH_REPO = "jeddfadhley/protocol-emulator-asic"

# Other branches' tools: module -> (branch, worktree folder names next to this repo, env var)
SIBLINGS = {
    "audio_shield": ("audio-shield", ["pemu-audio-shield"], "PEMU_AUDIO_SHIELD_SW"),
    "i2c_xiao": ("xiao-i2c", ["pemu-xiao-i2c"], "PEMU_XIAO_I2C_SW"),
    "eth_pico": ("main", [], "PEMU_ETH_PICO_SW"),
    "boardcapture": ("main", [], None),
}

PASS, FAIL, BLOCKED, RAN = "PASS", "FAIL", "BLOCKED", "RAN"


# ===================================================================== the steps
# Every text here comes from plan-lab-session.md (and plan-audio-shield.md,
# plan-xiao-i2c.md, plan-eth-pico.md for the device steps).

SCOPE_DEFAULTS = [
    "10:1 probes, compensated on the CAL tab first; ground clip to a Pmod GND of the same header.",
    "1 V/div, offset -1.65 V; trigger level 1.65 V, mode Normal.",
    "Acquisition Sample, never Average or Hi-Res (those hide the spread).",
]

STEPS = {}


def step(key, **kw):
    kw.setdefault("parts", {"": ""})
    kw.setdefault("files", {})
    kw.setdefault("owner", [])
    kw.setdefault("judge", "")
    kw.setdefault("caption", "")
    STEPS[key] = dict(key=key, **kw)


step("check", plan="Set-up", title="Preflight: board, XIAO, Teensy, bitstream, tools",
     probe=["No probes yet."],
     scope=["Note the scope model and serial number, its options (serial decode, histogram, "
            "jitter), probe model, bandwidth limit and sample rate: `lab record check "
            "scope_model=... probe=... bw_limit=... sample_rate=...`."] + SCOPE_DEFAULTS,
     owner=["Plug the Basys 3 (USB), the XIAO (USB-C) and, later, the Teensy (micro-USB) into the "
            "Mac. Switch the Basys 3 on.",
            "Wiring kept all session: XIAO D4 -> JA9 (SDA), D10 -> JA10 (SCL), D3 -> JB7, "
            "D9 -> JC1, GND -> JA11."],
     expect=["Chronium chip ID 0x5045, version 5, clocked at 50.000 MHz.",
             "The XIAO (USB VID 0x2E8A) and, once plugged, the Teensy (VID 0x16C0) are found."],
     passc=["ID 0x5045, version 5, 50.000 MHz (+-0.01 %). Missing tools are listed, not failed."])

step("grid", plan="1. A: the grid shot", title="A: edges on a fixed grid (uart-random), "
     "then the flagged contrast (tone)",
     parts={"uart": "uart-random on JB7", "contrast": "music (tone, flagged) on JA10"},
     probe=["uart: CH1 on JB7 (pin 12 of the Pmod, Chronium pin 12); ground clip on JB5. "
            "The XIAO's D3 on the same pin is an input: leave it.",
            "contrast: CH1 on JA10 (Chronium pin 7); ground clip on JA11."],
     scope=["uart: 10 us/div, trigger CH1 falling at 1.65 V, trigger point at the left "
            "division, mode Normal. Persistence Infinite: clear it, then let it run 2 minutes.",
            "uart zoom: horizontal position 86.40 us after the trigger, 2 ns/div.",
            "contrast: 1 ms/div, same persistence (clear it first)."] + SCOPE_DEFAULTS[2:],
     owner=["Film the hero shot: clear persistence, Claude starts `lab grid uart`, film 30 s "
            "as the grid fills; then the contrast in the same framing."],
     expect=["uart: bit time 8.640 us (432 clocks, 115,741 Bd). Every edge on a vertical line "
             "a whole number of bit times from the trigger, nothing between the lines.",
             "zoom: the line at 86.40 us is one thin line.",
             "contrast: `tone` is flagged by the timing tool (the note period is data): edges "
             "smear across the screen. That is the tool's prediction, not a fault."],
     passc=["Every edge on the grid, nothing between the lines.",
            "Zoom: line width under 1 ns (includes the scope's own trigger jitter).",
            "Contrast smears (predicted)."],
     files={"uart": [("A1", "uart-grid-persist", "persistence, 10 us/div"),
                     ("A2", "uart-grid-zoom", "the line at 86.40 us, 2 ns/div")],
            "contrast": [("A3", "tone-contrast", "the flagged program, 1 ms/div")]},
     judge="The story sentence and its condition (panel #1, #3): 'timing measured with a 5 ns "
           "probe, not a scope'. J4 wants a hero picture; J1 wants the story led by the "
           "calculable edge.",
     caption="Chronium's uart_tx (a program the timing tool marks 'no decision on data changes "
             "when a pin is written') on the Basys 3 FPGA, not silicon: every edge of random "
             "bytes falls on a 8.640 us grid. The contrast, tone, is flagged by the same tool "
             "and its edges smear, as predicted.")

step("amp", plan="3. Amp and speaker", title="E: I2S into the MAX98357A amp",
     probe=["Amp wiring (Basys off): LRC -> JA4, BCLK -> JA3, DIN -> JA7, GND -> JA5, "
            "Vin -> JA6 (3.3 V). GAIN and SD open. Lab speaker (4-8 ohm) on + / -.",
            "NEVER put a probe on the amp's + / - outputs (bridge-tied).",
            "CH1 on JA3 (BCLK), CH2 on JA4 (LRCLK), CH3 on JA7 (DIN); grounds on JA5."],
     scope=["5 us/div (one 20.48 us frame shows). Trigger on CH2 (LRCLK).",
            "I2S decode if the scope has it. Then persistence on: i2s is a second qualifying "
            "program."] + SCOPE_DEFAULTS[2:],
     owner=["Film the amp playing, with the I2S decode on screen."],
     expect=["BCLK 1.5625 MHz, LRCLK 48.828 kHz, 32 BCLK per frame.",
             "DIN changes only on BCLK falling edges. Decode: left 762.9 Hz, right 1525.9 Hz.",
             "A steady two-tone sound."],
     passc=["BCLK 1.5625 MHz, LRCLK 48.828 kHz, 32 BCLK per frame, DIN on falling edges, steady sound."],
     files={"": [("E1", "i2s-decode", "BCLK/LRCLK/DIN with the decode, 5 us/div")]},
     judge="Limits line 'No I2C, SPI or USB device has answered yet' (#18): the amp only "
           "listens, so this is output to a real part, not an answer.",
     caption="Chronium's i2s program on the Basys 3 FPGA, not silicon, drives an off-the-shelf "
             "MAX98357A amplifier from its packet RAM with no help from the PC.")

step("synth", plan="3b. Synth", title="Synth: keys play notes; pads hot-load programs",
     probe=["The MIDI keyboard on the Mac's USB; amp and speaker still wired from step 3.",
            "CH1 on JA7 (DIN), CH2 on JA4 (LRCLK), I2S decode on (or the tone waveform)."],
     scope=["Normal persistence (not infinite), so the screen follows each change of instrument."],
     owner=["Film one continuous take of 60-90 s: hands on the keys in the foreground, the "
            "speaker beside them, the scope screen behind, in focus; at least two pad changes."],
     expect=["Keys play notes; each pad hot-loads a different Chronium program while the others "
             "keep running; the host prints which program it loaded."],
     passc=["Notes follow the keys; each pad change is printed and heard. Caption: 'The Mac "
            "reads the keyboard; Chronium makes the sound; each pad loads a new program into "
            "Chronium while it runs.' Never claim Chronium reads the USB keyboard."],
     files={"": [("E2", "synth-scope", "the scope during a pad change (photo or screenshot)")]},
     judge="The reprogramming moment: a program is loaded into a running engine.",
     caption="The Mac reads the keyboard; Chronium makes the sound; each pad loads a new "
             "program into Chronium while it runs (Basys 3 FPGA, not silicon).")

step("teensy-wipe", plan="5. Teensy wipe", title="Teensy wipe and float check (before any shield wire)",
     probe=["Teensy plugged into the Mac on its own: NO wires to the Basys.",
            "Multimeter, two 10 kohm resistors."],
     scope=["No scope."],
     owner=["Wipe: if Claude has hands_off.hex, press the Teensy's program button once; "
            "otherwise HOLD the program button for 15 s (PJRC restore: erases flash, loads Blink, "
            "which drives only pin 13).",
            "Float check, Teensy powered: for each pin MCLK 23, BCLK 21, LRCLK 20, SDA 18, "
            "SCL 19, DIN 7, DOUT 8 read the voltage through 10 kohm to the Teensy's 3.3 V, then "
            "through 10 kohm to its GND.",
            "Only then, Basys OFF: GND first JA5 -> Teensy GND; then JA1 -> 18, JA2 -> 19, "
            "JA3 -> 21, JA4 -> 20, JA7 -> 7, JB4 -> 23 (short wire), JC2 -> 8. Never connect "
            "3.3 V or Vin between the boards."],
     expect=["Each pin about 3.3 V through 10 kohm to 3.3 V and about 0 V through 10 kohm to GND: "
             "nothing drives it.",
             "SDA/SCL may stay partly high through 10 kohm to GND if the shield has pull-ups: "
             "passes if below 3.0 V. DOUT (8) may be driven by the codec: note it (it goes to an "
             "input, JC2)."],
     passc=["Every pin floats (SDA/SCL < 3.0 V to GND). Record: `lab record teensy-wipe "
            "p23_gnd=0.0 p23_vcc=3.3 ... verdict=PASS`."],
     judge="Safety: the Teensy must not fight Chronium on the shield's lines.")

step("shield", plan="6. Shield tests", title="F and the SGTL5000: MCLK, CHIP_ID, LINE OUT, I2S receive",
     parts={"mclk": "F: 12.5 MHz MCLK on JB4", "id": "CHIP_ID over I2C, init, read-back",
            "lineout": "762.9 Hz tone on LINE OUT", "rx": "I2S receive from LINE IN"},
     probe=["mclk: at the Teensy's pin 23 end of the JB4 wire, with the GROUND SPRING.",
            "id: SDA on JA1, SCL on JA2 (I2C decode).",
            "lineout: LINE OUT L, ground clip on the SHIELD's GND (never the headphone sleeve: "
            "that is HP_VGND).",
            "rx: lab generator 1 kHz sine, 0.5 Vpp, 0 V offset, High-Z, through 1 uF into "
            "LINE IN L. Check it on the scope BEFORE connecting."],
     scope=["mclk: 20 ns/div, 1 V/div; measure frequency and duty; look for ringing.",
            "id: 20 us/div, I2C decode on CH1 = SDA, CH2 = SCL; trigger on SDA falling.",
            "lineout: 500 us/div, DC coupling, 200 mV/div around 1.65 V."],
     expect=["mclk: 12.500 MHz; duty within the SGTL5000 limit; no ringing that crosses "
             "0.8-2.0 V twice.",
             "id: CHIP_ID reads 0xA0xx with ACKs; the 5 registers read back equal.",
             "lineout: a 762.9 Hz sine riding on about 1.65 V.",
             "rx: the capture reports 1000 Hz."],
     passc=["mclk: 12.500 MHz, duty in limit, no double crossing. If it rings: shorter wire or a "
            "33-100 ohm series resistor; note which (`lab record shield fix=...`).",
            "id: GO = 0xA0xx with ACKs and 5 equal read-backs (first off-the-shelf chip "
            "answering Chronium).",
            "lineout: 762.9 Hz sine on ~1.65 V.", "rx: 1000 Hz reported."],
     files={"mclk": [("F1", "mclk-12m5", "MCLK at pin 23, ground spring")],
            "id": [("G1", "chipid-i2c", "SDA/SCL with the I2C decode")],
            "lineout": [("G2", "lineout-tone", "LINE OUT L, one acquisition")],
            "rx": []},
     judge="Limits line 'No I2C, SPI or USB device has answered yet' (#18): CHIP_ID is a real "
           "answer from an off-the-shelf chip. F (MCLK): a second instrument agrees (#18).",
     caption="Chronium (Basys 3 FPGA, not silicon) makes the SGTL5000's 12.5 MHz master clock, "
             "reads its ID and configures it over I2C, and streams I2S to it.")

step("reflex", plan="7. B: reflex delay band", title="B: reflex delay band under host traffic",
     parts={"none": "no host traffic", "hammer": "everything the theorem allows",
            "imem": "hammer plus writes to engine 0's own program memory"},
     probe=["Lab generator into JC3 (input pin 11): 1 kHz square, High-Z, 0 to 3.3 V. CHECK IT "
            "ON THE SCOPE BEFORE CONNECTING. Its clock is independent of the Basys, so its "
            "edges fall at every phase.",
            "CH1 on JC3, CH2 on JB2 (Chronium pin 9); grounds on JC5 / JB5."],
     scope=["Trigger CH1 falling, 10 ns/div, trigger point at the left (or delay +40 ns), "
            "infinite persistence.",
            "Measure the delay CH1 falling -> CH2 rising with statistics (and a histogram if "
            "offered), at least 1,000 events per mode. Clear statistics between modes."] +
     SCOPE_DEFAULTS[2:],
     expect=["A band 20 ns wide: 60-80 ns from the chip plus a fixed board delay of about "
             "12 ns (board-probe.md), evenly filled.",
             "none and hammer: the same band. imem: the same band plus rare outliers exactly "
             "one clock (20 ns) later: each engine-0 program write in the two clocks after the "
             "sampling edge moves that one edge (reflexbench.py, formal/lat_reflex.v)."],
     passc=["Band 20 ns +- 1 ns wide, evenly filled, the same in none and hammer; imem adds only "
            "+20 ns outliers. Record per mode: `lab record reflex none_min=.. none_max=.. "
            "none_mean=.. none_count=..`."],
     files={"none": [("B1", "reflex-none", "delay band, no traffic")],
            "hammer": [("B2", "reflex-hammer", "delay band, hammer traffic")],
            "imem": [("B3", "reflex-imem", "delay band, imem traffic")]},
     judge="#18: '20 ns equals the clock period'. A sub-ns instrument shows the band, and that "
           "traffic does not move it.",
     caption="Reflex delay on the Basys 3 FPGA, not silicon: lab generator into JC3, Chronium's "
             "output on JB2, measured by a bench oscilloscope under three host-traffic settings.")

step("i2c", plan="8. XIAO I2C target", title="The XIAO as an I2C target, with clock stretching",
     probe=["SCL on JA10 (and SDA on JA9) with infinite persistence during the stretch steps."],
     scope=["20 us/div, trigger on SCL falling, persistence Infinite."],
     owner=["If the XIAO still runs sigrok-pico: BOOT press 1 (hold B, tap R), then Claude "
            "copies the MicroPython UF2."],
     expect=["GO: scan finds only 0x50 (0x51 NACKs); 16 random bytes each way, byte-exact, at "
             "stretch 0, 200 and 1000 us; XIAO counts 16 written, 32 read, 32 stretched; "
             "TIMED_OUT 0; trap pair (no trap at 2000 us, trap at 500 us); recovery works.",
             "SCL edges move with the target's stretching: the protocol contrast for A."],
     passc=["The tool prints GO (exit 0). Partial: GO at stretch 0 only (claim bytes and NACK, "
            "not stretching)."],
     files={"": [("H1", "i2c-stretch-persist", "SCL with persistence during stretching")]},
     judge="Limits line #18: an independent I2C implementation (the RP2040's hardware block) "
           "answered.",
     caption="Chronium's unchanged i2c_master (Basys 3 FPGA, not silicon) against the RP2040's "
             "hardware I2C target block, at 100 kHz, with clock stretching.")

step("eth", plan="9. XIAO Ethernet", title="The XIAO's lwIP stack answers 10 Mb/s frames",
     parts={"flash": "XIAO -> eth_pico (software bootloader, no button)",
            "ping": "ARP + 10 echo requests"},
     probe=["Scope JB7 (Chronium pin 12, the XIAO's D3) with persistence."],
     scope=["50 ns/div, trigger CH1 rising, persistence Infinite."],
     owner=["Leave the XIAO on eth_pico after this step (restore MicroPython at home)."],
     expect=["GO: ARP plus 10/10 echo replies, FCS good at both ends (XIAO bad_fcs unchanged, "
             "rx up by at least 11).", "JB7: the Manchester pattern at a 100 ns bit time."],
     passc=["The tool prints GO; XIAO counters as above."],
     files={"ping": [("K1", "eth-manchester", "JB7 with persistence")]},
     judge="Limits line #18: an independent stack (lwIP) answered Chronium's frames.",
     caption="Chronium exchanged 10 Mb/s Manchester-coded Ethernet frames with an independent "
             "lwIP stack (logic level, not 802.3 electrically; Basys 3 FPGA, not silicon). "
             "Python on the Mac built Chronium's frames.")

step("clock", plan="10. C, clock edges", title="C: 25 MHz clock edges on JB4 (optional)",
     probe=["JB4 with the GROUND SPRING."],
     scope=["10 ns/div; measure the mean period and its standard deviation over 10,000 periods."],
     expect=["The timing tool predicts a 40.000 ns period at 50 % duty.",
             "Rise and fall times belong to the FPGA's driver and the probe: a 100-200 MHz "
             "scope cannot resolve edges under 2-3 ns. Report them with that note, or not at all."],
     passc=["Mean period 40.000 ns; record the standard deviation: `lab record clock "
            "period_mean_ns=.. period_std_ps=.. count=..`."],
     files={"": [("C1", "clock-25m", "JB4, 10 ns/div")]},
     judge="#18: a second instrument agrees with the board witnesses; FPGA pins only, not IHP "
           "pads or 66 MHz margin (#10).",
     caption="Chronium's 2-instruction clock program on the Basys 3 FPGA, not silicon: 25 MHz on JB4.")

step("ws2812", plan="10. D, WS2812", title="D: WS2812 bit times on JB8 (optional)",
     probe=["Add XIAO D7 -> JB8. Scope CH1 on JB8 (Chronium pin 13); ground JB11.",
            "Needs MicroPython on the XIAO: run before step 9 (eth) if chosen."],
     scope=["500 ns/div, trigger CH1 rising, Single; arm the scope, then Claude runs."],
     expect=["T0H 360 ns, T1H 720 ns, T0L 835-840 ns, T1L 475-480 ns (the witness windows)."],
     passc=["Every T0H/T1H/T0L/T1L inside the WS2812B datasheet's +-150 ns windows."],
     files={"": [("D1", "ws2812-bits", "JB8, one frame")]},
     judge="#18: the board witnesses rest on the XIAO; a second instrument agrees.",
     caption="Chronium's ws2812 program on the Basys 3 FPGA, not silicon, timed by a bench scope.")

step("uart", plan="10. D, UART", title="D: UART at 1.5625 MBd on JA10 (optional)",
     probe=["Scope CH1 on JA10 (Chronium pin 7); ground JA11. Needs MicroPython on the XIAO."],
     scope=["2 us/div, trigger CH1 falling, Single; arm the scope, then Claude runs."],
     expect=["1,562,500 Bd: 640 ns bits (50 MHz / 32, exact)."],
     passc=["Bit rate within 0.5 % of 1,562,500 Bd."],
     files={"": [("D2", "uart-1m5", "JA10, one burst")]},
     judge="#18: the board witnesses rest on the XIAO; a second instrument agrees.",
     caption="Chronium's uart_tx at 1.5625 MBd on the Basys 3 FPGA, not silicon, timed by a bench scope.")

ORDER = ["check", "grid", "amp", "synth", "teensy-wipe", "shield", "reflex", "i2c", "eth",
         "clock", "ws2812", "uart"]


# ===================================================================== session

def today():
    return datetime.date.today().isoformat()


def session_root(date, sim, override=None):
    if override:
        return override
    base = os.environ.get("PEMU_LAB_DIR") or os.path.join(REPO, "evidence")
    return os.path.join(base, f"lab-{date}" + ("-sim" if sim else ""))


def stamp(date):
    return date.replace("-", "")


def scope_name(date, code, slug, ext):
    return f"lab-{stamp(date)}-{code}-{slug}.{ext}"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def git_commit(path):
    try:
        c = subprocess.run(["git", "-C", path, "rev-parse", "HEAD"], capture_output=True,
                           text=True, timeout=10).stdout.strip()
        dirty = subprocess.run(["git", "-C", path, "status", "--porcelain", "--untracked-files=no"],
                               capture_output=True, text=True, timeout=10).stdout.strip()
        return c + (" (with uncommitted changes)" if dirty else "") if c else None
    except (OSError, subprocess.SubprocessError):
        return None


class Tee:
    """Print to the terminal and to the step's log."""

    def __init__(self, path, quiet=False):
        self.f = open(path, "a")
        self.quiet = quiet

    def write(self, s):
        if not self.quiet:
            sys.stdout.write(s)
            sys.stdout.flush()
        self.f.write(s)
        self.f.flush()
        return len(s)

    def flush(self):
        self.f.flush()

    def close(self):
        self.f.close()


class Ctx:
    """What a step runs with: the session folder, the log, the options."""

    def __init__(self, args, key, part):
        self.args, self.key, self.part = args, key, part
        self.sim = args.sim
        self.date = args.date
        self.root = session_root(args.date, args.sim, args.session)
        self.dir = os.path.join(self.root, key)
        self.scope_dir = os.path.join(self.dir, "scope")
        os.makedirs(self.scope_dir, exist_ok=True)
        self.out = Tee(os.path.join(self.dir, "log.txt"), quiet=args.quiet)
        self.cmds = []
        self.results = {}
        self.notes = []

    def say(self, *lines):
        for ln in lines:
            print(ln, file=self.out)

    def result(self, key, value):
        k = (self.part + "_" if self.part else "") + key
        self.results[k] = value
        self.say(f"  result {k} = {value}")

    def path(self, name):
        return os.path.join(self.dir, name)


def load_result(root, key):
    p = os.path.join(root, key, "result.json")
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return {"step": key, "parts": {}}


def save_result(root, key, res):
    with open(os.path.join(root, key, "result.json"), "w") as f:
        json.dump(res, f, indent=1)


def write_results_txt(root, key, results):
    """results.txt: every number a step measured on the host side, one
    `key = value` a line (witness limits read them with a regex)."""
    p = os.path.join(root, key, "results.txt")
    old = {}
    if os.path.exists(p):
        for ln in open(p).read().splitlines():
            if " = " in ln:
                k, v = ln.split(" = ", 1)
                old[k] = v
    old.update({k: str(v) for k, v in results.items()})
    with open(p, "w") as f:
        f.write("".join(f"{k} = {v}\n" for k, v in sorted(old.items())))


def readings(root, key):
    p = os.path.join(root, key, "readings.txt")
    out = {}
    if os.path.exists(p):
        for ln in open(p).read().splitlines():
            ln = ln.split("  #", 1)[0]
            if " = " in ln:
                k, v = ln.split(" = ", 1)
                out[k.strip()] = v.strip()
    return out


def expected_files(date, key, part=None):
    st = STEPS[key]
    parts = [part] if part is not None else list(st["parts"])
    out = []
    for p in parts:
        for code, slug, what in st["files"].get(p, []):
            out.append((p, scope_name(date, code, slug, "png"), scope_name(date, code, slug, "csv"),
                        what))
    return out


# ===================================================================== printing

def card_lines(key, part, date):
    st = STEPS[key]
    L = [f"== lab {key}{' ' + part if part else ''}: {st['title']}  (plan: {st['plan']})"]
    if part and st["parts"].get(part):
        L.append(f"   this part: {st['parts'][part]}")

    def block(name, items):
        if items:
            L.append(f"{name}:")
            L.extend(f"  - {x}" for x in items)
    block("OWNER DOES", st["owner"])
    block("PROBE", st["probe"])
    block("SCOPE", st["scope"])
    block("EXPECT", st["expect"])
    block("PASS IF", st["passc"])
    files = expected_files(date, key, part if part else None)
    if files:
        L.append("SAVE (USB stick), exact names:")
        for _, png, csvn, what in files:
            L.append(f"  - {png}  and  {csvn}   ({what}; CSV = one single acquisition)")
    return L


def print_card(ctx):
    ctx.say(*card_lines(ctx.key, ctx.part, ctx.date))
    ctx.say("")


def print_save_prompt(ctx):
    files = expected_files(ctx.date, ctx.key, ctx.part)
    if not files:
        return
    if ctx.sim:
        ctx.say("SIM: the model's waveforms were written as the scope CSVs into "
                f"{ctx.scope_dir} (what the scope should show; not a measurement).")
        return
    ctx.say("", ">>> OWNER: save on the scope now (PNG screenshot + CSV of ONE acquisition):")
    for _, png, csvn, what in files:
        ctx.say(f">>>   {png}", f">>>   {csvn}      ({what})")
    ctx.say(f">>> Then Claude runs:  python3 -m pemu.lab import {ctx.key} /Volumes/<stick>")
    ctx.say(">>> Type the scope's numbers in with:  python3 -m pemu.lab record "
            f"{ctx.key} key=value ... verdict=PASS|FAIL")


# ===================================================================== running tools

def sibling_sw(module):
    """The sw/ folder whose pemu package has `module`, or None."""
    branch, names, env = SIBLINGS.get(module, (None, [], None))
    cands = []
    if env and os.environ.get(env):
        cands.append(os.environ[env])
    cands.append(SW)
    cands += [os.path.join(PARENT, n, "sw") for n in names]
    for c in cands:
        if os.path.exists(os.path.join(c, "pemu", module + ".py")):
            return c
    return None


_HELP = {}


def tool_help(module, args):
    """The --help text of another branch's tool (cached), '' if it cannot run."""
    key = (module, tuple(args))
    if key not in _HELP:
        sw = sibling_sw(module)
        if not sw:
            _HELP[key] = ""
        else:
            p = subprocess.run([sys.executable, "-m", f"pemu.{module}", *args, "--help"], cwd=sw,
                               capture_output=True, text=True, timeout=60)
            _HELP[key] = p.stdout + p.stderr
    return _HELP[key]


def tool_choices(module, sub):
    """The positional choices of a tool's subcommand, from its --help ({a,b,c})."""
    m = re.search(r"\{([\w,-]+)\}", tool_help(module, [sub]))
    return m.group(1).split(",") if m else []


def has_opt(module, sub, opt):
    """True if the tool's subcommand has the option `opt` (exact, not a prefix)."""
    return re.search(rf"(?<![\w-]){re.escape(opt)}(?![\w-])", tool_help(module, [sub])) is not None


def run_tool(ctx, module, args, timeout=None, need=()):
    """Run `python3 -m pemu.<module> args` in the sw/ that has it, its output
    to the terminal and the step log. `need`: words that must appear in the
    tool's help (a feature another branch is still building). Returns
    (status, rc, text); status BLOCKED if the tool or a feature is missing."""
    sw = sibling_sw(module)
    branch = SIBLINGS.get(module, ("?",))[0]
    if not sw:
        ctx.say(f"BLOCKED: pemu.{module} not found. It is on branch `{branch}`: make a worktree "
                f"next to this repo ({', '.join(SIBLINGS[module][1]) or 'this repo'}) or set "
                f"{SIBLINGS[module][2]}.")
        return BLOCKED, None, ""
    for word in need:
        sub = [a for a in args if not a.startswith("-")][:1]
        if word not in tool_help(module, sub):
            ctx.say(f"BLOCKED: pemu.{module} {' '.join(sub)} has no `{word}` yet (branch "
                    f"`{branch}` is still building it). Re-run this step once it lands.")
            return BLOCKED, None, ""
    cmd = [sys.executable, "-m", f"pemu.{module}", *args]
    shown = "python3 -m pemu." + module + " " + " ".join(args)
    commit = git_commit(sw)
    ctx.cmds.append({"cmd": f"cd {_rel(sw)} && {shown}", "commit": commit,
                     "time": time.strftime("%H:%M:%S")})
    ctx.say(f"$ (in {_rel(sw)} @ {(commit or '?')[:12]}) {shown}")
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    p = subprocess.Popen(cmd, cwd=sw, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         env=env)
    lines = []
    t_end = time.time() + timeout if timeout else None
    try:
        import selectors
        sel = selectors.DefaultSelector()
        sel.register(p.stdout, selectors.EVENT_READ)
        while True:
            if t_end and time.time() > t_end:
                ctx.say(f"(stopping after {timeout:g} s: Ctrl-C to the tool)")
                p.send_signal(signal.SIGINT)
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()
                break
            if sel.select(0.5):
                ln = p.stdout.readline()
                if not ln:
                    break
                lines.append(ln)
                ctx.out.write(ln)
            elif p.poll() is not None:
                break
        rest = p.stdout.read()
        if rest:
            lines.append(rest)
            ctx.out.write(rest)
    except KeyboardInterrupt:
        p.send_signal(signal.SIGINT)
        p.wait(10)
    rc = p.wait()
    ctx.say(f"(exit {rc})")
    return (PASS if rc == 0 else FAIL), rc, "".join(lines)


def _rel(path):
    """A path for logs, without the home folder."""
    home = os.path.expanduser("~")
    return path.replace(home, "~")


def board_link(ctx, watch=0, ui=None):
    """A SerialLink to the Basys 3, or to the model with --sim."""
    if ctx.sim:
        from .labsim import sim_link
        return sim_link(watch=watch, ui=ui)
    from .fpga import SerialLink
    link = SerialLink(ctx.args.port)
    return link


def xiao_port(ctx):
    if ctx.args.xiao:
        return ctx.args.xiao
    found = find_usb_serial()
    return found.get("xiao")


def find_usb_serial():
    """{'basys': port, 'xiao': port, 'teensy': port} by USB vendor ID."""
    out = {}
    try:
        from serial.tools import list_ports
        for p in sorted(list_ports.comports(), key=lambda p: p.device):
            vid = getattr(p, "vid", None)
            if vid == 0x2E8A and "xiao" not in out:
                out["xiao"] = p.device
                out["xiao_desc"] = f"{p.manufacturer or ''} {p.product or ''}".strip()
            elif vid == 0x16C0 and "teensy" not in out:
                out["teensy"] = p.device
            elif vid == 0x0403 and p.device[-1:] == "1" and "basys" not in out:
                out["basys"] = p.device
    except ImportError:
        pass
    return out


def run_for(seconds, fn):
    """Run fn() and stop it with a KeyboardInterrupt after `seconds`."""
    def alarm(*_):
        raise KeyboardInterrupt
    old = signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        return fn()
    except KeyboardInterrupt:
        return None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


# ===================================================================== step bodies

def do_check(ctx):
    from .fpga import pemu_board
    ok = True
    usb = {} if ctx.sim else find_usb_serial()
    try:
        link = board_link(ctx)
        chip = pemu_board.Pemu(link)
        chip.check()
    except Exception as e:  # noqa: BLE001 - tell the owner what to try
        ctx.say(f"BOARD NOT FOUND: {e}")
        ctx.say(*MISSING_HELP["basys" if "basys" not in usb else "basys_nobit"])
        link = None
    if link is None:
        cid = ver = hz = 0
    else:
        cid, ver = chip.read(pemu_board.A_ID), chip.read(pemu_board.A_VERSION)
        hz = link.clock_hz()
    ctx.say(f"board: {getattr(link, 'port', '?')}: chip ID {cid:#06x}, version {ver}, "
            f"clock {hz / 1e6 if hz else float('nan'):.3f} MHz")
    ctx.result("chip_id", cid)
    ctx.result("version", ver)
    ctx.result("clock_hz", hz or 0)
    good = cid == 0x5045 and ver == 5 and hz and abs(hz - NOMINAL_HZ) <= NOMINAL_HZ * 1e-4
    ctx.say(("OK" if good else "FAIL") + ": expect ID 0x5045, version 5, 50.000 MHz")
    ok &= bool(good)
    if link is not None:
        link.close()
    if not ctx.sim:
        ctx.say(f"XIAO:   {usb.get('xiao', 'NOT FOUND')}  {usb.get('xiao_desc', '')}")
        if "xiao" not in usb:
            ctx.say(*MISSING_HELP["xiao"])
        ctx.say("        (MicroPython shows 'MicroPython'; a pico-sdk firmware such as "
                "sigrok-pico or eth_pico shows 'Raspberry Pi Pico'.)")
        teensy = usb.get("teensy") or teensy_usb()
        ctx.say(f"Teensy: {teensy or 'not found (fine until step 5)'}")
        if not teensy:
            ctx.say(*MISSING_HELP["teensy"])
        if usb.get("xiao"):
            ctx.say(f"        every XIAO step gets --xiao {usb['xiao']} (never the Teensy's "
                    "usbmodem port)")
    bit = find_bit(ctx.args.bit)
    if bit:
        s = sha256(bit)
        ctx.say(f"bitstream file: {_rel(bit)}  sha256 {s}")
        known = known_sha(bit)
        if known:
            ctx.say(f"  {'matches' if known == s else 'DIFFERS FROM'} the SHA-256 recorded at "
                    f"download (run {LOCK_RUN})")
        with open(os.path.join(ctx.root, "bitstream.json"), "w") as f:
            json.dump({"file": os.path.basename(bit), "sha256": s, "path": _rel(bit),
                       "run": LOCK_RUN if known == s else None}, f, indent=1)
        if ctx.args.load and not ctx.sim:
            st, rc, _ = run_cmd(ctx, ["openFPGALoader", "-b", "basys3", bit])
            ok &= rc == 0
    else:
        ctx.say("bitstream file: NOT FOUND (give --bit, or run `python3 -m pemu.lab fetch`): "
                "witnesses need its SHA-256")
    ctx.say(f"python: {sys.executable} {sys.version.split()[0]}")
    try:
        import serial
        ctx.say(f"pyserial {serial.__version__}")
    except ImportError:
        ctx.say("pyserial MISSING: python3 -m pip install pyserial")
        ok = False
    for tool, why, hint in TOOLS:
        path = shutil.which(tool)
        ctx.say(f"{tool:18s} {path or 'MISSING'}   ({why}{'' if path else '; ' + hint})")
    free = shutil.disk_usage(ctx.root).free / 2**30
    ctx.say(f"disk free: {free:.1f} GiB" + ("  LOW: under 5 GiB" if free < 5 else ""))
    ctx.result("disk_free_gib", round(free, 1))
    for mod in ("audio_shield", "i2c_xiao", "eth_pico", "boardcapture"):
        sw = sibling_sw(mod)
        if not sw:
            ctx.say(f"pemu.{mod:13s} MISSING (branch {SIBLINGS[mod][0]})")
            continue
        miss = []
        if mod == "audio_shield":
            ch = tool_choices(mod, "board")
            miss = [w for w, ok in (("board mclk", "mclk" in ch),
                                    ("board mclk --clkdiv (step C)", has_opt(mod, "board", "--clkdiv")),
                                    ("MIDI synth", "midi" in ch or has_opt(mod, "board", "--midi")),
                                    ("sim --midi", has_opt(mod, "sim", "--midi"))) if not ok]
        ctx.say(f"pemu.{mod:13s} {_rel(sw)} @ {(git_commit(sw) or '?')[:20]}"
                + (f"   still missing: {', '.join(miss)}" if miss else ""))
    art = artifacts_dir()
    for name in ("eth_pico.uf2", "micropython-v1.29.0-SEEED_XIAO_RP2040.uf2", "hands_off.hex"):
        hits = glob.glob(os.path.join(art, "**", name), recursive=True)
        ctx.say(f"{name:42s} {_rel(hits[0]) if hits else 'not downloaded'}")
    return PASS if ok else FAIL


MISSING_HELP = {
    "basys": [">>> OWNER: the Basys 3 is not on USB.",
              ">>>   1. Its power switch (top left, next to the USB socket) must be ON; the red "
              "power LED lights.",
              ">>>   2. Use the micro-USB cable you use at home (it carries data). A charge-only "
              "cable powers the board but no port appears.",
              ">>>   3. Plug it straight into the Mac, not the hub; then try the Mac's other port.",
              ">>>   4. The jumper JP1 (power source) must be on USB."],
    "basys_nobit": [">>> OWNER: the Basys 3 is on USB, but Chronium does not answer.",
                    ">>>   The bitstream is probably not loaded (the board forgets it when "
                    "powered off). Claude runs:  python3 -m pemu.lab check --load",
                    ">>>   If it still fails: press the centre button (reset), then run check again."],
    "xiao": [">>> OWNER: the XIAO is not on USB.",
             ">>>   1. Use the USB-C cable that carries data (not a charge-only one).",
             ">>>   2. Try the Mac's other port, or the hub.",
             ">>>   3. If a drive called RPI-RP2 appeared instead, the XIAO is in its bootloader: "
             "tell Claude (it copies the MicroPython file)."],
    "teensy": [">>>   Teensy (needed from step 5): its micro-USB cable must carry data; try another "
               "port. Its orange LED blinks once wiped."],
}


TOOLS = [
    ("openFPGALoader", "loads the bitstream", "brew install openfpgaloader"),
    ("mpremote", "XIAO MicroPython", "python3 -m pip install mpremote"),
    ("sigrok-cli", "witness decodes (optional: the stand-in decodes locally)", "brew install sigrok-cli"),
    ("tshark", "eth step: FCS and checksums", "brew install wireshark"),
    ("teensy_loader_cli", "loads hands_off.hex (else the 15 s restore)", "brew install teensy_loader_cli"),
    ("gh", "lab fetch", "brew install gh"),
]


def teensy_usb():
    """'Teensy (VID 0x16C0) on USB' if macOS lists one (also in its bootloader)."""
    try:
        out = subprocess.run(["ioreg", "-p", "IOUSB", "-l", "-w0"], capture_output=True,
                             text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return "Teensy (USB VID 0x16C0) on USB, no serial port" if '"idVendor" = 5824' in out else None


def run_cmd(ctx, cmd, timeout=600):
    shown = " ".join(cmd)
    ctx.cmds.append({"cmd": shown, "time": time.strftime("%H:%M:%S")})
    ctx.say(f"$ {shown}")
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    ctx.out.write(p.stdout + p.stderr)
    ctx.say(f"(exit {p.returncode})")
    return (PASS if p.returncode == 0 else FAIL), p.returncode, p.stdout + p.stderr


def artifacts_dir():
    return os.environ.get("PEMU_LAB_ARTIFACTS") or os.path.join(REPO, "evidence", "lab-artifacts")


def find_bit(given):
    if given:
        return given
    if os.environ.get("PEMU_LAB_BIT"):
        return os.environ["PEMU_LAB_BIT"]
    hits = glob.glob(os.path.join(artifacts_dir(), f"bit-{LOCK_RUN}", "**", "*.bit"), recursive=True)
    return hits[0] if hits else None


def known_sha(bit):
    p = os.path.join(artifacts_dir(), f"bit-{LOCK_RUN}", "SHA256")
    if os.path.exists(p) and os.path.abspath(bit).startswith(os.path.dirname(p)):
        return open(p).read().split()[0]
    return None


# ------------------------------------------------------------------ A: grid

def do_grid(ctx):
    if ctx.part == "uart":
        return grid_uart(ctx)
    return grid_contrast(ctx)


def grid_uart(ctx):
    from . import lab, timing
    from .scenarios import UART_TX_PIN
    res = timing.analyse(timing.load_shipped(os.path.join(SW, "programs", "uart_tx.pasm")))
    ctx.say(f"timing tool on uart_tx: {'FLAGGED' if res.flags else 'no decision on data moves a pin write'}")
    ctx.result("uart_tx_flagged", int(bool(res.flags)))
    link = board_link(ctx, watch=1 << UART_TX_PIN)
    hz = link.clock_hz() or NOMINAL_HZ
    div, actual = lab.uart_divider(115200, hz)
    bit_clocks = 8 * (div + 1)
    ctx.result("bit_clocks", bit_clocks)
    ctx.result("baud", round(actual))
    L = lab.Lab(link, ctx.out, hz)
    L.start()
    if ctx.sim:
        r = L.uart_random(115200, frames=40, seed=1)
        link.ser.run(2000)
        from .labsim import pin_edges
        e = pin_edges(link.ser.edges, UART_TX_PIN)
        falls = [t for t, v in e if v == 0]
        t0 = falls[0]
        e = [(t, v) for t, v in e if t >= t0]       # before: the pin set high at setup
        off = [t for t, _ in e if (t - t0) % bit_clocks]
        ctx.say(f"model: {len(e)} edges on JB7; {len(off)} off the {bit_clocks}-clock grid "
                f"({bit_clocks * 20} ns = {bit_clocks / 50:.3f} us)")
        ctx.result("model_edges", len(e))
        ctx.result("model_offgrid_edges", len(off))
        # what the scope shows: 10 us/div, trigger at the first falling edge, one division left
        write_sim_csv(ctx, "A1", "uart-grid-persist",
                      [[(t - t0) * 20e-9 for t, _ in e]], [[v for _, v in e]],
                      -10e-6, 90e-6, 1e-9)
        k = round(86.4e-6 / (bit_clocks * 20e-9))
        near = [t for t, _ in e if t - t0 == k * bit_clocks]
        if near:
            write_sim_csv(ctx, "A2", "uart-grid-zoom", [[(t - t0) * 20e-9 for t, _ in e]],
                          [[v for _, v in e]], 86.4e-6 - 10e-9, 86.4e-6 + 10e-9, 0.05e-9)
        ok = not off and len(e) > 50 and not res.flags
        return PASS if ok else FAIL
    secs = ctx.args.seconds or 150
    ctx.say(f"Running for {secs:g} s (persistence: 2 minutes). Afterwards Chronium keeps sending "
            "the last 128 random bytes in a ring from its packet RAM (still on the grid) until "
            "the next step resets it.")
    r = run_for(secs, lambda: L.uart_random(115200, frames=None, seed=None))
    ctx.say(f"done: the PC refilled random bytes for {secs:g} s; {('%d bytes' % r['count']) if r else 'stopped by the timer'}")
    link.close()
    return RAN


def grid_contrast(ctx):
    from . import fpga, timing
    res = timing.analyse(timing.load_shipped(os.path.join(SW, "programs", "tone.pasm")))
    flags = [f["line"] for f in res.flags]
    ctx.say(f"timing tool on tone: {'FLAGGED at line(s) ' + ', '.join(map(str, flags)) if flags else 'not flagged'}"
            " (the note period is data)")
    ctx.result("tone_flagged", int(bool(flags)))
    link = board_link(ctx, watch=1 << 7)
    ctx.cmds.append({"cmd": "python3 -m pemu.fpga music", "time": time.strftime("%H:%M:%S")})
    rc = fpga.main(["music"], link=link, out=ctx.out)
    if ctx.sim:
        link.ser.run(400_000)                       # 8 ms of the model
        from .labsim import pin_edges
        e = pin_edges(link.ser.edges, 7)
        ctx.say(f"model: {len(e)} edges on JA10 in 8 ms")
        ctx.result("model_edges", len(e))
        return PASS if rc == 0 and flags and len(e) >= 2 else FAIL   # it plays; the flag is the point
    link.close()
    ctx.say("music plays from the packet RAM until the next step resets the chip.")
    return RAN if rc == 0 else FAIL


def write_sim_csv(ctx, code, slug, times, levels, t0, t1, dt):
    """The scope CSV the model predicts: each channel's edges, 1.5 ns rise."""
    from . import scopecsv
    t, chans = None, []
    for tt, lv in zip(times, levels):
        tt0, lv0 = [], []
        for x, v in zip(tt, lv):
            tt0.append(x)
            lv0.append(v)
        start = ([v for x, v in zip(tt0, lv0) if x <= t0] or [1 - lv0[0]])[-1]
        inside = [(x, v) for x, v in zip(tt0, lv0) if t0 < x <= t1]
        tq, vq = scopecsv.square([x for x, _ in inside], [v for _, v in inside], t0, t1, dt,
                                 rise=1.5e-9)
        if not inside:
            vq = [start * 3.3] * len(tq)
        else:
            vq = [start * 3.3 if x < inside[0][0] else y for x, y in zip(tq, vq)]
        t = tq
        chans.append(vq)
    name = scope_name(ctx.date, code, slug, "csv")
    scopecsv.write(os.path.join(ctx.scope_dir, name), t, chans)
    ctx.say(f"sim scope CSV: {name}")


# ------------------------------------------------------------------ B: reflex

REFLEX_HALF = 1013      # the generator's half period in model clocks (not a multiple of anything)


def do_reflex(ctx):
    from . import reflexbench as rb
    from .fpga import pemu_board
    mode = ctx.part
    if ctx.sim:
        def ui(n):
            high = (n // REFLEX_HALF) & 1 == 0
            return 0xF7 | (high << (rb.IN_PIN - 8))
        link = board_link(ctx, watch=1 << rb.OUT_PIN, ui=ui)
    else:
        link = board_link(ctx)
        link.reset()
    chip = pemu_board.Pemu(link)
    rb.run(chip, "none", out=ctx.out)
    rounds, words = 0, 0
    seed = ctx.args.seed if ctx.args.seed is not None else 1
    import random
    rnd = random.Random(seed)
    ctx.say(f"host traffic: mode {mode}, seed {seed}" + ("" if ctx.sim else
            f", {ctx.args.seconds or 30:g} s"))
    if ctx.sim:
        start = link.ser.cycles
        for _ in range(0 if mode == "none" else 2):
            rb.traffic_round(chip, mode, rnd)
            rounds += 1
        if mode == "none":
            link.ser.run(60_000)
        from .labsim import pin_edges
        rises = [t for t, v in pin_edges(link.ser.edges, rb.OUT_PIN) if v == 1 and t > start]
        lat = []
        for r in rises:
            fall = (r // (2 * REFLEX_HALF)) * 2 * REFLEX_HALF + REFLEX_HALF
            if 0 < r - fall < 50:
                lat.append(r - fall)
        hist = {str(k): lat.count(k) for k in sorted(set(lat))}
        ctx.say(f"model: {len(lat)} input falls; OUT rose after (clocks: count) {hist}")
        base = min(lat) if lat else None
        ctx.result("events", len(lat))
        ctx.result("lat_min_clocks", base if base is not None else -1)
        ctx.result("lat_max_clocks", max(lat) if lat else -1)
        ctx.result("rounds", rounds)
        if base is not None:
            # IN is applied from clock `fall` on; the rising edge that first samples it low is
            # the next one, so OUT is high (base - 1) clocks after that edge (3 in
            # formal/lat_reflex.v), and the input's phase spreads it over one clock.
            ctx.result("clocks_after_sampling_edge", base - 1)
            base -= 1
            ctx.say(f"band on a scope (chip only, no board delay): {base * 20}-{(base + 1) * 20} ns"
                    " (the input is sampled once a clock, so its phase spreads one clock)")
            code = {"none": "B1", "hammer": "B2", "imem": "B3"}[mode]
            phase = 7.3e-9
            d = base * 20e-9 + phase
            write_sim_csv(ctx, code, f"reflex-{mode}", [[0.0], [d]], [[0], [1]],
                          -10e-9, 90e-9, 0.1e-9)
        if base is None:
            return FAIL
        want = {base + 1} if mode != "imem" else {base + 1, base + 2}
        ok = lat and set(lat) <= want and (mode == "imem" or len(set(lat)) == 1)
        record_traffic(ctx, mode, seed, rounds, None)
        return PASS if ok else FAIL
    secs = ctx.args.seconds or 30
    t_end = time.time() + secs
    if mode != "none":
        while time.time() < t_end:
            rb.traffic_round(chip, mode, rnd)
            rounds += 1
            if rounds % 50 == 0:
                ctx.say(f"  {rounds} rounds of '{mode}' traffic")
    else:
        time.sleep(secs)
    ctx.say(f"done: {rounds} rounds of '{mode}' traffic in {secs:g} s; the reflex program keeps "
            "running")
    ctx.result("rounds", rounds)
    record_traffic(ctx, mode, seed, rounds, secs)
    link.close()
    return RAN


def record_traffic(ctx, mode, seed, rounds, secs):
    """The host-traffic settings, kept with the step (reflexbench.traffic_round)."""
    p = ctx.path("traffic.json")
    d = json.load(open(p)) if os.path.exists(p) else {}
    d[mode] = {"generator": "pemu.reflexbench.traffic_round", "mode": mode, "seed": seed,
               "rounds": rounds, "seconds": secs,
               "per_round": "256-word packet RAM write burst, 64-word read burst, 64 words into "
                            "engine 0's TX FIFO, X/Y, STATUS, TIME, flags, pin 14, PIN_IN, 16 "
                            "words of engine 1's program memory"
                            + ("; plus 32 x 16 words into engine 0's own program memory "
                               "(unused words 32-47)" if mode == "imem" else ""),
               "never_writes": "engine 0's configuration, CTRL, PIN_OUT or OUT's bit"}
    with open(p, "w") as f:
        json.dump(d, f, indent=1)


# ------------------------------------------------------------------ audio-shield wrappers

def audio_sim(ctx, which):
    st, rc, text = run_tool(ctx, "audio_shield", ["sim"], timeout=600)
    if st == BLOCKED:
        return st
    ok = re.search(rf"^GO\s+{which}\b", text, re.M) is not None
    ctx.result(f"sim_{which}_go", int(ok))
    return PASS if ok else FAIL


def port_args(ctx):
    return ["--port", ctx.args.port] if ctx.args.port else []


def do_amp(ctx):
    if ctx.sim:
        return audio_sim(ctx, "amp")
    st, rc, text = run_tool(ctx, "audio_shield", ["board", "amp", *port_args(ctx)])
    return RAN if st == PASS else st


def do_synth(ctx):
    """The audio-shield branch's MIDI synth: `board midi` (or `board amp --midi`)."""
    if ctx.sim:
        if not has_opt("audio_shield", "sim", "--midi"):
            ctx.say("BLOCKED: audio_shield has no `sim --midi` yet (branch audio-shield).")
            return BLOCKED
        st, rc, text = run_tool(ctx, "audio_shield", ["sim", "--midi"], timeout=900)
        return st
    if "midi" in tool_choices("audio_shield", "board"):
        argv = ["board", "midi"]
    elif has_opt("audio_shield", "board", "--midi"):
        argv = ["board", "amp", "--midi"]
    else:
        ctx.say("BLOCKED: audio_shield has no MIDI mode yet (branch audio-shield).")
        return BLOCKED
    st, rc, text = run_tool(ctx, "audio_shield", [*argv, *port_args(ctx), *(ctx.args.tool_args or [])],
                            timeout=ctx.args.seconds or 300)
    if st == BLOCKED:
        return st
    loads = re.findall(r"(?i)\bload(?:ed|ing)?\b", text)
    ctx.result("program_loads", len(loads))
    return RAN


def do_teensy(ctx):
    hexes = ([ctx.args.hex] if ctx.args.hex else
             glob.glob(os.path.join(artifacts_dir(), "**", "hands_off.hex"), recursive=True))
    hexf = hexes[0] if hexes else None
    loader = shutil.which("teensy_loader_cli")
    if hexf:
        ok, n = check_ihex(hexf)
        ctx.say(f"hands_off.hex: {_rel(hexf)}  sha256 {sha256(hexf)}  Intel HEX "
                f"{'checksums OK' if ok else 'BAD'} ({n} data bytes)")
        if not ok:
            hexf = None
    if not hexf:
        ctx.say("No checked hands_off.hex (the audio-shield CI build): use the 15 s PJRC restore.")
        ctx.say("  Teensy alone on the Mac. HOLD the program button 15 s; release when the LED "
                "flashes fast; it erases the flash and loads Blink (drives only pin 13).")
    elif not loader:
        ctx.say("teensy_loader_cli MISSING (brew install teensy_loader_cli): use the 15 s restore.")
        hexf = None
    elif ctx.sim:
        ctx.say(f"SIM: would run  teensy_loader_cli --mcu=TEENSY40 -w -v {_rel(hexf)}")
    else:
        ctx.say(">>> OWNER: press the Teensy's program button ONCE now (the loader waits for it).")
        st, rc, _ = run_cmd(ctx, ["teensy_loader_cli", "--mcu=TEENSY40", "-w", "-v", hexf], 120)
        if rc:
            ctx.say("loader failed: use the 15 s restore instead.")
    ctx.say("", "FLOAT CHECK (multimeter, Teensy powered, no Basys wires). Type each reading:",
            "  python3 -m pemu.lab record teensy-wipe p23_vcc=3.3 p23_gnd=0.0 p21_vcc=.. p21_gnd=.. "
            "p20_vcc=.. p20_gnd=.. p18_vcc=.. p18_gnd=.. p19_vcc=.. p19_gnd=.. p7_vcc=.. p7_gnd=.. "
            "p8_vcc=.. p8_gnd=.. verdict=PASS|FAIL",
            "  pass: *_vcc about 3.3 V and *_gnd about 0 V; p18/p19 _gnd below 3.0 V; p8 driven: "
            "note it (safe: goes to the input JC2).")
    return RAN


def check_ihex(path):
    n = 0
    try:
        for ln in open(path).read().split():
            if not ln.startswith(":"):
                return False, n
            b = bytes.fromhex(ln[1:])
            if sum(b) & 0xFF or len(b) != b[0] + 5:
                return False, n
            if b[3] == 0:
                n += b[0]
        return n > 0, n
    except ValueError:
        return False, n


def do_shield(ctx):
    part = ctx.part
    if part == "mclk":
        return mclk(ctx, 1)
    if ctx.sim:
        return audio_sim(ctx, "shield")
    if part in ("id", "lineout"):
        sub = part if part in tool_choices("audio_shield", "board") else "shield"
        st, rc, text = run_tool(ctx, "audio_shield", ["board", sub, *port_args(ctx)], timeout=120)
        if st == BLOCKED:
            return st
        m = re.search(r"CHIP_ID\D{0,12}(0x[0-9A-Fa-f]{4})", text)
        if m:
            cid = int(m.group(1), 16)
            ctx.result("chip_id", cid)
            ctx.result("partid", cid >> 8)
            ctx.say(f"CHIP_ID {cid:#06x}: PARTID {cid >> 8:#04x} "
                    f"({'the SGTL5000 answered' if cid >> 8 == 0xA0 else 'NOT 0xA0'})")
        return PASS if rc == 0 else FAIL
    save = ctx.path("cap.json")
    st, rc, text = run_tool(ctx, "audio_shield", ["board", "capture", "--save", save, *port_args(ctx)],
                            timeout=120)
    m = re.search(r"left ([0-9.]+) Hz", text)
    if m:
        ctx.result("rx_left_hz", float(m.group(1)))
        return PASS if abs(float(m.group(1)) - 1000) <= 5 else FAIL
    return FAIL if st != BLOCKED else st


def mclk(ctx, clkdiv):
    """`board mclk` on the audio-shield branch: mclk.pasm alone, 25 MHz (CLKDIV 0)
    or 12.5 MHz (CLKDIV 1) on JB4."""
    if ctx.sim:
        if "mclk" not in tool_choices("audio_shield", "board"):
            ctx.say("BLOCKED: audio_shield has no `board mclk` yet (branch audio-shield).")
            return BLOCKED
        ctx.say("audio_shield has no `sim mclk`: its shield sim checks MCLK (256 edges a frame).")
        return audio_sim(ctx, "shield")
    argv = ["board", "mclk"]
    if has_opt("audio_shield", "board", "--clkdiv"):
        argv += ["--clkdiv", str(clkdiv)]
    elif clkdiv != 1:
        ctx.say("BLOCKED: `board mclk` has no --clkdiv yet: only 12.5 MHz (CLKDIV 1) is available.")
        return BLOCKED
    st, rc, text = run_tool(ctx, "audio_shield", [*argv, *port_args(ctx)], timeout=60,
                            need=("mclk",))
    return RAN if st == PASS else st


def do_clock(ctx):
    return mclk(ctx, 0)


# ------------------------------------------------------------------ XIAO wrappers

def do_i2c(ctx):
    out = ctx.path("evidence")
    if ctx.sim:
        extra = ctx.args.tool_args or []
        st, rc, text = run_tool(ctx, "i2c_xiao", ["sim", "--out", out, *extra], timeout=900)
    else:
        x = xiao_port(ctx)
        if not x:
            ctx.say("No XIAO found (USB VID 0x2E8A): give --xiao /dev/cu.usbmodemXXXX")
            return FAIL
        bit = find_bit(ctx.args.bit)
        st, rc, text = run_tool(ctx, "i2c_xiao", ["board", "--xiao", x, "--out", out,
                                                  *(["--bit", bit] if bit else []),
                                                  *port_args(ctx), *(ctx.args.tool_args or [])],
                                timeout=600)
    if st == BLOCKED:
        return st
    go = re.search(r"(?<![-\w])GO\b", text) is not None and rc == 0
    ctx.result("go", int(go))
    return PASS if go else FAIL


def do_eth(ctx):
    if ctx.part == "flash":
        return eth_flash(ctx)
    out = ctx.path("eth-pico-bench")
    if ctx.sim:
        st, rc, text = run_tool(ctx, "eth_pico", ["sim", out, "--count", "3"], timeout=900)
    else:
        x = xiao_port(ctx)
        before = xiao_counters(ctx, x) if x else None
        st, rc, text = run_tool(ctx, "eth_pico", ["board", out, *port_args(ctx), "--count", "10"],
                                timeout=300)
        after = xiao_counters(ctx, x) if x else None
        if before and after:
            for k in ("rx", "bad_fcs"):
                if k in before and k in after:
                    ctx.result(f"xiao_{k}_delta", after[k] - before[k])
    go = rc == 0 and re.search(r"(?<![-\w])GO\b", text) is not None
    ctx.result("go", int(go))
    return PASS if go else FAIL


def xiao_counters(ctx, port, seconds=4.5):
    """eth_pico prints `eth_pico up ip=... rx=N bad_fcs=M ...` every 2 s."""
    try:
        import serial
        with serial.Serial(port, 115200, timeout=0.5) as s:
            t_end, text = time.time() + seconds, b""
            while time.time() < t_end:
                text += s.read(256)
    except Exception as e:  # noqa: BLE001 - informational
        ctx.say(f"XIAO counters: could not read {port}: {e}")
        return None
    lines = [ln for ln in text.decode(errors="replace").splitlines() if "eth_pico" in ln]
    if not lines:
        ctx.say("XIAO counters: no `eth_pico` line in 4.5 s")
        return None
    ctx.say(f"XIAO: {lines[-1].strip()}")
    return {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)\b", lines[-1])}


def eth_flash(ctx):
    art = artifacts_dir()
    uf2 = (glob.glob(os.path.join(art, "**", "eth_pico.uf2"), recursive=True) or [None])[0]
    if not uf2:
        ctx.say("eth_pico.uf2 not downloaded: run `python3 -m pemu.lab fetch` first.")
        return BLOCKED
    ctx.say(f"eth_pico.uf2 {_rel(uf2)} sha256 {sha256(uf2)}")
    if ctx.sim:
        ctx.say("SIM: would run  mpremote connect $XIAO bootloader; cp eth_pico.uf2 /Volumes/RPI-RP2/")
        return RAN
    x = xiao_port(ctx)
    if not x:
        ctx.say("No XIAO found: give --xiao")
        return FAIL
    run_cmd(ctx, ["mpremote", "connect", x, "bootloader"], 30)
    for _ in range(30):
        if os.path.isdir("/Volumes/RPI-RP2"):
            break
        time.sleep(1)
    else:
        ctx.say("RPI-RP2 did not appear: OWNER, hold BOOT while plugging the XIAO in.")
        return FAIL
    shutil.copy(uf2, "/Volumes/RPI-RP2/")
    ctx.say("copied; the XIAO reboots into eth_pico (blue LED on if init worked).")
    return RAN


# ------------------------------------------------------------------ D: boardcapture wrappers

BOARDCAPTURE = {"ws2812": ("ws2812", "D1", "ws2812-bits", "uo5", 0, 30e-6),
                "uart": ("uart_mbd", "D2", "uart-1m5", "uio7", 0, 20e-6)}


def do_capture(ctx):
    name, code, slug, ch, _, span = BOARDCAPTURE[ctx.key]
    out = ctx.path("captures")
    if ctx.sim:
        st, rc, text = run_tool(ctx, "boardcapture", ["model", name, "--out", out], timeout=300)
        pin = "pin7" if ch == "uio7" else "pin13"
        srs = [os.path.join(out, f) for f in (f"{name}_{pin}.sr", f"{name}.sr")]
        sr = next((f for f in srs if os.path.exists(f)), None)
        if rc == 0 and not sr:
            ctx.say(f"no capture file {srs[0]} from the model")
            return FAIL
        if rc == 0:
            from .sigrok_cli import CHANNELS, read_sr
            samples, rate = read_sr(sr)
            k = CHANNELS.index(ch)
            e, last = [], None
            for i, s in enumerate(samples):
                v = s >> k & 1
                if last is not None and v != last:
                    e.append((i / rate, v))
                last = v
            if e:
                t0 = e[0][0]
                write_sim_csv(ctx, code, slug, [[t - t0 for t, _ in e]], [[v for _, v in e]],
                              -1e-6, span, 1e-9)
        return st
    x = xiao_port(ctx)
    st, rc, text = run_tool(ctx, "boardcapture", ["run", name, "--out", out,
                                                  *(["--xiao", x] if x else []), *port_args(ctx)],
                            timeout=300)
    return st


BODIES = {"check": do_check, "grid": do_grid, "amp": do_amp, "synth": do_synth,
          "teensy-wipe": do_teensy, "shield": do_shield, "reflex": do_reflex, "i2c": do_i2c,
          "eth": do_eth, "clock": do_clock, "ws2812": do_capture, "uart": do_capture}


def run_step(args, key, part):
    st = STEPS[key]
    parts = list(st["parts"])
    if part is None:
        todo = parts
    elif part in st["parts"]:
        todo = [part]
    else:
        raise SystemExit(f"lab {key}: part {part!r} unknown; choose from {', '.join(p for p in parts if p)}")
    worst = PASS
    for p in todo:
        ctx = Ctx(args, key, p)
        print_card(ctx)
        res = load_result(ctx.root, key)
        started = time.strftime("%Y-%m-%d %H:%M:%S")
        ctx.say(f"--- {started}  {'SIM (Python model)' if ctx.sim else 'BOARD'}  "
                f"lab-kit {(git_commit(REPO) or '?')[:12]}")
        try:
            verdict = BODIES[key](ctx)
        except Exception as e:  # noqa: BLE001 - every failure is recorded
            import traceback
            ctx.out.write(traceback.format_exc())
            ctx.say(f"ERROR: {type(e).__name__}: {e}")
            verdict = FAIL
        res["parts"][p or "-"] = {"verdict": verdict, "started": started,
                                  "ended": time.strftime("%Y-%m-%d %H:%M:%S"),
                                  "mode": "sim" if ctx.sim else "board", "commands": ctx.cmds,
                                  "results": ctx.results}
        save_result(ctx.root, key, res)
        write_results_txt(ctx.root, key, ctx.results)
        print_save_prompt(ctx)
        ctx.say(f"=== lab {key}{' ' + p if p else ''}: {verdict}"
                + ("   (host side ran; the scope reading decides: `lab record`)" if verdict == RAN else ""),
                f"    files: {_rel(ctx.dir)}")
        ctx.out.close()
        worst = verdict if RANK[verdict] > RANK[worst] else worst
    return worst


RANK = {PASS: 0, RAN: 1, BLOCKED: 2, FAIL: 3}


# ===================================================================== bookkeeping

def cmd_status(args):
    root = session_root(args.date, args.sim, args.session)
    print(f"session {_rel(root)}  ({'sim' if args.sim else 'board'})")
    for key in ORDER:
        st = STEPS[key]
        res = load_result(root, key)
        rd = readings(root, key)
        cells = []
        for p in st["parts"]:
            r = res["parts"].get(p or "-")
            cells.append(f"{p + ':' if p else ''}{r['verdict'] if r else '-'}")
        scope_dir = os.path.join(root, key, "scope")
        have = set(os.listdir(scope_dir)) if os.path.isdir(scope_dir) else set()
        missing = [n for _, png, csvn, _ in expected_files(args.date, key) for n in (png, csvn)
                   if n not in have]
        wit = os.path.join(root, key, "witness.txt")
        print(f"  {key:12s} {' '.join(cells):40s} "
              f"{'operator ' + rd['verdict'] if 'verdict' in rd else '':16s} "
              f"{'scope files missing: ' + str(len(missing)) if missing else ('scope files: all' if expected_files(args.date, key) else '')}"
              f"{'  witness: ' + open(wit).read().strip() if os.path.exists(wit) else ''}")
    print(f"logs: {_rel(root)}/<step>/log.txt   results: result.json, results.txt, readings.txt")
    return 0


def cmd_record(args):
    root = session_root(args.date, args.sim, args.session)
    os.makedirs(os.path.join(root, args.step), exist_ok=True)
    p = os.path.join(root, args.step, "readings.txt")
    with open(p, "a") as f:
        for kv in args.pairs:
            if "=" not in kv:
                raise SystemExit(f"not key=value: {kv!r}")
            k, v = kv.split("=", 1)
            if k == "verdict" and v.upper() not in ("PASS", "FAIL"):
                raise SystemExit("verdict must be PASS or FAIL")
            f.write(f"{k.strip()} = {v.strip().upper() if k == 'verdict' else v.strip()}"
                    f"  # typed {time.strftime('%H:%M:%S')}\n")
    print(f"recorded {len(args.pairs)} reading(s) in {_rel(p)}")
    return 0


def cmd_import(args):
    root = session_root(args.date, args.sim, args.session)
    dest = os.path.join(root, args.step, "scope")
    os.makedirs(dest, exist_ok=True)
    want = {n for _, png, csvn, _ in expected_files(args.date, args.step) for n in (png, csvn)}
    got = []
    for src in args.dirs:
        for path in glob.glob(os.path.join(src, "**", "*"), recursive=True):
            base = os.path.basename(path)
            if base in want or (base.lower() in {w.lower() for w in want}):
                shutil.copy2(path, os.path.join(dest, base))
                got.append(base)
    missing = sorted(want - set(got) - set(os.listdir(dest)))
    print(f"copied {len(got)}: {', '.join(sorted(got)) or 'none'}")
    if missing:
        print("still missing: " + ", ".join(missing))
    return 0


def cmd_card(args):
    keys = [args.step] if args.step else ORDER
    for k in keys:
        for ln in card_lines(k, None, args.date):
            print(ln)
        print()
    return 0


def cmd_fetch(args):
    """Download the lock bitstream and the XIAO firmware; record their SHA-256."""
    art = artifacts_dir()
    os.makedirs(art, exist_ok=True)
    rc = 0
    for run, names, sub in ((LOCK_RUN, ["pemu_basys3"], f"bit-{LOCK_RUN}"),
                            (FIRMWARE_RUN, ["eth-pico-firmware", "micropython-xiao"], f"fw-{FIRMWARE_RUN}")):
        d = os.path.join(art, sub)
        if glob.glob(os.path.join(d, "**", "*.*"), recursive=True):
            print(f"{sub}: already here")
        else:
            cmd = ["gh", "run", "download", run, "-R", GH_REPO, "-D", d]
            for n in names:
                cmd += ["-n", n]
            p = subprocess.run(cmd, capture_output=True, text=True)
            print(f"{' '.join(cmd)}: exit {p.returncode} {p.stderr.strip()[:200]}")
            rc |= p.returncode
        for f in sorted(glob.glob(os.path.join(d, "**", "*"), recursive=True)):
            if os.path.isfile(f) and not f.endswith(("SHA256", "SHA256SUMS")):
                print(f"  {sha256(f)}  {os.path.relpath(f, art)}")
        sums = glob.glob(os.path.join(d, "**", "SHA256SUMS"), recursive=True)
        for s in sums:
            p = subprocess.run(["shasum", "-a", "256", "-c", os.path.basename(s)],
                               cwd=os.path.dirname(s), capture_output=True, text=True)
            print(f"  SHA256SUMS check ({os.path.relpath(s, art)}): "
                  f"{'OK' if p.returncode == 0 else 'FAILED'}\n    " + p.stdout.strip().replace("\n", "\n    "))
            rc |= p.returncode
        bits = glob.glob(os.path.join(d, "**", "*.bit"), recursive=True)
        if bits:
            with open(os.path.join(d, "SHA256"), "w") as f:
                f.write(sha256(bits[0]) + "  " + os.path.basename(bits[0]) + "\n")
    hexes = glob.glob(os.path.join(art, "**", "hands_off.hex"), recursive=True)
    if not hexes:
        print("hands_off.hex: no CI build yet (branch audio-shield). The Teensy step uses the "
              "15 s restore unless one appears: gh run list -b audio-shield")
    return rc


# ===================================================================== CLI

def build_parser():
    p = argparse.ArgumentParser(prog="python3 -m pemu.lab",
                                description="The lab session, one step at a time "
                                "(private/drafts/plan-lab-session.md).")
    p.add_argument("--sim", action="store_true", help="run against the Python model, no hardware")
    p.add_argument("--date", default=today(), help="session date (default today)")
    p.add_argument("--session", help="session folder (default evidence/lab-<date>[-sim], or "
                   "$PEMU_LAB_DIR/lab-<date>)")
    p.add_argument("--port", default=os.environ.get("PEMU_PORT"), help="Basys 3 serial port")
    p.add_argument("--xiao", default=os.environ.get("PEMU_XIAO"), help="XIAO serial port "
                   "(default: the USB device with VID 0x2E8A)")
    p.add_argument("--bit", help="the loaded .bit (default: the fetched lock bitstream)")
    p.add_argument("--seconds", type=float, help="how long a running step keeps going")
    p.add_argument("--seed", type=int)
    p.add_argument("--quiet", action="store_true", help="log only (tests)")
    sub = p.add_subparsers(dest="cmd", required=True)
    for key in ORDER:
        st = STEPS[key]
        sp = sub.add_parser(key, help=st["title"])
        parts = [x for x in st["parts"] if x]
        if parts:
            sp.add_argument("part", nargs="?", choices=parts, help="default: every part in turn")
        sp.add_argument("--seconds", type=float, default=argparse.SUPPRESS,
                        help="how long a running step keeps going")
        sp.add_argument("--sim", action="store_true", default=argparse.SUPPRESS,
                        help="run against the Python model")
        if key == "check":
            sp.add_argument("--load", action="store_true", help="load the bitstream first "
                            "(openFPGALoader -b basys3)")
        if key == "teensy-wipe":
            sp.add_argument("--hex", help="hands_off.hex (default: the fetched CI build)")
        if key in ("i2c", "synth"):
            sp.add_argument("tool_args", nargs=argparse.REMAINDER,
                            help="passed on to the tool (i2c: --no-hold-check, --khz 50; "
                            "synth: --instrument NAME, --shield)")
    sp = sub.add_parser("status", help="what ran, results, missing scope files")
    sp = sub.add_parser("record", help="type in scope readings: record STEP key=value ...")
    sp.add_argument("step", choices=ORDER)
    sp.add_argument("pairs", nargs="+")
    sp = sub.add_parser("import", help="copy the scope files (exact names) from a folder")
    sp.add_argument("step", choices=ORDER)
    sp.add_argument("dirs", nargs="+")
    sp = sub.add_parser("witness", help="turn a finished step into a test/board/ witness folder")
    sp.add_argument("step", choices=ORDER)
    sp.add_argument("--out", help="default test/board/<date>-scope-<step> (sim: inside the session)")
    sp = sub.add_parser("card", help="print the cards only")
    sp.add_argument("step", nargs="?", choices=ORDER)
    sub.add_parser("fetch", help="download the lock bitstream and the XIAO firmware")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    for attr in ("load", "hex", "tool_args", "part"):
        if not hasattr(args, attr):
            setattr(args, attr, None)
    if args.cmd == "status":
        return cmd_status(args)
    if args.cmd == "record":
        return cmd_record(args)
    if args.cmd == "import":
        return cmd_import(args)
    if args.cmd == "card":
        return cmd_card(args)
    if args.cmd == "fetch":
        return cmd_fetch(args)
    if args.cmd == "witness":
        from .labwitness import make_witness
        return make_witness(args)
    verdict = run_step(args, args.cmd, args.part)
    return {PASS: 0, RAN: 0, BLOCKED: 3, FAIL: 1}[verdict]


if __name__ == "__main__":
    sys.exit(main())
