# g07 Crosshatch SEND

**Claimed grade — pass** for all four-row tiles. `crosshatch.pasm` is the
only program. The assembler emits **142 instructions** for engine 0,
addresses 0 through 141 including both words of each `ljmp`.

## Host and firmware

The host concatenates the four supplied nibbles into a single FIFO word,
top row in bits 15..12. That preserves all 16 independent bits and uses
one of the six allowed writes. Setup drives CLK and DATA low before capture.
Only firmware changes them during capture.

The engine appends one word per transmitted flag or literal to packet RAM.
It detects nonzero rows with four nibble tests and collects the column map
in event flags 0..3 by scanning every pixel. It also remembers the weight
of the rightmost flagged column. The pixel pass uses two equivalent tests
for the spec's inferences.

* A nonempty row can first get a one at the last flagged column exactly
  when the row equals that column's weight. In such a row the engine
  suppresses the one and still sends all earlier visited zeros.
* A nonempty row is last when the rest of the tile is zero. In that row a
  flagged column with no earlier one must contain a one here. Flags 4..7
  record every earlier one, including inferred ones.

Both tests can apply to the same one. It is omitted once. A visited zero can
never satisfy either inference, so every visited zero is literal. The RAM
list ends with 0xffff, using at most 25 words including that marker. The
engine resets CRC after using it to hold remaining rows. Only the `in x, 1`
for each transmitted list entry feeds polynomial 0x8000. CRC bit 15 is then
the parity bit, sent MSB first.

## Timing

At CLKDIV 4, ten ticks are 50 samples. A list bit starts with a nine-tick
DATA write and one parity update. CLK is high for 20 ticks. Its falling
edge, address increment, RAM read and branch take ten ticks total to the
next DATA write. The first seven ticks through `jmp parity` are common.
Both `ljmp bit [1]` and `mov osr, crc [2]` take three more. Parity has
the same 10/20/10 tick phases. DATA returns low at the cell boundary,
then the idle loop alone holds both pins low for 400 ticks (40 us).
The engine can wait indefinitely at the next pull.

I omitted `finish()` because the FIFO holds at most four tiles in addition
to the one in progress. Even five complete intervals of 8,770 clocks take
only 43,850 clocks of the 100,000-clock capture tail, including their gaps.

## Checks

From the repository root, run

```sh
PYTHONPATH=sw python3 -B stranger/g07/check.py --all
```

The first check calls `stranger/kit/run_tx.py` with `cases.json` and reads
the pin-change trace from setup return through the reported final clock.
It masks to the two wires, splits at long zero runs, samples DATA on CLK
highs and reconstructs each tile from scratch using the spec's visit rules.
It checks the rebuilt maps, exact bit count, parity, message order and
every edge against nominal 50/100/50 sample cells, merging unchanged
levels. It demands 2,000 idle samples beyond the cell boundaries, including
after the final frame. All 16 messages passed in 164,528 clocks with the
host rule OK. The example produced `1010 1110 000 1`.

The `--all` pass checked all 65,536 tiles successfully. It runs the loaded
program with the reference model's Engine.execute and Mac.step, carrying
state between tiles. It skips inactive clocks, counts delays in the edge
times and grants the MAC uncontended RAM access. It checks the resulting
pin changes with the same decoder and timing checks. The longest measured
interval from a successful pull to readiness for the next was 8,770 clocks.
This separate sweep bypasses host traffic and FIFO polling.

I also tested the model with each host read and write stretched to 220
clocks. Sixteen full tiles passed in 233,100 clocks, and an empty stream
stayed idle. Both outputs stayed enabled throughout. This approximates
the host access spacing. I did not run RTL.

## Manual and decisions

* In Programming Chronium, “Assembler”, `ljmp` is described as two
  instructions. I was unsure which word takes a delay suffix. I checked
  `sw/pemu/asm.py` and counted one tick for PAGE and the specified delay
  on JMP only. This matters on the branch back across the page boundary.
* The packet RAM example under “Tips” gives clocks, while the program
  counts ticks. ISA 8.2, “Exact timing”, resolved the distinction. The
  two busy clocks for RD or WR fit between ticks five clocks apart.
  Engine 0 owns the MAC and no host or DMA accesses RAM during sending.
* I treated the example's 40 us before first activity as illustrative.
  TASK.md “Timing tolerance” requires only a nonempty initial idle run.
  The first frame starts as soon as the firmware finishes preparing it.
