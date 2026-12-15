"""Round 7 data hunt (R7_DATA.md): more real logic-analyser captures beyond
sigrok-dumps 0ad1347, the official Flipper IRDB and the round-6 sources
(R6_DATA.md), aimed at the weak families (MANCH, ONEWIRE, PWMBIT, PERIODIC)
and at negatives from new sources. A data hunt only: nothing here trains or
evaluates a model (round 7 declares its own rules before any training).

    cd sw
    python3 -s -E -m pemu.nn.r7data fetch  [ROOT]                 # download every used file at its commit (curl), SHA-256 checked
    python3 -s -E -m pemu.nn.r7data counts [ROOT] [--json OUT]    # wires and chip windows by source and family

ROOT = build/nn/r7_data: one new directory per source (OWNER__REPO), each
file at its path in the repository. Downloads are data: they are read only
by captures.py (zip / text / binary parsing), never executed or imported.
(Git LFS files are fetched from media.githubusercontent.com at the same
commit.)

Labels follow R6_DATA.md exactly (the capture's own analyzers, or channel
names / READMEs, per source below); additions for round 7:
  * a Saleae "Manchester" analyzer (any mode, incl. bi-phase mark) -> MANCH;
  * `best_of`: two receivers of one radio link recorded side by side: one
    wire per file, the cleaner of the two (larger 5th-percentile interval),
    and only if that interval is >= `min_p5` seconds (no receiver noise);
  * `copyleft`: the source's licence is GPL / LGPL (clearly licensed, but
    copyleft): stated per source so round 7 can drop them as one group;
  * a wire that is the same recording as another (same edge count, >= 99%
    of the intervals equal within 0.5 us: a re-save, a copy at another
    sample rate, a strobe mirroring another strobe) is dropped, within a
    file and across files.
Left out as in round 6: protocols outside the families, custom or unknown
analyzers, unnamed channels whose role is not stated, wires whose median
interval is under 6 clocks at 50 MHz (labelled wires), simulated / generated
/ CTF captures, files identical to sigrok-dumps 0ad1347, to a round-6 file
or to a locked FRESH file (round3_fresh_files.txt / round4_fresh4_files.txt;
compared by SHA-256 only, the locked files are never read).
"""

import collections
import json
import os
import subprocess
import sys
import urllib.parse

import numpy as np

from . import captures as C
from . import r6data as R6

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_DEFAULT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "build", "nn", "r7_data"))
NMIN, NMAX, K, K_TRAIN = R6.NMIN, R6.NMAX, R6.K, R6.K_TRAIN

# name: repo, commit, licence, copyleft, files (regex on the path), rules as
# R6 (analyzers, single, pairs, neg) + best_of / active_one / per_file, evidence.
SOURCES = {
    # ----- MANCH (Manchester / bi-phase mark) -----
    "usbpd-jimknopf": dict(repo="JimKnopfIoT/Sigrok-USB-PD-CC-line-captures", commit="95d82d9cb989a52b2803ec32f602681a1389f8bd",
                           licence="MIT", files=r"\.sr$", single=[(r"^CC1$", "MANCH")], active_one=(r"^A[01]$", "MANCH", 100),
                           evidence="README: USB PD captures of the CC line (Hantek 4032L, sigrok); 'all the communication was on the CC1 line'; "
                                    "channel CC1, or in the files without names the one channel with traffic (A0 / A1). USB PD = bi-phase mark code"),
    "usbpd-briansune": dict(repo="briansune/USB-PD-Verilog", commit="25d932fed1b86dcce594f0c424bed25569c8b34c", licence="MIT",
                            files=r"^resource/.*\.sal$", analyzers=True,
                            evidence="Saleae Manchester analyzer on channel 0 in each .sal (USB PD BMC captures of a USB-PD FPGA design)"),
    "usbpd-saleae": dict(repo="saleae/hla-usb-pd", commit="32642f70c1dcd6d55e81d148afa78078d4f027f0", licence="MIT",
                         files=r"\.sal$", analyzers=True,
                         evidence="README: USB PD (Biphase Mark Code) HLA; example capture with a Manchester analyzer (bi-phase mark, 300 kbit/s) on the CC signal"),
    "usbpd-lukasz": dict(repo="lukasznowarkiewicz/USB-CC-analyzer-PCB", commit="f5ad152f857262bf11ce6f6206cffe8c88722bec",
                         licence="GPL-3.0", copyleft=True, files=r"\.sal$", analyzers=True,
                         evidence="docs/USB PD negotiation.sal: channel 'USB CC' with a Manchester analyzer"),
    "bep-433": dict(repo="DusterTheFirst/tt07-bep-decode", commit="7a1406469ffcba94d04f1204cea916193393e486", licence="Apache-2.0",
                    files=r"^test/data/.*\.csv$", exclude=r"/hs/(noise|noise_2|start_mangled)\.csv$",
                    best_of=(r"^DIO [01]$", "MANCH", 300e-6),
                    evidence="README / docs/info.md: Manchester decoder of a home thermostat's 433 MHz protocol; Digilent Discovery 3 captures "
                             "of two receivers' outputs (DIO 0 / DIO 1) fed to the decoder in test/test.py; noise / mangled files left out"),
    "mvb": dict(repo="yeckel/sigrok_mvb_samples", commit="9ad6bdc42f5246fd45cd5acd3d4f4f61163ed685", licence="GPL-2.0", copyleft=True,
                files=r"^dumps/mvb/.*\.sr$", single=[(r"^D0$", "MANCH")],
                evidence="dumps/mvb/README: MVB (train bus, IEC 61375, Manchester 1.5 Mbit/s) captured from one differential line"),
    # ----- ONEWIRE -----
    "ds18b20": dict(repo="villeneuve/libsigrokdecode-ds18b20", commit="578059461af94d977233467bfee9ec14814472e9", licence="GPL-3.0",
                    copyleft=True, files=r"^dumps/.*\.sr$", single=[(r"^D0$", "ONEWIRE")],
                    evidence="README: DS18B20 / DS18S20 1-Wire decoder; dumps of an Arduino talking to the sensors, captured on D0 (fx2lafw)"),
    # ----- PWMBIT -----
    "govee": dict(repo="owen282000/govee-tv-backlight-esp32", commit="e88208ca8d6de89778c22a8ef2e66ea34203177e", licence="MIT",
                  files=r"^captures/.*\.sr$", single=[(r"^D0$", "PWMBIT")],
                  evidence="docs/protocol.md: the strip's data line, single wire 800 kHz like a WS2812 (300 / 950 ns high pulses), "
                           "8100-bit frames every 21 ms; raw capture of the original controller on D0 (24 MHz, fx2lafw)"),
    # ALIENTEK's vendor sample sessions (Apache-2.0, ALIENTEK) and the repository author's own capture (MIT)
    "alientek": dict(repo="MichaelMIL/alientek-dl16", commit="292ba79b78e64368c6693e430734d7ea3b1db55a",
                     licence="Apache-2.0 (data/vendor_samples, (c) ALIENTEK) / MIT (data/samples)",
                     files=r"^data/(vendor_samples/.*\.atkdl|samples/capture_hello\.(sr|vcd))$",
                     per_file=[(r"/USB_PD\.atkdl$", dict(single=[(r"^channel 0$", "MANCH")])),
                               (r"/rgb_led_ws2812\.atkdl$", dict(single=[(r"^channel 0$", "PWMBIT")])),
                               (r"/(uart_tx_115200|can_500K)\.atkdl$", dict(single=[(r"^[Cc]hannel 0$", "NRZ")])),
                               (r"/modbus\.atkdl$", dict(single=[(r"^Channel [01]$", "NRZ")])),
                               (r"/eeprom_24c02_i2c\.atkdl$", dict(pairs=[(r"^Channel 7$", r"^Channel 6$")])),
                               (r"/capture_hello\.(sr|vcd)$", dict(single=[(r"^CH02$", "NRZ")])),
                               (r".", dict())],
                     evidence="data/vendor_samples/README.md: real ATK-Logic sample sessions with the signal per channel (USB PD CC, WS2812, "
                              "UART 115200, Modbus RTU TX/RX, I2C SCL 7 / SDA 6, CAN 500k); SPI flash / 10 MHz PWM too fast, SWD / DSI / DHT11 "
                              "outside the families; README: 'atk record --uart 2:115200' (capture_hello, CH02)"),
    # ----- PERIODIC (+ negatives) -----
    "mcs04": dict(repo="saleae/mcs04-analyzer", commit="e6b2e91c45a80636b20ae4db9d46036fcd8a25a0", licence="MIT",
                  files=r"\.sal$", single=[(r"^clk[12]$", "PERIODIC")], neg=[r"^(d[0-3]|sync)$"],
                  evidence="README: analyzer written for Dmitry Grinberg's Intel 4004 Linux machine; sample_data/4004.sal: the 4004's two-phase "
                           "clocks clk1 / clk2, data bus d0-d3 and SYNC (channel names)"),
    "vidgrok": dict(repo="stefanschramm/vidgrok", commit="b01c9d50380399b81597200693874beab0a2fbf9", licence="GPL-3.0", copyleft=True,
                    files=r"^data/.*\.sr$", single=[(r"^D[01]$", "PERIODIC")], neg=[r"^D[234]$"],
                    evidence="file names '..._vsync_0_hsync_1_red_2_green_3_blue4_...' / '..._vsync_0_hsync_1_data_2_...' and README "
                             "(vsync channel 0, hsync channel 1, pixel data 2-4) of home-computer video outputs"),
    # ----- negatives -----
    "mac-se": dict(repo="Frimples/macintosh-se-bus-timing", commit="3d46d9f59f5fc47fdf5b2c8eb84440c7f8d26bd8", licence="MIT",
                   files=r"^captures/.*\.sr$", neg=[r"^(AS|DTACK|DRQ|RW|UDS|LDS|PMCYC|DACK|A\d+)$"],
                   evidence="README: stock Macintosh SE (68000) bus, Kingst LA2016 at 100 MHz; probe names /AS, /DTACK, DRQ, R/W, /UDS, /LDS, "
                            "DACK, A23-A19, A5-A3 (C16M clock left out: too fast)"),
    "grbl": dict(repo="stawel/grbl_output_analyzer", commit="4c457b655db1b2740fb8ef8bcc667ed900710a55", licence="MIT",
                 files=r"\.sr$", neg=[r"^[XY]_(dir|step)$"],
                 evidence="README: logic-analyser capture of grbl's X / Y step and direction outputs to the stepper drivers (OUT left out)"),
    "emotion": dict(repo="SergeyZh/emotion-control-re", commit="524a2d989464aee3ce06a113d8a77c63a4442874", licence="Apache-2.0",
                    files=r"^captures/.*\.sr$", pairs=[(r"^D0$", r"^D1$")], neg=[r"^D3$"],
                    evidence="captures/CAPTURE-GUIDE.en.md: D0 = SCLK, D1 = MOSI, D2 = MISO, D3 = CSn of the PIC <-> CC2500 SPI bus "
                             "(D4 = GDO0 left out: its role changes with the radio's configuration)"),
    # ----- NRZ / BUS -----
    "ccd-jeep": dict(repo="majekw/sigrok-ccd-pd", commit="d5521d72eda78728039e56ce8a22110e8767d74d", licence="GPL-2.0", copyleft=True,
                     files=r"^dumps/Jeep_ZJ_98/.*\.sr$", single=[(r"^0$", "NRZ")],
                     evidence="README / ccd/pd.py: Chrysler CCD bus, asynchronous serial at 7812.5 bit/s, dumps from a Jeep ZJ '98 (one probe); "
                              "the Voyager dumps are analog (not read)"),
    "tuya": dict(repo="jkreucher/sigrok-decoder-tuyamcu", commit="ab335fd9d133d6d0b60cd857c6f5f38ffeb33285", licence="GPL-3.0",
                 copyleft=True, files=r"^dumps/.*\.sr$", single=[(r"^(WiFi Module|Split AC)$", "NRZ")],
                 evidence="README: Tuya MCU serial protocol (UART 9600) between a WiFi module and a split air conditioner; probe names"),
    "adamshal": dict(repo="adamshal/cranium-closed-loop", commit="46066f8ed4611809a1863707529b23358561dab5", licence="MIT",
                     files=r"digital\.csv$", single=[(r"^Channel [01]$", "NRZ")],
                     evidence="PHYSICAL-SETUP.md: Saleae channel 0 = board UART RX, channel 1 = UART TX (115200)"),
    "gardtec": dict(repo="asmirnou/saleae-gardtec", commit="d7a2f8197c0d9a5cb571aaef10923c5b4b70835b", licence="MIT",
                    files=r"\.sal$", analyzers=True, evidence="Async Serial analyzers in each .sal (Gardtec alarm keypad bus)"),
    "jeti": dict(repo="p2l2/JetiExBusSaleaeHLA", commit="f99d72462394b2f7f8e418d3743333595c3af210", licence="MPL-2.0", copyleft=True,
                 files=r"\.sal$", analyzers=True, evidence="Async Serial analyzers in each .sal (Jeti EX Bus)"),
    "crsf": dict(repo="cruwaller/saleae_logic_decoders", commit="91cd65449ddecad1ecbfd3390c769e4af088acff", licence="GPL-3.0",
                 copyleft=True, files=r"\.sal$", analyzers=True, evidence="Async Serial analyzers (Crossfire, 420 kbit/s)"),
    "hla-stream": dict(repo="andreobi/HLA_Stream_Parser", commit="4973c029caf7ec909cac01fa5e79f74539cd097b", licence="MIT",
                       files=r"\.sal$", analyzers=True, evidence="Async Serial analyzer"),
    "g11-battery": dict(repo="sezgynus/g11-battery-protocol-emulation", commit="9576de30b8c4459ff4f387a6ab4f1a49ca02849f", licence="MIT",
                        files=r"Session 1\.sal$", analyzers=True,
                        evidence="Async Serial analyzer (Session 0 is the same capture with a second, conflicting analyzer: left out)"),
    "f-steff": dict(repo="f-steff/ICS_Serial_HighLevelAnalyzer (+ ASCII_ANSI_Terminal_HighLevelAnalyzer)",
                    commit="cf471009bd6afe9bfb123a835158b6dcb8e2bf0a; 66ef2752ab56b56c9f265c834a16d1a90cea78a7", licence="MIT",
                    dirs=["f-steff__ICS_Serial_HighLevelAnalyzer", "f-steff__ASCII_ANSI_Terminal_HighLevelAnalyzer"],
                    repos={"f-steff__ICS_Serial_HighLevelAnalyzer": ("f-steff/ICS_Serial_HighLevelAnalyzer", "cf471009bd6afe9bfb123a835158b6dcb8e2bf0a"),
                           "f-steff__ASCII_ANSI_Terminal_HighLevelAnalyzer": ("f-steff/ASCII_ANSI_Terminal_HighLevelAnalyzer", "66ef2752ab56b56c9f265c834a16d1a90cea78a7")},
                    files=r"\.sal$", analyzers=True, evidence="SPI / Async Serial analyzers in the example captures"),
    "gptechinno-i2c": dict(repo="GPTechinno/lm75a-i2c-hla (+ eeprom-i2c-ihex-hla)",
                           commit="71576bd2745176a77aed2615402335a1f86dbd8b; 04c7a2ff63dffd3dfd31718cd8989b6be40931da", licence="MIT",
                           dirs=["GPTechinno__lm75a-i2c-hla", "GPTechinno__eeprom-i2c-ihex-hla"],
                           repos={"GPTechinno__lm75a-i2c-hla": ("GPTechinno/lm75a-i2c-hla", "71576bd2745176a77aed2615402335a1f86dbd8b"),
                                  "GPTechinno__eeprom-i2c-ihex-hla": ("GPTechinno/eeprom-i2c-ihex-hla", "04c7a2ff63dffd3dfd31718cd8989b6be40931da")},
                           files=r"\.sal$", analyzers=True,
                           evidence="I2C analyzers in the demo captures (same author as round 6's bm13xx: not a new independent author)"),
    "siddacious": dict(repo="siddacious/i2c_transactions_hla", commit="83dcccef54130fbd40dfc1c26276b794409ce9ff", licence="MIT", lfs=True,
                       files=r"^logic_captures/.*\.sal$", analyzers=True,
                       evidence="I2C analyzers in each .sal (AS7341 sensor captures; Git LFS); good_cap2 repeats good_cap's edges"),
    "wuxx-dslogic": dict(repo="wuxx/dslogic", commit="4a7c7eccc08c88a574c927afb4958eb0f42e4605", licence="MIT",
                         files=r"^doc/uart\.dsl$", single=[(r"^2$", "NRZ")],
                         evidence="doc/uart.dsl: a DSLogic UART example, the one channel with traffic (spi.dsl: roles not stated, left out)"),
    "lazysig": dict(repo="MathewRupp/LazySig", commit="c4085171f1db75a64026edc3f19b48056aeb9196", licence="MIT",
                    files=r"^capture\.sr$", pairs=[(r"^CLK$", r"^MOSI$")], neg=[r"^CS$"],
                    evidence="README: SPI / I2C / UART capture tool (sigrok, fx2lafw); capture.sr probe names CLK / MOSI / CS"),
}

# Searched and not used (R7_DATA.md lists the reasons).
NOT_USED = {
    "Knio/pulseview_ir_sirc (GPL-2.0)": "both captures repeat sigrok-dumps ir/sirc edge for edge (re-saved)",
    "hydrabus/st25r3916_decoder_dumps_sigrok (BSD-3-Clause)": "byte-identical to sigrok-dumps nfc/st25r39xx",
    "rudi48/sigrok-gpib (GPL-3.0)": "repeats sigrok-dumps gpib/hp1631d edge for edge",
    "Bender1011001/logic-capture-tools (MIT)": "gyro .sal = Saleae's extension-gyro capture (rejected in round 6); .dsl files generated / = sigrok misc/demo",
    "RedPitaya/RedPitaya rp-api tests-decoder (BSD, directory not covered)": "README: 'taken from sigrok dumps'",
    "robacklin/sigrok, oxrok/oxrok, wannessels/sigrok-logicanalyzer-mcp, sigrok-test forks (GPL-3.0)": "copies of sigrok-dumps / sigrok-test files (may include re-saves of locked FRESH files): not opened",
    "maxbarsukov/itmo (CC BY-NC-SA 4.0)": "a university 1-Wire lab capture, but non-commercial licence",
    "Saleae / DreamSourceLab forum attachments (e.g. demo-1-wire.sal)": "no licence (forum terms); Saleae's own demo captures may be simulated",
    "18971181532/buslens (MIT)": "example VCD generated by its virtual slave (constant timing)",
    "Farisshu/ESP32-Fieldbus-Integration, bobinHong/benchlab-ai, zdxddmx/ai_logic_analyzer, devkgs/saleae_frame_analyzer (MIT)": "analog / decoded / no samplerate / too few edges",
    "gcormier/megadesk (GPL-3.0)": "desk-controller LIN captures (NRZ, not a weak family); channel roles not checked: left for a later round",
    "QuantumLeaps/modern-embedded-programming-course (AGPL-3.0), Super-Simple-Tasker": "GPIO task traces, AGPL-3.0 / unclear: left out",
    "raszpl/sigrok-disk, littleyoda / joao404 DCC, en4rab paxton, lllLDBlll rc_switch, juancgalvez X10rf, pakesson sdq, S-LABc SWI, YonasJ PJON, KerryJB fn_m16p, speters cyrf6936 (GPL / Apache)": "protocols outside the families (FM / MFM disk, DCC, Paxton, OOK, X10, SDQ, SWI, PJON) or roles not stated",
    "tim20190215/Protocol_Decoder (GPL-2.0)": "Infineon TPM / Trust M SPI captures: BUS only (not a weak family); left for a later round",
    "nigel-croft-bluefruit/PulseViewDecoders, BrijModi/STM32-Logic-Analyzer, gb16001/pulseview-biss-c, peter--s/DSO2512G_record": "too few edges / roles not stated / test patterns",
    "mttjcksn/i2s-testalyser (MIT)": "I2S clocks too fast (FS CLK 0.16 us)",
    "efcroasdell/Athena-8-Bit-Computer, kahache7/bitscope-micro-pulseview-proxy (no licence)": "no licence",
    "hutchx86/jhs-ac-protocol, TexhSB/mirage-ac-protocol": "decoded hex only (no edges)",
    "MichaelMIL/alientek-dl16 recordings/*.npz": "the tool's own format, roles not stated",
    ".logicdata (Logic 1): robbederks/q8_flexray_dumps, aperepel PJON, AdrianoKF PPM, mpb27 NMEA, luigidifraia, wizard97/iSkipper, TUDSSL/BFree, ...": "no documented format (as round 6)",
}


def src_dirs(name):
    s = SOURCES[name]
    return s.get("dirs") or [s["repo"].split(" ")[0].replace("/", "__")]


def _files(root, name):
    import re
    s = SOURCES[name]
    out = []
    for d in src_dirs(name):
        base = os.path.join(root, d)
        for r, _, fs in os.walk(base):
            for f in fs:
                rel = os.path.relpath(os.path.join(r, f), base)
                if re.search(s["files"], rel) and not (s.get("exclude") and re.search(s["exclude"], rel)):
                    out.append(os.path.join(d, rel))
    return sorted(out)


def _p5(cap, c):
    e = np.asarray(cap.edges.get(c, (None, []))[1])
    if len(e) < 3:
        return 0.0
    return float(np.percentile(np.diff(e), 5)) / cap.rate


def label_file(name, cap, rel=""):
    """[(kind, family, channels, evidence)] for one capture of a source
    (round 6's rules + the round-7 additions in the module docstring).
    `per_file` [(path regex, rules)]: rules for the matching files only."""
    import re
    s = dict(SOURCES[name])
    for prx, rules in s.get("per_file", []):
        if re.search(prx, rel.replace(os.sep, "/")):
            s.update(rules)
            break
    names = cap.names
    out, used = [], set()

    def pick(rx):
        return [c for c, n in sorted(names.items()) if re.search(rx, str(n).strip()) and c in cap.edges]

    def add(kind, fam, chans, why):
        if any(c in used for c in chans):
            return
        if fam != "NEG" and any(R6._too_fast(cap, c) for c in chans):
            return
        used.update(chans)
        out.append((kind, fam, tuple(chans), why))

    if s.get("analyzers"):
        for a, ch in getattr(cap, "roles", None) or []:
            if a == "Async Serial" and "Input Channel" in ch:
                add("single", "NRZ", [ch["Input Channel"]], "analyzer Async Serial")
            elif a == "I2C" and "SDA" in ch and "SCL" in ch:
                add("pair", "BUS", [ch["SCL"], ch["SDA"]], "analyzer I2C")
            elif a == "SPI" and "Clock" in ch:
                d = ch.get("MOSI", ch.get("MISO"))
                if d is not None and d in cap.edges and len(cap.edges[d][1]) >= 2:
                    add("pair", "BUS", [ch["Clock"], d], "analyzer SPI")
                elif ch.get("MISO") is not None:
                    add("pair", "BUS", [ch["Clock"], ch["MISO"]], "analyzer SPI")
                if "Enable" in ch:
                    add("negative", "NEG", [ch["Enable"]], "analyzer SPI Enable (chip select)")
            elif a and a.startswith("PS/2") and "Clock" in ch and "Data" in ch:
                add("pair", "BUS", [ch["Clock"], ch["Data"]], "analyzer PS/2")
            elif a == "Manchester" and len(ch) == 1:
                add("single", "MANCH", [list(ch.values())[0]], "analyzer Manchester")
            else:
                for c in ch.values():
                    used.add(c)                    # a role we do not label: leave the channel out
    for crx, drx in s.get("pairs", []):
        cs, ds = pick(crx), pick(drx)
        if cs and ds:
            add("pair", "BUS", [cs[0], ds[0]], "names")
    if s.get("active_one"):
        rx, fam, min_edges = s["active_one"]
        act = [c for c in pick(rx) if len(cap.edges[c][1]) >= min_edges]
        if len(act) == 1:
            add("single", fam, act, "names (the one active channel)")
    if s.get("best_of"):
        rx, fam, min_p5 = s["best_of"]
        cand = sorted(pick(rx), key=lambda c: -_p5(cap, c))
        if cand and _p5(cap, cand[0]) >= min_p5:
            add("single", fam, [cand[0]], "names (cleaner receiver)")
    for rx, fam in s.get("single", []):
        for c in pick(rx):
            add("single", fam, [c], "names")
    for rx in s.get("neg", []):
        for c in pick(rx):
            add("negative", "NEG", [c], "names")
    return out


DUP_TOL = 0.5e-6      # seconds: two intervals "equal"
DUP_FRAC = 0.99       # share of equal intervals that makes two wires one recording


def _intervals(cap, c):
    e = np.asarray(cap.edges.get(c, (None, []))[1], dtype=np.float64)
    return np.diff(e) / cap.rate if cap.rate else np.zeros(0)


def same_recording(a, b):
    """Two wires (interval arrays, seconds) are one recording: equal length
    (>= 16) and >= 99% of the intervals equal within 0.5 us (a re-save, a
    copy at another sample rate, or a strobe that mirrors another)."""
    return len(a) == len(b) and len(a) >= 16 and float(np.mean(np.abs(a - b) <= DUP_TOL)) >= DUP_FRAC


def _label_job(args):
    root, name, rel = args
    try:
        cap = C.read(os.path.join(root, rel), max_edges=4000)
    except Exception:                               # unreadable or unsupported: not used
        return [], []
    lab, sig = [], []
    for ent in label_file(name, cap, rel):
        iv = _intervals(cap, ent[2][-1] if ent[0] == "pair" else ent[2][0])
        if any(same_recording(iv, x) for x in sig):  # mirrors a wire already labelled in this file
            continue
        lab.append(ent)
        sig.append(iv)
    return lab, sig


def catalogue(root=ROOT_DEFAULT, workers=4, names=None):
    """[(source, kind, family, relpath, channels, sha256)] over every source.
    Dropped as duplicates: a file whose bytes repeat an earlier file; a wire
    that is the same recording (same_recording) as an earlier wire of the
    same file, or as the same-family wire of an earlier file."""
    from concurrent.futures import ProcessPoolExecutor
    seen, todo = {}, []
    for name in SOURCES:
        if names is not None and name not in names:
            continue
        for rel in _files(root, name):
            h = R6.file_hash(os.path.join(root, rel))
            if h in seen:
                continue
            seen[h] = rel
            todo.append((root, name, rel, h))
    with ProcessPoolExecutor(workers) as ex:
        labs = list(ex.map(_label_job, [t[:3] for t in todo]))
    out, prev = [], collections.defaultdict(list)
    for (root_, name, rel, h), (lab, sig) in zip(todo, labs):
        for (kind, fam, chans, why), iv in zip(lab, sig):
            if any(same_recording(iv, x) for x in prev[fam]):
                continue
            prev[fam].append(iv)
            out.append((name, kind, fam, rel, chans, h))
    return out


def counts(root=ROOT_DEFAULT, workers=4, windows=K_TRAIN, ents=None):
    """Wires (>= 16 runs) and chip windows (N_MIN 48, <= `windows` per wire)
    by source and family, as R6.counts."""
    from concurrent.futures import ProcessPoolExecutor
    ents = ents if ents is not None else catalogue(root, workers)
    jobs = [(root, rel, es, windows) for rel, es in R6.by_file(ents).items()]
    with ProcessPoolExecutor(workers) as ex:
        res = [x for r in ex.map(R6._count_job, jobs) for x in r]
    tab = collections.defaultdict(collections.Counter)
    files = collections.defaultdict(set)
    errors = []
    for ent, r, err in res:
        name, kind, fam, rel, chans, h = ent
        if r is None:
            errors.append((rel, err))
            continue
        lab = "BUS" if kind == "pair" else ("UNKNOWN" if fam == "NEG" else fam)
        for c, n, nw, nall in r:
            if n < 16:
                continue
            files[name].add(rel)
            tab[name][lab + ":wires"] += 1
            tab[name][lab + ":windows"] += nw
    return ents, {k: dict(v) for k, v in tab.items()}, {k: len(v) for k, v in files.items()}, errors


def listing(root=ROOT_DEFAULT, ents=None):
    """{dir: [[repo, commit, path, sha256, size, lfs]]} of every file a
    catalogue entry uses (r7_files.json)."""
    ents = ents if ents is not None else catalogue(root)
    out = collections.defaultdict(list)
    done = set()
    for name, kind, fam, rel, chans, h in ents:
        if rel in done:
            continue
        done.add(rel)
        s = SOURCES[name]
        d, path = rel.split(os.sep, 1)
        repo, commit = s["repos"][d] if "repos" in s else (s["repo"], s["commit"])
        lfs = bool(s.get("lfs"))
        out[d].append([repo, commit, path, h, os.path.getsize(os.path.join(root, rel)), lfs])
    return {d: sorted(v, key=lambda x: x[2]) for d, v in sorted(out.items())}


def fetch(root=ROOT_DEFAULT, listing_=None, names=None):
    """Download the files in r7_files.json into root/dir/path (curl; Git LFS
    files from media.githubusercontent.com); SHA-256 checked."""
    listing_ = listing_ or json.load(open(os.path.join(HERE, "r7_files.json")))
    dirs = None if names is None else {d for n in names for d in src_dirs(n)}
    for d, items in listing_.items():
        if dirs is not None and d not in dirs:
            continue
        for repo, commit, path, sha, size, lfs in items:
            dst = os.path.join(root, d, path)
            if os.path.exists(dst) and R6.file_hash(dst) == sha:
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            host = "https://media.githubusercontent.com/media" if lfs else "https://raw.githubusercontent.com"
            subprocess.run(["curl", "-sfL", "-o", dst, f"{host}/{repo}/{commit}/" + urllib.parse.quote(path)], check=True)
            if R6.file_hash(dst) != sha:
                raise ValueError(f"hash mismatch: {d}/{path}")


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    root = a[0] if a and not a[0].startswith("--") else ROOT_DEFAULT
    if cmd == "fetch":
        fetch(root)
    elif cmd == "counts":
        ents, tab, nf, errs = counts(root)
        print(json.dumps(dict(table=tab, files=nf, errors=errs[:20]), indent=1))
        if "--json" in a:
            json.dump(dict(entries=[list(e[:4]) + [list(e[4]), e[5]] for e in ents], table=tab, files=nf,
                           errors=errs), open(a[a.index("--json") + 1], "w"), indent=0)
    elif cmd == "listing":
        json.dump(listing(root), open(a[a.index("--out") + 1], "w"), indent=0)
