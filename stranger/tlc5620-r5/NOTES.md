# TLC5620 on Chronium: notes

## Claimed grade: pass

The firmware makes all the signalling: the CLK pulses (side-set), DATA bits, the
LOAD pulse and LDAC held low. The host only pushes the message's three fields
as given, one word each: `dac`, `rng`, `value`. That is 3 words per message
(the limit is 6), and finish() writes nothing. The host does no bit or timing
work. Reads of STATUS are used for flow control. They poll until the TX FIFO
has room for 3 words, and finish() polls until the FIFO is empty and the
engine is back at its first `pull`.

## Programs

- `tlc5620.pasm`: **14 instructions**, engine 0, CLKDIV 3 (1 tick = 4 clocks = 80 ns).
  - Pins: side-set (1 bit) is CLK on pin 8. OUT (1 bit) is DATA on pin 9.
    SET (2 bits) covers LOAD on pin 10 and LDAC on pin 11.
  - PULL_THRESH is 16 and autopull is off. Each field is pulled, its unused
    top bits are dropped with `out null`, and `jmp !osre` loops until the
    OSR count reaches 16. This gives 2 address bits, 1 RNG bit and 8 value
    bits, MSB first. A1 A0 RNG D7..D0 matches TASK.md.
  - Each bit is 15 ticks (60 clocks, 1.2 us, 833 kHz). DATA changes on the
    same tick that CLK rises. CLK stays high for 8 ticks (32 clocks), so the
    setup time is 640 ns. CLK then stays low for 7 ticks (28 clocks), so DATA
    holds for 560 ns after the falling edge.
  - LOAD falls 7 ticks (28 clocks) after the last CLK fall. It stays low for
    16 ticks (64 clocks, 1280 ns), then goes high. LDAC is written 0 every
    time.
  - Idle state: CLK low, LOAD high, LDAC low, with the engine stalled on `pull`.

## How I checked the waveform

- I wrote `check.py`, an independent decoder and limit checker based on
  TASK.md. Run it as `python3 stranger/tlc5620/check.py MSGS.json TRACE`.
  - It takes bits on CLK falling edges, using the DATA level one clock before
    the edge, and ends each word at a LOAD falling edge.
  - It requires exactly 11 bits per word and compares the decoded words with
    the messages.
  - It checks these limits on the 20 ns grid: tsu and tv at least 3 clocks;
    CLK high and low at least 3 clocks; falling-to-falling and
    rising-to-rising at least 50 clocks; tsu(CLK-LOAD) and tsu(LOAD-CLK) at
    least 3 clocks; tw(LOAD) at least 13 clocks.
  - It also checks that no CLK fall happens while LOAD is low, that LDAC is
    never high, and that the line is idle at the end.
- I ran it with `stranger/kit/run_handin.py --trace` on 16 messages. These
  included the extremes (0,0,0), (3,1,255), (2,1,170), (1,0,85) and 12 random
  messages. I also ran a single message (1,1,1).
- Result: all words decoded and every limit was met. Measured CLK high was 32
  clocks, CLK low 28 clocks or more, and falling-edge spacing at least 60
  clocks. The host rule was OK, and 16 messages took about 13,300 clocks
  (the limit is 2,000,000).

## Hard, missing or unclear in the manual; decisions

- **Reset strap and first sample.** isa.md section 1 says the pins start at
  the strap level. In the bench `ui_in[7]` is 0, so LOAD is low on clock 0.
  setup() makes LOAD high as its first write, at clock 1. I decided that a
  LOAD rise with no bits before it, at the very start, is not a word. Only a
  LOAD falling edge transfers data, and none happens there.
- **STATUS PC field when finish() returns.** isa.md register map says STATUS
  holds PC[4:0] in bits 4:0 and PC[5] in bit 15. I used "PC = 0, STALLED, TX level 0" to mean the
  last message is fully out. This is checked only on the model.
- **`--timing` option.** programming.md, "Assembler", describes
  `python3 -m pemu.asm --timing`, but `pemu.timing` is not in `sw/pemu/`,
  so I counted ticks by hand and confirmed the counts in the trace.
- **Flow control.** The host waits for TX level ≤ 1 before it pushes the 3
  words of a message, so a push is never dropped. If a pull stalls, CLK
  simply stays low longer. There is no minimum clock rate, so this is safe.
- **Ordering.** I decided to send the three fields as separate words rather
  than packing them on the host. This keeps the host to "fields as given".
  The bit order (A1 A0 RNG D7..D0) comes entirely from the firmware.
