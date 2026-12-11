# cJTAG (IEEE 1149.7 OScan1) probe transmitter: notes

## Claimed grade: **pass**

Every message is sent in full. The firmware makes all of the signalling: the reset and selection
escapes, the 12 activation bits, every OScan1 packet (nTDI is inverted on the chip, the TMS sequence
of the TAP walk comes from the firmware, and TMSC is released in the TDO bit), and the TLR -> RTI
walk at start. Per message, the host passes only the fields: one header word `len | ir << 8` and
the TDI value cut into 16-bit words, LSB first. That is at most 9 writes for n = 128 (the limit is 21).
`finish()` only reads (STATUS and PC0) until the engine is waiting at its header `pull` with an
empty FIFO.

## Programs

- `cjtag.pasm`, engine 0, CLKDIV 0: **117 words**. 81 of them can run: 28 start-up words in
  page 0 (counting the 2-word `ljmp`) and 53 message-loop words in page 1. The other 36 are `nop`
  padding that never runs. It is there so that the message loop starts at word 64 and none of its
  jumps crosses a page.
- Pins: TCKC = side-set on pin 8 (uo_out[0]). TMSC = pin 0 (uio[0]), driven by
  `set/mov pins` and released with `set pindirs, 0`. Config: OUT_RIGHT, AUTOPULL, PULL_THRESH 16.
- Timing: every TCKC cycle is 5 ticks low and 5 ticks high (100 ns + 100 ns, 5 MHz). Some low
  phases are longer: idle between messages, start-up work, and any FIFO wait (the stall is in a
  `pull`/autopull `out` with side 0). TMSC changes 1 to 2 ticks after TCKC falls, so it is never on
  the falling clock and is always ≥ 2 clocks (40 ns) before the next rise. Escape edges are 3 ticks
  (60 ns) apart, and the gaps from the rise to the first edge and from the last edge to the fall are
  also 60 ns. The reset escape has 10 edges and the selection escape has 6.
- Start: 5 packets with TMS = 1, then 1 with TMS = 0. Each message takes (3 or 4) + n + 2
  packets. In non-shift packets nTDI = 1.

## How I checked the waveform

- `check.py` is my own decoder, written from TASK.md only. It rebuilds TCKC and TMSC on every
  clock from the `run_handin.py --trace` file. It counts the TMSC edges in each TCKC high period
  (it needs ≥ 8, then exactly 6), and checks the 12 activation bits. It then cuts the rest into
  3-bit packets, checks that the TDO bit reads 1, and runs an 1149.1 TAP state machine that
  collects TDI (= not nTDI) in Shift-DR/IR and records each scan at Update. The scans must equal
  the messages.
- It also checks every limit on the task sheet:
  - TCKC high ≥ 2 clocks, low ≥ 2 clocks, rise to rise ≥ 5 clocks;
  - TMSC unchanged on each rising clock;
  - no TMSC edge while TCKC is high outside the escapes;
  - in the escapes, ≥ 2 clocks between the rise, the edges and the fall, and no change on the
    escape's falling clock;
  - TCKC low at start and end, whole packets, no Pause states, ends in RTI, < 4M clocks.
- Runs:
  - 14 sets of 16 messages. One set holds the edge cases (IR n = 2 and 32, DR n = 1, 16, 17, 127
    and 128, all-0 and all-1 values); the others are random. Every run: decoder OK and host rule OK.
  - Measured: minimum high 5 clocks, minimum period 10 clocks.
- Mutation test: I corrupted the trace in three ways (a flipped data bit, a selection escape with 4
  edges, a TMSC change moved onto a rising clock). The checker failed each one.
- Slow host: I made every host access cost an extra 300 or 2000 clocks, to stand in for SPI
  timing on the RTL. Both runs still decode OK; FIFO waits only lengthen TCKC low phases. The worst
  run is 0.46 M clocks against the 4 M limit.
- Not checked: the RTL itself (not available here). I relied on the manual's statement that the
  model matches it clock for clock.

## Hard, missing or unclear in the manual, and decisions

- **programming.md, "Syntax"**: there is no `.org` directive. To put a loop at the start of a page
  I had to pad with `nop`. The assembler error "jump target in another page" was clear.
- **isa.md 2.1 / section 1**: the manual does not say outright that a side-set write and an
  instruction's own pin write in the same tick reach the pads on the same clock. I relied on the
  trace, and they do.
- **isa.md section 1, "When enabling a GPIO"**: I write the TMSC value at least one tick before
  setting the direction to drive (`mov pins` / `set pins`, then `set pindirs, 1`), as it advises.
- The sandbox blocks heredocs, so the scratch scripts are files in `.tmp/`.
- Decisions on the protocol, where TASK.md left me a choice:
  - the reset escape has 10 edges (TASK.md allows 8 or more);
  - 5 TMS = 1 packets before the TMS = 0 that reaches RTI (it allows any number);
  - nTDI = 1 (TDI 0) in non-shift packets;
  - TMSC is left released (pulled up) between messages and at the end;
  - TCKC runs at 5 MHz, not the 10 MHz maximum, for timing margin.
- Header format: `len` in bits 0-7 and `ir` in bit 8 of one word. These are the fields as given,
  only packed; the host does no arithmetic on them. The firmware works out n - 1 itself.
