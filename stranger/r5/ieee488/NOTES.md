# ieee488 examiner notes

## Spec relied on
IEEE Std 488.1-1987 (reaffirmed 2003; IEC 60625-1), from memory (no network):
- clause 2.3 Source Handshake: SGNS/SDYS/STRS/SWNS; DAV true only after T1 and
  RFD (NRFD false); DAV false only after DAC (NDAC false); time value
  T1 >= 2 us (footnote: shorter T1 — 1100 / 700 / 500 ns — allowed only with
  three-state drivers and, for 500 ns, only for bytes after the first after ATN
  goes false).
- clause 2.4 Acceptor Handshake: idle ACRS = NRFD false, NDAC true; the peer.
- clauses 2.5/2.6 Talker: END = EOI true with ATN false, sent with the last byte.
- clause 2.9 Parallel Poll: IDY = EOI and ATN true.
- clause 2.12 Controller: ATN true marks multiline interface messages.
- clause 3 electrical: negative logic (low = true).
- multiline interface message coding table (ACG/UCG/LAG/TAG/SCG; DIO8 unused).
Clause numbers are the 1987 edition as I remember them; the function names
(SH, AH, T, PP, C) are the unambiguous references.

## Choices
- **Mode.** Parallel GPIB (the IEC/Commodore serial variant is a different bus).
  Chip = controller-in-charge + talker, the only source; it sends both
  interface messages (ATN) and data, the most common real controller job.
- **Pins.** 13 lines. NRFD/NDAC are driven by the listeners: uio 0/1 with the
  peer on bench.gpio (the documented peer interface). DAV, EOI, ATN on uio 2-4
  so they read false (pulled up) from reset on, before firmware runs: uo_out
  pins may power up low (reset strap), and a DAV low at trace start would be a
  spurious byte. DIO1-8 = pins 5-12, one contiguous block across uio5-7 and
  uo_out[0..4], so one 8-bit `out` can drive them. DAV/EOI/ATN are wired-OR
  bus lines in GPIB anyway. REN, IFC, SRQ not used (no channels).
- **Options.** delim=none (no CR/LF splitting; irrelevant for "raw" but fixed),
  atn_parity=no (488.1 says DIO8 unused for interface messages; we fix it
  false), iec_periph=no.
- **Annotation "raw".** One text per byte for every byte on the bus: "/xx" with
  ATN, "xx" without. Carries commands, addresses, secondaries and data; the
  other classes carry only subsets. It does not carry EOI, so END is checked
  in limits() (see below).
- **T1 = 2 us.** The standard's base value and the default of common
  controller chips. The footnote's shorter values depend on driver type,
  which the trace cannot show; I fixed the setting at the base value and said
  so in TASK.md as a setting. A transmitter that used the footnote's 1.1 us
  would fail here; that is the one place I am deliberately on the
  conservative side of a spec option, and it is stated up front.
- **Clock.** 50 MHz; a whole test is ~0.15-0.25 M clocks.
- **Messages.** 10-14 per test: forced coverage (96-byte max-ish data with
  0x00/0xFF/LF/CR/0x7F/0x80 etc., listener address 30 + secondary 31, address
  0 + secondary 0, a single universal command, an addressed command to 2-4
  listeners + UNL/UNT, data without END followed by an ATN-less continuation
  with END, SPE/SPD with a TAG, PPC + PPE) plus 2-6 random ones. Only defined
  command codes are used: the decoder flags unknown ACG/UCG codes with a
  warning annotation, and 488.1 leaves them unassigned.
- **Payload bits.** 8 per byte (cmd and data) + 1 for the END flag.
- **MAX_CLOCKS 12 M:** worst handshake ~3100 clocks with the slowest peer,
  < ~630 bytes per test (~2 M); even 14 x 102 bytes (4.4 M) fits twice.
  **TAIL_CLOCKS 20,000:** the decoder closes a byte at DAV false; finish()
  must return after the last handshake.

## limits()
1. T1 (2.3): DIO, ATN, EOI constant for >= 100 clocks before the first DAV-low
   sample. ATN and EOI are included: ATN is part of the multiline message's
   coding and EOI (END) is sent with the byte; a controller that changed ATN
   together with DAV would give listeners no time (t2 <= 200 ns).
2. Hold (2.3 STRS): DIO, ATN, EOI constant from DAV true through the clock DAV
   goes false (inclusive; the decoder reads ATN at DAV false, and "after DAV
   false" at clock resolution means a later clock).
3. RFD (2.3): NRFD high on the clock before DAV goes low.
4. DAC (2.3): NDAC high on the clock before DAV goes high.
5. END (2.5/2.6) and IDY (2.9): EOI level per byte must match the message's
   END; EOI and ATN never true together. Not a timing limit, but a spec
   requirement the "raw" texts cannot see.
Not checked: T7 (controller ATN delay, only relevant with a talker present),
IFC/REN durations (lines not used).

## Peer
Listener model = wired-OR AH of all listeners, handshakes every byte. Delays
cycle through fixed lists (accept 20-400 clocks, ready 10-2500 clocks) so the
firmware must really follow NRFD/NDAC. synth() co-simulates it, seeing
inputs two clocks late like the chip's synchronizer. Unsure: the exact timing
of bench.gpio's step() (same clock or next); the model and the limit checks
(clock before the DAV edge, >= 5-clock reaction) work either way.

## Broken waveforms
- settle_1us: DAV 1 us after the byte (T1 violated).
- no_handshake: fixed 1 us DAV strobes ignoring NRFD/NDAC.
- positive_logic: DIO high = 1 (GPIB is low-true).
- dio_reversed: bit 7 on DIO1 (wrong bit order).
- no_eoi: END forgotten on the last byte.
