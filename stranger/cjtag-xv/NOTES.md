# cJTAG OScan1 receiver

**Claimed grade — pass.** Engine 0 runs `cjtag.pasm`, **64 instructions**
as counted by `len(pemu.assemble_file(...))`. It only reads the link.

## Framing and decisions

I used six TMSC edges in a single TCKC high as the selection marker.
A seventh edge rules out selection, so the engine can skip the rest of
any reset escape. It checks the next 12 bits against 0x48C (0x48C0 in
the right-shifting ISR). I used CRC as a spare constant register with
CRC stepping off.

I assumed the legal startup and TAP paths in TASK.md. The receiver
doesn't report malformed resets, validate the forced TMS values during
Capture or Update, or handle Pause. It waits for the first Idle zero
before accepting Select-DR. The TMS bit in Select-DR distinguishes IR
from DR. A nonzero previous length allows a direct Update-to-Select
transition. In Shift the engine inverts nTDI, shifts it in and counts it
before testing TMS, including the bit that exits Shift. It skips TDO.

Each scan produces low words of TDI first, with the last 1–16 bits
left-aligned, then a trailer containing IR in bit 15 and length in bits
7–0. This puts the length where the engine first knows it. The host
collects the DMA words, walks backwards by these lengths, shifts off
padding, joins words and restores wire order.

## Timing and buffering

At CLKDIV 0 both pins have the same two-clock synchronizer delay.
The engine re-arms the escape wait within four clocks of a counted TMSC
edge. It snapshots data one clock after each relevant synchronized TCKC
rise. Even the activation comparison reaches the next rising-edge wait
within 12 clocks of the rise, before the earliest fall at 20 clocks.
A stopped low clock just extends that wait.

RX DMA runs continuously in the 1,024-word ring. At maximum speed a
packet takes 120 clocks. A scan takes at least 120(n + 4) clocks for
1 + ceil(n/16) words. The highest sustained rate is two words per
600 clocks for DR-1. A 65,536-clock polling interval therefore holds
under 240 words even allowing two partial scans of up to nine words each.
At 223 clocks per read, one pointer read and 240 data reads take 53,743
clocks, within the interval. The last trailer precedes the required
Update and final Idle packets, so the final poll can use the signal end.

## Reference model checks

I generated signals with `sender.py` (seed 7) and compared exact lists
with `stranger/kit/run_receive.py`. All runs reported rules OK and zero
receive writes. I used the model's slow host option to approximate SPI.
I did not run RTL.

| Case | Timing | Host delay in clocks | Correct per run | Reads per run |
| --- | --- | --- | --- | --- |
| single, task example | fast | 0, 220 | 1/1 | 3 |
| mixed IR and DR | fast, random | 0, 220 | 16/16 | 65 |
| mixed IR and DR | slow | 0, 220 | 16/16 | 66 |
| mixed IR and DR | fast-late | 220 | 16/16 | 65 |
| widths, every legal IR and DR length | random | 220 | 159/159 | 806 |
| stream, back-to-back DR-1 with ring wrap | fast | 220 | 600/600 | 1206 |

Fast and slow use 400 and 600 ns respectively for half cycles and escape
intervals, with data changes 20 and 200 ns after falls. Fast-late pairs
400 ns halves with 200 ns changes for minimum setup. Random varies the
intervals independently in 20 ns steps. Runs covered 8, 9 and 10 reset
edges, 20–40 us initial idle, 0–4 inter-scan Idle packets and 0–20 us
extra low time. TDO and unused nTDI were randomized.

To reproduce one run from the repository root, use

```sh
python3 -B stranger/cjtag/sender.py widths random
python3 -B stranger/kit/run_receive.py cjtag stranger/cjtag/widths-random.txt stranger/cjtag/widths-random.json --slow 220
```

## Manual feedback

- In Programming Chronium, “Tips” on re-locking, I had to look up ISA
  §3 “WAIT sources” to see that a rising wait must itself observe low.
  That detail determined how much work could go between waits.
- “Host side” shows register writes. For the asynchronous bench calls,
  especially `dma_wide`, I used `sw/pemu/hostapi.py`. A ring reader
  example beside ISA §3a would help show that the host RAM pointer and
  the DMA producer pointer advance separately and wrap independently.
