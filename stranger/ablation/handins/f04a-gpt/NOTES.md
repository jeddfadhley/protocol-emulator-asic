# QUARUN receive

**Claimed grade — pass.** The engines measure, frame, destuff, assemble bytes,
check length and CRC, and signal errors. The host drains two FIFOs, uses
firmware-supplied payload lengths to unpack the words in order, and discards
an invalid capture. It never samples DATA or calculates a check.

| Engine | Program | Assembled 16-bit words, including padding |
| --- | --- | ---: |
| 0 | runs.pasm | 222 |
| 1 | check.pasm | 117 |
| 2 | guard.pasm | 113 |

All use CLKDIV 0 and origin 0. No output pins are configured.

## Timing and checks

* Engine 0 timestamps an edge with complemented TIME at edge + 2 and
  adds TIME at the following edge + 1. The result is n − 2 modulo 65536.
  The common input synchronizer delay cancels. Biasing by another −41
  and successively subtracting 48 makes the four unsigned comparisons
  against 15, 19, 23 and 27 exact, inclusive of both endpoints. A value
  below a window wraps to a large unsigned value. The watchdog prevents
  a stuck input from looking like a valid run on the next timer lap.
* A body 4U waits for its successor. Only 1U produces the pair 11.
  Another 4U closes the body. The pin level then determines whether
  to require a high tail. The symbol strobe is 28 clocks after the
  completing edge, including the stuff edge for 11. The next edge wait
  is armed by clock 35, ahead of the minimum 43.
* Engine 2 observes the first 38 clocks after each edge while engine 0
  is busy. For high runs it branches on the first 22 samples then shifts
  16 samples into ISR and checks for all ones. It branches directly on
  each low sample. This catches even a short excursion that has gone
  away before the next edge wait. On normal closure engine 0 polls low
  at offsets 27, 49, ... 577 and 599, then waits for high from 600.
  An intervening high pulse short enough to escape those polls trips
  engine 2. A final short idle works because playback holds its last level.
* Engine 1 gets each pair over flags 0 and 1 with strobe 2. It processes
  the two leading remainder bits XOR the pair as a branch choice. The
  feedback masks for 00, 01, 10, 11 are 00, 2F, 5E, 71 hex. These follow
  from two shifts with polynomial 2F, whose bit 7 is clear. OUT and IN
  rebuild the shifted remainder in groups, complementing just the groups
  selected by the mask. The longest path from a successful poll back to
  the poll takes 41 clocks. Including the transmitted check must give
  zero, since feeding back the current remainder cancels all eight bits.
  Y counts down from 68 pairs. Only a multiple of four remaining in
  0..60 can yield a length, so only 2..17 whole body bytes pass.
* Flag 4 starts the checker and flag 3 marks an end strobe. The checker
  gives a missing strobe 256 three-clock polls. Even the opening plus a
  stuffed first pair takes at most 426 + 270 + 28 clocks to the strobe.
  Flag 7 wakes a waiting receiver on failure. Flag 5 aborts the checker.
  Flag 6 stays set for an invalid capture. The receiver searches for
  quiet low before restarting after a run error. This search can start
  partway through an existing idle, so it can miss the first restart
  after corruption. The whole capture stays invalid either way.
  TASK.md specifies no error JSON. I chose an empty result with the
  sticky flag distinguishing an error from all-idle on the chip.

## Host and limits

Engine 0 autopushes every 16 bits, MSB first, including the check byte.
The final explicit push always adds a word, empty for an odd payload
length or holding the check for an even one. Engine 1 supplies the
payload length only after verification. An empty length FIFO reads zero,
which cannot be a payload length.

The shortest spacing of full words is 8 × 43 = 344 clocks. The flush
is separated by at least the two closing longs, less the seven-clock
difference in push offsets. The host checks FIFO level every 950 clocks
and pops that many words. At most three new words can arrive per slot.
A length read fits when there are at most two data reads. Four accesses
at 223 clocks fit in the slot. There is room for the first pop after a
status snapshot even if a word arrived just after the previous snapshot.
The schedule uses bench.cycles to account for SPI time.

The spec gives no upper bound for initial and interframe idle. Polling
costs roughly one read per 950 empty clocks until the last message is
collected. I cannot guarantee the read budget for arbitrarily long
silences with finite FIFOs and no host interrupt in the bench API.
After all messages arrive, the host skips the remaining idle and checks
the flags. I used the runner's info["clocks"] including its 2000-clock
lead and allowed another 1000 clocks for detecting truncation.

## Manual and ablation decisions

* I would have used the CRC unit (ISA 2.3) to feed single bits with
  polynomial 0x2F00, and timed WAITs (2.2) for cut-off frames. The
  software pair update and polling watchdog above replace both. Packet
  RAM and DMA (3a) would have allowed capture before host readout.
  I used live FIFO service instead. The fixed-rate line decoder and
  half-clock writes would not have helped this input-only run code.
* ISA 2.5 gives a useful n − 1 example. The tricky part was moving the
  saved timestamp one tick later to measure adjoining runs and accounting
  for that extra tick. ISA 3, “WAIT sources”, explains why an any-edge
  wait must already be armed. This motivated the separate glitch guard.
* The table in Programming, “Test bench”, describes simultaneous start.
  The implementation of start_writes in sw/pemu/host.py enables engine 2
  in a later write. No common counter phase is assumed. The idle lead
  lets all three engines reach their first wait.
* Programming, “Assembler”, has no page alignment directive. I padded
  with NOPs and checked the assembled label addresses. A skipped jump
  still takes its delay, so the timing adjustments sit on selected paths.

## Reproduction

From the repository root, using the supplied runner and ablation checker
for every positive case, and the same playback glue for negative cases
and all-idle (the command-line runner requires a bit that goes high) —

```sh
sh stranger/f04a/run.sh
SLOW=220 sh stranger/f04a/run.sh
PYTHONPATH=sw:stranger/kit python3 -B stranger/f04a/errors.py
```

sender.py computes check bytes by the bit loop in TASK.md and asserts
both examples. Each host speed covers 12 captures with 162 messages.
Cases include payload lengths 1..16, both tail paths, consecutive zero
and FF bytes, both extremes of every window, independent random widths,
±3% rate with up to ±2 clocks per edge, random rates and gaps, 600-clock
idle and a one-clock final idle. The sweep sends all 256 byte values,
cycles through every integer width in each window and includes a
66000-clock gap. All messages matched in both runs. Host and ablation
rules passed, with zero receive writes. The sweep used 548 and 539 reads
respectively against 1344 allowed. These are model tests, including
the slow SPI approximation. I did not run RTL.

errors.py also verified all-idle and 50 rejected captures with a hardware
error flag. These cover widths just outside the windows, bad opening,
stuff, tail and CRC, a 599-clock gap, high endpoints, truncation,
length/alignment errors and single-sample glitches.
