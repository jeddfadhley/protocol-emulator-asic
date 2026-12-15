# TRITOGGLE transmitter

**Claimed grade — pass** for all messages of 1 to 16 bytes.

**Program size** is 81 assembled 16-bit instructions in `tritoggle.pasm` on engine 0, including both jump tables. No other engine runs.

## Host and firmware

The host supplies the byte count and the bytes, two per FIFO word, high byte first. This uses `1 + ceil(n/2)` writes for n bytes, at most 9. An unused low byte in the last word is ignored. The firmware replaces that word with the CRC as soon as the payload ends. The host provides no trits, CRC, protocol padding, framing or timing.

Setup clears P and Q before enabling both drivers, then starts the engine in loopback. Each event is a single two-pin write. Adding 1 when P is low or subtracting 1 when it is high toggles P alone. Adding 2 modulo 4 toggles Q alone. Complementing the pin levels toggles both.

The engine converts the byte count to a bit count in Y. Each one-bit OUT feeds the left-justified CRC unit with polynomial 0x3100 and initial value zero. At the payload boundary the engine copies CRC to OSR and sets flag 0. Further CRC steps cannot change that copy. The eight high bits are C, and the low zeros supply as many bits as needed to finish a triple. The next group boundary with flag 0 set and Y zero starts the end mark.

Seeding ISR with 0x1001 puts a sentinel in bit 12. Three left shifts move it to the sign bit, leaving 8 + v in the low six bits. The two jumps use addresses 8 + v and 16 + v for the quotient and remainder. The end mark complements both pins twice, then a write of zero homes exactly the high wires, possibly making no event.

## Clock checks

One tick is one 50 MHz clock. Each table entry and its toggle preparation take five ticks up to the pin write. Each bit takes eleven ticks including the CRC and padding paths. With FIFO data available, the intervals are as follows.

| Interval | Clocks |
| --- | ---: |
| First trit to second | 32 + 32 + 6 + 5 = 75 |
| Second trit to next first | 28 + 1 + 2 + 4 + 3 × 11 + 2 + 5 = 75 |
| Last data trit to first end-mark B | 28 + 1 + 2 + 32 + 12 = 75 |
| B to B, then B to home write | 32 + 32 + 11 = 75 each |
| Home write to next frame | 1 + 1 + 23 × 64 + 1 + 8 + 46 = 1529 |

If home makes no edge, the last event is 75 clocks earlier, giving a gap of 1604. Both gaps meet the sender's 1000–2000 requirement. The host queues messages continuously with FIFO space polling. Full payload words are consumed at least five pairs (750 clocks) apart. The first payload word can stall before the first event. Subsequent frames have the preceding CRC, end mark and silence to queue more data. The four-word FIFO and current frame drain well within the runner's 100,000-clock tail, so no finish hook is needed.

## Waveform verification

From the repository root, run `PYTHONPATH=sw python3 -B stranger/f07a/check.py --slow`. The script runs `stranger/kit/run_tx.py` with its default capture tail and host limits. It reconstructs sample zero at the reported setup clock, masks P and Q, and treats each changed sample's XOR mask as one simultaneous event. Requiring exactly 75 clocks within a frame also rejects any skew between the edges of B. It checks both idle endpoints, sender gaps, aligned end marks, homing, byte counts, zero padding, a separate byte-wise CRC calculation, and the decoded messages in order. It also checks the exact event sequence for [43] and both worked CRCs.

| Runner input | Frames | Clocks including setup and tail |
| --- | ---: | ---: |
| Examples, zeros, ones and alternating bits | 8 | 134080 |
| Seeded random data, every length | 16 | 182462 |
| Seeded random 16-byte messages | 16 | 231214 |
| Every single-byte value | 256 | 752616 |

All four runs passed the waveform and host checks. Observed gaps were 1529 and 1604, and all four homing cases occurred. The optional slow check repeated the first 40 messages on ModelBench with host reads and writes lengthened to 220 and then 300 clocks per access. Both passed with the same intervals. This approximates SPI host latency. I did not run RTL or the hidden decoders.

## Manual feedback and decisions

- **ISA §2.3, CRC unit.** I interpreted the one-bit OUT rule as excluding a wide OUT. The model confirms that only width 1 steps the unit. I clear CRC after taking the length so the payload starts from zero regardless. A short example showing CRC insertion partway through a symbol would have helped with the decision to snapshot C in OSR and keep shifting its low zeros.
- **ISA §3, Program memory and pages, and Programming Chronium, Assembler.** The difficult part was keeping computed targets on page 0 while building triples across the page boundary. I used sequential fall-through from word 63 to 64 and an explicit `page 0` before `mov pc, x`. I checked the assembler's label addresses because the low six bits select fixed table positions and an edit can move them.
- **Programming Chronium, Host side.** The direct register example doesn't explain FIFO polling latency on the two benches. I used `bench.send` after reading `sw/pemu/hostapi.py`, packed two bytes per word for SPI margin, and tested delayed transactions. The exact RTL access cost was unknown beyond the task's estimate.
