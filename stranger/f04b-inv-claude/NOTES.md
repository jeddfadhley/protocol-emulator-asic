# f04b TURNSTILE: sender notes

## Claimed grade: **pass**

The firmware does all of the protocol. The host only passes on the message's
values: one word `addr | len << 8`, then one word per data byte. It writes
them to packet RAM and starts DMA channel 0. Each send uses
1 (RAM_ADDR) + 1 + len (RAM_DATA) + 1 (DMA0) = len + 3 writes, and the limit
is len + 5. `finish()` makes no writes; it only reads, polling until the
engine is idle again.

The firmware (`turnstile_tx.pasm`, engine 0, CLKDIV 0) does all of this:
- builds the header byte H = addr*16 + len (four `mov x, x + x`, then `+ len`)
- computes the check byte as each byte is loaded, using the rotate-and-add
  rule: c is kept in CRC `V`, and `in crc,8; in crc,8; in null,7` with
  IN_RIGHT gives rotl(c) in ISR's low byte; then `mov x, x + osr`
- bit-stuffs: Y counts the zeros left before a stuffed F, and the count runs
  across byte boundaries and through C
- sends the opening turn FFFF, the body, the closing turn RRRR, and then the
  parking steps (F until the state is (1,1))
- steps every 50 clocks (1 us) exactly on every path, and leaves a gap of
  about 62 us after each frame (and after restart)

How the wire state is held: ISR holds a period-4 pattern, and its low two
bits are (B, A). Idle is 0x3333. With IN_RIGHT, `in isr, 1` turns the
pattern one way, which is an R step, and `in isr, 3` turns it three, which
is an F step. `mov pins, isr` with OUT_COUNT 2 drives both wires in one
write, so the two wires can never change in the same sample.

## Instruction count

There is one program, `turnstile_tx.pasm`, of **91 words**:
- 81 instructions, counting each `ljmp` as its two words (`page` + `jmp`)
- 10 filler `nop`s that never run. They pad page 0 so the start, gap and
  opening code begins at word 64 (page 1). The timed body stays in page 0,
  where its jumps need no `page`.

## How I checked the waveform

- `check.py` is a strict decoder that I wrote from TASK.md's "Receiver
  (normative)" steps 1 to 6. It checks:
  - edges, F/R classification, and that the two wires never change together
  - spacing between edges in a frame: 43..57, and gaps of 500 or more
  - opening turn, closing run, parking, de-stuffing, bit count, length
    nibble and check byte
  - start and end at (1,1)

  It also checks the sender limits: every spacing inside a frame is 44..56,
  and there are at least 1,500 samples before the first edge and between
  frames. Its check-byte function gives the spec's two worked values (0x22
  and 0x0B).
- The example `{"addr":5,"data":[128]}` produces exactly the 36 states listed
  in TASK.md, in order. I compared them state by state.
- `stranger/kit/run_tx.py` was run on:
  - 8 edge cases: len 0, len 15 all 0x00, len 15 all 0xFF, addr 0 and 15,
    [1,2,3], and others
  - 5 random sets of 8 to 16 messages
  - 20 stress sets of 16 messages each, biased to zeros, single bits, 0x00
    and 0xFF

  Every run decoded exactly to the messages sent, every spacing inside a
  frame was exactly 50, and the host rule was OK. In 22 of those frames the
  third zero was the last bit of C, so the stuffed F came just before the
  closing turn. Those frames decoded correctly.
- Slow host (`.tmp/slowhost.py`): every host read and write costs 220 extra
  clocks, standing in for SPI on the RTL. Results were the same: exact
  decode, spacing 50, first edge about 3,000 samples after `setup()` returns.

## Hard, missing or unclear in the manual; decisions

- **isa.md §2.4 / §3 "Sources"**: the manual doesn't say whether `in isr, n`
  reads ISR's value from before the shift, which is what makes a rotate. I
  confirmed it in `sw/pemu/model.py` (the IN case).
- **isa.md §3 "Program memory and pages"**: the 64-word page limit on `jmp`
  forced the padding layout above. The assembler rejects a jump to another
  page. The manual says this, but only in passing. Wrap is 0..90 (9-bit,
  written through TRAP by `config_writes`), and no path falls off the end.
- **isa.md §3a / register map**: the DMA0 short form's count field (bits
  14:7) is how `send()` waits until the RAM words have all moved into the
  FIFO before it reuses RAM words 0..15. The manual doesn't say directly
  that a count of 0 means the last word has been read from RAM. I went by
  "active while COUNT is non-zero".
- **Decision: who builds H.** TASK.md says the host gives "values only".
  addr*16 + len is the header byte, so I had the firmware build it and the
  host sends addr and len in separate byte fields. This is my reading; the
  task sheet doesn't spell it out.
- **Decision: the 30 us before the first edge.** I count it from the start of
  the capture (when `setup()` returns). The firmware waits about 62 us after
  restart, and after each frame's last edge, before it takes the next
  message.
- **Assumption: `pull block` mid-frame must never stall.** A stall there
  would break the step timing. It is safe here because the whole message is
  in RAM before DMA starts, and DMA refills the 4-word FIFO within clocks,
  while the engine needs a new byte only every 400 or more clocks. The table
  in isa.md §2.1 says host RAM/DMA traffic does not move edges, but it marks
  "TX DMA delayed" as **not proven**. That is a small residual risk for the
  RTL rerun.
