"""sw/ttboard/chronium.py against a fake demo board and the reference model.

The fake replaces the Tiny Tapeout MicroPython SDK (ttboard), `machine` and
the chip: every write to ui_in moves the model on by a few clocks, and an
SPI slave written here from docs/isa.md section 4 turns the pin edges on
ui_in[4:6] into register accesses and drives uo_out[7]. So the loader's
select/reset/clock sequence, its bit-banging, the generated bursts and the
reload after a deselect are all checked through the pins. The fake board
UART decodes uo_out[4] as 8N1.

Not checked here: the real SDK, real GPIO timing, the RTL SPI slave
(pe_spi.v, which test/test.py covers). Untested on a real demo board.
"""

import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from pemu.model import A_CTRL, Core, is_port

TT = os.path.join(os.path.dirname(__file__), "..", "ttboard")
sys.path.insert(0, TT)

PROJECT = "tt_um_jeddfadhley_protocol_emu"
CLOCKS_PER_PIN_WRITE = 5          # each SCK phase is 5 clocks: the chip needs 4
UART_CLOCKS_PER_BIT = 8 * 54      # HELLO: CLKDIV 53, 8 ticks a bit (gen_demos.py)


class PinChip:
    """The model behind the pins, with a pin-level SPI slave."""

    def __init__(self):
        self.core = Core()
        self.powered = True
        self.ui = 0
        self.cs = self.sck = 1
        self.miso = 0
        self.trace = None         # uo_out[4] per clock, while the UART listens
        self.frame_reset()

    def frame_reset(self):
        self.bits, self.shift, self.cmd, self.out = 0, 0, None, 0

    def outputs(self):
        c = self.core
        return (c.pin_out >> 8) & 0x7F | self.miso << 7

    def clock(self, **bus):
        r = self.core.clock(ui_in=self.ui, uio_in=0xFF, **bus)
        if self.trace is not None:
            self.trace.append((self.core.pin_out >> 12) & 1)
        return r

    def reset_clock(self):
        self.core.clock(ui_in=self.ui, rst_n=False)

    def pins(self, ui, clocks):
        cs, sck, mosi = ui >> 4 & 1, ui >> 5 & 1, ui >> 6 & 1
        self.ui = ui
        if cs and not self.cs:
            self.frame_reset()
        elif not cs:
            if self.cs:
                self.frame_reset()
            if sck and not self.sck:
                self.rise(mosi)
            elif not sck and self.sck:
                self.fall()
        self.cs, self.sck = cs, sck
        for _ in range(clocks):
            self.clock()

    def rise(self, mosi):
        self.shift = (self.shift << 1 | mosi) & 0xFFFF
        self.bits += 1
        if self.bits == 8:
            self.cmd = self.shift & 0xFF
            self.addr = self.cmd & 0x7F
        elif self.bits > 8 and (self.bits - 8) % 16 == 0:
            if self.cmd & 0x80:
                self.clock(rc=True, addr=self.addr)
            else:
                self.clock(we=True, addr=self.addr, wdata=self.shift)
            if not is_port(self.addr, self.core.bank, self.core.n):
                self.addr = (self.addr + 1) & 0x7F

    def fall(self):
        if self.cmd is None or not self.cmd & 0x80:
            return
        if (self.bits - 8) % 16 == 0:     # the fall that starts a read word loads it
            self.clock(pre=True, addr=self.addr)
            self.out = self.clock(re=True, addr=self.addr)
            self.miso = self.out >> 15 & 1
        else:
            self.miso = self.out >> (15 - (self.bits - 8) % 16) & 1


class Port:
    def __init__(self, on_write=None, on_read=None):
        self._w, self._r, self._v = on_write, on_read, 0

    @property
    def value(self):
        return self._r() if self._r else self._v

    @value.setter
    def value(self, v):
        self._v = v
        if self._w:
            self._w(v)


class FakeTT:
    """The parts of ttboard.demoboard.DemoBoard that chronium.py uses."""

    def __init__(self):
        self.chips = {PROJECT: PinChip()}
        self.calls = []
        self.apply_configs = True
        self.mode = None
        self.in_reset = False
        self.pwm_hz = 0
        self.sys_hz = 125_000_000
        self.ui_in = Port(on_write=self._ui)
        self.uo_out = Port(on_read=lambda: self.chip.outputs() if self.chip else 0)
        self.uio_oe_pico = Port()
        self.shuttle = SimpleNamespace(enabled=None)
        for name in (PROJECT, "tt_um_factory_test"):
            setattr(self.shuttle, name, SimpleNamespace(name=name, enable=self._enabler(name)))

    @property
    def chip(self):
        d = self.shuttle.enabled
        return self.chips.get(d.name) if d else None

    def _enabler(self, name):
        def enable():
            assert not self.apply_configs, "the SDK callback must be off during select"
            self.calls.append(("enable", name))
            old = self.chip
            if old is not None:
                old.powered = False            # deselected: powered down
            self.shuttle.enabled = getattr(self.shuttle, name)
            if name == PROJECT:
                self.chips[PROJECT] = PinChip()  # powers up empty
            return True
        return enable

    def _ui(self, v):
        chip = self.chip
        if chip is None:
            return
        running = self.pwm_hz and not self.in_reset
        chip.pins(v, CLOCKS_PER_PIN_WRITE if running else 0)

    def reset_project(self, on):
        self.calls.append(("reset", on))
        self.in_reset = on

    def clock_project_stop(self):
        self.calls.append(("clock_stop",))
        self.pwm_hz = 0

    def clock_project_once(self):
        self.calls.append(("clock_once", self.ui_in.value))
        if self.chip is not None:
            if self.in_reset:
                self.chip.reset_clock()
            else:
                self.chip.clock()

    def clock_project_PWM(self, hz, duty_u16=32768):
        self.calls.append(("pwm", hz))
        self.sys_hz = 2 * hz                   # the SDK picks 100 MHz for 50 MHz
        self.pwm_hz = hz
        return SimpleNamespace(freq=lambda: hz, duty_u16=lambda: duty_u16)


class FakeUart:
    """The RP2350 UART on uo_out[4]: decodes the chip's 8N1 line."""

    def __init__(self, tt, uart_id, baudrate, tx, rx, rxbuf=0):
        assert (uart_id, tx.n, rx.n, baudrate) == (1, 20, 37, 115200)
        self.tt = tt
        tt.chip.trace = []
        self.pos = 0

    def _decode(self):
        chip = self.tt.chip
        for _ in range(70 * UART_CLOCKS_PER_BIT):  # the sleep: up to 5 queued characters drain
            chip.clock()
        t, out, i = chip.trace, bytearray(), self.pos
        while i < len(t) - 10 * UART_CLOCKS_PER_BIT:
            if t[i] == 0 and (i == 0 or t[i - 1] == 1):
                mid = i + UART_CLOCKS_PER_BIT // 2
                bits = [t[mid + k * UART_CLOCKS_PER_BIT] for k in range(10)]
                assert bits[0] == 0 and bits[9] == 1, "framing error"
                out.append(sum(b << k for k, b in enumerate(bits[1:9])))
                i = mid + 9 * UART_CLOCKS_PER_BIT
            else:
                i += 1
        self.pos = i
        return bytes(out)

    def any(self):
        return 0

    def read(self):
        return self._decode() or None


@pytest.fixture
def board(monkeypatch):
    tt = FakeTT()
    rpmode = SimpleNamespace(SAFE=0, ASIC_RP_CONTROL=1, ASIC_MANUAL_INPUTS=2)
    machine = SimpleNamespace(freq=lambda: tt.sys_hz, Pin=lambda n: SimpleNamespace(n=n),
                              UART=lambda *a, **k: FakeUart(tt, *a, **k))
    monkeypatch.setitem(sys.modules, "ttboard", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "ttboard.demoboard",
                        SimpleNamespace(DemoBoard=SimpleNamespace(get=lambda: tt)))
    monkeypatch.setitem(sys.modules, "ttboard.mode", SimpleNamespace(RPMode=rpmode))
    monkeypatch.setitem(sys.modules, "machine", machine)
    import chronium
    monkeypatch.setattr(chronium, "sleep_ms", lambda ms: None)
    return tt, chronium


def test_programs_file_is_current():
    out = subprocess.run([sys.executable, os.path.join(TT, "mkprograms.py"), "-o", "-"],
                         capture_output=True, text=True, check=True).stdout
    assert out == open(os.path.join(TT, "chronium_programs.py")).read(), \
        "regenerate: python3 sw/ttboard/mkprograms.py"


@pytest.mark.parametrize("hz", [50_000_000, 66_000_000])
def test_select_sequence(board, hz):
    tt, chronium = board
    chronium.Board(clock_hz=hz)
    assert tt.mode == 1 and tt.uio_oe_pico.value == 0 and tt.apply_configs
    names = [c[0] for c in tt.calls]
    assert names[:3] == ["reset", "clock_stop", "enable"]
    once = [c for c in tt.calls if c[0] == "clock_once"]
    assert len(once) == 10 and all(v == 1 << 4 for _, v in once)   # CS_N high, strap low
    assert tt.calls[-2:] == [("reset", False), ("pwm", hz)]


def test_hello_comes_out_of_the_uart(board):
    tt, chronium = board
    got = chronium.hello("Hello from Chronium\r\n")
    assert got == b"Hello from Chronium\r\n"


def test_reload_after_deselect(board):
    tt, chronium = board
    chip = chronium.Chronium()
    chip.load("HELLO")
    assert not chip.ensure()                     # still loaded: nothing to do
    tt.apply_configs = False
    tt.shuttle.tt_um_factory_test.enable()       # someone selects another design
    tt.apply_configs = True
    assert not chip.board.selected()
    assert chip.ensure()                         # selects, resets, reloads
    assert chip.board.selected() and chip.is_loaded()
    assert chronium.hello("again\r\n", chip) == b"again\r\n"


def test_reload_after_lost_state(board):
    """Selected, but the registers were reset (e.g. the reset button)."""
    tt, chronium = board
    chip = chronium.Chronium()
    chip.load("LOOPBACK")
    chip.write(A_CTRL, 0)
    assert not chip.is_loaded()
    assert chip.ensure() and chip.is_loaded()


def test_vga_and_music_load(board):
    tt, chronium = board
    chip = chronium.Chronium()
    for name in ("VGA", "MUSIC"):
        chip.load(name)                          # raises unless CTRL reads back started
        assert chip.is_loaded()


def test_vga_ram_matches(board):
    """The packet RAM burst lands word for word."""
    tt, chronium = board
    sys.path.insert(0, os.path.join(TT, "..", "board"))
    import gen_demos
    from pemu.model import A_RAM_DATA
    writes = dict(gen_demos.demos())["VGA"][1]
    words = [v for a, v in writes if a == A_RAM_DATA]
    chip = chronium.Chronium()
    chip.load("VGA")
    assert tt.chip.core.ram[:len(words)] == words


def test_custom_program(tmp_path):
    out = tmp_path / "p.py"
    prog = os.path.join(TT, "..", "programs", "uart_tx.pasm")
    subprocess.run([sys.executable, os.path.join(TT, "mkprograms.py"), "--no-demos",
                    "--custom", "MINE", "--engine", "0", prog,
                    "clkdiv=53,out_base=12,set_base=12,set_count=1,out_right=1,x=7",
                    "--pin-set", "0x1000", "-o", str(out)], check=True)
    ns = {}
    exec(out.read_text(), ns)
    ref = {}
    exec(open(os.path.join(TT, "chronium_programs.py")).read(), ref)
    assert ns["PROGRAMS"]["MINE"][1:] == ref["PROGRAMS"]["HELLO"][1:]


def test_micropython_safe_source():
    """No CPython-only syntax or modules in the files copied to the board."""
    import ast
    for name in ("chronium.py", "chronium_programs.py"):
        tree = ast.parse(open(os.path.join(TT, name)).read())
        for node in ast.walk(tree):
            assert not isinstance(node, (ast.JoinedStr, ast.AnnAssign, ast.AsyncFunctionDef)), name
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module]
                assert set(mods) <= {"time", "machine", "chronium_programs",
                                     "ttboard.demoboard", "ttboard.mode"}, mods
