# SDA 2506-5 bus monitor

**Claimed grade — pass** for reads, writes and erases.
`monitor.pasm` assembles to **26 instructions** on engine 0, with CLKDIV 0.
The other engines are unused. The monitor only reads inputs.

## Reception and timing

CLK, DATA and CE# are absolute pins 8, 9 and 10. IN_BASE is DATA and
JMP_PIN is CLK. The waits use absolute GPIO numbers. With the bus idle
the engine waits for CLK high or CE# low using `wake pin` and `wait 0 gpio CE`.
These events are distinguishable because CE# falls with CLK low. While
shifting in, the engine samples DATA two ticks after detecting CLK high
and waits for low before rearming. All three inputs have the same two-clock
synchronizer delay (ISA §1). A high or low phase lasts at least 250 ticks.

Right shifts keep the latest eight controller bits in ISR[15:8]. These
are always C and the address, even though the write data precedes them.
At CE# low, C is the sign bit. For C=1 the engine samples the held selector,
rotates the bytes with `in isr, 8`, and selects write or erase. It waits
for CE# high after reporting, so a 5–10 ms programming interval needs no
timer. For C=0 it takes eight reply bits. While CLK is high it alternates
saving DATA and testing CLK. The last saved bit comes from the falling
edge or one clock before it. Even at maximum output delay (100 clocks)
and minimum high time (250), DATA has settled for at least 149 clocks.
TASK.md gives no minimum hold time after that edge, so I avoided sampling
one instruction after a falling-edge wait.

Each command produces two words. The first has data in bits 15–8, C in
bit 7 and address in bits 6–0. The second is the operation number (0 read,
1 write, 2 erase). PUSH clears the ISR for the next command. The host
maps this number to its string, masks the address, and takes the upper
byte for reads and writes.

## Host limits

RX DMA writes a continuous 1,024-word ring. The host takes a snapshot
of its write position after each million idle host clocks or at the end,
then reads complete pairs. A snapshot between words leaves the first
word for the next pass. The final snapshot uses the runner's
`info["clocks"]` (including the lead in `rxcommon.run`) plus 32 clocks
of margin. Each operation is reported before CE# rises.

Even just the eight controller pulses take at least 3,750 clocks from
first rise to last fall. Allowing 250 clocks per host access, a million
clocks plus two entire 1,024-word drains and their pointer reads takes
under 1.52 million clocks. Even across that interval, fewer than 820
words can arrive. This covers production during the preceding drain and
while the host reads the current batch, with room for a split pair.
The final drain takes under 260,000 clocks. The host makes no writes
during receive. It reads two words per message plus one per snapshot.
At the stated timings even a 10 ms program operation with 16 slow pulses
and the longest inter-command gap takes under 0.55 million clocks. This
leaves ample room within the minimum allowance of 24 reads per command
plus 64.

## Manual feedback and decisions

- ISA §3, “WAIT sources”, limits edge indices to 0–7 relative to IN_BASE.
  CLK is one pin below DATA, so its relative index would be 15. I used
  absolute level waits and explicitly waited for the opposite level.
  The distinction from the 0–15 range for `wait ... pin` mattered here.
- “Programming Chronium”, “Host side” and “Tips”, describe the register
  writes and ring DMA but give little guidance on collecting records with
  the async bench. I used `sw/pemu/hostapi.py` for the calls and ISA §3a
  for the wrap sizes. In particular, `dma_state` only exposes seven address
  bits. I used `dma_wide` and read DMA0_ADDR directly for all ten bits.
- I assumed the clean, complete commands of TASK.md. There is no separate
  length check or recovery from missing pulses. I took the programming
  selector from DATA during CE# low because it is held throughout. For
  test generation I used 5–20 µs from the last controller falling edge
  to CE# low for all commands. The receiver does not time that gap.

## Reproduction

From the repository root, use any mode listed below in place of `fast`.

```sh
dir=stranger/sda2506
python3 "$dir/generate.py" fast
python3 stranger/kit/run_receive.py sda2506 "$dir/fast.txt" "$dir/fast.json"
python3 stranger/kit/run_receive.py sda2506 "$dir/fast.txt" "$dir/fast.json" --slow 220
```

I generated the waveforms from TASK.md, including addresses 0 and 127,
all-zero and all-one bytes, alternating bits, and consecutive commands.
The memory releases each response bit one clock after CLK falls. I checked
the generated pulse counts, pulse widths, inter-command gaps and programming
times separately. The runner checks the exact ordered message list and the
host rules. The two host configurations are the reference model and the
same model with `--slow 220`. I did not run RTL.

| Mode | Timing coverage | Messages | Host reads per run |
| --- | --- | ---: | ---: |
| fast | 5 µs phases and gaps, 0.5 µs reply delay, 5 ms programming | 8 | 18 |
| slow | 20 µs phases, 100 µs gaps, 2 µs reply delay, 10 ms programming | 8 | 19 |
| mixed | Seed 2506, independent clock and DATA timings, variable gaps and programming | 15 | 34 |
| edge | 250/251-clock highs, 100-clock reply delay, walking one bits | 8 | 17 |
| ring | Minimum timing, all addresses, 1,026 words across wrap | 513 | 1,031 |

All five cases passed in both configurations, 552 messages per configuration.
Each run reported the exact list, zero receive-time writes and rules OK.
