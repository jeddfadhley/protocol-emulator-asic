"""Chronium as a UART transmitter into a Seeed XIAO RP2040: 1 MiB of seeded
random bytes at each of three rates, checked byte for byte.

    cd sw
    python3 -m pemu.xiao_uart                     # 1 MiB at 115200, 230400, 1562500 (nominal)
    python3 -m pemu.xiao_uart --bytes 65536 --rates 1562500
    python3 -m pemu.xiao_uart --hw [--direction forward|reverse|both] [--rx-pin 9]

--hw uses the XIAO's hardware UARTs (sw/xiao/uart_hw.py, docs/real-devices.md):
forward Chronium pin 12 (JB7) -> XIAO D3 (GP29, UART0 RX); reverse XIAO D9
(GP4, UART1 TX) -> Chronium pin 9 (JC1, ui_in[1], no pull-up) running uart_rx.pasm
into packet RAM. The 9 Dec runs (test/board/2026-12-09-xiao-uart-hw-reverse,
verdict FAIL) were made with --rx-pin 9; pin 9 is now the default.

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
from .model import (A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_FLAG_CLR, A_FLAGS, A_PIN_OE, A_PIN_SET,
                    A_RAM_ADDR, A_RAM_DATA, R_FIFO, R_STATUS, engine_base)
from .scenarios import program

TX_PIN = 7                       # JA10, uio[7]
HW_TX_PIN = 12                   # --hw forward: JB7, uo_out[4] -> XIAO D3 (GP29, UART0 RX)
HW_RX_PIN = 9                    # --hw reverse (--rx-pin): JC1, ui_in[1] <- XIAO D9 (GP4, UART1 TX)
                                 # (docs/fpga.md pin map; the 9 Dec runs used --rx-pin 9)
HW_BLOCK = 8192                  # --hw forward: bytes per XIAO block (32-bit DMA words: 32 KB)
REV_BLOCK = 1024                 # --hw reverse: bytes per block (one packet-RAM fill)
STRAY_EVENTS_MAX = 256           # reverse: stray-byte events kept in run.json and the log (all are counted)
HALF = 512                       # words per DMA half (packet RAM: 1,024 words)
BLOCK = 16384                    # bytes per XIAO DMA block
RATES = (115200, 230400, 1_562_500)
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "xiao", "uart_rx.py")
HW_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "xiao", "uart_hw.py")


def rp2040_baud(baud, clk=125e6):
    """(IBRD, FBRD, actual baud) the RP2040's PL011 gets for `baud` (pico-sdk
    uart_set_baudrate: 16x oversampling, 1/64 fractional divider)."""
    div = int(8 * clk) // int(baud) + 1
    ib, fb = div >> 7, (div & 0x7F) >> 1
    if ib == 0:
        ib, fb = 1, 0
    elif ib >= 65535:
        ib, fb = 65535, 0
    return ib, fb, clk * 4 / (64 * ib + fb)


class UartStream:
    """uart_tx on engine 0, pin 7, fed from the packet RAM by DMA0."""

    def __init__(self, chip, link, baud, hz, pin=TX_PIN):
        self.chip, self.link = chip, link
        div, self.baud = uart_divider(baud, hz)
        cfg = EngineConfig(clkdiv=div, out_base=pin, set_base=pin, set_count=1,
                           out_right=True, x=7)
        chip.write(A_CTRL, 0)
        for a, v in setup_writes(0, program("uart_tx"), 0, cfg):
            chip.write(a, v)
        chip.write(A_PIN_SET, 1 << pin)             # idle high before the pin is driven
        if pin < 8:                                 # uio; pins 8-14 (uo_out) are always driven
            chip.write(A_PIN_OE, 1 << pin)
        chip.write(A_CTRL, ctrl(enable=1, restart=1))
        self.half = 0
        self.running = False

    def _put(self, base, data):
        self.chip.write(A_RAM_ADDR, base)
        words = bytearray(2 * len(data))
        words[1::2] = data
        for i in range(0, len(words), 512):     # 256 words a transaction: under fpga.MAX_CHUNK
            self.link.transfer(bytes([A_RAM_DATA]) + bytes(words[i:i + 512]))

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


def parse_block(lines, k, tag="UARTRX"):
    """Read '<tag> DATA k ...' lines up to '<tag> END k ...' -> (bytes, info)."""
    got = bytearray()
    for line in lines:
        p = line.split()
        if len(p) < 3 or p[0] != tag:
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


XIAO_ERRORS = ("framing", "stall", "parity", "break", "overrun", "oeris")


def run_rate(chip, link, baud, total, seed, receiver, ev, hz, block=BLOCK, pin=TX_PIN):
    stream = UartStream(chip, link, baud, hz, pin)
    data = random.Random(seed).randbytes(total)
    rx = receiver(stream.baud, total, block)
    ev.log(f"{stream.baud:,.0f} baud: {total:,} bytes, seed {seed}, XIAO says "
           + " ".join(getattr(rx, "hello", [])[2:]))
    got, framing, stalls, bad, t0 = bytearray(), 0, 0, 0, time.monotonic()
    errs = dict.fromkeys(XIAO_ERRORS, 0)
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
        for key in XIAO_ERRORS:
            errs[key] += info.get(key, 0)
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
         "xiao_script_sha256": getattr(rx, "script_sha256", None), "seed": seed,
         "direction": "chip -> XIAO", "chip_pin": pin, "xiao_errors": errs,
         "xiao_hello": getattr(rx, "hello", None)}
    r["go"] = (bad == 0 and not any(errs.values()) and len(got) == total
               and sent_sha == got_sha and done.get("sha256") in (got_sha, "none", None))
    ev.log(f"{'GO' if r['go'] else 'NO-GO'} {stream.baud:,.0f} baud: {len(got):,}/{total:,} bytes, "
           f"{bad} byte errors, {framing} framing errors, {stalls} FIFO stalls, "
           + (f"{errs['parity']} parity, {errs['break']} break, "
              f"{errs['overrun'] + errs['oeris']} overrun, " if pin != TX_PIN else "")
           + f"SHA-256 {'equal' if sent_sha == got_sha else 'DIFFERENT'} ({got_sha[:16]}...), "
           f"{dt:.1f} s")
    return r


class RawRepl:
    """MicroPython's raw REPL over the XIAO's USB serial port (the protocol
    mpremote uses): runs a script without waiting for it, then gives its
    stdout line by line and lets the Mac write lines to its stdin."""

    def __init__(self, port, script, ser=None):
        if ser is None:
            import serial
            ser = serial.Serial(port, 115200, timeout=60)
        self.ser = ser
        ser.write(b"\r\x03\x03")                  # stop whatever runs
        time.sleep(0.2)
        ser.reset_input_buffer()
        ser.write(b"\r\x01")                       # raw REPL
        self._until(b"raw REPL; CTRL-B to exit\r\n>")
        data = script.encode()
        for i in range(0, len(data), 256):          # mpremote's pacing
            ser.write(data[i:i + 256])
            time.sleep(0.01)
        ser.write(b"\x04")
        self._until(b"OK")
        self.buf = b""

    def _until(self, token, timeout=10):
        got, t0 = b"", time.monotonic()
        while not got.endswith(token):
            c = self.ser.read(1)
            if not c and time.monotonic() - t0 > timeout:
                raise RuntimeError(f"XIAO raw REPL: no {token!r} (got {got[-80:]!r})")
            got += c
        return got

    def __iter__(self):
        return self

    def __next__(self):
        while b"\n" not in self.buf:
            c = self.ser.read(max(1, min(4096, getattr(self.ser, "in_waiting", 0) or 1)))
            if not c:
                raise StopIteration
            self.buf += c
            if b"\x04" in self.buf:                 # the script ended: '\x04' error '\x04>'
                text, _, err = self.buf.partition(b"\x04")
                if text:
                    self.buf = b"\x04" + err
                    return text.decode(errors="replace") + "\n"
                err = err.decode(errors="replace").strip("\x04>\r\n ")
                if not err:
                    raise StopIteration
                raise RuntimeError("XIAO script ended: " + err)
        line, _, self.buf = self.buf.partition(b"\n")
        return line.decode(errors="replace").rstrip("\r") + "\n"

    def write_line(self, text):
        self.ser.write(text.encode() + b"\n")

    def close(self):
        try:
            self.ser.write(b"\r\x02")             # back to the friendly REPL
            self.ser.close()
        except Exception:
            pass


def _hw_script(cfg):
    with open(HW_SCRIPT) as f:
        src = f.read()
    script = "CFG = " + repr(cfg) + "\n" + src
    return script, hashlib.sha256(script.encode()).hexdigest()


def _expect(lines, kind, tag="UARTHW"):
    for line in lines:
        p = line.split()
        if len(p) >= 2 and p[0] == tag:
            if p[1] == kind:
                return p
            raise RuntimeError(f"XIAO: expected {kind}, got {line.strip()}")
    raise RuntimeError(f"XIAO: no {kind} line (output ended)")


class XiaoHwReceiver(XiaoReceiver):
    """Forward: sw/xiao/uart_hw.py, UART0 RX on GP29 (D3), DMA of 32-bit
    UARTDR words so every byte's FE/PE/BE/OE bits are counted."""

    def __init__(self, port, baud, total, block=HW_BLOCK, timeout_ms=20000, ser=None):
        cfg = {"mode": "forward", "baud": round(baud), "bytes": total, "block": block,
               "timeout_ms": timeout_ms}
        self.script, self.script_sha256 = _hw_script(cfg)
        self.repl = RawRepl(port, self.script, ser)
        self.lines = self.repl
        self.hello = self._expect("HELLO")

    def _expect(self, kind, timeout=60):
        return _expect(self.lines, kind)

    def result(self, k):
        return parse_block(self.lines, k, "UARTHW")

    def finish(self):
        p = self._expect("DONE")
        self.repl.close()
        return dict(kv.split("=", 1) for kv in p[2:])


class XiaoHwSender:
    """Reverse: sw/xiao/uart_hw.py, UART1 TX on GP4 (D9), DMA into UARTDR;
    the Mac hands it each block on stdin and it says when the block is out."""

    def __init__(self, port, baud, total, ser=None):
        cfg = {"mode": "reverse", "baud": round(baud), "bytes": total}
        self.script, self.script_sha256 = _hw_script(cfg)
        self.repl = RawRepl(port, self.script, ser)
        self.hello = _expect(self.repl, "HELLO")
        self.k = 0

    def send(self, k, data):
        _expect(self.repl, "WAIT")
        self.repl.write_line(f"SEND {k} " + base64.b64encode(data).decode())
        p = _expect(self.repl, "SENT")
        if int(p[2]) != k or int(p[3]) != len(data):
            raise RuntimeError(f"XIAO sent block {p[2]} ({p[3]} bytes), expected {k} ({len(data)})")

    def finish(self):
        _expect(self.repl, "WAIT")
        self.repl.write_line("QUIT")
        p = _expect(self.repl, "DONE")
        self.repl.close()
        return dict(kv.split("=", 1) for kv in p[2:])


def run_reverse(chip, link, baud, total, seed, sender, ev, hz, block=None, rx_pin=HW_RX_PIN):
    """XIAO UART1 TX -> Chronium pin `rx_pin` (default 9, JC1), uart_rx.pasm on engine 0, an RX DMA
    filling the packet RAM from word 0; the Mac reads each block back."""
    block = block or REV_BLOCK
    div, actual = uart_divider(baud, hz)
    cfg = EngineConfig(clkdiv=div, in_base=rx_pin, jmp_pin=rx_pin, in_right=True)
    chip.write(A_CTRL, 0)
    for a, v in setup_writes(0, program("uart_rx"), 0, cfg):
        chip.write(a, v)
    chip.write(A_FLAG_CLR, 1)
    status = engine_base(0) + R_STATUS
    chip.write(A_CTRL, ctrl(enable=1, restart=1, flush=1))   # restart alone keeps the RX FIFO
    chip.write(status, 1 << 13)                               # clear a sticky RX_OVERFLOW
    data = random.Random(seed).randbytes(total)
    tx = sender(actual, total)
    ev.log(f"{actual:,.0f} baud (sender -> Chronium pin {rx_pin}): {total:,} bytes, seed {seed}, "
           "sender says " + (" ".join(getattr(tx, "hello", [])[2:]) or "nothing (fixed-function sender)"))
    got, bad, framing, ovf, short, t0 = bytearray(), 0, 0, 0, 0, time.monotonic()
    stray, stray_blocks, stray_events = 0, 0, []
    wait = devbus.sleeper(link)
    t_prev = None                                    # when the previous block's DMA ended
    for k, i in enumerate(range(0, total, block)):
        part = data[i:i + block]
        lvl = chip.read(status) >> 8 & 7             # bytes in the RX FIFO before this block is sent
        if lvl:                                      # counted, then dropped, so one stray byte
            stray += lvl                             # cannot shift every later block
            stray_blocks += 1
            now = time.monotonic()
            # Logging only: pop the waiting words (the FIFO port, 0xF) so their values are kept;
            # the flush below still drops anything left or arriving meanwhile.
            words = [chip.read(engine_base(0) + R_FIFO) for _ in range(lvl)]
            e = {"block": k, "count": lvl, "hex": " ".join(f"{w & 0xFF:02x}" for w in words),
                 "words": [f"{w:04x}" for w in words],
                 "seconds_since_previous_block": None if t_prev is None else round(now - t_prev, 6),
                 "seconds_since_start": round(now - t0, 6)}
            if len(stray_events) < STRAY_EVENTS_MAX:
                stray_events.append(e)
            if stray_blocks <= STRAY_EVENTS_MAX:
                ev.log(f"  stray before block {k}: {lvl} byte(s) {e['hex']} (words {' '.join(e['words'])}), "
                       + ("first block" if t_prev is None else
                          f"{e['seconds_since_previous_block'] * 1e3:.3f} ms after block {k - 1} ended"))
            chip.write(A_CTRL, ctrl(enable=1, flush=1))
        chip.write(A_DMA0_ADDR, 0x8000)              # RX, from word 0
        chip.write(A_DMA0_COUNT, len(part))
        tx.send(k, part)
        left, t1 = chip.read(A_DMA0_COUNT), time.monotonic()
        while left and time.monotonic() - t1 < 1.0:  # the last word's DMA, or bytes lost
            wait(20 / actual)
            left = chip.read(A_DMA0_COUNT)
        words = chip.ram_read(0, len(part) - left) if len(part) > left else []
        b = bytes(w & 0xFF for w in words)
        got += b
        bad += sum(x != y for x, y in zip(b, part)) + abs(len(part) - len(b))
        if chip.read(A_FLAGS) & 1:
            framing += 1
            chip.write(A_FLAG_CLR, 1)
        if chip.read(status) >> 13 & 1:              # sticky: one count per event, then cleared
            ovf += 1
            chip.write(status, 1 << 13)
        if left:
            short += 1
            chip.write(A_DMA0_COUNT, 0)
        if (k + 1) % 64 == 0:
            ev.log(f"  {len(got):,} bytes, {bad} wrong so far")
        if left == len(part):
            ev.log(f"  block {k}: nothing arrived; stopping this rate")
            break
        t_prev = time.monotonic()
    dt = time.monotonic() - t0
    done = tx.finish()
    sent_sha, got_sha = hashlib.sha256(data).hexdigest(), hashlib.sha256(got).hexdigest()
    r = {"direction": "sender -> chip", "chip_pin": rx_pin, "baud": actual,
         "bytes_sent": total, "bytes_received": len(got), "byte_errors": bad,
         "framing_blocks": framing, "rx_overflow_blocks": ovf, "short_blocks": short, "stray_bytes": stray, "stray_blocks": stray_blocks,
         "stray_events": stray_events, "stray_events_truncated": stray_blocks > len(stray_events),
         "sha256_sent": sent_sha, "sha256_received": got_sha, "sha256_xiao": done.get("sha256"),
         "xiao_bytes_sent": int(done.get("total", -1)), "seconds": round(dt, 2),
         "average_bytes_per_s": round(len(got) / dt) if dt else None,
         "xiao_script_sha256": getattr(tx, "script_sha256", None),
         "xiao_hello": getattr(tx, "hello", None), "seed": seed,
         "link_retries": getattr(chip, "link_retries", 0)}
    r["go"] = (bad == 0 and framing == 0 and ovf == 0 and short == 0 and stray == 0 and len(got) == total
               and sent_sha == got_sha and done.get("sha256") in (sent_sha, "none", None))
    ev.log(f"{'GO' if r['go'] else 'NO-GO'} {actual:,.0f} baud sender -> chip: {len(got):,}/{total:,} "
           f"bytes, {bad} byte errors, {framing} blocks with a framing error, {ovf} with an RX "
           f"overflow, {short} short, {stray} stray bytes before a block ({stray_blocks} blocks), SHA-256 {'equal' if sent_sha == got_sha else 'DIFFERENT'} "
           f"({got_sha[:16]}...), {dt:.1f} s")
    return r


def run(link, out, argv=None, rates=RATES, total=1 << 20, seed=1, receiver=None, out_dir=None,
        bitstream=None, block=BLOCK, hw=False, direction="forward", sender=None, rx_pin=HW_RX_PIN,
        notes=None):
    if hw:
        title = ("Chronium UART and an RP2040's hardware UARTs, "
                 + {"forward": "Chronium -> XIAO", "reverse": "XIAO -> Chronium",
                    "both": "both ways"}[direction] + f", {len(rates)} rates")
        probe = ("Seeed XIAO RP2040 running sw/xiao/uart_hw.py (hardware UART0 RX / UART1 TX + DMA): "
                 f"D3 (GP29) <- Chronium pin 12 (JB7), D9 (GP4) -> Chronium pin {rx_pin}")
    else:
        title = "Chronium UART received by an RP2040 PIO receiver, 3 rates"
        probe = ("Seeed XIAO RP2040 running sw/xiao/uart_rx.py (PIO UART RX + DMA) on GP3 (D10), "
                 "Chronium pin 7 (JA10)")
    ev = devbus.Evidence("xiao_uart", out, argv, out_dir, bitstream, title, probe)
    for n in notes or ():
        ev.notes.append(n)
    chip = devbus.open_chip(link)
    hz = ev.board(link, chip)
    if not hw:
        ev.log("Chronium uart_tx on JA10 (pin 7) -> XIAO D10 (GP3), PIO UART RX + DMA")
    fwd = not hw or direction in ("forward", "both")
    rev = hw and direction in ("reverse", "both")
    if hw and fwd:
        ev.log("forward: Chronium uart_tx on JB7 (pin 12) -> XIAO D3 (GP29), hardware UART0 RX + DMA")
    if rev:
        ev.log(f"reverse: XIAO D9 (GP4), hardware UART1 TX + DMA -> Chronium uart_rx on pin {rx_pin}"
               + (" (JC1)" if rx_pin == 9 else ""))
    results = []
    try:
        for i, baud in enumerate(rates):
            if fwd:
                results.append(run_rate(chip, link, baud, total, seed + i, receiver, ev, hz, block,
                                        HW_TX_PIN if hw else TX_PIN))
            if rev:
                results.append(run_reverse(chip, link, baud, total, seed + 100 + i, sender, ev, hz,
                                           rx_pin=rx_pin))
    except RuntimeError as e:
        ev.log(f"NO-GO: {e}")
        ev.save(result={"go": False, "error": str(e)}, rates=results)
        return 1
    n = len(rates) * (fwd + rev)
    go = len(results) == n and all(r["go"] for r in results)
    rule = "the GO rule (docs/real-devices.md)"
    keys = set().union(*(r.keys() for r in results)) if results else set()
    for k in ("byte_errors", "framing_errors", "rx_fifo_stalls", "framing_blocks",
              "rx_overflow_blocks", "short_blocks", "stray_bytes"):
        if k in keys:
            ev.limit(f"{k.replace('_', ' ')}, every rate", 0, 0, "", rule, ["rates"], k)
    ev.limit("bytes received, every rate", total, total, "", rule, ["rates"], "bytes_received")
    for i, r in enumerate(results):
        asked = rates[i // (fwd + rev)]
        ev.limit(f"UART rate {i + 1} (from the divider, not measured on the wire) vs {asked:,} Bd +-2.3 %",
                 round(asked * 0.977, 1), round(asked * 1.023, 1), "bit/s",
                 "8N1, 16x oversampling: (0.5 - 1/16) / 9.5 = 4.6 % in all, half to the sender",
                 ["rates", i, "baud"])
    ev.log(("GO" if go else "NO-GO") + f": {len(rates)} rates x {total:,} bytes"
           + (f" x {fwd + rev} direction(s)" if hw else ""))
    ev.save(result={"go": go}, rates=results)
    return 0 if go else 1


def main(argv=None, link=None, out=None, receiver=None, sender=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(prog="python3 -m pemu.xiao_uart", description=__doc__.split("\n")[0])
    devbus.common_args(p)
    p.add_argument("--xiao", help="XIAO serial port (default: the first /dev/cu.usbmodem*)")
    p.add_argument("--bytes", type=int, default=1 << 20, help="bytes per rate (default 1 MiB)")
    p.add_argument("--rates", default=",".join(map(str, RATES)),
                   help="nominal baud rates, comma separated")
    p.add_argument("--seed", type=int, default=1,
                   help="seed of the first rate (+1 per rate; reverse blocks use seed + 100)")
    p.add_argument("--hw", action="store_true",
                   help="the XIAO's hardware UARTs (sw/xiao/uart_hw.py): forward Chronium pin 12 "
                        "(JB7) -> D3/GP29 UART0 RX, reverse D9/GP4 UART1 TX -> --rx-pin (JC1)")
    p.add_argument("--rx-pin", type=int, default=HW_RX_PIN,
                   help="with --hw: Chronium input pin the XIAO's GP4 is wired to (default 9 = "
                        "JC1, ui_in[1])")
    p.add_argument("--direction", choices=("forward", "reverse", "both"), default="both",
                   help="with --hw: which way the bytes go (default both)")
    p.add_argument("--note", action="append", default=[],
                   help="a line for the witness's notes (e.g. 'JC1 has a 10 kOhm pull-up to 3.3 V', "
                        "'XIAO reset before the run'); repeat for more")
    a = p.parse_args(argv)
    rates = [int(x) for x in a.rates.split(",") if x]
    xport = None
    if (receiver is None or sender is None) and link is None:
        xport = find_xiao(a.xiao)
    if receiver is None:
        def receiver(baud, total, block):
            if a.hw:
                return XiaoHwReceiver(xport, baud, total, HW_BLOCK)
            return XiaoReceiver(xport, baud, total, block)
    if sender is None:
        def sender(baud, total):
            return XiaoHwSender(xport, baud, total)
    lk = devbus.connect(a, link)
    return run(lk, out, argv if argv is not None else sys.argv[1:], rates, a.bytes, a.seed,
               receiver, a.out, a.bit, HW_BLOCK if a.hw else BLOCK, a.hw, a.direction, sender, a.rx_pin,
               a.note)


if __name__ == "__main__":
    sys.exit(main())
