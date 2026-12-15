# SWD host on Chronium: notes

## Claimed grade: **pass**

The firmware does all the protocol work. It makes every SWCLK edge and SWDIO bit, builds
the 8-bit request (Start, APnDP, RnW, A[2], A[3], Parity, Stop, Park), computes the request
parity and the 32-bit data parity, and handles turnaround, idle cycles and line resets.
The host only pushes the message's fields into engine 0's TX FIFO:

| message | host words (limit) |
|---|---|
| reset | `0` (1 of 5) |
| read | `1, ap, addr` (3 of 5) |
| write | `2, ap, addr, data[15:0], data[31:16]` (5 of 9) |

`finish()` writes nothing. It only reads STATUS and PC0 until the engine is back at word 0,
stalled on an empty FIFO. `send()` uses `bench.send`, which reads STATUS for free to wait
for room in the FIFO.

Decision: the `op` string is sent as the number 0, 1 or 2 (the order the ops appear in
TASK.md). `addr` is sent as given (0/4/8/12): the firmware drops bits 1:0 itself. The
firmware takes RnW from bit 0 of the op number. I consider this mapping an enum code, not
protocol work.

## Programs

- `swd.pasm`: **78 instructions**, engine 0, CLKDIV 0, origin 0. It runs from page 0 into
  page 1: the request builder starts at word 45 and continues past word 63, and it jumps
  back to page 0 with `ljmp`.
  - Pins: SWDIO is pin 0 (OUT_BASE, OUT_COUNT 1); SWCLK is pin 8 (1-bit side-set).
  - Settings: OUT_RIGHT and IN_RIGHT (LSB first), CRC_OUT, CRCPOLY 0x8000.

How it works:

- **Bit subroutine `bits`** (6 words). It clocks X+1 cycles and returns with `mov pc, y`.
  Each cycle goes:
  - falling edge (`skip osre`);
  - +4 clocks: SWDIO data from the OSR (when the OSR is empty, the pin keeps its level);
  - +12 clocks: SWDIO direction from ISR bit 0;
  - +28 clocks: rising edge;
  - high for 28 clocks.

  So one cycle is 56 clocks (893 kHz), and each phase is at least 28 clocks (560 ns).
  Calls and returns only make a high phase longer.
- **Turning SWDIO on and off without glitches.**
  - Turning on: the data bit is written while OE is still off, and OE turns on 8 clocks
    later (isa.md section 1 recommends this).
  - Turning off: the bit sent in that cycle is a 1 (Park, then the line is pulled up), so
    SWDIO is never pulled low before OE goes off. The turnaround cycles of edge 13 (write)
    and edge 46 (read) keep OE off up to the falling edge after them.
- **Parity.** The CRC unit is used as a 1-bit CRC with polynomial 0x8000. Every 1-bit OUT
  XORs its bit into CRC[15], and `mov osr, ::crc` moves that bit to OSR bit 0.
  - Request parity: the four fields are fed with `out x,1` while the request is built.
  - Data parity: the request sent on the wire has even parity, and the five released cycles
    (edges 9-13) send 1,1,0,0,0. That pattern was chosen so the CRC is back to 0 when
    data[0] starts.
- **Line reset**: 55 cycles high, then 8 idle cycles. **After every transfer**: 8 idle
  cycles with SWDIO driven low. Between messages SWCLK stops low.
- **Run time**: about 3,100 clocks per message, so about 1,280 messages fit in 4,000,000
  clocks.

## How I checked the waveform

1. `stranger/kit/run_handin.py swd` passes the host-word rule (shown above). The trace was
   decoded by hand at the rising edges. For example, the read of DP 0 gives `10100101`, and
   the write of 0xFFFFFFFF to AP 0xC gives `11011101`, then 1 (turnaround), 111 (ACK pulled
   up, since the runner has no target), 1, 32 ones, then parity 0.
2. `stranger/swd/check_swd.py` is my own checker, written from TASK.md and my knowledge of
   ADIv5 B4.
   - It attaches a push-pull SW-DP target model. The model locks until a line reset,
     accepts only a DPIDR read after a reset, sends ACK OK and read data, checks the write
     data parity and keeps DP/AP registers with posted AP reads.
   - It records SWCLK, the SWDIO wire, the chip's OE and OUT and the target's drive on every
     clock.
   - It decodes every transfer and checks:
     - every SWCLK phase is at least 25 clocks;
     - host bits are steady and driven from one clock before each rising edge to the next
       falling edge;
     - the host never pulls low in the turnarounds (edge 8 to 9, edge 13, edge 46);
     - there is no contention with the target;
     - a line reset has at least 50 high cycles, and there are at least 8 idle cycles
       after every transfer;
     - the parities are right;
     - the decoded messages equal the messages sent, and the target's log equals them too.
   - Result: OK on random runs of 200 messages with seeds 1 to 4, and on one run of 1,200
     messages (3.75 M clocks).
   - Mutation test: I broke the firmware on purpose (wrong turnaround fill, short high
     phase, read one cycle short, released cycle starting with a 0). The checker flagged
     each one.
3. **Limits**:
   - I did not run the RTL, and I did not have the judge's decoder or its target.
   - My target model's ACK and data timing follows my reading of TASK.md (it drives just
     after rising edges 9, 10, 11, ...). The host ignores SWDIO while it is released, so
     that timing does not affect what the host puts on the wire.

## What was hard, missing or unclear in the manual

- **No call/return.** The manual has no subroutine mechanism. I built one from `mov pc, y`
  (isa.md "Instruction encoding": `MOV PC` uses the low 6 bits, inside the page). Because
  `set` has a 5-bit immediate, return points must be in words 0-31.
- **`set y, label` does not work.** The assembler does not resolve labels in SET immediates,
  and programming.md "Syntax"/"Instructions" does not say so. I used `.define` constants
  instead, and handin.py asserts that they equal the labels.
- **Page crossing.** "Program memory and pages" says the PC runs from 63 into 64, so a
  straight-line block can cross a page and only jumps need `ljmp`. I relied on this. The
  comment on `IMEM_WORDS` in `model.py` ("one page, all an engine fetches from yet") seems
  to contradict it, but the model ran the 78-word program correctly.
- **No spare registers for wider bit counts.** The 16-bit OSR and the lack of a third
  register made bit counts above 16 awkward. `skip osre` before `out pins` keeps the pin
  level once the OSR is empty (isa.md 2.5 and 2.4). That let one call send a 55-cycle line
  reset from a 16-bit `~null`.
- **Glitch-free pin enable** (isa.md section 1) is described for the pad. I followed its
  rule: data first, then OE at least one clock later.
- **Protocol points decided without the spec at hand:**
  - The line reset is 55 high cycles plus 8 idle, not the minimum 50 + 2.
  - SWCLK idles low between messages.
  - In the turnaround after edge 8, SWDIO stays driven high for 12 clocks after the falling
    edge before it is released. That is after edge 8 and never low.
  - SWCLK is about 893 kHz, below the 1 MHz cap.
