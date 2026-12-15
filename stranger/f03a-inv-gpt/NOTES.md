# RUNTRIT receiver

**Claimed grade — pass.** I expect all valid messages of 1 through 15 bytes
across the full receiver windows. I tested the reference model only.

| Engine | Program | Assembled 16-bit words | Job |
| --- | --- | ---: | --- |
| 0 | `runs.pasm` | 56 | Measure runs, classify START and trits, detect gaps |
| 1 | `bytes.pasm` | 76 | Decode pairs, assemble bytes, check length, padding and CRC, deliver payload |
| 2 | `guard.pasm` | 68 | Catch short runs while engine 0 is doing arithmetic |

Counts come from `len(assemble_file(...))`, including both words of each
`ljmp`. The engines run at one tick per clock. Only engines 0 and 2 look
at DATA, on pin 8. None drives pins.

## Timing and checks

Engine 0 reads TIME one tick after an edge to finish measuring the run
and saves its complement two ticks after the edge to start the next
measurement. Adding gives the width minus two modulo 65536. Unsigned
range tests subtract the lower limit and compare against the number of
accepted widths. This gives exactly 180–220 for START and 42–58, 70–90,
98–122 for either trit polarity. The next edge wait arms at +30.
Engine 2 checks every sample from +1 to +32 with zero-timeout waits
after each transition. This also catches a pulse hidden entirely inside
the arithmetic.

A trit wait stalls from +30 through +395 inclusive if the line stays
steady. TIMEOUT is 365. A high timeout is an error. For low, engine 0
alerts engine 1 at +398, checks the line again at +399 and is ready
for START at +400. A rise during +396 through +399 either fails that
check or trips engine 2. Flag 7 latches an error on any engine.

Flags 0 and 1 carry trit values, with both clear for zero. Flag 2
strobes at +27 on every path. Engine 1 computes 3a+b, rejects 8, and
shifts the three bits MSB first. Its longest path from consuming b to
waiting for the next a is 45 ticks, including one byte completion.
At minimum widths the next a is available after 42 ticks and stays
latched. The last test of its value is by tick 52, before the earliest
overwrite at tick 63. The next b cannot arrive before tick 84.

A sentinel starts at ISR bit 7. It reaches bit 15 with the eighth bit.
The only legal residual ISR values are 128, 256 and 512, covering zero
to two zero pad bits. Engine 1 also requires 2–16 complete bytes. The
CRC unit takes each data bit through `in x, 1` with polynomial 0x0700.
Feeding the matching CRC byte yields zero, and any zero padding keeps
it there. The unused CRC extension holds back one byte so the received
CRC itself never enters the host stream.

DMA channel 1 stores one word per payload byte (0x8000 plus the byte)
and a zero commit word per verified frame. The host reads the DMA
position and error flag, then copies the low bytes into lists separated
by commits. An uncommitted suffix is ignored. For B payload bytes and
K messages this takes B + K + 2 reads and one write. At most 256 of
1024 RAM words are needed in the stated judging range.

## Tests

From the repository root I ran the following for each of `example`,
`min`, `max`, `windows`, `fast`, `slow`, `jitter` and `full`, using the
default seed 403.

```sh
python3 stranger/f03a/sender.py example
python3 stranger/kit/run_receive.py f03a stranger/f03a/signal.txt stranger/f03a/messages.json
python3 stranger/kit/run_receive.py f03a stranger/f03a/signal.txt stranger/f03a/messages.json --slow 220
```

All 16 runs returned the exact lists with rules OK. The example uses
the task's literal durations. The sender checks both worked CRCs.
The other captures have 16 messages apiece. Tests included all lower
and all upper window endpoints, independent random in-window widths,
400-clock gaps, and 0.97, 1.03 and random duration factors with
independent integer edge jitter from -2 to +2. The full capture used
16 messages of 15 bytes each, with 258 reads and one write.

I also ran `PYTHONPATH=sw:stranger/kit python3 stranger/f03a/checks.py`
using the kit's playback and host guard on ModelBench. It passed idle,
long idle and gap across TIME wrap, 16 maximum-length zero messages
at minimum widths, all 256 single-byte messages, and every integer
START and trit width in both trit polarities. It rejected 49 malformed
captures including glitches, window misses, bad pairs, cutoffs, wrong
lengths, bad CRC and nonzero padding even with zero CRC residue.

## Decisions and manual feedback

- I took the receiver's 400-clock boundary as authoritative, including
  between frames, despite the 500-clock sender minimum. The independent
  width sweeps intentionally go beyond ordinary rate and jitter variation.
- The hardest timing detail was combining ISA 2.2, "Wait timeouts",
  with section 3, "WAIT sources". I counted the first evaluation that
  records the any-edge baseline as the first stalled evaluation. An
  example showing the first and last samples with a timeout would help.
  I checked the resulting boundary at 395 through 400.
- The "Measure time" tip in programming.md uses the same offset on both
  edges. Sharing one edge between two measurements requires accounting
  for the extra tick. ISA 2.1 explained the counter order. ISA 2.3 also
  clarified that only one-bit INs feed CRC, so the seven-bit sentinel
  initialization is safe. I used the comma in `set flag, 5` from the
  programming guide's instruction table. The prose shorthand `set flag`
  was less clear alongside `wait 1 flag 5`, which takes no comma.
- The kit includes its lead time in `info["clocks"]`. I allowed one
  playback clock, two synchronizer clocks and 23 clocks from the 400th
  low sample to the DMA write, including one pre-read clock. The manual
  describes continuous pins, with no capture-end indication to firmware.
  Playback holds the last level during host accesses. A final low cut
  off at 399 samples gave no message on ModelBench, but with `--slow 220`
  the held low reached 400 before the read and the message was returned.
  An actual rising edge at 399 was rejected at both speeds, and a gap of
  400 worked at both. I treat the held level as real pin input. This
  distinction only affects invalid recordings, whose return is unspecified.
