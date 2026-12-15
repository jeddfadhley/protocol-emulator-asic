# Caliper receiver

**Claimed grade — pass** for the six complete 24-pulse frames in TASK.md.
The assembler reports 9 instructions for `caliper.pasm` (engine 0, words 0–8).
The only signal operations are waits on CLK and reads of DATA.

## Timing and packing

At 50 MHz with CLKDIV 0, a tick is 20 ns. The program waits for CLK
low, then tries to see high with TIMEOUT = 899. An early high restarts
the search. After 900 unsuccessful evaluations (18 µs), the trap arms
the receiver for the first rise. That exceeds even the 16.2 µs maximum
spacing between rises in a frame. The initial 20 µs minimum idle plus
the runner's 2,000-clock lead leaves ample time to arm. The wait for the
first rise has no timeout, so the long inter-frame idle needs no counter.

Both inputs have the same two-clock synchronization delay. If a rise is
sampled at chip edge k, WAIT completes at k+2 and IN at k+3 sees DATA
from k+1. Even allowing opposite 10-clock jitter on both edges, the
shortest high is 125 − 20 = 105 clocks and the shortest low is
250 − 20 = 230 clocks. The next rising wait starts two ticks after the
falling wait succeeds. No sampling phase accumulates across bits.

X starts at 23 and the loop samples 24 times. Right shifting with
autopush at 16 produces the full unsigned count first. Eight zero bits
then shift the final eight wire bits into the low byte of the second
word, with sign at bit 4 and inch at bit 7. RX DMA drains both words to
packet RAM without host service. Its 128-word allocation leaves room to
detect extra frames. After playback and 32 clocks for the final transfer,
the host checks the number of words, reads them in order and masks the
two flags. A zero retains both flags. There is no unit conversion.

## Checks

From the repository root, the full-spacing test uses

```sh
python3 stranger/caliper/sender.py
python3 stranger/kit/run_receive.py caliper stranger/caliper/SIGNAL.txt stranger/caliper/MSGS.json --slow 220
```

The model returned all six messages in order and reported `rules: OK`
over 27,529,590 clocks. Receive used 13 reads out of 232 allowed and
one write out of 58 allowed (the packet RAM read address).

The six frames start after 20 µs of initial idle and use 100 and 150 ms
start intervals. They include zero, 65535, 12345, alternating patterns
and negative zero, covering all sign/unit combinations. Nominal periods
span 10–16 µs, high fractions 25–50% and DATA delays 10–50% of the low
interval. The sender offsets rises by 0 to 10 clocks and falls by −10
to +10 clocks. I checked the generated edges, including a 105-clock high
and an 810-clock interval between rises.

For quicker model tests I used `--compact` on the sender, shortening only
the frame spacing to 0.5 ms. The six cases passed with slow host accesses
and again with normal accesses and `--idle 50000 --seed 278` (1 ms initial
idle). Three more compact runs set each of the 18 payload bits alone in
turn (`--single-bit` 0, 1, 2 with seeds 100, 101, 102 and `--idle 50000`).
All three batches passed at both host speeds. I used the reference model
only. The slow option simulates host latency. I did not run RTL.

## Manual feedback and decisions

- ISA §3 “WAIT sources” limits edge waits to offsets 0–7. With IN_BASE
  set to 9 for DATA, CLK would be offset 15. I used alternating absolute
  GPIO level waits on pin 8, starting from known low. The pin table in
  §1 was important here because input and output index 8 refer to
  separate physical wires.
- ISA §2.2 specifies the timeout precisely. I used the trap as the
  successful idle test, so the sticky TIMED_OUT bit is expected.
- The “Host side” section in programming.md shows register writes but
  lacks an async receive example using DMA. I checked sw/pemu/hostapi.py
  for the setup/start split, the order of the DMA state tuple and how
  ram_read sets the address.
- TASK.md estimates at least 3.5 µs of DATA setup. The stated fractions
  allow 2.5 µs before jitter at 10 µs and 50% duty. I used the fractions
  and relied on stability through CLK high. I assumed complete frames
  as specified. A truncated frame could make the bit loop wait into the
  next frame.
