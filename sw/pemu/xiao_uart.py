"""Chronium as a UART transmitter into a Seeed XIAO RP2040: 1 MiB of seeded
random bytes at each of three rates, checked byte for byte.

    cd sw
    python3 -m pemu.xiao_uart                     # 1 MiB at 115200, 230400, 1562500 (nominal)
    python3 -m pemu.xiao_uart --bytes 65536 --rates 1562500

Wiring (docs/real-devices.md): XIAO D10 (GP3) <- Basys 3 JA10 (Chronium pin 7),
XIAO GND <- a Basys 3 Pmod GND. This is the wire the board captures use.

Chronium runs sw/programs/uart_tx.pasm on engine 0, pin 7 (8N1), fed by DMA
from two 512-word halves of the packet RAM that the Mac refills; the XIAO
runs sw/xiao/uart_rx.py (the MicroPython rp2 PIO UART RX example's program,
with DMA into a 16 KB buffer). For each block the Mac waits until the XIAO
says it is armed, sends the block, and reads it back from the XIAO's USB
output. The rates are Chronium's exact dividers from 50 MHz: 115,741,
231,481 and 1,562,500 baud. The 1 Mbaud serial link carries 2 bytes per UART
byte (one 16-bit RAM word each), so the average rate is limited to about
45-50 kB/s; at 1.5625 MBd there are idle gaps between the halves, which is
legal UART.

Exit status 0 = GO (every rate: 0 byte errors, 0 framing errors, 0 RX FIFO
stalls, SHA-256 equal), 1 = NO-GO.
"""

import argparse
import base64
import hashlib
import os
import random
import subprocess
import sys
import tempfile
import time

from . import devbus
from .host import EngineConfig, ctrl, setup_writes
from .lab import uart_divider
from .model import A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_PIN_OE, A_PIN_SET, A_RAM_ADDR, A_RAM_DATA
from .scenarios import program

TX_PIN = 7                       # JA10, uio[7]
HALF = 512                       # words per DMA half (packet RAM: 1,024 words)
BLOCK = 16384                    # bytes per XIAO DMA block
RATES = (115200, 230400, 1_562_500)
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "xiao", "uart_rx.py")


class UartStream:
    """uart_tx on engine 0, pin 7, fed from the packet RAM by DMA0."""

    def __init__(self, chip, link, baud, hz):
        self.chip, self.link = chip, link
        div, self.baud = uart_divider(baud, hz)
        cfg = EngineConfig(clkdiv=div, out_base=TX_PIN, set_base=TX_PIN, set_count=1,
                           out_right=True, x=7)
        chip.write(A_CTRL, 0)
        for a, v in setup_writes(0, program("uart_tx"), 0, cfg):
            chip.write(a, v)
        chip.write(A_PIN_SET, 1 << TX_PIN)          # idle high before the pin is driven
        chip.write(A_PIN_OE, 1 << TX_PIN)
        chip.write(A_CTRL, ctrl(enable=1, restart=1))
        self.half = 0
        self.running = False

    def _put(self, base, data):
        self.chip.write(A_RAM_ADDR, base)
        words = bytearray(2 * len(data))
        words[1::2] = data
        self.link.transfer(bytes([A_RAM_DATA]) + bytes(words))

    def _wait(self):
        while self.chip.read(A_DMA0_COUNT):
            pass

    def send(self, data):
        """Every byte of `data`, in order; returns when the last stop bit is out."""
        for i in range(0, len(data), HALF):
            part = data[i:i + HALF]
            base = self.half * HALF
            self._put(base, part)
            if self.running:
                self._wait()
            self.chip.write(A_DMA0_ADDR, base)
            self.chip.write(A_DMA0_COUNT, len(part))
            self.running = True
            self.half ^= 1
        self._wait()
        self.running = False
        devbus.sleeper(self.link)(6 * 10 / self.baud)   # TX FIFO (4) + the shift register


class XiaoReceiver:
    """sw/xiao/uart_rx.py on the XIAO, through mpremote; reads its stdout."""

    def __init__(self, port, baud, total, block=BLOCK, timeout_ms=20000):
        with open(SCRIPT) as f:
            src = f.read()
        cfg = {"baud": round(baud), "bytes": total, "block": block, "timeout_ms": timeout_ms}
        self.script = "CFG = " + repr(cfg) + "\n" + src
        self.script_sha256 = hashlib.sha256(self.script.encode()).hexdigest()
        d = tempfile.mkdtemp(prefix="xiao-uart-")
        path = os.path.join(d, "uart_rx_run.py")
        with open(path, "w") as f:
            f.write(self.script)
        self.proc = subprocess.Popen(["mpremote", "connect", port, "run", path],
                                     stdout=subprocess.PIPE, text=True, bufsize=1)
        self.lines = self.proc.stdout
        self.hello = self._expect("HELLO")

    def _expect(self, kind, timeout=60):
        t0 = time.monotonic()
        for line in self.lines:
            parts = line.split()
            if len(parts) >= 2 and parts[0] == "UARTRX":
                if parts[1] == kind or kind == "*":
                    return parts
                if parts[1] not in ("DATA",):
                    raise RuntimeError(f"XIAO: expected {kind}, got {line.strip()}")
            if time.monotonic() - t0 > timeout:
                break
        raise RuntimeError(f"XIAO: no {kind} line (stdout closed or timed out)")

    def ready(self, k):
        p = self._expect("READY")
        if int(p[2]) != k:
            raise RuntimeError(f"XIAO armed block {p[2]}, expected {k}")
        return int(p[3])

    def result(self, k):
        return parse_block(self.lines, k)

    def finish(self):
        p = self._expect("DONE")
        self.proc.wait(timeout=30)
        return dict(kv.split("=", 1) for kv in p[2:])


def parse_block(lines, k):
    """Read 'UARTRX DATA k ...' lines up to 'UARTRX END k ...' -> (bytes, info)."""
    got = bytearray()
    for line in lines:
        p = line.split()
        if len(p) < 3 or p[0] != "UARTRX":
            continue
        if p[1] == "DATA" and int(p[2]) == k:
            got += base64.b64decode(p[3]) if len(p) > 3 else b""
        elif p[1] == "END" and int(p[2]) == k:
            info = {kv.split("=")[0]: int(kv.split("=")[1]) for kv in p[3:]}
            return bytes(got), info
        else:
            raise RuntimeError(f"XIAO: unexpected line {line.strip()}")
    raise RuntimeError(f"XIAO: output ended inside block {k}")


def find_xiao(port=None):
    from .boardprobe import xiao_port
    return xiao_port(port)


def run_rate(chip, link, baud, total, seed, receiver, ev, hz, block=BLOCK):
    stream = UartStream(chip, link, baud, hz)
    data = random.Random(seed).randbytes(total)
    rx = receiver(stream.baud, total, block)
    ev.log(f"{stream.baud:,.0f} baud: {total:,} bytes, seed {seed}, XIAO says "
           + " ".join(getattr(rx, "hello", [])[2:]))
    got, framing, stalls, bad, t0 = bytearray(), 0, 0, 0, time.monotonic()
    for k, i in enumerate(range(0, total, block)):
        part = data[i:i + block]
        n = rx.ready(k)
        if n != len(part):
            raise RuntimeError(f"XIAO expects {n} bytes in block {k}, the Mac has {len(part)}")
        stream.send(part)
        b, info = rx.result(k)
        got += b
        framing += info.get("framing", 0)
        stalls += info.get("stall", 0)
        bad += sum(x != y for x, y in zip(b, part)) + abs(len(part) - len(b))
        if (k + 1) % 8 == 0:
            ev.log(f"  {len(got):,} bytes, {bad} wrong so far")
        if len(b) < len(part):
            ev.log(f"  block {k}: only {len(b)} of {len(part)} bytes arrived; stopping this rate")
            break
    dt = time.monotonic() - t0
    done = rx.finish()
    sent_sha, got_sha = hashlib.sha256(data).hexdigest(), hashlib.sha256(got).hexdigest()
    r = {"baud": stream.baud, "bytes_sent": total, "bytes_received": len(got),
         "byte_errors": bad, "framing_errors": framing, "rx_fifo_stalls": stalls,
         "sha256_sent": sent_sha, "sha256_received": got_sha,
         "sha256_xiao": done.get("sha256"), "seconds": round(dt, 2),
         "average_bytes_per_s": round(len(got) / dt) if dt else None,
         "xiao_script_sha256": getattr(rx, "script_sha256", None), "seed": seed}
    r["go"] = (bad == 0 and framing == 0 and stalls == 0 and len(got) == total
               and sent_sha == got_sha and done.get("sha256") in (got_sha, "none", None))
    ev.log(f"{'GO' if r['go'] else 'NO-GO'} {stream.baud:,.0f} baud: {len(got):,}/{total:,} bytes, "
           f"{bad} byte errors, {framing} framing errors, {stalls} FIFO stalls, "
           f"SHA-256 {'equal' if sent_sha == got_sha else 'DIFFERENT'} ({got_sha[:16]}...), "
           f"{dt:.1f} s")
    return r


def run(link, out, argv=None, rates=RATES, total=1 << 20, seed=1, receiver=None, out_dir=None,
        bitstream=None, block=BLOCK):
    ev = devbus.Evidence("xiao_uart", out, argv, out_dir, bitstream,
                         "Chronium UART received by an RP2040 PIO receiver, 3 rates",
                         "Seeed XIAO RP2040 running sw/xiao/uart_rx.py (PIO UART RX + DMA) on GP3 (D10), "
                         "Chronium pin 7 (JA10)")
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip)
    ev.log("Chronium uart_tx on JA10 (pin 7) -> XIAO D10 (GP3), PIO UART RX + DMA")
    results = []
    try:
        for i, baud in enumerate(rates):
            results.append(run_rate(chip, link, baud, total, seed + i, receiver, ev, hz, block))
    except RuntimeError as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result={"go": False, "error": str(e)}, rates=results)
        return 1
    go = len(results) == len(rates) and all(r["go"] for r in results)
    rule = "the GO rule (docs/real-devices.md)"
    for k in ("byte_errors", "framing_errors", "rx_fifo_stalls"):
        ev.limit(f"{k.replace('_', ' ')}, every rate", 0, 0, "", rule, ["rates"], k)
    ev.limit("bytes received, every rate", total, total, "", rule, ["rates"], "bytes_received")
    for i, (asked, r) in enumerate(zip(rates, results)):
        ev.limit(f"UART rate {i + 1} (from the divider, not measured on the wire) vs {asked:,} Bd +-2.3 %",
                 round(asked * 0.977, 1), round(asked * 1.023, 1), "bit/s",
                 "8N1, 16x oversampling: (0.5 - 1/16) / 9.5 = 4.6 % in all, half to the sender",
                 ["rates", i, "baud"])
    ev.log(("GO" if go else "NO-GO") + f": {len(rates)} rates x {total:,} bytes")
    ev.save(result={"go": go}, rates=results)
    return 0 if go else 1


def main(argv=None, link=None, out=None, receiver=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.xiao_uart", description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--xiao", help="XIAO serial port (default: the first /dev/cu.usbmodem*)")
    p.add_argument("--bytes", type=int, default=1 << 20, help="bytes per rate (default 1 MiB)")
    p.add_argument("--rates", default=",".join(map(str, RATES)),
                   help="nominal baud rates, comma separated")
    p.add_argument("--seed", type=int, default=1, help="seed of the first rate (+1 per rate)")
    a = p.parse_args(argv)
    rates = [int(x) for x in a.rates.split(",") if x]
    if receiver is None:
        xport = find_xiao(a.xiao)

        def receiver(baud, total, block):
            return XiaoReceiver(xport, baud, total, block)
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], rates, a.bytes, a.seed,
               receiver, a.out, a.bit)


if __name__ == "__main__":
    sys.exit(main())
