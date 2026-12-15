# rc_encode (EV1527 encoder) — notes

## Claimed grade: **pass**

The firmware does all the signalling: bit coding, every pulse width and the sync
bit. Per message the host pushes only the message's fields, as three TX FIFO
words: `code[15:0]`, `code[19:16]` and `data`. That is 3 writes against a limit
of 7. The host does no coding and no timing, and it writes no pin registers
after setup(). `finish()` only reads: it polls STATUS and PC0 until the FIFO is
empty and the engine is stalled on its opening `pull`. At that point the last
sync low has finished.

## Programs

- `ev1527_tx.pasm`: **28 instructions**, all on engine 0 (`python3 -m pemu.asm` reports "28 words").
- Settings: `CLKDIV = 1749`, so one tick is 1750 clocks (35 µs) and T = 10 ticks = 350 µs, exactly.
  `SET_BASE = OUT_BASE = 8` (DOUT = uo_out[0]), `SET_COUNT = OUT_COUNT = 1`, and `OUT_RIGHT`, so bits go out LSB first.
- How one bit is sent: `set pins,1 [9]` (1T high), then `out pins,1 [18]` + `jmp y--` (2T at the bit's level), then a 1T low tail.
  - So a 0 is 1T high + 3T low, and a 1 is 3T high + 1T low.
  - At the end of each group of bits, the low tail also holds the `pull` / `set y` / `jmp` for the next word. Those ticks are counted inside the 10-tick tail, so every path is exactly 40 ticks.
- Sync: 1T high, then 331 ticks low (33.1T = 11.585 ms) before the next `pull`. The next word's first rising edge comes at least 3 more ticks later: 11.69 ms measured.
- Order on the wire: C0..C15 from word A, C16..C19 from word B, D0..D3 from word C, then the sync bit.

## How I checked the waveform

`check.py` (in this folder) is a decoder I wrote from TASK.md alone. It reads the trace from `run_handin.py --trace` and checks:
- DOUT is low at the start and at the end;
- there are exactly 25 pulses per message;
- every 1T and 3T width is within ±10 %;
- the sync high is 1T ± 10 % and the sync low is ≥ 9.765 ms;
- all 24 bits match the message, C0 first, then D0..D3.

I ran it on 12 messages: 0x3A5C1/9, all zeros, all ones, both alternating patterns, single-bit codes (bit 0 and bit 19), a single data bit, and 4 random messages. I used `--tail 700000`.
- Result: OK.
- Every 1T was exactly 350.000 µs and every 3T exactly 1050.000 µs.
- The shortest sync low between words was 11.69 ms.
- The first rising edge comes about 7,000 clocks after start; DOUT is low before it.
- 28.1 M clocks in all (about 2.28 M clocks, or 130.4 T, per message). Under the 60 M limit, that leaves room for roughly 25 messages.
- Host rule: OK.

## Hard, missing or unclear in the manual, and what I decided

- programming.md, "Assembler": `python3 -m pemu.asm --timing` fails here with `No module named 'pemu.timing'`, so I counted ticks by hand and confirmed them on the trace.
- The protocol itself was clear from TASK.md. I sent exactly one code word per message, as TASK.md says. Real fobs repeat the word, but I did not.
- I chose a sync low of about 33T rather than exactly 31T, for margin. This costs about 2 % of the run time per message.
- Packing the fields: I send the code's top 4 bits as their own word, separate from the data, so that each host word is a plain field slice. The firmware puts the bits in order.
- `finish()` depends on the STATUS bit `STALLED` (isa.md 2.1, "Ticks and timing") and on PC0 = 0 to detect the idle state. With CLKDIV = 1749 the STALLED bit holds between ticks, which I took from "whether the last tick stalled".
- The uio pins (0–7) are never driven and read as pulled up in the trace. I took "No other pins" to mean "do not drive other pins", so I leave them alone.
