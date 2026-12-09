# PEMU architecture and ISA reference

## At a glance

- Three **engines** each run their own program from a 512-word memory (8 pages of 64 words).
- The interval between instruction evaluations is calculable from the program path and configuration. Section 2.1 gives the exact timing of redirects, retries and timeouts.
- Eight opcodes: `JMP`, `WAIT`, `IN`, `OUT`, `PUSH`/`PULL`, `MOV`, `SET`. **Side-set** changes pins as part of any instruction, at no extra time.
- Each engine also has a CRC unit and FIFOs to the host; the engines share a packet RAM with DMA and a multiply-accumulate unit.

![One PEMU instruction: 3-bit opcode, 5 bits of side-set and delay, 8 bits of operands; the eight opcodes](figures/v5-encoding.svg)

**Try it:** write and run instructions in the [playground](playground/index.html). The full specification follows.

## Overview

PEMU is a programmable protocol emulator. Three small **engines**, each
with its own 512-word instruction SRAM (8 pages of 64 words), run programs
and drive or sample up to 16 pins with cycle-exact timing. A host (for
example the RP2040 on the Tiny Tapeout demo board) loads programs and moves
data over an SPI slave interface. A 1,024-word **packet RAM** with one DMA
channel per engine feeds the engines at wire speed, so a burst (an Ethernet
frame, for example) does not depend on how fast the host is. The engines
share a 16×16 multiply-accumulate unit (MAC), one owner at a time.

> **Manual change — pipelined build.** This worktree changes instruction
> fetch, packet RAM returns and MAC command latency relative to submitted v5.
> Sections 2.1, 3a and 8.3 give the exact clock counts. The instruction and
> register encodings are those of v5 (`VERSION` reads 5). Host software
> selecting timings for this build must know which bitstream or chip it uses.
> Initialize all reachable program words and packet data before use.
> [Pipeline design, measured logic depth and slow-corner estimate](pipeline-timing.md)

This document is the normative spec. The Python model (`sw/pemu/model.py`) is
its executable form, and the RTL is checked against that model cycle by cycle.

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

The chip holds two 16-bit pin registers: `PIN_OUT` (value) and `PIN_OE`
(direction, 1 = drive). `PIN_OE` resets to 0, so pins 0-7 float until
configured. `PIN_OUT` resets to 0, except that pins 8-14 (`uo_out[6:0]`,
which are always driven) take the level of `ui_in[7]` while reset is held
(the **reset strap**, v4): tie `ui_in[7]` high and they start high, the idle
level of UART TX, CAN TXD and active-low chip selects, so nothing on those
buses sees a false start bit or a dominant level before the chip is
configured. Tie it low (or leave the demo board's switch off) for the v3
behaviour. The strap is read on the last clock of reset, so hold it for at least two
clocks after releasing reset (reset takes longer than `ui_in[7]` to reach
every flip-flop); afterwards `ui_in[7]` is an ordinary input (pin 15). Open-drain behaviour (I2C) is done by keeping
`PIN_OUT` at 0 and toggling `PIN_OE`.

On GPIOs 0–7, a rising edge that releases OE holds the previous pad data
through the release. This includes synchronous reset, engine writes and host
writes. The undriven data input to the pad takes the current `PIN_OUT` value
on the following falling edge. `PIN_OUT`, `PIN_OE`, `PIN_LATE` and the
loopback read all update on their usual rising edge.

Enabling OE alongside an early data write changes data and OE on the same
edge through the Tiny Tapeout output mux. With a late write, OE rises first
and the data changes on the falling edge. For a glitch-free enable, write
the desired data at least one clock before enabling OE.

**Differential pairs.** With `PINCFG.DIFF` set, every write an engine makes
to pin `OUT_BASE` (value or direction, from any instruction or side-set) is
also applied to pin `(OUT_BASE + 1) mod 16`: the value inverted, the direction the
same. The mirrored write replaces any other write by that engine to the
mirror pin in the same tick. Bases 0–13 can drive two physical wires from one
data bit. Use bases 0–6 to release both wires together. At base 7 the second
wire is always driven, and at bases 8–13 both wires are always driven.
Pairs based at 14 or 15 include logical pin 15, which has no output pad.

**Half-clock timing.** `mov pins, src late` (MOV op 3 with destination
PINS) writes the pins like `mov pins, src`, but the pads change half a clock
later, on the falling clock edge. `PIN_OUT`, the loopback and everything
else inside the chip see the new value at once. Only the pads are late. Each
pin remembers whether its last value write was late (`PIN_LATE`). Any other
value write, by an engine or the host, clears that. Side-set writes are never
late, and the `DIFF` mirror copies the late flag. This gives the outputs
10 ns resolution at 50 MHz. `eth_tx` uses it so that both halves of every
10BASE-T bit are exactly 50 ns (2.5 clocks).

Inputs pass through a 2-flop synchronizer, so engines see a pin change two
clocks after it happens.

**Loopback mode** (`CTRL.LOOPBACK`) replaces the input of every pin with what
the chip itself is driving: pins 0-7 read `PIN_OE ? PIN_OUT : 1` (a released
pin reads as pulled up), and pins 8-15 read `PIN_OUT`. There is no
synchronizer delay in loopback. One engine can then talk to the other with no
external hardware, which makes on-chip self test possible.

## 2. Engines

Each engine has:

| State      | Width | Notes |
|------------|-------|-------|
| `PC`       | 9     | relative to `ORIGIN` |
| `X`, `Y`   | 16    | scratch registers and loop counters |
| `ISR`      | 16    | input shift register, with a bit count of 0-16 |
| `OSR`      | 16    | output shift register, with a count of 0-16 (16 = empty) |
| `CRC`      | 16    | left-justified CRC shift register |
| `TIME`     | 16    | counts engine ticks, wraps |
| `WAKE`     | 6     | a condition armed by `wake` for the next WAIT |
| `ANNUL`    | 1     | set by a `skip` whose condition held: cancel the next instruction |
| TX FIFO    | 4x16  | host to engine |
| RX FIFO    | 4x16  | engine to host |

### 2.1 Ticks and timing

**Changed in the pipelined build.** Let `C = CLKDIV + 1` in system clocks
and `d` be the five-bit delay field after removing the configured side-set
bits. Count from the rising edge that evaluates the instruction to the
rising edge that evaluates its successor. The following table assumes a
continuously enabled engine, fixed configuration and no intervening host
access that takes the instruction port.

| Instruction or event | Submitted v5, clocks | Pipeline, clocks |
|---|---:|---:|
| SET, IN, OUT except PC, MOV except PC, PUSH/PULL, MPUT/MGET, PAGE, SKIP, WAKE, ordinary wrap | `C(1+d)` | `C(1+d)` |
| Direct JMP to a resident target, with no preceding PAGE | `C(1+d)` | `C(1+d)` |
| Other direct JMP, any PAGE-prefixed JMP, MOV PC, OUT PC | `C(1+d)` | `max(2, C(1+d))` |
| WAIT succeeds, wakes or is annulled | `C(1+d)` | `C(1+d)` |
| WAIT, blocking FIFO, automatic shift or MAC retries | `C` per retry | `C` per retry |
| WAIT times out, from final evaluation to handler | `C` | `C` |
| RESTART pulse to the first evaluation, with the fetch tables ready | `C` | `max(2,C)` |

A **resident target** is the JMP instruction's own PC, its sequential
successor (including wrap), TRAP or WRAP_BOTTOM. The destination of an
immediate JMP without PAGE uses the current PC's page. The previous
retired **encoding** counts as a PAGE prefix even when SKIP annulled that
PAGE. Delay and retry ticks hold the prefix state. RESTART clears it. The
table charges the same time if a conditional jump falls through, if SKIP
cancels it, and if the computed target numerically equals PC or the
fall-through address. MOV/OUT PC always reserve the general redirect
slot. `ljmp` takes the sum of its PAGE and its prefixed JMP.

Each engine executes from a 16-bit instruction register. During normal
execution its SRAM holds the sequential successor. A separate pair of
registers holds the configured trap and wrap-bottom instructions. When
the PC advances sequentially, the instruction register takes the waiting
word and the SRAM fetches one more word. A general redirect fetches the
resolved successor, then loads it into the instruction register on the
next edge. At CLKDIV 0 with zero encoded delay, retirement inserts one
delay tick. Positive delays and divided clocks already provide that slot.
TIME counts the delay tick. TIME reads see the counter before the current
tick increments it.

Side-set is driven at every evaluation, including retries and cancelled
instructions. Delay ticks and fetch stalls have no pin effects. A late
value write still reaches the pad on the following falling edge. Actual
pin transitions can depend on the value written. The schedule of permitted
writes depends only on the program, configuration and its explicit
control decisions (including when a WAIT is satisfied or a FIFO is ready).

**Host and fetch timing.** In the following table W is the edge of an
isolated write. The last column gives the earliest subsequent evaluation at
CLKDIV 0, zero outstanding delay. Unselected engines continue normally.

| Host action | Fetch sequence in the pipeline | Earliest v5 evaluation | Earliest pipelined evaluation |
|---|---|---:|---:|
| PROG or TRAP write | W reads new TRAP, W+1 reads WRAP_BOTTOM, W+2 reads PC, W+3 loads the PC word | W+1 | W+4 |
| Selected IMEM write | W writes SRAM, W+1 is frozen and reads TRAP, W+2 reads WRAP_BOTTOM, W+3 reads PC, W+4 loads the PC word | W+2 | W+5 |
| RESTART pulse (one clock after CTRL write) | Pulse reads PC 0, next edge loads it | pulse+1 | pulse+2 |

Consecutive writes restart the sequence. A selected IMEM write leaves
the current evaluation at W intact. Its W+1 freeze holds the enabled
engine's divider and TIME. On subsequent fill clocks, outstanding delay
ticks and divider countdown proceed. When an evaluation would be due and
the instruction register is invalid, the tick waits with divider and TIME
held. A disabled engine continues fetching; STEP pulses request a single
tick, ignore CLKDIV and do not synthesize a redirect delay. A STEP that
would evaluate an invalid word does nothing. RESTART wins over STEP.
Enabling an already primed disabled engine without RESTART gives its first
tick C clocks after the enable write. Simultaneous changes to EN/CLKDIV
use their pre-edge values on the retiring instruction, then apply the
same validity and divider rules on each following edge.

ORIGIN adds modulo 64 within each page. Sequential PC increments modulo
512, or loads the full nine-bit WRAP_BOTTOM when PC equals WRAP_TOP.

### 2.2 Wait timeouts (trap)

A WAIT with the `T` bit set gives up after a bounded time. While it is
stalled, an internal counter counts stall ticks. On a stall tick where the
counter equals `TIMEOUT`, the engine jumps to `TRAP` (relative address) with no
delay, and sets the sticky `TIMED_OUT` status bit. The trap therefore fires on
evaluation number `TIMEOUT + 1`. The counter and the edge-armed bit clear
whenever any instruction completes.

### 2.3 CRC unit

`CRC` is a left-justified Galois LFSR. For a CRC of width w, set `CRCPOLY` to
`poly << (16 - w)` and preload `CRC` with `init << (16 - w)`. For each bit b:

```
fb  = CRC[15] ^ b
CRC = (CRC << 1) ^ (fb ? CRCPOLY : 0)
```

When `SHIFT.CRC_IN` is set, every completed `IN src, 1` feeds its bit. When
`SHIFT.CRC_OUT` is set, every completed `OUT dst, 1` feeds its bit. Reading
`CRC` (`MOV`/`IN`) returns the left-justified value, so `MOV OSR, CRC`
followed by MSB-first `OUT` sends the CRC most significant bit first.

Examples: CRC-7 (SD card) `0x1200`, CRC-5 (USB) `0x2800`, CRC-16/CCITT
`0x1021`, CRC-16 (USB) `0x8005`, CRC-15 (CAN) `0x8B32`.

**v5: 32-bit CRC.** The register has a hidden low half: `V` (the `CRC`
register above, what `MOV`/`IN` read and `MOV CRC` writes) on top of `H`
(`CRC_X`, extension register 8), with the polynomial `{CRCPOLY, CRCPOLY_X}`
(`CRCPOLY_X` is extension register 7; see `BANK`). With `SHIFT.CRC32` (bit
14) set, each bit b does:

```
fb = V[15] ^ b
V  = {V[14:0], H[15]} ^ (fb ? CRCPOLY   : 0)
H  = {H[14:0], 0}     ^ (fb ? CRCPOLY_X : 0)
```

With `CRC32` = 0 the unit is v4's exactly and `H` holds. Any width up to 32
works left-justified (CRC-24 in the top 24 bits, for example).

- `mov crc, crc swap` (MOV destination CRC, op 3; the source field is
  ignored) exchanges `V` and `H`.
- `SHIFT.CRC_FCS` (bit 15): the source `CRC` reads `bitrev16(~V)`, the next
  16 bits of an Ethernet FCS in sending order. Host reads are unaffected.

**Host writes against the engine.** A host write to `CRC` (V, offset 8) or
`CRC_X` (H, extension offset 8) in the same clock as an engine CRC step,
swap or `MOV CRC` wins for the half it writes (host writes come last); the
other half takes the engine's new value. The same holds for `CRCPOLY_X`
(nothing in the engine writes it).

**Discovery.** The sticky-bit race fix (STATUS, below) has no FEATURES bit
of its own: it shipped together with the 32-bit CRC, so `FEATURES[0]`
(CRC32) = 1 also means "a new event wins over a write-1 clear".

Ethernet: polynomial `0x04C1`/`0x1DB7`, both halves preset to `0xFFFF`,
bits fed in wire order (each byte LSB first). The FCS is `~{V, H}` sent bit
31 first; after a good frame and its FCS, `{V, H}` = `0xC704DD7B`.
`eth_tx_fcs.pasm` and `eth_rx_fcs.pasm` generate and check the FCS on chip.

### 2.6 Receive line decoding (v5)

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
target and clock 12 reports the violation. At other targets a miss is due
at the first crossing at or after close, possibly in the same step.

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

The [formal proof](../formal/manchester.md) assumes Manchester is selected
whenever the decoder is enabled. If the selected pin level after `INV`
stays low on every clock since reset, every RX_CLK toggle carries RX_EVT.

**Live code changes.** When a `LINECFG` write changes `CODE` with `EN` high
before and after the write, the old code can deliver its bit or event on the
write edge. The new code starts the following clock at phase zero, unlocked,
with no pending result, transition credit or stuff run. Both edge and sample
comparators start from the new `RX_PIN` level on the write edge, adjusted by
the new `INV`. RX outputs hold the last indication until the next delivery
or event. Sticky status retains events from the old code.

**Decoding.** NRZ: the level. NRZI and biphase-mark: 1 when the level equals
the level at the previous sample (no transition between samples; for
biphase-mark, sampled after the mid-bit point, that means a mid-bit
transition). Manchester: the level after the mid-bit transition (`INV` for
the other convention). A Manchester sample in the first half of the next
bit delivers the level from the preceding mid-bit edge. A Manchester or
biphase-mark bit without its transition is a code violation. With `SE0`,
RX_PIN and RX_PIN + 1 both low at the sample is an SE0 event.
After SE0 the NRZI comparison starts from
the idle level (RX_PIN high, adjusted by `INV`).

**Destuffing.** After `STUFF` equal bits (1s only with `ONES`) the next bit
must differ and is dropped; if it does not differ, that is a stuff error.
After any event, destuffing waits for the first 0 (CAN's SOF, USB's SYNC, an
HDLC flag's last bit). That zero is data and counts as bit one of a fresh
run in every code. With NRZ, `STUFF=2`, `ONES=0` and continuous zero, the
receiver repeatedly delivers two zeros followed by one stuff error.

**Timing.** All three outputs are registers. The decoder sees the same
synchronised inputs as the engines (`PIN_IN`, two flops after the pad, or
the loopback view). A bit or event delivered in clock t is visible at the
outputs at the end of clock t and to an engine instruction in clock t + 1.
Edge detection compares the selected pin level after `INV` on consecutive
clocks. Changing `INV` while enabled with the same `CODE` can create an edge on a constant pin.
SE0 tests whether both raw pins are low, regardless of `INV`.

**LOCKED** (LINESTAT[3]) is 1 when an edge was accepted within the last 8
samples and, for Manchester and biphase-mark, the last sample was not a
code violation. NRZ and NRZI have no code violations, so for them only the
edge rule applies (a line that stops toggling unlocks after 8 bit times).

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
clock.

Every delivered bit or event toggles RX_CLK, so a loop of `wait any edge 1`
(or alternating `wait 1 pin 1` / `wait 0 pin 1`) and `in pins, 1` with
`IN_BASE` = 12 receives one bit per pass, and `jmp pin` with `JMP_PIN` = 14
catches events. Write `LINECFG` without `EN` first (RX_PIN), then with it,
so the decoder has seen the line's level. Firmware: `usb_fs_rx.pasm`,
`eth_rx_line.pasm`, `can_rx_line.pasm`.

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

A threshold field of 0 means 16.

### 2.5 Conditions, skip, wake and add

v3's engines could not compare two numbers or wait for two things at once
(see `docs/new-protocols.md`). v4 adds three instructions in encodings that
v3 left unused, so every v3 program runs unchanged.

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
takes the full timing-table cost of its encoding and still drives its side-set. So a program
takes the same time whichever way the condition goes, and a clock made
with side-set keeps its shape. `skip` + `mov` (or `set`, `in`, ...) makes
that one instruction conditional. `skip` + `jmp` is a conditional jump on
any condition, and both outcomes reach their next instruction after the
same number of ticks.

**`wake cond`** (SET destination 5): arms the condition for the next
instruction. If that instruction is a WAIT, it also completes on any
evaluation where the armed condition holds, as if its own condition had
held (same delay, same side-set). The wait's own condition is checked
first, so a flag it waits for is still cleared when it is the reason. The
armed condition is dropped when the next instruction completes or traps,
and by restart; a stalled WAIT keeps it. Instructions other than WAIT
ignore it. To tell afterwards which condition ended the wait, test one of
them (for example `jmp pin` when `wake txdata` guards a pin wait).

Typical uses: `wake txdata` + `wait 0 pin 1` waits for "the device starts
talking or the host has something to send" (PS/2); `wake pin` (JMP_PIN =
chip select) + `wait 1 edge 0` waits for a clock edge but gives up when the
host deselects (SPI device).

**`mov x, x + src`** and **`mov y, y + src`** (MOV op 3 with destination
X or Y): add a source to the register, modulo 2^16. Subtract by adding the
complement: `mov y, ~y` then `mov x, x + y` gives X - Y - 1. Typical use:
measure a pulse with `mov x, ~time` at one edge and `mov x, x + time` at
the next (X = width - 1 ticks), then classify it with `skip x<y`.

## 3. Instruction encoding

Every instruction is 16 bits:

```
15 14 13 | 12 11 10 9 8 | 7 6 5 4 3 2 1 0
 opcode  | side / delay |    operands
```

The top `SIDE_COUNT` bits of [12:8] are the side-set value. The rest are the
delay (0-31 with no side-set). Bit counts written `n` below are encoded in
[3:0], with 0 meaning 16.

| Op  | Name      | Operands |
|-----|-----------|----------|
| 000 | JMP       | [7:5] cond, [4:0] addr (target 0-31) |
| 001 | WAIT      | [7] pol, [6:5] src, [4] T, [3:0] index |
| 010 | IN        | [7:5] src, [3:0] n |
| 011 | OUT       | [7:5] dst, [3:0] n |
| 100 | PUSH/PULL | [7] 0 = push, 1 = pull; [6] if-full/if-empty; [5] block |
| 101 | MOV       | [7:5] dst, [4:3] op, [2:0] src |
| 110 | JMP       | [7:5] cond, [4:0] addr (target 32 + addr) |
| 111 | SET       | [7:5] dst, [4:0] imm |

Opcodes 000 and 110 are the same JMP; the opcode supplies bit 5 of the
target, so a jump reaches any of the 64 words. The assembler picks the
opcode from the target. (In v2, 110 was reserved and only 32 words were
reachable.) `OUT PC` and `MOV PC` take the low 6 bits of their value.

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
| 1   | `pin`   | pin `IN_BASE + index` == pol |
| 2   | `flag`  | event flag `index[2:0]` == pol. When pol = 1, the flag is cleared as the wait completes. |
| 3   | `edge`  | `index[2:0]` selects pin `IN_BASE + index[2:0]`. With `index[3]` = 0: the pin has been seen at `!pol` and is now `pol`, both during this WAIT. With `index[3]` = 1 (**any edge**, assembler `wait any edge n`): the pin differs from the level it had on this WAIT's first evaluation; `pol` is ignored. |

With `T` = 1 (assembler suffix `timeout`) the wait can trap, see 2.2.

The first evaluation of an any-edge WAIT records the pin level and arms the
wait, so it never completes on that evaluation. An edge that is already
visible then counts as the starting level. If the host replaces a stalled
edge WAIT with one selecting a different pin or edge condition, the new
condition starts on its first evaluation after the fetch freeze. A write
that changes `IN_BASE` also starts a fresh observation on the next
evaluation. Restart clears the armed bit and the recorded level.

### Sources (IN [7:5] and MOV [2:0])

`0 PINS` (inputs rotated right by `IN_BASE`), `1 X`, `2 Y`, `3 NULL` (zeros),
`4 CRC`, `5 TIME`, `6 ISR`, `7 OSR`. `IN` uses the low n bits.

### OUT destinations

`0 PINS` (n bits at `OUT_BASE`), `1 X`, `2 Y`, `3 NULL`, `4 PINDIRS`,
`5 PC`, `6 ISR` (count becomes n), `7 NULL`.

### MOV destinations and ops

Destinations: `0 PINS` (`OUT_COUNT` bits at `OUT_BASE`), `1 X`, `2 Y`,
`3 CRC`, `4 PINDIRS`, `5 PC`, `6 ISR` (count = 0), `7 OSR` (count = 0).

Ops: `0` none, `1` invert (`~`), `2` bit-reverse (`::`), `3`: with
destination PINS, late (the pads change half a clock later, see section 1);
with X or Y, add (`mov x, x + src`, see 2.5); **v5:** with CRC, swap the
CRC's halves (`mov crc, crc swap`, see 2.3); with any other destination it
acts as none.

### SET destinations

`0 PINS` (`SET_COUNT` bits at `SET_BASE`), `1 X`, `2 Y`, `3 FLAG`
(imm[4] = 0 sets flag imm[2:0], imm[4] = 1 clears it), `4 PINDIRS`,
`5 WAKE` (imm = condition, see 2.5), `6 SKIP` (imm = condition), `7 PAGE`
(**v5**; a NOP in v4): `page n` (imm[2:0] = n) arms page n for the next
instruction only, like WAKE. If that instruction jumps (JMP, `out pc`,
`mov pc`), the target is in page n instead of the current page; any other
instruction ignores it, and any completion or trap disarms it. A SKIPped
`page` arms nothing.

**v5 pages.** The PC has 9 bits: 8 pages of 64 words. The PC steps from
one page into the next (63 to 64, and so on), and wraps from `WRAP_TOP` to
`WRAP_BOTTOM` as before, both now 9 bits (TRAP [11:9] and [14:12] give their
high bits). A jump stays in the current page: JMP's 6-bit target, and the
low 6 bits of `out pc`/`mov pc`, select a word in the page of the jumping
instruction. A far jump is `page n` then a prefixed `jmp`. At zero
delay it takes three system clocks at CLKDIV 0 or two engine ticks at
CLKDIV >= 1 (section 2.1). The assembler emits the pair for `ljmp`. `ORIGIN` offsets within the page: the fetched word is
`{PC[8:6], (PC[5:0] + ORIGIN) mod 64}`, exactly v4's addressing in page 0.

### PUSH / PULL

- `PUSH`: with if-full, does nothing unless the ISR count is at least
  `PUSH_THRESH`. If the RX FIFO is full it stalls when blocking; otherwise the
  data is dropped and `RX_OVERFLOW` is set. The ISR and its count are cleared.
- `PULL`: with if-empty, does nothing unless the OSR count is at least
  `PULL_THRESH`. If the TX FIFO is empty it stalls when blocking; otherwise
  `OSR = X`. The OSR count is cleared.

- **v5 stage 3, bit 4 set: `mput` / `mget`** (the shared MAC, section 8):
  `mput r, src` ([7] = 0, [6:5] src: X, Y, TIME, ISR, [3:0] command r) and
  `mget dst, q` ([7] = 1, [6:5] dst: X, Y, ISR (count 16), OSR (count 0),
  [3:0] result q). Both stall while the MAC is busy and complete in one tick
  otherwise. On an engine that is not `MAC_CTRL.OWNER`, or with `EN` = 0,
  they complete at once and do nothing (`mget` gives 0). The v4 assembler
  never sets bit 4.

### Pin writes

Writing n bits at base b sets pin `(b + k) mod 16` to bit k of the value.
Within one engine, side-set wins over the instruction's own pin write. Across
engines, engine 1 wins over engine 0, and a host write to `PIN_OUT`/`PIN_OE`
wins over both.

### Event flags

There are 8 shared flags. Engines change them with `SET FLAG` and `WAIT flag`
(auto-clear). Engine 0 applies first, then engine 1, then a host write to
`FLAGS`, `FLAG_SET` or `FLAG_CLR` applies on top.

## 3a. Packet RAM and DMA

The packet RAM holds 128 16-bit words (**v5**: the first 128 of a
1,024-word SRAM; the rest are for the wider registers of the next step).
The host reaches it through `RAM_ADDR` and the `RAM_DATA` port: a write
stores the word at `RAM_ADDR` and increments it; a read returns the word at
`RAM_ADDR` and increments it when the word commits (an aborted read does not
advance). Addresses wrap at 128 (**v5**: `RAM_ADDR` has 10 bits and
wraps at 1,024). **v5:** the contents are undefined at
power-up and are not cleared by reset.

**Pipeline timing change.** One request can use the port per
system clock. A read granted at edge t is captured from the SRAM at edge
t+1. DMA and MAC consume the registered response at edge t+2. Consecutive
reads may belong to different clients. Host writes and pre-reads take first
priority, then DMA channels 0, 1 and 2, then the MAC. At a reset edge the
SRAM still samples a granted read. Reset suppresses writes and cancels
pending return tags. The host keeps its last delivered snapshot.

For SPI, the synchronized rising SCK edge that accepts the read command
or commits the preceding word sets up the next address. The host pre-read
uses the port at the **next system edge**. Its response is available one
system edge later and is held through the SPI load, even if the host pauses
SCK while DMA or MAC read other addresses. Load, commit and the minimum SCK
half-period keep their v5 pin timing.

Each engine has one DMA channel (`DMA0`, `DMA1`; **v5** channel 2 for
engine 2, set up through `DMA0_ADDR`/`DMA0_COUNT` with `BANK.ENG`) that moves words between the
RAM and that engine's FIFOs with no host involvement:

- **TX** (`DIR` = 0): RAM to TX FIFO. At issue the FIFO must have room
  counting its stored words **and both in-flight words**. The host must be
  using neither this engine's FIFO write port nor the RAM. At the issue
  edge the DMA advances its address and count. The word enters the FIFO
  exactly **two clocks after issue** (v5: one); reads can still issue every
  clock. A host FIFO write is dropped with `TX_OVERFLOW` when a DMA word
  lands in that clock, or the FIFO's free slots are all reserved. STATUS
  reports stored words. For example, a level of three with a DMA word due
  on the next edge already occupies all four slots for a host write on
  this edge. FLUSH drops a word landing at the FLUSH edge; a previously
  issued word whose landing edge is later still arrives on schedule.
- **RX** (`DIR` = 1): RX FIFO to RAM. A transfer happens when the RX FIFO
  held at least one word at the start of the clock, the host is not
  committing a read of that FIFO port, and the host does not have the RAM in
  the same clock.

A channel is active while `COUNT` is non-zero. Each transfer moves one word,
increments `ADDR` (mod 128) and decrements `COUNT`. A `COUNT` of 255 never
decrements: the channel runs forever as a ring buffer, and the host follows
`ADDR` (used for continuous capture, e.g. the USB sniffer). At most one transfer
happens per clock: channel 0 goes first if it can transfer, otherwise channel
1, otherwise (**v5**) channel 2. A host write to a `DMAn` register in the same clock as a transfer wins
over the channel's own update; FLUSH empties the FIFOs after any transfer
in that clock. The engine's own FIFO operations in the same clock happen as
usual, so a TX transfer and an engine pull, or an RX transfer and an engine
push, can coincide.

A TX DMA keeps up to 4 words queued, so an engine can stream one word per
16 clocks or slower without ever stalling.

## 4. Host interface

SPI mode 0, MSB first. A transaction:

```
CS_N low, command byte {R/W (1 = read), addr[6:0]}, then 16-bit words, CS_N high
```

Each word is read from or written to `addr`. The address increments after each word. At `RAM_DATA` or a mapped engine FIFO the address holds,
so the burst streams data. BANK 0 maps FIFOs at 0x4F and 0x5F, and BANK 1
maps engine 2 at 0x4F. Reserved and extension offsets increment normally. For reads, the SCK falling
edge after the command byte starts loading the first word. Sample `MISO` on
the next rising edge. No dummy bytes are needed.

A read of a FIFO port pops the RX FIFO only when the 16th bit of the word
has been clocked, and only if the FIFO held data when the word started. A
read that is cut short leaves the data in the FIFO, and an empty FIFO reads
as 0 without losing a word that arrives during the read. If RX DMA takes
the loaded head before commit, the host still receives its snapshot and
commit leaves the next FIFO word in place. FLUSH also cancels a pending pop.

### SPI timing requirements

| Signal interval | Minimum (core clocks) |
|-----------------|----------------------:|
| SCK high | 4 |
| SCK low | 4 |
| `CS_N` high between frames | 1 |

The maximum SCK rate is `clk / 8`. Hold `CS_N` low through the final SCK
falling edge of the frame.

The synchronized command or commit rise schedules a packet pre-read.
The high phase gives the SRAM and its response register time to capture
the word. The low phase allows the falling edge to synchronize, the SPI
shifter to load, and MISO to settle before the host samples it. A full
clock of `CS_N` high lets the input sampler capture a high level. The
two-stage synchronizer passes that sample to the frame logic, which clears
the bit counter and data phase.

### Register map

| Addr        | Name     | Description |
|-------------|----------|-------------|
| 0x00-0x3F   | IMEM     | write only: instruction memory word `addr` of page `IMEM_PAGE`, of the engines selected by `IMEM_SEL`. Reads return 0. **v5:** contents are undefined at power-up; a selected write takes the port and starts the fixed cache reload in section 2.1. Loading a disabled engine is unaffected. |
| 0x40 + 16e  | engine e block, below | **v5** with `BANK.ENG` = 1: 0x40 is engine 2's block (its FIFO port 0x4F), 0x50 engine 3's (absent: reads 0, writes ignored) |
| 0x60        | CTRL     | [0] EN0, [1] EN1, [2] LOOPBACK. Write-only pulses, acting on the clock after the write: [4] RESTART0, [5] RESTART1, [6] STEP0, [7] STEP1, [8] FLUSH0, [9] FLUSH1; **v5** [10] RESTART2, [11] RESTART3 (so one write restarts every engine on the same clock) |
| 0x61        | FLAGS    | [7:0] event flags |
| 0x62        | PIN_IN   | read only: the inputs engines see |
| 0x63        | PIN_OUT  | |
| 0x64        | PIN_OE   | |
| 0x65        | ID       | read only: `0x5045` ("PE") |
| 0x66        | PIN_SET  | write only: `PIN_OUT \|= value` |
| 0x67        | PIN_CLR  | write only: `PIN_OUT &= ~value` |
| 0x68        | RAM_ADDR | [6:0] packet RAM address for the host port (**v5**: [9:0]) |
| 0x69        | RAM_DATA | packet RAM port (streaming, see 3a) |
| 0x6A        | DMA0     | engine 0 channel: [6:0] ADDR, [14:7] COUNT (words), [15] DIR (1 = RX). **v5**: the legacy view of the channel. A write sets ADDR (in words 0-127), COUNT (255 = forever) and DIR, and keeps the channel in v4's 128-word window (ADDR wraps at 128). A read shows COUNT as 255 if forever, else at most 254. |
| 0x6B        | DMA1     | engine 1 channel, same layout |
| 0x6C        | FLAG_SET | write only: `FLAGS \|= value[7:0]` |
| 0x6D        | FLAG_CLR | write only: `FLAGS &= ~value[7:0]` |
| 0x6E        | VERSION  | read only: `0x0005` (v4: `0x0004`) |
| 0x6F        | PIN_LATE | read only: pins whose last value write was late (see 1, half-clock timing) |
| 0x70        | IMEM_SEL | [0] engine 0, [1] engine 1, **v5** [2] engine 2: the instruction memories an `IMEM` write reaches. Reset 3 (engines 0 and 1). |
| 0x71        | IMEM_PAGE | **v5** [2:0]: the 64-word page of the 512-word instruction memories that the `IMEM` window writes. Reset 0. |
| 0x72, 0x74  | DMA0_ADDR, DMA1_ADDR | **v5** [9:0] ADDR (whole RAM, wraps at 1,024), [15] DIR. Leaves the legacy window. A transfer in the same clock still advances COUNT. With `BANK.ENG`: channels 2 and 3 (channel 2 has only these registers, no legacy one). |
| 0x73, 0x75  | DMA0_COUNT, DMA1_COUNT | **v5** [10:0] COUNT (words); 0x7FF never runs out. A transfer in the same clock still advances ADDR. With `BANK.ENG`: channels 2 and 3. |
| 0x76, 0x77  | PC0, PC1 | **v5** read only: the engine's 9-bit PC. With `BANK.ENG`: PC2, PC3 |
| 0x78        | BANK     | **v5** [0] ENG: 0x40-0x5F, 0x72-0x77 address engines/channels 2 and 3 (stage 4: engine 2 and channel 2; engine 3 absent: reads 0, writes ignored). [1] EXT: the engine blocks address extension registers (below; others read 0, no FIFO effect). With both bits set: engine 2's extension registers. Reset 0. |
| 0x79        | CTRL2    | **v5** CTRL's layout for engines 2/3: [0] EN2, [1] EN3 (absent, reads 0). Write-only pulses: [4] RESTART2, [6] STEP2, [8] FLUSH2 ([5], [7], [9] for engine 3). Reset 0. |
| 0x7A        | MAC_CTRL | **v5 S3** [1:0] OWNER engine (0-2; 3 owns nothing until a fourth engine), [2] EN, [15] BUSY (read only). A write aborts a running command. Reset 0. |
| 0x7B, 0x7C  | MAC_ACC0, MAC_ACC1 | **v5 S3** read only: the accumulator [15:0], [31:16] |
| 0x7D        | FEATURES | **v5** read only: [0] CRC32, [1] MAC, [2] LINE, [5:3] engines, [7:6] RAM (0 = 1,024 words). Now 0x001F (CRC32, MAC, LINE, three engines). |

Engine block offsets:

| Off | Name     | Reset  | Fields |
|-----|----------|--------|--------|
| 0x0 | CLKDIV   | 0      | tick every CLKDIV+1 clocks |
| 0x1 | PROG     | 0xFC00 | [3:0] ORIGIN / 4, [9:4] WRAP_BOTTOM, [15:10] WRAP_TOP |
| 0x2 | PINMAP   | 0      | [3:0] OUT_BASE, [7:4] SET_BASE, [11:8] SIDE_BASE, [15:12] IN_BASE |
| 0x3 | PINCFG   | 0      | [3:0] OUT_COUNT (0 = 16), [6:4] SET_COUNT (0-5), [8:7] SIDE_COUNT (0-3), [9] SIDE_PINDIR, [10] DIFF, [15:12] JMP_PIN |
| 0x4 | SHIFT    | 0      | [0] IN_RIGHT, [1] OUT_RIGHT, [2] AUTOPUSH, [3] AUTOPULL, [7:4] PUSH_THRESH, [11:8] PULL_THRESH, [12] CRC_IN, [13] CRC_OUT, **v5** [14] CRC32, [15] CRC_FCS (see 2.3; v4 stored 0) |
| 0x5 | TIMEOUT  | 0xFFFF | wait timeout, in ticks |
| 0x6 | TRAP     | 0      | [5:0] trap address (**v5**: [8:0] trap address, [11:9] WRAP_TOP and [14:12] WRAP_BOTTOM high bits; v4 values are unchanged) |
| 0x7 | CRCPOLY  | 0      | |
| 0x8 | CRC      | 0      | read/write |
| 0x9 | X        | 0      | read/write |
| 0xA | Y        | 0      | read/write |
| 0xB | ISR      | -      | read only |
| 0xC | OSR      | -      | read only |
| 0xD | STATUS   | -      | [4:0] PC bits 4-0, [15] PC bit 5, [7:5] TX level, [10:8] RX level, [11] STALLED, [12] TIMED_OUT, [13] RX_OVERFLOW, [14] TX_OVERFLOW. Write 1 to bits 12-14 to clear them. **v5:** a clear in the clock the engine raises TIMED_OUT or RX_OVERFLOW leaves the bit set (the new event wins; v4 lost it). TX_OVERFLOW comes from the host only, so it has no such race. |
| 0xE | TIME     | 0      | read only |
| 0xF | FIFO     | -      | write: push to the TX FIFO (dropped and `TX_OVERFLOW` set when full). Read: pop the RX FIFO (0 when empty). |

`SET_COUNT` values 6 and 7 act as 5.

**v5 extension registers** (the engine block's offsets with `BANK.EXT` = 1;
with `BANK` = 3, the 0x40 block's are engine 2's; other offsets read 0 and
ignore writes):

| Off | Name      | Reset | Fields |
|-----|-----------|-------|--------|
| 0x0 | LINECFG   | 0     | receive line decoder (2.6): [3:0] RX_PIN, [4] EN, [6:5] CODE (0 NRZ, 1 NRZI, 2 Manchester, 3 biphase-mark), [7] INV, [10:8] STUFF n (0 = off), [11] ONES (count only 1s: USB, HDLC; else either level: CAN), [12] SE0 (also watch RX_PIN + 1), [13] SYNC_FALL (re-sync only on falling edges: CAN) |
| 0x1 | BITINC    | 0     | phase increment per clock: bit rate = clk x BITINC / 65536 |
| 0x2 | LINEPH    | 0     | [7:0] SAMPLE, the sample point in 1/256 bit |
| 0x3 | LINESTAT  | -     | [0] STUFF_ERR, [1] CODE_VIOL, [2] SE0 (write 1 to clear; an event in the same clock wins), [3] LOCKED (read only) |
| 0x7 | CRCPOLY_X | 0     | the CRC polynomial's low half (2.3) |
| 0x8 | CRC_X     | 0     | the CRC's low half `H`, read/write (2.3) |

**Restart** resets PC, the delay counter, ISR, OSR (count 16, empty), the
timeout counter, the edge-armed bit and recorded level, the armed WAKE
condition, a pending SKIP cancel, TIME and the clock divider. It does not affect the DMA channels. It keeps X, Y,
CRC and the configuration. **Step** requests one tick of a disabled engine.
An evaluation pulse during a fetch refill is consumed without issuing a word,
as specified in section 2.1.
**Flush** empties both FIFOs of an engine.
## Clarifications after an outside review (2026-12-05)

An independent reviewer wrote tests from this document alone and listed the
sentences that admit more than one reading. The chip did not change; the
text now says what the chip (RTL and model, which agree clock for clock)
does. Each point is pinned by a test in
[`sw/tests/test_spec_clarifications.py`](../sw/tests/test_spec_clarifications.py) (`test_NN_...`, NN = the
point number).

1. **Input synchronizer** (section 1). Was: "engines see a pin change two
   clocks after it happens", without saying when a change happens or which
   evaluation sees it. Now: a level present at edge k is in `PIN_IN` after
   edge k + 1 and first seen by the instruction evaluated at edge k + 2.
2. **Divider phase after enable and restart** (2.1). Was: only "a tick
   every N+1 clocks". Now: the exact edges of the first ticks; a restart
   clock is not a tick; engines restarted by one write tick together.
3. **What restart keeps** (4). Was: FIFO contents, sticky bits and the
   ISR/OSR values were not listed. Now: FIFOs and sticky bits are kept,
   `STALLED` is cleared, ISR and OSR become 0; reset values are in the table.
4. **Step** (4). Was: silent on `CLKDIV`, enabled engines and combined
   pulses. Now: one tick when the instruction is ready, whatever `CLKDIV` is, nothing on an enabled engine,
   restart wins over step, flush comes after the step.
5. **Relative input indexes** (3, WAIT). Was: modulo stated for writes only.
   Now: `(IN_BASE + index) mod 16` for `pin` and `edge` waits too.
6. **Differential pairs** (1). Was: pin `OUT_BASE + 1` for base 15, and the
   order against side-set, were open. Now: the pair is `(OUT_BASE + 1) mod
   16`; the mirror is taken after side-set wins; others can still write the
   pair pin.
7. **What clears the late flag** (1). Was: "any other value write". Now:
   per written pin, even with the same value; `PIN_SET`/`PIN_CLR` only for
   their set bits; direction writes never; the winning write of a clock
   decides.
8. **Host write to `DMAn` during a transfer** (3a). Was: "wins over the
   channel's own update", which could mean the transfer is suppressed. Now:
   the word still moves; only the `ADDR`/`COUNT` update is replaced.
9. **Shift counts and narrow values** (2.4). Was: overflow past 16 bits and
   bit placement unstated. Now: counts saturate at 16, an empty OSR gives
   zeros, `IN` keeps bit order, `OUT` zero-extends.
10. **Stalls have no side effects** (2.1). Was: implied only. Now: a stall
    changes nothing but side-set, the WAIT's timeout and edge state, and
    `STALLED`.
11. **`STALLED` and clearing sticky bits** (4, `STATUS`). Was: undefined
    timing. Now: `STALLED` reflects the last tick (a trap tick reads as
    stalled); a write-1 clear in the clock an engine raises the same bit
    wins, and that event is lost (v4; **v5**: the new event wins, see
    `STATUS`).
12. **Flags read in the same clock** (3, event flags). Was: write order only.
    Now: both engines read the flags from before the clock; a WAIT whose
    auto-clear loses to a host write still completes.
13. **Host reads and SPI boundaries** (4). Was: reads of write-only
    registers, the address after 0x7F and cut-short write words unstated.
    Now: they read 0 (`CTRL` reads [2:0]; **v5** uses 0x71-0x7D, so only
    0x7E-0x7F are unused); the address wraps to 0x00; a
    cut-short write word is dropped. (The SPI points need the RTL: checked
    with a cocotb run, not pinned in the model test.)
14. **Cancelled instructions and reserved encodings** (2.5, 3). Was: open
    whether a cancelled `wake`/`skip`/WAIT arms, cancels or keeps anything.
    Now: a cancelled instruction is a no-op that also drops an armed WAKE;
    OUT destination 7 is the same as NULL (3); MOV op 3 with a destination
    other than PINS, X or Y is a plain move (v4; **v5**: MOV CRC op 3 is
    `mov crc, crc swap`, and SET destination 7 is `page`).

## v5 clarifications (Astra round-2 review, 2026-12-05)

The test file for points 1-14 comes to v5 with the merge of main. Points 8
and 14 hold in v5 as written, with one addition to 8: a write to
`DMAn_ADDR` or `DMAn_COUNT` replaces only the fields it writes, and the
other fields still advance with a transfer in the same clock. Stage 2
changes point 11 (a new event wins over a write-1 clear) and point 14 for
`mov crc` op 3.

15. **PC wrap at the top of memory.** Without `.wrap`, the PC steps from
    511 to 0 (from 63 to 64 between pages, and so on). `WRAP_TOP` and
    `WRAP_BOTTOM` are compared and loaded as full 9-bit values.
16. **Page lifecycle.** `page n` arms page n when it completes (not when it
    is cancelled by a SKIP). The next instruction to complete or trap
    disarms it, whether or not that instruction jumps. Delay ticks and
    stalls do not disarm it: a stalled `wait` keeps it until the wait
    completes, and a trap disarms it. A RESTART clears it.
17. **Which PC the host sees.** `STATUS` shows PC[5:0] ([4:0] at [4:0],
    [5] at [15]), as in v4. `PC0`/`PC1` (0x76/0x77) give all 9 bits.
18. **The legacy DMA window.** A write to `DMA0`/`DMA1` (0x6A/0x6B) sets
    ADDR to word 0-127 and keeps the channel in that window: ADDR + 1 wraps
    from 127 to 0. COUNT 255 there means forever (0x7FF). A later
    `DMAn_ADDR` write leaves the window. Reading 0x6A/0x6B gives ADDR[6:0],
    COUNT as 255 for forever, otherwise at most 254, and DIR.
19. **A host write to a fetched word (pipeline change).** A selected
    write at W starts the fixed fill sequence in 2.1. The next evaluation
    of that address sees the new word, including when it is TRAP or
    WRAP_BOTTOM. Submitted v5 could evaluate again at W+2; this build
    can first evaluate again at W+5.

20. **The pre-read slot (changed in the pipelined build).** A `RAM_DATA` pre-read
    issues one system clock after accepting a read command or committing a
    preceding word, using that next word's address. It occupies the RAM
    port for one clock, even if CS_N rises before the load. `RAM_ADDR`
    advances only at commit. A parallel bus master issues `bus_pre` at
    least two system edges before `bus_re`.
21. **Memories at power-up: write before use (rule for the host).** The
    instruction SRAMs and the packet RAM power up holding arbitrary words
    and keep them through reset. The host must write, before it relies on
    them: every instruction word an engine can reach (from `ORIGIN` through
    its wrap window, and every `jmp`/`ljmp`/`page` target) before it
    enables or steps that engine; every RAM word a TX DMA channel, the MAC
    (weights, tables) or a later `RAM_DATA` read will read, unless that word
    is first written by an RX DMA, the MAC or the engines. A read of a word
    nobody wrote returns an arbitrary value. Reading unwritten words is
    otherwise harmless: a disabled engine still fetches every clock, and the
    SPI slave reads ahead one word past the end of a `RAM_DATA` burst, but
    neither changes a protocol pin, flag, FIFO or architectural register.
    The read-ahead can change `MISO` after the host's last clocked bit and
    occupies the single RAM port for the one cycle specified in rule 20.
    Checked with the power-up test mode (`PEMU_MEMINIT`, docs/verification.md).

**Round-4 clarification.** Section 2.6 clarifies when Manchester reports a
missing transition relative to the sample target and phase wrap.

## 8. The shared multiply-accumulate unit (v5 stage 3, normative)

`src/pe_mac.v`; model `sw/pemu/model.py` (`Mac`), clock for clock. One unit
beside the engines: a 40-bit accumulator `ACC`, a 17-bit operand register
`A`, three 10-bit packet-RAM pointers `PA`, `PB`, `PW`, a 10-bit `CFG`, and
the result registers `RDQ` and `LGQ`. It reads and writes the packet RAM as
its **last** user (host > DMA0 > DMA1 > DMA2 > MAC): it gets the port only in a
clock no user above takes it, and nothing above depends on it (`pe_dma` has
no MAC input).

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
engine's timing depends on another engine's use of the unit. With three
engines (stage 4), OWNER = 0, 1, 2 names that engine; OWNER = 3 names no
engine (every `mput`/`mget` is a no-op) until a fourth engine exists.

**A host write to MAC_CTRL abandons the command in progress** (intended:
it is the host's reset of the unit). In the clock of the write: a RAM
access the sequencer makes in that clock still happens (a WR or INC write
lands); an accumulate or a read result that lands in that clock still
updates ACC/RDQ/tmp; an `mput` the owner completes in that clock is
**ignored** (the engine still completes it: it saw the unit idle). From the
next clock the unit is idle; ACC, A, the pointers, CFG, RDQ and LGQ keep
their values, including any partial update a RUN made.

### 8.2 Instructions

Op 100 (PUSH/PULL) with bit 4 = 1 (the v4 assembler never sets it):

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
take a full 16-bit word for B. A8 and B8 select packed bytes only for the
corresponding RAM streams in RUN. Each operand is sign-extended to 17 bits,
or zero-extended if UA (for A) or UB (for B) is set. MULA samples UA when
it accepts A. MUL and MACC sample UB when they accept B. RUN extends each
RAM operand as it is read (`mput` stalls while BUSY, so CFG stays fixed
during RUN). Products are exact (17 x 17 bits) and ACC wraps modulo 2^40.

| r | Name | Effect | Busy clocks, uncontended |
|---|---|---|---|
| 0, 1, 2 | PA, PB, PW | pointer <- value[9:0] | 0 |
| 3 | CFG | value[9:0]: [4:0] S, [5] A8, [6] B8, [7] CLAMP8, [8] UA, [9] UB | 0 |
| 4 | BIAS | value[0] = 0: ACC <- sext40 {RAM[PA+1], RAM[PA]}, PA += 2. value[0] = 1: ACC <- 0, no RAM access | **4** (clear: **2**) |
| 5 | RUN | n = value[9:0]: n times ACC += A_k * B_k, A_k from the stream at PA, B_k at PB | **2n + 4**, including n = 0 |
| 6 | WR | RAM[PW] <- value, PW += 1 | 2 |
| 7 | INC | RAM[a] += 1 (0xFFFF stays), a = value[9:0] | **4** |
| 8 | RD | RDQ <- RAM[a], a = value[9:0] | **3** |
| 9 | MULA | A <- value | 0 |
| 10, 11 | MUL, MACC | ACC <- (or +=) A * value | 2 |
| 12 | LOG | LGQ <- lg8(value) | 1 |
| 13 | GIVE | OWNER <- value[1:0]: the owner hands the unit to another engine. ACC, A, the pointers, CFG, RDQ and LGQ are kept. Only the owner can issue it (a non-owner's `mput` does nothing), and since `mput` stalls while BUSY it lands only on an idle unit. A host MAC_CTRL write in the same clock wins. The new owner's `mput`/`mget` act from the next clock | 0 |
| 14-15 | - | nothing | 0 |

**Pipeline timing change.** A command that reads RAM waits one
extra clock for the registered response: BIAS was 3 (clear: 1), RUN was
2n + 3, INC was 3 and RD was 2. A clear and a zero-length RUN also
pay that clock, so the added cost is independent of the operand. INC issues its write three clocks after
its read grant in the absence of contention. RUN still issues successive A
and B reads on consecutive grants. A host abort discards outstanding read
tags; a response consumed at the abort edge still takes effect.

Pointer arithmetic is modulo 1,024. **RUN streams:** without A8, A_k is the
word at PA and PA advances after each term; with A8 each word gives two
operands, low byte first, and PA advances after the high byte; if n is odd
the last word's high byte is unused and PA still advances past it (B, PB,
B8 likewise). Each term reads the RAM exactly twice (A, then B), even when
a byte comes from a word already read. The last A operand stays in A.
**lg8(x)** = 8 m + f, m the index of x's top 1 bit, f the three bits below
it (zeros below bit 0); lg8(0) = 0.

**Contention.** Every RAM access waits for a clock in which no higher-priority
user takes the port. Each denied request adds one clock to BUSY.
For a fixed command sequence, control fields (including RUN length and BIAS
clear), ownership, configuration and grants, BUSY and the request/write
strobes have the same timing for every payload, RAM word and accumulator
value. INC and RD may address different words on that schedule.
[MAC constant-time proof](../formal/mac_ct.v)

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
