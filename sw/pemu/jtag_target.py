"""Chronium reads the IDCODEs of a real JTAG chain, then checks BYPASS.

    cd sw
    python3 -m pemu.jtag_target --bit pemu_basys3.bit                  # any chain; Blue Pill wiring
    python3 -m pemu.jtag_target --expect 0x3BA00477 --expect 0x16410041
    python3 -m pemu.jtag_target --expect 0x120034E5                    # an ESP32, say

Wiring (docs/board-txrx.md, row JTAG): TCK <- JB1 (Chronium pin 8),
TMS <- JB2 (pin 9), TDI <- JB3 (pin 10), TDO -> JC1 (input pin 9, no
pull-up: add 10 kOhm to 3.3 V), GND <- JB5. The target is powered from its
own USB at 3.3 V logic. On an STM32 hold BOOT0 high and reset, so its own
firmware cannot turn the JTAG pins off. Chronium runs
sw/programs/jtag.pasm (unchanged); the TAP walk is pemu.more.jtag.JtagHost.

Steps (IEEE 1149.1):
  1. five TMS ones (Test-Logic-Reset), then Run-Test/Idle. Every TAP with an
     IDCODE register selects it; a TAP without one selects BYPASS;
  2. shift DR with TDI = 1: each TAP gives a 32-bit IDCODE (LSB 1) or a
     single 0 (BYPASS); the ones that follow mark the end of the chain;
  3. shift IR with 64 ones: every TAP is now in BYPASS, and TDO shows the
     captured IR bits (each IR captures ...01: the two lowest bits 1, 0);
  4. shift DR with a seeded 32-bit pattern: it comes out delayed by exactly
     one bit per TAP.

Exit status 0 = GO (at least one TAP, every IDCODE well formed: LSB 1 and
a JEDEC manufacturer code that is not 0 or 0x7F, the IR capture ends in 01,
the BYPASS delay equals the number of TAPs, and every --expect IDCODE read),
1 = NO-GO. Many "Blue Pills" carry clone chips (CKS32, GD32, APM32) with
other IDCODEs, so the exact values are recorded and judged only with
--expect (a genuine STM32F103: 0x3BA00477 and 0x16410041 or 0x06410041).
"""

import argparse
import asyncio
import random
import sys

from . import devbus, peer
from .host import EngineConfig, ctrl
from .model import A_CTRL
from .more.jtag import RTI, JtagHost
from .scenarios import program
from .xray_cli import BoardBench

TCK, TMS, TDI = 8, 9, 10          # JB1, JB2, JB3 (uo_out[0..2])
TDO_IN = 9                        # JC1 (ui_in[1])
MAX_TAPS = 8
SCAN_CHUNK = 8    # TCK cycles per engine command: no mid-command FIFO wait (see JtagHost)
STM32F103 = (0x3BA00477, 0x16410041)   # Cortex-M3 JTAG-DP; boundary scan (medium density, rev)
DEFAULT_EXPECT = ()                # GO on the IDCODE structure; --expect adds exact checks
JEDEC_NOTE = {0x3BA00477: "ARM Cortex-M3 JTAG-DP r1p1 (STM32F1)", 0x4BA00477: "ARM Cortex-M4 JTAG-DP",
              0x06410041: "STM32F1 medium density boundary scan", 0x16410041: "STM32F1 medium density "
              "boundary scan (rev)", 0x120034E5: "Espressif ESP32"}


def jtag_divider(khz, hz):
    div = min(0xFFFF, max(0, round(hz / (4 * khz * 1e3)) - 1))
    return div, hz / (4 * (div + 1))


def parse_chain(value, nbits):
    """DR bits after Test-Logic-Reset (TDI = 1), LSB first -> [IDCODE or None
    for a BYPASS TAP]; stops at 32 ones (the end of the chain)."""
    bits = [(value >> i) & 1 for i in range(nbits)]
    out, i = [], 0
    while i < nbits:
        if bits[i] == 0:
            out.append(None)
            i += 1
            continue
        if i + 32 > nbits:
            break
        code = sum(b << k for k, b in enumerate(bits[i:i + 32]))
        if code == 0xFFFFFFFF:
            break
        out.append(code)
        i += 32
    return out


def describe(code):
    if code is None:
        return "BYPASS (no IDCODE register)"
    ver, part, mfr = code >> 28, (code >> 12) & 0xFFFF, (code >> 1) & 0x7FF
    return (f"{code:#010x}: version {ver}, part {part:#06x}, JEDEC bank {(mfr >> 7) + 1} "
            f"id {mfr & 0x7F:#04x}" + (f" = {JEDEC_NOTE[code]}" if code in JEDEC_NOTE else ""))


async def session(b, host, log, seed):
    r = {}
    await host.reset()
    n = 32 * MAX_TAPS + 32
    raw = await host.shift_dr((1 << n) - 1, n)
    chain = parse_chain(raw, n)
    r["chain"] = chain
    r["taps"] = len(chain)
    log(f"chain after Test-Logic-Reset: {len(chain)} TAP(s), nearest TDO first")
    for k, c in enumerate(chain):
        log(f"  TAP {k}: {describe(c)}")
    ir = await host.shift_ir((1 << 64) - 1, 64)
    r["ir_capture"] = ir
    r["ir_capture_low2"] = ir & 3
    zeros = [i for i in range(64) if not (ir >> i) & 1]
    est = max(zeros) + 1 if zeros else 0
    r["ir_bits_at_least"] = est
    log(f"IR scan of 64 ones: captured {ir & ((1 << est) - 1):#x} (lowest two bits {ir & 3:02b}; "
        f"the chain's IR is at least {est} bits long)")
    pattern = random.Random(seed).getrandbits(32) | 1
    m = 32 + MAX_TAPS
    got = await host.shift_dr(pattern, m)
    delay = next((d for d in range(MAX_TAPS + 1) if (got >> d) & 0xFFFFFFFF == pattern), None)
    r["bypass_pattern"], r["bypass_out"], r["bypass_delay"] = pattern, got, delay
    log(f"BYPASS: pattern {pattern:#010x} (seed {seed}) came out delayed by "
        f"{delay if delay is not None else 'no whole number of'} bit(s)")
    await host.reset()
    return r


def run(link, out, argv=None, a=None, expect=DEFAULT_EXPECT, khz=1000, seed=None, out_dir=None,
        bitstream=None, tdo=TDO_IN):
    ev = devbus.Evidence("jtag_target", out, argv, out_dir, bitstream,
                         "Chronium reads a real JTAG chain's IDCODEs and checks BYPASS",
                         "a JTAG target board: TCK/TMS/TDI <- JB1-JB3, TDO -> JC1, GND")
    if a is not None:
        peer.record(ev, a, "jtag")
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip)
    div, f = jtag_divider(khz, hz)
    seed = random.randrange(1 << 32) if seed is None else seed
    ev.log(f"Chronium jtag.pasm: TCK pin {TCK} (JB1), TMS {TMS} (JB2), TDI {TDI} (JB3), "
           f"TDO input pin {tdo} (JC1); TCK {f / 1e3:.1f} kHz (CLKDIV {div})")
    cfg = EngineConfig(clkdiv=div, out_base=TMS, out_count=2, side_base=TCK, in_base=tdo,
                       out_right=True, in_right=True, autopull=True, autopush=True)
    b = BoardBench(chip)
    host = JtagHost(b, max_cycles=SCAN_CHUNK)

    async def go():
        await b.write(A_CTRL, 0)
        await b.setup(0, program("jtag"), 0, cfg)
        await b.write(A_CTRL, ctrl(enable=1, restart=1, flush=1))
        return await session(b, host, ev.log, seed)
    try:
        r = asyncio.run(go())
    except (TimeoutError, devbus.BusError, AssertionError) as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result={"go": False, "error": str(e)})
        return 1
    found = [c for c in r["chain"] if c is not None]
    checks = {
        "at least one TAP": r["taps"] >= 1,
        "every IDCODE well formed (LSB 1, JEDEC id not 0 or 0x7F)":
            all(c & 1 and ((c >> 1) & 0x7F) not in (0, 0x7F) for c in found),
        "every --expect IDCODE read (" + (", ".join(f"{e:#010x}" for e in expect) or "none given") + ")":
            all(e in found for e in expect),
        "IR capture ends in 01 (IEEE 1149.1)": r["ir_capture_low2"] == 1,
        "BYPASS delay = number of TAPs": r["bypass_delay"] == r["taps"],
    }
    r.update(checks=checks, expect=list(expect), tck_hz=f, seed=seed, go=all(checks.values()))
    for k, ok in checks.items():
        ev.log(f"  {'ok  ' if ok else 'FAIL'} {k}")
    arm = [c for c in found if (c >> 1) & 0x7FF == 0x23B]
    r["arm_dp"] = [f"{c:#010x}" for c in arm]
    ev.log(f"ARM JTAG-DP in the chain: {', '.join(r['arm_dp']) or 'none'}; known STM32F103 IDs seen: "
           + (", ".join(f"{c:#010x}" for c in found if c in STM32F103 + (0x06410041,)) or "none"))
    ev.limit("IDCODEs read, shown", None, None, "", "recorded: clones differ from the STM32 datasheet",
             ["result", "chain"])
    ev.log(("GO" if r["go"] else "NO-GO") + f": {r['taps']} TAP(s), IDCODEs "
           + ", ".join(f"{c:#010x}" for c in found))
    for e in expect:
        ev.limit(f"IDCODE {e:#010x} read (1 = yes)", 1, 1, "",
                 "--expect (STM32F1: RM0008 debug chapter and ST's BSDL files)",
                 ["result", "expect_found", f"{e:#010x}"])
    r["expect_found"] = {f"{e:#010x}": int(e in found) for e in expect}
    ev.limit("BYPASS delay minus number of TAPs", 0, 0, "bits", "IEEE 1149.1: BYPASS is one flip-flop",
             ["result", "bypass_excess"])
    r["bypass_excess"] = (r["bypass_delay"] - r["taps"]) if r["bypass_delay"] is not None else 99
    ev.limit("IR capture, lowest two bits", 1, 1, "", "IEEE 1149.1: the IR captures ...01",
             ["result", "ir_capture_low2"])
    if a is not None:
        peer.attach_capture(ev, a)
    ev.save(result=r)
    return 0 if r["go"] else 1


def main(argv=None, link=None, out=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.jtag_target", description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--expect", action="append", type=lambda s: int(s, 0),
                   help="an IDCODE that must be in the chain; repeat (genuine STM32F103: "
                        "0x3BA00477, the Cortex-M3 JTAG-DP, and 0x16410041 or 0x06410041, its "
                        "boundary scan TAP; default: none, GO on the structure)")
    p.add_argument("--khz", type=float, default=1000, help="TCK in kHz (default 1000)")
    p.add_argument("--seed", type=int, help="BYPASS pattern seed (default: random, printed)")
    p.add_argument("--tdo", type=int, default=TDO_IN, help="Chronium input pin for TDO (default 9 = JC1)")
    peer.add_args(p, "jtag")
    a = p.parse_args(argv)
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], a,
               tuple(a.expect or DEFAULT_EXPECT), a.khz, a.seed, a.out, a.bit, a.tdo)


if __name__ == "__main__":
    sys.exit(main())
