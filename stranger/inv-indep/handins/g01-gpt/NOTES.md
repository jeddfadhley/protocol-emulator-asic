# Pocket Argument transmitter

**Claimed grade — pass.** Engine 0 runs `tx.pasm`, 26 assembled instructions
(words 0 through 25). The host packs the unmodified opcode into bits 15–8
and argument into bits 3–0 of one FIFO word. One write per message uses
one of the six allowed words. Setup enables both outputs at their reset
level of zero.

## How it works

The OSR supplies exactly eight opcode bits. The firmware first copies the
low nibble twice into the top byte of the ISR. Eight is the most argument
bits any message can need. Reversing the ISR into X exposes its top bit
on the single DATA pin. Each argument cell shifts the ISR left with
`in x, 1` and counts Y down from four, stopping at zero. An opcode one
always branches to the argument cell, even on the last opcode bit.
Argument cells go straight to the common continuation, so they can't
cause recursive insertions. Once the opcode is exhausted, Y determines
the tail length.

With polynomial 0x8000, CRC bit 15 accumulates the XOR. Only the one-bit
opcode OUTs and argument INs feed it before the parity cell. The firmware
copies it into the OSR to send parity, then resets the CRC for each new
message.

CLKDIV 9 makes 20 engine ticks per cell. DATA changes at tick 0 and
side-set raises CLK at 5 and lowers it at 15. The next opcode, argument
or parity preparation starts at tick 16, 18 or 17 respectively, always
reaching the DATA write at 20. The parity cell ends with DATA cleared.
The firmware waits another 2000 clocks in the idle loop alone.

I omitted `finish()` because the four FIFO slots plus the current message
can take at most five full message periods to drain. Even with 17 cells,
one period from successful pull to next pull is only 5520 clocks
(100 preparation + 3400 signalling + 2020 idle). The 100,000-clock
capture tail covers this with room to spare. A slow host can extend
idle at the blocking pull. Nothing in a burst waits for another word.

## Waveform checks

Run `python3 -B stranger/g01/check.py --all` from the repository root
to reproduce the runner tests. Without `--all` it checks just the
16-message sample. The four additional batches of 1024 cover all 4096
distinct messages.

I used `stranger/kit/run_tx.py` with its default capture tail and masked
each trace value to bits 0 and 1, starting at the reported setup return.
The checker verifies initial idle, splits on 1000 clocks low, samples DATA
at CLK rises and parses eight opcode groups, replays, any tail and parity.
It compares decoded messages in order and checks the example bit string.
It then uses the first rise minus 50 clocks as cell zero, reconstructs
every expected change, and requires exact times and levels with no extra
edges. It measures idle from the full end of the parity cell to the next
cell zero or exclusive capture end. This demonstrates a common r of 1
with zero jitter, including the silent portions of zero cells.

The sample took 153,576 clocks. The longest exhaustive batch took
5,021,934 clocks. Every message decoded correctly, every edge matched,
the minimum idle was 2120 clocks and all host checks passed.

I also repeated the sample on ModelBench with each read and write padded
to 204, 220 and 3000 clocks, and checked an empty run at 220. All passed.
These simulate host delays only. I did not run RTL.

## Manual feedback and decisions

- The tricky part of ISA §§2.3–2.4 was using the ISR as a shift register
  while CRC_IN was enabled. The one-bit rule in §2.3 made it safe to
  prepare the replay byte with multi-bit INs. The final one-bit parity
  OUT also feeds CRC, after the parity value has already been copied.
- ISA §2.4 describes a count of 16 as empty, while §2.5 defines OSRE
  relative to the pull threshold. I used the §2.5 definition with
  threshold 8 and autopull off. That lets the program stop shifting
  opcode bits before reaching the argument. A cross-reference from
  §2.4 to the OSRE condition would help here.
- The JMP conditions in ISA §3 say that a failed decrement branch still
  decrements. To avoid wrapping Y on a fifth insertion, I used §2.5
  SKIP to cancel the decrement at zero while preserving its clock tick.
- Programming, “Test bench”, lists 204 clocks per RTL access and the
  task says about 220. I made no assumption about a fixed access time.
  The FIFO contains a complete message before any signalling starts.
