# morse on PEMU

**Claimed grade: pass with host help.** The host looks up each character's dot/dash
pattern in the ITU table. Everything on the wire, including all timing, comes from the firmware.

Judge's last output line:

    morse: PASS  (181247 clocks, decoder morse)

The second judge (real sigrok-cli) could not be run here because `sigrok-cli` is not
installed. `judge.py --export` worked, but `pemu.sigrok_cli compare` failed
with `FileNotFoundError: 'sigrok-cli'`. Every edge is placed well away from the
decoder's timeout points (see below), so I expect the same result there, but I have
not checked it.

## Firmware

`morse_tx.pasm` has **22 instructions** and runs on engine 0 only. It keys pin 8 (`uo_out[0]`),
which is high while the key is down and idles low, the level it has after reset.
CLKDIV = 3, so a tick is 4 clocks. One Morse unit is 32 ticks, which is 128 clocks or
2.56 µs at 50 MHz. The decoder option `timeunit` is set to that value, 2.56e-6 s.

Each TX FIFO word is one character, read MSB first:
`[15:13]` = number of elements − 1, then one bit per element (1 = dah),
then an end-of-word bit, then (only after an end of word) an end-of-message bit.

| signal | length | made by |
|---|---|---|
| dit / dah | 1 / 3 units (32 / 96 ticks) | `set pins,1` … `set pins,0`, with the dah path two `nop [31]` longer |
| gap inside a letter | 1 unit | `set pins,0 [29]` + `jmp x--` |
| gap between letters | 3 units | + 62 ticks of gap code + `pull` + `out x,3` |
| gap between words | 7 units | + 128 more ticks |
| gap between messages | 12.5 units | + 176 more ticks |

In the trace, every high and low run is exactly 128, 384, 896 or 1600 clocks.
`seeds_check.py` prints these run lengths and runs 60 other rng seeds; all 60 pass.

## What the host does besides feeding data

- **The host does the character lookup (this is the "host help").** It translates each character into its dot/dash pattern
  and length using the ITU-R M.1677 table, the same table the decoder has. It also
  marks the ends of words and messages. A 40-entry table cannot fit in 64 words of
  instruction memory, and an engine has no indexed memory to look it up in. Counting,
  dot/dash lengths and all spacing are done in firmware.
- It pushes the whole stream with `bench.send`, which keeps the 4-word FIFO full.
  The engine therefore never waits in `pull` mid-stream, and every gap is timed by firmware.
  At the end the host polls STATUS until the engine is idle, then runs 12 more
  units so the decoder's timeout can flush the last word.

Messages: 6 messages per run, 1–5 words each, words of 1–7 characters chosen by rng
from a–z, 0–9 and `. , : ? - / ( ) = + @`. Characters whose decoder text is not one
ASCII character (’, quotation marks, prosigns) are left out. Expected texts are the
decoder's `word` annotations, one per word, in order.

## Hard, unclear or decided

- **Decoder quirk (decoder, not the manual).** `decode_symbols` waits for either an
  edge or a 5-unit `skip`. If both happen on the same sample, the timeout branch
  `continue`s without updating `prevtime`. The edge is lost and the next mark is measured
  from the old edge, so a dit or dah disappears. My first version had pauses between messages
  timed by the host, and this broke 2 of 40 seeds ('/'→'f', ':'→'7'). The fix was to time the
  pause between messages in firmware as 12.5 units, which falls between the
  timeouts at 10 and 15 units. A half-unit gap also has rounding error 0.5, so it does not
  change the decoder's adaptive time unit.
- I chose `word` rather than `letter` as the ANNOTATION. Both would work. Words also
  check that letter and word gaps are told apart correctly.
- Manual: nothing was missing for this protocol. The tick and delay rules in isa.md §2.1
  (`1 + delay` ticks, and pins change on the tick the instruction runs) were enough
  to get exact timing on the first try. One small point: programming.md "Syntax" says delays are
  `[n]` with up to 5 bits, but it does not say outright that `nop` accepts a delay. It does,
  because `nop` = `mov y, y`.
- Not covered by the manual: the shared `$TMPDIR` on this machine was overwritten by
  another session, so scratch scripts live in `stranger/morse/`.
