# PJDL transmitter (mode 1) on Chronium: notes

## Claimed grade: **pass**

The firmware makes every bit and its timing: the frame initializer (3 sync
pads), each byte's sync pad, the data bits LSB first, the final low level and
the idle of at least 512 us before each frame. The host only passes the
message: one word holding the byte count N, then the bytes packed two per
16-bit word, low byte first. That is 1 + ceil(N/2) writes per message
(limit N + 4); finish() uses 0 writes, only STATUS reads. The count word is
the message's length, not protocol data: it is not sent on the wire, and the
firmware needs it to know where the frame ends. Nothing on the host computes
bits, timing or checksums.

## Programs

| File | Instructions | Engine |
|---|---|---|
| `pjdl_tx.pasm` | 18 words (one page, wrap 0..17) | engine 0 |

Configuration (handin.py): CLKDIV = 199, so 1 tick = 200 clocks = 4 us at
50 MHz. Then a data bit is exactly 11 ticks (2200 clocks), a pad exactly
29 ticks (5800 clocks), and every edge falls on a whole tick. There is no
rounding error. SET/OUT base = pin 8 (`uo_out[0]`), count 1, OUT_RIGHT
(LSB first), PULL_THRESH 16, no autopull. Byte pad = `set pins,1 [26]` +
`pull ifempty block` + `set x,6` (29 ticks). Sync low = `set pins,0 [10]`.
Bits = `out pins,1 [9]` + `jmp` (11 ticks). The last bit's `jmp y--` loops
to the next byte's pad or falls through to `set pins,0` (end of frame). Idle
before each frame is 133 ticks = 532 us (≥ 512 us), plus any time spent
waiting for the host.

setup(): writes PIN_CLR for pin 8 first, so the line is low from the first
host write even with the reset strap high. Then it loads, configures and
starts engine 0. The firmware's first instruction also drives the line low.
finish(): polls engine 0 STATUS (reads only) until the PC is back at the
frame's `pull block` (address 3), STALLED is set and the TX FIFO is empty.
At that point the last frame and 532 us of idle are already on the wire.

## How I checked the waveform

- `check.py` (here) was written from TASK.md only. It is a decoder that does
  not look at the messages. It finds each frame and checks the 3 initializer
  pads, then syncs on every pad's falling edge and samples each bit in its
  middle. It checks every edge against its nominal distance from the latest
  pad's falling edge (the first pad from its rising edge) to ±5%, checks every
  visible pad at 116 us ±5%, checks idle ≥ 512 us before each frame
  (from trace start or the previous last data bit), flags any stray edge (it
  would be read as a bad frame), and checks the run ≤ 54e6 clocks. Then it
  compares the decoded frames with the messages.
- I checked the checker itself with mutated traces. A data edge moved 6.4%
  fails, 4.5% passes. A pad shortened 6.9% fails. Removed edges fail. A
  glitch after the last frame fails. The checker also caught the one bug I
  had (the 8th data bit 1 tick short, `[8]` instead of `[9]`). I fixed it.
- Runs, all reported OK by check.py with the host rule OK:
  - `run_handin.py` with 11 messages: [1,255,0,90], [255], [0], [255,255,255],
    255 random bytes, [0x80,1,0x7F] and 5 random lengths 1..40. All 11 frames
    decode exactly. Every high width is 2200·k or 5800 + 2200·k clocks, every
    low width is 2200·k clocks, and the idle gaps are 532 us (536.66 us before
    the first frame).
  - Reset strap high (`Core(strap=1)`, .tmp/strap.py): pin 8 is low from
    clock 1, and all frames pass.
  - A slow host (300 extra clocks per write, 400 per read, standing in for
    SPI on the RTL): all frames pass, with no FIFO stalls inside a frame.
- I did not run the RTL (not available here).

## Hard, missing or unclear in the manual, and my decisions

- programming.md "Assembler": `python3 -m pemu.asm --timing` fails here
  (`No module named 'pemu.timing'`), so I counted ticks by hand and checked
  them on the model. That is how I found the off-by-one.
- isa.md section 4, engine STATUS: PC[4:0] and PC[5] are said to be the PC.
  The table in section 2 says the PC is "relative to ORIGIN". I use ORIGIN 0,
  so the two readings agree. With another origin it is unclear which one
  STATUS shows.
- isa.md 2.1, STALLED: "whether the last tick stalled". With CLKDIV 199 I
  assumed it holds between ticks (finish() relies on it, together with the
  PC and the TX level, so a wrong reading would only delay finish()).
- `pull ifempty` (isa.md PUSH/PULL): "does nothing unless the OSR count is at
  least PULL_THRESH". I use it to refill after every 16 bits. Unloaded bits of
  an odd-length frame's last word are overwritten by the next frame's
  `pull block`.
- Protocol, decided from TASK.md: the frame is 3 initializer sync pads, then
  each byte with its own sync pad (so the first byte's pad follows the third
  initializer pad directly). There is no gap between bytes and no
  synchronous-response wait. The line returns low right at the end of the
  last data bit.
- Idle margin: 532 us instead of the minimum 512 us (whole-tick loop, 20 us
  of margin). The clock budget depends on the hidden messages. Each message
  costs 1.01 ms plus 512 us per byte, so about 8 messages of 255 bytes fit in
  54e6 clocks. More than that would not fit at this protocol's own speed,
  whatever the firmware does.
- The host count word: I take the length of the list to be one of the
  message's fields, as TASK.md allows ("split into bytes or words as you
  like").
