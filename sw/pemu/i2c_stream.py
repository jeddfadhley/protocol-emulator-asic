"""Host side of the `i2c_stream` firmware (sw/programs/i2c_stream.pasm).

The engine plays bus symbols at a fixed rate and never branches on data;
this module plans each I2C transfer as those symbols. The timing tool still
flags the program: it waits for SCL, which it drives from the data, so the
bus's rise time can move later symbols. One symbol is one SCL period of 11
ticks (plus any clock stretching, and the wait for SCL to read high):

    clock(d)  SCL low 6 ticks, high 5; SDA set to d one tick after SCL falls
    high(d)   SCL stays high; SDA set to d (falls: START, rises: STOP)

SDA is sampled once per symbol, while SCL is high. Five symbols pack into one
16-bit TX word, bits 15..1, each [A2 SDA, A1 SCL, A1 SDA] (1 = pull low),
where A1 is the next symbol's first action. Each TX word gives one RX word:
its 5 SDA samples, the newest at bit 0.

    enc = Encoder()
    marks = enc.transaction(0x50, write=b"\\x10", read=3)   # START ... STOP
    rx = run(enc.words())        # one RX word per TX word
    values = decode(rx, marks)   # per byte: data << 1 | ACK bit (1 = NACK)

The bus must be idle (after a STOP) when words() is called. A bus timeout
(SCL held low past TIMEOUT) releases both lines, sets flag 1 and drops the
rest of that TX word; the host then starts again with a fresh START.
"""


class Encoder:
    """Plans I2C transfers as i2c_stream symbols."""

    def __init__(self):
        self.syms = []          # (scl_low, sda_low) per symbol
        self.busy = False
        self.sda = 0            # 1 = SDA pulled low

    def _clock(self, sda_low):
        self.syms.append((1, sda_low))
        self.sda = sda_low

    def _high(self, sda_low):
        self.syms.append((0, sda_low))
        self.sda = sda_low

    def start(self):
        """START, or a repeated START inside a transfer."""
        if self.busy:
            self._clock(0)              # release SDA with SCL low, then SCL high
        self._high(1)                   # SDA falls while SCL is high
        self.busy = True

    def stop(self):
        self._clock(1)                  # SDA low through one clock
        self._high(0)                   # SDA rises while SCL is high
        self.busy = False

    def byte(self, data=0xFF, ack=None):
        """Nine clocks: 8 data bits MSB first, then the ACK bit. Writing, leave
        `ack` None (SDA released: the target answers). Reading, send data=0xFF
        (SDA released) and ack=True or False. Returns the symbol index of the
        first bit, for decode()."""
        mark = len(self.syms)
        for i in range(7, -1, -1):
            self._clock(0 if data >> i & 1 else 1)
        self._clock(1 if ack else 0)
        return mark

    def transaction(self, addr, write=b"", read=0, stop=True):
        """START, addr+W and `write` bytes; then, if `read`, a repeated START
        (or a START if nothing was written), addr+R and `read` bytes, ACKing
        all but the last; then STOP. Returns the marks of every byte."""
        marks = []
        if write or not read:
            self.start()
            marks.append(self.byte(addr << 1))
            marks += [self.byte(b) for b in write]
        if read:
            self.start()
            marks.append(self.byte(addr << 1 | 1))
            marks += [self.byte(ack=i < read - 1) for i in range(read)]
        if stop:
            self.stop()
        return marks

    def from_i2c_master_word(self, w):
        """The same bus traffic as one `i2c_master` host word
        (START << 15 | ~data << 7 | ACK << 6 | STOP << 5). Returns the mark."""
        if w >> 15 & 1:
            self.start()
        mark = self.byte(~(w >> 7) & 0xFF, ack=bool(w >> 6 & 1))
        if w >> 5 & 1:
            self.stop()
        return mark

    def words(self):
        """The TX words for everything planned so far; the plan is cleared.
        Marks returned before this call index the samples of these words."""
        if self.busy:
            raise ValueError("bus still held: end the transfer with stop() first")
        s = self.syms
        if s and s[0][0] == 1:
            raise ValueError("a plan must begin with start()")
        while len(s) % 5:
            s.append((0, self.sda))     # idle symbols: SCL high, SDA unchanged
        out = []
        for k in range(0, len(s), 5):
            v = 0
            for j in range(5):
                sda = s[k + j][1]
                scl_next = s[k + j + 1][0] if k + j + 1 < len(s) else 0
                v = v << 3 | sda << 2 | scl_next << 1 | sda
            out.append(v << 1)
        self.syms = []
        return out


def samples(rx):
    """RX words -> SDA samples, one per symbol (bus level: 1 = high)."""
    return [(r >> (4 - j)) & 1 for r in rx for j in range(5)]


def decode(rx, marks):
    """Per mark, the 9 sampled bits: data << 1 | ACK bit (0 = ACK, 1 = NACK)."""
    bits = samples(rx)
    return [sum(x << (8 - i) for i, x in enumerate(bits[m:m + 9])) for m in marks]
