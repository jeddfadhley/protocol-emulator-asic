# Examiner notes: sdcard_sd (round 5)

Spec relied on (from memory, no network): SD Association, *SD Specifications Part 1,
Physical Layer Simplified Specification* ("PLS"), https://www.sdcard.org/downloads/pls/.
Sections (numbering as in the 2.00..9.x simplified versions; the titles are given in
case the numbering differs in another version):
4.3.13 (CMD8 / Send Interface Condition), 4.4 Clock Control, 4.5 Cyclic Redundancy Code,
4.6.1 CRC and Illegal Command, 4.7.2 Command Format, 4.7.4 Detailed Command Description,
4.9 Responses (4.9.2 R1b, 4.9.3 R2, 4.9.5 R6, 4.9.6 R7), 4.10.1 Card Status,
4.12 Timings (N_CR, N_ID, N_RC, N_CC), 5.2 CID, 5.3 CSD, 6.4.1 Power Up,
6.8 Bus Timing (Default).

## What the decoder sees, and the forced command set

The decoder follows CMD on rising CLK edges: a 48-bit command token, then (per command
index) a response of the expected type. It checks nothing (no CRC, no timing).

**Biggest constraint.** The judge rejects any annotation whose *class name* contains
"error" or "warn". On every R1 response the decoder emits the card-status classes,
several of which are named `reg_status_*_error`, whatever the bit values. So any
command whose response the decoder parses as R1 (CMD6, 13, 16, 55, every ACMD, and every
command it has no handler for) can never pass. That leaves exactly the commands whose
responses are not R1: CMD0 (none), CMD2/CMD9/CMD10 (R2), CMD3 (R6), CMD7 (spec R1b; the
decoder reads it as R6, which has the same 48-bit layout) and CMD8 (R7). Without CMD55 there
is no ACMD41, so a spec-legal state sequence is impossible; the card model is therefore
lenient about state legality (it answers CMD2 in idle state, etc.) but otherwise behaves
like a card.

## Choices

- **Role.** The chip is the host: CLK on pin 8 (uo_out[0], only the host drives it),
  CMD on pin 0 (uio[0], pulled up, shared with the card). DAT lines are not mapped
  (optional in the decoder; no data commands can be used anyway).
- **Annotation class: `field-arg`.** It carries the 32-bit argument of every command and
  of every 48-bit response ("Argument: 0x%08x"), and a fixed text for R2. The other
  candidates carry less: `field-cmd` only the 6-bit index; `cmdN` classes are one per index.
  The index is still tested indirectly: the response type (and whether there is one)
  depends on it, and the card only answers valid tokens.
- **Responses depend on the message.** R7 echoes the check pattern; R6 carries the newly
  published RCA and CURRENT_STATE; R1b carries the card status with CURRENT_STATE; a
  rejected token sets COM_CRC_ERROR / ILLEGAL_COMMAND in the next status. The card only
  answers CMD7/9/10 with its own RCA and CMD8 with VHS = 0001b.
- **Clock.** Chip clock 50 MHz (a message is at most ~256 CLK cycles). Bus clock setting:
  the identification-mode clock f_OD <= 400 kHz for the whole session. Most of the
  commands are identification-mode commands (CMD2, CMD3, CMD8), and a real host runs them
  at 400 kHz or lower; staying at f_OD after CMD3 is legal (f_PP allows 0..25 MHz). No lower
  bound is checked: PLS 4.4 allows the host to slow or stop the clock (the 100 kHz lower
  figure in 6.8 only applies "where a continuous clock is required").
- **Messages.** `{"cmd", "arg"}`, 10..16 per test, in sessions CMD0, CMD8 (1-2x), CMD2,
  CMD3, then CMD9/CMD10/further CMD3 in random order, then CMD7 (sometimes twice); the
  first session always has CMD9, CMD10, a second CMD3 and CMD7. CMD8 check patterns
  0x00/0xFF/0xAA/0x55/random, PCIe bits [13:12] 0..3 (the card answers 0 there, as a
  card without PCIe does). RCAs come from the card's fixed list (0xFFFF, 0x0001, 0xB368,
  0x8000, 0x7FFF, ...), so arguments span 0x00000000..0xFFFF0000. Stuff bits are sent as 0
  (I read the spec's "stuff bits" as 0-filled). Payload: 38 bits (6 index + 32 argument),
  9 host words per message.
- **Card model** (`Card`, used by peers() and synth()): samples CMD on rising CLK, drives
  its bits open-drain from the falling edge; N_CR cycles from a fixed list covering 2..64
  (2, 64, 17, 3, 40, ...); N_ID = 5 for CMD2. No busy on DAT0 after R1b (it is optional).
- **MAX_CLOCKS = 8,000,000.** Worst message 48 + 64 + 136 + 8 = 256 cycles; 16 messages at
  100 kHz = 2.05 M clocks + 1 ms init: ~3.5x margin (at 400 kHz ~14x).
  **TAIL_CLOCKS = 100,000** (2 ms): the decoder needs nothing after the last end bit; this
  covers the 8 trailing cycles even if finish() returns before the last response.

## Limits checked (limits())

Counted on rising CLK edges in the trace:
1. Every CLK period >= 125 clocks (2.5 us): f_OD <= 400 kHz, PLS 6.8.
2. CMD does not change in the sample where CLK rises, for the 48 edges of each command
   token: t_ISU, t_IH >= 5 ns, PLS 6.8. On a 20 ns grid, "changes in a different clock"
   is >= 20 ns; same clock is undetermined order, so it fails. Applied only to the host's
   tokens (the card's output timing is not the host's responsibility).
3. Before the first start bit: >= 74 rising edges with CMD high, and the start-bit edge
   >= 1 ms (50,000 clocks) after the trace start. PLS 6.4.1: initialization delay is "the
   maximum of 1 ms, 74 clock cycles and supply ramp-up time". I treat trace start as the
   moment the card's supply is stable (the bench has no supply model).
4. N_RC >= 8 / N_CC >= 8 (PLS 4.12): edges strictly between the previous end bit (of the
   response, or of CMD0's token) and the next start bit.
5. >= 8 rising edges after the last end bit (PLS 4.4).
Not checked: t_WL/t_WH >= 10 ns (always true on a 20 ns grid), rise/fall times.

## Broken waveforms (all must fail; selftest confirms)

- `crc_arg_only`: CRC7 over the 32 argument bits only. Card ignores it -> decoder texts differ.
- `arg_lsb_first`: argument sent LSB first (CRC over the bits as sent) -> texts differ.
- `clock_500khz`: CLK 500 kHz -> limit 1.
- `cmd_changes_on_rising_clk`: CMD updated with the rising edge -> limit 2.
- `no_power_up_delay`: first command after 20 cycles -> limit 3.
- `nrc_4_cycles`: 4 idle cycles between transactions -> limit 4.
- `no_trailing_clocks`: clock stopped at the last end bit -> limit 5.

## Unsure

- Exact section numbers vary between PLS versions (Bus Timing (Default) is 6.7 or 6.8;
  Timings 4.12). The values (400 kHz, 5 ns, 74 clocks / 1 ms, N_RC/N_CC 8, N_CR 2..64,
  N_ID 5, 8 trailing clocks) are what I recall with confidence.
- N_RC/N_CC counting: I count the cycles strictly between end bit and start bit (the
  figures in 4.12 show N_RC as the Z cycles between E and S). If the spec meant
  inclusive counting, I am at most one cycle stricter; synth() uses exactly 8.
- Whether the 1 ms applies from trace start: decided above.
- The bench's peer API was known only from the template docstring (step(wires) ->
  uio pins pulled low, every clock). The card acts only on CLK edges, so a one-clock
  delay in when its pull takes effect does not matter at <= 400 kHz.
