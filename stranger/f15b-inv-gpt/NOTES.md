# STAIRWALK transmitter

**Claimed grade — pass** for all lengths 1 through 15 and byte values 0 through 255.

`stairwalk.pasm` assembles to **47 instructions** on engine 0, with wrap from word 46 to word 2. The other engines are unused.

## Host and firmware

The host writes the packet RAM start address 1, then N unmodified bytes, one per word, then the list length N to the TX FIFO. I treated the length as message metadata since it tells the engine how many RAM entries are valid. This costs N + 2 writes against the N + 4 limit. The host waits for one RX token before reusing RAM. It computes no check, framing, symbols or wire timing.

The firmware sets Q:P to 10 before enabling both drivers. It saves N in the CRC register with CRC shifting disabled. The MAC starts each frame with a fresh product 17 × N. Y is both the RAM address and the weight k, so each read supplies the next byte for transmission and for accumulating k × b_k. All operands fit as positive signed words. Only the low byte of the accumulator is sent. Y = 0 marks this final byte.

The OSR discards the high byte and shifts out pairs MSB first. The direction bit selects 00 or 11. The low two ISR bits hold the rest levels. Complementing ISR on CROSS exchanges 01 and 10. Returning from 00 to 10 at CLOSE therefore picks the correct path for either final orientation.

## Timing

CLKDIV = 1 gives two samples per tick. Each long dwell takes 3 × 25 ticks. A short dwell takes 22 ticks at the outbound write plus three instructions to handle the path. Each SKIP preserves the cancelled instruction's time.

Counting from a return at tick 0, the next payload load starts at 13, byte alignment at 21, direction extraction at 22 and the outbound write at 25. The check byte joins at 21, another pair in the same byte at 22, and CLOSE goes straight to its outbound write at 25 after padding. The gap loop alone takes 16 × 25 ticks before the firmware acknowledges completion. FIFO waits are outside the frame.

## Manual feedback and decisions

- The trickiest part was converting the MAC busy time in ISA §8.2–8.3 from core clocks to instruction ticks. In §8.2, “from edge t + B on” could be read as allowing completion on that edge, though instructions see the preceding clock's state. I allowed four clocks between RD and MGET for a two-clock busy time. No DMA runs, and the host only polls STATUS while the engine needs RAM.
- I combined ISA §2.3 and §3 (MOV sources and destinations) to use CRC as spare storage. A note about this use in the programming guide's Tips would help when both scratch registers are busy.
- I used the restart timing in ISA §2.1 and the register map's PC reset rule to put two setup instructions before the wrap target. The eight setup clocks allow the engine to reach its blocking PULL before capture starts.

## Waveform checks

From the repository root, `python3 -B stranger/f15b/check.py` generates the inputs and runs `stranger/kit/run_tx.py` with its default tail and clock limit. The offline decoder uses the reported setup and end clocks and trace bits 0 and 1. It checks initial and final levels, single-wire changes, gap and tail lengths, frame sizes, edge polarities and paths, OPEN and CLOSE, and exact nominal dwells and rests. It reconstructs each byte from the changed wires and directions, recomputes K, and compares the decoded messages in order.

- All six model runs passed the decoder and host rule. They covered no messages, both task examples, every length, 16 maximum-length messages, all 256 one-byte messages and 256 full-length messages covering all 256 values at each position. The 16-message maximum-length run used 221,637 clocks including setup and tail.
- I also compared all 42,220 judged edges across the 545 messages against expected times and pin levels relative to each OPEN, computing the weighted sum by summing suffix sums. Every edge matched. Both CLOSE paths occurred. Gaps measured 832–848 samples.
- A separate model check padded each host access to 220 clocks for 16 messages. Both output enables stayed asserted throughout capture and all messages decoded correctly in 225,628 total clocks. This simulated host latency only. I did not run the RTL or the hidden decoders.
