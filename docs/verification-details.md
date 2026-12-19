# Verification details

The summary, the verification matrix, the timing-guarantee argument and the
known limits are in [verification.md](verification.md). This page keeps the
full description of each method and the older results. Where a figure was
measured on the previous chip revision, the text says so. Counts that have
changed since a section was written are corrected in place, with the run
that shows the current count.

Contents: 1 reference model and lockstep · 2 protocol scenarios · 3 formal
proofs · 4 sigrok cross-check · 5 outside tests · 6 superoptimiser ·
7 mutation testing · 8 memories at power-up · 9 checks added with each v5
block · 10 bugs found · 11 running everything locally · 12 results measured
on the previous revision (physical, timed gate level, timing closure).

```
            docs/isa.md (spec)
                  │
     ┌────────────┴────────────┐
 sw/pemu/model.py          src/*.v (RTL)
 (Python reference)            │
     │   ◄──── lockstep ────►  │      every clock, random + directed programs
     │                         │
 protocol scenarios ───────────┤      same firmware, same device models,
 (model)                       │      RTL driven through its real SPI pins
                               │
                     formal proofs (BMC + k-induction)
                     mutation testing (81 hand-written bugs)
                     gate-level re-run of the chip tests
                     superoptimiser: z3 model of the engine,
                     cross-checked against the Python model
```

## 1. Reference model and lockstep co-simulation (`test/test_cosim.py`)

`sw/pemu/model.py` is a cycle-accurate model of the core, written from
[isa.md](isa.md), not from the RTL, by the same author (Claude wrote both).
A misreading of the spec shared by both would pass. It is the oracle for
everything else.

The RTL core and the model run side by side. Every clock, the test compares
pin outputs, bus read data, event flags and **all architectural state of all
three engines**: PC, delay, X, Y, ISR/OSR and their counts, CRC, timers, FIFO
levels and sticky flags.

- **Constrained random:** each seed fills the instruction memories with random
  instructions (the same program in both, or a different one in each) (three opcode mixes: mixed, data-path heavy, control heavy),
  randomises all configuration, toggles input pins and issues random host
  traffic. That traffic includes FIFO pushes and pops, aborted reads, CTRL
  pulses for restart, step and flush, packet RAM reads and writes, and DMA
  transfers in both directions on both channels. The packet RAM contents
  are compared too. Every 16-bit word is a legal
  instruction, so random programs exercise the whole encoding space,
  reserved fields included, and jumps of both opcodes reach all 64 words of a page.
- **Pads in both clock halves:** the co-simulation compares the pins the
  chip actually drives in the first and the second half of every clock, so
  half-clock (`late`) writes are checked against the model too.
- **Directed sweep:** small loops cover every IN/OUT bit count
  (1, 2, 3, 5, 8, 15, 16) against every push/pull threshold, for both
  autopush/autopull and the explicit `iffull`/`ifempty` forms.
- **Feature programs:** edge and any-edge waits on fast-toggling pins, and
  differential pairs written by every path (SET, MOV, OUT, side-set, values
  and directions).
- CI runs 150 random seeds x 3,000 clocks (450,000 compared clocks) plus
  the directed programs. Local runs of 200+ seeds have passed. The
  `lockstep-long` workflow runs 20 shards x 50 seeds x 20,000 clocks
  (20,000,000 random clocks); run 48377560550 on the lock commit passed every
  shard.
- **On the FPGA:** `python3 -m pemu.fpga lockstep` (`sw/pemu/hwcheck.py`)
  does the same comparison against a Basys 3 board. The engines are
  single-stepped with `CTRL.STEP` in loopback, so the result does not depend
  on USB timing or on what is plugged in, and engine registers, pins and
  flags are read back after every tick. On the previous revision a board
  passed 18,000 ticks (120 program pairs over three seeds, including the
  skip/wake/add programs above). On v5 the board passed 240 ticks (engines 0
  and 1 only) in the day suite of 9 Dec, and 294,000 and 357,000 ticks on all
  three engines in two overnight soaks, with a host tool not on main
  ([verification.md](verification.md), FPGA board row; [board-soak.md](board-soak.md)).

```
cd test && make TB=core COSIM_SEEDS=200 COSIM_CYCLES=3000
```

**A second simulator: Verilator (`make SIM=verilator`).** Icarus stays the
reference, and [`verilator.yaml`](../.github/workflows/verilator.yaml) runs
the same RTL tests on Verilator too. Its equivalence gate requires the same
outcome and the same clock count for every test on both simulators (it
passes on v5 in run 48095596324). On the previous revision: 140/140
chip tests and 3/3 co-simulation tests matched, with identical coverage
counts. Verilator was 2.5x faster on the chip tests and 1.9x on the
co-simulation. Its long lockstep ran 100,254,201 random clocks against the
model, every clock compared, across 1,000 seeds in 20 shards; all 20
passed. Half of the shards start every uninitialised bit at a random value
instead of 0 (GitHub run 47556171170).

**The browser playground's simulator** ([playground](playground/index.html))
is a JavaScript translation of the model and the assembler
(`docs/playground/pemu.js`). `sw/tests/test_playground.py` checks it the same
way against the Python model: 60 seeds of random programs (the lockstep
generator above) with random inputs and random host traffic (register,
FIFO, packet RAM, DMA and CTRL writes, reads with and without commit), 180,000
clocks compared on every engine register, FIFO, pin, flag and the RAM; the
assembler on every firmware file and 3,000 fuzzed sources (valid and
invalid); and the disassembler on 20,000 random words. Bugs planted in the
translation on purpose (a jump condition, a decrement, `skip`, the DMA ring,
`x<y`, the delay and side-set range checks) are each caught. Every example
the page offers also runs in node, and what its decoders read back (the
UART text, the LED colours, every VGA picture pixel, the 62 notes of the
music box with their pitches and lengths) is compared with the inputs.

## 2. Protocol scenarios (`sw/pemu/scenarios.py`)

Real firmware from `sw/programs/` runs against our own device models
(`sw/pemu/periph.py`): a UART terminal, a UART source with framing errors, an
SPI flash-like slave, an I2C EEPROM with clock stretching and a hang mode,
WS2812 pulse decoding, and a USB low-speed decoder. The decoder implements
NRZI, bit stuffing, SYNC, PID and CRC5/CRC16 itself and checks that every line
state lasts an exact multiple of the bit time.

Each scenario runs twice with identical code:

- on the Python model (`cd sw && python -m pytest tests`), and
- on the RTL through the chip's real SPI host pins (`cd test && make`), so
  the SPI slave, register map and FIFO handshakes are covered too. The
  Tiny Tapeout CI re-runs these on the gate-level netlist.

| Scenario | Checks |
|----------|--------|
| `uart_tx`, `uart_tx_timing` | message content; every bit exactly 32 clocks |
| `uart_rx` | bytes received; framing error flagged and discarded |
| `uart_loopback` | engine 0 to engine 1 on-chip, both engines concurrently |
| `spi` | full-duplex mode-0 transfer against a slave model |
| `sd_cmd` | CRC7 from the CRC unit matches SD CMD0/CMD8 (0x95, 0x87) |
| `i2c` | write, then repeated-START read, ACK/NAK, clock stretching, missing device |
| `i2c_timeout` | SCL held low: trap fires, bus error flagged, recovery afterwards |
| `ws2812` | 24 bits with exact 11-tick periods and 3/6-tick high times |
| `edge_stamp` | edge timestamps differ by exactly the input pulse widths |
| `single_step` | debug stepping with PC visible after every tick |
| `program_memory` | a 64-word program: far and near jumps across the halves, a trap into the upper half, PC bit 5 in STATUS; loading engine 1 leaves engine 0's memory alone; IMEM reads as 0 |
| `usb_ls_tx` | SETUP, DATA0 (GET_DESCRIPTOR), ACK, stuffed DATA1 at 1.515 Mbit/s (+1.0%; USB allows ±1.5%) |
| `eth_loopback` | a 10BASE-T frame from engine 0 to engine 1 on-chip, FCS intact |
| `eth_tx` | pins sampled twice per clock: every half bit exactly 50 ns, preamble, TP_IDL, link pulses |
| `eth_rx`, `eth_rx_drift` | frames from an independent clock: phase, +100 ppm, jitter, link pulses, oversize frame |
| `eth_ping` | a laptop model sends ARP and ping; the host code answers through the chip |
| `usb_ls_rx`, `_slow`, `_fast` | a USB device model (its own encoder, ±1.2% clock, keep-alives) sends 7 packets; the sniffer's ring buffer decodes them all |
| `usb_device_enum`, `usb_device_robust` | the chip as a USB low-speed device: a reference host (±0.25% clock, ±3 ns jitter, random gaps, keep-alives) enumerates it in Linux's order; every reply starts exactly 117 clocks after the host's EOP (allowed 67-216), every bit is 33 clocks, every EOP 66; tokens for another address or endpoint, bad CRCs and truncated packets get no answer ([usb-device.md](usb-device.md)) |
| `usb_hid_keyboard` | the chip as a USB HID boot keyboard: the same reference host enumerates it, sends the HID class requests (GET_DESCRIPTOR HID and report, SET_IDLE, SET_PROTOCOL, SET_REPORT), then polls interrupt endpoint 1 and must read exactly the press/release reports for "Chronium", each once, toggles alternating, with a SET_REPORT arriving while a report is staged; every reply 117 clocks after the host's EOP ([usb-device.md](usb-device.md#hid-keyboard)) |
| `usb_loopback` | engine 0 sends USB, engine 1 sniffs it on-chip |
| `vga` | 45 lines of 640×480 VGA (sunset background and picture, engines 0 and 1), then 20 lines of the moving pattern (all three engines): every line 1600 clocks, HSYNC 96 pixels, every pixel's colour where a monitor samples it, held for both of its clocks, and black in the blanking. Whole frames (VSYNC, 525 lines) are checked on the model (`sw/tests/test_vga.py`) and once on the RTL (`VGA_FRAME=... make COCOTB_TEST_FILTER='test_vga_frame$'`, `VGA_DESIGN` picks the design: one frame, pixel for pixel equal to the model) |
| `music_box` | a song from the packet RAM, timed by one engine and played by the other: every note's half period exact, its length, the gap between repeated notes, a rest, silence at the end |
| December protocols (33 scenarios, [`sw/pemu/more/`](../sw/pemu/more/)) | LIN, DALI, Wiegand, JTAG, MDIO, I2S, S.BUS, DShot, PDM, IrDA, HDLC and SENT against device models written from each standard: decoded content, checksums/CRCs/FCS, bit timing to the clock, clock tolerance where the standard sets one, and an error case for each (bad parity or CRC, corrupted bit, missing device, broken frame). Table in [new-protocols.md](new-protocols.md#twelve-more-firmware-only) |
| `midi_synth` | MIDI at 31,250 baud (scaled) into `uart_rx`, the host parser, `synth`: a note, a low note that needs the repeat count, a three-key chord played as an arpeggio (notes in turn, in order) and note-off: every half wave on the speaker pin, and never more than one waiting note in the FIFO |
| Instruments (36 scenarios, [instruments.md](instruments.md)) | the bit-error-rate tester (14: reference PRBS-7/15 sequences, exact error positions, a foreign generator, a late start, lost reports, a dead line, jitter, clock offset, 50,000 bits), protocol autodetect (17: one per protocol, record, classify, load the decoder, decode live; on real logic-analyser captures from public sigrok-dumps, a held-out test set run once, it is right on 46.1% of windows, 72% when it answers, which it does on 64% of them, and it rejects 64% of the non-protocol negatives) and the timing X-ray (5: path calibration, Chronium's own `uart_rx` predicted cell by cell, a hidden LED threshold, a 3-sample-vote UART) |

The USB receiver also has a tolerance test (`sw/tests/test_usb.py`, on the
model): it decodes every packet with the sender's clock off by up to ±4%, at
six phases across a bit (USB allows ±1.5%), and the same test confirms that
it does lose packets at ±8%.

The Ethernet receiver also has a tolerance test: every sender clock phase,
±2000 ppm, ±4 ns of jitter on every edge, all frames must arrive intact
([ethernet.md](ethernet.md)).

## 3. Formal proofs (`formal/run.sh`)

The properties live in `ifdef FORMAL` blocks in `src/pe_engine.v`,
`src/pe_fifo.v` and `src/pe_dma.v`. They are checked with Yosys and yosys-smtbmc (Yices) by
bounded model checking from reset **and k-induction**, so they hold in every
reachable state, not just the first 16-20 cycles (16 in CI, 20 by default).

Engine:
- shift counts stay within 0-16 and FIFO levels within 0-4;
- the engine never pushes a full FIFO or pops an empty one;
- between ticks nothing moves and nothing leaves the engine (no pin, flag
  or FIFO activity);
- delay ticks are inert: only the delay counter and TIME change;
- **cycle exactness:** a completing instruction loads exactly its delay
  field, so it occupies `1 + delay` ticks;
- a stalled instruction holds its PC and starts no delay;
- only a `WAIT ... timeout` can trap, and a trap lands on `TRAP` with
  `TIMED_OUT` set;
- TIME counts ticks exactly, and the clock divider spaces ticks
  `CLKDIV + 1` clocks apart;
- the divider compare that is computed a clock early (for timing) always
  equals `divcnt >= clkdiv`;
- late-pin flags only ever mark pins that are being written.

DMA (`pe_dma`):
- it never pushes a full FIFO or pops an empty one, and never collides with
  the host on the same FIFO or the RAM write port;
- at most one transfer per clock, channel 0 first, and each transfer moves
  its channel by exactly one word.

Inside the engine these DMA guarantees are assumptions, so the engine's own
FIFO safety proof still covers every source of pushes and pops.

FIFO:
- data comes out in the order it went in. One arbitrary word is tracked
  through the FIFO, with an induction-strengthening invariant on storage;
- the level matches the pointer difference.

Inside the engine the FIFO's "never overflow" contract is **proven**, not
assumed. It is assumed only when the FIFO is checked on its own.

### Timing non-interference: data cannot add a pin-write instant (`formal/ni_run.sh`)

The properties above are about one engine. This proof compares **two
copies** of the engine, running the same program with the same
configuration, while everything else is free to differ at every clock:
register contents (X, Y, CRC, ISR, OSR), FIFO contents and levels, DMA
traffic, every input pin, and every event flag. It is the property that
constant-time cryptographic code needs, stated for the hardware itself.
[`formal/ni_timing.v`](../formal/ni_timing.v) is the whole statement.

- **Theorem 1 (any program).** If the two copies make the same control
  decisions (whether an instruction completes or waits, whether it jumps,
  and where), they have the same PC, delay counter, tick, TIME and timeout
  counter on every clock, evaluate the same instruction, and can write pins
  only on the same clocks. **The only way data reaches timing is through a
  decision the program asks for.** A `skip` is not one: the copies may
  disagree on every `skip` and the theorem still holds. That is the
  "cancelled instruction still takes its tick" rule, proven over all
  programs, not tested on a few.
- **Theorem 2 (constant-time programs).** No decisions are assumed. The
  program may use any instruction except those that decide on data
  (conditional `jmp`, `jmp` straight after a `skip`, `wait`, blocking
  `push`/`pull`, `out`/`mov` to PC, and autopush/autopull). For **every**
  such program the timing trace is identical for all data and all inputs.
  Conditional moves, adds, CRC updates, `set`, `in`, `out`, `mov ... late`
  and `skip` all run in constant time.

Both hold in every reachable state (k-induction). The proof runs on the
RTL in `src/`, unchanged: Yosys's `expose` lifts the internal decision
signals to ports, so no proof code was added to the chip. (This is the
source that was synthesised. The proof is about that RTL, not about the
gate-level netlist or the layout.)
[`formal/ni_sanity.sh`](../formal/ni_sanity.sh) checks that the proof is not
vacuous. Each assumption is dropped in turn (allow a `wait`, a conditional
jump, a jump after a `skip`, a blocking `pull`, autopull, `mov pc`, or stop
assuming equal decisions), and each time the solver must find two runs whose
timing differs. A deliberately false claim must fail too. All nine did when this was
written. The script now has 17 such checks: 13 weakened assumptions and 4
RTL mutations from the v5 blocks (`formal/ni_sanity.sh:24-74`). Both
scripts run in CI and take about a minute.

What these two theorems do **not** say, honestly: Theorem 1 assumes the
engine's own internal `done`/`jump` signals agree, so equal PCs follow
almost by construction; Theorem 2 excludes `wait`, blocking `pull` and
autopull, so the shipped UART TX (which starts with a blocking `pull`) is
not covered by it; both look at the engine's write strobes, not at the
pads; and the engine is proven alone, without `pe_core`'s pin registers,
engine/host priority, `late` path and `DIFF` mirror. The pad-level proofs
below close each of those gaps.

#### At the pads, on the whole chip (`formal/ni_pad.sh`)

The two runs have the same permitted edge times for each of the 15 protocol
outputs under the program, host and control assumptions below. Output enables
can change on permitted rising edges. SPI MISO is outside the theorem.
[Pad assertions](../formal/ni_pad_chip.vh)

**Theorem P (any program).** The proof compares two three-engine chip tops. Run them on the same program and configuration, with the host
touching the same registers on the same clocks, and let everything else
differ at every clock: register, FIFO and packet-RAM contents, DMA
traffic, the data the host writes, and every input pin. Suppose that
whenever an instruction makes a control decision, the values the ISA says
that decision reads are the same in both chips. Then for every pad there
is one set of half clocks, the same for both chips, and in **either** chip
the driven data (`uo_out[6:0]`, or `uio_out[i]` while its OE stays high) and output enable
(`uio_oe[7:0]`) change only in half clocks in that set. Both clock edges
are modelled, so `late` edges in the middle of a clock count. The set
(*Opp*) is the pins that the instructions evaluated in the clock before
*may* write, by the ISA: their pin footprint (`set`/`out`/`mov` to pins or
pindirs, side-set, the `DIFF` mirror; early writes after the rising edge,
`late` writes after the falling edge), plus every pin on a host pin write
or during reset. So the program and the decisions it makes fix **when** a
pad can change; data only decides **whether** it does. The assertions are
on the chips' real output ports, and the RTL's internal `done`, `jump` and
`annul` signals are **asserted** equal, never assumed.

The [chip harness](../formal/ni_pad.v) makes the following assumptions.

1. Both chips are enabled and start in reset (`rst_n` low at the first rising edge).
   After that, `rst_n` is free but the same in both.
2. The same program: on every clock each engine gets the same instruction
   word in both chips. The instruction memories' read data is cut into a
   free input, so this covers every program, even one rewritten while it
   runs. The packet RAM's read data is cut too, and is free in each chip
   (it is data). The harness also abstracts the line decoder and shared MAC outputs.
3. The same host access pattern: the register bus (`pe_spi`'s outputs, cut
   into free inputs) does the same pre-read, write, read or read-commit to the same
   address on the same clock in both chips. The data is the same only for
   writes to `CTRL`, `CTRL2`, `BANK`, `IMEM_SEL` and engine offsets 0–6 (`CLKDIV`, `PROG`, `PINMAP`,
   `PINCFG`, `SHIFT`, `TIMEOUT` and `TRAP`). Everything else the host writes
   is free in each chip: `X`, `Y`, `CRC`, `CRCPOLY`, `STATUS`, the FIFOs,
   packet RAM, DMA channels, `FLAGS`, `FLAG_SET`/`FLAG_CLR`, `PIN_OUT`,
   `PIN_OE`, `PIN_SET`, `PIN_CLR`.
4. Each control decision reads the same values in both chips. These are
   the values the ISA says the decision reads, and only on a tick where it
   reads them ([`ni_pad_lib.v`](../formal/ni_pad_lib.v), `dec`):
   - `jmp`: its condition (X == 0, X != 0, Y == 0, Y != 0, X != Y, the
     JMP pin, or OSR count < threshold);
   - `wait`: the pin or flag it tests, and the armed `wake` condition, but
     only when the wait's own condition fails;
   - blocking `push`, and autopush on `in`: "RX FIFO full", on a tick
     where the count test (if-full, or the autopush threshold) lets it be
     read, that is, whether the access stalls. The count test itself is not
     assumed;
   - blocking `pull`, and autopull on `out`: "TX FIFO empty", likewise;
   - MAC access: readiness when the instruction consults it.
   - `out pc` / `mov pc`: the target (unless autopull stalls first).
5. Whether each control instruction (`jmp`, `wait`, `wake`, blocking
   `push`/`pull`, `in` under autopush, `out` under autopull, `out pc`,
   `mov pc`, MAC accesses) is cancelled by a `skip` is the same in both chips. The
   harness works this out from the ISA (the conditions the `skip`s before
   it read), not from the RTL. The RTL's own cancel flip-flop is
   **asserted** to match. A `skip` in front of any other instruction may
   go either way in each chip.

**Theorem C (constant-time programs).** Same claim, same assumptions 1-3,
and **no** assumption about registers, X/Y conditions, targets or `skip`
outcomes. In place of 4-5:

- C1. The program class: no conditional `jmp`, no MAC accesses, no `out`/`mov` to PC,
  `wake` only on a pin, flag or FIFO condition, and no `skip` directly in
  front of a control instruction or of an instruction that changes a
  shift count (`in`, `out`, `push`, `pull`, `mov isr/osr`). This is checked
  on every instruction evaluated, so it is about the program text.
- C2. The environment answers the same: the pin or flag a `wait` (or its
  `wake` condition) tests, and the FIFO level a blocking `push`/`pull`,
  autopush or autopull reads, under the same "only when read" rule as 4.

Such a program's pad timing is a function only of when its inputs and
FIFOs answer, never of its data, its registers or its `skip` outcomes,
provided no flag it waits on is written under a `skip` (by this or any
engine). C2 assumes this; C1, being about the program text, does not check
it. A C1 program can break C2 itself: `pull` / `out x, 1` /
`skip !xodd` / `set flag, 0` / `wait 1 flag 0` / `set pins, 1` /
`set pins, 0` moves its edges with the data bit (a review counterexample,
10 Dec), so it is outside Theorem C, and the timing tool flags it.

**The shipped UART TX (`formal/ni_uart.v`).** Two chips run the real
`uart_tx` words after the real host setup (generated from `sw/` by
`formal/prog/gen.py`). The host pushes bytes on any clocks, the same clocks
in both chips, with **its own byte values** in each chip, and every input
pin is free. **Nothing** about decisions is assumed: the FIFO level that
the blocking `pull` reads and the `jmp x--` bit counter are proven to
agree. The same pad claim holds, both edges modelled: the TX line's edges
can fall only in the same half clocks for every byte value, and the
byte decides only which of them happen. (That the line carries the byte,
bit by bit, is the separate `uart_tx_spec` proof below.)

**How both clock edges are modelled.** Each solver step is a half clock.
`ni_pad.sh` derives the half-clock netlist `tt_xh` from the cut netlist
with one mechanical rewrite. Every clocked block (all of them are on `clk`;
the script stops if it finds any other kind) updates only on the steps
that cross its edge: the rising-edge flip-flops on rising edges, and the
`late` path's one falling-edge register on falling edges. Inputs are held
for a whole clock, as the chip's own inputs are: the bus comes from
`pe_spi`'s rising-edge flip-flops, and the instruction from a memory
addressed by a rising-edge register. This is the semantics of Yosys's
`clk2fflogic` for a free-running clock, without the extra state that made
k-induction too slow there (more than 30 minutes, unfinished).
[`ni_xh_equiv.v`](../formal/ni_xh_equiv.v) cross-checks the two models. From
one state, with the same inputs, every pad, pin register, the falling-edge
register, and each engine's PC, tick and delay must agree on every half
clock. This is a bounded check: 11 half clocks (reset, a `CTRL` write, the
first instruction and its early and `late` edges), with the engines limited
to instructions that write constants, because deeper runs are slow. The
same check must **fail** when the rewrite moves the falling-edge register
to the rising edge. Theorem P's BMC also passes on the `clk2fflogic` model
(depth 8).

**Lemmas (one chip, no assumptions).** The footprint is not loose: what
each engine actually writes on a clock lies inside its footprint, early
inside early and late inside late (`ni_pad.v` with `NI_FOOT`, from the first
rising edge of an arbitrary initial state, with reset unconstrained). The pin
path (`PIN_OUT`, `PIN_OE`, `PIN_LATE`, priority, the registered pad controls
and the falling-edge sample), driven by
**any** engine writes, changes continuously driven data only on a pin some write names
([`ni_pins.v`](../formal/ni_pins.v), both edges). Both raw GPIO pad controls must hold on every release and resume their
architectural encoding on the next rising edge. Covers reach a normal
release and a reset release with all eight GPIOs previously driving high.
The A7 Icarus regression also records every pad transition between samples.
The theorems above do
not rely on them. One subtlety the solver found while they were written:
with `DIFF`, pin `OUT_BASE + 1` can take a `late` mirrored write or, when a
`skip` cancels the instruction, its own early side-set. So both kinds of
opportunity are counted there.

**Results.** All the theorems are unbounded: k-induction, with a BMC base
case of the same depth from reset, so they hold for runs of any length.
The check that the half-clock model equals `clk2fflogic` (last row) is
bounded, to 11 half clocks; its inductive form (`xh_induct`) and the split
`P_induct`/`C_induct` modes of `formal/ni_pad.sh` are not run in CI.
Times are BMC plus induction, measured on a 10-core Apple-silicon Mac that
other jobs were also using.

| Proof | Model | Depth | Result | Time |
|-------|-------|-------|--------|------|
| Theorem P, at the pads | 2 chips, both edges | 8 half clocks | proved | 13 min |
| Theorem C, at the pads | 2 chips, both edges | 8 half clocks | proved | 22-29 min |
| UART TX, at the pads | 2 chips, both edges | 6 half clocks | proved | 25 s |
| Footprint lemma | 1 chip | 1 clock (every state) | proved | 3 s |
| Pin-path lemma | 1 chip, both edges (`clk2fflogic`) | 6 half clocks | proved | 1 s |
| Half-clock model = `clk2fflogic` | 1 chip each | 11 half clocks, BMC only | passed | 18 s |

In CI the two pad-proof jobs take 28 and 19 minutes
([formal-pads 48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770)); `formal/ni_pad_sanity.sh`
takes about 3 minutes locally with 4 jobs. Theorem C is the
slow one: its k-induction is about 20 minutes on its own.

Covers show that the assumptions leave real behaviour. In theorem P, a
pad changes after a falling edge in one chip and not in the other (found
at half clock 6). In the UART, a pushed byte reaches the blocking `pull`.

[`formal/ni_pad_sanity.sh`](../formal/ni_pad_sanity.sh) weakens each
assumption or breaks each piece of the harness in turn, and each time the
solver must find a counterexample: 48 checks now
(`formal/ni_pad_sanity.sh:65-154`), all of which do (`formal-pads` run
48342880770, lock commit). They cover
the configuration assumption and each decision input of assumption 4. They
cover two of the "only when read" gates made too narrow (the WAKE
condition read when the wait's own condition holds instead of when it
fails, and autopush's RX-full read on the wrong side of its threshold). They cover
the cancellation assumption, and a harness cancellation
rule that forgets that a cancelled `skip` cancels nothing (the RTL check
catches it). They cover each rule of the program class C1 and the
environment assumption C2. At the pads they cover each piece of *Opp*
(`late`, `DIFF`, side-set, side-set to pindirs, host writes, and a `DIFF`
mirror that always replaced the early write). They also cover a claim that
no pad moves after a falling edge, and chip B with its own `PINMAP`
(which shows that chip B's pads are checked). For the UART, they cover
chip B with a shorter start bit. A first version also assumed each FIFO
access's count test separately. The check found no counterexample without
that assumption, which showed it was not needed, so it was dropped:
only whether the access stalls has to agree. The engine-1 and host-priority pieces are
covered on the pin-path lemma. To keep the two-chip checks short, they
search only runs where engines 1 and 2 stay off and the host does not read. A
counterexample found there is still a counterexample.

#### The property in standard terms, and why it is not vacuous

Timing non-interference compares two runs, not one. Clarkson and Schneider
call such a property a 2-safety hyperproperty (see
[Hyperproperties](https://ecommons.cornell.edu/bitstream/1813/11660/4/hyperproperties-tr.pdf)).
The harness checks it by self-composition. Two copies of the chip run side
by side, and an ordinary safety property is stated on the pair. k-induction
proves that property for runs of any length.

**The observer.** The claim holds at clock granularity, at the pads. The
observer sees which pads changed in each half clock. It watches
`uo_out[6:0]`, `uio_out[7:0]` while driven, and `uio_oe[7:0]`. It does not
see delays inside a half clock, supply current or `uo_out[7]`. The list
below gives those limits.

**Data and control.** The two copies share every input in the left column.
Every input in the right column is free in each copy, on every clock.

| The same in both copies | Free in each copy (data) |
|---|---|
| The clock, and `rst_n` after reset | Every input pin, `ui_in` and `uio_in` |
| Every instruction word, for each engine, on every clock | Packet RAM read data |
| Which host access happens on each clock, and its address | Host write data to `X`, `Y`, `CRC`, `CRCPOLY`, `STATUS`, the FIFOs, packet RAM, the DMA channels, `FLAGS`, `FLAG_SET`, `FLAG_CLR`, `PIN_OUT`, `PIN_OE`, `PIN_SET`, `PIN_CLR` |
| Host write data to `CTRL`, `CTRL2`, `BANK`, `IMEM_SEL`, and each engine's `CLKDIV`, `PROG`, `PINMAP`, `PINCFG`, `SHIFT`, `TIMEOUT`, `TRAP` | The shared MAC's outputs and the line decoders' outputs |
| Theorem P only: each value a control decision reads, when it reads it (assumptions 4 and 5) | The SPI read-back bit that drives `uo_out[7]` |
| Theorem C only: the pin, flag or FIFO level a wait or blocking access reads (C2) | |

**Not vacuous.** Strong assumptions could make the theorems true for no
interesting run. Three kinds of check rule that out. All of them run in
the `formal-pads-vacuity` and `formal-pads` jobs. The first four rows
[passed in CI](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49436384461).

| Check | Must | Result |
|---|---|---|
| Covers under theorem P's assumptions (`ni_pad.sh` mode `P_cover`) | reach all 7 | all reached by half clock 7 |
| The same covers under theorem C's assumptions (`C_cover`) | reach all 7 | all reached by half clock 7 |
| A leaking program, `leak_tx` (mode `leak`) | fail at the pads | fails at half clock 45 |
| The same harness with the shipped `uart_tx` | pass | passes BMC to 52 half clocks |
| One assumption dropped, or one harness piece broken (`ni_pad_sanity.sh`) | fail | 48 of 48 fail |

The covers ([`ni_pad.v`](../formal/ni_pad.v), `NI_COVERS`) start from reset
and keep every assumption. A program moves the same pad in both chips at
once while their registers differ. A program moves a pad in one chip only.
Engine 0 runs with a different X in each chip. A word enters the RX FIFO,
and a word leaves the TX FIFO. The two TX FIFOs hold different numbers of
words. The seventh is the late-edge cover above.

[`leak_tx`](../formal/leak/leak_tx.pasm) pulls a byte, shifts one bit into
X and branches on it. One branch holds the pin high for four ticks, so the
next edge moves with the bit. The harness is the UART one, with only the
pad claim kept and nothing assumed about decisions. The solver finds a pad
change after a rising edge, outside chip A's *Opp*. The timing tool
flags the same line, `jmp !x, low`. With `uart_tx` in its place, the
same harness passes to the same depth.

**From RTL to gates.** The proof runs on the RTL. The gates-eq check
(later in this section) proves the submitted netlist equal to that RTL, flop by
flop. It compares every next state and every chip output, for every input
and state. So a property of the RTL's outputs, clock by clock, holds for
the netlist's outputs too. The layout-eq check reads the GDS back and
proves the extracted netlist equal as well ([layout-eq](layout-eq.md)).
The proof's model decodes host writes without a register. `formal/hostdec.v`
proves that decode equal to the chip's registered one on every clock.
Timed gate-level simulation covers what happens inside a clock.

**Prior work.** IODINE checks clock-precise constant time for Verilog
designs (see [IODINE](https://arxiv.org/abs/1910.03111)). UPEC compares two
copies of an SoC that differ only in a secret (see
[UPEC](https://arxiv.org/abs/2108.01979)). ct-verif builds the same
two-copy product for software (see
[ct-verif](https://www.usenix.org/conference/usenixsecurity16/technical-sessions/presentation/almeida)).
Clepsydra names the flow ruled out here a timing flow (see
[Clepsydra](https://par.nsf.gov/servlets/purl/10366189)). UPEC also
leaves the program free. Here the observer is the pads, each half clock,
and the premise is a rule that a tool checks on the program. XMOS's
timing analyser bounds the worst-case time between firmware endpoints (see
[XTA](https://www.xmos.com/download/XMOS-Timing-Analyzer-Whitepaper%281_1%29.pdf)).
The timing tool walks paths in a similar way but checks that their length
does not depend on data.

**What this does not cover.**

- **Wire and gate delays.** The proof is on the RTL, with ideal clock
  edges. The pads of the laid-out chip change after the clock-to-pad delay
  of each pin, which differs from pin to pin. Timed gate-level simulation
  and static timing (section 12) cover the netlist, but this proof says
  nothing about picoseconds and is not an equivalence proof of RTL to GDS.
- **Host SPI timing.** `pe_spi` is cut out. The theorem assumes the host's
  register accesses land on the same clocks in both runs. When an access
  lands depends on the SPI clock against the chip clock, and that is not
  modelled here (simulation covers `pe_spi`).
- **Input pins near a clock edge.** Inputs are sampled ideally. A level
  that changes too close to a clock edge can land a clock early or late
  in the synchronizer, which changes the decision values, and so falls
  under assumption 4, not under this proof.
- **The memories.** The latch RAMs for the instructions and packet RAM
  are cut. They are checked by simulation and gate-level simulation. Their
  contents do not matter here, because any instruction word and any RAM
  data is allowed.
- **`uo_out[7]`** (SPI MISO) is host read data by design and is not
  claimed. `ena` is tied high.
- ***Opp* is an upper bound.** It includes writes that data can cancel
  (a `skip`) or turn into no change (writing the value a pin already has),
  and every pin on a host `PIN_SET`/`PIN_CLR`. The theorem is about
  **when** a pad can change, not about its value. The values differ, by
  design.
- **Decisions on data.** Under theorem P, a data-dependent branch can
  change timing. The theorem says that is the only way. Theorem C is
  the case where no branch reads data.

### Latency: what host traffic and other engines cannot move (`formal/lat_reflex.sh`)

The proofs above compare two runs with the same host access pattern and
the same programs on all three engines. They show that data cannot add
a pin-change instant. They say nothing about whether host traffic or another engine can.
This proof answers that for one program, with an exact clock count.
[`formal/lat_reflex.v`](../formal/lat_reflex.v) is the whole statement.

**Setup.** One whole chip (`src/` unchanged, with the cuts of
`ni_pad.sh`). Engine 0 runs the shipped
[`sw/programs/reflex.pasm`](../sw/programs/reflex.pasm)
(`set pins, 0 / wait 0 pin 0 / set pins, 1 / wait 1 pin 0 / jmp loop`,
IN = pin 11, OUT = pin 9), configured by the real host script. After the
script, everything is free on every clock: the host bus (any write, read,
read commit or pre-read of any address with any data, one per clock), every
instruction word of engines 1 and 2 and any configuration the host gives
them, every input pin, the packet RAM's data, the MAC's and the line
decoders' outputs.

**Excluded host accesses:** engine 0's configuration (offsets 0-6 with
BANK = 0); a CTRL write that clears EN0, sets LOOPBACK or pulses RESTART0;
PIN_OUT, and PIN_SET/PIN_CLR with OUT's bit; in variant A, writes to the
program memory while IMEM_SEL[0] = 1. Engines 1 and 2 may run any program
that does not write OUT (their footprint, `ni_pad_lib.v`). STEP0 and
FLUSH0 with EN0 set, CTRL2, BANK, IMEM_SEL and everything else are allowed.

**Claim.** If engine 0 is at its `wait 0 pin 0`, IN was high at edges
k - 2 and k - 1 and is low at edge k, then OUT (the pad `uo_out[1]`):

| Variant | Extra freedom | OUT goes high | Input after edge k |
|---|---|---|---|
| A | none | exactly at edge k + 3, low before | free (a one-clock pulse is enough) |
| B | writes to engine 0's program memory (that keep the program words) | exactly at edge k + 3 + f, f = the writes landing between edge k and one clock before the edge | held low |
| D | CLKDIV = d, any d from 1 to 15 | exactly at the edge after the engine's second tick from edge k + 1, ticks every d + 1 clocks from the restart; within [k + 3 + d, k + 3 + 2d] | held low |

The pad's two rising-edge registers for OUT are shown to agree, so the
falling-edge (late) path never acts on OUT and the pad cannot change
mid-clock.

**Result** (yosys-smtbmc with Yices, depth 24): A, B and D hold by
k-induction (unbounded). Each has a cover that OUT rises after host
traffic. GitHub: formal-pads run 48342880770 on the lock commit (job `reflex`, about 2
minutes). Locally about 2.5 minutes for everything.

**Checks that must fail** (BMC from reset, the invariants left out so that
each counterexample is against the claim itself), all fail as they must:

| Check | Change | Why it must fail |
|---|---|---|
| `imem` | variant A with program writes to engine 0 allowed | a write freezes the engine for a clock: the edge moves to k + 4 |
| `step0` | a CTRL write may clear EN0 (single-step mode) | a disabled engine does not tick |
| `sync3` | a third synchroniser flip-flop in a copy of `pe_core.v` | the edge moves to k + 4 |
| `foot` | engine 1 may write OUT | the later writer wins the pin |

STEP0 on its own is not an exclusion: with EN0 set a step pulse does
nothing, and the proof allows it.

**What it does not cover.** One program and one pin pair. The general form
(any program: traffic outside the excluded class never moves an engine's
tick, PC or pin opportunities) is not proved; the proof does show that the
engine's ticks follow the divider exactly under all of that traffic, and the
tick logic reads no instruction. Clock-domain effects are outside the
model: the input is sampled ideally (a change close to an edge lands at
edge k or k + 1, which is inside the one-clock band), and pad and routing
delays are added by the timed gate-level run and the bench, below.

**Measured.**

| Where | IN falling to OUT rising | Band width | Under host traffic |
|---|---|---|---|
| RTL, asynchronous input (`test_reflex_latency_band`) | 60.05 to 79.98 ns | 19.93 ns | the same (traffic runs throughout) |
| Basys 3, 50 MHz, XIAO RP2040 at 5 ns samples ([board-probe.md](board-probe.md)) | 72.4 to 92.4 ns (fit; includes about 12.4 ns of pad, routing and wire delay) | 20.0 ± 0.3 ns | the same bins under `hammer` and `imem`; 8 of 20,000 `imem` edges one clock later (a program-memory write), none further |

Timed gate level on the lock RTL: [gl-timed 48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514), 178 of 178 chip tests at three corners (only the three long bit-error-rate tests are left out).

### A shipped program against its protocol's spec (`formal/prog/run.sh`)

The proofs above are about the hardware for every program. This one is
about one program on that hardware. [`uart_tx_spec.v`](../formal/prog/uart_tx_spec.v)
runs the shipped `uart_tx` words on the real engine RTL, after the same
configuration writes the host sends (generated from `sw/` by
[`gen.py`](../formal/prog/gen.py), so the proof cannot drift from the real
setup). The host then pushes bytes of **any value at any clock**, and an
independent checker requires the line to be exactly an 8N1 frame per byte,
in order:

- 8 ticks low, then each bit, LSB first, for exactly 8 ticks;
- high for at least 8 ticks of stop bit;
- no glitch, and no frame that nobody asked for;
- a waiting byte starts within 3 clocks.

It is a bounded proof: 110 clocks from reset, which is a complete frame of
every one of the 256 byte values pushed at any time in the first 15 clocks
after start, and every partial frame after that. A cover check confirms
that a whole frame is reached at clock 95 (so the assertions are not
vacuous). A checker that expects MSB first fails in 2 seconds. It takes
about 25 minutes and runs in the `formal-programs` CI job.

**Ethernet, to 10 ns.** [`eth_tx_spec.v`](../formal/prog/eth_tx_spec.v)
does the same for the shipped `eth_tx`. The host queues a frame of 18 bits
of any value: two FIFO words, so the refill in the middle of the frame is
covered. The checker then watches TD+/TD- **in every half clock**, as the
pads show them, so the `late` writes are modelled. It requires:

- the pair released until the frame;
- for each bit b, LSB first, exactly 50 ns of !b then 50 ns of b;
- TP_IDL positive for 250-375 ns, then released for good.

It passes for every data value (BMC, 135 clocks), and a cover check
reaches the end of the frame and its TP_IDL at clock 132. A checker whose
half-bits are 40 ns instead of 50 fails at once.

**Six more programs.** The same method now covers `ws2812`, `spi_master`,
`uart_rx`, `i2c_master`, `irda_tx` and `sent_rx`. Each spec in
[`formal/prog/`](../formal/prog) runs the shipped words on the real engine
RTL after the real host setup. Input pins go through the chip's 2-flop
synchronizer, as on silicon. Inputs marked ANY are free: the solver tries
every value, and every timing within the stated limits.

| Program | Proven (bounded, from reset) | Depth | Time | Cover step |
|---|---|---|---|---|
| `ws2812` | ANY 24-bit colour, G R B MSB first: each bit high exactly 3 ticks (0) or 6 ticks (1), period exactly 11 ticks, then low for good (the latch); the frame starts within 4 clocks | 310 | 2 min | 260 |
| `spi_master` | Mode 0 at CLKDIV 0, 1, 2 and 3. Two bytes of ANY value (at CLKDIV 0 pushed at ANY clocks). A device returns ANY two bytes and takes ANY time up to the documented 4(CLKDIV+1)-2 clocks after each SCK fall, with garbage on MISO until then. Proven: 8 SCK pulses per byte, high exactly 2 ticks, low exactly 2; MOSI right at every rise, set up at least 1 tick and held at least 2; the program never drives CS or a direction; every byte read is exactly the device's byte, in the FIFO within 2 ticks of its last fall | 90, 150, 215, 285 | 30 min, 16 s, 21 s, 34 s | 79, 142, 206, 270 |
| `uart_rx` | CLKDIV 3 (32 clocks a bit). A frame of ANY byte and ANY stop bit; every edge ANY clock within +-12 of nominal (37% of a bit, so any baud error up to 3.7% either way, plus jitter; this covers one frame, not frames sent back to back). A good frame gives exactly its byte and no error flag; a low stop bit raises flag 0 and gives no byte | 365 | 12.5 min | 343 (good and bad frame) |
| `i2c_master` | START, ANY byte, ACK or NAK from the target, STOP, at CLKDIV 0. The target releases ACK up to 3 clocks late and stretches SCL by ANY amount up to 3 clocks after each fall; a second run allows one stretch of up to 8 after every fall. Proven: idle until START; exactly 9 pulses; SDA never moves while SCL is high except START and STOP; the bits MSB first, then the ACK slot with SDA released; STOP, then idle for good. Timing in ticks: t_HD;STA >= 4, t_LOW >= 5, t_HIGH >= 3, t_SU;DAT >= 4, SDA moved only while SCL low and not on its fall, t_SU;STO >= 4. Never drives a line high; no bus error; the RX word is exactly {byte, ACK} | 185, 235 | 33 s, 24 min | 146 |
| `irda_tx` | Two bytes of ANY value, back to back: each a SIR frame, 16-tick slots, the start bit and each 0 lit for exactly 3/16, a 1 and the stop bit dark, exactly one stop bit between frames, no light otherwise | 345 | 1 min | 339 |
| `sent_rx` | ANY waveform on the line (pulses at least 2 clocks, falling edges at least 6 apart): one word per falling edge, in the FIFO within 7 clocks, and from the second on each word is exactly the time since the edge before, to the clock | 80 | 7 min | 50 |

Each proof has a cover check, which finds a run where the whole exchange
is completed and checked, so the assertions are not vacuous. At these
depths a cover over free inputs is slow, so the cover runs fix the inputs
to one concrete case (bytes A5 3C 81, the slowest device, the longest
stretch...) and start near the step where it completes. CLKDIV is 0 except
where stated; the engine's ticks are CLKDIV + 1 clocks apart for any
CLKDIV, proven in `formal/run.sh`.

[`formal/prog/sanity.sh`](../formal/prog/sanity.sh) plants a bug in each
program, or stretches a limit by one clock, and every one must fail. All
do:

- `ws2812`: the fixed high write one tick short, so a 0 is high for 2 ticks instead of 3 and a 1 for 5 instead of 6. Caught in 1 s.
- `spi_master`: the earlier program, which sampled on the rising edge. Caught
  in 1 s: it changes MOSI on the clock SCK falls.
- `spi_master`: a device one clock slower than 4(CLKDIV+1)-2 (CLKDIV 0).
  Caught in 44 s: a byte is read wrong. So the documented limit is exact.
- `uart_rx`: sampling 4 ticks early. Caught in 4 min (a good frame
  flagged as an error).
- `uart_rx`: edges +-13 clocks instead of +-12. Caught in 8 min (a wrong
  byte), so +-12 is the exact limit for this model.
- `i2c_master`: 8 clock pulses instead of 9 (the ACK slot forgotten).
  Caught in 8 s.
- `irda_tx`: a 4/16 pulse instead of 3/16. Caught in 1 s.
- `sent_rx`: waiting for a low level instead of a falling edge. Caught in
  2 s (a wrong interval).

Not done:

- `can_tx`. The program waits 11 idle bits (275 ticks) before it sends,
  and a frame is around 100 bits of 25 ticks. That is thousands of clocks,
  far beyond what this method can check. Bit stuffing and the CRC are done
  by the host (`sw/pemu/can.py`), not by the program.
- `dshot`. A frame is 16 bits of 83 ticks: 1,328 clocks, also too deep.
  Proving it would need an inductive proof (one bit at a time) rather
  than a bounded one.
- The `spi_master` path that holds SCK high while the RX FIFO is full is
  not reached: it needs five bytes unread.
- These are bounded proofs: they cover what fits in the depth (1-2 frames,
  1-2 bytes), not every possible run.

Run them with `formal/prog/run.sh` (about 3 hours, one solver), or name
the programs to run, for example `formal/prog/run.sh yices spi_master`.

On v5 the same eight proofs run on v5's engine (`formal/prog/*_spec.v`
adapted: the 9-bit fetch address, the instruction SRAM's address register
modelled, so each word arrives a clock after its address as on the chip,
no host IMEM writes, the extension bank off and the MAC idle).

### Gates equal RTL: sequential equivalence (`formal/gates_eq.sh`)

Run the following from the repository root with a recent OSS CAD Suite
(`yosys` and `yosys-abc`), Python 3 and Bash.

```sh
# Synthesize src/ into IHP cells, read back the emitted Verilog, and prove it.
formal/gates_eq.sh

# Prove the submitted netlist from a gds run's tt_submission artifact.
formal/gates_eq.sh tt_submission/tt_um_jeddfadhley_protocol_emu.v
```

The default downloads the typical 1.20 V, 25 °C Liberty file and checks its
SHA-256. For offline runs, set `LIBERTY` to the file or `PDK_ROOT` to the
directory containing `ihp-sg13cmos5l/`. The signed-off layout (gds run
48222617918, LibreLane 3.1.0rc1) records IHP revision
`e73adb4045731ddec21634146d536380057f6a26` in `tt_submission/pdk.json`. The SRAM files in `macro/` record their own vendoring
revision, `2bbec755`.

```text
ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
```

Supply the RTL revision used for the layout. The standalone synthesis uses
Yosys, Booth multiplication, `dfflibmap` and ABC. In both modes, the
reference is a separate elaboration of `src/*.v` with `SYNTHESIS` defined.
Yosys reads the standard cells' Boolean and sequential functions from Liberty.
The three 512×16 SRAMs and one 1024×16 SRAM use the port declarations in
`src/`. Each memory returns its own arbitrary 16-bit word to both designs.
The miter compares all 370 bits driven into the four SRAMs, including clocks,
write masks, delay selects and BIST tie-offs, plus all 24 chip output bits.

The SAT problem is a one-step induction over register state. Corresponding
flops start with the same arbitrary value. The checker verifies their clock
edges and compares their actual next values for every input and present state.
Any unmatched state bits vary independently, which can make the induction
fail even for equivalent implementations. For the MAC read tag, the RTL keeps
its binary encoding. A separate reset case starts both tag registers in
arbitrary states and checks their successors on a rising reset edge. The
inductive case checks all six binary/one-hot pairs, including legality of
the next code. The result covers both clock edges after synchronization.
RTL X outputs use Yosys refinement semantics. Delay and slack are covered
by the timing checks below.

Each run prints its private directory under `formal/build/`. Set
`GATES_EQ_BUILD` to choose a different parent directory. The script records the
netlist hash, tool version, wall time, solver transcript and state-point map
in `run.log`, `proof.log` and `points.tsv`. A failed SAT obligation also
produces `witness.json` and prints the differing points for that witness.
The **gates-eq** Actions workflow takes a `gds_run` input (empty means fresh
synthesis). Given a run, it downloads that run's `tt_submission` netlist,
fails unless `src/*.v` equals the RTL at the run's recorded commit, proves the
netlist, then repeats the proof with a planted fault (below) and fails unless
that proof fails at the planted point. It uploads the evidence. [Local script](../formal/gates_eq.sh) · [Workflow](../.github/workflows/gates-eq.yaml)

Results for the RTL of layout commit
`f9978367981e172830934d767d2355944b790396` (gds run 48222617918). Wall time
includes netlist preparation and proof with Liberty already available. The
synthesis row also includes mapping. Standard cells exclude fill and decap
cells and include 111 antenna diodes.

| Netlist | Where | Yosys | Standard cells | Wall time | ABC time | Result | Netlist SHA-256 |
| --- | --- | --- | ---: | ---: | ---: | --- | --- |
| Submitted, gds run 48222617918 | gates-eq run 48275250401 | 0.71+218 | 40,545 | 42.645 s | 1.68 s | PASS | `3b48a100495b9ddb9ee9623daf3d728aac296d7be62f4822450e010e3ab6732b` |
| Lock commit, gds run 48342849016 (same netlist) | gates-eq run 48392034294 | | 40,545 | | | PASS | same |
| Submitted, gds run 48222617918 | local | 0.69+post | 40,545 | 47.023 s | 1.75 s | PASS | same |
| Fresh Yosys synthesis | local | 0.69+post | 24,824 | 52.750 s | 1.76 s | PASS | `beace5ab1d11e7eda0086a7e022a325e389c2fdc1802589549c24f5fad7522f0` |

Each check proved all 2,813 bit comparisons, with zero unmatched state bits.
These comprised 394 chip/SRAM interface bits (24 chip outputs, 370 SRAM
inputs), 2,412 ordinary flop updates (2,394 rising and 18 falling), and seven
read-tag checks. The submitted netlist contains 2,430 flip-flops and four
SRAMs. The submitted netlist is the `tt_um_jeddfadhley_protocol_emu.v` file in
the run's `tt_submission` artifact, as listed in its `commit_id.json`.

As a negative control, a copy of the submitted netlist tied the first
instruction SRAM's `A_DLY` low (`.A_DLY(net20984)` to `.A_DLY(1'b0)`). The
RTL drives it high. In gates-eq run 48275250401 the check exited 1 in
50.987 s and the SAT witness identified exactly one differing point,
`u_core.u_imem0.g512.sram.A_DLY`.

## 4. Judged by code we did not write (`sw/pemu/independent.py`)

Every check above uses device models and decoders written by us, so a
misunderstanding of a protocol could appear on both sides and pass. This
check removes that. [`sigrok`](https://sigrok.org), the open-source
logic-analyser project, maintains protocol decoders written by other
people from the protocols' specifications. `pemu.independent` runs 28
existing scenarios unchanged, records every pin on every clock, and gives
the trace to sigrok's decoder for that protocol (unmodified, from a pinned
commit). The decoded values must equal what the scenario sent or received,
with no warnings.

**All 28 pass**:

- UART both ways, SPI host and device, SD card commands, I2C
- CAN transmit and receive (including the chip's own acknowledgements),
  1-Wire, NEC infrared, WS2812
- USB low speed both ways (CRC5/CRC16 checked by sigrok), DALI, Wiegand,
  JTAG, MDIO, I2S, SWD, PS/2
- the USB low-speed device enumerating: sigrok's `usb_request` decoder
  rebuilds every control transfer, the STALLed request and both bus resets
  from the pins ([usb-device.md](usb-device.md))
- DHT22, DMX512, LIN, S.BUS, MIDI, the rotary encoder

The checks are not vacuous: corrupting one 30-clock slice of a trace was
caught by the CAN (CRC-15), UART and MDIO checks.

Notes:

- sigrok's command-line tool would not build on our Mac, so
  [`sw/pemu/sigrok.py`](../sw/pemu/sigrok.py) provides the decoder API
  (`wait()` and its conditions, `put()`, stacking). It follows
  libsigrokdecode's C source.
- That stand-in is itself judged by the real thing on **every CI test
  run**: the test workflow calls
  [`sigrok.yaml`](../.github/workflows/sigrok.yaml), which writes every
  decoder run of these checks as a sigrok session file (`.sr`) and runs the
  unmodified sigrok-cli on it, once as Ubuntu's package with the decoders
  of the pinned commit and once built from source (libsigrokdecode at the
  pinned commit, sigrok-cli 0.7.2; the build is cached). Every annotation
  (start sample, end sample, decoder, class, text) must be identical to
  the stand-in's, or the run fails. The same workflow can be started by
  hand (`gh workflow run sigrok.yaml`).
- **Timing.** Every trace is one sample per clock and is handed to sigrok
  as 50 MHz samples, the chip's real clock. Eight decoders have real-world
  timing built in (1-Wire, NEC, WS2812, DALI, DHT22, DMX512, Wiegand,
  S.BUS). Each of them is checked with the scenario running at the real
  protocol speed, the CLKDIV a 50 MHz chip would use, so sigrok judges
  real-speed signals at the true sample rate:

  | Decoder | CLKDIV | Real-speed timing | Where |
  |---|---|---|---|
  | WS2812 | 5 | 1.32 us bits, 360 / 720 ns highs | every run |
  | DHT22 (`am230x`) | 49 | 1 us ticks | every run |
  | DMX512 | 24 | 4 us bits (250 kbaud) | every run |
  | 1-Wire | 49 | 1 us ticks | sigrok workflow |
  | S.BUS | 49 | 10 us bits (100 kbaud) | sigrok workflow |
  | Wiegand | 49 | 1 us ticks | sigrok workflow |
  | DALI | 1301 | Te = 416.64 us (spec 416.67) | sigrok workflow |
  | NEC | 3514 | unit = 562.4 us (spec 562.5) | sigrok workflow |

  The last five take from about 10 seconds to 3 minutes each on the model
  at real speed (NEC is 22 million clocks), so the 28 checks above also
  keep a fast variant of each: the scenario runs 10 to 880 times faster
  and the decoder is given a matching "fake" sample rate (the same
  signal, uniformly sped up, relabelled). The fast variants run in the
  model tests on every push; the real-speed variants run in the sigrok
  workflow (stand-in and sigrok-cli both) on every CI test run, and
  locally with `--timing real`. WS2812 cannot hit 800 kbit/s exactly at
  50 MHz. At CLKDIV 5 the shipped 11-tick bit is 1.32 us (758 kbit/s) with
  low times of 960 and 600 ns, inside the WS2812B-V5 datasheet limits and
  well inside what sigrok's decoder accepts. (The 10-tick, 833 kbit/s
  waveform shipped until 10 Dec had a 480 ns low and fails V5.)
- The other 20 checks need no fake sample rate. SPI, SD commands, I2C,
  JTAG, MDIO, I2S, SWD, PS/2 and the encoder are clocked or edge-driven:
  sigrok follows the clock line and has no absolute timing to check. USB
  low speed (both sniffer checks and the device) and CAN run at their real
  rates (1.5 Mbit/s, 1 Mbit/s). The device check also has a variant with
  Linux's own waits (10 ms resets, 10 ms after SET_ADDRESS), run in the
  sigrok workflow. UART,
  LIN and MIDI run faster than their usual rates (UART and MIDI at
  1.5625 Mbaud, LIN at 781 kbaud), and the decoder is told that baud rate,
  so the samples are still true 50 MHz samples; LIN and MIDI's own
  decoders read bytes from the UART layer and check no timing of their own.
- Where a decoder does not check something (CAN's CRC, 1-Wire's CRC), the
  check adds that from the specification.
- sigrok warns that CAN ID 0x7FF, used in two scenarios, was not allowed by
  Bosch CAN 2.0A. That warning is the only one accepted.

Run: `cd sw && python3 -m pemu.independent` (the 28 checks, about 90 seconds),
`python3 -m pemu.independent --timing real` (the six real-speed variants,
about 10 minutes), and for sigrok-cli
`python3 -m pemu.sigrok_cli export-independent --timing all OUT` then
`python3 -m pemu.sigrok_cli compare OUT/manifest.json`.

**The real sigrok-cli must agree on every decoder run, or the workflow
fails.** There are 36: 30 from the 28 checks and 6 from the real-speed
variants (counted from a local export on 15 Dec). All 8 decoders with
real-world timing are checked at real speed: 3 on every test run, the other
5 in the sigrok workflow. The sixth real-speed variant is the USB device
with Linux's own waits.

### Opening a run in PulseView (`sw/pemu/export_pulseview.py`)

Any of these runs can be opened in [PulseView](https://sigrok.org/wiki/PulseView),
sigrok's viewer, with sigrok's decoders already set up. The exporter writes
three files with one base name: a VCD, a sigrok session file (`.sr`) and a
PulseView session setup (`.pvs`). The `.pvs` names the channels and stacks
the decoders with the options the check uses (for UART, the program's baud
rate). PulseView loads `NAME.pvs` by itself when it opens `NAME.sr` or
`NAME.vcd` from the same folder (PulseView 0.4.2, `pv/session.cpp`,
`Session::load_file`).

```
cd sw
python3 -m pemu.export_pulseview list                 # checks and scenarios
python3 -m pemu.export_pulseview check uart_tx OUT    # run on the model, write OUT/uart_tx.*
pulseview OUT/uart_tx.sr                              # or: pulseview -I vcd OUT/uart_tx.vcd
```

`check NAME` runs one of the checks above on the cycle-exact model, and its
own assertions must pass first. One example per base protocol:

| Protocol | Command | Decoders in the `.pvs` |
|---|---|---|
| UART | `check uart_tx OUT` | `uart`, TX at 1,562,500 baud ("Hi Chronium\r\n") |
| SPI | `check spi_host OUT` | `spi`, mode 0 (JEDEC ID read: 9F / FF EF 40 18) |
| I2C | `check i2c OUT` | `i2c` (write, repeated-start read, NACK) |
| 1-Wire | `check 1_wire_real OUT` | `onewire_link` > `onewire_network`, real speed (`check 1_wire` is the time-scaled variant) |
| JTAG | `check jtag OUT` | `jtag` |
| MDIO | `check mdio OUT` | `mdio` |
| USB low speed | `check usb_ls_tx OUT` | `usb_signalling` > `usb_packet` |

Other sources:

- **Any scenario**, with decoders given in sigrok-cli's `-P` syntax (pins by
  name, uio0-7, uo0-7, ui0-7):
  `python3 -m pemu.export_pulseview scenario uart_tx OUT -P uart:tx=uo4:baudrate=1562500`.
- **The RTL.** `cd test && make FST=-vcd COCOTB_TEST_FILTER='test_uart_tx$'`
  makes Icarus write VCD into `tb.fst`, despite the name. Then run
  `python3 -m pemu.export_pulseview rtl ../test/tb.fst OUT -P uart:tx=uo4:baudrate=1562500`.
  The exporter samples the pins at every rising edge of `tb.clk`. The test
  workflow does this on every run and checks that sigrok decodes
  "Hi Chronium\r\n" from the RTL waveform.
- **Edges the chip recorded.** The chip can record edges: 20 ns stamps
  (TIME at CLKDIV 0 and 50 MHz, `edge_stamp.pasm`), about 1,000 edges (the
  1,024-word packet RAM through DMA, [isa.md](isa.md) section 3a), and 3
  channels (one per engine, sharing that RAM). `stamps` turns the words of
  `edge_stamp`, `edge_stamp_min`, `edge_stamp_any_min` or `record` (one file
  per engine) into a VCD and `.pvs`:
  `python3 -m pemu.export_pulseview stamps OUT words.txt --program record --names rx -P uart:rx=rx:baudrate=1000000`.
  The `edge_stamp` programs stamp a rising edge first, so the line must
  start low. For a line that idles high, use `record`, or use
  `edge_stamp_any_min` with `--level0 1`.

**The 16-bit TIME wrap.** TIME counts engine ticks modulo 65,536, which is
1.31 ms at CLKDIV 0. The words therefore give every gap between edges
only modulo 65,536 ticks. The converter assumes that no gap reached 65,536
ticks. Nothing in the words can show that one did, and it says so in the
VCD's `$comment` and in its output. Two cases are flagged:

- A repeated stamp is taken as exactly 65,536 ticks.
- A gap shorter than the program's minimum edge spacing could be a wrap or
  a missed edge.

For signals with longer pauses, record with a larger CLKDIV.
`test_record_time_wrap_is_hidden_honestly` shows both sides. A 70,000-clock
pause between two UART bytes at CLKDIV 0 still decodes to the right bytes,
but the second byte is placed 65,536 ticks early. At CLKDIV 1 the time is
right.

Checked by `sw/tests/test_export_pulseview.py`:

- the exported VCD, read back and decoded with sigrok's decoders, gives the
  same annotations as the check asserted, for the 7 base protocols above;
- the `.sr` holds the same samples;
- the `.pvs` parses, and its decoders, option values (decoded back from
  their stored bytes) and channel assignments match the check's;
- edges recorded on the model by `edge_stamp`, `edge_stamp_any_min` and
  `record` decode to the bytes sent.

In the sigrok workflow, the same tests also run the real sigrok-cli on
every VCD through libsigrok's own VCD input, and it must give the same
bytes. PulseView itself is not run in CI because it has no headless mode.
The `.pvs` layout follows PulseView 0.4.2's source (`pv/session.cpp`,
`pv/data/decodesignal.cpp`, `pv/globalsettings.cpp`).

## 5. Outside tests written from the spec alone (`sealed/`)

Claude wrote both the chip and its tests, so they could share blind spots.
To check that, OpenAI's ChatGPT agent wrote tests from the public spec
only, without seeing our code or tests ([sealed/README.md](../sealed/README.md)).
We ran them unmodified on the model and the RTL.

- **Round 1 (blind):** 60 tests. **Round 1b (guided):** 120 tests aimed at
  eight coverage areas we named, never at the mutants.
- **On v4 (the revision they were written for), all 180 pass on the RTL.**
  On the model, 178 pass and 2 skip (they drive raw SPI, which only the RTL
  has).
- **On v5, unchanged (2026-12-07, locally; not a CI job): 164 of 180 pass
  on the RTL** (round 1: 56/60, round 1b: 108/120). The model passed 162, failed the same 16 and skipped two raw-SPI tests.
  Each of the 16 is a documented v5 difference from v4, not a bug: 11 stream
  the host's RAM pointer across word 127, which v5 no longer wraps
  (`RAM_ADDR` is 10 bits), 2 pin a same-clock write-1 clear that v5 lets a
  new event win, 2 pin the DMA/host arbitration at the read's load clock
  (v5's SRAM reads one clock earlier) and 1 reads `VERSION` = 4. Per-test
  triage: [`round1-on-v5-triage.md`](../sealed/results/round1-on-v5-triage.md),
  [`round1b-on-v5-triage.md`](../sealed/results/round1b-on-v5-triage.md).
  The harness needed v5's extra source files and the SPI pre-read clock on
  its model backend; no test was edited.
- **Their strength** against the 59 hand-written mutants of the previous
  revision (section 7):
  round 1 kills 43, round 1b kills 46, and together they kill 56 of 59.
  The 3 left need same-clock collisions or corner cases.
- **Spec clarified:** the agent's questions found 14 unclear places. Each
  true behaviour was confirmed on the model and the RTL and pinned by
  tests ([`sw/tests/test_spec_clarifications.py`](../sw/tests/test_spec_clarifications.py)); [isa.md](isa.md) now states each one in its section.

Results and the received files, with fingerprints: [`sealed/results/`](../sealed/results/).

## 6. Shortest programs: the superoptimiser (`tools/superopt/`)

The checks above ask whether a program is right. This one asks whether it
could be shorter, and lets a solver write the shorter one. It is also a
second, separately written statement of the engine's semantics (by the same
author as the model): a formula, not a simulator.

**How it works.** [`engine.py`](../tools/superopt/engine.py) turns one
engine into a z3 formula, tick by tick, with every instruction word of a
k-word program and every configuration field (pin bases, shift
directions, autopush and thresholds, wrap points, initial X, Y and CRC)
left unknown. A spec ([`specs.py`](../tools/superopt/specs.py)) states what
the pin waveform or the received words must be. The search is
counterexample-guided ([`superopt.py`](../tools/superopt/superopt.py)):

1. **Synthesise:** ask the solver for k words and a configuration that meet
   the spec on a few concrete test cases.
2. **Check:** fix that program and ask the solver for *any* case in the
   spec's symbolic families on which it fails: every pair of 16-bit words
   at every listed push time, every input waveform of 48-54 ticks with the
   allowed edge spacing. A failure becomes a new test case; go back to 1.
3. **Long run:** a survivor also runs for 1.1 million ticks on the Python
   model beside the shipped program. This step exists because the solver
   found a 4-word WS2812 driver that used Y = 32768 as a hidden counter and
   went wrong after 32,768 one-bits, which no short check could see.

If step 1 has no solution, no k-word program exists. That is the
minimality result, and it is exhaustive, but only over the searched
instruction subset (no event flags, `wake`, wait timeouts or writes to PC;
CLKDIV fixed) and the spec as written.
Hard cases can be cut into cubes
([`cube_search.py`](../tools/superopt/cube_search.py)): fix the opcode of
every word, run the same search on each piece, and split any piece that
runs too long. If every piece has no solution, the whole space has none
([`cube_merge.py`](../tools/superopt/cube_merge.py) checks that the pieces
cover it). This is how the WS2812 result was checked a second time with a
different solver.

**Is the formula the chip?** The minimality results rest on `engine.py`
matching the engine. [`check_encoding.py`](../tools/superopt/check_encoding.py)
compares it with the Python model, tick by tick, on 1,500 uniformly random
programs and 600 programs aimed at the risky corners (edge and pin waits,
`in time` with autopush, `skip` before a wait, TIME near its wrap): all
agree.

**Results** ([`RESULTS.txt`](../tools/superopt/RESULTS.txt) has every
command, output and run time):

| Program | Shipped | Now | Shorter shown impossible? | How the new one was made |
|---|---:|---:|---|---|
| WS2812 LED driver | 4 | 4 | for the waveform shipped until 9 Dec (10-tick bits, highs of 2 and 7 ticks): no 3-word program gives it exactly (yices, and again with z3 over 343 opcode cubes). Not searched again for the current 11-tick waveform | - |
| WS2812, looser timing | - | 3 | yes: no 2-word program (yices) | solver, under an *assumed* LED tolerance window (not from a datasheet); checked on the model only |
| Edge timestamper | 4 | **3** ([`edge_stamp_min`](../sw/programs/edge_stamp_min.pasm)) | yes: no 2-word program | solver |
| Edge timestamper, may stamp a first falling edge | - | 2 ([`edge_stamp_any_min`](../sw/programs/edge_stamp_any_min.pasm)) | yes: no 1-word program | solver |
| SENT interval timer | 5 | 5 | not shown: 4-word search stopped at a 90-minute cap | - |
| UART transmit | 6 | **5** ([`uart_tx_min`](../sw/programs/uart_tx_min.pasm)) | not shown (searches stopped at a 90-minute cap) | by hand, then tool-checked |
| IrDA transmit | 8 | **7** ([`irda_tx_min`](../sw/programs/irda_tx_min.pasm)) | not shown (6-word search stopped at a 90-minute cap) | by hand, then tool-checked |

The solver's edge-timestamp trick: after the first rising edge every edge
is the opposite of the last, so one `wait any edge` replaces the shipped
rising/falling pair. It gives the same words as the shipped program for
clean signals (edges at least 3 ticks apart, FIFO drained). After a 1-2
tick glitch, though, its rising/falling parity can flip for good, where
the shipped program re-synchronises; so it is not an unconditional
replacement. The UART and IrDA programs count bits with the shift
register's own counter (`jmp !osre` with `PULL_THRESH`) instead of X, which
also saves the counter's reload. They were derived by hand while building
the tool; the solver's own searches at those sizes did not finish.

**What has and has not been shown.** Every new program passed the bounded
solver check, 42 replays on the model, the million-tick run beside the
shipped program, and the project's existing scenarios for its protocol with
the program swapped in. `uart_tx_min` also passes the same RTL proof as the
shipped `uart_tx` ([`formal/superopt/run.sh`](../formal/superopt/run.sh)):
every byte value, pushed at any time, gives the exact UART waveform for 110
clocks from reset, and its cover check reaches a complete frame at step 95,
so the proof is not vacuous. Like the shipped proof it is bounded, not
inductive. The others have no proof on the RTL. The shipped
programs are unchanged; the shorter ones are in `sw/programs/*_min.pasm`.

## 7. Mutation testing (`test/mutate.py`)

Mutation testing asks whether the tests would notice a bug. Two campaigns
run on GitHub ([`mutation.yaml`](../.github/workflows/mutation.yaml), 20
shards, run 47550608043): bugs written by hand, and bugs chosen by a tool.

**Current count.** `test/mutate.py` now plants **81** hand-written bugs
(`MUTATIONS`, `test/mutate.py:41`). The `mutation` job of `test.yaml` runs all of
them in 10 shards on every push. Run 48095596324 on `3c950a6` killed
81/81. The matrix and the numbers below are from the 59-bug set, measured
on the previous revision (run 47550608043).

### Hand-written bugs on the previous revision: 59/59 caught

The script plants 59 realistic bugs, one at a time, and reruns the relevant tests. The
bugs include an off-by-one in a threshold, a missing decrement, a wrong CRC
tap, a missing synchronizer stage, broken engine priority, and an SPI pop on
the wrong clock edge (25 in all), plus 13 for v2: DMA priority and
address bugs, a ring buffer that runs out, RAM port bugs, a differential pin
that is not inverted, an any-edge wait compared with the wrong level; 7 for
the timing work (late pins that are not late, a mis-wired STEP pulse, a
fetch address that misses a restart...); and three for v3 (a TX transfer that takes the packet RAM's read port while the host
is reading, a latch-memory word that opens half a clock early, and a
packet RAM read that misses a write still waiting to be stored); and 12
for v4 (x<y computed as x<=y, negation ignored, the wrong flag tested, a
skip that never cancels or a cancelled instruction that still runs, a wake
that never wakes or stays armed, add that overwrites, an ignored reset
strap...). **All 59 are caught.** Each mutant is run against every check
(co-simulation, the chip tests over SPI, and the formal proofs that read
the mutated file), and the matrix of which check catches which bug is in
[`test/MUTATION_MATRIX_RESULTS.md`](../test/MUTATION_MATRIX_RESULTS.md):
co-simulation catches 56, the chip tests 42, and 3 (all in the SPI
interface) only the chip tests.

This page used to say "60/60". That was wrong. The old script listed one
mutant twice, and three SPI mutants never ran: an unquoted `a|b|c` test
filter became a shell pipeline, and a missing results file counted as
caught. Both defects are fixed (`1279d70`), and build failures, skips and
crashes no longer count as caught.

These bugs were written by the people who wrote the tests, so the score
says how well the checks cover the bugs we thought of.

The first v4 run caught 58: `x<y` computed as `x<=y` survived, because
random X and Y are almost never equal. A directed co-simulation program
that compares X and Y at equality and one apart now catches it.

One latch-memory bug cannot be caught this way: closing a word on the
rising edge instead of the falling edge. In a zero-delay simulation the
latch closes and the next data arrives at the same instant and the
simulator resolves it correctly, so every test passes. On silicon it would
be a race. The design avoids it by construction (the latches close half a
clock before the data can change), and the layout flow's timing checks
cover the rest.

The first run caught 24. The survivor, a PUSH `iffull` off by one, led to the
directed threshold sweep in section 2. For v2, the first run caught 10 of
the 12 bugs planted at the time. The survivors (an any-edge wait compared with the polarity bit, and a
differential pin whose direction was not mirrored) led to the directed
feature programs.

### Automated mutation (bugs chosen by a tool)

Yosys `mutate` sampled 300 single-bit netlist mutations (seed 20261205,
N = 300, Yosys 0.70+286, all fixed before the first run;
[`test/mutate_auto.py`](../test/mutate_auto.py), GitHub run 47550608043).
**271/300 (90.3%) were killed**, with no build errors.

All 29 survivors were classified
([`test/MUTATION_AUTO_RESULTS.md`](../test/MUTATION_AUTO_RESULTS.md)):

- **21 equivalent:** 17 proven by Yosys equivalence checks, 1 with the
  submodules black-boxed, 1 that changes only a formal assertion, and 2 by
  written argument.
- **8 real test gaps:** 4 in SPI (an SCK period other than 8 clocks, a
  register change during a read's first SCK-low phase, burst reads with
  address bit 4 set) and 4 rare corner values.

Five new chip tests kill all eight: **279/300 (93.0%) after adding 5
tests**, and every non-equivalent mutant is killed. The pre-declared
271/300 remains the blind score. Rerun on the lock commit after those
tests, the same seed gives 282 of 300
([verification.md](verification.md), section 4a).

## 8. Memories at power-up: random and X test mode

**Claim.** Nothing in the chip, the firmware or the host code depends on the
SRAMs starting at zero. Real SRAM powers up holding arbitrary words, and
every earlier result (all v5 tests) cleared the memories at reset.

**The test mode.** `PEMU_MEMINIT` picks what the memories hold at every
reset; without it nothing changes (zero, as before):

- `random:<seed>`: seeded random words in every SRAM word and in the SRAM's
  output register, different at each reset (`test/rtl_bench.py`
  `fill_srams`, RTL and gate level; the Python model, `power_up_words` in
  `sw/pemu/model.py`). The co-simulation fills RTL and model with the same
  words (`power_up` in `test/test_cosim.py`), so they are still compared
  every clock, from arbitrary contents.
- `x`: every word X (Icarus RTL and gate level), so any read of a word
  nobody wrote shows as X wherever it goes, and the bench stops on any X on
  a pin or in a word the host reads.
- The simulation model itself also takes `+pemu_meminit=<seed>` (same words
  on Icarus and Verilator: the generator is written out in
  `src/pe_sram.v`) and `+pemu_meminit_x`, for runs outside cocotb. The chip
  build (macros), the FPGA build and the formal model are untouched.

**Results.** Final runs on v5 with every branch merged (stages 2-5: CRC-32,
MAC and recogniser, third engine, line decoding; `55d9db2` + this branch):

| Run | Fill (seed) | Result |
|---|---|---|
| Python model tests (`sw/tests`, all 80 recogniser vectors) | random 3 | 713/713 |
| Lockstep co-simulation: 150 random seeds x 3,000 clocks, directed, features, race, line decoding, recogniser (lockstep, vectors, end to end) | random 3; random 4 (seeds 2000-2149) | 8/8 each |
| Chip tests over SPI (RTL) | random 3 | 147/147 |
| Chip tests over SPI (RTL) | X | 147/147 |
| Gate level, routed netlist of run 47584410527 (`50696fa`, stage 1, the latest official layout) | X | 135/135 (its own tests) |

Earlier the same day, on v5 with stages 3 and 4 only (`77c38a0`): model
644/644 (random 1 and 2), lockstep 6/6 (random 1, 2 and zero; the zero run
takes the same simulated time as before), chip 137/137 (random 1), 138/138
(random 2 and X). Each random run starts every reset from new contents, so a
chip run covers about 150 different power-ups.

New test `test_power_up_quiet` (chip level): with the memories arbitrary
and no host writes, every readable register of both banks reads its reset
value over SPI; under X fill this shows the disabled engines' fetches of
unwritten words leak into no register. Rule written as v5 clarification 21
in `docs/isa.md`: the host writes every instruction word an engine can
reach before enabling it, and every RAM word a TX DMA, the MAC or a
`RAM_DATA` read will use.

**What it found.** No chip bug and no firmware or host bug: no program, host
driver or recogniser phase reads a memory word before writing it. Three
test-bench problems, fixed without loosening any check:

1. The chip bench converted all of `uo_out` to a number every clock,
   including MISO. After a `RAM_DATA` burst the SPI slave reads one word
   ahead; under X fill that word is X and shows on MISO after the host's
   last bit (also seen in the 2026-12-06 review). Silicon puts a bit of that
   word there, which the host ignores. The bench now checks the pins every
   clock and MISO whenever the host samples it.
2. `test_playground.py` compared `pemu.js` (memories at zero) with a Python
   model started random. Both now start from zero memories in that check.
3. The recogniser co-simulation tests reset the core themselves and relied
   on `tb_core.v` clearing the SRAMs; they now call `power_up`, and their
   reference model run starts from the same words.

No RTL change: `src/pe_sram.v` changes only in its simulation branch.
**CI:** `test.yaml` job `meminit` runs the model tests, the lockstep and the
chip tests with `random:<run number>` and the chip tests with X, on every
push. Reproduce a failure with the seed it prints.

## 9. Checks added with each v5 block

Written as each block was merged. Test counts in this section are the
counts at that time; the current suite is 179 chip tests run by default (180 with the VGA frame).

### v5 stage 1: SRAM macros (branch `v5`)

The latch memories became IHP SRAM macros (two 512x16, one 1024x16;
`src/pe_sram.v`, `macro/`). What changed in the checks, and why:

- **Spec changes** (docs/isa.md, marked v5): memory contents are undefined at
  power-up; a host write to an enabled engine's instruction memory stops it
  for one clock (the write takes the SRAM's only port); a TX DMA word lands a
  clock after its read; host `RAM_DATA` reads use a pre-read the SPI slave
  issues one system clock earlier. Engines run every v4 program clock for
  clock as before.
- **Model and co-simulation**: `sw/pemu/model.py` (and the playground's
  `pemu.js`, checked against it) model the freeze, the TX in-flight word,
  the port priority (host, DMA0, DMA1) and the RAM's output register. The
  lockstep now issues a pre-read before every load (plus a few with no load)
  and compares `RAM_DATA` on every clock. Coverage adds `freeze` and
  `pre_ram`. All three lockstep tests pass.
- **Testbench SRAM clear**: v4 relied on reset clearing the memories. The
  testbenches now clear them at reset instead (`clear_srams` in
  `test/rtl_bench.py` and `test/test_cosim.py`), in the RTL model or, at gate
  level, inside the macros' IHP model (found by walking the netlist's
  escaped instance names). All 134 chip tests pass on RTL; a local gate-level
  run on a Yosys netlist passed the register, FIFO, strap and UART tests.
- **Formal**: the engine proves the fetch address the SRAM registered is
  ORIGIN + PC (a ghost copy of its address register) and that a frozen
  engine does not tick (the divider holds, so a freeze stretches one tick
  gap by a clock). `pe_dma` proves one RAM access per clock, host first, a TX
  word landing exactly a clock after its read, and no TX FIFO overflow with
  the in-flight word counted. New `pe_core` check (abstract SRAM tracking one
  word): every executed instruction is the word at the fetched address, and
  freezes never coincide with RESTART or STEP. The timing non-interference
  proofs take `freeze` as an input; the sanity run has a tenth mutation
  (different freezes in the two copies) and still finds every counterexample.
- **Mutations**: latch-memory mutations replaced by SRAM ones (room test
  without the in-flight word, DMA during a pre-read, no freeze, divider
  running through a freeze, pre-read a clock late, host pre-read at the DMA
  address, next fetch ignoring jumps).
- **Layout**: macros along the bottom edge, pins up (FS), x = 12 + 67.44 k
  (k = 0, 11, 20), y = 40, with tt_um_loom's stripe alignment and pdngen
  wrapper. Two first-run failures: rows right of the third macro reached only
  a stripe pair that does not fit the core (moved one pitch left), and since
  the flow moved to LibreLane 3.1.0.dev8 PSM reports a false short where each
  POWER stripe crosses the macro's LEF Metal4 OBS band (no Metal4 there in
  the GDS, checked with gdstk), so the grid check reports instead of failing
  and LVS/precheck carry the connectivity check.
- **Local synthesis** (Yosys, IHP cmos5l typical library): 11,663 standard
  cells, 156,500 µm² (v4: 20,400 cells, 347,000 µm²), plus 170,300 µm² of
  macros.

### v5 stage 4: third engine (branch `v5-b`)

Engine 2 with its own 512x16 instruction SRAM (`u_imem2`, x = 416.64, k = 6,
FS) and DMA channel 2, reached through `BANK.ENG`; `CTRL2` (0x79);
`CTRL[10]` restarts it with engines 0/1; `IMEM_SEL[2]`; `FEATURES` = 0x0018.
`pe_engine.v` is untouched.

- **RTL**: `pe_dma` is parameterised (`N` channels, priority 0 > 1 > 2,
  2-bit select, channel state exported as `chs`). The pin/flag merge is a
  tree: engines 0 and 1 combine, then with engine 2, and only the result
  meets the register (engine 2's write passes two multiplexer levels).
- **Model and playground**: `Core(engines=3)` (2 still models a two-engine
  build); `pemu.js` mirrors it and the node comparison drives all three
  engines, `BANK` and `CTRL2`. Host helpers set `BANK` around engine-2
  accesses and start engine 2 from its restarted state (CTRL restarts all
  engines, then CTRL2 enables engine 2).
- **Lockstep**: engine 2 runs its own program (or 0's/1's) in every random
  seed, with channel 2 and random BANK/CTRL2/IMEM_SEL traffic; coverage adds
  `dma2_tx`, `dma2_rx`, `freeze2`, `eng2_ticks`. 40 seeds x 3,000 clocks,
  directed and feature tests pass.
- **Scenarios** (model and RTL, `sw/pemu/scenarios_s4.py`):
  `three_protocols` (UART TX on engine 0, SPI master on engine 1, a
  12-LED WS2812 strip on engine 2 fed by DMA channel 2 from RAM word 600,
  all running at once, each checked bit for bit, WS2812 timing to the clock)
  and `music_three_voices` (main's `tone_program(v)` on all three engines,
  voice 2 on uio[5], every half wave checked to the tick). All 136 chip
  tests pass on RTL.
- **Formal**: `run.sh` adds the fetch-address and freeze properties for
  engine 2 and proves `pe_dma` for three channels. `ni_timing.v` (per engine)
  is unchanged and passes with its 12 sanity mutations. The pad-level proof
  is ported from main (`formal/ni_pad*.sh/v`, `ni_pins.v`, `ni_uart.v`,
  `ni_xh_equiv.v`) and extended: SRAM read data cut, three engines, `bus_pre`,
  `PAGE` treated as a control decision, CTRL2/BANK/IMEM_SEL part of the
  configuration, the UART harness models the SRAM's address register.
  Theorem P (BMC 8 + k-induction 8 half clocks), theorem C, the pins lemma,
  the footprint lemma, the half-clock model check and the UART proof pass;
  `ni_pad_sanity.sh` had 44 mutations at that stage (48 now; 9 new then: engine 2's pin, late and enable
  writes, IMEM_SEL, BANK, CTRL2, PAGE, engine 2's decisions and footprint),
  all caught.
- **Mutations** (`test/mutate.py`): 8 new (engine 2 priority, flag tree,
  CTRL[10], absent engine 3 block, channel 2 registers, engine 2 freeze,
  channel 2 RX word); all 28 core/DMA mutations killed.
- **Quick layout** (gds-quick run 47570854540, commit `2becf8ba`, stops at
  `OpenROAD.STAMidPNR-3`, after global routing; flow 60 min): 4 macros
  placed and PDN connected; 30,179 standard cells; utilisation 0.482 (all) /
  0.370 (standard cells); instance area 582,366 µm²; setup slack typical
  +3.604 ns, slow +5.227 ns, fast +5.513 ns (no violating paths); hold:
  typical +0.261 ns, fast -0.426 ns and slow -0.580 ns before the
  post-route hold repair the quick run skips; 5 max-slew violations at the
  typical corner (to be identified on the full run), 0 cap, 0 antenna;
  global-route usage 77%, overflow 50,673 (H 18 / V 11 max). Detailed
  routing is not in the quick run: a full run must confirm it converges.

### v5 stage 3: shared MAC and the on-chip recogniser (branch `v5-c`)

- **Formal.** `formal/run.sh` adds `pe_mac` (BMC + k-induction: sequencer
  invariants, pointers move only as specified, RES is always RES of the
  current accumulator and CFG) and, in `pe_core`, the MAC's grant is exactly
  "it asks and neither the host nor a DMA channel uses the port", and a
  non-owner engine never waits on the MAC. `formal/mac_run.sh`: the
  constant-time theorem (`formal/mac_ct.v`, two copies, every operand, RAM
  word and accumulator free per copy: BUSY and the RAM request trace are
  equal), unbounded, with 5 sanity mutations (data-dependent RUN length, INC
  skipping its write, early MUL, skipped A8 read, a command accepted while
  busy), each giving a counterexample. `ni_timing.v`: `mput`/`mget` are
  decisions in theorem 1 (MAC busy and results free per copy) and excluded
  in theorem 2; new sanity mutation `v5_mac`.
- **Lockstep.** `test_cosim.py` compares the MAC's whole state every clock
  (profile `mac`: random `mput`/`mget`, random `MAC_CTRL` writes, RAM
  contention from the host and DMA).
- **Recogniser firmware** (`sw/pemu/nn/firmware.py`, seven segments on the
  MAC owner engine, loaded by the host; or chip mode, three programs handing
  the MAC on by GIVE). Weights: the shipped image is round 6's `r6_ft`
  (t 32 / t_short 8, `sw/pemu/nn/recogniser.json`). All 80 vectors of
  `recogniser_vectors.json` are bit-exact (hidden layer, int32 logits,
  answer) on the model in host mode, chip mode with engine 2 emulated, and
  chip mode on three engines (`sw/tests/test_recogniser_fw.py`, 240 tests,
  about 3 min, run by default). On the RTL `test_recogniser_vectors` runs the
  first 4 by default (`REC_VECTORS` sets more; all 80 have not been run on the
  RTL); `test_recogniser_lockstep` runs 3 windows clock for clock in host mode
  (with and without DMA contention) and both chip modes. The K = 5 vote word; capture from the pin
  with the timeout close, counted timeouts and abandonment against
  `onchip.capture`; RTL == model clock for clock with and without a DMA
  stream competing for the RAM (`test_recogniser_lockstep`).
- **Vote rule L1** (round 7, `sw/pemu/nn/ROUND7.md`; owner decision 6 Dec;
  weights unchanged, r6_ft): after K = 5 windows the wire answers a class
  when every window that answers names it and at least 2 do; abstaining or
  abandoned windows no longer count against (the old rule needed a
  majority of all 5). Round 7 measured +.068 coverage on SEL7 from this rule
  alone (ROUND7.md). `onchip.vote`, the firmware's vote segment (the MAC sums
  the answering bins while the histogram is scanned) and the vectors agree:
  five-window cases where L1 and the majority differ, on the model, in host
  mode and in chip mode on three engines (`test_vote_l1_*`), and on the RTL
  (`test_recogniser_vote_l1`: two agree + three abstain = NRZ, 2 of 5).
  `recogniser_vectors.json` is unchanged (its first-5 vote is "not sure"
  under both rules). Chip-mode program sizes 477 / 494 / 464 words.
- **Cycles per window** (from the stamps, CLKDIV 0, host loads excluded;
  80 vectors): mean 44,318, max 55,033 (0.89 / 1.10 ms at 50 MHz). MLP
  inference (phase d) about 4,250 clocks (85 us). The host loads about
  1,390 instruction words per window.
- **End to end** (`sw/pemu/nn/scenario.py`, model and RTL replay). In every
  case the chip's result word equals `onchip.py`'s for the windows the chip
  actually captured. **With the shipped r6_ft weights the synthetic UART
  line (8N1, 160 clocks per bit) is not recognised**: all five windows answer
  NRZ but with margins 2-28, below t = 32, so the vote is "not sure". With
  the previous r5_irall weights (rebuilt from `weights_r5_irall.json`) 3 of 5
  windows clear the threshold: classified NRZ, the host loads `uart_rx` at
  the rate from the recogniser's unit U, 24 bytes decode to the sent text
  with no framing error: "confirmed". 8E1 frames: NRZ, but the 8N1 stop-bit
  check fails: "not sure". Random toggles: no window answers, "not sure". The
  decoder-path tests therefore pin r5_irall; `test_end_to_end_shipped`
  checks r6_ft against the reference. (Found at the stage 3 merge on 6 Dec:
  branch C's end-to-end test had last passed before C moved onto round 6's
  weights.)
- **Quick layout** (gds-quick, run 47571890246, commit `1c97a8f4`): utilisation 41.0% (std cells
  31.3%), 26,888 cells, setup WS +4.18 ns typ / +5.23 slow / +5.51 fast at
  20 ns, 0 setup violations, antenna 0, max slew 12 (typ).

### v5 stage 2: CRC-32 and the sticky-bit race (branch `v5-a`)

- **CRC-32** (`pe_engine.v`, docs/isa.md 2.3): the CRC register gained a
  hidden low half `H` (`CRC_X`) and polynomial half (`CRCPOLY_X`), extension
  registers 8 and 7 (`BANK.EXT`). `SHIFT.CRC32` (bit 14) steps all 32 bits,
  `SHIFT.CRC_FCS` (bit 15) makes source `CRC` read `bitrev16(~V)`, and
  `mov crc, crc swap` (MOV CRC op 3, unused by every shipped v4 binary:
  `test_free_encodings.py`) exchanges the halves. With `CRC32` = 0 the unit
  is v4's (model: `test_crc16_mode_is_v4`; formal below).
- **Ethernet FCS on chip**: `eth_tx_fcs.pasm` appends the FCS from the CRC
  register in eth_tx's exact 5-tick cadence (the FCS loop shifts `{V, H}` by
  feeding back V[15], so it needs no swap), and `eth_rx_fcs.pasm` checks the
  residue 0xC704DD7B on chip and reports good/bad per frame. Scenarios
  (`sw/pemu/scenarios_v5.py`, model and RTL over SPI): `eth_tx_fcs` (link
  partner checks every bit, link pulses and the FCS), `eth_rx_fcs` (good
  frames pass, a flipped data bit or FCS bit fails, with clock offset and
  jitter), `eth_rx_fcs_full` (a 1,518-byte frame, 763 words, into the
  1,024-word RAM), `eth_loopback_fcs` (no FCS computed on the host).
  Model tests against `zlib.crc32` on random frames, the residue, and
  CRC-24/OpenPGP left-justified (`sw/tests/test_crc32.py`).
- **Race fix**: `timed_out <= (timed_out & ~clear) | event`, the same for
  `rx_ovf`: a write-1 clear in the clock an engine raises the bit leaves it
  set (v4: the clear won). Model test on every clock offset -3..+3 for both
  bits; lockstep test `test_lockstep_race` clears STATUS at every period
  and phase against engines that trap and overflow constantly (coverage:
  hundreds of same-clock races, RTL == model on every clock).
- **Lockstep**: compares `crc_x`, `crcpoly_x` and the 16-bit `SHIFT`; the
  random bus writes the extension registers and SHIFT; coverage adds
  `crc_swap` and `crc32_step`.
- **Formal** (`pe_engine`): with `CRC32` = 0 a CRC step equals v4's
  `crc_step` and `H` changes only by a swap or a host extension write; the
  FCS view; a raised event always lands in the sticky bit (also against a
  clear) and a clear without one clears. `ni_timing.v`: SHIFT is 16 bits,
  `ext` is an input common to both copies, CRC_X/CRCPOLY_X are free data;
  both theorems still prove. `ni_sanity.sh` adds two RTL mutations caught by
  the engine properties (`s2_race`: the clear wins again; `s2_crc16`: H
  leaks into V with CRC32 = 0). `test/mutate.py` adds three S2 mutations.

### v5 stage 5: receive line decoding and clock recovery (branch `v5-a`)

- **RTL** (`src/pe_line.v`, one per engine; `pe_core.v` only at the S5
  hook): phase accumulator with edge re-sync, NRZ/NRZI/Manchester/biphase-mark
  decoding, destuffing (n equal bits, or 1s only), SE0, sync on falling edges
  only, LINESTAT with the stage-2 race rule. With `LINECFG.EN` the engine's
  pins 12-14 are RX_BIT/RX_CLK/RX_EVT (a 2:1 mux on three bits per engine).
  No ISA or `pe_engine` change.
- **Model** `Line` in `sw/pemu/model.py`, mirrored in the playground's
  `pemu.js` (the JS-vs-Python traces now write BANK and the line registers
  and digest the line state). Commit `06d2a4a` brought the playground's
  Manchester timing and warm reset in line with the model: the JS matches
  the model on 61 traces.
- **Decoder tests** (`sw/tests/test_line.py`): Manchester and biphase-mark
  at +-1% rate with +-1 clock edge jitter (16 clocks per bit), NRZI with
  HDLC-style stuffing (flag = stuff-error event), USB full speed over a
  sweep of rate (+-1%) and phase, LINESTAT write-1-clear vs event.
- **Firmware scenarios** (model and RTL over SPI; none tested on hardware):
  `usb_fs_rx` / `usb_fs_rx_slow` (12 Mbit/s at 50 MHz, 4.17 clocks per bit,
  sender +-0.25% with 4 ns jitter; tokens, handshakes and DATA packets, the
  CRC-16 checked on chip, one corrupted packet caught), `eth_rx_line`
  (10BASE-T, 3 instructions per 5-clock bit, the FCS checked on chip with
  stage 2's CRC-32, one bad frame), `can_rx_line` / `can_rx_line_bad_crc`
  (1 Mbit/s, the chip acknowledges every good frame; a bad CRC is reported
  and not acknowledged).
- **Lockstep**: every pe_line register and state bit is compared each clock;
  the random bus writes the line registers with BANK.EXT;
  `test_lockstep_line` runs both engines on decoders with random
  configuration over busy pins (thousands of delivered bits and events).
- **Formal** (`formal/run.sh`, `pe_line`): RX_CLK toggles only in a sample
  clock; a delivered bit clears RX_EVT and an event sets it; the phase
  update depends only on the pin, the configuration and the phase; every
  event lands in LINESTAT (also against a clear); one bit or one event per
  sample. `ni_timing.v` unchanged (pins are already free); `ni_pad.v`
  elaborates with pe_line (it drives no pad). `ni_sanity.sh` adds two
  pe_line mutations; `test/mutate.py` adds three.

##### v5 stages 2 and 5: quick layout (gds-quick, post-GRT STA, typical slack at 50 MHz)

| Build | Std cells | Utilisation (all / std) | Setup WS typ (ns) | Hold WS typ | Slew / cap viol. | GRT usage | Flow time |
|---|---|---|---|---|---|---|---|
| v5 base (run 47559926039) | 20,696 | 0.352 / 0.246 | +3.568 | +0.101 | 4 / 0 | – | 20 min |
| + stage 2 (run 47572068293, commit `8c246cb6`) | 22,180 | 0.364 / 0.260 | +3.834 | +0.200 | 13 / 5 | 48.8% | 21 min |
| + stage 5 (run 47574357136, commit `18e359be`) | 23,941 | 0.384 / 0.283 | +3.515 | +0.191 | 14 / 5 | 52.4% | 31 min |

Fast/slow-corner setup slack is unchanged (+5.51 / +5.23 ns); their negative
hold numbers are the same as the base (hold repair runs later in the full
flow). The slew/cap count rose with stage 2 (estimated parasitics, before
repair_design after detailed routing); to check in the next full run.

## 10. Bugs found by this process

The two most recent (a reset glitch at gate level, and an Ethernet test
monitor one clock early) are written up in
[verification.md, section 3](verification.md#3-two-bugs-found-by-verification).

- **SPI read popped a word on the trailing clock edge.** In SPI mode 0, SCK
  always falls once more after the last bit, before CS_N rises. The first SPI
  slave treated that edge as the start of the next word and popped the RX
  FIFO, silently losing a byte per read. The SPI-level UART RX scenario found
  it, and the design changed: a FIFO word is now consumed only when its 16th
  bit has been clocked out, and only if the FIFO was non-empty when the word
  started. Aborted reads lose nothing.
- **Shift-count overflow.** `count + n` can reach 32, which does not fit in 5
  bits. Found in model/RTL review; the co-simulation and the formal bounds now
  cover it.
- **Ethernet receiver timing.** The jitter sweep found that the first
  `eth_rx` lost about 1 frame in 30 at ±2 ns of jitter. Two hunting paths
  re-waited 4 clocks after an edge instead of 3, so the receiver could slip
  onto bit-boundary transitions just as the SFD arrived. Every path now
  re-waits after exactly 3 clocks.
- **Ethernet receiver, frames longer than the buffer (December 2026).**
  After the buffer filled, `eth_rx` skipped the rest of the frame with a
  loop that re-waited 2 clocks after each edge instead of 3. At most sender
  phases it then caught a bit-boundary transition, missed the mid-bit edge
  after it, and took the 5-clock gap for the end of the frame. The rest of
  the frame was then decoded as 2-3 phantom frames. The earlier tests used
  one long frame at one phase, which happened to work. Building the
  Ethernet trigger (which skips every frame after its header) with a
  drifting sender exposed it. The loop now re-waits after 3 clocks, like
  every other path, and `eth_rx_long` sends long frames at six clock
  offsets and phases (it fails on the old loop). Firmware only.
- **TIME read semantics.** The model and RTL disagreed on whether an
  instruction sees TIME before or after its own tick. The spec now says
  before, and both implementations follow it.
- **Recorder race (`record.pasm`, December 2026).** A signal that was
  already running when recording started could be recorded, and replayed,
  inverted. The edge wait is now armed before the level is read. Replay,
  the X-ray, autodetect and the board demos were updated, a regression test
  covers every start phase, and the 26 affected tests were re-run on the
  timed netlist at three corners. Firmware only.
- **`spi_master` at CLKDIV 0 (December 2026).** At its fastest setting
  (12.5 MHz SCK) the SPI controller read MISO one bit early. It now samples
  on the falling edge, still in 4 instructions, and holds SCK while the RX
  FIFO is full. Scenarios show the old bug and the fix on the model and the
  RTL. Firmware only.
- **X-ray clock error over the board link (December 2026).** The timing
  X-ray reported a −1.8% clock error for a receiver with none. Its
  refinement window cut off part of the estimate, and echoes of the
  start-up break were read as data. Both are fixed, with regression tests,
  and the study was re-run (coverage 113/120). Host software only.

## 11. Running everything locally

```
# each line from the repository root
(cd sw && python -m pytest -q tests)        # model, assembler, USB, board driver
(cd test && make TB=core)                   # lockstep co-simulation
(cd test && make)                           # chip-level scenarios over SPI
formal/run.sh                               # formal proofs (needs yices)
formal/lat_reflex.sh                        # the reflex latency theorem (about 3 minutes)
python3 test/mutate.py                      # the 81 hand-written mutants, first check that catches each
python3 test/mutate.py --matrix -j 4        # every check on every mutant (MUTATION_MATRIX_RESULTS.md)
python3 test/mutate.py --matrix --shard 0/20 --json s0.json  # one CI shard; combine with --merge s*.json
python3 test/mutate_auto.py --quick         # automated campaign smoke test (20 mutants)
python3 test/mutate_auto.py -j 8            # the pre-declared 300 (needs Yosys 0.70+286: the dev container)
python3 test/mutate_auto.py --classify mutate_auto.json  # classify survivors
(cd test && make SIM=verilator)             # chip tests on Verilator instead of Icarus
python3 tools/superopt/superopt.py --list   # superoptimiser specs (needs z3; see RESULTS.txt)
python3 sealed/run.py <returned-tests> --round round1  # outside tests written from the spec only (sealed/README.md)
```

Note: cocotb's Makefile cannot handle a space in the project path. Run from a
path without spaces, for example through a symlink.

## 12. Results measured on the previous revision

These sections describe the previous chip revision's layout and its timed
gate-level runs. They are kept because the methods carry over and because
the timed runs found real problems. The v5 timed gate-level run is
[48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514)
(178 of 178 at three corners, section 1 of [verification.md](verification.md)).
Like the runs below it applies cell delays from the sign-off SDF only: wire
delays, setup/hold checks and SRAM timing are not included, so it cannot
show a setup shortfall such as the -0.18 ns below; timing rests on static
timing analysis. The lock layout's sign-off table is in [v5-layout-notes.md](v5-layout-notes.md#lock-layout-sign-off).

### Physical implementation

The Tiny Tapeout flow (LibreLane 3.1 / OpenROAD on IHP SG13CMOS5L) hardens
the design in an 8x4-tile slot, and CI re-runs the chip tests on the routed
gate-level netlist. Results for v4 as submitted, with the chip art (commit
`13a1dc1`, CI run 46704598694):

| Metric | Value |
|--------|-------|
| DRC, LVS, antenna, TT precheck | clean (0 errors) |
| Gate-level chip tests | pass |
| Standard cells (placed, excluding fill) | 29,100 cells, 0.46 mm² (39% of the 1.21 mm² core) |
| Storage | 4,096 memory latches and 1,643 flip-flops |
| Setup slack at 50 MHz, typical (1.20 V, 25 °C) | +2.13 ns |
| Setup slack at 50 MHz, fast (1.32 V, -40 °C) | +3.53 ns |
| Setup slack at 50 MHz, slow (1.08 V, 125 °C) | -0.18 ns: about 49.5 MHz at this corner |
| Hold slack (worst corner, fast) | +0.11 ns |
| Estimated power | 10 mW |
| Layout run time on CI | 2 h 25 min (the limit is 6 h) |

For comparison, v3 had 29,260 cells and reached +1.84 ns typical and
-0.79 ns (about 48 MHz) at the slow corner; v2 in the smaller 6x4 slot used
0.59 mm² of cells and 21 mW, and reached -7.86 ns (about 36 MHz) at the slow
corner. The first v4 layout (commit `4a14c97`, run 44773207355, no art)
reached +2.55 ns typical and +0.48 ns slow. The submitted layout has the
same circuit plus four empty Metal4 art panels, and its slow-corner slack
came out at -0.18 ns: placement and routing differ from run to run, so a
margin of a few tenths of a nanosecond either way is placement luck, not a
design property.

The flow repairs timing at the typical corner, as is usual for Tiny
Tapeout, and checks setup at the typical corner only; at the slow corner
the submitted layout reaches about 49.5 MHz (45 MHz leaves a safe margin). All protocol firmware
runs at any clock by recomputing `CLKDIV`; USB low speed needs a clock that
gives about 1.5 Mbit/s (50 MHz gives 1.515 Mbit/s, within USB's ±1.5%).

#### Timed gate-level simulation (`test/sdf.mk`)

CI's gate-level test runs the routed netlist with zero delays, so it cannot
see a race: two signals that change "at the same time" are resolved by the
simulator's event order. The latch memories close on one clock edge while
their data changes on the other, so a race there is exactly what we wanted
to rule out. So all 50 chip tests were also run on the routed v4 netlist
with the layout's own delays (SDF) loaded into every cell:

| Corner | Clock | Result |
|---|---|---|
| typical (1.20 V, 25 °C) | 50 MHz | 50 / 50 pass |
| fast (1.32 V, -40 °C) | 50 MHz | 50 / 50 pass |
| slow (1.08 V, 125 °C) | 50 MHz | 50 / 50 pass (also at 45 MHz) |

The three scenarios written after sign-off (`vga`, `music_box`,
`midi_synth`) were then run the same way on the same netlist, and pass at
all three corners at 50 MHz, so the chip's real gates produce the VGA
signal and the music exactly as the model does (cell delays only, as below). (That run used the first,
two-colour VGA programs; the 64-colour ones have not yet been run on the
netlist.)

In December the whole set (86 chip tests: the 53 above plus the 33 for the
twelve December protocols) was run again on the timed netlist of the layout
as submitted (main, CI run 45380996821): 86 / 86 pass at the typical, fast
and slow corners at 50 MHz (one RTL-only test is skipped on a netlist).
After the chip art was added, the final layout (CI run 46704598694) was
checked the same way: 86 / 86 pass at all three corners at 50 MHz, including
the slow corner where timing analysis reports -0.18 ns (this simulation
leaves out wire delays and setup checks, see below, so it does not show
that shortfall). The seven tests added afterwards (record and replay, the
learning IR remote, the Ethernet trigger and the long-frame receiver test)
were run on the same final netlist: 7 / 7 at all three corners. That makes
**93 / 93** at every corner.

The 36 instrument scenarios added after that (bit-error-rate tester,
protocol autodetect, timing X-ray: [instruments.md](instruments.md)) were
run the same way on the same final netlist: 33 of them pass at typical,
fast and slow at 50 MHz, none failing, for a total of **126 / 126** at every
corner. The other 3 (the 50,000-bit run, the jitter sweep and the frequency
offset, about 24 ms of chip time together) pass on the RTL; with gate delays
each would take many hours. After the recorder fix of 5 December (`record.pasm` now arms its edge
wait before reading the level), the 26 tests that use it (record/replay,
autodetect, X-ray) were run again on the same netlist: 26 / 26 at all three
corners.

The first v4 run found one failure at every corner, in the test bench rather
than the chip: the reset-strap test released reset and the strap on the same
clock edge. The strap is read on the last clock of reset, and in the real
layout reset reaches the flip-flops later than `ui_in[7]` does, so the chip
saw "still in reset, strap off". Like any strap pin, `ui_in[7]` must be held
for a couple of clocks after reset is released; the test now does that, and
the rule is in [isa.md](isa.md) and [info.md](info.md). The zero-delay
gate-level test in CI could not see this.

Checks that the setup really applies delays: an output pin changes 2.01 ns
after the clock edge at the typical corner and 1.32 ns at the fast one (zero
without delays), and at the slow corner the program-memory test fails when
the clock is pushed to 8 ns.

What this does not cover: Icarus applies the cells' delays but not the
wires' (about 0.1 ns each here), and does not run setup and hold checks, and
the tests only exercise the paths they happen to use. The same test still
passes at the slow corner with a 14 ns clock, where timing analysis says
about 21 ns is needed. So this simulation finds races and gross timing
errors; the speed figures come from the layout flow's timing analysis
above, which checks every path.

### Timing closure

How the design reached timing over earlier revisions; the choices still
shape v5.

The first v1 layout met 50 MHz on typical silicon but not on the slow
corner (1.08 V, 125 °C: -9.4 ns). The report showed why: the worst paths
started at the host bus address register and ran through the CTRL decode
(the STEP and RESTART pulses) into every engine's next-state logic, and
the timing repair was only run at the typical corner. The fixes:

- CTRL pulses act on the clock after the write, so the host bus no longer
  reaches the engines combinationally (spec updated).
- The clock divider compare is computed a clock early, with a formal proof
  that it always equals the original.
- The fetch address (ORIGIN + PC) is registered, computed a clock early
  from the next PC, so the 6-bit add no longer sits in front of the
  instruction fetch. A formal assertion proves the register always equals
  ORIGIN + PC. This came from the v2 layout, where the worst typical-corner
  paths ran PC → add → fetch → execute → pin registers (-1.37 ns); the PC
  itself had 3.4 ns to spare.
- Two layout settings: OpenROAD now runs on 4 threads (`OPENROAD_THREADS`;
  left unset, LibreLane 3.1.0.dev3 fell back to one thread and routing ran
  past CI's 6-hour limit), and the all-corner resizer (`RSZ_CORNERS`) was
  dropped for the same reason.
- **Wiring, not cells, limits this design.** On the 8x4 slot, the v2 layout
  ran past CI's 6 hours twice. The log showed why: SG13CMOS5L gives signals
  only three metal layers (Metal2-4), and the one horizontal layer, Metal3,
  was asked for 95% of its capacity. Global routing spent 90 minutes and
  detailed routing four hours resolving the overflow. The biggest wiring
  load was the memories' read multiplexers: the instruction memory had three
  64-to-1 read ports (two fetches and the host) and the packet RAM two
  128-to-1 ports (DMA and host). v3 removes the host's read port from the
  instruction memory and gives each engine its own 64-word memory with one
  fetch port, and the packet RAM shares one read port between the DMA and
  the host (a TX transfer waits a clock when the host reads). In a generic
  Yosys synthesis the design shrinks from 30,766 to 25,648 cells while the
  program memory doubles.
- **v3 still ran out of time, by about half an hour.** Metal3 demand fell
  from 95% to 85%, and detailed routing did finish with zero violations, but
  it took 5 h 22 min (53 rounds, the last 30 spent on fewer than 100
  violations), and the six hours ran out in the antenna-repair pass after
  it. Synthesis with the real cell library showed where the area was: of
  476,000 µm² of cells, 253,000 were flip-flops, and 4,096 of the 5,157
  flip-flops were memory bits, each with its own hold-value logic.
- **So the memories became latches** (`pe_ram` in `src/pe_core.v`). A latch
  with reset (`dlhrq_1`, 27 µm²) is about half a flip-flop (`dfrbpq_1`,
  49 µm²) and needs no hold logic, because it only opens when written. Each
  word's latches open while two flags are set: one set on the falling edge
  after the write request, the other its copy on the next rising edge. So a
  word is open for the first half of the clock after the request and closes
  half a clock before its data register can change. The gate is an AND of
  two flip-flops that change half a clock apart, so it cannot glitch, and
  no clock passes through logic (the method of Michael Bell's TT06 latch
  RAM, with a flag pair per word so the RX DMA can write in back-to-back
  clocks). Reads see a write on the next clock, exactly as before, so the
  spec, the model and every test are unchanged. The cell count falls from
  27,800 to 20,400 and the area from 476,000 to 347,000 µm² (IHP cell
  library, local Yosys). The FPGA build keeps plain arrays, which map to
  LUT RAM.
- The co-simulation needed one change for this: it used to drive the bus
  exactly on the falling edge, the instant the latch memories capture a
  request, and the simulator then saw the old request. It now drives the
  bus 1 ns earlier. On the chip the bus comes from rising-edge registers and
  has been steady for half a clock by then.
- **The first latch layout routed in 2 h 38 min, inside the limit, with
  DRC, LVS and antenna clean**, but stopped on timing: LibreLane 3.1 fails
  a run on a setup violation at any corner, where v2's flow checked only
  the typical one. Typical was +1.31 ns and fast +3.04 ns. The slow corner
  (1.08 V, 125 °C) was -3.64 ns, better than v2's -7.86 ns, and its worst
  path was new: the packet RAM's word flags are set on the falling edge, so
  the DMA's choice of channel, the address and its decode had half a clock.
  That write request is now registered first and stored a clock later, and
  until then a read of that word is answered from the register, so reads
  still see a write on the next clock. The flow now signs off setup timing
  at the typical corner again (`TIMING_VIOLATION_CORNERS` in
  `src/config.json`); hold is checked at all corners. With both changes
  the layout passed in 1 h 45 min, and the slow corner came out at
  -0.79 ns (about 48 MHz), the closest it has been (section 6).
