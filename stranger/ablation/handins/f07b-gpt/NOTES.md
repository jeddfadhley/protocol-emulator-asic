# SEESAW receiver

**Claimed grade — pass** for the specified sender, all tags and payload lengths. The host drains engine 0, unpacks its record format and returns the records marked good by firmware. It does no edge, timing, digit, length or CRC checks.

| Engine | Source | Instructions including page padding | Job |
| --- | --- | ---: | --- |
| 0 | frame.pasm | 426 | Count bursts, assemble fields, check framing, emit records |
| 1 | check.pasm | 124 | CRC-8 over two bits at a time |
| 2 | edges.pasm | 124 | Detect transitions on A and B, measure spacing |

All run with CLKDIV 0. No pin writes. The 674 words are loaded into three separate instruction memories. The checked-in assembly is ready to load. `build.py` expands the repeated states and inserts page padding if editing the sources.

## Timing, checks and ablations

* Engine 2 remembers the two levels in its PC. A WAKE for A guards a level WAIT for B. It tests B and A at offsets 13 and 14 while both are stable. An inconsistent B marks an error. It records ~TIME at +17, sets flag 0 (A) or 1 (B) at +18, and is waiting again by +22. Adding TIME at +1 on the next edge gives d − 17 modulo 65536. The comparison constants are 13, 134 and 483. Thus 30 and 150 are inside the frame and 500 is a legal gap.
* Flag 2 records a 151–499 gap. I assign a too-short inter-frame gap to the following frame. Flag 3 marks an invalid interval or pin combination during a frame. In long idle it instead inhibits the next time comparison, so initial silence and TIME wraps cannot create spurious errors. Frame reception clears it on the first A event.
* Engine 0 expects A first. The PC counts the first four edges on each wire. A change of wire appends the previous count minus one to ISR, MSB first. X counts down from 31 once per A/B digit pair. Underflow rejects excess length. At the end, X must be even and below 30, equivalent to D = 6, 10, …, 62. The tag has four implicit leading zeros. The OSR shift count tracks byte boundaries.
* Five A edges start the end sequence. Only five or six on each wire, both ending low, followed by silence, can commit a record. In place of a WAIT timeout/trap I used 32 passes through a five-tick flag loop. The loop gives more than 150 clocks for the next event. The separate timing check catches a gap that falls just inside this loop. This works even if the last edge is the last sample, since playback holds the final levels.
* I would have used the CRC unit with polynomial 0x1D00 and initial value 0xFF00. Instead engine 1 starts at 0x4B00 (0xFF advanced through the four implicit zeros). Flags 4 and 5 carry a digit, flag 6 signals its arrival. OUT PC and branches select the XOR of that digit and the two high remainder bits. The four feedback masks are 00, 1D, 3A, 27. The code copies or complements runs of bits from the remaining six, then appends the two low bits of the mask. Even the longest path can service one digit per 30 clocks. Including C makes the final remainder zero exactly for a correct check byte. Flag 7 requests a verdict and reset. Engine 1 returns the zero test on flag 4 before clearing 7.
* I would have used packet RAM with RX DMA to buffer frames. Instead the four-word FIFO streams provisional byte pairs. The first pair starts with T. A zero pair is FFFF so zero always means empty. A high byte FF is announced early by FFFE, with 01 in its place in the pair. This avoids two simultaneous pushes. FFFD accepts with C in the last pair, FFFC accepts with C omitted (any pending FF announcement is for C), and FFFB cancels the record. Firmware chooses the marker. The host discards any cancelled record and removes C when present. There is no error list in the requested return type, so I use one common rejection indication.
* The shortest repeated pair is eight single-toggle digits, or 240 clocks. The extra FF announcement costs a byte with 16 toggles. Empty FIFO reads are spaced 720 clocks apart on the fast model and 660 including the access on a slow port. Nonempty reads are followed immediately by the next read. I assume sender gaps as specified for the host read budget. With n data bytes, even at 150 clocks per toggle the frame occupies at most (16n + 35) × 150 clocks from first to last edge. It produces at most n + 2 nonempty reads including the marker. Arbitrarily long idle stretches before or between frames could exhaust a finite polling budget. Trailing idle needs no polling once all k records have arrived.

## Manual and limits

The timing details in ISA 2.5 (skip, wake and add) mattered most. A cancelled delayed jump still consumes all delay clocks. I initially miscounted that and moved the delay out of the skipped instruction. ISA 3 (event flags) gave the visibility rule for sharing digits. The hard part was keeping the data flags stable while the CRC engine branched. The programming guide's Tips suggest packet RAM for lookup tables. With that unavailable and no general XOR instruction, I used the instruction pages to implement feedback directly. Programming Chronium, Test bench, doesn't give a read schedule for a bandwidth-limited receiver. I relied on the empty-read snapshot and commit semantics in the ISA SPI section and used bench.cycles to include the transfer time in the polling period.

I assumed the stated idle start and a sender within the task's limits. A pair of illegal glitches wholly inside the edge handler can be invisible. Non-idle endpoints have no separate diagnostic. The tests below check representative rejection and recovery. I have not established exhaustive detection of arbitrary corrupt captures.

## Reproduction on the reference model

From the repository root, for example

```sh
python3 stranger/f07b/sender.py range
python3 stranger/kit/ablation_check.py stranger/kit/run_receive.py f07b stranger/f07b/signal.txt stranger/f07b/messages.json --slow 220
python3 stranger/f07b/errors.py
python3 stranger/kit/ablation_check.py stranger/kit/run_receive.py f07b stranger/f07b/bad.txt stranger/f07b/good.json
```

The sender checks both published CRC vectors and the example burst counts. Its default seed is 191. It emits exactly one sample at the final level. I ran the following cases with both the normal model and 220 clocks of padding per access.

| Test | Messages returned correctly per run | Coverage |
| --- | ---: | --- |
| example | 1 | Worked tag 9, empty data, first edge at sample 1 |
| random, early, late | 16 each | Lengths 0–14, random scale or 0.97 and 1.03, independent ±2 sample jitter, randomized gaps |
| range | 16 | Individual spacings drawn from 30, 150 and random integers in between, gaps 500–2500 |
| zeros | 16 | All tags, 14 zero bytes, spacing 30 and gap 500 |
| max | 8 | Tag 15, 14 FF bytes, spacing 150 and gap 2500 |
| special | 9 | Check bytes 00 and FF with both final pair arrangements |
| errors.py | 16 | Interleaved with 15 bad frames including wrong CRC, wire order, 29 and simultaneous edges, 151 and 499 gaps, length and end errors |

I also ran fast and escape with slow host access, 16 messages each at 30-clock spacing and 500-clock gaps. These exercise alternating dense and sparse toggle patterns and reserved word values. All 20 runs returned the exact list, with host rules and ablation OK. The max runs used 581 and 580 reads respectively out of 672. No receive-time writes. I did not run RTL.
