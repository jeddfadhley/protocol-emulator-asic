# DCF77 transmitter on Chronium: notes

## Claimed grade: **pass**

All of the protocol work happens on the chip: the BCD coding, Z2 = not cest, the fixed
bits (second 0 = 0, second 20 = 1), the three even parities, the missing mark in second 59,
the 3 s of silence, the lead-in mark and every pulse timing. The host only pushes the
message's fields as given: 8 words per message (limit 10), 0 words in finish().

Host words per message, all plain binary as given:
`special`, `call | dst_announce<<1 | cest<<2 | leap_announce<<3` (four 1-bit fields packed into one word, unchanged),
`minute`, `hour`, `day`, `weekday`, `month`, `year`.

## Design

- **Engine 0, `dcf77_mark.pasm` (13 instructions):** keeps the time and drives DATA (pin 8,
  `set pins`). At CLKDIV 0 one tick is one 1 kHz clock. Each pass is exactly 1000 ticks:
  DATA rises at offset 0 (cancelled by `skip !flag 1` when the second has no mark),
  falls at 100 unless `skip flag 2` (a 1 bit) cancels that, and falls again at 200.
  The delays come from three `jmp x--` loops (16x6, 16x6, 32x24 ticks plus the
  instructions' own delays). Every path takes the same number of ticks because `skip` costs
  the same whether it cancels or not.
- **Engine 1, `dcf77_enc.pasm` (330 words: 242 instructions plus 88 `nop`s):** the `nop`s
  are padding so that no loop crosses a 64-word page. The generator `gen_enc.py` writes this
  file; handin.py does not use the generator. For each second it hands engine 0 a
  symbol (no mark / 0 / 1) through event flags:
  flag 0 VALID (engine 0's `wait 1 flag 0` clears it), flag 1 MARK, flag 2 LONG, and
  flag 3 ACK, which engine 0 sets at offset 101 after it has read flags 1 and 2. The encoder
  writes the next symbol only after the ACK and sets VALID long before offset 998, so engine 0
  never stalls while messages keep coming. Engine 0 waits (with DATA low) only before the first
  symbol and after the last one.
  - Binary to BCD: subtract 10 again and again (`mov x, x + isr`, with ISR = ~9 = -10), stop
    on `xneg`, and count the tens in Y (`mov y,~y; jmp y--; mov y,~y` = Y+1). The ones digit
    is in OSR (it was saved before the last subtraction), and the tens go to ISR and then to OSR.
  - Bits go out LSB first through `out y, 1` with OUT_RIGHT.
  - Parity: the CRC unit with CRCPOLY = 0x8000 (a width-1 CRC) and CRC_OUT on. Every
    `out y, 1` feeds it, so CRC bit 15 is the XOR of the bits since the last
    `mov crc, null`. P1, P2 and P3 are read with `mov x, crc` + `skip !xneg`, and the CRC is
    reset at seconds 21, 29 and 36.
  - Start: the encoder waits for the host's first word and then sends 3 seconds with no mark,
    the lead-in mark (a 0), one second with no mark (the minute marker) and then the
    message. So the first mark comes at least 3000 clocks after the first push, which is at
    clock 3391 on the model.
- **Host:** send() pushes each word once TX level < 4. It polls STATUS, which is a free read,
  and runs 50 clocks between polls. finish() polls PC1, FLAGS and STATUS until three things
  are true: the encoder is stalled at its `pull` for a next message, its FIFO is empty, and
  flag 3 is set. Flag 3 is the ACK for second 59, which engine 0 gives 101 ms into second 59,
  so the second-58 mark has ended by then.

## How I checked the waveform

`check.py` (mine) makes random messages from real calendar dates in 2000-2099 and runs
`stranger/kit/run_handin.py --trace`. It then decodes pin 8 from the trace with a decoder
written from TASK.md, independently of the firmware. It checks the following:

- exactly 1 + 59·N marks, the first at clock ≥ 3000, DATA low at the end
- every width is 100±1 or 200±1
- the start-to-start gaps are 1000±1, or 2000±1 across the minute marker and after the lead-in
- the decoded bits equal the bits computed from TASK.md's table
- the host-word rule reported by the runner

Results, all PASS:

- seeds 1-6 (2-8 messages each)
- `.tmp/edge.py` with:
  - one message alone (the TASK.md example; I also checked its 59 bits by hand)
  - all-minimum and all-maximum fields
  - 100 messages that together cover every value of every field (6.0 M clocks)

In every run, the only widths seen are exactly 100 and 200, and the only gaps are exactly
1000 and 2000. As a check on the checker, giving it the wrong minute for a trace makes it
report the differing seconds (21 and 28).

I have no RTL simulator here. The judge's RTL rerun relies on the manual's statement that
the model matches the RTL clock for clock. Nothing in the timing depends on host traffic: after
setup the host writes only the TX FIFO, never the instruction memory.

## Manual: what was hard, missing or unclear

- programming.md "Assembler": `python3 -m pemu.asm --timing` fails here (`No module named
  pemu.timing`), so I counted ticks by hand and checked them in the trace.
- programming.md "Instructions": the table gives `set flag, <n>` / `clr flag, <n>`. I first
  wrote `clr flag 1` without the comma, and the error message ("clr only applies to flags")
  does not mention the comma.
- isa.md "Program memory and pages": the assembler rejects a `jmp` into another page, but
  there is no directive to align a block to a page, so I pad with `nop`s (from a generator).
  Nothing says how much a program past 64 words costs in practice.
- isa.md 2.3 CRC: nothing says a 1-bit "CRC" (poly 0x8000) works as a parity accumulator.
  I worked it out from the update rule: with the lower bits starting at 0 they stay 0, and bit 15
  is the running XOR.
- isa.md 2.1/2.5: the ISA has no subtract, compare-with-immediate or increment. I used the
  `~`/add/`~` and `~`/`jmp y--`/`~` idioms, which follow from 2.5's "subtract by adding the
  complement".
- Reset strap (isa.md section 1): if a bench held `ui_in[7]` high during reset, DATA would
  start high. setup() clears pin 8 first, but it cannot change what happens before its first
  write. I assumed the judge's bench holds `ui_in[7]` low, as the model bench does.

## Decisions I was unsure about

- Packing call/A1/cest/leap into one host word. I count this as the fields "as given, split
  into words as you like", with no coding. Z2 is computed on the chip.
- The lead-in mark is sent as a 0 (100 ms). TASK.md says its value is not judged.
- Timing between messages relies on the host pushing the next message's first word before
  second 59 of the current one. In practice it is in the FIFO by about second 36: the
  FIFO holds 4 words, so send(n) queues its last word once the encoder pulls the hour (second 29),
  and send(n+1)'s first word goes in as soon as the encoder pulls the day (second 36). If the judge waited between
  send() calls longer than that, the next second 0 would come late.
