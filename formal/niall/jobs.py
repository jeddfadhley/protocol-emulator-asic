"""The 17 programs the timing tool does not flag (docs/timing-table.md, "Data
can move a write" = no), each with the host setup the gate-level claim test
uses (test/test_gl_claim.py on branch gl-claim): the same EngineConfig, the
same pre-start register writes, the same host-set registers treated as data.

A job:
  engines   [(engine, program, EngineConfig kwargs, data registers)]:
            data registers ("x", "y", "crc") are written by the host with a
            value that is free PER CHIP (the gl-claim test's per-pattern
            values); every other configuration value is the shipped one.
  pre       register writes before the configuration (same in both chips)
  post      register writes after it, before the start
  env_pins  chip pins (0-15) whose input level must be the SAME in both
            chips: the pins that waits read (the timing tool's environment)
  data_pins chip pins whose input level is data (MISO, a microphone):
            documentation only; every pin not in env_pins is free per chip
  data_out  data can reach the pads (for the reachability cover)

DMA is not used: the host pushes TX words itself, at any clocks (the same
clocks in both chips), which includes every schedule a DMA ring gives."""
from pemu.model import A_FLAG_SET, A_PIN_OE, A_PIN_SET

UART = dict(out_base=8, set_base=8, set_count=1, out_right=True)


def one(name, data=(), pre=(), post=(), env_pins=(), data_pins=(), data_out=True, **kw):
    return dict(engines=[(0, name, kw, tuple(data))], pre=list(pre), post=list(post),
                env_pins=list(env_pins), data_pins=list(data_pins), data_out=data_out)


def uart_like(name, **kw):
    return one(name, post=[(A_PIN_SET, 1 << 8)], **UART, **kw)


SYNC = dict(out_base=0, out_count=8, set_base=3, set_count=5, autopull=True, x=14, crc_init=478)

JOBS = {
    "dac": one("dac", out_base=8, autopull=True),
    "dshot": one("dshot", out_base=8, set_base=8, set_count=1, y=1),
    "i2s": one("i2s", out_base=8, set_base=8, set_count=1, side_base=9, autopull=True),
    "irda_tx": uart_like("irda_tx", y=0),
    "irda_tx_min": uart_like("irda_tx_min", pull_thresh=9),
    "pdm_mic": one("pdm_mic", side_base=8, in_base=9, autopush=True, data_pins=[9], data_out=False),
    "prbs_tx": one("prbs_tx", data=("crc",), out_base=8, crc_in=True, crc_poly=0x0600),
    "reflex": one("reflex", data=("x", "y"), set_base=8, set_count=1, in_base=11, env_pins=[11],
                  data_out=False),
    "sd_cmd": one("sd_cmd", out_base=8, set_base=8, set_count=1, side_base=9, crc_out=True, crc_poly=0x1200),
    "spi_fast": one("spi_fast", out_base=8, in_base=10, side_base=9, autopull=True, data_pins=[10]),
    "spi_master": one("spi_master", out_base=8, in_base=10, side_base=9, autopull=True, autopush=True,
                      pull_thresh=8, push_thresh=8, data_pins=[10]),
    "uart_tx": uart_like("uart_tx", x=7),
    "uart_tx_min": uart_like("uart_tx_min", pull_thresh=8),
    "vga_sync": dict(engines=[(0, "vga_sync", dict(SYNC, clkdiv=0), ("y",))],
                     pre=[(A_PIN_OE, 0xFF)], post=[(A_FLAG_SET, 1 << 1)], env_pins=[], data_pins=[],
                     data_out=True),
    # the pairs: vga_sync on engine 0 drives the flags the picture engine waits on
    "vga_pixels": dict(engines=[(0, "vga_sync", dict(SYNC, clkdiv=7), ("y",)),
                                (1, "vga_pixels", dict(out_base=8, set_base=8, set_count=1, pull_thresh=15), ())],
                       pre=[(A_PIN_OE, 0xFF)], post=[(A_FLAG_SET, 1 << 1)], env_pins=[], data_pins=[],
                       data_out=True),
    "vga_plasma": dict(engines=[(0, "vga_sync", dict(SYNC, clkdiv=15), ("y",)),
                                (1, "vga_plasma", dict(out_base=8, set_base=8, out_count=3, set_count=3, y=0),
                                 ("x", "crc"))],
                       pre=[(A_PIN_OE, 0xFF)], post=[(A_FLAG_SET, 1 << 1)], env_pins=[], data_pins=[],
                       data_out=True),
    "ws2812": one("ws2812", out_base=8, autopull=True, pull_thresh=8),
}


# ---- the stretch: the 31 programs the tool flags (docs/timing-table.md "yes"), for a
# bounded search for a witness: data that moves a pin opportunity. Configuration: the
# tool's shipped configuration (timing.SHIPPED_CONFIG) on EngineConfig's defaults for
# the rest (pins at 0); host-set X, Y, CRC the same in both chips (the tool's
# environment); the pins the program's waits read the same in both.
FLAGGED = ("can_rx can_rx_line can_tx dali dht22 drums edges eth_tx eth_tx_fcs hdlc_tx i2c_master i2c_stream "
           "jtag lin mdio onewire ps2_host qspi_read replay replay_ir smbus_pec spi_device swd synth tone "
           "usb_ls_dev usb_ls_hid usb_ls_tx vga_car vga_scene ws2812_bridge").split()


def flagged_job(name):
    from pemu import timing as T
    from pemu.asm import OP_SET, OP_WAIT
    sc = dict(T.SHIPPED_CONFIG.get(name, [dict()])[0])
    kw = {k: v for k, v in sc.items() if k not in ("crc", "line_en", "rx_pin")}
    if "crc" in sc:
        kw["crc_init"] = sc["crc"]
    prog = load(name)
    tc = T.Cfg(**{k: v for k, v in sc.items()})
    for f in ("in_base", "out_base", "jmp_pin"):
        if getattr(tc, f) is None:
            object.__setattr__(tc, f, 0)
    object.__setattr__(tc, "line_en", False)
    env = set()
    for w in prog.code:
        if w >> 13 == OP_WAIT:
            env |= T.wait_pins(w, 0, tc)
        if w >> 13 == OP_SET and (w >> 5) & 7 == 5 and w & 15 == 6:   # wake on the JMP pin
            env.add(tc.jmp_pin)
    return dict(engines=[(0, name, kw, ())], pre=[], post=[], env_pins=sorted(env), data_pins=[],
                data_out=True, witness=True)


def load(name):
    import os
    from pemu import timing as T
    return T.load_shipped(os.path.join(os.path.dirname(T.__file__), "..", "programs", name + ".pasm"))


def job(name):
    return JOBS[name] if name in JOBS else flagged_job(name)
