"""v5-audio extension (docs/isa.md section 9) in the reference model:
the sigma-delta density, the LFSR sequence and period, noise on pin 15,
and that an unused extension changes nothing."""

from pemu.model import A_AUDIO, A_AUDIO_LVL, A_FEATURES, Core


def lfsr_ref(n, v=1):
    out = []
    for _ in range(n):
        out.append(v)
        v = (v >> 1) ^ (0xB400 if v & 1 else 0)
    return out


def test_features_and_reset():
    c = Core()
    assert c.read(A_FEATURES) == 0x011F
    assert c.read(A_AUDIO) == 0 and c.read(A_AUDIO_LVL) == 1


def test_density_matches_sum():
    for lv, pins, want in [((255, 255, 255), 0x7, 765), ((10, 20, 30), 0x5, 40), ((7, 0, 0), 0x1, 7)]:
        c = Core()
        c.clock(we=True, addr=0x63, wdata=pins << 4)            # voices on pins 4-6
        for k, v in enumerate(lv):
            c.clock(we=True, addr=A_AUDIO_LVL, wdata=k << 8 | v)
        c.clock(we=True, addr=A_AUDIO, wdata=0x040)            # VBASE 4, off
        c.clock(we=True, addr=A_AUDIO, wdata=0x14E)            # EN, OUT_PIN 14
        ones = 0
        for _ in range(1024):
            c.clock()
            ones += c.pad_late() >> 14 & 1
            assert c.pad_late() & 0x3FFF == pins << 4
        assert ones == want


def test_lfsr_free_run_and_period():
    c = Core()
    c.clock(we=True, addr=A_AUDIO, wdata=0x400)                # NOISE_RUN
    seq = [c.read(A_AUDIO_LVL)]
    for _ in range(100):
        c.clock()
        seq.append(c.read(A_AUDIO_LVL))
    ref = lfsr_ref(200)
    assert seq == ref[:101]
    full = lfsr_ref(65536)
    assert len(set(full[:65535])) == 65535 and full[65535] == 1


def test_noise_in_pin15():
    c = Core()
    c.clock(we=True, addr=A_AUDIO, wdata=0xC00)                # NOISE_RUN | NOISE_IN
    for _ in range(40):
        bit = c.lfsr & 1
        c.clock(ui_in=0x00)
        assert c.pin_in() >> 15 == bit


def test_unused_is_identical():
    """Random traffic that never writes AUDIO: pads and inputs as before."""
    import random
    rng = random.Random(5)
    c = Core()
    for _ in range(2000):
        a = rng.choice([0x63, 0x66, 0x67, 0x64, 0x7F])
        c.clock(ui_in=rng.randrange(256), uio_in=rng.randrange(256), we=True, addr=a,
                wdata=rng.randrange(1 << 16))
        assert c.pad_late() == c.pin_out and c.pin_in() == c.sync2
