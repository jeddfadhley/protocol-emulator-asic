"""A small cycle-level RP2040 PIO simulator, and a model of a XIAO RP2040
running holysnippet/pico_eth (10BASE-T over PIO, BSD-3-Clause) on it.

The simulator assembles the real .pio source text (the instruction subset
pico_eth uses: jmp, wait, in, out, mov, set, irq, nop, push, pull, delays,
wrap) and runs it one system clock at a time: 2-flop input synchronisers,
IRQ flags, autopush/autopull (autopull also refills in the background, as
RP2040 does), joined FIFOs. It is not a general PIO model: no side-set, no
`out pins`, no FIFO-full stalls (the DMA keeps up in pico_eth).

`XiaoEth` wraps the three pico_eth state machines (eth_ser, eth_det,
eth_des, from pico/eth_pico/ethserdes.pio, a verbatim copy of upstream at a
pinned commit) and models the C side of picopioeth.c: the frame-end
interrupt (`_det_irq`), the FCS check, NLPs every 16 ms and `eth_hw_send`
(preamble, padding to 64 bytes, FCS, 50 us gap). lwIP itself is NOT
simulated: `reply()` answers ARP and ICMP echo the way lwIP does (it uses
sw/pemu/eth.py's `respond`). The bench run uses the real lwIP.
"""

import os
import random
import re
from collections import deque

from . import eth

PIO_FILE = os.path.join(os.path.dirname(__file__), "..", "..", "pico", "eth_pico", "ethserdes.pio")

_JMP_CONDS = {"!x", "x--", "!y", "y--", "x!=y", "pin", "!osre"}


class Instr:
    __slots__ = ("op", "args", "delay", "text")

    def __init__(self, op, args, delay, text):
        self.op, self.args, self.delay, self.text = op, args, delay, text


def _num(s):
    return int(s, 0)


def assemble(text):
    """{program name: (instrs, labels, wrap_target, wrap)}, addresses from 0."""
    progs = {}
    cur = None
    in_c = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("%"):
            in_c = not line.startswith("%}")
            continue
        if in_c:
            continue
        line = re.split(r";|//", line)[0].strip()
        if not line:
            continue
        if line.startswith(".program"):
            cur = {"instrs": [], "labels": {}, "wt": 0, "wrap": None}
            progs[line.split()[1]] = cur
            continue
        if line == ".wrap_target":
            cur["wt"] = len(cur["instrs"])
            continue
        if line == ".wrap":
            cur["wrap"] = len(cur["instrs"]) - 1
            continue
        if line.startswith("."):
            if line.startswith(".side_set"):
                raise NotImplementedError("side-set is not modelled")
            continue
        m = re.match(r"^(?:public\s+)?(\w+):\s*(.*)$", line)
        if m:
            cur["labels"][m.group(1)] = len(cur["instrs"])
            line = m.group(2).strip()
            if not line:
                continue
        delay = 0
        m = re.search(r"\[(\d+)\]\s*$", line)
        if m:
            delay = int(m.group(1))
            line = line[:m.start()].strip()
        toks = line.replace(",", " ").split()
        op = toks[0].lower()
        args = [t.lower() for t in toks[1:]]
        cur["instrs"].append(Instr(op, args, delay, line))
    out = {}
    for name, p in progs.items():
        wrap = p["wrap"] if p["wrap"] is not None else len(p["instrs"]) - 1
        out[name] = (p["instrs"], p["labels"], p["wt"], wrap)
    return out


class SM:
    def __init__(self, pio, prog, offset=0, name=""):
        instrs, labels, wt, wrap = prog
        self.pio, self.name = pio, name
        self.instrs, self.offset = instrs, offset
        self.labels = {k: v for k, v in labels.items()}
        self.wrap_target, self.wrap = wt, wrap
        self.pc = 0
        self.x = self.y = 0
        self.isr = self.isr_cnt = 0
        self.osr = 0
        self.osr_cnt = 32                  # empty
        self.delay = 0
        self.irq_waiting = False
        self.enabled = False
        self.txf = deque()
        self.rxf = deque()
        # config
        self.in_base = self.jmp_pin = self.set_base = 0
        self.set_count = 1
        self.in_right = self.out_right = True
        self.autopush = self.autopull = False
        self.push_th = self.pull_th = 32

    def addr(self, label):
        return self.labels[label] if not isinstance(label, int) else label

    def restart(self):
        self.isr = self.isr_cnt = 0
        self.osr_cnt = 32
        self.delay = 0
        self.irq_waiting = False

    def jump(self, label):
        """pio_sm_exec(jmp label): takes effect now."""
        self.pc = self.addr(label)
        self.delay = 0
        self.irq_waiting = False

    def _target(self, t):
        return self.labels[t] if t in self.labels else _num(t)

    def step(self):
        if not self.enabled:
            return
        if self.autopull and self.osr_cnt >= self.pull_th and self.txf:
            self.osr, self.osr_cnt = self.txf.popleft(), 0
        if self.delay:
            self.delay -= 1
            return
        ins = self.instrs[self.pc]
        nxt = self.wrap_target if self.pc == self.wrap else self.pc + 1
        op, a = ins.op, ins.args
        pio = self.pio
        if op == "jmp":
            cond = a[0] if len(a) == 2 else None
            take = True
            if cond == "!x":
                take = self.x == 0
            elif cond == "x--":
                take = self.x != 0
                self.x = (self.x - 1) & 0xFFFFFFFF
            elif cond == "!y":
                take = self.y == 0
            elif cond == "y--":
                take = self.y != 0
                self.y = (self.y - 1) & 0xFFFFFFFF
            elif cond == "x!=y":
                take = self.x != self.y
            elif cond == "pin":
                take = pio.sync(self.jmp_pin) == 1
            elif cond == "!osre":
                take = self.osr_cnt < self.pull_th
            elif cond is not None:
                raise NotImplementedError(ins.text)
            if take:
                nxt = self._target(a[-1])
        elif op == "wait":
            pol, src, idx = int(a[0]), a[1], int(a[2])
            if src == "pin":
                if pio.sync(self.in_base + idx) != pol:
                    return
            elif src == "gpio":
                if pio.sync(idx) != pol:
                    return
            elif src == "irq":
                if pio.irq[idx] != pol:
                    return
                if pol:
                    pio.irq[idx] = 0
            else:
                raise NotImplementedError(ins.text)
        elif op == "in":
            src, n = a[0], int(a[1])
            if src == "pins":
                data = 0
                for i in range(n):
                    data |= pio.sync(self.in_base + i) << i
            elif src == "x":
                data = self.x
            elif src == "y":
                data = self.y
            elif src == "null":
                data = 0
            else:
                raise NotImplementedError(ins.text)
            data &= (1 << n) - 1
            if self.in_right:
                self.isr = ((self.isr >> n) | (data << (32 - n))) & 0xFFFFFFFF if n < 32 else data
            else:
                self.isr = ((self.isr << n) | data) & 0xFFFFFFFF
            self.isr_cnt = min(32, self.isr_cnt + n)
            if self.autopush and self.isr_cnt >= self.push_th:
                self.rxf.append(self.isr)
                self.isr = self.isr_cnt = 0
        elif op == "out":
            dst, n = a[0], int(a[1])
            if self.autopull and self.osr_cnt >= self.pull_th:
                if not self.txf:
                    return                       # stall
                self.osr, self.osr_cnt = self.txf.popleft(), 0
            if self.out_right:
                data = self.osr & ((1 << n) - 1)
                self.osr >>= n
            else:
                data = (self.osr >> (32 - n)) & ((1 << n) - 1)
                self.osr = (self.osr << n) & 0xFFFFFFFF
            self.osr_cnt = min(32, self.osr_cnt + n)
            if dst == "x":
                self.x = data
            elif dst == "y":
                self.y = data
            elif dst != "null":
                raise NotImplementedError(ins.text)
        elif op == "mov":
            dst, src = a[0], a[1]
            inv = src.startswith("!") or src.startswith("~")
            src = src.lstrip("!~")
            v = {"x": self.x, "y": self.y, "isr": self.isr, "osr": self.osr, "null": 0,
                 "pins": pio.sync(self.in_base)}[src]
            if inv:
                v = ~v & 0xFFFFFFFF
            if dst == "x":
                self.x = v
            elif dst == "y":
                self.y = v
            elif dst == "isr":
                self.isr, self.isr_cnt = v, 0
            elif dst == "osr":
                self.osr, self.osr_cnt = v, 0
            else:
                raise NotImplementedError(ins.text)
        elif op == "set":
            dst, v = a[0], _num(a[1])
            if dst == "pins":
                for i in range(self.set_count):
                    pio.out[self.set_base + i] = (v >> i) & 1
            elif dst == "x":
                self.x = v
            elif dst == "y":
                self.y = v
            else:
                raise NotImplementedError(ins.text)
        elif op == "irq":
            mode, idx = (a[0], int(a[1])) if len(a) == 2 else ("set", int(a[0]))
            if mode == "set":
                pio.irq[idx] = 1
            elif mode == "clear":
                pio.irq[idx] = 0
            elif mode == "wait":
                if not self.irq_waiting:
                    pio.irq[idx] = 1
                    self.irq_waiting = True
                    pio.on_irq_wait(self, idx)
                    return
                if pio.irq[idx]:
                    return
                self.irq_waiting = False
            else:
                raise NotImplementedError(ins.text)
        elif op == "nop":
            pass
        elif op == "push":
            self.rxf.append(self.isr)
            self.isr = self.isr_cnt = 0
        elif op == "pull":
            if not self.txf:
                if "noblock" in a:
                    self.osr, self.osr_cnt = self.x, 0
                else:
                    return
            else:
                self.osr, self.osr_cnt = self.txf.popleft(), 0
        else:
            raise NotImplementedError(ins.text)
        self.pc = nxt
        self.delay = ins.delay


def pio_set_reg(v, in_right):
    """What ethserdes.pio's pio_set_y(v) leaves in Y: it shifts the nibbles
    of v into the ISR, most significant first, with `in y, 4` (so with a
    right-shifting ISR the nibble order comes out reversed), then mov y, isr."""
    isr = 0
    for i in range(7, -1, -1):
        nib = (v >> (4 * i)) & 0xF
        isr = (isr >> 4) | (nib << 28) if in_right else ((isr << 4) | nib) & 0xFFFFFFFF
    return isr


class Pio:
    """One PIO block: shared IRQ flags, GPIO outputs, synchronised inputs."""

    def __init__(self):
        self.irq = [0] * 8
        self.out = {}
        self.raw = {}
        self._s1 = {}
        self._s2 = {}
        self.sms = []

    def sync(self, pin):
        return self._s2.get(pin, 0)

    def on_irq_wait(self, sm, idx):
        pass

    def clock(self, inputs):
        """One system clock: inputs = {gpio: level} at this edge."""
        self._s2, self._s1 = self._s1, dict(inputs)
        for sm in self.sms:
            sm.step()


class XiaoEth(Pio):
    """XIAO RP2040 at 120 MHz running pico_eth. RX on `rx_pin`, TX- on
    `tx_neg_pin` (TX+ is tx_neg_pin + 1). `tx_invert` models
    gpio_set_outover(tx_neg_pin, INVERT): the TX- pin then carries TX+'s
    data (idle and NLPs stay at the inverted idle level, high), and
    `tx_level` is that pin; otherwise `tx_level` is TX+.

    Feed it with `run_to(t_ns, level_fn)`; read the TX pin with `tx_level`.
    """

    CLK_HZ = 120e6

    def __init__(self, mac, ip, rx_pin=29, tx_neg_pin=4, tx_invert=True, ppm=0.0,
                 phase_ns=0.0, jitter_ns=0.0, irq_us=1.5, lwip_us=40.0, seed=1,
                 boot_garp=True, pio_text=None):
        super().__init__()
        self.mac, self.ip = bytes(mac), bytes(ip)
        self.rx_pin, self.tx_neg = rx_pin, tx_neg_pin
        self.tx_invert = tx_invert
        self.period = 1e9 / self.CLK_HZ / (1 + ppm * 1e-6)
        self.t = phase_ns
        self.cycle = 0
        self.jitter = jitter_ns
        self.rng = random.Random(seed)
        self.irq_cycles = int(irq_us * 1e-6 * self.CLK_HZ)
        self.lwip_cycles = int(lwip_us * 1e-6 * self.CLK_HZ)
        progs = assemble(pio_text if pio_text is not None else open(PIO_FILE).read())
        self.ser = SM(self, progs["eth_ser"], name="ser")
        self.des = SM(self, progs["eth_des"], name="des")
        self.det = SM(self, progs["eth_det"], name="det")
        self.sms = [self.ser, self.des, self.det]   # ser_sm 0, des_sm 1, det_sm 2
        # eth_ser_program_init: set pins = TX-, TX+; shift right, autopull 8
        s = self.ser
        s.set_base, s.set_count = tx_neg_pin, 2
        s.out_right, s.autopull, s.pull_th = True, True, 8
        s.pc = 2
        self.out[tx_neg_pin] = self.out[tx_neg_pin + 1] = 0
        # eth_des_program_init: in/jmp pin = RX, shift right, autopush 8
        d = self.des
        d.in_base = d.jmp_pin = rx_pin
        d.in_right, d.autopush, d.push_th = True, True, 8
        d.pc = 1
        self.irq[4] = 1                    # pio_sm_exec(irq set 4)
        # eth_det_program_init: in/jmp pin = RX, shift right, no autopush; Y = pattern
        e = self.det
        e.in_base = e.jmp_pin = rx_pin
        e.in_right, e.autopush, e.push_th = True, False, 32
        e.pc = 2
        e.y = pio_set_reg(0x5555555D, e.in_right)
        for sm in self.sms:
            sm.enabled = True
        self.pending_irq = None
        self.rx_bytes = bytearray()
        self.frames = []                   # (t_ns, bytes incl FCS, fcs ok)
        self.diag = {"rx_raw_frames": 0, "rx_badcrc": 0, "rx_framing": 0, "tx_frames": 0, "nlps": 0}
        self.txq = deque()                 # (due cycle, frame without FCS)
        self.tx_busy = False
        self.last_tx = 0
        self.sent = []                     # (t_ns start, bytes incl FCS)
        self.tx_edges = deque([(0.0, self.tx_level())])
        self._last_tx_level = self.tx_level()
        if boot_garp:
            garp = eth.ethernet(eth.BROADCAST, self.mac, eth.ETH_ARP,
                                b"\x00\x01\x08\x00\x06\x04\x00\x01" + self.mac + self.ip
                                + bytes(6) + self.ip)
            self.txq.append((int(20e-6 * self.CLK_HZ), garp))

    # ----- pins -----

    def tx_level(self):
        if self.tx_invert:                       # TX- inverted: the wire to Chronium
            return self.out.get(self.tx_neg, 0) ^ 1
        return self.out.get(self.tx_neg + 1, 0)  # TX+ (the transformer's + side)

    def tx_at(self, t_ns):
        """TX pin level at time t_ns (edges kept for a few us)."""
        lvl = self.tx_edges[0][1]
        for t, v in self.tx_edges:
            if t <= t_ns:
                lvl = v
            else:
                break
        return lvl

    # ----- interrupts and the C side -----

    def on_irq_wait(self, sm, idx):
        if sm is self.det and idx == 0:
            self.pending_irq = self.cycle + self.irq_cycles

    def _det_irq(self):
        """picopioeth.c _det_irq: restart det and des, close the frame."""
        e, d = self.det, self.des
        e.restart()
        e.pc = e.labels["waitd0"]                # irq wait 0 completes once flag 0 is cleared
        d.restart()
        d.pc = 1                                 # des_pp_jmp: jmp des_offset + 1
        while d.rxf:
            self.rx_bytes.append((d.rxf.popleft() >> 24) & 0xFF)
        self.irq[0] = 0
        data = bytes(self.rx_bytes)
        self.rx_bytes = bytearray()
        self.diag["rx_raw_frames"] += 1
        if not (16 + 4 - 2 <= len(data) <= 16 + 1500 + 4):
            self.diag["rx_framing"] += 1
            return
        ok = eth.fcs_ok(data)
        self.frames.append((self.t, data, ok))
        if not ok:
            self.diag["rx_badcrc"] += 1
            return
        r = self.reply(data[:-4])
        if r is not None:
            self.txq.append((self.cycle + self.lwip_cycles, r))

    def reply(self, frame):
        """Stand-in for lwIP: ARP replies and ICMP echo replies only."""
        f = bytes(frame)
        if len(f) >= 24 and f[12:14] == b"\x08\x00" and f[23] != 1:
            return None
        return eth.respond(f, self.mac, self.ip)

    def _send(self, frame):
        """eth_hw_send: preamble + SFD, pad to 60, FCS; DMA into the TX FIFO;
        exec jmp next."""
        f = bytes(frame)
        if len(f) < 60:
            f += bytes(60 - len(f))
        f = eth.with_fcs(f)
        for b in eth.PREAMBLE + f:
            self.ser.txf.append(b * 0x01010101)  # 8-bit DMA writes are replicated
        self.ser.jump(5)                         # ser_offset + 0x05 = next
        self.tx_busy = True
        self.sent.append((self.t, f))
        self.diag["tx_frames"] += 1

    def _task(self):
        if self.pending_irq is not None and self.cycle >= self.pending_irq:
            self.pending_irq = None
            self._det_irq()
        while self.des.rxf:
            self.rx_bytes.append((self.des.rxf.popleft() >> 24) & 0xFF)
        if self.tx_busy and not self.ser.txf:
            self.tx_busy = False                 # DMA done (_ser_dma)
            self.last_tx = self.cycle
        if not self.tx_busy and self.txq and self.cycle >= self.txq[0][0] \
                and self.cycle - self.last_tx > 50e-6 * self.CLK_HZ:
            self._send(self.txq.popleft()[1])
        if not self.tx_busy and self.cycle - self.last_tx >= 16e-3 * self.CLK_HZ:
            self.ser.jump(1)                     # pio_jump_nlp
            self.last_tx = self.cycle
            self.diag["nlps"] += 1

    def run_to(self, t_ns, level_fn):
        """Run until t_ns. level_fn(t) gives the RX wire level at time t."""
        while self.t + self.period <= t_ns:
            self.t += self.period
            self.cycle += 1
            ts = self.t + (self.rng.uniform(-self.jitter, self.jitter) if self.jitter else 0.0)
            self.clock({self.rx_pin: level_fn(ts)})
            self._task()
            lv = self.tx_level()
            if lv != self._last_tx_level:
                self._last_tx_level = lv
                self.tx_edges.append((self.t, lv))
        while len(self.tx_edges) > 2 and self.tx_edges[1][0] < t_ns - 200:
            self.tx_edges.popleft()
