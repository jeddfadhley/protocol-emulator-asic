# mcs48 examiner notes

## Sources
- Intel data sheet "8048AH/8035AHL/8049AH/8039AHL/8050AH/8040AHL HMOS
  Single-Component 8-Bit Microcomputer" (order 210970): A.C. Characteristics
  table (11 MHz column) and the "Instruction Fetch From External Program
  Memory" waveform.
- Intel "MCS-48 Family of Single Chip Microcomputers User's Manual" (9800270),
  "Expanding the MCS-48 System" / "External Program Memory": BUS carries
  A0-A7 then the instruction byte, P20-P23 carry A8-A11, ALE latches the low
  address on its falling edge, /PSEN strobes the memory.
- All from memory (no network). The URL in TASK.md is the bitsavers directory
  of MCS-48 documents; I did not verify the exact file names.

## What the decoder does (judge's behaviour, not given to the programmer)
Address = {A11..A8, D7..D0} sampled at ALE falling; data = D7..D0 sampled at
the sample where /PSEN reads high again; one annotation per /PSEN rise after
the first ALE fall. Only one annotation class exists ("romdata"), so that is
the class used. The optional A12 channel is left unmapped (it is not an
MCS-48 pin, just a software I/O line in the decoder author's setup).

## Key decision: no peer, the chip plays CPU + memory
On real hardware the memory drives BUS during /PSEN. A peer ROM model would
be more faithful, but the bench's device API (step latency, how a chip drive
and a device drive on the same uio wire combine) is not documented in the
files I may read, and the selftest never exercises peers, so a peer could
break the real judge untested. So a message is (address, data) and the chip
produces the whole fetch cycle, as a ROM emulator / bus replayer would. The
limits then include the memory-side limits (tRD2, tDR) as well as the CPU's.
Payload bits: 12 + 8 = 20 -> 7 host words per message.

## Settings
11 MHz part (8049/8039-class, the data sheet's fastest and most common
column). 50 MHz chip clock: a fetch cycle is ~70 clocks, far under 40e6.
MAX_CLOCKS 2,000,000 (16 messages at >= 68 clocks each is ~1.1k clocks; the
rest is host write time and setup; > 2x margin). TAIL_CLOCKS 2000: the
decoder emits at the /PSEN rising edge, nothing to close.

## Limits (11 MHz column, t = 90.9 ns), rounded to 20 ns samples
| limit | value | in clocks |
|---|---|---|
| tLL ALE width | >= 150 ns | >= 8 |
| tAL addr setup to ALE fall | >= 70 ns | BUS & A8-11 stable 4 clocks before the fall sample |
| tLA addr hold after ALE fall | >= 50 ns | BUS stable fall .. fall+2 |
| tLAFC2 ALE fall -> /PSEN fall | >= 60 ns | >= 3 |
| tCC2 /PSEN width | >= 350 ns | >= 18 |
| tRD2 /PSEN fall -> data | <= 210 ns | stable from pf+10 |
| tDR data hold | >= 0 ns | stable through the first /PSEN-high sample |
| tCA2 /PSEN rise -> ALE rise | >= 320 ns | >= 16 |
| tCY ALE -> ALE | >= 1.36 us | >= 68 |
Unsure: the exact numbers come from memory of the 11 MHz column; tLL, tAL,
tLA, tCC2, tLAFC2, tCY I am confident of; tRD2 (210) and tCA2 (320) less so
(formulas 4t-170 ~ 194 and 4t-40 ~ 320 are my recollection). They sum
consistently to 15t per cycle. A8-A11 held through /PSEN is from the manual's
description (they are not latched, the memory needs them during the read),
not a numbered A.C. parameter. Not checked: tAFC2 (address float before
/PSEN, 10 ns) and tDR max (110 ns memory float): bus float is not visible in
the trace (a released uio pin reads 1, the same as a driven 1). ALE before the
first fall (reset strap level) and /PSEN pulses before any ALE fall are
ignored.

## Messages
16 per seed: 0x000:00 and 0xFFF:FF first, then shuffled blocks of 0xAAA:55,
0x555:AA, 0x800:01, 0x0FF:80, 0xF00:0F, one fetch whose byte equals its
address low byte, a sequential run of 3 addresses, one address fetched twice
back-to-back, and random fills.

## Broken waveforms
- psen_too_short: /PSEN low 300 ns (tCC2).
- data_too_late: byte appears 300 ns after /PSEN falls (tRD2).
- address_hold_short: BUS address released 20 ns after ALE falls (tLA).
- ale_too_short: ALE high 100 ns (tLL).
- cycle_too_fast: cycles 1.2 us apart (tCY).
- address_bits_reversed: A0-A7 MSB-first on BUS (wrong bit order -> texts).
- address_halves_swapped: A0-A3 and A8-A11 exchanged (wrong pins -> texts).
