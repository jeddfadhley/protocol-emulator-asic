# IEEE-488 (GPIB) controller-talker on Chronium: notes

## Claimed grade: **pass**

The firmware does all of the protocol signalling: the byte on DIO1-8 (inverted to
negative logic), ATN for `cmd` bytes, EOI (END) on the last data byte when `end`
is set, T1, the three-wire source handshake on DAV against NRFD/NDAC, and releasing
ATN/EOI between messages. The host only passes the message's fields: one header word
`len(cmd) | len(data) << 4 | end << 11`, then every byte unchanged, one word per
byte. That is `1 + len(cmd) + len(data)` words, 4 under the limit
`ceil(payload/8) + 4 = len(cmd) + len(data) + 5`. The host does not invert,
reorder or mark any byte. It uses free status reads to wait for FIFO room.

## Programs

| File | Words | Engine |
|---|---|---|
| `gpib_tx.pasm` | 40 instructions (one page, wrap 0..39) | engine 0, CLKDIV 0 |

Configuration: OUT_BASE 5 / OUT_COUNT 8 (DIO1-8 = pins 5-12, `mov pins, ~osr`),
SET_BASE 3 / SET_COUNT 2 (EOI, ATN), 1 side-set bit at pin 2 (DAV), OUT_RIGHT (to
unpack the header). setup() writes PIN_OUT = 0x1FFC (all false) and then
PIN_OE = 0x00FC (uio 2-7 driven, NRFD/NDAC never driven).

Per byte: `pull`, `mov pins, ~osr` (and for data, `skip x!=y` + `set pins` for EOI;
X = end flag, Y = bytes left, so EOI is set only when end is set and this is the last
byte). Then a fixed 108-tick delay, `wait 1 gpio 0` (NRFD false),
`wait 1 gpio 1 side 0` (DAV true, held until NDAC false), and the next instruction
with `side 1` (DAV false). From the last line change to DAV true is exactly
**110 clocks = 2.2 us** (T1 >= 2 us), on every path. Lines change again at least
2 instructions after DAV false.

## How I checked the waveform

- `check_gpib.py` (in this folder) is my checker. It runs handin.py through
  `r5common.run` (the same host-word guard the judge uses) with a listener model I
  wrote from TASK.md, "The other side": on DAV true, NRFD true after 1-5 clocks and
  NDAC false after 25-400 clocks; on DAV false, NDAC true after 1-5 clocks and
  NRFD false after 15-2500 clocks. Delays are random, with the extremes included.
  The checker reads the recorded pins and verifies:
  - DAV, EOI and ATN are false at clock 0 and at the end;
  - DIO/ATN/EOI stay unchanged for >= 100 clocks before each DAV true (it reports the
    minimum: 110), while DAV is true, and on the clock DAV goes false;
  - NRFD is false when DAV goes true, and NDAC is false when DAV goes false;
  - EOI and ATN are never both true, and DIO8 is never true with ATN;
  - the decoded (ATN, EOI, byte) sequence equals the expected one for every
    message (cmd with ATN, data without, EOI only on the last byte when `end` is set);
  - ATN goes false between messages.
  It passed 6 seeds x 15 random messages plus hand-picked edge cases: TASK.md's
  example, data-only messages, cmd-only messages one after another, 8 cmd + 96 data,
  a single data byte with END, and 0x00/0xFF/0x7F bytes. That is about 4,800 bytes
  with 0 errors, and the host rule held.
- I checked the checker with mutations. T1 one tick shorter gives exactly 100 (still
  legal), so the count is right. EOI on every data byte was caught. Waiting for the
  wrong NDAC level was caught ("DAV false while NDAC true").
- `stranger/kit/run_handin.py ieee488 ... --trace` gives "host rule: OK". It has no
  listener, so NDAC floats false and DAV pulses for one clock there. That is
  expected and is not the judged situation.

## Hard, missing or unclear in the manual, and what I decided

- **The kit runner has no listener** (`run_handin.py` only adds peers if the hidden
  test defines them). The NRFD/NDAC behaviour is only in TASK.md, so I wrote my own
  model. If the judge's listener differs from TASK.md (for example it already holds
  NDAC false before DAV), my firmware still only follows NRFD and then NDAC.
- **I do not wait for NDAC true before DAV true.** IEEE 488.1's SH also detects
  "no listener" (NRFD and NDAC both false). TASK.md's handshake is only "wait NRFD
  false and T1", so I followed it exactly. With no listener the source runs on.
  It does not hang.
- **Push-pull rather than open-collector.** TASK.md says "standard (open-collector)
  bus" for T1. Pins 8-12 (DIO4-8) can only be driven push-pull (isa.md section 1:
  uo_out is always driven), so I drive uio 2-7 push-pull too. The levels are the same.
  Only the electrical drive type differs.
- **Clock 0:** before setup() runs, DIO4-8 (uo_out) are low (true) for one clock,
  because the bench's reset strap `ui_in[7]` is low (isa.md section 1, "reset strap").
  DAV/EOI/ATN are released and pulled up (false), as required. No handshake
  happens then.
- **Side-set delay width:** programming.md says `.side_set n` shrinks the delay to
  `5 - n` bits but does not give the maximum (15 here). I found it in the assembler.
  With no free counter register I built T1 from `nop [15]` blocks.
- **`mov isr, osr` after `out` with OUT_RIGHT:** the manual does not say outright that
  MOV from OSR gives the shifted remainder (PIO behaviour). The checker's END results
  confirm it on the model.
- Heredocs in the shell were blocked in this sandbox. Not a chip issue.
