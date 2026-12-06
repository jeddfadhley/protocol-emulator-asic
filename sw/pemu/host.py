"""Host-side helpers: engine configuration and register write sequences.

These functions only build lists of (address, value) register writes, so the
same code drives the Python model, the cocotb testbenches (over SPI) and real
hardware.
"""

from dataclasses import dataclass

from .model import (A_BANK, A_CTRL, A_CTRL2, A_IMEM_PAGE, A_IMEM_SEL, IMEM_WORDS, R_CLKDIV, R_CRC, R_CRCPOLY,
                    R_PINCFG, R_PINMAP, R_PROG, R_SHIFT, R_TIMEOUT, R_TRAP, R_X, R_Y, bank_of, engine_base)


@dataclass
class EngineConfig:
    clkdiv: int = 0
    out_base: int = 0
    out_count: int = 1
    set_base: int = 0
    set_count: int = 0
    side_base: int = 0
    in_base: int = 0
    jmp_pin: int = 0
    diff: bool = False
    in_right: bool = False
    out_right: bool = False
    autopush: bool = False
    autopull: bool = False
    push_thresh: int = 16
    pull_thresh: int = 16
    crc_in: bool = False
    crc_out: bool = False
    crc_poly: int = 0
    crc_init: int = 0
    timeout: int = 0xFFFF
    x: int = 0
    y: int = 0

    def pinmap(self):
        return (self.out_base & 15) | (self.set_base & 15) << 4 \
            | (self.side_base & 15) << 8 | (self.in_base & 15) << 12

    def pincfg(self, program):
        return (self.out_count & 15) | (self.set_count & 7) << 4 \
            | (program.side_count & 3) << 7 | int(program.side_pindir) << 9 \
            | int(self.diff) << 10 | (self.jmp_pin & 15) << 12

    def shift(self):
        return (int(self.in_right) | int(self.out_right) << 1 | int(self.autopush) << 2
                | int(self.autopull) << 3 | (self.push_thresh & 15) << 4
                | (self.pull_thresh & 15) << 8 | int(self.crc_in) << 12
                | int(self.crc_out) << 13)


def load_writes(engine, program, origin=0):
    """Register writes that place a program in an engine's instruction memory.

    `engine` is 0, 1, 2, "both" (the same program into engines 0 and 1) or a
    list of engines (the same program into each)."""
    if engine == "both":
        sel = 3
    elif isinstance(engine, (list, tuple)):
        sel = sum(1 << e for e in engine)
    else:
        sel = 1 << engine
    if len(program) > IMEM_WORDS:  # v5: a program over several pages, at 0
        if origin:
            raise ValueError("a program of more than 64 words must be at origin 0")
        writes = [(A_IMEM_SEL, sel)]
        for p in range(0, len(program), IMEM_WORDS):
            writes += [(A_IMEM_PAGE, p // IMEM_WORDS)]
            writes += [(i, w) for i, w in enumerate(program.code[p:p + IMEM_WORDS])]
        return writes + [(A_IMEM_PAGE, 0)]
    if origin % 4 or origin + len(program) > IMEM_WORDS:
        raise ValueError("program does not fit at this origin")
    return [(A_IMEM_SEL, sel)] + [(origin + i, w) for i, w in enumerate(program.code)]


def config_writes(engine, program, origin, cfg):
    """Register writes that configure an engine to run `program` at `origin`.
    Engine 2 (v5 stage 4) is reached with BANK.ENG, which is set back to 0."""
    return banked(engine, _config_writes(engine, program, origin, cfg))


def banked(engine, writes):
    """`writes` to engine `engine`'s register block, with BANK set around
    them when the engine is behind BANK.ENG (engines 2, 3)."""
    if not bank_of(engine):
        return list(writes)
    return [(A_BANK, bank_of(engine))] + list(writes) + [(A_BANK, 0)]


def _config_writes(engine, program, origin, cfg):
    b = engine_base(engine)
    return [
        (b + R_CLKDIV, cfg.clkdiv),
        (b + R_PROG, program.prog_reg(origin)),
        (b + R_PINMAP, cfg.pinmap()),
        (b + R_PINCFG, cfg.pincfg(program)),
        (b + R_SHIFT, cfg.shift()),
        (b + R_TIMEOUT, cfg.timeout),
        (b + R_TRAP, program.trap_reg()),
        (b + R_CRCPOLY, cfg.crc_poly),
        (b + R_CRC, cfg.crc_init),
        (b + R_X, cfg.x),
        (b + R_Y, cfg.y),
    ]


def ctrl(enable=0, loopback=False, restart=0, step=0, flush=0):
    """CTRL register value. enable/restart/step/flush are engine bitmasks;
    CTRL holds engines 0/1, plus RESTART for engines 2/3 in [11:10] (v5
    stage 4: one CTRL write restarts every engine on the same clock)."""
    return (enable & 3) | int(loopback) << 2 | (restart & 3) << 4 \
        | (step & 3) << 6 | (flush & 3) << 8 | ((restart >> 2) & 3) << 10


def ctrl2(enable=0, restart=0, step=0, flush=0):
    """CTRL2 register value (v5 stage 4) for engines 2/3; the masks are
    engine bitmasks like ctrl()'s (bit 2 = engine 2)."""
    return ((enable >> 2) & 3) | ((restart >> 2) & 3) << 4 \
        | ((step >> 2) & 3) << 6 | ((flush >> 2) & 3) << 8


def start_writes(mask, loopback=False):
    """Enable and restart the engines in `mask` (and disable engines 0/1
    outside it). The CTRL write restarts every engine in the mask on the same
    clock (CTRL[10] for engine 2) and enables engines 0/1; engine 2 is then
    enabled through CTRL2 by the next write, from its clean restarted state.
    (Enabling engine 2 first would let it run, and take FIFO words, until the
    restart.) For a start on the very same clock, enable engine 2 with its
    program waiting (e.g. on a flag) and restart all through CTRL."""
    post = [(A_CTRL2, ctrl2(enable=mask))] if mask >> 2 else []
    return [(A_CTRL, ctrl(enable=mask, loopback=loopback, restart=mask))] + post


def setup_writes(engine, program, origin, cfg):
    """Load + configure + restart (engine left disabled)."""
    return (load_writes(engine, program, origin) + config_writes(engine, program, origin, cfg))


class ModelHost:
    """Synchronous host driver for the Python model (one bus op per clock)."""

    def __init__(self, core, ui_in=0, uio_in=0):
        self.core = core
        self.ui_in = ui_in
        self.uio_in = uio_in
        self.ctrl_state = 0  # en + loopback bits we last wrote

    def write(self, addr, value):
        self.core.clock(self.ui_in, self.uio_in, we=True, addr=addr, wdata=value)

    def read(self, addr, pop=True):
        self.core.clock(self.ui_in, self.uio_in, pre=True, addr=addr)  # v5: as the SPI slave does
        rdata = self.core.clock(self.ui_in, self.uio_in, re=True, addr=addr)
        self.core.clock(self.ui_in, self.uio_in, rc=pop, addr=addr)
        return rdata

    def apply(self, writes):
        for a, v in writes:
            self.write(a, v)

    def idle(self, n=1):
        for _ in range(n):
            self.core.clock(self.ui_in, self.uio_in)
