# swim: STM8 SWIM host on PEMU

## Grade claimed

**pass**, but the official judge cannot confirm it. The judge's stand-in
decoder runner crashes on the swim decoder before it reads a single sample,
whatever the trace (details below). With the decoder started the way
libsigrokdecode starts it, the same stand-in decode loop says PASS on the
judge's own seed and on 25 other seeds.

Judge's last output line (`python3 stranger/judge.py swim`):

    AttributeError: 'Decoder' object has no attribute 'samplerate'

The judge prints a traceback and no verdict line. The crash is in
`judge.py` line 85 (`sigrok.decode`) → `sw/pemu/sigrok.py` `_instance` →
`decoder/swim/pd.py` line 116 (`start()`).

`python3 stranger/swim/verify.py` (same rng seed `swim:<beacon>`, same PASS
rule, decoder started metadata-then-start):

    swim [swim:dry-run]: PASS  (44969 clocks, 32 frames; cmd 4, data-write 16, ack 32, nack 0)

`verify.py 1 2 ... 25`: 25/25 PASS.

### The judge problem

`sw/pemu/sigrok.py::_instance` calls `inst.start()` and then
`inst.metadata(SRD_CONF_SAMPLERATE, ...)`. The swim decoder never sets
`self.samplerate` in `__init__`, and its `start()` begins with
`if not self.samplerate:`, so `start()` raises AttributeError. libsigrokdecode
(sigrok-cli, PulseView) passes the samplerate metadata before it starts the
decoder. That is the only order in which this unmodified decoder can work, so
I believe sigrok-cli would decode the trace. sigrok-cli is not installed here,
so I could not check that.

Because the judge crashes in `sigrok.decode`, `judge.py --export` also
crashes before it writes anything, so the second judge never gets the
trace either. `verify.py --export OUTDIR` writes `OUTDIR/swim.sr` and a
manifest for `python3 -m pemu.sigrok_cli compare OUTDIR/manifest.json`.

What I decided: I did **not** make attempt.py monkeypatch the judge or the
stand-in. It would have been easy, but the rules say not to change the
judge. The fix is kept apart, in verify.py, which changes nothing on disk
and swaps only the call order for its own run.

## Programs

| file | instructions |
|---|---|
| `swim_tx.pasm` | 21 (one engine, engine 0) |

CLKDIV = 5, so one tick is one SWIM clock (120 ns, 8.33 MHz, close to the
STM8's 8 MHz HSI). A bit is 22 ticks (132 clocks): '0' is 20 low and 2 high,
'1' is 2 low and 20 high. The wire is GPIO pin 0, open drain (PIN_OUT = 0,
the program drives PINDIRS) with the bench's pull-up, so the target can drive
its ACK bit on the same wire.

The firmware produces all of the signalling:
- the start bit and the 3-bit command or 8-bit byte, MSB first;
- **the parity bit, computed on chip**: CRC unit with CRCPOLY = 0x8000 and
  CRC_OUT, so CRC[15] is the running XOR of every `out x, 1`, sent with
  `mov x, ::crc`;
- releasing the wire, waiting for the target's ACK (with a timeout trap),
  sampling it mid-bit, and holding off the next frame until the ACK bit
  ends. A NACK sets flag 0; no ACK at all traps and sets flag 1. I tested
  both paths with a target that always NACKs and with no target.

## What the host does

- Configures the engine, clears PIN_OUT bit 0 (open drain) and enables it.
- Feeds one TX word per frame: `[15:12]` the number of data bits (3 or 8),
  `[11]` the start bit (0, host), then the bits MSB first. This is packing
  only. The host computes nothing the protocol needs; the parity is made on
  chip.
- Reads FLAGS at the end and fails the scenario if any frame was NACKed or
  not ACKed.

The target is the other side, a bench GPIO device in attempt.py
(`Stm8Target`). It decodes the host's bits by pulse width, follows the
SWIM command, count, 24-bit address and data framing, checks start bit and
parity, and drives an ACK ('1') one SWIM clock after each parity bit, or a
NACK on a bad frame. The scenario also fails unless the target saw every
frame with good parity.

Messages, all from rng: 4 to 7 transactions. Each is either SRST (20%) or
WOTF with N = 1 to 8, a random 24-bit address and N random bytes. The
annotation class checked is `byte-write`, the decoder's text for every host
frame (commands and bytes: `0x02`, `0x05`, ...). I also checked that `cmd`,
`bytes`, `address` and `data-write` decode to the sent values, with every
frame ACKed and no NACK.

## Hard, missing or unclear

- **The judge stand-in's start/metadata order** (`sw/pemu/sigrok.py`, not
  the manual). See above. It blocks this protocol completely.
- isa.md §2.3 (CRC unit): nothing says a 1-bit "CRC" is a parity
  generator, but the formula makes it plain (poly `1 << 15`). Note that
  CRC_OUT feeds only `out dst, 1`, so `out y, 4` (the bit count) does not
  disturb the parity. I relied on "every completed `OUT dst, 1`" meaning
  any destination, including X. The model agrees.
- isa.md §3 "MOV destinations": `mov pindirs, ~x` writes `OUT_COUNT` bits,
  so with OUT_COUNT = 1 only bit 0 of `~x` matters. This is implied by the
  PINS wording rather than stated for PINDIRS. The model agrees.
- Decoder detail, not a manual issue: the decoder's bit timeout equals the
  measured start-bit length. With all bits the same length, every other bit
  edge lands on the timeout sample. The decoder still decodes those bits
  correctly (it only moves the next bit's start by one sample), so I kept
  the 22-clock bits SWIM specifies.
- Not implemented (not needed for the decoder or the messages): the
  entry sequence (4 × 2 kHz + 4 × 1 kHz pulses), the target's sync frame,
  high-speed mode, ROTF (it needs the host to receive target frames) and
  retransmission after a NACK (the firmware only flags it).
