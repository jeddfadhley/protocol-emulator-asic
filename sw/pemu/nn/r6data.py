"""Round 6 data hunt (R6_DATA.md): real logic-analyser captures beyond
sigrok-dumps 0ad1347 and the official Flipper IRDB, labelled conservatively.

    cd sw
    python3 -I -m pemu.nn.r6data fetch  ROOT          # download every source at its commit (curl, raw files only)
    python3 -I -m pemu.nn.r6data counts ROOT [--json OUT]   # wires and chip windows by source and family

ROOT = build/nn/r6_data: one new directory per source (OWNER__REPO), each
file at its path in the repository. Downloads are data: they are read only
by captures.py (zip / text / binary parsing), never executed or imported.

Labels (decided from the evidence named per source, before any model saw
these files):
  * the capture's own protocol analyzers (Saleae .sal meta.json): Async
    Serial -> NRZ; I2C (SCL, SDA), SPI (Clock, MOSI or else MISO) and PS/2
    (Clock, Data) -> a BUS pair (the clock wire alone is PERIODIC, as for
    sigrok-dumps); an SPI Enable channel -> negative (chip select);
  * channel names stated in the capture or its README (probe tables, pin
    maps), per source below;
  * anything else (custom / unknown analyzers, USB, unnamed channels whose
    role is not stated) is left out.
Negatives (UNKNOWN expected; PERIODIC also right for a wire whose windows
are mostly degenerate): parallel-bus data / address lines, strobes and
handshakes, chip selects, interrupts, resets, GPIO / LED / button lines,
keyboard-matrix lines, power-state lines.
Left out on purpose: protocols outside the families (Morse, DCC, AM2302,
OOK / 433 MHz sensors, I3C, custom one-wire buses), wires too fast for
record.pasm (median interval < 6 clocks at 50 MHz), files that are copies of
sigrok-dumps or of another source, simulated or CTF captures, and captures
whose author states they must not be published.
"""

import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse

import numpy as np

from . import captures as C
from . import sigrok_dumps as S

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_DEFAULT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "build", "nn", "r6_data"))
NMIN, NMAX, K, K_TRAIN = 48, 128, 5, 20
MIN_TICKS = 6                                    # record.pasm loses pulses shorter than this

# Families: data.FAMILIES. "NEG" = negative (no line code). "pair" rules give
# a BUS wire (the data wire, recorded inside its clock's windows) + the clock.
PD_FORK = "public domain (sigrok-dumps README: dumps are released into the public domain; unmerged pull request / fork)"

# name: repo, commit, licence, group (independent author), files (regex on the
# path), rules: analyzers (bool), single [(name regex, family)], pairs
# [(clock regex, data regex)], neg [name regex], evidence (where labels come from)
SOURCES = {
    # ----- sigrok-dumps forks / open pull requests (not in upstream 0ad1347) -----
    "brlumen": dict(repo="brlumen/sigrok-dumps", commit="172f4f6e753de70cc1cbe02a8f3c1c407146827f",
                    licence=PD_FORK, files=r"^uart/ti_lmx9838/.*\.sr$", single=[(r"^(TX|RX)$", "NRZ")],
                    evidence="README: LMX9838 UART command interface, 921600 8n1, probes TX / RX"),
    "adrian-stanea": dict(repo="Adrian-Stanea/sigrok-dumps",
                          commit="7fc86b2d68e65cb5f95c037315df1af5a35cfe50 (spi), c99413beac7c9232e525e842e31aa92871ec224d (i2c)",
                          licence=PD_FORK, files=r"^(spi/ad5592r|i2c/ad5593r)/.*\.sr$",
                          pairs=[(r"^clk$", r"^mosi$"), (r"^scl$", r"^sda$")], neg=[r"^cs$"],
                          evidence="READMEs: sigrok-cli -C 0=cs,1=mosi,2=miso,3=clk (SPI) / 5=sda,6=scl (I2C)"),
    "enkiusz": dict(repo="enkiusz/sigrok-dumps", commit="6c1c2cc45e15b6902433e8c0eea8914ec6375b19", licence=PD_FORK,
                    files=r"^ir/samsung/.*\.sr$", single=[(r"^D[01]$", "PULSE")],
                    evidence="pull request #48 'ir_samsung32: Add CIR signal dumps for a Samsung remote' (pulse-distance code); the one probe with traffic"),
    "kamocat": dict(repo="kamocat/sigrok-dumps",
                    commit="3c488ca3861dfeab948fd427f016cb16a0f08d41 (biss), 12d1a18f034ee1450a86d2bb510882de254fb8c2 (ps2)",
                    licence=PD_FORK, files=r"^(biss/.*(250kHz|1MHz|2MHz)\.sr|ps2/mouse/.*\.sr)$",
                    pairs=[(r"^MA$", r"^SLO$"), (r"^Clock$", r"^Data$")],
                    evidence="biss/README (MA clock, SLO data; the 5 and 10 MHz captures are too fast and left out); ps2 mouse probe names"),
    "jgressmann": dict(repo="jgressmann/sigrok-dumps", commit="372c9c70d85173cc5998298d7abdff83bd3ee39d", licence=PD_FORK,
                       files=r"^sent/.*\.sr$", single=[(r"^D0$", "PULSE")],
                       evidence="sent/README: SENT channel captures (SENT is PULSE, as sigrok-dumps sent/)"),
    "ghecko": dict(repo="ghecko/sigrok-dumps", commit="4913bd090ab3bd53844b0242c5998aff0a13fe14", licence=PD_FORK,
                   files=r"^spi/tpm/.*\.sr$", pairs=[(r"^CLK$", r"^MOSI$")], neg=[r"^CS$"],
                   evidence="pull request #38 'TPM transactions over SPI'; probe names"),
    "gigahawk": dict(repo="Gigahawk/sigrok-dumps", commit="63542fd50a650649b2316a5c96c2aa9f5a7e0812", licence=PD_FORK,
                     files=r"^spi/sdep/.*\.sr$", pairs=[(r"^CLK$", r"^MOSI$")], evidence="probe names (SDEP over SPI)"),
    "lrademacher": dict(repo="lrademacher/sigrok-dumps", commit="26d9454c50524663ccfe3bf2c22d648a2bfdf146", licence=PD_FORK,
                        files=r"^pwm/motor_pwm/.*\.sr$", single=[(r"^/PWM_[UVW]_(HIGH|LOW)$", "PERIODIC")],
                        evidence="pwm/motor_pwm/README: three-phase inverter PWM, captured with a Logic16 clone"),
    "loeriver": dict(repo="loeriver/sigrok-dumps", commit="476caaa3c2cbae77fdaaf8c15ce944c1f8263e41", licence=PD_FORK,
                     files=r"^i2c/(oled|rtc_dallas_ds3231)/.*\.sr$", pairs=[(r"^D0$", r"^D1$")],
                     evidence="READMEs: probe 0 = SCL, 1 = SDA"),
    # ----- GitHub repositories with permissive licences -----
    "scottapotamas": dict(repo="Scottapotamas/embedded-wireless-latency-eval", commit="a4c16a10af1ed971e7e7b7b7a367f38b6bdbd577",
                          licence="MIT", files=r"\.sal$", analyzers=True, neg=[r"^Channel [01]$", r"^IRQ\d$"],
                          evidence="README: Logic 8 captures of trigger / complete GPIO (Channel 0 / 1) and the radios' UART / SPI; analyzers in each .sal"),
    "usb4vc": dict(repo="dekuNukem/USB4VC", commit="2e21505cea8cd3352c86c1616ddd29b4d83967d3", licence="MIT",
                   files=r"\.sal$", analyzers=True,
                   neg=[r"^(ROW[A-Z]|COL[A-Z]|KB_EN|Keyboard Switch Pin \d+)$"],
                   evidence="analyzers in each .sal (PS/2, Async Serial, SPI); keyboard-matrix lines named ROW*/COL*/KB_EN"),
    "levoit": dict(repo="tuct/levoit", commit="1bccef8109a78fe126227f282a2fd2f9611f2543", licence="MIT",
                   files=r"\.sal$", analyzers=True, evidence="README (ESP32 <-> MCU UART); Async Serial analyzers in the .sal"),
    "eventos": dict(repo="nandgate/EventOS", commit="18f2293a44029c69467946c1629ab779b86c0c76", licence="0BSD",
                    files=r"^examples/captures/(?!Morse/).*\.sal$", neg=[r"^Channel \d$"],
                    evidence="readme.md: RTOS examples toggling LEDs / reading buttons, captured on GPIO (Morse left out)"),
    "gustavomurta": dict(repo="Gustavomurta/Arduino_Mega_Programmer", commit="3001f191f9ac8602d4c614bff9eae96510e93c35",
                         licence="MIT", files=r"\.sal$", analyzers=True, skip_analyzers=["USB LS and FS"],
                         neg=[r"^(AD\d|PG\d -[OC]E|ROM -[OC]E.*|ROM A\d+ .*)$"],
                         evidence="channel names (ROM address / -OE / -CE lines of a ROM reader); Async Serial analyzers"),
    "ti-usbpd": dict(repo="TexasInstruments/usb-pd", commit="f0e3dd8238c3534334d433f3b4ecc5229dce00af", licence="BSD-3-Clause",
                     files=r"\.sal$", analyzers=True, neg=[r"(?i)irq$"],
                     evidence="README: I2C host interface + I2C interrupt line; I2C analyzers"),
    "therealdreg": dict(repo="therealdreg/hardware_hacking_es", commit="2cb52df1394769ece55e068aad12622f4ad71ab2", licence="MIT",
                        files=r"\.sal$", analyzers=True, evidence="SPI / Async Serial analyzers (SPI flash, router UART)"),
    "hutscape": dict(repo="hutscape/hutscape.github.io", commit="41a63a5a32bb00635248ca8df77e4ddf33002da8", licence="MIT",
                     files=r"\.sal$", analyzers=True, single=[(r"^WS2818 data", "PWMBIT")],
                     evidence="tutorials 'neopixel-ws2812' / 'pico-neopixel': WS2812 data line (named in the capture); LoRa SPI analyzer"),
    "bm13xx": dict(repo="GPTechinno/bm13xx-hla", commit="50c4ea770d2e4d60984dbed29f5bd8e26bc40a1a", licence="MIT",
                   files=r"\.sal$", analyzers=True, evidence="Async Serial analyzer"),
    "mdfu": dict(repo="MicrochipTech/mdfu-saleae-analyzers", commit="c32db12d912e936b8240f859bfe59a542f5e46ca", licence="Apache-2.0",
                 files=r"\.sal$", analyzers=True, evidence="I2C / Async Serial analyzers"),
    "iolink": dict(repo="HBM/saleae-hla-io-link", commit="5a4f802c7b50d883cd6f4841c7825fd59478e216", licence="MIT",
                   files=r"\.sal$", single=[(r"^Channel 0$", "NRZ")],
                   evidence="README: IO-Link C/Q line decoded with an Async Serial analyzer"),
    "soypat": dict(repo="soypat/saleae", commit="72cbd6ef4f23fc32bf1e96030f9c7ad8c69f4889", licence="MIT",
                   files=r"\.sal$", analyzers=True, neg=[r"^(RST|DIO0)$"], evidence="SPI analyzer; SX1278 RST / DIO0 named"),
    "fw-reference": dict(repo="dfvalen0223/fw-reference", commit="de194d417ec29f205777f1433fa183195c0dfc88", licence="MIT",
                         files=r"\.sal$", analyzers=True, evidence="docs/captures/README: real two-node bench; SPI / Async Serial analyzers"),
    "flipper-spi": dict(repo="jamisonderek/flipper-zero-tutorials", commit="2aeac9189f6e6ad7d9c2d857c40cd1afb43882f9", licence="MIT",
                        files=r"\.sal$", analyzers=True, evidence="gpio/spi_demo/README: W25Q32 read; SPI analyzer"),
    "rc-light": dict(repo="laneboysrc/rc-light-controller", commit="cfa31d3faf5e3074c6d09f49adfda308396bf2f8", licence="MIT",
                     files=r"\.sal$", analyzers=True, single=[(r"^(Steering|Throttle|Aux)$", "PERIODIC")],
                     evidence="i-BUS Async Serial analyzer; RC receiver servo outputs Steering / Throttle / Aux (1-2 ms / 20 ms pulses)"),
    "caesium": dict(repo="markwatson/caesium", commit="ee982bd3114d46a56132e913dd21dbe29ac88b82", licence="MIT",
                    files=r"\.sal$", single=[(r"^Channel [01]$", "PERIODIC")],
                    evidence="data/README: channel 0 = 1 Hz 50 us validation pulse, 1 = GPS PPS"),
    "wheelwriter": dict(repo="tofergregg/IBM-Wheelwriter-Hack", commit="bdc69e74239a50e48cd90688663b09efa68eef22", licence="MIT",
                        files=r"^reverse_engineering/letters/Logic/.*\.csv$", single=[(r"^Channel 7$", "NRZ")],
                        evidence="README: the bus idles high, no clock, a 0 start pulse then 9 bits LSB first at 5.34 us (asynchronous serial); Logic exports of channel 7"),
    "edf": dict(repo="peacefighter1996/Real-Time-Systems-Logic-Analyzer-Data-Analysis",
                commit="cae4c677912674e25327b702e1662acf863c7b58", licence="MIT", files=r"digital\.csv$",
                neg=[r"^Channel \d$"], evidence="repository: logic-analyser traces of EDF task activity on GPIO"),
    "ble-sync": dict(repo="MariusGassmann/ble-time-sync-thesis", commit="738f93ba9e9cc4e358e0a9fcdc6b29220952771d", licence="MIT",
                     files=r"\.csv$", exclude=r"logic_fake", neg=[r"^Channel \d$"],
                     evidence="README: GPIO toggling / simultaneous GPIO button events captured with a logic analyser"),
    "74hc595": dict(repo="Leandruvisk/esp32_idf_74hc595 (+ read_ / write_74HC595_spi_espidf: one identical file)",
                    commit="49a7591f6768b2240bac16d467bb81d10fb99688; 5fbb4e0d7d8c53bd666d56556bb1bcc55e5e3948", licence="MIT",
                    dirs=["Leandruvisk__esp32_idf_74hc595", "Leandruvisk__read_74HC595_spi_espidf"],
                    files=r"\.csv$", pairs=[(r"^(CLK|SCK)$", r"^SER$")], neg=[r"^RCK$"],
                    evidence="channel names: 74HC595 SER (data), CLK / SCK (shift clock), RCK (latch)"),
    "dutchmate": dict(repo="leonahi/DUTchMate", commit="81a3fe83ee63daa18e316bd2059529e345208a51", licence="MIT",
                      files=r"\.csv$", single=[(r"^PICO1_(TX|RX)$", "NRZ")], evidence="README: UART logs; channels PICO1_TX / PICO1_RX"),
    "serialtap": dict(repo="tfindlay-au/SerialTap", commit="7c4703e4ddfeaa9b342372313190e15aab37b4ce",
                      licence="CERN-OHL-P-2.0", files=r"^bench/captures/uart-.*/digital\.csv$",
                      single=[(r"^Channel 2$", "NRZ")], evidence="README: the appliance UART; bench/captures/uart-*"),
    "open-sent": dict(repo="ucandevices/open-sent-c", commit="06086e144587eb6c60ce2906b5ea9764f002372e", licence="MIT",
                      files=r"\.sal$", single=[(r"^Channel 2$", "PULSE")], evidence="repository: SENT decoder; the one channel with traffic"),
    "synwit": dict(repo="Synwit-Co-Ltd/Scripts", commit="200eb122d763e3ebcfeeb47a8957e343f984306d", licence="Apache-2.0",
                   files=r"^pwm_width/.*\.csv$", single=[(r"^[01]$", "PERIODIC")], evidence="directory pwm_width, file 'DSLogic PWM.csv'"),
    "rusty-meter": dict(repo="markusdd/rusty_meter", commit="6bd6b78b5fa063759bcc941ad528fd3c66371bd8", licence="MIT",
                        files=r"^data/victor_serial/.*\.vcd$", single=[(r"^D0$", "NRZ")],
                        evidence="data/victor_serial/raw_tx_data.vcd: the Victor meter's serial TX"),
    "oma68k": dict(repo="Lintaroh/OMA68k", commit="077acb04b60eda86ec7df816e7b86ebebcb7541c", licence="MIT",
                   files=r"\.(dsl|csv)$",
                   neg=[r"^/?(D\d+|A\d+|/?HALT|/?DTACK|R/W|/DS|/?AS|CS|WR|RD|ROM_OE|/?ROM_ACCES+|/ROM_access|/MFP|RAM_ACCES+|/RAM_ACTIVE)$"],
                   evidence="channel names: 68000 / YM2203 data, address, strobe and handshake lines (CPU clock left out)"),
    "scsi-pce": dict(repo="dshadoff/pcengine_scsi_sigrok_protocol_decoder + pcfx-devel/pcfx_scsi_sigrok_protocol_decoder",
                     commit="b8f370f177152e798ea9e87b034dc11df1c3c0d7; 61291a2efddf98a45d430e1ad31869b1a28be892", licence="MIT",
                     dirs=["dshadoff__pcengine_scsi_sigrok_protocol_decoder", "pcfx-devel__pcfx_scsi_sigrok_protocol_decoder"],
                     files=r"\.dsl$", neg=[r"^/?(SCSI_)?(D\d|REQ|ACK|CD|BSY|IO|SEL|MSG|RST)$"],
                     evidence="READMEs: SCSI bus of the PC Engine / PC-FX CD-ROM; DSLogic probe names (one group: same project family)"),
    "pic-icsp": dict(repo="peterfillmore/sigrok-decoders", commit="ff8363c618a6e824a5c17aa60a28117a4211e260", licence="MIT",
                     files=r"\.sr$", pairs=[(r"^PGC$", r"^PGD$")], evidence="PIC12F629 ICSP: PGC (clock) / PGD (data)"),
    "batteryless": dict(repo="amjadmajid/Distributed-Batteryless-Microphone", commit="36f1578ab8fe80a3f9d5e816f2a7f7f72b2fceed",
                        licence="MIT", files=r"^data/(DIS_uptime|duty_cycle_sleeping)/.*\.csv$", neg=[r"^Channel \d$"],
                        evidence="logic-analyser traces of intermittently powered nodes' on / off state"),
    "dp3364s": dict(repo="amonbenson/dp3364s-driver", commit="9d1488f551ab49affbbe7e1592569c29cbefa851", licence="MIT",
                    files=r"\.sal$", neg=[r"^(LAT|OE|R1|G1|B1|A|B|C|D|E)$"],
                    evidence="README: LED-matrix panel lines (latch, output enable, colour data, row address); CLK left out"),
}

# Searched and not used (R6_DATA.md lists the reasons).
NOT_USED = {
    "EmbLinkOs/EmbSIM (Apache-2.0)": "every .sr file is byte-identical to a sigrok-dumps 0ad1347 file",
    "Jaybee-/sigrok-dumps-1 (PD)": "its ps2 mouse capture is byte-identical to kamocat's",
    "Leandruvisk/write_74HC595_spi_espidf (MIT)": "identical to read_74HC595_spi_espidf",
    "nickma82/freezer-esp32-implant (MIT)": "README: raw captures may contain device IDs and are 'never published'",
    "Cirromulus/HK-OneWire-Analyzer (MIT)": "custom Harman Kardon / B&O one-wire bus: no family",
    "Erriez/ErriezOregonTHN128 (MIT)": "433 MHz receiver output (OOK, noise between frames): OTHER",
    "gastmaier/sigrok-dumps i3c (PD)": "I3C: SCL up to 12.5 MHz, too fast; no family",
    "ZIMO-Elektronik, enkiusz avclan, stapelberg scs, fredilarsen / jcallano pjon, jsolla cec, hansfbaier adat, Sebbb 433 MHz (PD)": "protocols outside the families (OTHER)",
    "antonblanchard lpc, I-CAN-hack/flexray-analyzer, robbederks/q8_flexray_dumps": "too fast for record.pasm",
    "Krakonos / waveletboy i2s, harper23 sdcard, BenGardiner seven_segment (PD)": "new files in round-3 FRESH-TEST directories (locked)",
    "Harvie caliper, morri-od spdif, ginkgm udmx (PD)": "copies / re-saves of files already in sigrok-dumps",
    "DCHHV/dchhv.github.io, hashgrem (MIT)": "CTF challenge captures (provenance unknown)",
    "saleae/logic2-automation (Apache-2.0)": "Saleae's test captures (simulated device); used only to check the .sal reader",
    "gin66/FastAccelStepper (MIT)": "generated fixtures (make_fixtures.py)",
    "ruleechen/home-smart, saleae/extension-gyro-L3G4200D, benchuk/SmartHomeDIY, FutureJames, sully81, ewfuentes SDIO, xyphro I3C": "channel roles or protocol not stated / custom",
    "MooglyGuy/unsp, paulvelzeboer/alfa145-kwp71-esp32, ucandevices/SENTToUSB": "decoded exports only (no edges)",
    ".logicdata (Logic 1): luigidifraia, iwanders/OBD9141, mcauser/micropython-ys-irtm, shuckc/pytexalarm, amjadmajid, damienmaguire, madGambol, ...": "no documented format",
}


def src_dirs(name):
    s = SOURCES[name]
    return s.get("dirs") or [s["repo"].split(" ")[0].replace("/", "__")]


def _files(root, name):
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


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _too_fast(cap, c):
    e = cap.edges.get(c, (None, []))[1]
    if len(e) < 3:
        return False
    return float(np.median(np.diff(e[:4000]))) * S.CLK_HZ / cap.rate < MIN_TICKS


def label_file(name, cap):
    """[(kind, family, channels, evidence)] for one capture of a source."""
    s = SOURCES[name]
    names = cap.names
    by = {}
    for c, n in names.items():
        by.setdefault(str(n).strip(), c)
    out, used = [], set()

    def pick(rx):
        return [c for c, n in sorted(names.items()) if re.search(rx, str(n).strip()) and c in cap.edges]

    def add(kind, fam, chans, why):
        if any(c in used for c in chans):
            return
        if fam != "NEG" and any(_too_fast(cap, c) for c in chans):
            return
        used.update(chans)
        out.append((kind, fam, tuple(chans), why))

    if s.get("analyzers"):
        for a, ch in getattr(cap, "roles", None) or []:
            if a in s.get("skip_analyzers", []):
                for c in ch.values():
                    used.add(c)
                continue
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
            else:
                for c in ch.values():
                    used.add(c)                    # a role we do not label: leave the channel out
    for crx, drx in s.get("pairs", []):
        cs, ds = pick(crx), pick(drx)
        if cs and ds:
            add("pair", "BUS", [cs[0], ds[0]], "names")
    for rx, fam in s.get("single", []):
        for c in pick(rx):
            add("single", fam, [c], "names")
    for rx in s.get("neg", []):
        for c in pick(rx):
            add("negative", "NEG", [c], "names")
    return out


def _label_job(args):
    root, name, rel = args
    try:
        cap = C.read(os.path.join(root, rel), max_edges=4000)
    except Exception:                               # unreadable or unsupported: not used
        return []
    return label_file(name, cap)


def catalogue(root=ROOT_DEFAULT, workers=4, names=None):
    """[(source, kind, family, relpath, channels, sha256)] over every source
    (a file whose content repeats an earlier one is dropped)."""
    from concurrent.futures import ProcessPoolExecutor
    seen, todo = {}, []
    for name in SOURCES:
        if names is not None and name not in names:
            continue
        for rel in _files(root, name):
            h = file_hash(os.path.join(root, rel))
            if h in seen:
                continue
            seen[h] = rel
            todo.append((root, name, rel, h))
    with ProcessPoolExecutor(workers) as ex:
        labs = list(ex.map(_label_job, [t[:3] for t in todo]))
    out = []
    for (root_, name, rel, h), lab in zip(todo, labs):
        for kind, fam, chans, why in lab:
            out.append((name, kind, fam, rel, chans, h))
    return out


def file_recordings(root, rel, ents, windows=K, nmin=NMIN):
    """Chip windows of every catalogue entry of one file (the file is read
    once): [(entry, {channel: [words or None], ("n", channel): runs}, rate)]."""
    need = sorted({c for e in ents for c in e[4]})
    cap = C.read(os.path.join(root, rel), max_edges=windows * (NMAX + 2) + 64, chans=need)
    out = []
    for ent in ents:
        kind, chans = ent[1], ent[4]
        recs = C.chip_recordings(cap, "pair" if kind == "pair" else "single", list(chans), NMAX, windows, "auto", nmin)
        out.append((ent, recs, cap.rate))
    return out


def by_file(ents):
    g = collections.OrderedDict()
    for e in ents:
        g.setdefault(e[3], []).append(e)
    return g


def _count_job(args):
    root, rel, ents, windows = args
    try:
        res = file_recordings(root, rel, ents, windows)
    except Exception as e:
        return [(ent, None, repr(e)[:120]) for ent in ents]
    out = []
    for ent, recs, rate in res:
        kind, chans = ent[1], ent[4]
        r = []
        for c in (chans[:1] if kind == "pair" else chans):
            ws = recs.get(c, [])
            r.append((c, recs.get(("n", c), 0), sum(w is not None for w in ws), len(ws)))
        out.append((ent, r, None))
    return out


def counts(root=ROOT_DEFAULT, workers=4, windows=K_TRAIN, ents=None):
    """Wires and chip windows (N_MIN 48, <= `windows` per wire) by source and
    family. A wire counts when it has >= 16 runs (as round 5)."""
    from concurrent.futures import ProcessPoolExecutor
    ents = ents if ents is not None else catalogue(root)
    jobs = [(root, rel, es, windows) for rel, es in by_file(ents).items()]
    with ProcessPoolExecutor(workers) as ex:
        res = [x for r in ex.map(_count_job, jobs) for x in r]
    tab = collections.defaultdict(lambda: collections.Counter())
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


# ----- fetching (raw files at the pinned commit; never executed) -----

def fetch(root=ROOT_DEFAULT, listing=None, names=None):
    """Download the files named in `listing` ({dir: [[repo, commit, path,
    sha256]]}, r6_files.json) into root/dir/path with curl (only the
    directories of the sources `names`, if given); SHA-256 checked."""
    listing = listing or json.load(open(os.path.join(HERE, "r6_files.json")))
    dirs = None if names is None else {d for n in names for d in src_dirs(n)}
    for d, items in listing.items():
        if dirs is not None and d not in dirs:
            continue
        for repo, commit, path, sha in items:
            dst = os.path.join(root, d, path)
            if os.path.exists(dst) and file_hash(dst) == sha:
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            url = f"https://raw.githubusercontent.com/{repo}/{commit}/" + urllib.parse.quote(path)
            subprocess.run(["curl", "-sfL", "-o", dst, url], check=True)
            if file_hash(dst) != sha:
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
