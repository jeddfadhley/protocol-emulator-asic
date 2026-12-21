# SQUISH receive

**Claimed grade — pass** for the receive task. The engines measure DATA,
validate symbols, identify frames, discard references and snaps, count
bits and assemble bytes. There is no checksum. The host drains complete
bytes, splits at firmware delimiters and respects the firmware error flag.
It also supplies the capture boundary from the provided clock count.

| Engine | File | Instruction words | Work |
|---|---|---:|---|
| 0 | decode.pasm | 31 | Symbol transitions, byte assembly, delimiter |
| 1 | measure.pasm | 31 | Five-clock windows and idle detection |
| 2 | edge.pasm | 32 | Edge timing, bit and byte counts |
| Total | | 94 | Three separate memories at origin zero |

These would exceed a shared 32-word block. All run at one tick per clock.
I would have used any-edge waits, TIME, add and a wait timeout to timestamp
edges and find idle. Instead the engines use level waits, delayed branches,
down counters and flags. A FIFO drain with periodic STATUS reads replaces
packet RAM and DMA.

## Timing and handoff

DATA stays input-only. I took "only listens" to apply to the protocol
wire. In normal mode the spare bidirectional pads can carry state between
engines. This requires uio[0..6] free and undriven externally. Loopback
would hide DATA. The bench models the pads reading back the driven levels.

* Take t as the clock when the synchronised DATA flip reaches the engines.
  Engine 2 waits for the opposite level, checks stability and raises flag
  0 at t+12. Engine 1 consumes it at t+13. This delay gives engine 1 time
  to finish the preceding symbol, even when that symbol ended one clock
  early. Every flip starts a fresh time base.
* For n from 8 through 16, engine 1 checks for the old level at t+5n-2
  and the new one at t+5n+1. The difference admits exactly three possible
  edge positions for an isolated transition. X starts at 8 and decrements
  once per window. On a hit, uio[4:0] carries X = 16 - n. Flag 1
  announces the code after the pads have settled. If all nine windows
  miss, the engine checks for a premature change through t+249. It sends
  code 16 for idle and is ready for the next flag at t+263, including a
  new first flip at t+250.
* Engine 0 keeps the previous code in X and reads the current code into
  Y. After decrementing X, equality means bit 1. Otherwise equality
  after two decrements of Y means bit 0. It reloads the original Y from
  the pads in that case. Code 0 or 8 requires a snap, which uses the
  same code-4 check as the reference. Left shifting and autopush at
  eight bits yield one byte per word, including zero.
* Engine 0 pulses uio[5] for 16 clocks on a data bit. Engine 2 samples
  uio[5:4] at t+25. A start resets its counters, a reference or snap
  leaves them alone, and a bit advances them. It asserts uio[6] only
  at a whole-byte boundary in the range 1..16. Engine 0 checks this
  before pushing 0xffff on idle. Errors latch flag 7. TASK.md gives no
  JSON error value, so receive returns [] for an invalid capture,
  discarding even a valid prefix. The flag distinguishes it from stillness.

## Host timing and limits

The runner holds the final level after playback. To let firmware detect
a short tail, the host sends one zero to engine 1's TX FIFO at capture
end with a fixed pipeline adjustment. An idle check does a nonblocking
pull at t+256. An empty FIFO yields X = 0xffff from the last decrement.
A zero means the capture ended too soon. Playback stages the sample for
one clock and the synchroniser takes two. For exactly 250 trailing
samples the pull is therefore at end + 3 + 256 - 250 = end + 9. A write
on that clock becomes visible on the following clock. The host measures
access costs during the 2,000-clock lead and avoids crossing the token
deadline during a drain. It uses no signal timing observations.

The model write lands on its last clock, including with --slow. For
SPI I used the earliest possible last bit after 23 SCK periods at clk/8
as a conservative bound. This protects a valid minimum tail. A later
write strobe could let a slightly short tail pass on hardware. I could
test the reference model and padded host, not the RTL SPI bench.

The host normally checks FIFO occupancy every 900 clocks and drains the
reported batch. It budgets 16 reads per message plus 64, adding four
per collected byte, with room reserved for the final drain and flag read.
It makes two writes. Gaps have no upper bound in TASK.md. The firmware
waits indefinitely for the next frame. For exceptionally long captures
the host spaces idle polls farther apart to stay within its read limit.
With four FIFO slots and no interrupt wait in the allowed API, I cannot
guarantee collection if an arbitrarily long silence and a dense burst
share a capture. Multiple illegal flips entirely between stability
checks can also escape detection. The timing argument assumes at most
one flip within a sampling window, as holds for valid senders.

## Checks

From the repository root run `sh stranger/squish-rx/check.sh`. The
sender in generate.py walks the lengths from 12, appends every required
snap and jitters each spacing independently. The script runs the supplied
pio_check.py around run_receive.py. It writes temporary signal.txt and
messages.json beside the hand-in.

* 13 runs including stillness, 167 messages returned exactly in order.
  Both host rules and the plain-PIO rule passed. Tested both starting
  levels, first flip at sample 1, minimum tail 250, gaps 250, random
  250..4000 and fixed 16000. The still test uses high because the runner
  rejects an all-zero signal file.
* Both examples, every byte value, sizes 1..16, repeated wall hits,
  alternating short symbols and 16 consecutive 16-byte messages. Tested
  nominal, constant -1, constant +1 and mixed jitter. The all-byte runs
  covered all 27 legal spacings in both polarities on both host speeds.
  The --slow 220 all-byte run used 425/1344 reads and 2/336 writes.
  The 16,000-clock gap run used 314/384 reads and 2/96 writes.
* reject.py supplies a valid prefix and expects [] for the entire bad
  capture. All 37 cases passed, including early flips, +/-2 errors,
  forbidden gaps through 249, 249-sample tails on both host speeds,
  lone flip, wrong reference, illegal delta, bad or missing snap,
  incomplete bytes and overlength.

## Manual feedback

* ISA sections 1 and 3, "Pins" and "Event flags", were key to counting
  the different latencies. The normal-mode output-to-input path on a
  driven uio pad was less explicit than loopback. I used the bench's
  pin resolution and allowed a pad clock plus the two synchroniser clocks.
* ISA section 3, "JMP conditions" and "PUSH / PULL", resolved two
  important details. A zero counter decrements even on fall-through,
  and an empty nonblocking pull copies X. Together these provide the
  idle check without an extra comparison register.
* Programming, "Test bench", describes start(mask) as simultaneous.
  The host helper in sw/pemu/host.py enables engine 2 in a second write.
  I relied on the idle lead and flag handshake instead of simultaneous
  startup. That section gives total SPI call time but no exact write
  offset relative to bench.cycles. ISA section 4 gives the bit position,
  which led to the conservative bound above.
