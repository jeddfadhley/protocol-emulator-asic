# f05a: GAPQUAD-251 sender: notes

## Claimed grade: **pass**

The firmware makes all of the signalling: the start pulse, the dibit high
runs (d+1)·T, the 1T closing pulses, the idle gap of 20T or more, and the
check byte C = S mod 251, which it computes on the chip while it sends the
data. The host only writes the message's bytes into the packet RAM, unchanged
and one byte per word, and starts DMA channel 0 with the byte count. That
takes n + 2 host writes per message (the limit is n + 4), and `finish()` makes
none.

## Programs

| file | instructions | engine |
|---|---|---|
| `gapquad.pasm` | 59 words, in one page | engine 0, CLKDIV 0 (1 tick = 1 sample) |

How it works:
- **Pin and timing.** DATA is driven by `set pins` (SET_BASE 0, SET_COUNT 1).
  T = 40 ticks, and every path between two edges is counted to the exact tick.
- **Dibit dispatch.** `out pc, 2` jumps to a 4-entry table at words 0–3. Each
  entry goes into an unrolled chain of four 40-tick blocks, entered so that
  (d+1) of them run.
- **Check sum.** Each block adds K = k+1 to the running sum modulo 251, so a
  dibit's (d+1) high periods give the (k+1)·(d+1) term. X holds
  U = (250 − S) mod 251. Y holds −K, decremented once per symbol with
  `jmp y--`. CRC holds the constant 251, preloaded by the host; the CRC unit is
  never stepped. Each add is `mov x, x+y` / `skip !xneg` / `mov x, x+crc`. At
  the end, C = ~U + 251.
- **End of data.** At each byte boundary the firmware checks `txdata`: the DMA
  keeps the FIFO ahead of the engine. When no data byte is left, it pushes one
  RX word as a "token", sets flag 1 and sends C through the same symbol code.
  Flag 1 makes the end of the check byte go to the idle gap instead.
- **Flow control.** `send()` waits for the token (reads only) before it
  rewrites the RAM. So the RAM is never overwritten while the DMA still needs
  it, and the next message's bytes cannot reach the FIFO before the current
  message's `txdata` test.
- **Idle gap.** At least 835 samples of idle before every start pulse,
  including the first after `setup()` returns: the program starts in the idle
  wait. The measured first run was 842 samples.

## How I checked the waveform

- **Runs.** I ran `stranger/kit/run_tx.py f05a <msgs> --trace` on 6 message
  sets, 59 messages in all (in `t_*.json`). They were:
  - the spec's examples `[180]`, `[1,255]`, `[255,255,255]`;
  - edge cases: `[0]`, `[255]`, 16×0x00, 16×0xFF, 16×0x55, 16×0xAA, 0..15,
    and bytes near 251;
  - four random sets of 8–16 messages with 1–16 bytes each.
- **Decoder.** `check.py` is a strict decoder I wrote from TASK.md's receiver
  procedure. It uses the class windows, the error rules and the checksum, and
  I checked its checksum against the spec's three worked values (21, 118, 61).
  It decodes the trace from the clock where `setup()` returned to the end of
  the 100,000-clock tail.
- **Results.** All 6 sets decoded to exactly the messages sent, with no
  errors. Every run was exactly nominal:
  - 1T, 2T, 3T, 4T and the closing pulses were 40, 80, 120, 160 and 40
    samples, with min = max;
  - gaps between frames were 835 samples or more;
  - the last run is high, about 100k samples.
- **Edge list.** For `[180]` the edges after the first fall match the spec's
  example exactly: 0, 160, 280, 320, 480, …, 1120, 1160.
- **Host-word rule.** The runner reported OK for every send.
- **Not checked.** I did not run it on the RTL. The firmware's timing does not
  depend on the host's speed: it waits only on the blocking pull at the start
  of a frame, and after that the DMA has already loaded the data.

## Manual: what was hard, missing or unclear

- **Restart entry.** There is no way to set the start PC: restart always goes
  to word 0. But `out pc` can only reach words 0–3 for a 2-bit value (isa.md
  §3, "OUT destinations"; "Program memory and pages"). I made the table
  entries `jmp x!=y`: the host sets X = Y = 0, so at restart they all fall
  through to the init code at word 4. While sending, X ≤ 250 and Y ≥ 0xFFBB,
  so they always jump. The manual does not show this pattern, and there is no
  `.org` directive (programming.md "Syntax"), so I could not place the table
  in another page without padding.
- **Timing tool missing.** programming.md "Assembler" documents
  `python3 -m pemu.asm --timing`, but it fails with
  `ModuleNotFoundError: pemu.timing`, which is not shipped here. I counted the
  ticks by hand and confirmed them in the trace.
- **`skip !flag 1` syntax.** This was inferred from programming.md
  ("Conditions for skip and wake … flag <n> … with ! in front"). It
  assembled and behaved as expected.
- **Decisions I was unsure of:**
  - Passing the message length as the DMA count, and flow control by an RX
    token. I count both as giving "the message's values" and not as host help.
  - Making the idle gap 835 samples or more (the spec asks for 800 nominal).
  - Making all timing exactly nominal rather than using the tolerance.
