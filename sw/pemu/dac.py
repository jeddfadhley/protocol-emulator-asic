"""The "sound card": PEMU as a 1-bit DAC (sw/programs/dac.pasm).

The host mixes every note of a song (any number at once, softer waveforms
than a bare square, with envelopes), turns the mix into a 1-bit stream
with a fourth-order sigma-delta modulator, and streams the bits to PEMU,
which puts one on the pin every tick. An RC low-pass after the pin turns
the density of ones back into audio.

Why sigma-delta (PDM) and not PWM: for the same bytes per second the two
reach about the same resolution in the audio band, but PDM is one
instruction (`out pins, 1`, autopull), so the pin is bit-for-bit the
stream and the timing is exact by construction; its noise is pushed to
hundreds of kHz, far above what the RC passes and what anyone hears. PWM
would need a counting loop per sample and puts a strong tone at its own
carrier frequency.

Rates (PEMU at 50 MHz): CLKDIV 63 is 781,250 bits a second, 97,656 bytes a
second of stream. The words come from the packet RAM by DMA, used as a
ring that the host keeps topped up. On v5 the ring is the whole 1,024-word
packet RAM (DMA0_ADDR/DMA0_COUNT, count 0x7FF = forever; RAM_ADDR and the
DMA address both wrap at 1,024): 21 ms of slack. (v4 used a 128-word ring,
2.6 ms; v5's RAM_ADDR no longer wraps at 128, so that layout does not
carry over.) What each host link can carry:

* Basys 3 (sw/pemu/fpga.py): a 1,000,000 baud UART, 10 bits a byte, so
  100,000 bytes a second on the wire, of which a long RAM_DATA burst is
  99% payload. The stream needs 97.7% of the wire: it fits, with ~1.3%
  to spare after the bursts' headers and the read-backs. The host keeps
  the wire busy and works out the ring's fill from the byte count (the
  wire is the clock), corrected by reading DMA0's address now and then
  (`BridgeStream`). Not yet run on the board.
* Tiny Tapeout demo board (sw/board/pemu_board.py): the shipped driver
  bit-bangs SPI from MicroPython, roughly a few kB/s (estimated, not
  measured): far too slow to stream, and the packet RAM holds only 2.6 ms
  of stream, so there is no useful clip mode either. With the RP2040's
  SPI peripheral (`pemu_board.HwSpi`, 6.25 MHz: 780 kB/s on the wire)
  the link is fast enough; the stream (2 MB for 20 s at full rate) then
  has to come from the board's flash.

Preview: `rc_preview()` runs the bits through the RC filter (R_OHM,
C_FARAD: 1 kOhm and 10 nF, a 15.9 kHz corner) exactly, bit by bit, and
resamples to 44.1 kHz (an ideal recorder; nothing above 22 kHz fits in
the file anyway). The bits are the pin, tick for tick: the tests run
dac.pasm on the model and compare.
"""

import math

from .host import EngineConfig
from .music import SPEAKER_PIN, frequency

CLK_HZ = 50_000_000
CLKDIV = 63                     # 781.25 kbit/s
ENGINE = 0
RING = 1024                     # the whole packet RAM (v5), as a ring
PREFILL = 64                    # words in the ring when the engine starts
R_OHM, C_FARAD = 1_000, 10e-9   # the RC low-pass after the pin
WAV_RATE = 44_100
LEVEL = 0.5                     # the mix's peak, as a fraction of full scale


def bit_rate(clkdiv=CLKDIV, clk_hz=CLK_HZ):
    return clk_hz / (clkdiv + 1)


def bytes_per_second(clkdiv=CLKDIV, clk_hz=CLK_HZ):
    return bit_rate(clkdiv, clk_hz) / 8


def config(clkdiv=CLKDIV, pin=SPEAKER_PIN):
    return EngineConfig(clkdiv=clkdiv, out_base=pin, out_count=1, autopull=True, pull_thresh=16)


# ----- the music: every note, unquantised -----

def performance(path):
    """A MIDI file's notes as played: [(start s, end s, MIDI note,
    velocity 1-127)], times from the start of the first note's bar."""
    import mido
    mid = mido.MidiFile(path)
    tpb = mid.ticks_per_beat
    num, den = 4, 4
    out, on, sec = [], {}, 0.0
    tempo = 500_000
    ticks = 0
    for msg in mido.merge_tracks(mid.tracks):
        sec += msg.time * tempo / 1e6 / tpb
        ticks += msg.time
        if msg.type == "set_tempo":
            tempo = msg.tempo
        elif msg.type == "time_signature" and not out and not on:
            num, den = msg.numerator, msg.denominator
        elif msg.type == "note_on" and msg.velocity:
            on.setdefault((msg.channel, msg.note), []).append((sec, ticks, msg.velocity))
        elif msg.type in ("note_on", "note_off"):
            starts = on.get((msg.channel, msg.note))
            if starts:
                s, st, v = starts.pop(0)
                out.append((s, sec, msg.note, v, st))
    if not out:
        raise ValueError("no notes in " + path)
    bar = tpb * num * 4 // den
    first = min(st for *_, st in out) // bar * bar
    # seconds at the bar line: tempo changes before the first note are rare;
    # take the first note's own time minus its ticks into the bar
    s0, st0 = min((s, st) for s, _, _, _, st in out)
    origin = s0 - (st0 - first) * tempo / 1e6 / tpb
    return sorted((s - origin, e - origin, n, v) for s, e, n, v, _ in out)


def song_performance(song, velocity=90):
    """A song from sw/pemu/songs.py (chords on a grid) as a performance."""
    step = 60.0 / (song["bpm"] * song["steps_per_beat"])
    return sorted((s * step, (s + n) * step, p, velocity)
                  for s, n, ps in song["chords"] for p in ps)


ATTACK, DECAY, SUSTAIN, RELEASE = 0.006, 0.30, 0.55, 0.12
BRIGHT = 9_000                  # no harmonic above this (band-limited waves)
TABLE = 2048


def _table(note):
    """One cycle of the note's waveform, band-limited: a soft square (odd
    harmonics 1/k) for the upper notes, a triangle (1/k^2) under C3."""
    import numpy as np
    f = frequency(note)
    ph = np.arange(TABLE) * (2 * np.pi / TABLE)
    w = np.zeros(TABLE)
    top = max(1, int(BRIGHT / f))
    for k in range(1, top + 1, 2):
        sigma = math.sin(math.pi * k / (top + 2)) / (math.pi * k / (top + 2))   # Lanczos: no ringing
        if note < 48:
            w += sigma * (-1) ** (k // 2) * np.sin(k * ph) / (k * k)
        else:
            w += sigma * np.sin(k * ph) / k
    return w / np.max(np.abs(w))


def envelope(n, rate, held_s, release=RELEASE):
    """ADSR for a note held `held_s` seconds, `n` samples long (with its release)."""
    import numpy as np
    t = np.arange(n) / rate
    a = np.minimum(t / ATTACK, 1.0)
    d = SUSTAIN + (1 - SUSTAIN) * np.exp(-np.maximum(t - ATTACK, 0) / DECAY)
    env = a * d
    after = t >= held_s
    if after.any():
        i = int(np.argmax(after))
        env[i:] = env[max(i - 1, 0)] * np.exp(-(t[i:] - held_s) / (release / 4))
    return env


def mix(perf, rate, end_s=None):
    """Every note of a performance, mixed at `rate` samples a second ->
    float array, peak at +-LEVEL. Each note: its waveform (a table read
    with linear interpolation), its envelope, its velocity."""
    import numpy as np
    end_s = end_s or max(e for _, e, _, _ in perf) + RELEASE + 0.05
    n = int(end_s * rate)
    out = np.zeros(n)
    tables = {}
    for s, e, note, vel in perf:
        tab = tables.get(note)
        if tab is None:
            tab = tables[note] = np.append(_table(note), _table(note)[0])
        a = int(s * rate)
        b = min(int((e + RELEASE) * rate), n)
        if b <= a:
            continue
        k = np.arange(b - a)
        pos = (k * (frequency(note) * TABLE / rate)) % TABLE
        i = pos.astype(np.int64)
        frac = pos - i
        wave = tab[i] * (1 - frac) + tab[i + 1] * frac
        out[a:b] += wave * envelope(b - a, rate, e - s) * (vel / 127) ** 1.5
    peak = np.max(np.abs(out)) or 1.0
    return out * (LEVEL / peak)


# ----- drums (the band's pattern, pemu.band.pattern_drums), synthesised -----

KICK, SNARE, HAT = 1, 2, 3          # pemu.band's kinds
DRUM_LEVEL = 0.55                   # the drums' peak against the music's


def drum_sound(kind, rate, seed=0):
    """One hit: kick = a sine falling from 120 to 45 Hz, fast decay; snare =
    band-passed noise (about 1-6 kHz) and a 190 Hz body; hat = high-passed
    noise, very short. Peak 1."""
    import numpy as np
    rng = np.random.default_rng(seed + kind)
    if kind == KICK:
        t = np.arange(int(0.16 * rate)) / rate
        f = 45 + 75 * np.exp(-t / 0.03)
        x = np.sin(2 * np.pi * np.cumsum(f) / rate) * np.exp(-t / 0.045)
    elif kind == SNARE:
        t = np.arange(int(0.14 * rate)) / rate
        nz = _band(rng.standard_normal(len(t)), rate, 1000, 6000)
        nz /= np.max(np.abs(nz)) or 1
        x = 0.8 * nz * np.exp(-t / 0.04) + 0.4 * np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.03)
    elif kind == HAT:
        t = np.arange(int(0.05 * rate)) / rate
        nz = _band(rng.standard_normal(len(t)), rate, 7000, None)
        nz /= np.max(np.abs(nz)) or 1
        x = nz * np.exp(-t / 0.008)
    else:
        raise ValueError(kind)
    x[:16] *= np.linspace(0, 1, 16)            # no step at the start
    return x / (np.max(np.abs(x)) or 1)


def _band(x, rate, lo, hi):
    """One-pole high-pass at lo, then (if hi) one-pole low-pass at hi."""
    import numpy as np
    from scipy.signal import lfilter
    a = math.exp(-2 * math.pi * lo / rate)
    y = lfilter([(1 + a) / 2, -(1 + a) / 2], [1, -a], x)
    if hi:
        b = math.exp(-2 * math.pi * hi / rate)
        y = lfilter([1 - b], [1, -b], y)
    return np.asarray(y)


DRUM_GAIN = {KICK: 1.0, SNARE: 0.7, HAT: 0.3}


def drums(hits, rate, n):
    """Drum hits [(time us, kind)] -> a track of n samples, peak 1."""
    import numpy as np
    out = np.zeros(n)
    sounds = {}
    for t_us, kind in hits:
        snd = sounds.get(kind)
        if snd is None:
            snd = sounds[kind] = drum_sound(kind, rate) * DRUM_GAIN[kind]
        a = int(t_us * 1e-6 * rate)
        if a >= n:
            continue
        b = min(n, a + len(snd))
        out[a:b] += snd[:b - a]
    return out / (np.max(np.abs(out)) or 1)


def with_drums(music, hits, rate):
    """The music (peak LEVEL) with the drums under it, peak LEVEL again."""
    import numpy as np
    x = music + DRUM_LEVEL * LEVEL * drums(hits, rate, len(music))
    return x * (LEVEL / (np.max(np.abs(x)) or 1))


def song_hits(song, end_s):
    """The band's drum pattern (pemu.band.pattern_drums) for a song, up to end_s."""
    from .band import pattern_drums
    bar = 4 * 60.0 / song["bpm"]
    return [h for h in pattern_drums(math.ceil(end_s / bar), song["bpm"]) if h[0] < end_s * 1e6]


FADE_S, LEAD_S = 0.02, 0.03


def fade(rate, fade_s=FADE_S):
    """The pin starts low (-1): a gentle ramp to the middle (0) so the
    speaker does not click. (Reversed, the ramp back down at the end.)"""
    import numpy as np
    return -0.5 - 0.5 * np.cos(np.linspace(0, np.pi, int(fade_s * rate)))


# ----- the 1-bit stream -----

# The modulator's noise transfer function: (1 - z^-1)^4 / D(z), a 4th-order
# Butterworth high-pass with its gain held to 1.5 (the usual limit for a
# stable 1-bit modulator). Computed with scipy.signal.butter by a bisection
# on the cut-off; the numbers are fixed here (and in docs/midi/midi2pemu.js).
NTF_N = (1.0, -4.0, 6.0, -4.0, 1.0)
NTF_D = (1.0, -3.194364315776008, 3.892021387732837, -2.13583636537729, 0.44444459778053336)


def sigma_delta(x):
    """4th-order sigma-delta (error feedback through NTF - 1) -> bytes of
    0/1, one per sample. Input within +-0.6 (the mix peaks at LEVEL);
    +1 is the pin high. If the loop ever overloads, its state is reset."""
    out = bytearray(len(x))
    c1, c2, c3, c4 = (NTF_N[i] - NTF_D[i] for i in range(1, 5))
    d1, d2, d3, d4 = NTF_D[1:]
    e1 = e2 = e3 = e4 = u1 = u2 = u3 = u4 = 0.0
    xs = x.tolist() if hasattr(x, "tolist") else list(x)
    for i, v in enumerate(xs):
        u = c1 * e1 + c2 * e2 + c3 * e3 + c4 * e4 - d1 * u1 - d2 * u2 - d3 * u3 - d4 * u4
        w = v + u
        if w > 4.0 or w < -4.0:          # overload: start again (never seen at LEVEL)
            e1 = e2 = e3 = e4 = u1 = u2 = u3 = u4 = 0.0
            w = v
            u = 0.0
        if w >= 0.0:
            out[i] = 1
            e = 1.0 - w
        else:
            e = -1.0 - w
        e4, e3, e2, e1 = e3, e2, e1, e
        u4, u3, u2, u1 = u3, u2, u1, u
    return out


def sigma_delta_2(x):
    """2nd-order sigma-delta, (1 - z^-1)^2, stable right up to full scale:
    for the fades from and to the pin low."""
    out = bytearray(len(x))
    e1 = e2 = 0.0
    xs = x.tolist() if hasattr(x, "tolist") else list(x)
    for i, v in enumerate(xs):
        w = v - 2.0 * e1 + e2
        if w >= 0.0:
            out[i] = 1
            e2, e1 = e1, 1.0 - w
        else:
            e2, e1 = e1, -1.0 - w
    return out


def pack(bits):
    """0/1 per bit -> 16-bit words, the first bit in bit 15; the tail is
    padded with zeros (the pin low)."""
    import numpy as np
    b = np.frombuffer(bytes(bits), dtype=np.uint8)
    pad = (-len(b)) % 16
    if pad:
        b = np.concatenate([b, np.zeros(pad, dtype=np.uint8)])
    return np.packbits(b).view(">u2").astype(np.uint16).tolist()


def unpack(words):
    import numpy as np
    return np.unpackbits(np.array(words, dtype=">u2").view(np.uint8))


def render(perf, clkdiv=CLKDIV, clk_hz=CLK_HZ, hits=None):
    """A performance (and drum hits [(time us, kind)], pemu.band's pattern)
    -> (stream words, the mix it was made from, bit rate)."""
    import numpy as np
    rate = bit_rate(clkdiv, clk_hz)
    lead = np.zeros(int(LEAD_S * rate))
    m = mix(perf, rate)
    if hits:
        m = with_drums(m, hits, rate)
    music = np.concatenate([lead, m, lead])
    f = fade(rate)
    bits = sigma_delta_2(f) + sigma_delta(music) + sigma_delta_2(f[::-1])
    return pack(bits), np.concatenate([f, music, f[::-1]]), rate


def silence_words(n=RING + 32):
    """The end of every stream: the pin low, enough to fill the whole ring
    (the ring DMA never stops, so what is left in it plays on)."""
    return [0] * n


# ----- what the pin does, through the RC filter -----

def rc_filter(levels, rate, r=R_OHM, c=C_FARAD):
    """The capacitor's voltage (in units of the pin's high level) at the
    end of each bit: exact for a pin that holds each level for a whole bit."""
    import numpy as np
    a = math.exp(-1.0 / (rate * r * c))
    x = np.asarray(levels, dtype=np.float64) * (1 - a)
    try:
        from scipy.signal import lfilter
        return lfilter([1.0], [1.0, -a], x)
    except ImportError:              # slow but the same
        y = np.empty_like(x)
        v = 0.0
        for i, u in enumerate(x.tolist()):
            v = a * v + u
            y[i] = v
        return y


def to_audio(signal, rate, out_rate=WAV_RATE):
    """A signal at `rate` -> `out_rate`, with a proper anti-alias filter
    (scipy's polyphase resampler; without scipy, cascaded box filters)."""
    import numpy as np
    from fractions import Fraction
    fr = Fraction(out_rate) / Fraction(rate).limit_denominator(1000)
    try:
        from scipy.signal import resample_poly
        return resample_poly(signal, fr.numerator, fr.denominator)
    except ImportError:
        y = np.asarray(signal, dtype=np.float64)
        k = max(1, int(rate / out_rate))
        for _ in range(4):
            c = np.concatenate([[0.0], np.cumsum(y)])
            y = (c[k:] - c[:-k]) / k
        t = np.arange(int(len(y) * out_rate / rate)) * (rate / out_rate)
        return np.interp(t, np.arange(len(y)), y)


def rc_preview(words, clkdiv=CLKDIV, clk_hz=CLK_HZ, r=R_OHM, c=C_FARAD):
    """Stream words -> the RC filter's output at 44.1 kHz (pin levels 0/1)."""
    rate = bit_rate(clkdiv, clk_hz)
    return to_audio(rc_filter(unpack(words), rate, r, c), rate)


def snr_db(words, x, clkdiv=CLKDIV, clk_hz=CLK_HZ, band=(20, 10_000), skip_s=FADE_S + LEAD_S):
    """How close the filtered pin is to the mix it was made from, within
    the audio band: the mix and the pin through the same RC, both at 44.1
    kHz, compared in the band. -> dB."""
    import numpy as np
    rate = bit_rate(clkdiv, clk_hz)
    want = to_audio(rc_filter((np.asarray(x) + 1) / 2, rate), rate)
    got = rc_preview(words, clkdiv, clk_hz)
    n = min(len(want), len(got))
    k = int(skip_s * WAV_RATE)            # the fades: not music
    want, got, n = want[k:n - k], got[k:n - k], n - 2 * k
    W, G = np.fft.rfft(want), np.fft.rfft(got)
    f = np.fft.rfftfreq(n, 1 / WAV_RATE)
    inb = (f >= band[0]) & (f <= band[1])
    sig = np.sum(np.abs(W[inb]) ** 2)
    err = np.sum(np.abs(G[inb] - W[inb]) ** 2)
    return 10 * math.log10(sig / max(err, 1e-30))


# ----- starting the engine (any bench) -----

async def start(b, words, clkdiv=CLKDIV, pin=SPEAKER_PIN, prefill=PREFILL, run=True):
    """Load dac.pasm on engine 0, put the first `prefill` words in the
    ring, point DMA0 at it (forever) and start (unless `run` is False:
    BridgeStream starts it). -> words written."""
    from .model import A_PIN_OE, DMA_FOREVER
    from .scenarios import program
    await b.write(A_PIN_OE, 1 << pin)
    await b.setup(ENGINE, program("dac"), 0, config(clkdiv, pin))
    first = list(words[:prefill])
    await b.ram_write(0, first)
    await b.dma_wide(ENGINE, 0, DMA_FOREVER)
    if run:
        await b.start(1 << ENGINE)
    return len(first)


async def feed(b, words, written, poll_clocks=200, margin=8):
    """Keep the ring topped up from a bench (synchronous host: model or
    demo board): read DMA0's address, write what fits. -> when done."""
    from .model import A_DMA0_ADDR, A_RAM_DATA
    n = len(words)
    while written < n:
        addr = (await b.read(A_DMA0_ADDR + 2 * ENGINE, pop=False)) & 1023
        fill = (written - addr) % RING
        room = RING - margin - fill
        if room >= 16:
            # at most 64 words at a time: on v5 the host's RAM writes take
            # the RAM's one port first, so a long burst starves the DMA
            chunk = words[written:written + min(room, 64)]
            for w in chunk:
                await b.write(A_RAM_DATA, w)
            written += len(chunk)
        else:
            await b.run(poll_clocks)
    return written


# ----- streaming over the Basys 3's UART bridge -----

def reply_len(data):
    """Reply bytes the bridge sends for `data`, one or more 'S' frames:
    one byte per payload byte of each."""
    n, i = 0, 0
    while i < len(data):
        k = int.from_bytes(data[i + 1:i + 3], "big")
        n += k
        i += 3 + k
    return n


class BridgeStream:
    """Plans the byte stream for the FPGA's UART-to-SPI bridge ('S' len
    bytes), keeping PEMU's ring between half and nearly full with no
    waiting on replies.

    The wire is the clock: with the host always ahead, byte k of the
    stream reaches PEMU at k * 10 bits / baud, so the host knows how many
    words PEMU has used by the time each byte lands. Every few bursts it
    reads DMA0_ADDR (the reply comes back much later, but the host knows where
    in the stream the read happened, so it is an exact fix of the fill at
    that byte) and corrects its estimate; that absorbs the two crystals'
    drift. When the ring is fuller than the target it sends padding (a
    write to an unused register) instead of music.

    Call `start_bytes()` once (after the setup writes, with the ring
    pre-filled: RAM_ADDR at `prefill`), then `next()` until it returns
    None, passing each read's reply value to `reply(tag, value)` whenever
    it arrives. `next()` -> (bytes, read tag or None)."""

    PAD_ADDR = 0x7F              # unused (v4 and v5): writes are ignored
    BURST = 256                  # words per RAM_DATA burst
    READ_EVERY = 4               # bursts between DMA0 reads
    # Ring fill to keep (words). 64 (1.3 ms) was too little on the board
    # (9 Dec 2026): at CLKDIV 63 the pin held its level for 26 us or more
    # about 280 times a second (heard as a clicking metronome); with 384
    # (7.9 ms) a 4 s test tone had 19 such holds instead of 1,137.
    TARGET = 384

    def __init__(self, words, written, clkdiv=CLKDIV, clk_hz=CLK_HZ, baud=1_000_000,
                 prefetched=4):
        self.words, self.w = words, written
        self.c = (clk_hz * 10 / baud) / (16 * (clkdiv + 1))   # words used per wire byte
        self.pos = 0
        self.fix = None
        self.prefetched = prefetched
        self.bursts = 0
        self.reads = {}
        self.low = RING
        self.fills = []         # (stream byte, fill measured) for each fix

    @staticmethod
    def _cmd(payload):
        return b"S" + len(payload).to_bytes(2, "big") + payload

    def start_bytes(self):
        from .model import A_CTRL
        from .host import ctrl
        v = ctrl(enable=1 << ENGINE, restart=1 << ENGINE)
        out = self._cmd(bytes([A_CTRL, v >> 8, v & 0xFF]))
        self.pos += len(out)
        self.fix = (self.pos, self.w, self.w - self.prefetched)
        return out

    def fill(self):
        """The ring's fill (words not yet taken by the DMA) when the byte
        at the current stream position lands."""
        b0, w0, f0 = self.fix
        return f0 + (self.w - w0) - (self.pos - b0) * self.c

    def reply(self, tag, value):
        b0, w0 = self.reads.pop(tag)
        f = (w0 - (value & 1023)) % RING
        self.fills.append((b0, f))
        if self.fix is None or b0 >= self.fix[0]:
            self.fix = (b0, w0, f)

    def next(self):
        from .model import A_DMA0_ADDR, A_RAM_DATA
        if self.w >= len(self.words):
            return None
        f = self.fill()
        self.low = min(self.low, f)
        if self.bursts >= self.READ_EVERY:
            self.bursts = 0
            out = self._cmd(bytes([0x80 | (A_DMA0_ADDR + 2 * ENGINE), 0, 0]))
            self.pos += len(out)
            tag = len(self.fills) + len(self.reads)
            self.reads[tag] = (self.pos, self.w)
            return out, tag
        if f >= self.TARGET:
            # Padding: single-word writes to an unused register, one SPI
            # transaction each. A longer burst would not stay there: the
            # address increments after every word (except at the streaming
            # ports), so a burst at 0x7F wraps to 0x00 and writes zeros over
            # the instruction memory and every register (seen on the board,
            # 9 Dec 2026: the pin went silent after the first pad).
            n = max(6, int((f - self.TARGET) / self.c) + 4)
            out = self._cmd(bytes([self.PAD_ADDR, 0, 0])) * max(1, min(n, 516) // 6)
            self.pos += len(out)
            return out, None
        chunk = self.words[self.w:self.w + self.BURST]
        data = bytearray([A_RAM_DATA])
        for word in chunk:
            data += bytes((word >> 8, word & 0xFF))
        out = self._cmd(bytes(data))
        self.pos += len(out)
        self.w += len(chunk)
        self.bursts += 1
        return out, None


class _Replies:
    """The bridge's reply bytes, in order. On a real port (one that says how
    much is waiting) a thread reads them as they come: the main loop sleeps
    in write() whenever the driver's send queue is full, and on macOS the
    receive side holds only a few kB, so replies left unread for long are
    dropped, and a lost byte used to make play_bridge wait for ever."""

    STALL_S = 3.0               # no reply byte for this long: they were lost

    def __init__(self, ser):
        import threading
        self.ser, self.buf = ser, bytearray()
        self.cv = threading.Condition()
        self.threaded = hasattr(ser, "in_waiting")
        self.stopped, self.error = False, None
        if self.threaded:
            self.th = threading.Thread(target=self._run, daemon=True)
            self.th.start()

    def _run(self):
        try:
            while not self.stopped:
                chunk = self.ser.read(max(1, min(self.ser.in_waiting, 4096)))
                if chunk:
                    with self.cv:
                        self.buf += chunk
                        self.cv.notify_all()
        except Exception as e:          # the port went away: wake the main loop
            with self.cv:
                self.error = e
                self.cv.notify_all()

    def take(self, n, wait=False):
        """n reply bytes, or None if they are not all in yet. With `wait`,
        wait for them; raise if the replies stop for STALL_S first."""
        import time
        if not self.threaded:           # a port without in_waiting answers at once
            if len(self.buf) < n:
                self.buf += self.ser.read(n - len(self.buf))
            if len(self.buf) < n:
                if wait:
                    raise ReplyLost(n - len(self.buf))
                return None
        else:
            with self.cv:
                last, have = time.monotonic(), len(self.buf)
                while len(self.buf) < n and wait and self.error is None:
                    self.cv.wait(0.2)
                    if len(self.buf) > have:
                        last, have = time.monotonic(), len(self.buf)
                    elif time.monotonic() - last > self.STALL_S:
                        raise ReplyLost(n - len(self.buf))
                if self.error is not None:
                    raise self.error
                if len(self.buf) < n:
                    return None
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def close(self):
        if self.threaded:
            self.stopped = True
            self.th.join()


class ReplyLost(RuntimeError):
    def __init__(self, missing):
        super().__init__(f"{missing} reply bytes from the FPGA bridge never arrived "
                         "(lost on the way back): the fill estimates are not trustworthy")
        self.missing = missing


def play_bridge(link, words, clkdiv=CLKDIV, out=None, log=None):
    """Stream `words` to PEMU through an fpga.SerialLink (Basys 3).
    -> the lowest fill the host estimated (words; 0 would be an underrun).
    `log` (a dict), if given, gets 'gaps': [(stream s, wire idle s)], the
    times the host left the wire idle as far as its own clock can tell,
    and 'fills': [(stream s, fill measured)] from the DMA0 reads."""
    import sys
    import time
    sys.path.insert(0, __file__.rsplit("/", 2)[0] + "/board")
    import pemu_board
    chip = pemu_board.Pemu(link)
    clk_hz = link.clock_hz() or CLK_HZ
    chip.write(pemu_board.A_CTRL, 0)
    chip.write(pemu_board.A_PIN_OE, 1 << SPEAKER_PIN)
    from .scenarios import program
    from .host import load_writes, config_writes
    for a, v in load_writes(ENGINE, program("dac"), 0) + config_writes(
            ENGINE, program("dac"), 0, config(clkdiv)):
        chip.write(a, v)
    words = list(words) + silence_words()
    chip.ram_write(0, words[:PREFILL])
    from .model import A_DMA0_ADDR, A_DMA0_COUNT, DMA_FOREVER
    chip.write(A_DMA0_ADDR + 2 * ENGINE, 0)
    chip.write(A_DMA0_COUNT + 2 * ENGINE, DMA_FOREVER)
    link._drain()
    ser = link.ser
    baud = getattr(ser, "baudrate", 1_000_000)
    st = BridgeStream(words, PREFILL, clkdiv, clk_hz, baud)
    expect = []                       # (reply bytes, read tag or None), in order
    replies = _Replies(ser)
    gaps = []
    wire_free = t0 = None             # host clock: when the wire runs out of bytes

    def collect(wait=False):
        """Take the replies that have come back, in order."""
        while expect:
            n, tag = expect[0]
            data = replies.take(n, wait)
            if data is None:
                return
            expect.pop(0)
            if tag is not None:
                st.reply(tag, data[-2] << 8 | data[-1])

    def send(data, tag):
        nonlocal wire_free, t0
        now = time.perf_counter()
        if wire_free is None:
            t0 = wire_free = now
        elif now > wire_free + 200e-6:
            gaps.append((now - t0, now - wire_free))
        wire_free = max(wire_free, now) + len(data) * 10 / baud
        expect.append((reply_len(data), tag))
        ser.write(data)

    try:
        send(st.start_bytes(), None)
        while True:
            nxt = st.next()
            if nxt is None:
                break
            send(*nxt)
            collect()
        collect(wait=True)
    except BaseException:
        replies.close()
        try:                          # don't leave the ring looping on the pin
            link._sync()
            chip.write(pemu_board.A_CTRL, 0)
        except Exception:
            pass
        raise
    replies.close()
    if log is not None:
        log["gaps"] = gaps
        log["fills"] = [(b * 10 / baud, f) for b, f in st.fills]
    chip.write(pemu_board.A_CTRL, 0)
    chip.write(pemu_board.A_DMA0 + ENGINE, 0)
    return st.low
