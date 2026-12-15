"""UART receive rerun: Raspberry Pi's debugprobe firmware (unmodified) sends,
Chronium's uart_rx.pasm receives.

    cd sw
    python3 -m pemu.uart_debugprobe --uart /dev/cu.usbmodemXXXX3 --bit pemu_basys3.bit
    python3 -m pemu.uart_debugprobe --bytes 65536 --rates 1562500

Why: the 9 Dec reverse run (test/board/2026-12-09-xiao-uart-hw-reverse,
verdict FAIL, kept published) used sw/xiao/uart_hw.py, a script of ours.
This rerun puts the official debugprobe-v2.3.1 firmware
(debugprobe_on_pico.uf2) on the same XIAO RP2040: it is a USB-to-UART
bridge whose UART TX is GP4 = XIAO D9, the pin already wired to Basys 3 JC1
(Chronium input pin 9, no pull-up), plus GND. Its TX idles high whenever it
is running, so the input no longer floats between blocks (one candidate
cause of the earlier stray bytes). The Mac opens the probe's UART port at
each rate and writes 1,024-byte blocks; the receive side is unchanged from
`pemu.xiao_uart --hw --direction reverse` (uart_rx.pasm, an RX DMA into the
packet RAM, FLUSH at setup, stray bytes before a block counted and NO-GO).

The probe shows two USB serial ports: the UART bridge is the second
(usually the higher-numbered /dev/cu.usbmodem*): give it with --uart.
The probe does not report the PL011 divider it chose; 1,562,500 Bd from a
125 MHz clk_peri is exact (IBRD 5, FBRD 0), 115,741 and 231,481 Bd are
within 0.001 %.

Exit status 0 = GO (every rate: every byte equal, no framing flag, RX
overflow, short block or stray byte), 1 = NO-GO.
"""

import argparse
import sys
import time

from . import devbus, peer
from .xiao_uart import HW_RX_PIN, RATES, run_reverse


class DebugprobeSender:
    """The probe's CDC UART: the line coding sets the baud; bytes written go
    out of GP4."""

    def __init__(self, port, baud, total, ser=None, sleep=time.sleep):
        if ser is None:
            import serial
            ser = serial.Serial(port, round(baud), timeout=1)
        self.ser, self.baud, self.sleep = ser, baud, sleep
        self.sent = 0
        self.hello = ["DEBUGPROBE", "HELLO", "uart", str(round(baud))]

    def send(self, k, data):
        self.ser.write(data)
        self.ser.flush()
        self.sent += len(data)
        self.sleep(len(data) * 10 / self.baud * 1.05 + 0.002)

    def finish(self):
        try:
            self.ser.close()
        except Exception:
            pass
        return {"total": str(self.sent), "sha256": "none"}


def run(link, out, argv=None, a=None, rates=RATES, total=1 << 20, seed=101, sender=None,
        out_dir=None, bitstream=None, rx_pin=HW_RX_PIN):
    ev = devbus.Evidence("uart_debugprobe", out, argv, out_dir, bitstream,
                         "UART receive rerun: debugprobe (unmodified) on the XIAO RP2040 -> Chronium uart_rx",
                         "Seeed XIAO RP2040 running raspberrypi/debugprobe-v2.3.1: UART TX GP4 (D9) -> "
                         f"Chronium input pin {rx_pin} (JC1)")
    if a is not None:
        peer.record(ev, a, "uart_xiao")
    ev.notes.append("Earlier run, kept published: test/board/2026-12-09-xiao-uart-hw-reverse "
                    "(verdict FAIL: stray bytes before one block at 1,562,500 Bd in a warm run).")
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip)
    ev.log(f"sender ({getattr(a, 'peer_board', None) or 'debugprobe on a XIAO RP2040'}) UART TX -> Chronium uart_rx on pin {rx_pin}"
           + (" (JC1)" if rx_pin == 9 else ""))
    results = []
    try:
        for i, baud in enumerate(rates):
            results.append(run_reverse(chip, link, baud, total, seed + i, sender, ev, hz,
                                       rx_pin=rx_pin))
    except RuntimeError as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result={"go": False, "error": str(e)}, rates=results)
        return 1
    go = len(results) == len(rates) and all(r["go"] for r in results)
    rule = "the GO rule (docs/board-txrx.md)"
    for k in ("byte_errors", "framing_blocks", "rx_overflow_blocks", "short_blocks", "stray_bytes"):
        ev.limit(f"{k.replace('_', ' ')}, every rate", 0, 0, "", rule, ["rates"], k)
    ev.limit("bytes received, every rate", total, total, "", rule, ["rates"], "bytes_received")
    ev.log(("GO" if go else "NO-GO") + f": {len(rates)} rates x {total:,} bytes, sender -> Chronium")
    ev.save(result={"go": go}, rates=results)
    return 0 if go else 1


def main(argv=None, link=None, out=None, sender=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.uart_debugprobe",
                                description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--uart", help="the debugprobe's UART port (its second /dev/cu.usbmodem*)")
    p.add_argument("--bytes", type=int, default=1 << 20, help="bytes per rate (default 1 MiB)")
    p.add_argument("--rates", default=",".join(map(str, RATES)), help="nominal rates, comma separated")
    p.add_argument("--seed", type=int, default=101, help="seed of the first rate (+1 per rate)")
    p.add_argument("--rx-pin", type=int, default=HW_RX_PIN, help="Chronium input pin (default 9 = JC1)")
    peer.add_args(p, "uart_xiao")
    a = p.parse_args(argv)
    rates = [int(x) for x in a.rates.split(",") if x]
    if sender is None:
        port = a.uart or a.peer_port
        if not port:
            raise SystemExit("give --uart: the debugprobe's UART port")

        def sender(baud, total):
            return DebugprobeSender(port, baud, total)
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], a, rates, a.bytes, a.seed, sender,
               a.out, a.bit, a.rx_pin)


if __name__ == "__main__":
    sys.exit(main())
