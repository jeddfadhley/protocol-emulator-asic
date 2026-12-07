# PEMU architecture and ISA reference (v4)

PEMU is a programmable protocol emulator. Two small **engines**, each with
its own 64-word instruction memory, run programs and drive or sample up to 16 pins
with cycle-exact timing. A host (for example the RP2040 on the Tiny Tapeout
demo board) loads programs and moves data over an SPI slave interface. A
128-word **packet RAM** with two DMA channels feeds the engines at wire
speed, so a burst (an Ethernet frame, for example) does not depend on how
fast the host is.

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

**Differential pairs.** With `PINCFG.DIFF` set, every write an engine makes
to pin `OUT_BASE` (value or direction, from any instruction or side-set) is
also applied to pin `(OUT_BASE + 1) mod 16`: the value inverted, the
direction the same. The mirror is taken after side-set has won over the
instruction's own write, and it replaces any other write by that engine to
the pair pin in the same tick. The other engine and the host can still write
the pair pin, with the usual priority (see Pin writes). This drives a differential line (10BASE-T,
RS-485) from one data bit, and releases both wires together.

**Half-clock timing.** `mov pins, src late` (MOV op 3 with destination
PINS) writes the pins like `mov pins, src`, but the pads change half a clock
later, on the falling clock edge. `PIN_OUT`, the loopback and everything
else inside the chip see the new value at once. Only the pads are late. Each
pin remembers whether its last value write was late (`PIN_LATE`). Any other
value write to that pin clears that, even one of the same value: a non-late
engine write, a host write to `PIN_OUT`, or `PIN_SET`/`PIN_CLR` with that
pin's bit set. Direction writes leave it alone, and `PIN_OE` is never late.
When two writes to a pin meet in one clock, the one that wins the value
also sets the flag. Side-set writes are never late, and the `DIFF` mirror
copies the late flag. This gives the outputs
10 ns resolution at 50 MHz. `eth_tx` uses it so that both halves of every
10BASE-T bit are exactly 50 ns (2.5 clocks).

Inputs pass through a 2-flop synchronizer. A level present on an input at
rising clock edge k is in `PIN_IN` after edge k + 1, and the first
instruction that sees it is the one evaluated at edge k + 2. (A `wait`
completes at edge k + 2, and the instruction after it acts at edge k + 3.)

**Loopback mode** (`CTRL.LOOPBACK`) replaces the input of every pin with what
the chip itself is driving: pins 0-7 read `PIN_OE ? PIN_OUT : 1` (a released
pin reads as pulled up), and pins 8-15 read `PIN_OUT`. There is no
synchronizer delay in loopback. One engine can then talk to the other with no
external hardware, which makes on-chip self test possible.

## 2. Engines

Each engine has:

| State      | Width | Notes |
|------------|-------|-------|
| `PC`       | 6     | relative to `ORIGIN` |
| `X`, `Y`   | 16    | scratch registers and loop counters |
| `ISR`      | 16    | input shift register, with a bit count of 0-16 |
| `OSR`      | 16    | output shift register, with a count of 0-16 (16 = empty) |
| `CRC`      | 16    | left-justified CRC shift register |
| `TIME`     | 16    | counts engine ticks, wraps |
| `WAKE`     | 6     | a condition armed by `wake` for the next WAIT (v4) |
| `ANNUL`    | 1     | set by a `skip` whose condition held: cancel the next instruction (v4) |
| TX FIFO    | 4x16  | host to engine |
| RX FIFO    | 4x16  | engine to host |

### 2.1 Ticks and timing

An engine advances on a **tick**. With `CLKDIV = N`, a tick happens every
N+1 clocks. The divider is held at 0 while the engine is disabled, so if
`EN` is set by a write at clock edge w, ticks fall at edges w + 1 + N,
w + 1 + N + (N+1), ... A restart (section 4) acts at edge w + 1 and is not a
tick; ticks then fall at w + 1 + (N+1), w + 1 + 2(N+1), ... So engines
restarted by one write, or enabled together from disabled, tick together.
On each tick:

1. If the delay counter is non-zero it decrements, and nothing else happens.
2. Otherwise the instruction at `(ORIGIN + PC) mod 64` in the engine's own
   instruction memory executes. It either
   **completes**, or **stalls** (a WAIT whose condition is false, a blocking
   PUSH/PULL, or autopush/autopull that cannot proceed). A stalled
   instruction runs again on the next tick. A stall changes nothing but the
   side-set pins, the WAIT's timeout counter and edge-armed state, and
   `STALLED`: a stalled `IN` or `OUT` does not shift, count or feed the CRC.
3. When it completes, `PC` moves on and the delay counter loads the
   instruction's delay field.

So every instruction takes exactly `1 + delay` ticks, plus any stall ticks.
`TIME` increments on every tick. An instruction that reads `TIME` sees the
value from before its own tick's increment.

**Side-set** pins are written on every tick on which the instruction is
evaluated, including stalled ticks. They are not written during delay ticks.

**Next PC:** if the instruction does not jump and `PC == WRAP_TOP`, the next PC
is `WRAP_BOTTOM`. Otherwise it is `PC + 1` (mod 64). Wrapping costs no cycles.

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

The counts saturate at 16. An `IN` past 16 bits still shifts (the oldest
bits fall out) and the count stays 16. The bits shifted into the OSR behind
the data are 0, so an `OUT` from an empty OSR (no autopull) gives zeros and
the count stays 16. `IN` takes the low n bits of the source in order: they
become ISR bits n-1..0 when shifting left, 15..16-n when shifting right.
`OUT` to X, Y or ISR writes the n bits zero-extended.

### 2.5 Conditions, skip, wake and add (v4)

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
takes its `1 + delay` ticks and still drives its side-set. So a program
takes the same time whichever way the condition goes, and a clock made
with side-set keeps its shape. `skip` + `mov` (or `set`, `in`, ...) makes
that one instruction conditional. `skip` + `jmp` is a conditional jump on
any condition, and both outcomes reach their next instruction after the
same number of ticks. A cancelled instruction completes as a no-op: a
cancelled `wake` arms nothing, a cancelled `skip` cancels nothing, and a
cancelled WAIT (or any other cancelled instruction) drops an armed WAKE
condition.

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
| 1   | `pin`   | pin `(IN_BASE + index) mod 16` == pol |
| 2   | `flag`  | event flag `index[2:0]` == pol. When pol = 1, the flag is cleared as the wait completes. |
| 3   | `edge`  | `index[2:0]` selects pin `(IN_BASE + index[2:0]) mod 16`. With `index[3]` = 0: the pin has been seen at `!pol` and is now `pol`, both during this WAIT. With `index[3]` = 1 (**any edge**, assembler `wait any edge n`): the pin differs from the level it had on this WAIT's first evaluation; `pol` is ignored. |

With `T` = 1 (assembler suffix `timeout`) the wait can trap, see 2.2.

The first evaluation of an any-edge WAIT records the pin level and arms the
wait, so it never completes on that evaluation. An edge that is already
visible then counts as the starting level. Restart clears the armed bit and
the recorded level.

### Sources (IN [7:5] and MOV [2:0])

`0 PINS` (inputs rotated right by `IN_BASE`), `1 X`, `2 Y`, `3 NULL` (zeros),
`4 CRC`, `5 TIME`, `6 ISR`, `7 OSR`. `IN` uses the low n bits.

### OUT destinations

`0 PINS` (n bits at `OUT_BASE`), `1 X`, `2 Y`, `3 NULL`, `4 PINDIRS`,
`5 PC`, `6 ISR` (count becomes n), `7 NULL` (same as 3: the bits are
shifted out and discarded).

### MOV destinations and ops

Destinations: `0 PINS` (`OUT_COUNT` bits at `OUT_BASE`), `1 X`, `2 Y`,
`3 CRC`, `4 PINDIRS`, `5 PC`, `6 ISR` (count = 0), `7 OSR` (count = 0).

Ops: `0` none, `1` invert (`~`), `2` bit-reverse (`::`), `3`: with
destination PINS, late (the pads change half a clock later, see section 1);
with X or Y, add (`mov x, x + src`, see 2.5); with any other destination it
acts as none.

### SET destinations

`0 PINS` (`SET_COUNT` bits at `SET_BASE`), `1 X`, `2 Y`, `3 FLAG`
(imm[4] = 0 sets flag imm[2:0], imm[4] = 1 clears it), `4 PINDIRS`,
`5 WAKE` (imm = condition, see 2.5), `6 SKIP` (imm = condition), `7`
reserved (NOP).

### PUSH / PULL

- `PUSH`: with if-full, does nothing unless the ISR count is at least
  `PUSH_THRESH`. If the RX FIFO is full it stalls when blocking; otherwise the
  data is dropped and `RX_OVERFLOW` is set. The ISR and its count are cleared.
- `PULL`: with if-empty, does nothing unless the OSR count is at least
  `PULL_THRESH`. If the TX FIFO is empty it stalls when blocking; otherwise
  `OSR = X`. The OSR count is cleared.

### Pin writes

Writing n bits at base b sets pin `(b + k) mod 16` to bit k of the value.
Within one engine, side-set wins over the instruction's own pin write. Across
engines, engine 1 wins over engine 0, and a host write to `PIN_OUT`/`PIN_OE`
wins over both.

### Event flags

There are 8 shared flags. Engines change them with `SET FLAG` and `WAIT flag`
(auto-clear). Both engines evaluate their instructions with the flags as
they were before the clock, so engine 1 does not see a flag that engine 0
changes in the same clock. The changes then apply: engine 0 first, then
engine 1, then a host write to `FLAGS`, `FLAG_SET` or `FLAG_CLR` on top (a
WAIT whose auto-clear loses to the host still completes).

## 3a. Packet RAM and DMA

The packet RAM holds 128 16-bit words. The host reaches it through
`RAM_ADDR` and the `RAM_DATA` port: a write stores the word at `RAM_ADDR`
and increments it; a read returns the word at `RAM_ADDR` and increments it
when the word commits (an aborted read does not advance). Addresses wrap at
128.

Each engine has one DMA channel (`DMA0`, `DMA1`) that moves words between the
RAM and that engine's FIFOs with no host involvement:

- **TX** (`DIR` = 0): RAM to TX FIFO. A transfer happens when the TX FIFO
  held fewer than 4 words at the start of the clock, the host is not
  writing that engine's FIFO port, and the host is not loading a read of
  `RAM_DATA` in the same clock (the RAM has one read port).
- **RX** (`DIR` = 1): RX FIFO to RAM. A transfer happens when the RX FIFO
  held at least one word at the start of the clock, the host is not
  committing a read of that FIFO port, and the host is not writing
  `RAM_DATA` in the same clock.

A channel is active while `COUNT` is non-zero. Each transfer moves one word,
increments `ADDR` (mod 128) and decrements `COUNT`. A `COUNT` of 255 never
decrements: the channel runs forever as a ring buffer, and the host follows
`ADDR` (used for continuous capture, e.g. the USB sniffer). At most one transfer
happens per clock: channel 0 goes first if it can transfer, otherwise
channel 1. A host write to a `DMAn` register in the same clock as a transfer replaces
the channel's own `ADDR`/`COUNT` update, but the transfer itself still
happens (the word moves); FLUSH empties the FIFOs after any transfer
in that clock. The engine's own FIFO operations in the same clock happen as
usual, so a TX transfer and an engine pull, or an RX transfer and an engine
push, can coincide.

A TX DMA keeps up to 4 words queued, so an engine can stream one word per
16 clocks or slower without ever stalling.

## 4. Host interface

SPI mode 0, MSB first, `SCK` at most `clk / 8`. A transaction:

```
CS_N low, command byte {R/W (1 = read), addr[6:0]}, then 16-bit words, CS_N high
```

Each word is read from or written to `addr`. The address then increments,
except for the streaming ports (the FIFO port at offset `0xF` of an engine
block, and `RAM_DATA`), so a burst can stream data. The address is 7 bits
and wraps from 0x7F to 0x00. A write word cut short (`CS_N` rising before
its 16th bit) is not written. For reads, `MISO` carries the word starting on the SCK falling
edge after the command byte. No dummy bytes are needed.

A read of a FIFO port pops the RX FIFO only when the 16th bit of the word
has been clocked, and only if the FIFO held data when the word started. A
read that is cut short leaves the data in the FIFO, and an empty FIFO reads
as 0 without losing a word that arrives during the read.

### Register map

| Addr        | Name     | Description |
|-------------|----------|-------------|
| 0x00-0x3F   | IMEM     | write only: instruction memory word `addr`, of the engines selected by `IMEM_SEL`. Reads return 0. |
| 0x40 + 16e  | engine e block, below | |
| 0x60        | CTRL     | [0] EN0, [1] EN1, [2] LOOPBACK. Write-only pulses, acting on the clock after the write: [4] RESTART0, [5] RESTART1, [6] STEP0, [7] STEP1, [8] FLUSH0, [9] FLUSH1 |
| 0x61        | FLAGS    | [7:0] event flags |
| 0x62        | PIN_IN   | read only: the inputs engines see |
| 0x63        | PIN_OUT  | |
| 0x64        | PIN_OE   | |
| 0x65        | ID       | read only: `0x5045` ("PE") |
| 0x66        | PIN_SET  | write only: `PIN_OUT \|= value` |
| 0x67        | PIN_CLR  | write only: `PIN_OUT &= ~value` |
| 0x68        | RAM_ADDR | [6:0] packet RAM address for the host port |
| 0x69        | RAM_DATA | packet RAM port (streaming, see 3a) |
| 0x6A        | DMA0     | engine 0 channel: [6:0] ADDR, [14:7] COUNT (words), [15] DIR (1 = RX) |
| 0x6B        | DMA1     | engine 1 channel, same layout |
| 0x6C        | FLAG_SET | write only: `FLAGS \|= value[7:0]` |
| 0x6D        | FLAG_CLR | write only: `FLAGS &= ~value[7:0]` |
| 0x6E        | VERSION  | read only: `0x0004` |
| 0x6F        | PIN_LATE | read only: pins whose last value write was late (see 1, half-clock timing) |
| 0x70        | IMEM_SEL | [0] engine 0, [1] engine 1: the instruction memories an `IMEM` write reaches. Reset 3 (both). |

Write-only registers (`PIN_SET`, `PIN_CLR`, `FLAG_SET`, `FLAG_CLR`) and the
unused addresses 0x71-0x7F read 0. `CTRL` reads back [2:0] only (the pulse
bits read 0). Writes to read-only registers and unused addresses are
ignored.

Engine block offsets:

| Off | Name     | Reset  | Fields |
|-----|----------|--------|--------|
| 0x0 | CLKDIV   | 0      | tick every CLKDIV+1 clocks |
| 0x1 | PROG     | 0xFC00 | [3:0] ORIGIN / 4, [9:4] WRAP_BOTTOM, [15:10] WRAP_TOP |
| 0x2 | PINMAP   | 0      | [3:0] OUT_BASE, [7:4] SET_BASE, [11:8] SIDE_BASE, [15:12] IN_BASE |
| 0x3 | PINCFG   | 0      | [3:0] OUT_COUNT (0 = 16), [6:4] SET_COUNT (0-5), [8:7] SIDE_COUNT (0-3), [9] SIDE_PINDIR, [10] DIFF, [15:12] JMP_PIN |
| 0x4 | SHIFT    | 0      | [0] IN_RIGHT, [1] OUT_RIGHT, [2] AUTOPUSH, [3] AUTOPULL, [7:4] PUSH_THRESH, [11:8] PULL_THRESH, [12] CRC_IN, [13] CRC_OUT |
| 0x5 | TIMEOUT  | 0xFFFF | wait timeout, in ticks |
| 0x6 | TRAP     | 0      | [5:0] trap address |
| 0x7 | CRCPOLY  | 0      | |
| 0x8 | CRC      | 0      | read/write |
| 0x9 | X        | 0      | read/write |
| 0xA | Y        | 0      | read/write |
| 0xB | ISR      | 0      | read only |
| 0xC | OSR      | 0      | read only (count 16, empty) |
| 0xD | STATUS   | 0      | [4:0] PC bits 4-0, [15] PC bit 5, [7:5] TX level, [10:8] RX level, [11] STALLED, [12] TIMED_OUT, [13] RX_OVERFLOW, [14] TX_OVERFLOW. Write 1 to bits 12-14 to clear them; if the engine raises the same bit in that clock, the clear wins and the event is lost. STALLED is 1 when the engine's last tick evaluated an instruction that did not complete (a stall, or a WAIT that trapped); a completing or delay tick and a restart clear it, and it holds while the engine does not tick. |
| 0xE | TIME     | 0      | read only |
| 0xF | FIFO     | empty  | write: push to the TX FIFO (dropped and `TX_OVERFLOW` set when full). Read: pop the RX FIFO (0 when empty). |

`SET_COUNT` values 6 and 7 act as 5.

**Restart** resets PC, the delay counter, ISR, OSR (count 16, empty), the
timeout counter, the edge-armed bit and recorded level, the armed WAKE
condition, a pending SKIP cancel, TIME, the clock divider and `STALLED`.
ISR and OSR become 0. It does not affect the DMA channels. It keeps X, Y,
CRC, the FIFO contents, the sticky `TIMED_OUT`, `RX_OVERFLOW` and
`TX_OVERFLOW` bits and the configuration. **Step** runs one tick of a
disabled engine, whatever its `CLKDIV`; on an enabled engine it does
nothing. **Flush** empties both FIFOs of an engine. When one `CTRL` write
asks for several pulses: restart wins over step (no tick runs), and a flush
empties the FIFOs after the step's own FIFO operations.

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
   pulses. Now: one tick whatever `CLKDIV` is, nothing on an enabled engine,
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
    wins, and that event is lost.
12. **Flags read in the same clock** (3, event flags). Was: write order only.
    Now: both engines read the flags from before the clock; a WAIT whose
    auto-clear loses to a host write still completes.
13. **Host reads and SPI boundaries** (4). Was: reads of write-only
    registers, the address after 0x7F and cut-short write words unstated.
    Now: they read 0 (`CTRL` reads [2:0]); the address wraps to 0x00; a
    cut-short write word is dropped. (The SPI points need the RTL: checked
    with a cocotb run, not pinned in the model test.)
14. **Cancelled instructions and reserved encodings** (2.5, 3). Was: open
    whether a cancelled `wake`/`skip`/WAIT arms, cancels or keeps anything.
    Now: a cancelled instruction is a no-op that also drops an armed WAKE;
    OUT destination 7 is the same as NULL (3); MOV op 3 with a destination
    other than PINS, X or Y is a plain move.
