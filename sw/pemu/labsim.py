"""The Basys 3 bridge on the Python model, for `python3 -m pemu.lab ... --sim`.

`ModelBridge` is a serial port with Chronium's FPGA image on the other end:
it parses the bridge's byte protocol ('S'/'R'/'I'/'C', fpga/rtl/
uart_spi_bridge.v) and runs each SPI transaction on the unchanged model
(sw/pemu/model.py), as sw/tests/test_fpga_host.py's FakeBridge does. Two
additions for the lab rehearsal:

- `ui`: a function (clock number -> 8-bit ui_in) that drives the inputs,
  e.g. the lab generator's square wave on JC3.
- `watch`: a bit mask of pins whose changes are recorded as
  (clock, 16-bit wires) in `edges`, for checking what the scope will see.

Time is the model's own: `sleep(s)` runs the model for s x 50 MHz clocks.
"""

from .model import Core, is_port
from .periph import resolve

CLK_HZ = 50_000_000


class ModelBridge:
    def __init__(self, clk_hz=CLK_HZ, ui=None, watch=0, idle=400):
        self.clk_hz = clk_hz
        self.ui = ui
        self.watch = watch
        self.idle_clocks = idle      # clocks per transaction: a slow USB host
        self.core = Core()
        self.cycles = 0
        self.edges = []
        self._last = None
        self.inbuf, self.outbuf = bytearray(), bytearray()

    # ---------------------------------------------------------- the model
    def tick(self, **bus):
        c = self.core
        ui = self.ui(self.cycles) if self.ui else 0xFF
        wires, uio, _ = resolve(c.pin_out, c.pin_oe, 0, ui)
        if self.watch:
            w = wires & self.watch
            if w != self._last:
                self.edges.append((self.cycles, wires))
                self._last = w
        r = c.clock(ui_in=ui, uio_in=uio, **bus)
        self.cycles += 1
        return r

    def run(self, clocks):
        for _ in range(clocks):
            self.tick()

    def transaction(self, data):
        cmd, payload = data[0], data[1:]
        addr, rd = cmd & 0x7F, cmd & 0x80
        rx = bytearray(1)
        for i in range(0, len(payload) - 1, 2):
            if rd:
                self.tick(pre=True, addr=addr)
                w = self.tick(re=True, addr=addr)
                self.tick(rc=True, addr=addr)
                rx += bytes((w >> 8, w & 0xFF))
            else:
                self.tick(we=True, addr=addr, wdata=payload[i] << 8 | payload[i + 1])
            if not is_port(addr, self.core.bank, self.core.n):
                addr = (addr + 1) & 0x7F
        rx += bytes(len(data) - len(rx))
        self.run(self.idle_clocks)
        return rx

    # ---------------------------------------------------------- the port
    def write(self, data):
        self.inbuf += data
        buf = self.inbuf
        while buf:
            c = buf[0]
            if c == ord("I"):
                del buf[0]
                self.outbuf += b"PEMU"
            elif c == ord("C"):
                del buf[0]
                self.outbuf += self.clk_hz.to_bytes(4, "big")
            elif c == ord("R"):
                del buf[0]
                self.core = Core()           # time and the wiring go on
                self.outbuf += b"R"
            elif c == ord("S"):
                if len(buf) < 3:
                    break
                n = buf[1] << 8 | buf[2]
                if len(buf) < 3 + n:
                    break
                data = bytes(buf[3:3 + n])
                del buf[:3 + n]
                if n:
                    self.outbuf += self.transaction(data)
            else:
                del buf[0]
        return len(data)

    def read(self, n):
        out = bytes(self.outbuf[:n])
        del self.outbuf[:n]
        return out

    def sleep(self, seconds):
        self.run(round(seconds * CLK_HZ))

    def clock(self):
        """The host's clock in seconds: the model's time."""
        return self.cycles / CLK_HZ

    def reset_input_buffer(self):
        self.outbuf.clear()

    def close(self):
        pass


def sim_link(**kw):
    """A pemu.fpga.SerialLink on a ModelBridge (its .ser is the bridge)."""
    from .fpga import SerialLink
    bridge = ModelBridge(**kw)
    link = SerialLink(ser=bridge)
    link.port = "model"
    return link


def pin_edges(edges, pin):
    """Clock numbers at which `pin` changed, from ModelBridge.edges."""
    out, last = [], None
    for t, w in edges:
        v = w >> pin & 1
        if last is not None and v != last:
            out.append((t, v))
        last = v
    return out
