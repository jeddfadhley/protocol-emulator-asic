# WEAVE-8 receive

**Claimed grade — pass.** All payload lengths 1 through 16, including
single-bit correction independently in every codeword. The host loads a
fixed table at setup, marks the end of playback and reads length-prefixed
messages from packet RAM. Each payload word already contains a whole byte.

| Engine | Program | Assembled instructions | Purpose |
| --- | --- | ---: | --- |
| 0 | weave.pasm | 93 | Header, de-interleaving, correction and byte assembly |
| 1 | spacing.pasm | 26 | CLK intervals, predicted frame end and gap |
| 2 | guard.pasm | 12 | DAT setup and hold, final levels |

Counts are `len(assemble_file(...))`, including both words of `ljmp`.
All engines run at CLKDIV 0. Nothing drives pins.

## Data path

Engine 0 waits for alternating CLK levels and shifts DAT one tick after
each edge. Both inputs have the same synchronizer latency. DAT must be
stable then, and engine 2 checks the whole required window. The longest
valid path back to a CLK wait takes 19 clocks, including the two busy
clocks per MAC read. The minimum interval is 38. RX DMA transfers after
a push fall outside the MAC's RAM accesses.

The header lookup gives N-1. The firmware pushes N, then walks addresses
256 through 256+2N-1 once per plane. Plane 1 overwrites the scratch
words. Planes 2 through 7 shift one more bit into each prefix. On plane
8, engine 0 completes and looks up each codeword, keeps the high nibble
in CRC while receiving the low one and assembles them with a four-bit IN.
It sets flag 0 on the last byte, 15 clocks after the final falling edge.

RAM 0 through 255 maps a complete received codeword to the unique nibble
within Hamming distance one, or 0xffff for uncorrectable. The host builds
this constant from the 16 legal words before listening. The firmware
indexes it and checks the error value for both header and data. This
avoids needing XOR instructions. The result matches the specified syndrome
rule for all 256 inputs, checked independently in check.py.

Wide RX DMA writes up to 16 × 17 words starting at 512. For k messages
and B total bytes, receive uses B+k+2 reads (flags, DMA address and the
words) and two writes (end flag and RAM address). No polling is needed.

## Timing checks

I used the NRZI line decoder as an indicator of recent transitions.
With re-sync on both edges, SAMPLE=1 and BITINC=floor(65536/D), the
first sample is on the edge because BITINC exceeds 256. The next crossing
is at increment D+1 for both D=21 and D=37. Each transition therefore
samples a changed level and makes RX_BIT low. It goes high again after D
undisturbed clocks. Even a one-clock pulse restarts this interval. The
result is visible to instructions one clock later.

* On DAT, D=21. Checking RX_BIT at CLK edge t plus 11 sees through t+10
  and rejects any transition from t-10 through t+10 inclusive.
* On CLK, D=37. An edge at t is seen at t+1. RX_BIT must be high at
  t+38, excluding any intervening edge. Inside a frame the next WAIT
  accepts a low at t+39 through t+63, exactly spacings 38 through 62.
  A timeout rejects truncated frames. When flag 0 predicts the end,
  checks at t+38, 70, 102, 134 and 150 cover all forbidden spacings
  through 149. The next open-ended wait accepts a new frame from t+151.
  This avoids any limit from TIME wrapping during long gaps.

## Decisions and limitations

* TASK.md gives no invalid-capture JSON value. Flags 1, 2 and 3 report
  codeword/initial level, CLK/framing and DAT/final level faults. I return
  None on a fault so the kit reports a problem. A quiet valid capture
  returns an empty list. I used the kit's `info["clocks"]` including its
  2,000 lead clocks. Playback holds the first and last levels.
* The wires have no end marker. Flag 4 marks the supplied capture length.
  In the model sample c is driven after cycle c and reaches an instruction
  at c+3. The flag is visible at L+2, so the check at t+148 rejects
  L-c <= 149. A TIME read immediately after starting engines 0 and 1
  measures the extra access clocks for symmetric host padding. Setup
  uses that value to schedule the marker. Both direct and padded runs
  distinguish 149 from 150.
* ISA section 4 describes the SPI snapshot and commit edges but the
  exact bench transaction schedule on RTL is unavailable. An SPI read
  takes its snapshot earlier in the transfer than a write commits. I
  expect a late marker there, which can let a malformed capture with
  too little final idle pass. Valid captures already include that idle.
  I did not run RTL.
* ISA sections 2.6 and 8.3 were the hardest to combine with the timing
  budget. I checked the NRZI phase restart and threshold crossing against
  the model and counted MAC busy ticks separately from instruction ticks.
  Programming.md, “Tips”, covers DMA but gives little guidance on using
  packet RAM as firmware scratch. I used the MAC's RD and WR commands
  with owner 0, and the wide DMA registers to avoid the short form's
  128-word wrap.

## Reproduction

From the repository root, for example,

```sh
export PYTHONDONTWRITEBYTECODE=1
export PEMU_MEMINIT=random:42
python3 stranger/f13b/sender.py min
python3 stranger/kit/run_receive.py f13b stranger/f13b/signal.txt stranger/f13b/msgs.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/f13b/check.py
```

The sender uses the parity equations and a bit-plane transpose, with
default seed 13. I ran the following modes through run_receive.py.

* `example` reproduces the given [92] waveform with 50 leading idle clocks.
* `min`, `max`, `mix` use spacings 38, 62 and random 38..62 respectively,
  gaps of 150 and DAT changes at the 11-clock limits. `long` uses 70,000
  clocks between frames.
* `fast`, `slow` use rate factors 0.97 and 1.03 with independent jitter
  from -2 through +2 clocks. `clean` uses a random in-range rate and
  uncorrupted words. All except `example` and `clean` flip one bit in
  each header and data codeword, cycling through all eight positions.
* `full` sends all 256 byte values in sixteen 16-byte messages. I also
  ran `min` and `full` with the 220-clock host padding.

All eleven runner invocations returned the exact list and reported
`rules: OK`. The padded full batch used 274 of 1,344 reads and 2 of
336 writes. The padded minimum-spacing batch used 154 of 864 reads and
2 of 216 writes.

check.py exercises both sides of the timing boundaries, one-clock DAT
glitches, non-idle endpoints, no edges, all-zero data, missing and extra
edges, double-bit errors, and the lookup table. It checks the actual
firmware fault flags on invalid cases. All checks passed.
