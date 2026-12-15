# counter (74HC161-style pulse counter driver) on Chronium

## Claimed grade: pass

The host only pushes N (one 16-bit word per message, 1 host write of the 6
allowed) into engine 0's TX FIFO. The firmware makes every edge: the clear,
the recovery gap and the N pulses. finish() writes nothing; it only reads
STATUS until the FIFO is empty and the engine is stalled on its `pull` again.

## Programs

- `counter.pasm`: **5 instructions**, engine 0, CLKDIV 0 (1 tick = 20 ns),
  `.side_set 2` at side base 8 (bit 0 = CP = pin 8, bit 1 = /MR = pin 9).
  - `pull` (stalled while idle; its side-set holds /MR high, CP low)
  - `out x, 16` side /MR low, 2 clocks (the clear)
  - `jmp x--` side /MR high, 2 clocks (recovery before the first CP rise; X = N-1)
  - loop: CP high 2 clocks / CP low 2 clocks + `jmp x--`, N passes.

Timing per message: /MR low 2 clocks (40 ns); the first CP rise 2 clocks after
/MR goes high (t_rec 40 ns); each pulse 2 clocks high, 2 low (80 ns period,
12.5 MHz). Worst case 65,535 pulses = 262,148 clocks. ~95,000 pulses take about
400,000 clocks, far below 10,000,000.

## How I checked the waveform

I wrote `check.py` (in this folder), a decoder built from TASK.md. It reads
the `run_handin.py --trace` output and checks each clock of CP/MR: each /MR
falling edge is a clear; it counts CP rising edges between clears and compares
the counts with the messages. It flags any CP rise while /MR is low, any CP
rise before the first clear, a first rise less than 1 clock after /MR
returns high, any level shorter than 1 clock, and the end clock. Runs:
- 46 messages, including 1, 2, 300 and 65535: OK (483,731 clocks)
- 143 messages, 99,847 pulses: OK (401,146 clocks)
- 2,000 messages of 1-3 pulses (host feeding rate): OK
- Negative test: the same trace against changed messages makes it FAIL.
I also listed every level duration: every CP and /MR level lasts at least 2
clocks. The only /MR low that is not a clear is the power-up hold at clocks
0-2 (reset strap low). It has no CP rise in it, and setup releases /MR with
PIN_SET after it has cleared CP.
The host rule was OK in every run (1 write per send, 0 in finish).

## Decisions and doubts

- I chose 2 clocks (40 ns) for every level and for t_rec, where TASK.md asks
  for at least 1. This costs nothing in time and leaves margin for a real
  74HC161 at 4.5 V, whose minimum pulse widths and t_rec are in the 15-20 ns
  range (from memory, with no data sheet here).
- setup() writes PIN_CLR(CP) and then PIN_SET(/MR) before it starts the
  engine, so the idle levels hold before the firmware runs. That rising edge
  on /MR ends the power-up clear, which TASK.md allows. The first message
  still makes its own clear.
- An N outside 1..65535 raises an error on the host. N = 0 would otherwise
  give 65,536 pulses.

## Manual: what was hard, missing or unclear

- programming.md "Assembler": `python3 -m pemu.asm --timing` fails here
  (`ModuleNotFoundError: pemu.timing`), so I counted ticks by hand and from
  the trace.
- programming.md / isa.md 3 ("Instruction encoding"): neither says which
  side-set bit goes to which pin. I assumed bit k goes to SIDE_BASE + k (as on
  PIO), and the trace confirmed it.
- isa.md 4 (register map, STATUS): finish() needs "engine idle at its pull".
  I built that from TX level = 0, PC = 0 and STALLED. It works, but there is
  no single "waiting on pull" bit.
- The manual refers to example programs (`sw/programs/`) that are not here.
  This task did not need them.
