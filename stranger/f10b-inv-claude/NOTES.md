# f10b — ORDINAL-4 sender: notes

## Claimed grade: **pass**

The firmware makes all the signalling: SOF and EOF groups, the permutation for
every nibble, high nibble first, the 800 ns / 2000 ns timing, the check byte
`(7 + Σ i·Bi) mod 251` (worked out on chip), and the silence between messages.
The host writes only each message's values: `len(data)`, `tag` and the data
bytes, one byte per word. They go into packet RAM, and DMA channel 0 moves
them into engine 0's TX FIFO. A message needs len(data) + 4 host writes
(RAM_ADDR, 2 + len(data) RAM_DATA words, then DMA0). The limit is
len(data) + 5. `finish()` makes no writes; it only reads until the firmware
is idle.

## Files

- `f10b.pasm`: the firmware, 384 words in pages 0–5, engine 0, CLKDIV 1
  (one tick = 40 ns).
- `handin.py`: the host side (setup / send / finish).
- `main.inc`, `gen_pasm.py`: development helpers. `gen_pasm.py` writes
  `f10b.pasm` from `main.inc` and adds the 32 permutation-table entries.
  Only `f10b.pasm` is loaded.
- `check.py`, `batch.py`, `test_example.json`: my checking tools (below).

## Instruction count (one program, engine 0)

| Part | Words (no padding) |
|---|---|
| page 0: main loop, SOF, EOF, dispatch, gap | 57 |
| page 1: check-byte arithmetic | 32 |
| pages 2–5: 32 table entries × 6 words (4 `set pins` + `ljmp`) | 192 |
| **total** | **281** (384 with `nop` padding, entries at a stride of 8) |

## How it works

- Wires Q0–Q3 are pins 0–3. They are written only by `set pins` (SET_BASE 0,
  SET_COUNT 4). Each group's four levels are constants in the table. High
  nibbles are always odd groups, so their wires start at 0000. Low nibbles
  are always even groups and start at 1111. That gives two 16-entry tables:
  pages 2/3 and pages 4/5, with entry V at word 8·(V mod 8) of page 2 + V/8
  or 4 + V/8. The table is built from TASK.md's dictionary order.
- Dispatch: `out x,1` / `out isr,3` / `in null,3` / `jmp !x` / `page p` /
  `mov pc, isr`. Both branches take 6 ticks.
- Check: the MAC accumulates `7 + Σ i·Bi`. The sum is at most 34,687, so it
  fits in 16 bits (`mget acc0`). The mod 251 comes from folding twice with
  256 ≡ 5 (mod 251), using `out` from the OSR and five `mov x, x+y`. This
  gives a value ≤ 270. One constant-time conditional subtract of 251 follows
  (`skip !xneg`), with the constant 250 built in ISR by `set`/`in`.
- Every path is counted by hand so that the time from the 4th edge of a group
  to the 1st edge of the next is exactly 50 ticks. The counts are in
  comments in `main.inc`/`f10b.pasm`. No data-dependent branch changes the
  timing.
- Between messages the firmware waits 24 × 32 ticks after EOF, then pulls
  the next header. The silence is 1560 samples (31.2 µs) when the next
  message is already queued.

## How I checked the waveform

- `check.py` is my own strict decoder, written from TASK.md and not from the
  firmware tables. It does segmentation at 400 samples, every check E1–E9,
  the timing windows, permutation → V from `itertools.permutations`
  dictionary order, and the check formula. It also lists every spacing it
  sees.
- I compared the first ten edges of `{"tag":5,"data":[200]}` by hand with
  TASK.md's example: SOF 1111→0111→0011→0001→0000, group "0" 0001→…→1111,
  group "5" 1110→0110→0010→0000.
- `batch.py` ran 12 sets through `stranger/kit/run_tx.py`, the judge's
  runner and host-word rule:
  - one extremes set: 15 data bytes of 255 (the largest check sum), empty
    data, tag 255, all zeros, the TASK.md examples;
  - 11 random sets of 8–16 messages.
- Result: every message decoded exactly, with no errors. Every in-group
  spacing was exactly 40 samples, every group gap 100, and every message gap
  1560. The host rule was OK everywhere, and a run takes about 180k clocks
  (the limit is 16M).
- What I did not check: the RTL/SPI rerun, which I can't run here.

## Decisions I was unsure about

- **Length word.** The host sends `len(data)` as the first word so the
  firmware knows where the message ends. I count this as one of the
  message's values (the length of its data list), not as framing. All
  framing (SOF, nibble split, check, EOF) is still done by the firmware.
- **Spare CRC register.** The firmware uses CRC V as a spare 16-bit register
  (the bytes-left counter). CRC_IN/CRC_OUT are off, so it never steps.
- **Silence on the RTL.** On the RTL every host access is about 220 clocks.
  For short messages the host may not keep up with the firmware, so
  silences may be longer than the nominal 30 µs (more than 50 µs). TASK.md
  gives receivers only the 400-sample minimum, so that stays valid. Inside a
  message the firmware never waits for the host, because the whole message
  is in RAM before its DMA starts.

## What I found hard, missing or unclear in the manual

- **isa.md §8.2 "Exact timing"** gives MAC busy/stall timing at CLKDIV 0
  only. At CLKDIV 1 I added delays after `mul`/`macc` to be safe. The
  traces show no stalls.
- **isa.md §3 "Program memory and pages"** doesn't say whether `out pc` /
  `mov pc` honour an armed `page`. It does say "If that instruction jumps
  (JMP, `out pc`, `mov pc`)", so I relied on that, and the model confirms
  it. There is no `.org` directive: to place code on a page boundary you
  pad with instructions, which is why I wrote a generator.
- **programming.md / asm.py**: `jmp` to a label on another page is rejected,
  so `page n` + `jmp label` can't be written; you must use `ljmp`.
- **isa.md §2.2**: whether a trapping `wait … timeout` with TIMEOUT 0 honours
  its delay is unclear ("with no delay"). I avoided that trick.
