# WEAVE-8 receive

**Claimed grade — pass** for the judging task of returning the sender's valid messages. I used the full 1–16 byte range and included corrected codewords. I haven't run the hidden test or RTL. The firmware does not detect every possible malformed capture. Details below.

| Engine | Source | Assembled words, including padding |
|---|---|---:|
| 0 | decode.pasm | 512 |
| 1 | data.pasm | 486 |
| 2 | parity.pasm | 481 |

All three run at CLKDIV 0 with no output instructions. `build.py` is the offline source generator for the checked-in assembly. It emits labels, page padding, repeated sequences and the fixed decoding branches. It never runs in the hand-in. The host assembles and loads those files, enables the arithmetic unit with engine 2 as its first owner and starts all three engines. No live instruction writes.

## How it works

Number the eight data planes in wire order, starting at 1. A plane is all 2N bits of the same significance. Each rise and fall is a fresh point of synchronization. The header supplies N and hence the number of rise/fall pairs per plane. There is no frequency estimate.

* Engine 0 receives the header, corrects N−1, checks the last header bit and counts pairs. Flag 4 marks the last pair of a plane. Flags are reused as the frame progresses.
* Engine 1 saves plane 1 and puts one bit ahead of each plane 2 edge on flag 0. Engine 2 combines it with DAT. The resulting 2-bit prefixes are grouped eight to a word. The first word goes through the MAC to engine 0's OSR. Engine 2 builds the next two in ACC by adding two unsigned products by 32768 and one by 1. The fourth remains in the multiplier's A operand. Multiplying it by 1 recovers it once ACC is free. The allowed LOG result tracks which refill comes next.
* Engines 1 and 2 collect planes 3–4 and 5–6 respectively. Each uses X, Y, OSR and ISR for up to 64 bits. On each plane 7 edge they supply n1, n0, p3, p2 on flags 0–3. Engine 0 combines those bits with p1 from DAT and dispatches on the n3,n2 pair with OUT PC. There are four code pages with 32 entries each. A few branches reuse the low four address bits directly or after a decrement.
* The first seven bits uniquely determine the corrected nibble. Removing p0 leaves minimum distance at least three. Each of the 16 radius-one balls has 8 vectors, so they partition all 128 inputs. If the seven bits are exact, either p0 is acceptable. Otherwise p0 must match the corrected word. This is equivalent to the syndrome rule, including rejection. The same table handles the header.
* The two helpers shift the must-be-zero and must-be-one decisions from flags 5 and 6 into the space just freed in X. They check these masks against plane 8. Engine 0 waits for both completions. A code error leaves a fault indication or stops further output. Output bytes are provisional until the final check. The host discards the capture on failure.

The sampling paths rely on the common input synchronizer (ISA §1). For example, plane 2 takes DAT eight ticks after the edge wait, and the timed part of plane 8 takes DAT nine ticks after it. Both lie inside the ten guaranteed stable ticks. The long plane 7 path through a lookup, a full word and a multiply refill gets back to the edge wait by +37 without a FIFO stall. The last lookup can block on output after the helpers have their decisions.

## Host contract and assumptions

Engine 0 pushes N−1, then big-endian byte pairs, then one word containing the remaining byte in the low half or zero for even N. The host only schedules reads, unpacks those words and checks for completion. There is no host bit transposition, code lookup or correction. It uses no writes during receive.

Status polling is spaced out during gaps and the first six planes. Once the first payload word arrives the host schedules successive reads using the upper bound of four edge periods plus four clocks, allowing for the read time itself. This avoids spending SPI transfers on status in the middle of the burst. The read allowance initially assumes one byte per frame and grows as each length arrives. I took `info["clocks"]` to include the 2,000 lead clocks, following `rxcommon.run`.

The spec gives a minimum gap and no maximum. A continuously polled FIFO with a finite read budget cannot assume indefinite polling. I used 520 clocks between header polls and return an error if the budget runs out. Very long idle periods could cause this. I treated the first and last idle levels and complete signal duration as sender guarantees for judging.

## Error coverage

The Host section gives no separate error return. I chose an empty list for a detected bad capture with messages expected. The receiver checks the header and data codewords, counts the edges implied by N and checks the gap using a flag held through the previous frame's last edge +149. There are also clock checks using TIME differences, timed pin tests and delayed flags. Engine 2 checks the header and first plane and resumes on the first fall of plane 3. Engine 1 checks within plane 2 and uses markers to observe CLK at +37 and +62 from the edges in planes 5 and 6. Both helpers check spacing within plane 8.

This is not a complete signal validator. Some plane boundaries and plane 7 lack independent interval validation. Computed jumps on time differences can alias for out-of-range delays. A short glitch, a DAT setup/hold violation, or incorrect capture endpoints including insufficient final idle can escape detection. The signal has no explicit end strobe, and the runner holds the last level beyond the capture. A missing edge can leave a wait stalled. The host bounds its polling and checks for uncleared flags.

## Manual and ablation

* I would have kept the partial words and a correction table in packet RAM (programming guide, “Tips”, ISA §§3a and 8) and used DMA to buffer the output burst. Instead the three register files, MAC arithmetic state, flags and instruction memory hold the working set, and the host drains one four-word FIFO.
* Wait timeouts and the trap (ISA §2.2) would have been useful to detect gaps and cutoffs. I used header counts, ordinary waits, TIME and timed flag handoffs. I would also have used CRC as a scratch word (ISA §2.3). The OSR count and unrolled paths avoid needing it. Neither a line decoder nor half-clock writes are needed.
* The most difficult manual detail was composing ISA §3 “Program memory and pages” with §2.5. PAGE affects just the next instruction, and SKIP before a far jump would only cancel PAGE. I used page-local branches and explicit padding. I found no alignment directive in “Assembler”, so the generator checks page positions.
* “Test bench” gives read costs but little guidance on scheduling a burst faster than the SPI port. I used the documented `bench.cycles` and tested the padded model. The relative times of the RTL status sample and FIFO pop within an SPI transaction remain unverified here.
* The programmer runner infers active wires from levels that ever go high. A completely zero DAT capture would leave DAT out of its mask. I used captures exercising both wires, including zero bytes in mixed traffic.

## Reproduction

From the repository root, for example

```sh
python3 stranger/f13b/sender.py all fast single 88
python3 stranger/kit/ablation_check.py stranger/kit/run_receive.py f13b stranger/f13b/signal.txt stranger/f13b/msgs.json --slow 220
```

Omit `--slow 220` for normal model timing. The sender takes lengths, timing mode, error pattern and seed. It directly implements the four parity equations and transposes the codewords in wire order. The example mode asserts the bit string from TASK.md.

| Sender arguments | Normal model | Slow 220 |
|---|---:|---:|
| `1 example none 0` | 1/1 | 1/1 |
| `all fast single 88` | 16/16 | 16/16 |
| `all slow random 17` | 16/16 | 16/16 |
| `all random none 11` | 16/16 | 16/16 |
| `all wide single 36` | 16/16 | 16/16 |
| `all min random 17` | 16/16 | 16/16 |
| `all max single 53` | 16/16 | 16/16 |
| `16,16,16,16,16,16,16,16,16 hold sweep 0` | 9/9 | 9/9 |

Fast and slow use 0.97 and 1.03 with independent integer jitter of up to two samples. Wide randomizes each interval over 38–62. Min and max use 38 and 62, with changes 11 clocks before CLK. Hold uses 38 with changes 11 after CLK. Min and hold use 150-clock gaps. The sweep sends all nibble values in both byte positions with each possible single flip and once clean. Single flips one bit of every codeword including the header. All listed tests passed the host and ablation checks. For example, max used 453 of 864 reads normally and 411 at slow 220.

I separately compared the offline table generator's decision for every 8-bit value against an implementation of the specified syndrome cases. All 256 agreed, including 112 rejections. I also ran `all min single 6` with `--slow 201` for 204 model clocks per read. All 16 matched, using 196 reads.

I also tried two bit errors in the header or data, a 149-clock gap, and constant 37- and 63-clock spacings. Each returned an empty list. For these negative tests the runner still compares to the original good messages, so I checked the return directly.
