"""Chronium reads the debug port of a real microcontroller over SWD.

    cd sw
    python3 -m pemu.swd_target --bit pemu_basys3.bit              # STM32F103 "Blue Pill"
    python3 -m pemu.swd_target --expect 0x1BA01477                # also judge the exact DPIDR
    python3 -m pemu.swd_rp2040 --bit pemu_basys3.bit              # RP2040, multidrop
    python3 -m pemu.swd_target --target rp2040 --khz 250 --no-mem

Wiring (docs/board-txrx.md, row SWD): target SWCLK <- JA8 (Chronium pin 5),
SWDIO <-> JA7 (Chronium pin 4), GND <- JA5 (Blue Pill: the 4-pin SWD
header DIO, CLK, GND; 3.3 V not connected, the board runs from its own USB).
Chronium runs sw/programs/swd.pasm (unchanged); this host code builds every
packet.

--target stm32 (default; any SWJ-DP, single drop): JTAG-to-SWD select
(line reset, 0xE79E, line reset), read DPIDR, then (unless --no-mem) power
up the debug domain, read the MEM-AP IDR and the word DBGMCU_IDCODE at
0xE0042000 (RM0008 section 31.6.1: DEV_ID [11:0] = 0x410 for the
medium-density STM32F103, REV_ID [31:16]). Many "Blue Pills" carry clones
(CKS32, GD32, APM32) with other IDs: the GO is the ARM DP structure, and
what was read is recorded; --expect / --expect-devid judge exact values.

--target rp2040 (multidrop):
  1. SWD-to-dormant, dormant-to-SWD (selection alert + activation code
     0x1A), line reset, TARGETSEL 0x01002927 (core 0; RP2040 datasheet
     section 2.3.4), then read DPIDR;
  2. read TARGETID (DP bank 2) and DLPIDR (DP bank 3);
  3. control: the same wake-up with a TARGETSEL no RP2040 DP has
     (instance 7): the DPIDR read must get no answer;
  4. core 1 (TARGETSEL 0x11002927): DPIDR again;
  5. (stretch, --no-mem skips) core 0 again: power-up request in CTRL/STAT,
     MEM-AP IDR, CSW 32-bit, read the bootrom word at 0x00000010.

Expected values and where they come from:
  - TARGETSEL / TARGETID 0x01002927 (core 0), 0x11002927 (core 1): RP2040
    datasheet section 2.3.4 (Debug), SW-DP multidrop.
  - DPIDR: the ARM-defined fields (ADIv5.2 B2.2.5): DESIGNER 0x23B (ARM),
    VERSION 2 (DPv2, the version that has multidrop), RAO bit 1. The exact
    value 0x0BC12477 is what OpenOCD reports for every RP2040; the RP2040
    datasheet does not print it, so it is shown, not judged.
  - bootrom word 0x10: 'M', 'u', 0x01 and the bootrom version byte (RP2040
    datasheet section 2.8, Bootrom contents; pico-sdk rp2040_rom_version()
    reads the byte at 0x13): low 24 bits 0x01754D.

Exit status 0 = GO, 1 = NO-GO. stm32: DPIDR has the ARM structure (RAO 1,
DESIGNER 0x23B), and unless --no-mem the MEM-AP read DBGMCU_IDCODE with a
non-zero DEV_ID. rp2040: core 0 and core 1 DPs answered after TARGETSEL with
ARM DPv2 DPIDRs, TARGETID[27:0] = 0x1002927, the control got no answer, and,
unless --no-mem, the bootrom magic read back. --expect adds an exact check.
"""

import argparse
import asyncio
import sys

from . import devbus, peer
from .host import EngineConfig, ctrl
from .model import A_CTRL, A_PIN_CLR, A_PIN_OE, A_PIN_SET
from .scenarios import program
from .swdhost import SwdError, SwdHost, dpidr_fields
from .xray_cli import BoardBench

SWDIO, SWCLK = 4, 5               # JA7, JA8
CORE0, CORE1, RESCUE = 0x01002927, 0x11002927, 0xF1002927
NOBODY = 0x71002927               # instance 7: no RP2040 DP has it
DPIDR_OPENOCD = 0x0BC12477
ARM_DESIGNER = 0x23B
TARGETID_RP2040 = 0x01002927
BOOTROM_MAGIC = 0x01754D          # 'M' 'u' 0x01 at 0x10..0x12
CSW_WORD = 0x23000002             # 32-bit accesses, no auto-increment, master type debug
DBGMCU_IDCODE = 0xE0042000        # STM32F1 (RM0008 31.6.1)
STM32_DEV = {0x410: "STM32F10x medium density (F103C8/CB)", 0x412: "low density",
             0x414: "high density", 0x418: "connectivity line", 0x420: "value line",
             0x430: "XL density"}


def swd_divider(khz, hz):
    """swd.pasm: 4 ticks per SWCLK cycle."""
    div = min(0xFFFF, max(0, round(hz / (4 * khz * 1e3)) - 1))
    return div, hz / (4 * (div + 1))


async def setup(b, swdio, swclk, div):
    cfg = EngineConfig(clkdiv=div, out_base=swdio, set_base=swdio, in_base=swdio, set_count=1,
                       side_base=swclk, out_right=True, in_right=True,
                       autopull=True, autopush=True)
    await b.write(A_CTRL, 0)
    await b.write(A_PIN_CLR, 1 << swclk)
    await b.write(A_PIN_SET, 1 << swdio)
    await b.write(A_PIN_OE, 1 << swclk)            # SWCLK driven; SWDIO by the program
    await b.setup(0, program("swd"), 0, cfg)
    await b.write(A_CTRL, ctrl(enable=1, restart=1, flush=1))


async def session(b, host, log, mem=True):
    r = {"steps": []}

    async def connect(name, sel):
        try:
            v = await host.connect_multidrop(sel)
            log(f"{name}: TARGETSEL {sel:#010x}, DPIDR {v:#010x}")
            r["steps"].append({"step": name, "targetsel": sel, "dpidr": v, "answered": True})
            return v
        except SwdError as e:
            log(f"{name}: TARGETSEL {sel:#010x}, DPIDR read: {e}")
            r["steps"].append({"step": name, "targetsel": sel, "answered": False, "error": str(e)})
            return None

    v = await connect("core 0", CORE0)
    r["dpidr_core0"] = v
    if v is None:
        return r
    f = dpidr_fields(v)
    r["dpidr_fields"] = f
    log(f"DPIDR fields: designer {f['designer']:#05x} ({'ARM' if f['designer'] == ARM_DESIGNER else 'not ARM'}), "
        f"version {f['version']} (DPv{f['version']}), MIN {f['min']}, PARTNO {f['partno']:#04x}, "
        f"revision {f['revision']}; {'equals' if v == DPIDR_OPENOCD else 'differs from'} "
        f"0x0BC12477 (OpenOCD's RP2040 value)")
    try:
        r["targetid"] = await host.dp_read_bank(0x4, 2)
        r["dlpidr"] = await host.dp_read_bank(0x4, 3)
        log(f"TARGETID {r['targetid']:#010x}, DLPIDR {r['dlpidr']:#010x} "
            f"(instance {r['dlpidr'] >> 28})")
    except SwdError as e:
        log(f"TARGETID/DLPIDR read: {e}")
    r["control"] = await connect("control (no such DP)", NOBODY)
    r["dpidr_core1"] = await connect("core 1", CORE1)
    if mem:
        v0 = await connect("core 0 again", CORE0)
        if v0 is not None:
            try:
                await host.dp_write(0x4, 0x50000000)            # CSYSPWRUPREQ | CDBGPWRUPREQ
                st = 0
                for _ in range(20):
                    st = await host.dp_read(0x4)
                    if st & 0xA0000000 == 0xA0000000:
                        break
                r["ctrl_stat"] = st
                await host.dp_write(0x8, 0xF0)                  # AP 0, bank 0xF
                await host.read(1, 0xC)
                r["ap_idr"] = await host.dp_read(0xC)
                await host.dp_write(0x8, 0x00)
                await host.write(1, 0x0, CSW_WORD)
                r["bootrom_0x10"] = await host.mem_read(0x10)
                w = r["bootrom_0x10"]
                log(f"CTRL/STAT {st:#010x}; AP IDR {r['ap_idr']:#010x}; word at 0x00000010 = "
                    f"{w:#010x} ('{chr(w & 0xFF)}' '{chr(w >> 8 & 0xFF)}' {w >> 16 & 0xFF:#04x}, "
                    f"bootrom version {w >> 24})")
            except SwdError as e:
                log(f"memory read: {e}")
                r["mem_error"] = str(e)
    return r


async def session_stm32(b, host, log, mem=True):
    r = {}
    await host.jtag_to_swd()
    try:
        v = await host.dp_read(0x0)
    except SwdError as e:
        log(f"DPIDR read after the JTAG-to-SWD select: {e}")
        r["error"] = str(e)
        return r
    r["dpidr"] = v
    f = r["dpidr_fields"] = dpidr_fields(v)
    log(f"DPIDR {v:#010x}: designer {f['designer']:#05x} "
        f"({'ARM' if f['designer'] == ARM_DESIGNER else 'not ARM'}), version {f['version']}, "
        f"PARTNO {f['partno']:#04x}, revision {f['revision']}")
    if mem:
        try:
            await host.dp_write(0x4, 0x50000000)
            st = 0
            for _ in range(20):
                st = await host.dp_read(0x4)
                if st & 0xA0000000 == 0xA0000000:
                    break
            r["ctrl_stat"] = st
            await host.dp_write(0x8, 0xF0)
            await host.read(1, 0xC)
            r["ap_idr"] = await host.dp_read(0xC)
            await host.dp_write(0x8, 0x00)
            await host.write(1, 0x0, CSW_WORD)
            w = r["dbgmcu_idcode"] = await host.mem_read(DBGMCU_IDCODE)
            r["dev_id"], r["rev_id"] = w & 0xFFF, w >> 16
            log(f"CTRL/STAT {st:#010x}; AP IDR {r['ap_idr']:#010x}; DBGMCU_IDCODE {w:#010x}: "
                f"DEV_ID {w & 0xFFF:#05x} ({STM32_DEV.get(w & 0xFFF, 'not in the STM32F1 table')}), "
                f"REV_ID {w >> 16:#06x}")
        except SwdError as e:
            log(f"memory read: {e}")
            r["mem_error"] = str(e)
    return r


def verdict_stm32(r, mem, expect=None, expect_devid=None):
    f = r.get("dpidr_fields") or {}
    checks = {"DPIDR read after the JTAG-to-SWD select": r.get("dpidr") is not None,
              "DPIDR has the ARM structure (RAO 1, DESIGNER 0x23B)":
                  f.get("rao") == 1 and f.get("designer") == ARM_DESIGNER}
    if expect is not None:
        checks[f"DPIDR = {expect:#010x} (--expect)"] = r.get("dpidr") == expect
    if mem:
        checks["MEM-AP read of DBGMCU_IDCODE, DEV_ID not 0"] = bool(r.get("dev_id"))
        if expect_devid is not None:
            checks[f"DEV_ID = {expect_devid:#05x} (--expect-devid)"] = r.get("dev_id") == expect_devid
    return checks


def verdict(r, mem):
    f = r.get("dpidr_fields") or {}
    checks = {
        "core 0 answered after TARGETSEL": r.get("dpidr_core0") is not None,
        "DPIDR designer ARM (0x23B), version 2, RAO": f.get("designer") == ARM_DESIGNER
        and f.get("version") == 2 and f.get("rao") == 1,
        "TARGETID[27:0] = 0x1002927": (r.get("targetid") or 0) & 0x0FFFFFFF == TARGETID_RP2040 & 0x0FFFFFFF,
        "control TARGETSEL got no answer": r.get("control", 0) is None and "control" in r,
        "core 1 answered after TARGETSEL": r.get("dpidr_core1") is not None,
    }
    if mem:
        checks["bootrom word 0x10 = 'M' 'u' 0x01 + version"] = \
            r.get("bootrom_0x10") is not None and r["bootrom_0x10"] & 0xFFFFFF == BOOTROM_MAGIC
    return checks


def run(link, out, argv=None, a=None, khz=1000, mem=True, out_dir=None, bitstream=None,
        swdio=SWDIO, swclk=SWCLK, target="stm32", expect=None, expect_devid=None):
    rp = target == "rp2040"
    ev = devbus.Evidence("swd_rp2040" if rp else "swd_target", out, argv, out_dir, bitstream,
                         "Chronium reads a real RP2040's SWD debug port (multidrop TARGETSEL)" if rp
                         else "Chronium reads a real STM32F1's SWD debug port and DBGMCU_IDCODE",
                         ("Raspberry Pi Pico (RP2040)" if rp else "STM32F103 board (Blue Pill)")
                         + " SWD port: SWCLK <- JA8, SWDIO <-> JA7, GND")
    if a is not None:
        peer.record(ev, a, "swd" if rp else "swd_stm32")
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip)
    div, f = swd_divider(khz, hz)
    ev.log(f"Chronium swd.pasm: SWDIO pin {swdio}, SWCLK pin {swclk}, SWCLK {f / 1e3:.1f} kHz "
           f"(CLKDIV {div}); target {target}")
    b = BoardBench(chip)
    host = SwdHost(b)

    async def go():
        await setup(b, swdio, swclk, div)
        return await (session(b, host, ev.log, mem) if rp else session_stm32(b, host, ev.log, mem))
    try:
        r = asyncio.run(go())
    except (TimeoutError, devbus.BusError) as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result={"go": False, "error": str(e)})
        return 1
    checks = verdict(r, mem) if rp else verdict_stm32(r, mem, expect, expect_devid)
    if rp and expect is not None:
        checks[f"DPIDR = {expect:#010x} (--expect)"] = r.get("dpidr_core0") == expect
    r["checks"] = checks
    r["swclk_hz"] = f
    r["target"] = target
    r["go"] = all(checks.values())
    for k, ok in checks.items():
        ev.log(f"  {'ok  ' if ok else 'FAIL'} {k}")
    ev.log(("GO" if r["go"] else "NO-GO") + f": {'RP2040' if rp else 'STM32'} debug port read over SWD"
           + ("" if mem else " (memory read skipped)"))
    ev.limit("DPIDR DESIGNER field", ARM_DESIGNER, ARM_DESIGNER, "",
             "Arm ADIv5.2 B2.2.5: JEP106 code of ARM = 0x23B", ["result", "dpidr_fields", "designer"])
    if rp:
        ev.limit("DPIDR VERSION field (core 0)", 2, 2, "", "Arm ADIv5.2: DPv2 is required for multidrop",
                 ["result", "dpidr_fields", "version"])
        ev.limit("DPIDR (core 0), shown only", None, None, "",
                 "0x0BC12477 is OpenOCD's reported RP2040 value; not printed in the RP2040 datasheet",
                 ["result", "dpidr_core0"])
        ev.limit("TARGETID", TARGETID_RP2040, TARGETID_RP2040, "",
                 "RP2040 datasheet 2.3.4: TARGETSEL core 0 = 0x01002927 (TINSTANCE 0)", ["result", "targetid"])
        if mem:
            ev.limit("bootrom word 0x10, low 24 bits", BOOTROM_MAGIC, BOOTROM_MAGIC, "",
                     "RP2040 datasheet 2.8 bootrom contents: 'M', 'u', 0x01 at 0x10",
                     ["result", "bootrom_magic"])
            if r.get("bootrom_0x10") is not None:
                r["bootrom_magic"] = r["bootrom_0x10"] & 0xFFFFFF
    else:
        ev.limit("DPIDR, shown" + (" and judged (--expect)" if expect is not None else ""),
                 expect, expect, "", "0x1BA01477 is the genuine STM32F1's SW-DP (RM0008 31.8.3); "
                 "clones differ", ["result", "dpidr"])
        if mem:
            ev.limit("DBGMCU_IDCODE DEV_ID" + (" (--expect-devid)" if expect_devid is not None else ", shown"),
                     expect_devid, expect_devid, "", "RM0008 31.6.1: 0x410 = medium-density STM32F103",
                     ["result", "dev_id"])
    peer.attach_capture(ev, a) if a is not None else None
    ev.save(result=r)
    return 0 if r["go"] else 1


def main(argv=None, link=None, out=None, target="stm32", prog="python3 -m pemu.swd_target"):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog=prog, description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--target", choices=("stm32", "rp2040"), default=target,
                   help="stm32: SWJ-DP, single drop (default); rp2040: multidrop TARGETSEL")
    p.add_argument("--khz", type=float, default=1000, help="SWCLK in kHz (default 1000)")
    p.add_argument("--no-mem", action="store_true", help="skip the MEM-AP read")
    p.add_argument("--expect", type=lambda s: int(s, 0), help="the exact DPIDR to require")
    p.add_argument("--expect-devid", type=lambda s: int(s, 0), help="stm32: the DEV_ID to require (0x410)")
    p.add_argument("--swdio", type=int, default=SWDIO, help="Chronium pin for SWDIO (default 4 = JA7)")
    p.add_argument("--swclk", type=int, default=SWCLK, help="Chronium pin for SWCLK (default 5 = JA8)")
    peer.add_args(p, "swd_stm32" if target == "stm32" else "swd")
    a = p.parse_args(argv)
    if a.target != target:
        d = peer.PEERS["swd" if a.target == "rp2040" else "swd_stm32"]
        a.peer_board, a.peer_fw, a.peer_fw_url, a.peer_fw_version = d["board"], d["fw"], d["url"], d["version"]
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], a, a.khz, not a.no_mem, a.out,
               a.bit, a.swdio, a.swclk, a.target, a.expect, a.expect_devid)


if __name__ == "__main__":
    sys.exit(main())
