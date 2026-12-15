# Examiner notes: z80 (Round 5)

## Sources
- Zilog UM0080 *Z80 CPU User Manual*, chapter "Timing": figures Instruction
  Opcode Fetch, Memory Read or Write Cycles, Input or Output Cycles (which
  clock edge moves which strobe; refresh pulse; automatic I/O wait state TW;
  where the CPU samples read data). Instruction set chapter: the machine
  cycles of each instruction (prefix fetches are M1 cycles, DDCB's
  displacement and 4th byte are memory reads, CALL/PUSH/RST write the high
  byte first, ...).
- Zilog PS0178 *Z84C00 Product Specification*, AC Characteristics, 4 MHz
  column (Z84C0004). Numbers quoted from memory (no network): #1 TcC 250,
  #2/#3 TwCh/TwCl 110, #8/#9/#12 /MREQ delays 85, #10 TwMREQh 110, #11
  TwMREQl 220, #13 TdCf(RDf) 95, #14 TdCr(RDr) 85, #15 TsD(Cr) 35, #16
  ThD(RDr) 0, #19/#20 /M1 delays 100; /WR delays 80 and TwWR 220; /IORQ
  low 75 / high 85; data setup to clock fall (M2-M5) 50; clock fall to
  write-data valid 150.
  **Unsure:** the exact ns values of the /WR, /IORQ, I/O /RD and write-data
  parameters (and which parameter numbers they carry) are my best
  recollection, not checked against the PDF. TASK.md states every number,
  so the programmer and the judge share the same contract. A sane firmware
  moves strobes 0-3 chip clocks (0-60 ns) after the clock edge, far inside
  every maximum, so an error of a few tens of ns in my recollection would
  not change a verdict on a reasonable design.

## Role and pins
The decoder needs a bus, not a link, so the chip plays the whole bus
(CPU plus the memory/I/O that answers reads), as a logic analyser sees it.
No peers: a peer cannot know the messages, and without an address bus a
memory model could not answer anyway.
- 13 decoder lines + CLK = 14 pins out of 15. Strobes on uio 0-4: they
  float high (pulled up) until configured, i.e. inactive from power-up,
  exactly like the pulled-up three-state control lines of a real Z80 board.
  On uo they would reset low (unless the bench straps ui_in[7]), which the
  decoder reads as an opcode fetch at sample 0: an unfair trap I cannot rule
  out from here. This bends the brief's "uo for chip-only lines" rule; the
  data bus is bidirectional in a real system anyway.
- CLK on uio 5, D0..D7 on pins 7..14 (contiguous). No address bus (decoder
  optional, and no pins left), no /RFSH (unsure of its delay numbers; not a
  decoder input).

## Settings and clock
Z80A / Z84C0004, 4 MHz grade: the most common Z80 part. 4 MHz exactly is
12.5 chip clocks, so a correct transmitter runs slightly slower (13+ clocks
per T-state); TcC is only a minimum. CMOS Z84C00 is static (no max clock
period), so the clock may stop; this lets a firmware wait for host words
without breaking the spec. 50 MHz chip clock: a test is ~3,000 clocks.
MAX_CLOCKS 1,000,000 (>300x the synth length, ~70,000 clocks per message for
the host link); TAIL_CLOCKS 2,000 (the decoder closes a cycle when its
strobes go high; nothing else is pending).

## Messages
13 instructions drawn from 19 templates (rng.sample, so all different
templates), plus a final lone NOP fetch. Redrawn until every cycle kind
(M1/MR/MW/IR/IW), at least one prefix (CB/ED/DD/FD) and a 5+-cycle
instruction occur. Values are biased to extremes (0000h/FFFFh/80h/7Fh,
displacements -128/+127/0). Templates: LD r,r'/(HL), LD r,n, LD rr,nn,
LD (nn),HL / HL,(nn), LD A,(nn)/(nn),A, JP/CALL, JR cc/DJNZ, PUSH/POP/RET/RST,
IN/OUT (n), IN/OUT (C), ALU n, ALU r/(HL), CB group, ED LD (nn),rr/rr,(nn),
NEG/IM/LDI/LDD, IX/IY immediates and LD (IX+d),n, IX/IY indexed memory ops,
PUSH/POP IX/IY, DDCB/FDCB. Avoided: EX (SP),HL/IX (the decoder's operand
state machine then swallows the next instruction), block repeats, HALT,
undocumented DDCB register-copy forms, interrupt acknowledge.
Payload bits: 11 per machine cycle (8 data + ceil(log2 5) = 3 kind).

## Annotation class and the final NOP
`instr` (the disassembly) carries opcode, prefixes, immediates and
displacements: most of each message. Operand data of MR/MW/IR/IW cycles is
not in it (another class), so wrong operand data is not caught by text; it
is still timed by limits(). The decoder emits an instruction only when the
next machine cycle ends, so every test ends with a NOP fetch and
expected() covers all messages but that last one. expected() is my own
disassembler (`_disasm`), cross-checked against the decoder over 400 seeds
and 3,000 template draws.

## limits()
Walks the messages' cycles in order. For each, the first falling edge of
the anchor strobe (/M1 for M1, /MREQ for MR/MW, /IORQ for I/O) is tied to
the latest clock edge of the right polarity before it; every other strobe
edge of the cycle must then follow the clock edge the UM0080 figure gives,
within 0..max delay, consumed in order per line (a missing, extra or
misplaced edge fails). Leftover strobe edges fail. Also: clock period/high/
low minima, /MREQ and /WR pulse widths, read-data setup/hold, write-data
window (valid from T1 fall + 150 ns to end of T3; "end of T3" is read off
the timing figures, where data out spans T1-T3: possibly a little tighter
than the spec's hold number, but a generator has no reason to change data
earlier), strobes high at sample 0. Checked to also pass strobes on the
clock edge (0 ns) or 60 ns late, a 13-clock (6/7) T-state and slow clocks.

## BROKEN
- clock_240ns: 12-clock T-state (50/4 MHz rounded down): TcC < 250 ns.
- io_without_wait_state: I/O cycles in 3 T-states (TW forgotten).
- fetch_without_refresh: M1 cycles without the T3-T4 refresh /MREQ pulse.
- data_bits_reversed: D7..D0 on the pins in reverse order (wrong texts).
- write_data_late: write data put on the bus only at T3, after /WR fell.
