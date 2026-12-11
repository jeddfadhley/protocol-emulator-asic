# NEC IR transmitter (ir_irmp) on Chronium — notes

## Claimed grade

**pass.** The host only splits the message into two FIFO words: `address`
(16 bits) and `command | repeats << 8`. The firmware does all the protocol
work: leader, 32 bits LSB first, the inverted check byte (`mov x, ~osr`),
the stop burst, the R repeat codes and the 108 ms frame cycle (timed with
`TIME`). Host writes: 2 per message (limit 8), 0 in finish().

## Programs

| File | Engine | Instructions |
|---|---|---|
| `nec_tx.pasm` | 0 | 64 (one full page, origin 0) |

Configuration (handin.py): CLKDIV 1124, so one tick = 1125 clocks = 22.5 us
and T = 562.5 us = 25 ticks exactly; side-set 1 bit on pin 8 (uo_out[0])
drives the line; OUT_RIGHT (LSB first), PULL_THRESH 16, no autopull.
setup() loads the program, sets pin 8 high with PIN_SET (the model's reset
strap leaves it low), then enables engine 0.

How it works:
- On start the firmware holds the line high for 512 ticks (11.5 ms) before
  it takes the first message, so the line is high >= 10 ms before the first
  leader.
- Per message: pull A, pull W2; build ISR = (~C << 8) | C with two `in`;
  R = W2 bits 8-9 into the CRC register (used as plain storage; CRC_IN/OUT
  are off). Y = TIME at the leader's first tick.
- Bits: two copies of a constant-time bit loop (A from OSR, then C/~C);
  every path is 25 ticks of mark plus 25 or 75 ticks of space; the switch
  from the first 16 bits to the second is folded into the space.
- After every transmission (data frame or repeat), the program computes
  `Y + 4794 - TIME` and counts it down 1 tick per pass, so the next leader
  starts exactly 4800 ticks = 108.000 ms after the previous one. It then
  sends a repeat code if any are left, else goes back to the blocking pull
  (so a new data frame can never start earlier than 108 ms; if the host is
  late it starts later, which TASK.md allows).
- finish() polls (reads only) until the TX FIFO is empty and engine 0 is
  back at the blocking pull, i.e. after the last stop burst and the
  108 ms cycle after it; the line is idle high from the stop burst on.

## How I checked the waveform

`check_nec.py` (here) is my own decoder written from TASK.md: it splits the
pin-8 trace from `stranger/kit/run_handin.py --trace` into marks and spaces,
recognises leaders (9 ms) and their 4.5 ms / 2.25 ms spaces, decodes 32 bits
+ stop burst per frame, checks the check byte, every duration at +-5 %, the
108 ms repeat spacing, the >= 108 ms (-5 %) data-frame spacing, the 10 ms
idle before the first leader, the final high level, and compares the decoded
(address, command, repeats) list with the messages. It also prints every
distinct duration in clocks.

Results on the model (see the end of this file for the last run):
- every mark is 28125 clocks (562.50 us) or 450000 (9.000 ms); spaces
  28125 (562.5 us), 84375 (1687.5 us), 112500 (2.25 ms), 225000 (4.5 ms):
  all exact, 0 % error.
- repeat spacing 108.000 ms; data-frame spacing 108.203 ms when the message
  is already queued, later if it arrives later.
- 8 messages / 12 transmissions: address 0x0000, 0xFFFF, mixed values,
  command 0x00, 0xFF, repeats 0-2; host rule OK.

The low level from clock 0 until setup() writes PIN_SET (77 clocks) is the
reset strap (`ui_in[7]` low in the model), which TASK.md allows; my checker
ignores a low level that starts at clock 0.

## Manual: what was hard, missing or unclear

- **isa.md, register map, CLKDIV**: the width of CLKDIV is not stated (only
  "tick every CLKDIV+1 clocks"). I assumed 16 bits (the model stores the
  written word) and use 1124.
- **isa.md 2.4 / OUT destinations**: the 4-deep TX FIFO and blocking pull are
  clear; it was not explicit whether `in osr, 8` reads the OSR's current
  (shifted) value — it does (source 7 = OSR), and I use it before any `out`.
- **Program size**: a jump cannot leave its 64-word page without `page`; the
  assembler error was clear. My first version was 65 words; I shared the stop
  burst between frame and repeat code to fit 64.
- **Using the CRC register as storage**: the manual says `mov crc, x` writes V
  and `mov x, crc` reads it; with CRC_IN/CRC_OUT clear nothing else changes
  it (2.3). I rely on that; it is implied rather than stated.
- **Large constants**: `set` takes only 5 bits, so 4794 is built in ISR with
  three `in x, n` (section "SET destinations"). An immediate-load idiom
  would help in programming.md.
- **Reset strap**: the bench leaves `ui_in[7]` low, so pin 8 starts low;
  setup() raises it with PIN_SET (isa.md section 1).

Decisions I was unsure about:
- finish() returns after the 108 ms cycle that follows the last stop burst,
  not at the stop burst itself (~100 ms later than "once the last stop burst
  is on the wire"); the line is idle high throughout and the run stays far
  under 3.2 s.
- The repeat count R is masked to 2 bits; values outside 0..3 are not in
  the test.

## Last run (model, `run_handin.py ir_irmp m8.json --trace ... --max 160000000`)

Messages: (0x04FB, 0x08, R2), (0x0000, 0x00, 0), (0xFFFF, 0xFF, 0),
(0x1234, 0xA5, 0), (0x00FF, 0x5A, 1), (0xBEEF, 0x01, 0), (0x8001, 0x80, 0),
(0x7E81, 0xFE, 1): 8 messages, 12 transmissions, all queued at once.

```
send #0..#7: 2 host writes each (limit 8); finish: 0 (limit 4); host rule: OK
67960123 clocks (including a 2.5 M-clock tail)
12 transmissions; periods (ms): R108.000, R108.000, D108.203, D108.203, D108.203,
  D108.203, R108.000, D108.203, D108.203, D108.203, R108.000
  mark    28125 clocks =    562.50 us  x268
  mark   450000 clocks =   9000.00 us  x12
  space   28125 clocks =    562.50 us  x132
  space   84375 clocks =   1687.50 us  x124
  space  112500 clocks =   2250.00 us  x4
  space  225000 clocks =   4500.00 us  x8
first leader at clock 590704 (11.8 ms), high since clock 77
OK (decoded messages equal the sent ones)
```

A data frame that follows a queued message starts 108.203 ms after the
previous start (9 ticks for the two pulls and the byte preparation), which
TASK.md allows ("later is allowed"). Repeat codes are exactly 108.000 ms apart.

A bug I found along the way: `bench.send()` (sw/pemu/hostapi.py) gives up
after 100,000 polls (~6 ms on the model), but a queued message must wait up
to several 108 ms cycles for FIFO room. send() now polls STATUS itself with
`bench.run(5000)` between reads (reads are free).
I could not run it on the RTL (not available here). The firmware does not
depend on host timing, only on its own tick count and TIME.
