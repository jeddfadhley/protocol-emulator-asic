# Examiner notes: lpc (Round 5)

## Sources (no network; from memory)
- Intel Low Pin Count (LPC) Interface Specification, Rev 1.1, August 2002: signals (ch. 2),
  field definitions START / CYCTYPE+DIR / ADDR / TAR / SYNC / DATA (ch. 4), memory and I/O
  read cycles (ch. 5). LPC signals use PCI 3.3 V electrical and AC timing.
- PCI Local Bus Specification Rev 2.2, sec. 4.2.3.1 (Table 4-5: Tcyc >= 30 ns, Thigh/Tlow
  >= 11 ns, frequency may change, clock may be stopped only low) and sec. 4.2.3.2 (Table 4-6:
  Tval 2-11 ns, Tsu 7 ns, Th 0 ns).
- Unsure: chapter/section numbers and the exact Intel URL are from memory and could not be
  checked. The field values used (START 0000, CYCTYPE 0000/0100, MSN-first address,
  LSN-first data, TAR 1111 x2, SYNC 0000) I am confident of; they also agree with the
  decoder's field tables.

## What the decoder actually does (why the edge placement is fixed)
Read decoder/lpc/pd.py carefully; three facts shaped the test:
1. It waits for an edge on any of its six channels and treats an event as a clock when LCLK
   is 1 and `oldlclk == 0`; `oldlclk` is not updated on such events, so after the first falling
   edge **every change of LFRAME#/LAD while LCLK is high is processed as another clock**.
2. On the first clock where it sees LFRAME# high it still is in its START state: it consumes
   that clock as START and reads CYCTYPE from the next one. A spec-correct cycle whose
   signals all change while LCLK is low is therefore decoded **one clock late** (wrong type,
   then TAR warnings or a negative-shift exception). Changing everything just after the rising
   edge (the PCI Tval style) makes it read every changed nibble twice.
3. Its state machine order is ADDR, TAR, SYNC(one clock), DATA(one byte), TAR: only read
   cycles with zero wait states decode; writes (DATA before TAR) and DMA (crash) do not.

The only spec-legal waveforms it reads correctly have LFRAME# released while LCLK is still high
after the START edge (that change is the extra "clock" it consumes as START) and LAD never
changing while LCLK is high. I made that a fixed, uniform edge placement, written in TASK.md as
a requirement (not as a decoder fact): LAD changes only while LCLK is low; LFRAME# changes only
on the 2nd chip clock of a high phase. Both satisfy PCI Tsu/Th. This is a test setting chosen
so that a spec-correct host is judged correctly; it is stricter than the spec's own
sub-cycle freedom, and I chose it because the alternative is a test nobody can pass. Tval
(2-11 ns after the edge) cannot be resolved at 20 ns per sample and is not checked.

## Settings
- Chip clock 50 MHz (frames are 52-68 chip clocks; no reason to lower it).
- LCLK 12.5 MHz, 2 high + 2 low chip clocks. 33 MHz (30 ns = 1.5 clocks) cannot be made with
  whole-clock edges; PCI allows any frequency up to 33 MHz. The high phase must be >= 2 clocks
  for the LFRAME# placement; the low phase is >= 2 so the peripheral model's falling-edge reply
  lands in the low phase whether the bench applies a device's pulls on the same or the next
  clock (I could not see the bench code; checked both in a scratch run, both decode clean).
  Low phases may be stretched (clock stopped low, PCI 4.2.3.1); high phases may not.
- Pins: LAD[3:0] = uio 0-3 (the peripheral drives them too), LFRAME# = 8, LCLK = 9.
  LRESET# and the optional sideband signals are not used (the decoder ignores them).

## Messages and annotation
- Message: `{"cycle": "io"|"mem", "addr": int}`, an I/O read (16-bit) or memory read (32-bit).
  Only reads are tested because the decoder cannot read writes (above). Each draw has
  extremes (io 0x0000/0xFFFF, mem 0/0xFFFFFFFF, the reset vector 0xFFFFFFF0), alternating
  patterns, a typical Super-I/O/POST port, and 3-7 random cycles, shuffled: 11-15 messages.
- Payload bits: 1 (cycle type) + address width = 17 / 33 (7 / 9 host words).
- ANNOTATION = "addr": its text carries the whole address, and its width (4 or 8 hex digits)
  carries the cycle type. Data comes from the peripheral, not from the message.
- MAX_CLOCKS 2,000,000: the wire needs < 1,100 clocks for 15 cycles; the rest is host SPI
  traffic and setup, far below this. TAIL_CLOCKS 2,000 (the decoder closes a cycle on its last
  TAR clock, so the tail is only margin).

## Peer
`LpcPeripheral`: samples on rising LCLK, answers START 0000 + I/O/memory read with SYNC 0000
(1 clock), a data byte from the address (LSN first), TAR 1111 then release; LAD changes only on
falling edges. synth() includes exactly these replies (verified equal for same-clock pulls).

## Limits (hidden.py `limits`)
1. LCLK high exactly 2 chip clocks, low >= 2 (setting; PCI 2.2 Table 4-5 minima, stop only low).
2. LAD changes only while LCLK low (PCI Tsu 7 ns / Th 0 ns at 20 ns resolution).
3. LFRAME# changes only on the 2nd sample of a high phase (Tsu/Th; fixed placement).
4. Every cycle complete: 8 + address-nibbles clocks after START with LFRAME# high (LPC ch. 5;
   the decoder already emits the address before a cycle ends, so it would not notice).
All are checked from the first rising LCLK edge, so reset/setup levels are free.

## Broken waveforms
- `lframe_with_lad`: LFRAME# changed on the falling edge together with LAD (limit 3; decoder
  misreads/crashes).
- `addr_lsn_first`: address nibbles least significant first (decoded address differs).
- `lad_on_rising_edge`: LAD changes on the same chip clock as LCLK rises: no setup (limit 2).
- `lclk_25mhz`: LCLK 1 high / 1 low (limit 1; decoder misreads).
- `last_cycle_cut`: clock stops right after the host TAR of the last cycle, so the peripheral
  never gets its SYNC/DATA/TAR clocks (limit 4 only: the decoder texts still match).
