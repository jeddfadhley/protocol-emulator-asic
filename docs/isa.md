# Chronium architecture and ISA reference

## At a glance

- Three **engines** each run their own program from a 512-word memory (8 pages of 64 words, a 9-bit program counter).
- Every instruction is 16 bits and takes `1 + delay` engine ticks plus any stalls.
- Eight opcodes, two of which are `JMP`: `JMP`, `WAIT`, `IN`, `OUT`, `PUSH`/`PULL`, `MOV`, `SET`. **Side-set** changes pins as part of any instruction, at no extra time.
- Each engine also has a CRC unit, a receive line decoder and FIFOs to the host; the engines share a packet RAM with DMA and a multiply-accumulate unit.

![One Chronium instruction: 3-bit opcode, 5 bits of side-set and delay, 8 bits of operands; the eight opcodes](figures/v5-encoding.svg)

**Try it:** write and run instructions in the [playground](playground/index.html). The full specification follows.

## Overview

Chronium is a programmable protocol emulator. Three small **engines**, each
with its own 512-word instruction SRAM (8 pages of 64 words), run programs
and drive or sample up to 16 pins with cycle-exact timing. A host (for
example the RP2350 on the Tiny Tapeout demo board) loads programs and moves
data over an SPI slave interface. A 1,024-word **packet RAM** with one DMA
channel per engine feeds the engines at wire speed, so a burst (an Ethernet
frame, for example) does not depend on how fast the host is. The engines
share a 16×16 multiply-accumulate unit (MAC), one owner at a time.

The engine is derived from the RP2040's PIO, from which it takes the 16-bit
instruction with its delay/side-set field, the `JMP`/`WAIT`/`IN`/`OUT`/`PUSH`/`PULL`/`MOV`/`SET`
instructions, side-set, the X and Y scratch registers, the ISR and OSR with
autopush and autopull, the wrap window and the clock divider; new are a
512-word program memory per engine, the packet RAM with DMA, the CRC unit,
the receive line decoders, three engines with separate instruction memories
and no run-time arbitration between them (an engine's timing depends on
another engine only through what it waits on, such as flags, pins or a MAC
handed over by GIVE, and through packet-RAM contention, section 3a), and a
fixed, documented cycle cost for every operation.

This document is the normative spec. The Python model (`sw/pemu/model.py`)
is its executable form, and the RTL (`src/`) is compared with the model on
every clock (`test/test_cosim.py:test_lockstep_random`,
`test_lockstep_directed`, `test_lockstep_features`, `test_lockstep_line`).
Each timing statement cites the test that checks it as `file:test`, with
paths from the repository root. Protocol scenarios in
`sw/pemu/scenarios*.py` run on the model (`sw/tests/test_scenarios_model.py`)
and on the RTL (`test/test.py`, one `test_<name>` per scenario). Where only
a formal proof covers a statement, the proof is cited.

**Memories: write before use.** The instruction memories and the packet RAM
are SRAMs. They power up holding arbitrary words and keep their contents
through reset (`sw/tests/test_review_fixes_model.py:test_a4_warm_reset_retains_srams`,
`test/test.py:test_a4_warm_reset_retains_srams`). Before it relies on them
the host must write every instruction word an engine can reach (from
`ORIGIN` through the wrap window, and every `jmp`, `ljmp`, `page` and trap
target) before it enables or steps that engine, and every packet-RAM word
that a TX DMA channel, the MAC or a `RAM_DATA` read will read, unless an RX
DMA channel or the MAC writes it first. Reading an unwritten word returns an
arbitrary value and is otherwise harmless: a disabled engine still fetches
every clock, and the SPI slave reads one word past the end of a `RAM_DATA`
burst, but neither changes a register, pin, flag or FIFO
(`test/test.py:test_power_up_quiet`, run with the power-up test mode
`PEMU_MEMINIT`, docs/verification.md).

---

## 1. Pins

| Pin index | Output                     | Input (normal mode)   |
|-----------|----------------------------|-----------------------|
| 0-7       | `uio_out[i]`, enable `uio_oe[i]` | `uio_in[i]`     |
| 8-14      | `uo_out[i-8]` (always driven)    | `ui_in[i-8]`    |
| 15        | not connected              | `ui_in[7]`            |

`uo_out[7]` is the host SPI `MISO`. `ui_in[4]`, `ui_in[5]` and `ui_in[6]` are
the host SPI `CS_N`, `SCK` and `MOSI` (also readable as pins 12-14, which is
harmless).

Engines read the Input column. So `PINS`, `WAIT` and `jmp pin` on pins 8-14
see `ui_in`, not the levels the chip drives on `uo_out`. To read back an
output, use loopback mode (below).

The chip holds three 16-bit pin registers: `PIN_OUT` (value), `PIN_OE`
(direction, 1 = drive) and `PIN_LATE` (below). `PIN_OE` resets to 0, so pins
0-7 float until configured. `PIN_OUT` resets to 0, except that pins 8-14
(`uo_out[6:0]`, which are always driven) take the level of `ui_in[7]` while
reset is held (the **reset strap**). `ui_in[7]` is sampled at every clock
edge while `rst_n` is low, so its level at the last edge of reset decides
(`test/test.py:test_reset_strap`). Tie it high and pins 8-14 start high, the
idle level of UART TX, CAN TXD and active-low chip selects, so nothing on
those buses sees a false start bit or a dominant level before the chip is
configured. Tie it low (or leave the demo board's switch off) and they start
low. Keep `ui_in[7]` steady for two clocks after releasing reset, as margin
for skew in the reset distribution; afterwards it is an ordinary input
(pin 15). Open-drain behaviour (I2C) is done by keeping `PIN_OUT` at 0 and
toggling `PIN_OE`.

Reset clears `PIN_OE` and `PIN_OUT[7:0]` on the same clock edge. In RTL
simulation a GPIO that was driven high, with an external pull-up, stays high
through reset (`test/test.py:test_a16_reset_drive_to_release`). The order in
which the two changes reach a pad on silicon is outside this spec.
Keep the clock running while reset is held: the output enables and pad data reach their reset values within 2 clocks (checked on a synthesised netlist, not the routed one, by the gl-synth structural lint, [`tools/gl_pad_lint.py`](../tools/gl_pad_lint.py)); before the first clock edge after power-on they are undefined.

When a GPIO releases, its pad data controls retain their previous value on
that rising edge, including the rising edge that samples reset. A late
write already issued can still land on a falling edge before reset is
sampled. After release, a retained late selection can follow its usual
falling-edge sample while the driver is off. Both pad controls resume on
the next rising edge. Register writes and readback take effect on the usual
edge.

When enabling a GPIO, data and OE can switch on the same edge through
the Tiny Tapeout output mux. For a glitch-free
enable, write the data with OE already off at least one clock before
enabling it. If a write also releases OE, leave it off through the next
rising edge so the pad controls can catch up.

**Differential pairs.** With `PINCFG.DIFF` set, every write an engine makes
to pin `OUT_BASE` (value or direction, from any instruction or side-set) is
also applied to pin `(OUT_BASE + 1) mod 16`: the value inverted, the
direction the same. The mirror is taken after side-set has won over the
instruction's own write, and it replaces any other write by that engine to
the mirror pin in the same tick. The host and the other engines can still
write the mirror pin (`sw/tests/test_spec_clarifications.py:test_06_diff_pair_of_pin_15_is_pin_0`,
`test_06_mirror_is_applied_after_side_set_and_beats_a_write_to_the_pair`,
`test_06_host_and_other_engine_can_still_write_the_pair_pin`;
`sw/tests/test_review_fixes_pins.py:test_a11_differential_pair_map`,
`test_a12_differential_remap`). Bases 0–13 can drive two physical wires from
one data bit. Use bases 0–6 to release both wires together. At base 7 the
second wire (pin 8) is always driven, and at bases 8–13 both wires are
always driven. Pairs based at 14 or 15 include logical pin 15, which has no
output pad.

**Half-clock timing.** `mov pins, src late` (MOV op 3 with destination
PINS) writes the pins like `mov pins, src`, but the pads change half a clock
later, on the falling clock edge. `PIN_OUT`, the loopback and everything
else inside the chip see the new value at once. Only the pads are late
(`test/test.py:test_a7_early_to_late`,
`sw/tests/test_review_fixes_pins.py:test_a7_early_to_late`,
`test/test_cosim.py:test_a7_pad_edges_and_readback`). `PIN_LATE` records,
per pin, whether its last value write was late. Each value write to a pin
sets or clears that pin's flag, even if the value is unchanged: a late MOV
sets it, any other engine write clears it, a host write to `PIN_OUT` clears
all flags, and `PIN_SET`/`PIN_CLR` clear only the flags of the pins they
name. Direction writes never touch it. When several writers hit one pin in
the same clock, the winning write (see "Pin writes", section 3) decides the
flag (`sw/tests/test_spec_clarifications.py:test_07_late_flag_is_cleared_per_written_pin_even_with_the_same_value`,
`test_07_pin_set_and_clr_clear_only_masked_pins_pin_out_clears_all`,
`test_07_direction_writes_do_not_touch_the_late_flag`,
`test_07_the_last_writer_of_a_pin_decides_its_late_flag`). Side-set writes
are never late, and the `DIFF` mirror copies the late flag. This gives the
outputs 10 ns resolution at 50 MHz. `eth_tx` uses it so that both halves of
every 10BASE-T bit are exactly 50 ns (2.5 clocks) (`sw/pemu/scenarios.py:eth_tx`).

**Input synchronizer.** Inputs pass through two flip-flops. A level present
at rising clock edge k is in `PIN_IN` after edge k + 1 and is first seen by
the instruction evaluated at edge k + 2
(`sw/tests/test_spec_clarifications.py:test_01_input_level_is_seen_by_the_instruction_two_edges_later`).
So a `wait` on the pin completes at edge k + 2 and a `set` right after it
drives its pin from edge k + 3 (section 2.1, "What can move an output edge").

**Loopback mode** (`CTRL.LOOPBACK`) replaces the input of every pin with what
the chip itself is driving: pins 0-7 read `PIN_OE ? PIN_OUT : 1` (a released
pin reads as pulled up), and pins 8-15 read `PIN_OUT`. There is no
synchronizer delay in loopback: a value written at one edge is seen by the
instruction evaluated at the next
(`sw/tests/test_spec_clarifications.py:test_01_loopback_has_no_synchronizer_delay`).
One engine can then talk to another with no external hardware, which makes
on-chip self test possible.

`PIN_IN` (0x62) reads the synchronised inputs, or the loopback view. An
engine whose line decoder is enabled sees the decoder's outputs on pins
12-14 instead (section 2.6); `PIN_IN` does not show them.

## 2. Engines

Each engine has:

| State      | Width | Notes |
|------------|-------|-------|
| `PC`       | 9     | 8 pages of 64 words, relative to `ORIGIN` within the page (section 3, "Program memory and pages") |
| `X`, `Y`   | 16    | scratch registers and loop counters |
| `ISR`      | 16    | input shift register, with a bit count of 0-16 |
| `OSR`      | 16    | output shift register, with a count of 0-16 (16 = empty) |
| `CRC`      | 2 × 16 | left-justified CRC register: `V` (`CRC`) and `H` (`CRC_X`), section 2.3 |
| `TIME`     | 16    | counts engine ticks, wraps |
| `WAKE`     | 6     | a condition armed by `wake` for the next WAIT |
| `PAGE`     | 4     | a page armed by `page` for the next jump |
| `ANNUL`    | 1     | set by a `skip` whose condition held: cancel the next instruction |
| TX FIFO    | 4x16  | host to engine |
| RX FIFO    | 4x16  | engine to host |

### 2.1 Ticks and timing

An engine advances on a **tick**. With `CLKDIV = N`, a tick happens every
N+1 clocks. On each tick:

1. If the delay counter is non-zero it decrements, and nothing else happens.
2. Otherwise the instruction at the PC executes. It either **completes**, or
   **stalls** (a WAIT whose condition is false, a blocking PUSH/PULL,
   autopush/autopull that cannot proceed, or `mput`/`mget` while the MAC is
   busy). A stalled instruction runs again on the next tick.
3. When it completes, `PC` moves on and the delay counter loads the
   instruction's delay field. So during the delay ticks, `PC` (and the PC
   in `STATUS`) already shows the next instruction.

So every instruction takes exactly `1 + delay` ticks, plus any stall ticks
(proved for every instruction: the formal block of `src/pe_engine.v`, run by
`formal/run.sh`; at the pins: `sw/pemu/scenarios.py:uart_tx_timing`).
`TIME` increments on every tick. An instruction that reads `TIME` sees the
value from before its own tick's increment, so the first instruction after
a restart reads 0 (model and RTL compared every clock:
`test/test_cosim.py:test_lockstep_random`).

A stalled tick changes nothing except the side-set pins, the WAIT's timeout
counter and edge state, and `STALLED`: a stalled autopush `IN` changes
neither the ISR nor the CRC
(`sw/tests/test_spec_clarifications.py:test_10_stalled_autopush_in_changes_neither_isr_nor_crc`).
`STALLED` (in `STATUS`) shows whether the last tick stalled. A trap tick
reads as stalled, and a delay tick clears it
(`test_11_stalled_reflects_the_last_tick`, same file).

**Side-set** pins are written on every tick on which the instruction is
evaluated, including stalled ticks
(`test_10_stalled_autopush_in_changes_neither_isr_nor_crc`) and cancelled
instructions (2.5). They are not written during delay ticks (formal block
of `src/pe_engine.v`).

**Next PC:** if the instruction does not jump and `PC == WRAP_TOP`, the next
PC is `WRAP_BOTTOM`. Otherwise it is `PC + 1` (mod 512), so the PC runs from
one page into the next (63 to 64) and from 511 to 0. `WRAP_TOP` and
`WRAP_BOTTOM` are compared and loaded as full 9-bit values. Wrapping costs no
ticks. At reset `WRAP_TOP` is 63 and `WRAP_BOTTOM` 0.

**Enable, restart and step.** Let w be the clock edge at which a host write
to `CTRL` lands. `EN` changes at w. The pulses (`RESTART`, `STEP`, `FLUSH`)
act at edge w + 1. All times below are from
`sw/tests/test_spec_clarifications.py`.

- A restart edge is not a tick. An enabled engine restarted at w + 1 ticks at
  w + 1 + m(N + 1), m = 1, 2, ... (`test_02_restart_clock_is_not_a_tick_first_tick_n_plus_1_after_it`).
  Engines restarted by one write tick together
  (`test_02_engines_restarted_by_one_write_tick_together`).
- Each disabled clock holds the divider at 0, so disabling an engine partway
  through a divider period discards that partial period
  (`test_d4_disable_discards_partial_divider_period`). An engine enabled
  without a restart ticks at w + m(N + 1)
  (`test_02_enable_without_restart_first_tick_n_clocks_after_it_takes_effect`).
- `STEP` runs exactly one tick of a disabled engine, whatever `CLKDIV` is,
  and leaves the divider at 0 (`test_04_step_ignores_clkdiv_and_holds_the_divider`).
  On an enabled engine it does nothing (`test_04_step_on_an_enabled_engine_does_nothing`).
  `RESTART` wins over `STEP` in the same write
  (`test_04_restart_wins_over_step_in_the_same_write`). With `STEP` and
  `FLUSH` together, the step runs, then the FIFOs empty
  (`test_04_step_and_flush_together_step_runs_then_fifos_empty`).

**Instruction-memory writes.** A host write to an engine's instruction
memory in clock t takes the memory's only port, so the instruction for the
next clock is not fetched. An enabled engine then does nothing in clock
t + 1: no tick, and its divider holds, so every later tick moves one clock
later. Its next instruction is fetched in t + 1 and used in t + 2; if the
host rewrote that word, the engine runs the new word
(`sw/tests/test_review_fixes_engine.py:test_replaced_edge_wait`). A disabled
engine is unaffected, so loading a program before enabling the engine costs
nothing.

**Reflex latency.** An engine at `CLKDIV` 0 running `wait 0 pin 0` then
`set pins, 1` drives its output high exactly at rising edge k + 3, and not
before, where k is the edge that samples the input low after it was high
at edges k - 2 and k - 1. With no host write to this engine's instruction memory in that window, a one-clock low pulse is enough. At `CLKDIV` d the edge is k + 3 + d + φ, where φ in
[0, d] is the divider phase (always within [k + 3 + d, k + 3 + 2d]), with
the input held low until then. For an asynchronous input edge at 50 MHz
this is 60 to 80 ns at CLKDIV 0, plus the input and output pad delays: one
clock wide, because the input edge can fall anywhere in the clock before
edge k. This is proved on the whole chip, unbounded, for every host access
and every program on the other two engines outside the exclusions below
([`formal/lat_reflex.v`](../formal/lat_reflex.v), run by
`formal/lat_reflex.sh`; [verification.md](verification.md)).

**What can move an output edge, and by how much.** The timing proofs
([verification.md](verification.md)) show that data cannot add a pin-change instant (for programs whose
branches and waits do not depend on the data). This table is
about the other question: what the host and the other engines can do to
**when** an engine's edge happens.

| Cause | Effect on the engine's edges | Bound | Status |
|---|---|---|---|
| Host write to the instruction memory of this engine while it is enabled (`IMEM_SEL` selects it) | the engine stands still for one clock (no tick, divider holds). A pending edge moves one clock later only when the frozen clock falls inside the window that edge depends on. A freeze can also swallow a one-clock input pulse that a `wait` was due to sample | at most +1 clock per write; the SPI rate limit (SCK at most clk/8, 16 bits a word) allows at most 1 write per 128 clocks | proved for the reflex program with the input held low (variant B: k + 3 + f, where f counts the writes inside the response window) |
| A `wait` on a pin, a flag (`FLAGS`, `FLAG_SET` or another engine's `set flag`), a FIFO level (blocking `push`/`pull`, autopush/autopull) or the MAC (`mput`/`mget`) | the edge follows the event the program waits for, at the reflex latency above for a pin; this is the program's own decision | as long as the event takes | by design; the decision is the only path (theorems P and C) |
| MAC `mput`/`mget` by the owner | `BUSY` grows by one clock for every clock the unit's RAM access waits for the host (a `RAM_DATA` write or pre-read) or for any DMA channel (section 8.3, Contention) | +1 clock per contended clock; unbounded while a DMA channel streams without pause | by design |
| TX DMA delayed (host RAM access, a higher-priority channel) | only through a blocking `pull` that finds the FIFO empty (row 2) | no bound is stated for DMA throughput under contention | **not proven** |
| Engine configuration (`CLKDIV`, `PROG`, `PINMAP`, `PINCFG`, `SHIFTCTRL`, `TIMEOUT`, `TRAP`), `CTRL` enable, restart or loopback, and writes to the output pin itself (`PIN_OUT`, `PIN_SET`/`PIN_CLR` of that pin, another engine writing it: the later writer wins) | these change the program, its configuration or the pin's value | n/a | configuration, not interference: excluded from the theorem |
| Anything else: every other register (including this engine's `X`, `Y`, `CRC`, `ISR`, `OSR`, `STATUS`, `TIME` and FIFO port), the packet RAM, DMA, MAC and flag registers, `CTRL2`, `BANK`, `IMEM_SEL`, `IMEM_PAGE`, `STEP` while enabled, `FLUSH`, reads of any register, and any program on the other engines (with their instruction-memory writes) | none | 0 clocks | proved for the reflex program (`formal/lat_reflex.v`, variant A) |

The last row is proved for one program. Part of it is general: the proof
shows that the engine ticks exactly on the divider's schedule (every d + 1
clocks from the restart, a frozen clock not counted) under all of that
traffic, and the tick logic reads no instruction. That the rest of a
program's timing state is untouched by that traffic is what the RTL and
the model show for other programs too, but it is not proved for every
program.

### 2.2 Wait timeouts (trap)

A WAIT with the `T` bit set gives up after a bounded time. While it is
stalled, a counter counts its stalled evaluations from 0. On an evaluation
where the WAIT does not complete and the counter equals `TIMEOUT`, the
engine traps: the PC is loaded with `TRAP[8:0]` (a full 9-bit PC, so the
handler can be in any page), with no delay, and the sticky `TIMED_OUT`
status bit is set. The trap therefore fires on evaluation `TIMEOUT + 1`
(`sw/tests/test_spec_clarifications.py:test_11_stalled_reflects_the_last_tick`,
with `TIMEOUT` = 1). The comparison is 16-bit equality: if the host lowers
`TIMEOUT` below the running count, the counter wraps through 0xFFFF before
it matches (`sw/tests/test_review_fixes_engine.py:test_live_timeout_equality`).
The counter and the edge state clear whenever any instruction completes or
traps. A trap also drops an armed WAKE condition and an armed page.

### 2.3 CRC unit

`CRC` is a left-justified Galois LFSR. For a CRC of width w ≤ 16, set
`CRCPOLY` to `poly << (16 - w)` and preload `CRC` with `init << (16 - w)`.
With `SHIFT.CRC32` = 0, for each bit b:

```
fb  = CRC[15] ^ b
CRC = (CRC << 1) ^ (fb ? CRCPOLY : 0)
```

When `SHIFT.CRC_IN` is set, every completed `IN src, 1` feeds its bit. When
`SHIFT.CRC_OUT` is set, every completed `OUT dst, 1` feeds its bit, whatever
the destination: `out null, 1` and `out x, 1` feed it too. An `IN` or `OUT`
with n > 1 never feeds the CRC. With `CRC_IN`, `CRC_OUT` and `CRC_FCS` all
clear, only `MOV CRC` changes `CRC`, so a program can use it as a spare
register. `CRCPOLY` = 0x8000 with the low 15 bits of `CRC` at 0 makes
`CRC[15]` the parity of the bits fed. Reading
`CRC` (`MOV`/`IN`) returns the left-justified value, so `MOV OSR, CRC`
followed by MSB-first `OUT` sends the CRC most significant bit first.

Examples: CRC-7 (SD card) `0x1200`, CRC-5 (USB) `0x2800`, CRC-16/CCITT
`0x1021`, CRC-16 (USB) `0x8005`, CRC-15 (CAN) `0x8B32`.

**Widths up to 32.** The register has a low half: `V` (the `CRC` register
above, what `MOV`/`IN` read and `MOV CRC` writes) on top of `H` (`CRC_X`,
extension register 8), with the polynomial `{CRCPOLY, CRCPOLY_X}`
(`CRCPOLY_X` is extension register 7; see `BANK`). With `SHIFT.CRC32` (bit
14) set, each bit b does:

```
fb = V[15] ^ b
V  = {V[14:0], H[15]} ^ (fb ? CRCPOLY   : 0)
H  = {H[14:0], 0}     ^ (fb ? CRCPOLY_X : 0)
```

With `CRC32` = 0, `V` steps as in the 16-bit rule above and `H` holds. Any
width up to 32 works left-justified (CRC-24 in the top 24 bits, for example)
(`sw/tests/test_crc32.py:test_other_widths_left_justified`).

- `mov crc, crc swap` (MOV destination CRC, op 3; the source field is
  ignored) exchanges `V` and `H`.
- `SHIFT.CRC_FCS` (bit 15): the source `CRC` reads `bitrev16(~V)`, the next
  16 bits of an Ethernet FCS in sending order. Host reads are unaffected
  (`sw/tests/test_crc32.py:test_swap_fcs_view_and_ext_registers_through_the_host`).

**Host writes against the engine.** A host write to `CRC` (V, offset 8) or
`CRC_X` (H, extension offset 8) in the same clock as an engine CRC step,
swap or `MOV CRC` wins for the half it writes (host writes come last); the
other half takes the engine's new value. The same holds for `CRCPOLY_X`
(nothing in the engine writes it).

Ethernet: polynomial `0x04C1`/`0x1DB7`, both halves preset to `0xFFFF`,
bits fed in wire order (each byte LSB first). The FCS is `~{V, H}` sent bit
31 first; after a good frame and its FCS, `{V, H}` = `0xC704DD7B`
(`sw/tests/test_crc32.py:test_ethernet_crc_matches_zlib_and_residue`).
`eth_tx_fcs.pasm` and `eth_rx_fcs.pasm` generate and check the FCS on chip.

### 2.4 FIFOs and shift registers

- `IN` shifts bits into `ISR`, by default MSB-first (shift left, new bits at
  bit 0). `SHIFT.IN_RIGHT` shifts right instead (new bits enter at bit 15).
- `OUT` takes bits from `OSR`, by default from bit 15 (shift left).
  `SHIFT.OUT_RIGHT` takes them from bit 0.
- **Autopush:** after an `IN` that brings the ISR count to `PUSH_THRESH` or
  more, the ISR is pushed and cleared in the same instruction. If the RX FIFO
  is full, the IN stalls instead.
- **Autopull:** before an `OUT`, if the OSR count is at least `PULL_THRESH`,
  the OSR is refilled from the TX FIFO in the same instruction. If the FIFO is
  empty, the OUT stalls.

If the TX FIFO is full at the start of a clock, a host push is dropped and
sets `TX_OVERFLOW` even if the engine pulls a word on that clock
(`sw/tests/test_spec_clarifications.py:test_d1_host_push_into_full_tx_fifo_on_pull`).

The OSR count is the number of bits already shifted out: 0 means full, 16
means empty. `MOV` and `IN` from `OSR` read its current, shifted value and
change neither the OSR nor its count. A `pull` without `ifempty` replaces
the OSR whatever its count.

A threshold field of 0 means 16. Counts saturate at 16. `IN` without a push
adds n to the ISR count, and the ISR keeps the newest 16 bits
(`sw/tests/test_spec_clarifications.py:test_09_isr_count_saturates_and_isr_keeps_the_newest_bits`).
`OUT` from an empty OSR (count 16) gives zeros and the count stays 16
(`test_09_out_from_an_empty_osr_gives_zeros_and_count_stays_16`), provided
the shift direction is not changed part way through a word: if the host sets
or clears `SHIFT.OUT_RIGHT` between two `OUT`s, bits not yet shifted out in
the new direction remain, and the OSR can be nonzero at count 16 (found by
the ISA conformance proof, `formal/isa.sh`). Set the direction before the
word is pulled. `IN` takes
the low n bits of its source in order; `OUT` to X, Y or ISR writes its n bits
zero-extended (`test_09_narrow_values_keep_bit_order_and_are_zero_extended`).

### 2.5 Conditions, skip, wake and add

**Conditions.** `skip` and `wake` take a 5-bit condition code: bit 4 negates
it, bits 3-0 select it.

| Code | Syntax   | True when |
|------|----------|-----------|
| 0    | `x<y`    | X < Y, unsigned (`x>=y` is its negation) |
| 1    | `x==y`   | X == Y (`x!=y` is its negation) |
| 2    | `xneg`   | X bit 15 is 1 (X is negative, as a signed number) |
| 3    | `xodd`   | X bit 0 is 1 |
| 4    | `txdata` | the TX FIFO holds at least one word |
| 5    | `rxfull` | the RX FIFO is full |
| 6    | `pin`    | input pin `JMP_PIN` (absolute) is 1 |
| 7    | `osre`   | OSR count >= `PULL_THRESH` (the OSR is empty: the opposite of `jmp !osre`) |
| 8-15 | `flag n` | event flag n (0-7) is set. The flag is not cleared. |

Write `!` before a condition to negate it (`!pin`, `!flag 2`, `!txdata`).

**`skip cond`** (SET destination 6): when the condition holds, the next
instruction is **cancelled**: it does nothing (no jump, no register, pin,
FIFO or flag change, and a cancelled WAIT does not wait), but it still
takes its `1 + delay` ticks and still drives its side-set. So a program
takes the same time whichever way the condition goes, and a clock made
with side-set keeps its shape (formal block of `src/pe_engine.v`;
`formal/ni_timing.v`, theorem 1, run by `formal/ni_run.sh`). `skip` + `mov`
(or `set`, `in`, ...) makes that one instruction conditional. `skip` + `jmp`
is a conditional jump on any condition, and both outcomes reach their next
instruction after the same number of ticks.

A cancelled `wake` arms nothing, a cancelled `skip` cancels nothing, a
cancelled `page` arms nothing, and a cancelled instruction also drops a
WAKE condition armed before it
(`sw/tests/test_spec_clarifications.py:test_14_a_cancelled_wake_arms_nothing`,
`test_14_a_cancelled_skip_cancels_nothing`,
`test_14_a_cancelled_wait_drops_nothing_it_does_not_have`,
`test_14_cancelled_jmp_x_dec_and_blocking_pull_do_nothing`).

**`wake cond`** (SET destination 5): arms the condition for the next
instruction. If that instruction is a WAIT, it also completes on any
evaluation where the armed condition holds, as if its own condition had
held (same delay, same side-set). The wait's own condition is checked
first, so a flag it waits for is still cleared when it is the reason. The
armed condition is dropped when the next instruction completes or traps,
and by restart; a stalled WAIT keeps it. Instructions other than WAIT
ignore it, so a `skip` between `wake` and the WAIT drops it
(`test_14_a_wake_followed_by_skip_is_dropped_by_the_skip`). To tell
afterwards which condition ended the wait, test one of them (for example
`jmp pin` when `wake txdata` guards a pin wait).

Typical uses: `wake txdata` + `wait 0 pin 1` waits for "the device starts
talking or the host has something to send" (PS/2); `wake pin` (JMP_PIN =
chip select) + `wait 1 edge 0` waits for a clock edge but gives up when the
host deselects (SPI device).

**`mov x, x + src`** and **`mov y, y + src`** (MOV op 3 with destination
X or Y): add a source to the register, modulo 2^16. Subtract by adding the
complement: `mov y, ~y` then `mov x, x + y` gives X - Y - 1. Typical use:
measure a pulse with `mov x, ~time` at one edge and `mov x, x + time` at
the next (X = width - 1 ticks), then classify it with `skip x<y`.

### 2.6 Receive line decoding

Each engine has a line decoder (`src/pe_line.v`). With `LINECFG.EN` it
replaces that engine's view of input pins 12-14 (the host SPI pins, which
engines cannot use anyway):

| Pin | Signal |
|-----|--------|
| 12  | RX_BIT: the decoded, destuffed data bit, held |
| 13  | RX_CLK: toggles once per delivered bit or event |
| 14  | RX_EVT: stuff error, code violation or SE0; high until the next delivered bit |

**Clock recovery.** A 16-bit phase adds `BITINC` every clock. An accepted
edge on `RX_PIN` re-synchronises it: to 0 (a bit boundary) for NRZ and NRZI
(only falling edges with `SYNC_FALL`) and for biphase-mark edges outside the
mid-bit window; to 0x8000 for Manchester edges inside the mid-bit window
(phase 0x4000-0xBFFF). After a code violation the next edge is accepted
regardless of phase. For Manchester, that edge establishes the mid-bit
phase and the window applies again immediately. The sample target is
`SAMPLE` × 256. Other line codes sample on the crossing clock. Manchester
reports results as follows.

**Manchester result ordering.** At enable the receiver looks for its first
edge at any phase. It tests an edge against the phase at the start of the
clock. An accepted edge sets the base to 0x8000 before that clock's increment.
Each accepted edge at nonzero rate supplies one result, with the level on
that edge. Crossing 0xC000 on a step closes one window. If that window
had no accepted edge, it supplies one missing-transition result. A step
from a newly accepted edge can close its own window, which already has
its transition. A first-half sample before the first edge or window close
reports a violation for the absent preceding transition.

Threshold crossings include the end and exclude the start of the phase
step, including through wrap. A bit is due when the step from the accepted
edge or a later step crosses the target. For `SAMPLE` = 0x80 it is due on
the edge. For 0x81–0xBF it is also due on the edge if the starting phase
was already at or past the target and below 0xC000. For 0x80–0xBF an empty
window's violation is due at close. With RX held low, `INV` off,
`BITINC` = 0x1000 and `SAMPLE` = 0xA0, enabled clock 10 crosses the
target and clock 12 reports the violation (`formal/manchester.md`). At
other targets a miss is due at the first crossing at or after close,
possibly in the same step.

If a new result arrives while an older one is pending, the older one
uses that clock's sample slot. If the new result is already due, it uses
the next clock with nonzero BITINC. Otherwise it waits for its own target
or the arrival of another result. A live SAMPLE write moves the threshold
for subsequent clocks. It preserves the pending result's level, validity
and any deadline already reached. Passing a target a second time without
another result cannot deliver the same bit twice. With BITINC zero, an
accepted edge can rephase the receiver, but makes no new result. A
pending result survives until the bit clock runs again. Disabling the
decoder discards pending results. If the clock that accepts an edge also
delivers an older violation, the new edge establishes phase immediately.
SE0 has priority on the output and in the sticky event flags. The
missing-transition check still determines reacquisition and LOCKED.
These rules are checked by `sw/tests/test_review_fixes_engine.py`
(`test_manchester_early_sample`, `test_fractional_manchester`,
`test_manchester_resync`, `test_manchester_pending`,
`test_manchester_rate_resume`; the same cases on the RTL in
`test/test_engine_review_rtl.py`) and proven against a reference monitor
of this section ([formal/manchester.md](../formal/manchester.md)).

The [formal proof](../formal/manchester.md) assumes Manchester is selected
whenever the decoder is enabled. If the selected pin level after `INV`
stays low on every clock since reset, every RX_CLK toggle carries RX_EVT.

**Decoding.** NRZ: the level. NRZI and biphase-mark: 1 when the level equals
the level at the previous sample (no transition between samples; for
biphase-mark, sampled after the mid-bit point, that means a mid-bit
transition). Manchester: the level after the mid-bit transition (`INV` for
the other convention). A Manchester sample in the first half of the next
bit delivers the level from the preceding mid-bit edge. A Manchester or
biphase-mark bit without its transition is a code violation. With `SE0`,
RX_PIN and RX_PIN + 1 (mod 16) both low at the sample is an SE0 event.
After SE0 the NRZI comparison starts from the idle level (RX_PIN high,
adjusted by `INV`) (`sw/tests/test_review_fixes_engine.py:test_nrzi_after_se0`).

**Destuffing.** With `STUFF` = n (1-7), after n equal bits (only 1s with
`ONES`) the next bit must differ and is dropped; if it does not differ, that
is a stuff error. Either way the dropped bit starts a new run of length 1,
so on an NRZ line stuck at 0 with `STUFF` = 2 and `ONES` off the decoder
delivers 0, 0, then alternates stuff error, 0, stuff error, 0. After any
event, 1s do not count toward a stuff check until a 0 is delivered (CAN's
SOF, USB's SYNC, an HDLC flag's last bit), so an idle line of 1s is not a
stream of errors. For Manchester, the run also restarts at that first 0
(`sw/tests/test_review_fixes_engine.py:test_manchester_stuff_restart`;
`sw/tests/test_line.py:test_nrzi_unstuff_hdlc_style`).

**Timing.** All three outputs are registers. The decoder sees the same
synchronised inputs as the engines (`PIN_IN`, two flops after the pad, or
the loopback view). A bit or event delivered in clock t is visible at the
outputs at the end of clock t and to an engine instruction in clock t + 1
(model and RTL compared every clock: `test/test_cosim.py:test_lockstep_line`).
Edge detection compares the selected pin level after `INV` on consecutive
clocks. Changing `INV` while enabled can create an edge on a constant pin.
SE0 tests whether both raw pins are low, regardless of `INV`.

**LOCKED** (LINESTAT[3]) is 1 when an edge was accepted within the last 8
samples and, for Manchester and biphase-mark, the last sample was not a
code violation. NRZ and NRZI have no code violations, so for them only the
edge rule applies: a line that stops toggling unlocks after 8 bit times
(`sw/tests/test_line.py:test_locked`).

**Enabling and corner values.** While `EN` = 0 the decoder tracks the level
of the configured RX_PIN and holds its phase at 0, so write `LINECFG` with
the new RX_PIN and `EN` = 0 first, then with `EN` = 1. Enabling in one write
is allowed but in its first clock the decoder compares the new pin with the
old pin's level: it may see one false edge (a re-sync) and, for NRZI and
biphase-mark, decode the first bit wrongly. With `SAMPLE` = 0 the target
crossing is the wrap past 0xFFFF. In Manchester mode a wrap can have no
result to report. An accepted edge or empty window can force a pending result
out before wrap. If both results are due on the wrap clock, the younger
one waits for the next clock with nonzero `BITINC`. `BITINC` = 0 never
samples: no bits and no events are delivered (the phase only moves by
re-syncs). Host writes to LINECFG, BITINC and LINEPH take effect in the next
clock (`sw/tests/test_review_fixes_engine.py:test_manchester_rate_resume`).

Every delivered bit or event toggles RX_CLK, so a loop of `wait any edge 1`
(or alternating `wait 1 pin 1` / `wait 0 pin 1`) and `in pins, 1` with
`IN_BASE` = 12 receives one bit per pass, and `jmp pin` with `JMP_PIN` = 14
catches events. Firmware: `usb_fs_rx.pasm`, `eth_rx_line.pasm`,
`can_rx_line.pasm`.

## 3. Instruction encoding

Every instruction is 16 bits:

```
15 14 13 | 12 11 10 9 8 | 7 6 5 4 3 2 1 0
 opcode  | side / delay |    operands
```

The top `SIDE_COUNT` bits of [12:8] are the side-set value. The rest are the
delay: 0-31 with no side-set, then 0-15, 0-7 or 0-3 with 1, 2 or 3
side-set bits. Bit counts written `n` below are encoded in
[3:0], with 0 meaning 16.

| Op  | Name      | Operands |
|-----|-----------|----------|
| 000 | JMP       | [7:5] cond, [4:0] addr (word 0-31 of the page) |
| 001 | WAIT      | [7] pol, [6:5] src, [4] T, [3:0] index |
| 010 | IN        | [7:5] src, [3:0] n |
| 011 | OUT       | [7:5] dst, [3:0] n |
| 100 | PUSH/PULL | [7] 0 = push, 1 = pull; [6] if-full/if-empty; [5] block; [4] = 0. With [4] = 1: `mput`/`mget` (below) |
| 101 | MOV       | [7:5] dst, [4:3] op, [2:0] src |
| 110 | JMP       | [7:5] cond, [4:0] addr (word 32 + addr of the page) |
| 111 | SET       | [7:5] dst, [4:0] imm |

Opcodes 000 and 110 are the same JMP; the opcode supplies bit 5 of the
target, so a jump reaches any of the 64 words of its page ("Program memory
and pages", below). The assembler picks the opcode from the target.
`OUT PC` and `MOV PC` use the low 6 bits of their value as the word in the
page.

### JMP conditions

| cond | Syntax  | Jump when |
|------|---------|-----------|
| 0    | (none)  | always |
| 1    | `!x`    | X == 0 |
| 2    | `x--`   | X != 0 (X is decremented either way) |
| 3    | `!y`    | Y == 0 |
| 4    | `y--`   | Y != 0 (Y is decremented either way) |
| 5    | `x!=y`  | X != Y |
| 6    | `pin`   | input pin `JMP_PIN` (absolute) is 1 |
| 7    | `!osre` | OSR count < `PULL_THRESH` |

### WAIT sources

| src | Syntax  | Condition |
|-----|---------|-----------|
| 0   | `gpio`  | absolute pin `index` == pol |
| 1   | `pin`   | pin `(IN_BASE + index) mod 16` == pol |
| 2   | `flag`  | event flag `index[2:0]` == pol (`index[3]` is ignored). When pol = 1, the flag is cleared as the wait completes. |
| 3   | `edge`  | `index[2:0]` selects pin `(IN_BASE + index[2:0]) mod 16`. With `index[3]` = 0: the pin has been seen at `!pol` and is now `pol`, both during this WAIT. With `index[3]` = 1 (**any edge**, assembler `wait any edge n`): the pin differs from the level it had on this WAIT's first evaluation; `pol` is ignored. |

The modulo applies to `pin` and `edge` waits alike
(`sw/tests/test_spec_clarifications.py:test_05_wait_pin_and_edge_index_wrap_mod_16`).
With `T` = 1 (assembler suffix `timeout`) the wait can trap, see 2.2.

The first evaluation of an any-edge WAIT records the pin level and arms the
wait, so it never completes on that evaluation. An edge that is already
visible then counts as the starting level. If the host replaces a stalled
edge WAIT with one selecting a different pin or edge condition, the new
condition starts on its first evaluation after the fetch freeze
(`sw/tests/test_review_fixes_engine.py:test_replaced_edge_wait`). A write
that changes `IN_BASE` also starts a fresh observation on the next
evaluation; a `PINMAP` write that keeps `IN_BASE` does not
(`test_remapped_edge_wait`, same file). Restart clears the armed bit and
the recorded level.

### Sources (IN [7:5] and MOV [2:0])

`0 PINS` (inputs rotated right by `IN_BASE`), `1 X`, `2 Y`, `3 NULL` (zeros),
`4 CRC` (`V`, or the FCS view with `CRC_FCS`), `5 TIME`, `6 ISR`, `7 OSR`.
`IN` uses the low n bits.

### OUT destinations

`0 PINS` (n bits at `OUT_BASE`), `1 X`, `2 Y`, `3 NULL`, `4 PINDIRS`
(n bits at `OUT_BASE`), `5 PC`, `6 ISR` (count becomes n), `7` discards like
NULL (the assembler does not emit it;
`sw/tests/test_spec_clarifications.py:test_14_reserved_encodings`).

### MOV destinations and ops

Destinations: `0 PINS` (the low `OUT_COUNT` bits of the value at `OUT_BASE`), `1 X`, `2 Y`,
`3 CRC` (`V`), `4 PINDIRS` (`OUT_COUNT` bits at `OUT_BASE`), `5 PC`,
`6 ISR` (count = 0), `7 OSR` (count = 0).

Ops: `0` none, `1` invert (`~`), `2` bit-reverse (`::`), `3`: with
destination PINS, late (the pads change half a clock later, see section 1);
with X or Y, add (`mov x, x + src`, see 2.5); with CRC, swap the CRC's
halves (`mov crc, crc swap`, see 2.3); with any other destination it acts
as none (`test_14_reserved_encodings`).

### SET destinations

`0 PINS` (`SET_COUNT` bits at `SET_BASE`), `1 X`, `2 Y`, `3 FLAG`
(imm[4] = 0 sets flag imm[2:0], imm[4] = 1 clears it; imm[3] is ignored),
`4 PINDIRS` (`SET_COUNT` bits at `SET_BASE`), `5 WAKE` (imm = condition,
see 2.5), `6 SKIP` (imm = condition), `7 PAGE`: `page n` (imm[2:0] = n,
below).

### Program memory and pages

The PC has 9 bits: 8 pages of 64 words. A jump stays in the current page:
JMP's 6-bit target, and the low 6 bits of `out pc`/`mov pc`, select a word in
the page of the jumping instruction. `page n` arms page n for the next
instruction only, like WAKE. If that instruction jumps (JMP, `out pc`,
`mov pc`), the target is in page n instead of the current page. So a far
jump is `page n` then `jmp`: two instructions, one extra tick, constant time
(the assembler's `ljmp` writes the pair and never inserts one by itself;
`sw/tests/test_asm.py:test_pages_and_ljmp`, on the RTL
`test/test.py:test_v5_pages_and_wide_ram`). The trap address is a full
9-bit PC (2.2).

`page n` arms page n when it completes, not when it is cancelled by a SKIP.
The next instruction to complete or trap disarms it, whether or not that
instruction jumps. Delay ticks and stalls do not disarm it: a stalled
`wait` keeps it until the wait completes, and a trap disarms it. A restart
clears it.

`ORIGIN` (`PROG[3:0]` × 4) offsets within the page: the fetched word is
`{PC[8:6], (PC[5:0] + ORIGIN) mod 64}`. Jump targets are relative to
`ORIGIN`, so a program of up to 64 words runs unchanged at any `ORIGIN`. A
longer program uses `ORIGIN` = 0. `PCn` and the PC in `STATUS` are relative
to `ORIGIN` too: they give the word's index in the program. A restart sets
the PC to 0, the program's first word, whatever `WRAP_BOTTOM` is.

A `skip` before `page n` + `jmp` cancels only the `page`. The `jmp` then
goes to its word in the current page.

### PUSH / PULL

- `PUSH`: with if-full, does nothing unless the ISR count is at least
  `PUSH_THRESH`. If the RX FIFO is full it stalls when blocking; otherwise the
  data is dropped and `RX_OVERFLOW` is set. The ISR and its count are cleared.
- `PULL`: with if-empty, does nothing unless the OSR count is at least
  `PULL_THRESH`. If the TX FIFO is empty it stalls when blocking; otherwise
  `OSR = X`. The OSR count is cleared.

- **Bit 4 set: `mput` / `mget`** (the shared MAC, section 8):
  `mput r, src` ([7] = 0, [6:5] src: X, Y, TIME, ISR, [3:0] command r) and
  `mget dst, q` ([7] = 1, [6:5] dst: X, Y, ISR (count 16), OSR (count 0),
  [3:0] result q). Both stall while the MAC is busy and complete in one tick
  otherwise. On an engine that is not `MAC_CTRL.OWNER`, or with `EN` = 0,
  they complete at once and do nothing (`mget` gives 0).

### Pin writes

Writing n bits at base b sets pin `(b + k) mod 16` to bit k of the value.
For side-set, bit k of the side value goes to `SIDE_BASE + k`. Side-set and
the instruction's own pin write in the same tick reach the pins on the same
clock edge, unless the write is `late`. Within one engine, side-set wins over the instruction's own pin write, and
the `DIFF` mirror (section 1) is applied after that. Across engines, engine
2 wins over engine 1 and engine 1 over engine 0, and a host write to
`PIN_OUT` or `PIN_OE` wins over all of them (`PIN_SET` and `PIN_CLR` win
only on the pins they name)
(`sw/tests/test_spec_clarifications.py:test_07_the_last_writer_of_a_pin_decides_its_late_flag`,
`test_06_host_and_other_engine_can_still_write_the_pair_pin`; all three
engines: `test/test_cosim.py:test_lockstep_features`).

### Event flags

There are 8 shared flags. Engines change them with `set flag`, `clr flag`
and `WAIT flag` (auto-clear). Every engine reads the flags as they were
before the clock, so an engine does not see another engine's change in the
same tick (`sw/tests/test_spec_clarifications.py:test_12_engine_1_does_not_see_engine_0s_flag_in_the_same_tick`).
Engine 0's changes apply first, then engine 1's, then engine 2's, then a
host write to `FLAGS`, `FLAG_SET` or `FLAG_CLR`. A WAIT whose auto-clear is
undone by the host still completes
(`test_12_host_flag_write_applies_after_both_engines`;
`test/test_cosim.py:test_engine2_flag_priority`).

## 3a. Packet RAM and DMA

The packet RAM holds 1,024 16-bit words. The host reaches it through
`RAM_ADDR` (10 bits) and the `RAM_DATA` port: a write stores the word at
`RAM_ADDR` and increments it; a read returns the word at `RAM_ADDR` and
increments it when the word commits (an aborted read does not advance)
(`test/test.py:test_v5_pages_and_wide_ram`, at word 900). `RAM_ADDR` wraps
at 1,024. The
contents are undefined at power-up and are not cleared by reset (Overview).

**One port.** The RAM is a single-port synchronous SRAM: one access per
clock, read data a clock after the address. Users take the port in this
order: the host (a `RAM_DATA` write, or the pre-read the SPI slave makes in
the clock before it loads a `RAM_DATA` read word, section 4), then DMA
channel 0, 1 and 2, then the MAC (section 8). The priority is fixed, so
channel 0 moving a word every clock (an engine at CLKDIV 0 that takes a
word a clock) starves channels 1 and 2 and the MAC for as long as it does.
The clock in which the SPI
shifter loads the word is free for the DMA
(`sw/tests/test_review_fixes_host.py:test_a14_only_pre_read_owns_the_sram_slot`,
`test/test.py:test_ram_read_arbitration_slot`).

Each engine has one DMA channel (channel c serves engine c) that moves words
between the RAM and that engine's FIFOs with no host involvement. A channel
is `{DIR, COUNT, ADDR}`: `DMAn_ADDR` (0x72, 0x74; channel 2 at 0x72 with
`BANK.ENG`) holds [9:0] ADDR and [15] DIR (1 = RX), and `DMAn_COUNT` (0x73,
0x75; channel 2 at 0x73 with `BANK.ENG`) holds [10:0] COUNT.

- **TX** (`DIR` = 0): RAM to TX FIFO. A transfer happens when the TX FIFO
  has room (it held fewer than 4 words at the start of the clock, counting
  a word that lands in this clock), the host is not writing that engine's
  FIFO port, and no higher user has the RAM in the same clock. The transfer
  reads the RAM in that clock and the word enters the TX FIFO at the end of
  the next one; a channel still moves one word per clock
  (`sw/tests/test_spec_clarifications.py:test_08_host_dma_write_in_a_transfer_clock_keeps_the_transfer`).
  A host write to the FIFO port in the clock a DMA word lands is dropped and
  sets `TX_OVERFLOW`, as if the FIFO were full.
- **RX** (`DIR` = 1): RX FIFO to RAM. A transfer happens when the RX FIFO
  held at least one word at the start of the clock, the host is not
  committing a read of that FIFO port, and no higher user has the RAM in the
  same clock (`test/test_cosim.py:test_rx_dma_channel_word`).

A channel is active while `COUNT` is non-zero. Each transfer moves one word,
increments `ADDR` (mod 1,024) and decrements `COUNT`. A `COUNT` of 0x7FF
never decrements: the channel runs forever as a ring buffer, and the host
follows `ADDR` (used for continuous capture, e.g. the USB sniffer). At most
one transfer happens per clock: channel 0 goes first if it can transfer,
otherwise channel 1, otherwise channel 2.

**Short form for channels 0 and 1.** `DMA0` (0x6A) and `DMA1` (0x6B) set up
a channel in one write: [6:0] ADDR (words 0-127), [14:7] COUNT, [15] DIR. A
COUNT of 255 means forever (0x7FF). A channel set up this way stays in words
0-127: ADDR wraps from 127 to 0. A later `DMAn_ADDR` write takes it out of
that window. Reading 0x6A/0x6B gives ADDR[6:0], COUNT as 255 for forever and
otherwise at most 254, and DIR.

**Host writes during a transfer.** A host write to a channel register in the
same clock as that channel's transfer does not stop the transfer: the word
still moves. A `DMA0`/`DMA1` write replaces ADDR, COUNT and DIR; a
`DMAn_ADDR` or `DMAn_COUNT` write replaces only the fields it writes, and the
other field still advances
(`sw/tests/test_spec_clarifications.py:test_08_host_dma_write_in_a_transfer_clock_keeps_the_transfer`).
FLUSH empties the FIFOs after any transfer in that clock: a TX word landing
at the flush is discarded, and a word read in that clock lands in the next
one (`sw/tests/test_review_fixes_host.py:test_a13_flush_on_tx_dma_grant`,
`test/test_cosim.py:test_a13_flush_on_tx_dma_grant`). The engine's own FIFO
operations in the same clock happen as usual, so a TX transfer and an engine
pull, or an RX transfer and an engine push, can coincide. Restarting an
engine does not affect its channel.

## 4. Host interface

SPI mode 0, MSB first. A transaction:

```
CS_N low, command byte {R/W (1 = read), addr[6:0]}, then 16-bit words, CS_N high
```

Each word is read from or written to `addr`. The address then increments
(from 0x7F to 0x00), except at the streaming ports (`RAM_DATA`, and the
FIFO port at offset `0xF` of an engine block while `BANK.EXT` is clear), so
a burst can stream data. With `BANK.EXT` set, or at the absent engine 3's
block, offset `0xF` is an ordinary address and a burst moves past it
(`sw/tests/test_review_fixes_host.py:test_a10_burst_crosses_reserved_fifo_offset`,
`test/test.py:test_a10_banked_streaming_ports`). A write takes effect when
the 16th bit of the word is clocked; a write word cut short by `CS_N` is
dropped (`sw/tests/test_review_fixes_host.py:test_a3_aborted_write_emits_no_bus_strobe`).

For reads, the SCK falling edge after the command byte starts loading the
first word, and each later word is loaded on the falling edge that starts
it. Sample `MISO` on the next rising edge. No dummy bytes are needed. A read
word is the register's value at that falling edge
(`test/test.py:test_spi_read_snapshot`). For `RAM_DATA`, the SPI slave
reads the RAM at `RAM_ADDR` in the clock before it loads the word (the
pre-read), and each pre-read returns the current word; a pre-read whose
word is never clocked out (`CS_N` rises first) costs only that clock
(`sw/tests/test_review_fixes_host.py:test_a2_ram_snapshot_after_each_pre_read`).

A read of a FIFO port pops the RX FIFO only when the 16th bit of the word
has been clocked, and only if the FIFO held data when the word started. A
read that is cut short leaves the data in the FIFO, and an empty FIFO reads
as 0 without losing a word that arrives during the read. If the RX FIFO is
empty at the start of the read-load clock, the host loads 0 and the commit
pops nothing even if the engine pushes the first word on that load clock
(`sw/tests/test_spec_clarifications.py:test_d2_empty_rx_load_on_first_push`).
If RX DMA or FLUSH takes the loaded head before the commit, the host still receives its
snapshot and the commit leaves the next FIFO word in place
(`sw/tests/test_review_fixes_host.py:test_a1_commit_only_pops_the_loaded_head`,
`test/test_cosim.py:test_a1_fifo_commit_after_rx_dma`).

### SPI timing requirements

| Signal interval | Minimum (core clocks) |
|-----------------|----------------------:|
| SCK high | 4 |
| SCK low | 4 |
| `CS_N` high between frames | 1 |

The maximum SCK rate is `clk / 8`. Hold `CS_N` low through the final SCK
falling edge of the frame. In-spec timing passes
(`test/test.py:test_a2_ram_read_at_max_sck`, `test_a2_ram_miso_at_physical_rise`,
`test_spi_uneven_sck` with each half 4 to 7 clocks, `test_a3_cs_gap_one_clock`);
the out-of-spec cases are expected to fail (`test_a2_ram_read_short_sck_high`,
`test_a2_ram_miso_at_physical_rise_short_phase`,
`test_a3_cs_gap_between_sampling_edges`).

The four-clock high phase gives the sampled rising edge time to update the
bit counter and read address before the RAM pre-read. After SCK falls, the
low phase allows up to one clock to sample the fall, one to read the SRAM,
one to load the SPI shifter, and one for MISO to settle before the host
samples it. A full clock of `CS_N` high lets the input sampler capture a
high level. The two-stage synchronizer passes that sample to the frame
logic, which clears the bit counter and data phase.

### Register map

Addresses not listed (0x7E, 0x7F), write-only registers and the
instruction-memory window read 0; writes to read-only registers are ignored
(`sw/tests/test_spec_clarifications.py:test_13_write_only_and_unused_addresses_read_0_ctrl_reads_only_its_levels`,
`test_13_writes_to_read_only_registers_are_ignored`).

| Addr        | Name     | Description |
|-------------|----------|-------------|
| 0x00-0x3F   | IMEM     | write only: instruction memory word `addr` of page `IMEM_PAGE`, of the engines selected by `IMEM_SEL`. A write to the memory of an enabled engine stops that engine for the next clock (2.1). |
| 0x40 + 16e  | engine e block, below | engine 0 at 0x40, engine 1 at 0x50. With `BANK.ENG` = 1: engine 2 at 0x40 (its FIFO port 0x4F); 0x50-0x5F (engine 3) reads 0 and ignores writes. |
| 0x60        | CTRL     | [0] EN0, [1] EN1, [2] LOOPBACK (these three read back). Write-only pulses, acting on the clock after the write: [4] RESTART0, [5] RESTART1, [6] STEP0, [7] STEP1, [8] FLUSH0, [9] FLUSH1, [10] RESTART2 (so one write restarts all three engines on the same clock); [11] is ignored. |
| 0x61        | FLAGS    | [7:0] event flags |
| 0x62        | PIN_IN   | read only: the synchronised inputs, or the loopback view (section 1) |
| 0x63        | PIN_OUT  | |
| 0x64        | PIN_OE   | |
| 0x65        | ID       | read only: `0x5045` ("PE") |
| 0x66        | PIN_SET  | write only: `PIN_OUT \|= value` |
| 0x67        | PIN_CLR  | write only: `PIN_OUT &= ~value` |
| 0x68        | RAM_ADDR | [9:0] packet RAM address for the host port |
| 0x69        | RAM_DATA | packet RAM port (streaming, see 3a) |
| 0x6A        | DMA0     | channel 0, short form (3a): [6:0] ADDR, [14:7] COUNT (255 = forever), [15] DIR (1 = RX) |
| 0x6B        | DMA1     | channel 1, same layout |
| 0x6C        | FLAG_SET | write only: `FLAGS \|= value[7:0]` |
| 0x6D        | FLAG_CLR | write only: `FLAGS &= ~value[7:0]` |
| 0x6E        | VERSION  | read only: `0x0005` |
| 0x6F        | PIN_LATE | read only: pins whose last value write was late (section 1) |
| 0x70        | IMEM_SEL | [0] engine 0, [1] engine 1, [2] engine 2: the instruction memories an `IMEM` write reaches. Reset 3 (engines 0 and 1). |
| 0x71        | IMEM_PAGE | [2:0]: the 64-word page that the `IMEM` window writes. Reset 0. |
| 0x72, 0x74  | DMA0_ADDR, DMA1_ADDR | [9:0] ADDR, [15] DIR (3a). With `BANK.ENG`: 0x72 is channel 2; 0x74 reads 0 and ignores writes. |
| 0x73, 0x75  | DMA0_COUNT, DMA1_COUNT | [10:0] COUNT; 0x7FF never runs out. With `BANK.ENG`: 0x73 is channel 2; 0x75 reads 0 and ignores writes. |
| 0x76, 0x77  | PC0, PC1 | read only: the engine's 9-bit PC, relative to `ORIGIN`. With `BANK.ENG`: 0x76 is PC2; 0x77 reads 0. |
| 0x78        | BANK     | [0] ENG: 0x40-0x5F and 0x72-0x77 address engine and channel 2 (above). [1] EXT: the engine blocks address extension registers (below). With both bits set: engine 2's extension registers at 0x40. Reset 0. |
| 0x79        | CTRL2    | CTRL's layout for engine 2: [0] EN2 (reads back; [1] reads 0). Write-only pulses: [4] RESTART2, [6] STEP2, [8] FLUSH2. Reset 0. |
| 0x7A        | MAC_CTRL | [1:0] OWNER engine (0-2; 3 names no engine), [2] EN, [15] BUSY (read only). A write aborts a running command. Reset 0. |
| 0x7B, 0x7C  | MAC_ACC0, MAC_ACC1 | read only: the accumulator [15:0], [31:16] |
| 0x7D        | FEATURES | read only: [0] CRC32, [1] MAC, [2] LINE, [5:3] number of engines, [7:6] RAM size (0 = 1,024 words). Reads 0x001F. |

Engine block offsets:

| Off | Name     | Reset  | Fields |
|-----|----------|--------|--------|
| 0x0 | CLKDIV   | 0      | 16 bits: tick every CLKDIV+1 clocks (1 to 65,536) |
| 0x1 | PROG     | 0xFC00 | [3:0] ORIGIN / 4, [9:4] WRAP_BOTTOM[5:0], [15:10] WRAP_TOP[5:0] |
| 0x2 | PINMAP   | 0      | [3:0] OUT_BASE, [7:4] SET_BASE, [11:8] SIDE_BASE, [15:12] IN_BASE |
| 0x3 | PINCFG   | 0      | [3:0] OUT_COUNT (0 = 16), [6:4] SET_COUNT (0-5; 6 and 7 act as 5), [8:7] SIDE_COUNT (0-3), [9] SIDE_PINDIR, [10] DIFF, [11] reads 0, [15:12] JMP_PIN |
| 0x4 | SHIFT    | 0      | [0] IN_RIGHT, [1] OUT_RIGHT, [2] AUTOPUSH, [3] AUTOPULL, [7:4] PUSH_THRESH, [11:8] PULL_THRESH, [12] CRC_IN, [13] CRC_OUT, [14] CRC32, [15] CRC_FCS (2.3) |
| 0x5 | TIMEOUT  | 0xFFFF | wait timeout, in stalled evaluations (2.2) |
| 0x6 | TRAP     | 0      | [8:0] trap address, [11:9] WRAP_TOP[8:6], [14:12] WRAP_BOTTOM[8:6]; [15] reads 0 |
| 0x7 | CRCPOLY  | 0      | |
| 0x8 | CRC      | 0      | read/write (`V`) |
| 0x9 | X        | 0      | read/write |
| 0xA | Y        | 0      | read/write |
| 0xB | ISR      | 0      | read only |
| 0xC | OSR      | 0      | read only |
| 0xD | STATUS   | 0      | [4:0] PC[4:0], [15] PC[5] (the full PC is in PCn), [7:5] TX level, [10:8] RX level, [11] STALLED, [12] TIMED_OUT, [13] RX_OVERFLOW, [14] TX_OVERFLOW. Write 1 to bits 12-14 to clear them. A clear in the clock the engine raises TIMED_OUT or RX_OVERFLOW leaves the bit set: the new event wins (`sw/tests/test_spec_clarifications.py:test_11_clearing_a_sticky_bit_in_the_clock_it_is_raised_loses_it`, `sw/tests/test_crc32.py:test_sticky_bit_race_every_offset`). TX_OVERFLOW comes from the host only, so it has no such race. |
| 0xE | TIME     | 0      | read only |
| 0xF | FIFO     | -      | write: push to the TX FIFO (dropped and `TX_OVERFLOW` set when full, or when a DMA word lands in the same clock). Read: pop the RX FIFO (0 when empty). |

(Reset values: `sw/tests/test_spec_clarifications.py:test_03_reset_values_of_read_only_engine_registers`,
`test/test.py:test_power_up_quiet`.)

Reserved bits `PINCFG[11]` and `TRAP[15]` always read 0, so writing `0xFFFF`
to both registers reads back as `0xF7FF` and `0x7FFF`, respectively
(`sw/tests/test_spec_clarifications.py:test_d5_pincfg_and_trap_reserved_bits_read_zero`).

**Extension registers** (the engine block's offsets with `BANK.EXT` = 1;
with `BANK` = 3, the 0x40 block's are engine 2's; other offsets read 0 and
ignore writes, and the FIFO port has no effect):

| Off | Name      | Reset | Fields |
|-----|-----------|-------|--------|
| 0x0 | LINECFG   | 0     | receive line decoder (2.6): [3:0] RX_PIN, [4] EN, [6:5] CODE (0 NRZ, 1 NRZI, 2 Manchester, 3 biphase-mark), [7] INV, [10:8] STUFF n (0 = off), [11] ONES (count only 1s: USB, HDLC; else either level: CAN), [12] SE0 (also watch RX_PIN + 1), [13] SYNC_FALL (re-sync only on falling edges: CAN) |
| 0x1 | BITINC    | 0     | phase increment per clock: bit rate = clk x BITINC / 65536 |
| 0x2 | LINEPH    | 0     | [7:0] SAMPLE, the sample point in 1/256 bit |
| 0x3 | LINESTAT  | 0     | [0] STUFF_ERR, [1] CODE_VIOL, [2] SE0 (write 1 to clear; an event in the same clock wins: `sw/tests/test_line.py:test_line_registers_and_stat_race`), [3] LOCKED (read only) |
| 0x7 | CRCPOLY_X | 0     | the CRC polynomial's low half (2.3) |
| 0x8 | CRC_X     | 0     | the CRC's low half `H`, read/write (2.3) |

**Restart** resets PC, the delay counter, ISR and OSR (both 0; OSR count 16,
empty), the timeout counter, the edge-armed bit and recorded level, the armed
WAKE condition and page, a pending SKIP cancel, `STALLED`, TIME and the
clock divider. It keeps X, Y, both CRC halves, the configuration, the FIFO
contents and the sticky bits (`TIMED_OUT`, `RX_OVERFLOW`, `TX_OVERFLOW`)
(`sw/tests/test_spec_clarifications.py:test_03_restart_keeps_fifos_and_sticky_bits_and_zeroes_isr_osr`).
It does not affect the DMA channels or the MAC. **Step** runs one tick of a
disabled engine (2.1). **Flush** empties both FIFOs of an engine (3a).
A host TX push on the clock when that engine's `FLUSH` pulse acts is discarded
(`sw/tests/test_spec_clarifications.py:test_d3_flush_discards_same_clock_host_push`).

## 8. The shared multiply-accumulate unit

`src/pe_mac.v`; model `sw/pemu/model.py` (`Mac`), compared clock for clock
(`test/test_cosim.py:test_lockstep_random` makes every busy command and a
GIVE; `test_recogniser_lockstep`). One unit beside the engines: a 40-bit
accumulator `ACC`, a 17-bit operand register `A`, three 10-bit packet-RAM
pointers `PA`, `PB`, `PW`, a 10-bit `CFG`, and the result registers `RDQ`
and `LGQ`. It reads and writes the packet RAM as its **last** user (host >
DMA0 > DMA1 > DMA2 > MAC): it gets the port only in a clock no user above
takes it, and nothing above depends on it (`pe_dma` has no MAC input).

### 8.1 Ownership and host registers

| Addr | Name | Access | Reset | Fields |
|---|---|---|---|---|
| 0x7A | MAC_CTRL | read/write | 0 | [1:0] OWNER engine, [2] EN; [15] BUSY (read only); other bits read 0 |
| 0x7B | MAC_ACC0 | read only | 0 | ACC[15:0] |
| 0x7C | MAC_ACC1 | read only | 0 | ACC[31:16] |

Only the engine named by OWNER, and only while EN = 1, uses the unit. For
every other engine, and for all engines when EN = 0, `mput` completes at
once and does nothing and `mget` completes at once and gives 0: non-owners
never stall. **OWNER changes only by a host write or the owner's GIVE**
(`mput mac.give, src`, below): there is no run-time arbitration, so no
engine's timing depends on another engine's use of the unit. The owner's
own `mput`/`mget` timing does depend on RAM traffic: every clock the
unit's RAM access waits for the host or for any DMA channel, including
another engine's, adds one clock to `BUSY` (8.3, Contention). OWNER = 0, 1,
2 names that engine; OWNER = 3 names no engine (every `mput`/`mget` is a
no-op).

**A host write to MAC_CTRL abandons the command in progress** (intended:
it is the host's reset of the unit). In the clock of the write: a RAM
access the sequencer makes in that clock still happens (a WR or INC write
lands); an accumulate or a read result that lands in that clock still
updates ACC/RDQ/tmp; an `mput` the owner completes in that clock is
**ignored** (the engine still completes it: it saw the unit idle). From the
next clock the unit is idle; ACC, A, the pointers, CFG, RDQ and LGQ keep
their values, including any partial update a RUN made.

### 8.2 Instructions

Op 100 (PUSH/PULL) with bit 4 = 1:

```
mput r, src    [7] = 0, [6:5] src: 0 X, 1 Y, 2 TIME, 3 ISR;   [4] = 1;  [3:0] r
mget dst, q    [7] = 1, [6:5] dst: 0 X, 1 Y, 2 ISR, 3 OSR;    [4] = 1;  [3:0] q
```

Bits [12:8] are side-set/delay as for every instruction.

- **Stall.** On a tick where the owner evaluates `mput` or `mget` while the
  unit is BUSY, the instruction stalls like a blocking PULL (side-set is
  driven, PC holds, nothing else changes, it is retried next tick).
  Otherwise it completes in that tick.
- `mput r, src` gives the unit command r with the 16-bit value of src (TIME
  as the instruction reads it: before this tick's increment).
- `mget dst, q` writes result q to dst; ISR count becomes 16, OSR count 0.

**Exact timing.** An instruction on the tick at clock edge e is evaluated in
the clock before e and sees the unit's registers as they are during that
clock. If an `mput` with busy time B completes at edge t, the unit accepts
the command at edge t, BUSY = 1 during the B clocks after edge t, and the
command's results (ACC, RES, RDQ, LGQ, pointers, RAM) are in place at edge
t + B. B = 0 commands take effect at edge t. So an `mput`/`mget` evaluated
in one of those B clocks stalls; from edge t + B on it completes. With
CLKDIV = 0, an `mget` right after an `mput` stalls exactly B ticks, and
`mput ... [d]` with d >= B is never followed by a stall (uncontended).

### 8.3 Commands (`mput r`)

**Operand extension.** MULA takes a full 16-bit word for A. MUL and MACC
take a full 16-bit word for B (`sw/tests/test_review_fixes_model.py:test_a6_scalar_mac_operand_width`,
`test/test.py:test_a6_scalar_mac_operand_width`). A8 and B8 select packed
bytes only for the corresponding RAM streams in RUN. Each operand is
sign-extended to 17 bits, or zero-extended if UA (for A) or UB (for B) is
set. MULA samples UA when it accepts A. MUL and MACC sample UB when they
accept B. RUN extends each RAM operand as it is read (`mput` stalls while
BUSY, so CFG stays fixed during RUN). Products are exact (17 x 17 bits) and
ACC wraps modulo 2^40.

| r | Name | Effect | Busy clocks, uncontended |
|---|---|---|---|
| 0, 1, 2 | PA, PB, PW | pointer <- value[9:0] | 0 |
| 3 | CFG | value[9:0]: [4:0] S, [5] A8, [6] B8, [7] CLAMP8, [8] UA, [9] UB | 0 |
| 4 | BIAS | value[0] = 0: ACC <- sext40 {RAM[PA+1], RAM[PA]}, PA += 2. value[0] = 1: ACC <- 0, no RAM access | 3 (1) |
| 5 | RUN | n = value[9:0]: n times ACC += A_k * B_k, A_k from the stream at PA, B_k at PB | 2n + 3 (n = 0: 3) |
| 6 | WR | RAM[PW] <- value, PW += 1 | 2 |
| 7 | INC | RAM[a] += 1 (0xFFFF stays), a = value[9:0] | 3 |
| 8 | RD | RDQ <- RAM[a], a = value[9:0] | 2 |
| 9 | MULA | A <- value | 0 |
| 10, 11 | MUL, MACC | ACC <- (or +=) A * value | 2 |
| 12 | LOG | LGQ <- lg8(value) | 1 |
| 13 | GIVE | OWNER <- value[1:0]: the owner hands the unit to another engine. ACC, A, the pointers, CFG, RDQ and LGQ are kept. Only the owner can issue it (a non-owner's `mput` does nothing), and since `mput` stalls while BUSY it lands only on an idle unit. A host MAC_CTRL write in the same clock wins. The new owner's `mput`/`mget` act from the next clock | 0 |
| 14-15 | - | nothing | 0 |

Pointer arithmetic is modulo 1,024. **RUN streams:** without A8, A_k is the
word at PA and PA advances after each term; with A8 each word gives two
operands, low byte first, and PA advances after the high byte; if n is odd
the last word's high byte is unused and PA still advances past it (B, PB,
B8 likewise). Each term reads the RAM exactly twice (A, then B), even when
a byte comes from a word already read. The last A operand stays in A.
**lg8(x)** = 8 m + f, m the index of x's top 1 bit, f the three bits below
it (zeros below bit 0); lg8(0) = 0.

**Contention.** Every RAM access waits for a clock in which no user above
takes the port; each clock waited adds one clock to BUSY. The sequencer's
state, BUSY and the RAM request trace depend only on the commands, n, CFG
and the grants, never on an operand, a RAM word or ACC (proved:
`formal/mac_ct.v` via `formal/mac_run.sh`).

### 8.4 Results (`mget q`)

| q | Name | Value |
|---|---|---|
| 0 | RES | (ACC >>> S)[15:0]; with CLAMP8: 0 if negative, 255 if above 255 |
| 1, 2 | ACC0, ACC1 | ACC[15:0], ACC[31:16] |
| 3 | ACC2 | ACC[39:32] sign-extended |
| 4 | RDQ | the word the last RD read |
| 5 | LGQ | the last LOG result |
| 6-15 | - | 0 |

RES is always RES of the current ACC and CFG. Reset: everything 0, EN = 0.
Restarting an engine does not affect the unit. Assembler names: `mac.pa`,
`mac.pb`, `mac.pw`, `mac.cfg`, `mac.bias`, `mac.run`, `mac.wr`, `mac.inc`,
`mac.rd`, `mac.mula`, `mac.mul`, `mac.macc`, `mac.log`, `mac.give`; `mac.res`,
`mac.acc0`, `mac.acc1`, `mac.acc2`, `mac.rdq`, `mac.lgq`.

Timing proofs: in `formal/ni_timing.v` theorem 1, `mput`/`mget` are
decisions (BUSY and results free per copy); theorem 2 excludes them like a
blocking PULL. Firmware on it: `sw/pemu/nn/firmware.py`.
