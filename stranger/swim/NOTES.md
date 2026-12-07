# SWIM (STM8 Single Wire Interface Module) on PEMU — host side

## Claimed grade

**pass**, but the judge never confirmed it. The judge prints no verdict line,
because its stand-in decoder host crashes before decoding anything (see below).

Last line of `python3 stranger/judge.py swim`:

    AttributeError: 'Decoder' object has no attribute 'samplerate'

### Why the judge crashes (not caused by the attempt)

`sw/pemu/sigrok.py`, `_instance()`, calls the decoder's `start()` first and
`metadata(SRD_CONF_SAMPLERATE, ...)` after it. The SWIM decoder
(`decoder/swim/pd.py:116`) reads `self.samplerate` inside `start()`, and its
`__init__` never sets it. So every SWIM trace crashes the stand-in, whatever
the trace holds. sigrok-cli sends the samplerate first and then calls
`srd_session_start`, so the decoder works there. `--export` crashes at the
same call, so no `.sr` file or manifest is written for the real
sigrok-cli either. I did not change the judge or `sw/`.

To check the trace anyway, I wrote `check.py` (in this directory). It runs
`attempt.py` the same way the judge does: same `ModelBench`, same `Trace`
monitor, same decoder file, and the stand-in's own `wait()` machinery. The
only difference is that it calls `metadata()` before `start()`, then applies
the judge's rule (texts of the chosen class equal the returned list, and no
"warn" or "error" annotation names). Results:

    python3 stranger/swim/check.py            -> seed 'swim:dry-run': PASS (362960 clocks, 34 frames)
    python3 stranger/swim/check.py 1 ... 40   -> 40 of 40 PASS

The decoder also shows `enter sequence`, `synchronization frame`, the
commands (`write on-the-fly`, `system reset`), byte counts, addresses,
data writes, and the injected `nack`s.

## Programs (instruction counts)

| File | Engine | Words | Job |
|------|--------|-------|-----|
| `swim_entry.pasm` | 1 | 16 | Entry sequence: an initial low, then 4 periods of 0.96 ms and 4 of 0.48 ms (tick = 5 µs, CLKDIV 249). Then it raises flag 0. |
| `swim_tx.pasm` | 0 | 25 | Waits for flag 0 and the target's sync frame. Then, for each frame: start bit '0', 3 or 8 data bits MSB first, parity, wait for the ACK and sample it, resend on NACK. One tick = 1 SWIM clock (CLKDIV 5, 8.33 MHz). Bits are 22 ticks long: '0' is 20 low + 2 high, '1' is 2 low + 20 high. |

The SWIM line is pin 0 (uio[0]), open drain. PIN_OUT[0] stays 0 and the
firmware drives PIN_OE through `set pindirs` / `mov pindirs, ~x`. The
parity is computed on chip: the CRC unit runs as a 1-bit CRC
(`CRCPOLY = 0x8000`, `crc_out`, `mov crc, null` per frame), so `CRC[15]` is
the running XOR of the bits sent with `out x, 1`. `mov x, ::crc` moves that
bit to bit 0. For a retransmission, the frame word is kept in the ISR
(`mov isr, osr`) and copied back on a NACK (`mov osr, isr`).

## What the host does besides feeding data

- Setup only: loads both programs, sets the config registers (CLKDIV,
  bases, `crc_out`, `CRCPOLY`, X = Y = 3 for the entry loop counts), and
  enables both engines with one restart.
- Data format: one TX word per frame, `[15:12]` = data bits - 1, then the
  bits MSB first. The host decides which frames are 3-bit commands and
  which are 8-bit bytes, because it builds the messages. It computes
  nothing that the protocol signals: the start bit, parity, timing, ACK
  check and retransmission all happen in the firmware.
- `b.send(..., polls=1_000_000)`: the default 100 000 polls ran out while
  the entry sequence (about 6 ms, 310k clocks) was holding up the frame
  engine.

## Stimulus (the target), in attempt.py

`SwimTarget` is a pin-level GPIO device. It does the following:

- Counts the entry pulses (lows longer than 100 µs). 20 µs after the ninth
  one ends, it sends the sync frame: 128 SWIM clocks low.
- Samples each host bit 11 SWIM clocks after its falling edge.
- Follows the SWIM state machine: CMD, then N, then 3 address bytes, then N
  data bytes.
- Checks the start bit and parity, then answers 2 SWIM clocks after the
  parity bit ends: ACK = '1', NACK = '0'.

Two received frames per run, picked by rng, are NACKed to exercise
retransmission. The decoder shows a NACKed frame twice in `byte-write`
(once as sent, once as resent), and the expected list includes both. The
expected list is built from the rng messages and the NACK set. The scenario
also checks that the target model received exactly that sequence.

Messages: 4 to 7 per run. Each is SRST (probability 0.15) or WOTF with
N = 1 to 8 random bytes to a random 24-bit address. The checked class is
`byte-write`: every frame the host sends (command, count, three address
bytes, data), as `0x%02x`.

## Decisions I was unsure about

- **Entry sequence shape.** The decoder's comment says "4 pulses at 2 kHz,
  then 4 at 1 kHz". Its code wants four equal rising-to-rising periods,
  then four of half that length. That means slow first (1 kHz, then 2 kHz,
  as I remember the STM8 spec). I followed the code. The decoder checks
  only the ratio, within 2 samples, so I used 0.96 ms and 0.48 ms, which
  are exact tick counts.
- **Parity** is the XOR of the data bits. The host's start bit is 0, so
  including it or not gives the same result. The decoder does not check
  parity, but the target model does.
- **Target timing** is my choice: sync 20 µs after the entry sequence, and
  ACK 2 SWIM clocks after the host's parity bit ends. The host waits for
  the ACK's falling edge, so it works with any delay. There is no timeout:
  a target that never answers hangs the frame engine. `wait ... timeout`
  plus `.trap` could add one.
- **Read on-the-fly (ROTF) is not implemented.** It needs the target to
  send data and the host to ACK each byte. That would be a receive mode in
  the firmware (about 15 more words would fit), but I spent the session on
  the write path. The decoder would show ROTF in `byte-read` / `data-read`,
  not in the checked class. Only low speed is implemented, not the
  high-speed bit format.
- **Annotation class `byte-write`** covers every host frame, not only the
  WOTF data. A framing or ACK mistake would shift the decoder's
  CMD-versus-byte state and show up in this class.

## What was hard, missing or unclear in the manual

- **The judge, not the manual:** the stand-in calls `start()` before
  `metadata()`, so the SWIM decoder cannot run at all (see above). This
  blocked the official verdict.
- isa.md §1 (Pins) says how a *released* pin reads only for loopback
  ("reads as pulled up"). That GPIO pins 0-7 are open collector with
  pull-ups on the bench, and that a device can pull them low even while the
  chip drives high, is stated only in `sw/pemu/periph.py`. That is what
  open-drain protocols with a reply from the other side need to know.
- isa.md §3 (Pin writes): side-set wins over the instruction's own write
  *in the same tick*. On a one-wire bus that is the only pin, so side-set
  cannot be used on it at all (every instruction must carry a side value).
  I used plain `set pindirs` / `mov pindirs` with no side-set. The text is
  clear; a note in programming.md's Tips would help.
- isa.md §2.3 (CRC): parity as a 1-bit CRC (`CRCPOLY = 0x8000`) works and
  follows from the definition, but it is not listed in the examples.
  `mov x, ::crc` to bring `CRC[15]` to bit 0 for `mov pindirs` worked as
  described.
- programming.md, Instructions table: the `set` row lists only
  `pins x y pindirs`. Flag, wake and skip are separate rows, which is fine.
  Nothing else was unclear for this protocol.
