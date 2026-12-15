"""pemu.export_pulseview: a run written as VCD + .sr + .pvs decodes, in
sigrok, to the bytes the program meant to send; the .pvs parses and names
the decoders, options and channels the check used; edge_stamp / record
words from the chip convert to edges that decode the same way.

The round trip reads the exported VCD back and decodes it with sigrok's
decoders (the stand-in, pemu.sigrok). Where sigrok-cli is on PATH (the
sigrok workflow installs it), the same VCD is also decoded by the real
sigrok-cli through libsigrok's own VCD input."""

import asyncio
import os
import shutil
import subprocess

import pytest

from pemu import export_pulseview as ep
from pemu import sigrok
from pemu.sigrok_cli import LINE

# one check per base protocol (and two stacked decoders: usb_packet, onewire_network)
BASES = ["uart_tx", "spi_host", "i2c", "1_wire", "jtag", "mdio", "usb_ls_tx"]
CLI = os.environ.get("SIGROK_CLI") or shutil.which("sigrok-cli")


def used_texts(results, used):
    """(decoder, class, text) of the annotation classes a check reads, in
    (start, end, decoder, class, text) order: sigrok-cli prints annotations
    that start together (an I2C address and its R/W bit, a USB packet and
    its CRC) in another order than the stand-in collects them."""
    out = []
    for ss, es, dec, kind, d in results:
        if kind != "ann":
            continue
        for u in used:
            udec, ucls = u.split("=", 1)
            if udec in ("*", dec) and ucls in ("*", d[0]):
                out.append((ss, es, dec, d[0], d[1][0]))
                break
    return [r[2:] for r in sorted(out)]


def decode_vcd_standin(path, stack, names):
    samples, vnames, rate = ep.vcd_samples(path)
    base = stack[0]
    chans = {k: vnames.index(names[b]) for k, b in base["channels"].items()}
    return sigrok.decode(base["id"], samples, chans, rate, base["options"],
                         [(x["id"], x["options"]) for x in stack[1:]])


def decode_vcd_cli(path, P, A):
    cmd = [CLI, "-I", "vcd", "-i", path, "-P", P, "-A", A,
           "--protocol-decoder-samplenum", "-l", "4"]
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    assert p.returncode == 0, (cmd, p.stderr[-2000:])
    rows = []
    for line in p.stdout.splitlines():
        m = LINE.match(line)
        if m:
            rows.append((int(m.group(1)), int(m.group(2)),
                         m.group(3).rsplit("-", 1)[0], "ann", (m.group(4), [m.group(5)])))
    return rows


@pytest.mark.parametrize("name", BASES)
def test_check_round_trip(name, tmp_path):
    runs = ep.export_check(name, str(tmp_path))
    assert runs
    for base, paths, call in runs:
        assert call["used"], "the check reads some annotation class"
        want = used_texts(call["_results"], call["used"])
        assert want, "the check decoded something"
        stack = ep.stack_from_call(call)
        names = ep.channel_names([stack])
        # 1. the VCD, read back, decodes to what the check asserted
        got = used_texts(decode_vcd_standin(paths["vcd"], stack, names), call["used"])
        assert got == want
        # 2. the .sr holds the same trace under the same names
        from pemu.sigrok_cli import read_sr
        samples, rate = read_sr(paths["sr"])
        assert samples == call["trace"] and rate == int(call["samplerate"])
        # 3. the .pvs names this stack, its options and channels
        check_pvs(paths["pvs"], [stack], names, paths["vcd"])
        # 4. the real sigrok-cli on the VCD, where installed
        if CLI:
            P, A = paths["cli"][0]
            got = used_texts(decode_vcd_cli(paths["vcd"], P, A), call["used"])
            assert got == want, f"sigrok-cli {P}"


def vcd_names(path):
    return [n.split(".")[-1] for n in ep.read_vcd(path)[0]]


def check_pvs(path, stacks, names, vcd):
    sec = ep.read_pvs(path)
    g = sec["General"]
    assert int(g["decode_signals"]) == len(stacks)
    assert g["device_type"] in ("sessionfile", "inputfile")
    assert os.path.isfile(sec["device"]["filename"])
    in_vcd = set(vcd_names(vcd))
    for k, stack in enumerate(stacks):
        s = sec[f"decode_signal{k}"]
        assert int(s["decoders"]) == len(stack)
        assigned = {}
        for c in range(int(s["channels"])):
            assert s[f"channel{c}\\initial_pin_state"] == "2"
            sig = s.get(f"channel{c}\\assigned_signal_name")
            if sig:
                assert sig in in_vcd, f"{sig} is not a channel of the VCD"
                assigned[s[f"channel{c}\\name"]] = sig
        for d, layer in enumerate(stack):
            assert s[f"decoder{d}\\id"] == layer["id"]
            cls = sigrok._load(layer["id"])
            assert int(s[f"decoder{d}\\options"]) == len(layer["options"])
            for i in range(len(layer["options"])):
                key = s[f"decoder{d}\\option{i}\\name"]
                typ = s[f"decoder{d}\\option{i}\\type"]
                raw = ep.qt_unescape(s[f"decoder{d}\\option{i}\\value"])
                assert (typ, raw) == ep.gvariant(layer["options"][key])
            for ch, bit in layer["channels"].items():
                cname = next(c["name"] for c in list(getattr(cls, "channels", ())) +
                             list(getattr(cls, "optional_channels", ())) if c["id"] == ch)
                assert assigned[cname] == names[bit]


def test_qt_bytearray_escapes():
    for data in [b"", b"\0" * 8, bytes(range(256)), b"\x00123abc", b'a"b\\c;d,e=f',
                 b"\x84\xd7\x17\0\0\0\0\0", b"low-speed\0", b"\x01a\x7fF\x00\x30"]:
        assert ep.qt_unescape(ep.qt_bytearray(data)) == data
    # what QSettings writes for 115200 as int64 (Qt 5: \0 then an escaped digit)
    assert ep.qt_bytearray(ep.gvariant(115200)[1]) == r"@ByteArray(\0\xc2\x1\0\0\0\0\0)"


def test_scenario_with_given_decoder(tmp_path):
    from pemu import scenarios as sc
    spec = f"uart:tx={sc.UART_TX_PIN}:baudrate={int(50e6 / sc.UART_CPB)}"
    stack = ep.parse_stack(spec)
    assert stack[0]["options"]["baudrate"] == 1562500
    samples = ep.run_scenario("uart_tx")
    p = ep.export_trace(str(tmp_path), "u", samples, 50e6, [stack])
    names = ep.channel_names([stack])
    assert names[sc.UART_TX_PIN] == "uart_tx"
    r = decode_vcd_standin(p["vcd"], stack, names)
    assert sigrok.texts(r, "tx-data") == ["%02X" % c for c in b"Hi PEMU\r\n"]
    check_pvs(p["pvs"], [stack], names, p["vcd"])


# ----- edge_stamp / record words -----

PIN = 8              # ui_in[0]
BIT = 50             # clocks per UART bit (1 Mbaud at 50 MHz)


def uart_segments(data, idle, invert=False, gap=0):
    """(level, clocks) of 8N1 frames, idle first; `gap` idle clocks between bytes."""
    segs = [(1, idle)]
    for k, byte in enumerate(data):
        bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
        for b in bits:
            segs.append((b, BIT))
        if gap and k < len(data) - 1:
            segs.append((1, gap))
    segs.append((1, 10 ** 9))
    merged = []
    for lv, n in segs:
        lv ^= invert
        if merged and merged[-1][0] == lv:
            merged[-1] = (lv, merged[-1][1] + n)
        else:
            merged.append((lv, n))
    return merged


def record_words(prog, segs, clocks, clkdiv=0, n=200):
    """Run `prog` (edge_stamp*, record) on the model on a signal driven
    into ui_in[0]; return the words its DMA wrote to the packet RAM."""
    from pemu.bench import ModelBench
    from pemu.host import EngineConfig
    from pemu.periph import SquareWave
    from pemu.scenarios import program

    async def go(b):
        b.ui(SquareWave(segs), PIN - 8)
        await b.setup(0, program(prog), 0,
                      EngineConfig(clkdiv=clkdiv, in_base=PIN, autopush=True, push_thresh=16))
        await b.dma(0, 0, n, rx=True)
        await b.start(1)
        await b.run(clocks)
        addr, left = await b.dma_state(0)
        await b.start(0)
        return await b.ram_read(0, n - left)
    return asyncio.run(go(ModelBench()))


DATA = b"PEMU"


def stamp_decode(tmp_path, words, program, level0=None, invert=False, clkdiv=0):
    stack = ep.parse_stack("uart:rx=0:baudrate=%d" % (50e6 / BIT)
                           + (":invert_rx=yes" if invert else ""))
    p, notes = ep.export_stamps(str(tmp_path), program, [words], program, clkdiv=clkdiv,
                                level0=level0, stacks=[stack], names=["sig"])
    samples, names, rate = ep.vcd_samples(p["vcd"])
    assert names == ["sig"] and rate == 50e6 / (clkdiv + 1)
    r = sigrok.decode("uart", samples, {"rx": 0}, rate, stack[0]["options"])
    got = bytes(int(t, 16) for t in sigrok.texts(r, "rx-data"))
    if CLI:
        P, A = p["cli"][0]
        rows = decode_vcd_cli(p["vcd"], P, A)
        assert bytes(int(t, 16) for t in sigrok.texts(rows, "rx-data")) == got
    sec = ep.read_pvs(p["pvs"])
    assert sec["General"]["device_type"] == "inputfile" and sec["device"]["format"] == "vcd"
    assert sec["decode_signal0"]["channel0\\assigned_signal_name"] == "sig"
    return got, samples, notes


def test_edge_stamp_idle_low(tmp_path):
    # edge_stamp stamps a rising edge first, so the line must start low:
    # an inverted (idle-low) UART line
    segs = uart_segments(DATA, 300, invert=True)
    words = record_words("edge_stamp", segs, 300 + 10 * BIT * len(DATA) + 400)
    got, _, notes = stamp_decode(tmp_path, words, "edge_stamp", invert=True)
    assert got == DATA and not notes


def test_edge_stamp_any_min_idle_high(tmp_path):
    segs = uart_segments(DATA, 300)
    words = record_words("edge_stamp_any_min", segs, 300 + 10 * BIT * len(DATA) + 400)
    with pytest.raises(ValueError):
        ep.stamps_to_edges(words, "edge_stamp_any_min")       # the level must be given
    got, _, notes = stamp_decode(tmp_path, words, "edge_stamp_any_min", level0=1)
    assert got == DATA and not notes


def test_record_idle_high(tmp_path):
    segs = uart_segments(DATA, 300)
    words = record_words("record", segs, 300 + 10 * BIT * len(DATA) + 400)
    got, _, notes = stamp_decode(tmp_path, words, "record")
    assert got == DATA and not notes


def frame_starts(samples):
    """Sample numbers of the first falling edge and of every falling edge
    after more than a frame of idle."""
    out, prev, high = [], 1, 0
    for i, v in enumerate(samples):
        if prev and not v and (high > 12 * BIT or not out):
            out.append(i)
        high = high + 1 if v else 0
        prev = v
    return out


def test_record_time_wrap_is_hidden_honestly(tmp_path):
    """A gap of 70,000 clocks between two bytes. At CLKDIV 0 the 16-bit
    TIME wraps inside it: the bytes still decode, but the second frame is
    placed 65,536 ticks early, which the words cannot show (the converter
    says it assumes no gap reached 65,536 ticks). At CLKDIV 1 (40 ns ticks)
    the gap fits and the time is right."""
    gap = 70_000
    segs = uart_segments(b"AB", 300, gap=gap)
    clocks = 300 + 20 * BIT + gap + 400
    true_gap = 10 * BIT + gap                    # start bit to start bit

    words = record_words("record", segs, clocks)
    got, samples, _ = stamp_decode(tmp_path / "d0", words, "record")
    assert got == b"AB"
    s = frame_starts(samples)
    assert s[1] - s[0] == true_gap - ep.TIME_RANGE

    # BIT is even, so CLKDIV 1 keeps every edge on a tick
    words = record_words("record", segs, clocks, clkdiv=1)
    got, samples, _ = stamp_decode(tmp_path / "d1", words, "record", clkdiv=1)
    assert got == b"AB"
    s = frame_starts(samples)
    assert (s[1] - s[0]) * 2 == true_gap


def test_stamps_wrap_notes():
    # edge_stamp: a repeated TIME is a gap of exactly 65,536 ticks (or a multiple)
    start, edges, notes = ep.stamps_to_edges([100, 200, 200, 300], "edge_stamp")
    assert start == 0
    assert [t for t, _ in edges] == [100, 200, 200 + 65536, 300 + 65536]
    assert [lv for _, lv in edges] == [1, 0, 1, 0]
    assert len(notes) == 1 and notes[0][0] == 2
    # a gap below the program's minimum: a wrap or a missed edge
    _, _, notes = ep.stamps_to_edges([100, 101], "edge_stamp")
    assert len(notes) == 1 and "missed" in notes[0][1]
    # TIME wraps between stamps: 65530 -> 10 is 16 ticks later
    _, edges, notes = ep.stamps_to_edges([65530, 10], "edge_stamp")
    assert [t for t, _ in edges] == [65530, 65546] and not notes


def test_rtl_vcd_sampling(tmp_path):
    """rtl_trace on a small VCD shaped like test/tb.v's dump."""
    vcd = tmp_path / "tb.vcd"
    lines = ["$timescale 1ps $end", "$scope module tb $end",
             "$var reg 1 ! clk $end", "$var wire 8 \" uo_out [7:0] $end",
             "$var wire 8 # uio_out [7:0] $end", "$var wire 8 $ uio_oe [7:0] $end",
             "$var reg 8 % uio_in [7:0] $end", "$var reg 8 & ui_in [7:0] $end",
             "$scope module user_project $end", "$var wire 8 ' uo_out [7:0] $end",
             "$upscope $end", "$upscope $end", "$enddefinitions $end",
             "#0", "$dumpvars", "0!", "bx \"", "b0 #", "b1 $", "b11111111 %", "b0 &",
             "b1010 '", "$end"]
    uo = [0, 0x10, 0x10, 0, 0x10]
    for k in range(5):
        t = k * 20000
        lines += [f"#{t + 10000}", "1!", f"b{uo[k]:b} \"", f"b{k & 1:b} #"]
        lines += [f"#{t + 20000}", "0!"]
    vcd.write_text("\n".join(lines) + "\n")
    samples, rate = ep.rtl_trace(str(vcd))
    assert rate == pytest.approx(50e6)
    assert [(s >> 12) & 1 for s in samples] == [0, 1, 1, 0, 1]          # uo_out[4]
    assert [s & 0xFF for s in samples] == [0xFE, 0xFF, 0xFE, 0xFF, 0xFE]  # uio0 driven
    assert [(s >> 16) & 0xFF for s in samples] == [0] * 5


@pytest.mark.skipif(not os.environ.get("PEMU_RTL_VCD"),
                    reason="needs an RTL waveform: cd test; make FST=-vcd "
                           "COCOTB_TEST_FILTER='test_uart_tx$'; PEMU_RTL_VCD=../test/tb.fst")
def test_rtl_uart_tx(tmp_path):
    """The RTL test's own waveform (Icarus, test/tb.v), exported and
    decoded: the bytes the uart_tx scenario sends."""
    from pemu import scenarios as sc
    samples, rate = ep.rtl_trace(os.environ["PEMU_RTL_VCD"])
    assert rate == pytest.approx(50e6)
    stack = ep.parse_stack(f"uart:tx=uo4:baudrate={int(50e6 / sc.UART_CPB)}")
    p = ep.export_trace(str(tmp_path), "rtl", samples, rate, [stack])
    names = ep.channel_names([stack])
    r = decode_vcd_standin(p["vcd"], stack, names)
    assert sigrok.texts(r, "tx-data") == ["%02X" % c for c in b"Hi PEMU\r\n"]
    assert not [x for x in r if x[3] == "ann" and "warn" in x[4][0]]
    if CLI:
        rows = decode_vcd_cli(p["vcd"], *p["cli"][0])
        assert sigrok.texts(rows, "tx-data") == ["%02X" % c for c in b"Hi PEMU\r\n"]


def test_sigrok_cli_present_when_required():
    if os.environ.get("PEMU_REQUIRE_SIGROK_CLI"):
        assert CLI, "sigrok-cli not found"
