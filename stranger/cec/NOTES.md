# CEC (HDMI-CEC initiator) on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py cec`):

    cec: PASS  (1595137 clocks, decoder cec)

The second judge (real sigrok-cli) could not be run here: `sigrok-cli` is not
installed on this machine (`python3 -m pemu.sigrok_cli compare` fails with
FileNotFoundError). `--export` works, and the trace is ready for it.

## What is where

- `cec_tx.pasm`: **20 instructions** (one engine, engine 0, wrap 0-19).
  It does all the signalling: signal-free gap, start bit (3.7 ms low,
  4.5 ms total), data bits (0: 1.5 ms low; 1: 0.6 ms low; 2.4 ms each), EOM,
  and the initiator's ACK bit (sent as logical 1). Open drain: `PIN_OUT` stays 0
  and side-set drives the pin direction (`.side_set 1 pindirs`), so a follower
  can pull the line low during the ACK bit without fighting the chip.
- `attempt.py`: annotation class `frame` (the decoder's `xx:yy:..` text of
  each frame). It sends 8 frames, each a random header byte (random
  initiator and destination, broadcast included) plus 0-15 random bytes.

## What the host does

Only feeding data: one 16-bit word per CEC block, `SOM<<15 | byte<<7 | EOM<<6`.
The host sets the SOM and EOM flags (it knows where frames start and end);
it computes nothing else. No checksum exists in CEC.

## The other side (stimulus in attempt.py)

`Follower` is a bench GPIO device (a CEC follower): it watches the wire,
decodes start/bit pulses, reads the destination from the header, and for
directed frames (destination != 0xF) holds the line low to 1.5 ms in each
ACK bit (logical 0 = ACK). For broadcast frames it leaves the ACK bit at 1,
which the decoder reads as ACK. Without it every directed multi-byte frame
would end after its header as NACK.

## Decisions I was unsure of

- **Chip clock.** The judge runs at `SAMPLERATE` clocks per second, and the
  Python model runs ~75k clocks/s; CEC frames are up to ~400 ms, so at 50 MHz
  a run takes many minutes. CEC needs only 0.1 ms resolution, so attempt.py
  says the chip runs at 1 MHz (`CLKDIV = 99`, one tick = 0.1 ms). The
  firmware is the same at any clock: `CLKDIV = clk / 10 kHz - 1`.
  `PEMU_CEC_CLK=50e6` reruns at 50 MHz (CLKDIV 4999). Checked with
  `PEMU_CEC_FRAMES=1`, seed "s2": 7,630,039 clocks, frame `e5:58:59:f1:8b`
  decoded as expected, 5 ACKs, no warnings. (Longer runs at 50 MHz need a
  lot of memory: the trace is one Python int per clock.)
- **Host polling.** `bench.send` polls STATUS at most 100,000 times per word
  (300k clocks); at 50 MHz one CEC block takes 1.2M clocks, so attempt.py
  passes `polls` scaled to the clock. Only the host's patience changes.
- **ACK/NACK handling by the initiator.** The firmware does not sample the
  ACK bit, retry, or check arbitration (a real initiator would stop on NACK
  and retry). The decoder does not need it and the follower always ACKs, so
  I left it out to keep the program short; it would fit (`in pins, 1` at
  ~1.0 ms into the ACK bit and a push, a few more instructions).
- **EOM bit of 1 is 0.1 ms long** (2.5 ms instead of 2.4 ms) because the
  exit from the bit loop costs one tick on that path; within the decoder's
  2.05-2.75 ms window, and within the CEC spec's tolerance.
- **Signal-free time** before each frame is 12.9 ms (>= 5 bit periods), the
  value CEC asks of a new initiator; the decoder needs >= 4.1 ms of idle
  after the last ACK to close a frame.

## Hard, missing or unclear in the manual

- isa.md section 1 says released pins 0-7 read as "pulled up" only in
  loopback mode; what an external released pin does is a board matter. I
  relied on the bench (`periph.resolve`: a released uio pin is 1 unless a
  device pulls it low), i.e. an external pull-up, as CEC has.
- The engine block table (isa.md section 4) does not give the width of
  `CLKDIV`; I assumed 16 bits like every register (I need at most 4999).
- programming.md lists `.side_set n pindirs` but isa.md only names the
  `SIDE_PINDIR` bit; it was clear enough with `onewire.pasm` and
  `EngineConfig` (`side_base`; the assembler sets SIDE_PINDIR).
- Nothing was missing for this protocol: timing is long and simple.
