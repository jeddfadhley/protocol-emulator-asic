# Chronium board probe: MicroPython on a Seeed XIAO RP2040 (docs/board-probe.md).
#
# The XIAO is both the stimulus and a coarse timing probe. Its PIO samples
# pins once per system clock (5 ns at 200 MHz, 8 ns at 125 MHz). This is a
# sampled edge timer, not an oscilloscope: every number it reports is a
# whole number of samples.
#
# Run from the Mac with  python3 -m pemu.boardprobe ...  (sw/pemu/boardprobe.py),
# which prepends a line  CFG = {...}  to this file and runs it with mpremote.
#
# Pins (XIAO label = RP2040 GPIO):
#   D8  = GP2  reflex IN, driven by the XIAO          -> Basys JC3
#   D10 = GP3  reflex OUT, read (adjacent to GP2)     <- Basys JB2
#   D9  = GP4  DMX, driven by the XIAO                -> Basys JC2
#   GP5        DMX frame marker (not on a header pin; output only, read back)
#   D7  = GP1  WS2812 line, read                      <- Basys JB8
# The self-tests use GP20-GP24, which are not on the XIAO's headers, so
# they drive nothing that is wired.

try:
    CFG
except NameError:
    CFG = {}

MHZ = CFG.get("mhz", 200)
MODE = CFG.get("mode", "selftest")

IN_PIN, OUT_PIN = 2, 3
DMX_PIN, MARK_PIN, WS_PIN = 4, 5, 1
HEADER_PINS = (26, 27, 28, 29, 6, 7, 0, 1, 2, 4, 3)     # D0-D10
SELFTEST_PINS = (20, 21, 22, 23, 24)

REFLEX_WORDS = 4        # RX FIFO depth: 4 words captured back to back
CAP_WORDS = 4


# ---------- pure decoding (also imported by the Mac-side tests) ----------

def reflex_decode(words):
    """Four 32-bit words of `in pins, 2` samples (shift left, 16 per word):
    bit 0 = IN as read back at the XIAO pin, bit 1 = OUT. Returns
    (i_in, i_out, status): the first sample with IN low, the first sample
    after it with OUT high, and 'ok', 'out_high_before' (OUT was already
    high when IN fell), 'no_in_edge' or 'no_out_edge'."""
    s = []
    for w in words:
        for k in range(16):
            s.append((w >> (30 - 2 * k)) & 3)
    i_in = None
    for i in range(len(s)):
        if not s[i] & 1:
            i_in = i
            break
    if i_in is None or i_in == 0:
        return i_in, None, "no_in_edge"
    for i in range(i_in + 1):
        if s[i] & 2:
            return i_in, None, "out_high_before"
    for i in range(i_in + 1, len(s)):
        if s[i] & 2:
            return i_in, i, "ok"
    return i_in, None, "no_out_edge"


def cap_decode(words, level):
    """Four words of `in pins, 1` samples (shift left, 32 per word). Returns
    (index, status): the first sample equal to `level`, after at least one
    sample of the other level; status 'ok', 'early' (already at `level` in
    sample 0) or 'late' (never)."""
    n = 0
    for w in words:
        for k in range(32):
            b = (w >> (31 - k)) & 1
            if b == level:
                return (n, "ok") if n else (0, "early")
            n += 1
    return None, "late"


def hist_add(h, k):
    h[k] = h.get(k, 0) + 1


def pairs(h):
    """A histogram as [[key, count], ...]: MicroPython's json cannot write
    integer dict keys."""
    return sorted([k, v] for k, v in h.items())


# ---------- hardware ----------

def _hw():
    import machine
    import rp2
    from machine import Pin
    from rp2 import PIO, StateMachine, asm_pio
    return machine, rp2, Pin, PIO, StateMachine, asm_pio


def set_clock():
    machine = _hw()[0]
    machine.freq(MHZ * 1_000_000)
    f = machine.freq()
    return f


def quiet_pins():
    """Every header pin an input without pulls, so nothing is driven until a
    state machine takes its own pins."""
    Pin = _hw()[2]
    for g in HEADER_PINS:
        Pin(g, Pin.IN)


def make_reflex_cap():
    asm_pio, PIO = _hw()[5], _hw()[3]

    @asm_pio(set_init=PIO.OUT_HIGH, in_shiftdir=PIO.SHIFT_LEFT,
             autopush=True, push_thresh=32)
    def reflex_cap():
        set(pins, 1)                 # IN high
        set(x, 31)
        label("hi")
        jmp(x_dec, "hi")    [31]     # hold it high 1,024 cycles
        set(pins, 0)                 # IN falls on this cycle
        wrap_target()
        in_(pins, 2)                 # IN, OUT every cycle; autopush stalls when full
        wrap()
    return reflex_cap


def make_emu_reflex():
    """The chip's reflex program (sw/programs/reflex.pasm) on a XIAO state
    machine, for the self-test: one tick of its clock is the band width."""
    asm_pio, PIO = _hw()[5], _hw()[3]

    @asm_pio(set_init=PIO.OUT_LOW)
    def emu_reflex():
        wrap_target()
        set(pins, 0)
        wait(0, pin, 0)
        set(pins, 1)
        wait(1, pin, 0)
        wrap()
    return emu_reflex


def run_reflex(in_pin, out_pin, events, seconds, emu_hz=None):
    machine, rp2, Pin, PIO, StateMachine, asm_pio = _hw()
    import time
    sys_hz = machine.freq()
    Pin(out_pin, Pin.IN)
    sm = StateMachine(0, make_reflex_cap(), freq=sys_hz, set_base=Pin(in_pin),
                      in_base=Pin(in_pin))
    emu = None
    if emu_hz:
        emu = StateMachine(4, make_emu_reflex(), freq=emu_hz, set_base=Pin(out_pin),
                           in_base=Pin(in_pin))
        emu.active(1)
    hist, i_in_hist, bad = {}, {}, {}
    t_end = time.ticks_add(time.ticks_ms(), int(seconds * 1000))
    n = 0
    while n < events and time.ticks_diff(t_end, time.ticks_ms()) > 0:
        sm.active(0)
        while sm.rx_fifo():
            sm.get()
        sm.restart()
        sm.active(1)
        w = [sm.get() for _ in range(REFLEX_WORDS)]
        sm.active(0)
        i_in, i_out, st = reflex_decode(w)
        if st == "ok":
            hist_add(hist, i_out - i_in)
            hist_add(i_in_hist, i_in)
        else:
            hist_add(bad, st)
        n += 1
    sm.active(0)
    if emu:
        emu.active(0)
    return {"sys_hz": sys_hz, "events": n, "hist": pairs(hist), "i_in": pairs(i_in_hist),
            "bad": bad, "emu_hz": emu_hz}


def make_dmx_tx():
    asm_pio, PIO = _hw()[5], _hw()[3]

    @asm_pio(out_init=(PIO.OUT_HIGH, PIO.OUT_LOW), out_shiftdir=PIO.SHIFT_RIGHT,
             autopull=True, pull_thresh=32)
    def dmx_tx():
        out(pins, 2)                 # one DMX bit (bit 0) and the marker (bit 1) per tick
    return dmx_tx


def make_cap(mark):
    asm_pio, PIO = _hw()[5], _hw()[3]

    @asm_pio(in_shiftdir=PIO.SHIFT_LEFT, autopush=True, push_thresh=32)
    def cap():
        pull(block)                  # the delay, in cycles
        mov(x, osr)
        wait(0, gpio, mark)
        wait(1, gpio, mark)
        label("d")
        jmp(x_dec, "d")
        wrap_target()
        in_(pins, 1)
        wrap()
    return cap


def make_coarse(mark):
    asm_pio = _hw()[5]

    @asm_pio()
    def coarse():
        wait(0, gpio, mark)
        wait(1, gpio, mark)
        mov(x, invert(null))
        label("l")
        jmp(pin, "done")
        jmp(x_dec, "l")              # 2 cycles a count
        label("done")
        mov(isr, invert(x))
        push(noblock)
    return coarse


def make_emu_bridge(dmx, mark):
    """Self-test stand-in for the bridge: after the marker, wait for the DMX
    start bit, count about 330 ticks, then one pulse on the WS line."""
    asm_pio, PIO = _hw()[5], _hw()[3]

    @asm_pio(set_init=PIO.OUT_LOW)
    def emu_bridge():
        wait(1, gpio, mark)
        wait(0, gpio, dmx)
        set(x, 31)
        label("d")
        jmp(x_dec, "d")     [9]      # 320 ticks
        set(pins, 1)        [5]
        set(pins, 0)
    return emu_bridge


DMX_HZ = 250_000
IDLE = 0x55555555                   # DMX high, marker low


def dmx_frame_words(k, first, count, total_words):
    """Frame k as words for dmx_tx: 2 bits per DMX bit (DMX level, marker),
    LSB first. Break 100 us, mark after break 12 us, start code 0, slots
    1..first+count-1 with values (k*7 + c*31) & 255; the marker is high
    during the second stop bit of slot first+count-2, i.e. exactly one bit
    before the start-bit edge of the last kept slot. Padded with idle to
    total_words (the frame period)."""
    last = first + count - 1
    bits = [0] * 25 + [1] * 3
    marks = [0] * 28
    for c in range(last + 1):
        v = 0 if c == 0 else (k * 7 + c * 31) & 255
        bits += [0] + [(v >> i) & 1 for i in range(8)] + [1, 1]
        marks += [0] * 10 + [1 if c == last - 1 else 0]
    words = [IDLE] * total_words
    for i in range(len(bits)):
        w, sh = i >> 4, (i & 15) * 2
        words[w] &= ~(3 << sh) & 0xFFFFFFFF
        words[w] |= (bits[i] | (marks[i] << 1)) << sh
    return words


def run_bridge(dmx, mark, ws, frames, seconds, first=1, count=30, period_us=2560,
               emu_hz=None, predict_us=39.72):
    machine, rp2, Pin, PIO, StateMachine, asm_pio = _hw()
    import array
    import time
    sys_hz = machine.freq()
    bit_cyc = sys_hz // DMX_HZ
    total_words = period_us * DMX_HZ // 1_000_000 // 16
    fr = [array.array("I", dmx_frame_words(k, first, count, total_words)) for k in range(8)]
    Pin(ws, Pin.IN)
    tx = StateMachine(0, make_dmx_tx(), freq=DMX_HZ, out_base=Pin(dmx))
    cap = make_cap(mark)
    cal = StateMachine(1, cap, freq=sys_hz, in_base=Pin(dmx))
    wsc = StateMachine(2, cap, freq=sys_hz, in_base=Pin(ws))
    co = StateMachine(3, make_coarse(mark), freq=sys_hz, jmp_pin=Pin(ws))
    emu = None
    if emu_hz:
        emu = StateMachine(4, make_emu_bridge(dmx, mark), freq=emu_hz, set_base=Pin(ws))
        emu.active(1)
    d1 = bit_cyc - 32
    d2 = bit_cyc + int(predict_us * sys_hz / 1e6) - 64

    def arm():
        for sm, d in ((cal, d1), (wsc, d2)):
            sm.active(0)
            while sm.rx_fifo():
                sm.get()
            sm.restart()
            sm.put(d)
            sm.active(1)

    arm()
    co.active(1)
    tx.active(1)
    hist, cal_hist, bad, coarse_hist, recentred = {}, {}, {}, {}, []
    n = 0
    t_end = time.ticks_add(time.ticks_ms(), int(seconds * 1000))
    while n < frames and time.ticks_diff(t_end, time.ticks_ms()) > 0:
        tx.put(fr[n & 7])            # returns with the frame's last 4 words queued:
        n += 1                       # the marker and the WS edge are behind us
        c = None
        while co.rx_fifo():
            c = co.get()
        if c is not None:
            hist_add(coarse_hist, c)
        if cal.rx_fifo() < CAP_WORDS:
            hist_add(bad, "no_trigger")
            arm()
            continue
        i1, s1 = cap_decode([cal.get() for _ in range(CAP_WORDS)], 0)
        if wsc.rx_fifo() < CAP_WORDS:
            hist_add(bad, "no_trigger_ws")
            arm()
            continue
        i2, s2 = cap_decode([wsc.get() for _ in range(CAP_WORDS)], 1)
        if s1 != "ok":
            hist_add(bad, "cal_" + s1)
        elif s2 != "ok":
            hist_add(bad, "ws_" + s2)
            if c is not None and len(recentred) < 5:
                # put the window on the coarse count: marker to WS edge is
                # about 2c cycles; a sample index i of a capture with delay d
                # lies d + i + k0 cycles after the marker, k0 = bit_cyc - d1 - i1
                k0 = bit_cyc - d1 - i1
                d2 = max(0, 2 * c + 3 - k0 - 64)
                recentred.append(d2)
        else:
            hist_add(cal_hist, i1)
            hist_add(hist, (d2 + i2) - (d1 + i1))
        arm()
    tx.active(0)
    for sm in (cal, wsc, co):
        sm.active(0)
    if emu:
        emu.active(0)
    return {"sys_hz": sys_hz, "frames": n, "hist": pairs(hist), "cal": pairs(cal_hist),
            "bad": bad, "coarse": pairs(coarse_hist), "recentred": recentred, "d1": d1, "d2": d2,
            "bit_cyc": bit_cyc, "period_us": period_us, "first": first, "count": count,
            "emu_hz": emu_hz}


# ---------- capture: the XIAO as a 2-channel logic analyser ----------
#
# One PIO state machine samples GP1..GP3 (D7, D8, D10) once every `div`
# system clocks (div 1 = 5 ns at 200 MHz) after a trigger edge on one pin,
# packs 10 samples of 3 bits into each 32-bit word (`in pins, 3`, autopush
# at 30) and DMA writes them to a buffer, so no sample is lost. Only GP1
# (JB8, PEMU pin 13) and GP3 (JB2, PEMU pin 9) are chip outputs; GP2 is the
# XIAO's reflex pin, left an input here.

CAP_BASE, CAP_PINS = 1, 3
PIO0_RXF0, DREQ_PIO0_RX0 = 0x50200020, 4


def make_capture(trig_pin, trig_level):
    asm_pio, PIO = _hw()[5], _hw()[3]

    @asm_pio(in_shiftdir=PIO.SHIFT_LEFT, autopush=True, push_thresh=30,
             fifo_join=PIO.JOIN_RX)
    def capture():
        wait(1 - trig_level, gpio, trig_pin)     # the idle level first ...
        wait(trig_level, gpio, trig_pin)         # ... then the trigger edge
        wrap_target()
        in_(pins, 3)
        wrap()
    return capture


def capture_decode(words, n_samples=None):
    """Words of the capture state machine -> samples (3-bit ints, bit 0 =
    GP1, bit 1 = GP2, bit 2 = GP3), oldest first."""
    out = []
    for w in words:
        for k in range(10):
            out.append((w >> (27 - 3 * k)) & 7)
    return out[:n_samples] if n_samples is not None else out


def run_capture(trig_pin, trig_level, div, words, wait_s, base=CAP_BASE, emit=None):
    machine, rp2, Pin, PIO, StateMachine, asm_pio = _hw()
    import time
    import binascii
    sys_hz = machine.freq()
    buf = bytearray(4 * words)
    sm = StateMachine(0, make_capture(trig_pin, trig_level), freq=sys_hz // div,
                      in_base=Pin(base))
    d = rp2.DMA()
    c = d.pack_ctrl(size=2, inc_read=False, inc_write=True, treq_sel=DREQ_PIO0_RX0)
    d.config(read=PIO0_RXF0, write=buf, count=words, ctrl=c, trigger=True)
    sm.active(1)
    print("ARMED")
    if emit:
        emit()
    t0 = time.ticks_ms()
    while d.active() and time.ticks_diff(time.ticks_ms(), t0) < int(wait_s * 1000):
        time.sleep_ms(5)
    left = d.count
    d.active(0)
    sm.active(0)
    d.close()
    got = words - left
    mv = memoryview(buf)
    step = 3000
    for i in range(0, 4 * got, step):
        print("DATA " + binascii.b2a_base64(mv[i:min(i + step, 4 * got)]).decode().strip())
    return {"sys_hz": sys_hz, "div": div, "words": got, "words_asked": words,
            "samples": got * 10, "trig_pin": trig_pin, "trig_level": trig_level,
            "complete": left == 0}


# ---------- stream: one pin, sampled at a fixed rate, to the Mac over USB ----------
#
# `in pins, 1` every `div` system clocks, autopush at 32; two DMA channels
# write two buffers in turn, each chained to the other, so the state
# machine never waits; the CPU sends each full buffer as base64 while the
# other fills. A buffer that is overwritten before it is sent is counted
# (`overruns`); the sequence numbers let the Mac check that none is missing.

def make_stream():
    asm_pio, PIO = _hw()[5], _hw()[3]

    @asm_pio(in_shiftdir=PIO.SHIFT_LEFT, autopush=True, push_thresh=32,
             fifo_join=PIO.JOIN_RX)
    def stream():
        wrap_target()
        in_(pins, 1)
        wrap()
    return stream


def run_stream(pin, div, seconds, words=4096):
    machine, rp2, Pin, PIO, StateMachine, asm_pio = _hw()
    import time
    import binascii
    sys_hz = machine.freq()
    bufs = [bytearray(4 * words), bytearray(4 * words)]
    sm = StateMachine(0, make_stream(), freq=sys_hz // div, in_base=Pin(pin))
    ch = [rp2.DMA(), rp2.DMA()]
    for k in (0, 1):
        c = ch[k].pack_ctrl(size=2, inc_read=False, inc_write=True, treq_sel=DREQ_PIO0_RX0,
                            chain_to=ch[1 - k].channel)
        ch[k].config(read=PIO0_RXF0, write=bufs[k], count=words, ctrl=c, trigger=(k == 0))
    sm.active(1)
    print("ARMED")
    t0 = time.ticks_ms()
    n, k, over = 0, 0, 0
    while time.ticks_diff(time.ticks_ms(), t0) < int(seconds * 1000):
        while ch[k].active():
            pass
        # buffer k is full and channel 1-k now fills the other: re-arm k
        c = ch[k].pack_ctrl(size=2, inc_read=False, inc_write=True, treq_sel=DREQ_PIO0_RX0,
                            chain_to=ch[1 - k].channel)
        ch[k].config(read=PIO0_RXF0, write=bufs[k], count=words, ctrl=c, trigger=False)
        print("S %d " % n + binascii.b2a_base64(bufs[k]).decode().strip())
        if not ch[1 - k].active():
            over += 1                   # the other buffer filled while we were sending
        n += 1
        k = 1 - k
    sm.active(0)
    for c in ch:
        c.active(0)
        c.close()
    return {"sys_hz": sys_hz, "div": div, "buffers": n, "words": words, "overruns": over,
            "pin": pin}


def make_emu_uart():
    asm_pio, PIO = _hw()[5], _hw()[3]

    @asm_pio(sideset_init=PIO.OUT_HIGH, out_init=PIO.OUT_HIGH, out_shiftdir=PIO.SHIFT_RIGHT)
    def emu_uart():
        pull()
        set(x, 7)           .side(0)  [7]
        label("b")
        out(pins, 1)                  [6]
        jmp(x_dec, "b")
        nop()               .side(1)  [6]
    return emu_uart


def selftest_capture(baud, data, div):
    """UART bytes from a XIAO state machine on GP22 (not on a header),
    captured through GP20-GP22: the capture path without the chip."""
    machine, rp2, Pin, PIO, StateMachine, asm_pio = _hw()
    tx = StateMachine(4, make_emu_uart(), freq=8 * baud, sideset_base=Pin(22),
                      out_base=Pin(22))
    tx.active(1)

    def emit():
        for b in data:
            tx.put(b)
    r = run_capture(22, 0, div, CFG.get("words", 2000), 5, base=20, emit=emit)
    tx.active(0)
    r["emu_baud"] = baud
    r["sent"] = list(data)
    return r


def main():
    import json
    import rp2
    for i in range(2):
        try:
            rp2.PIO(i).remove_program()
        except Exception:
            pass
    quiet_pins()
    f = set_clock()
    ev = CFG.get("events", 5000)
    sec = CFG.get("seconds", 60)
    if MODE == "reflex":
        r = run_reflex(IN_PIN, OUT_PIN, ev, sec)
    elif MODE == "bridge":
        r = run_bridge(DMX_PIN, MARK_PIN, WS_PIN, ev, sec, CFG.get("first", 1),
                       CFG.get("count", 30), CFG.get("period_us", 2560))
    elif MODE == "selftest_reflex":
        r = run_reflex(20, 21, ev, sec, emu_hz=CFG.get("emu_hz", 49_900_000))
    elif MODE == "capture":
        r = run_capture(CFG["trig_pin"], CFG["trig_level"], CFG.get("div", 1),
                        CFG.get("words", 36000), CFG.get("wait_s", 20))
    elif MODE == "stream":
        r = run_stream(CFG.get("pin", 3), CFG.get("div", 256), CFG.get("seconds", 10),
                       CFG.get("words", 4096))
    elif MODE == "selftest_capture":
        r = selftest_capture(CFG.get("baud", 1_000_000), CFG.get("data", list(b"Chronium")),
                             CFG.get("div", 1))
    elif MODE == "selftest_bridge":
        r = run_bridge(22, 23, 24, ev, sec, emu_hz=CFG.get("emu_hz", 8_330_000),
                       predict_us=CFG.get("predict_us", 39.0))
    else:
        raise ValueError(MODE)
    r["mode"] = MODE
    r["mhz_asked"] = MHZ
    quiet_pins()
    for g in SELFTEST_PINS:
        _hw()[2](g, _hw()[2].IN)
    print("RESULT " + json.dumps(r))


if __name__ == "__main__":
    main()
