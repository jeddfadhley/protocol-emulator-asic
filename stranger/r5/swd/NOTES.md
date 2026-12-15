# NOTES: swd examiner (Round 5)

## Spec relied on
ARM Debug Interface Architecture Specification ADIv5.0-ADIv5.2, ARM IHI 0031C
(https://developer.arm.com/documentation/ihi0031/c/), from memory (no network):
- B4.2 (SWD protocol / transfers): request header (Start, APnDP, RnW, A[2:3], even
  Parity, Stop 0, Park 1), one-cycle turnaround, 3-bit ACK (OK = 0b001, ACK[0] first),
  32-bit data LSB first + even parity, write-data turnaround, idle cycles (SWDIO low),
  protocol errors (no reply to a bad header), WDATAERR on a bad write parity.
- B4.3 (physical / clocking, "Connection and line reset sequence"): host writes SWDIO on
  the falling SWCLK edge, both sample on the rising edge, the target writes on the rising
  edge; line reset = >= 50 cycles SWDIO high + >= 2 idle cycles; after a line reset the
  first transfer must be a DPIDR read.
- B2 (DP registers): DPIDR, ABORT, CTRL/STAT (power-up request/ack bits, sticky flags),
  SELECT (APSEL, APBANKSEL, CTRLSEL), RESEND, RDBUFF; posted AP reads.
I am sure of the facts, less sure of the exact section numbers inside chapter B4 (ADIv5.0
numbered them 5.x); TASK.md names the chapter and topics as well as the numbers.

## Choices
- **Role.** The chip is the SWD host (debugger). SWCLK only the host drives: pin 8 =
  uo_out[0]. SWDIO is shared: uio pin 0 (pulled up by the bench).
- **Clock.** 50 MHz. The longest message is ~60 SWCLK cycles = ~3000 clocks; far under the
  40 M rule.
- **SWCLK rate: at most 1 MHz, each phase >= 500 ns (25 clocks).** ADIv5 gives no bit rate
  (SWD is synchronous and static); 1 MHz is the CMSIS-DAP default SWCLK and a rate every
  target supports. I fixed the duty limit as "each phase >= half a 1 MHz period" because ADIv5
  has no ns figures; a 2-tick firmware loop at 25 + 25 clocks meets it. No lower bound (the
  interface is static), apart from MAX_CLOCKS.
- **Decoder option** strict_start = "no". "yes" would be natural (every trace starts with a
  line reset), but at the pinned commit the decoder's reset_state() calls put_python_data()
  when its state is not 'REQ', and in the start state 'UNKNOWN' that reads self.apdp, which
  does not exist yet: AttributeError on the first line reset. With "no" nothing is lost.
- **Annotation class: "data".** It carries the 32-bit word of every completed transfer: the
  host's write data and the target's read data. The request fields (APnDP, RnW, A[3:2]) and
  the line resets are not in that class, so they are checked through the target model: a
  wrong header or parity gets no reply, a write to the wrong register changes what later reads
  return (posted AP reads, RDBUFF, RESEND, CTRL/STAT read-back), a missing line reset or DPIDR
  read silences the target. "read"/"write" carry only the 4 request bits.
- **The other side (peers).** An SW-DP model (class Target over class DP) attached with
  bench.gpio. It drives SWDIO push-pull ((low, high) masks; if the bench ignores "high", the
  pull-up gives the same level) one clock after the rising edge it sees. DPIDR 0x2BA01477
  (the Cortex-M3/M4 SW-DP). AP = plain register file keyed by (APSEL, APBANKSEL, A[3:2]) with
  distinct reset values; first posted AP read returns 0. CTRL/STAT reads mirror the power-up
  requests into the ACK bits and show sticky flags; READOK is not modelled. Sticky errors make
  everything but DPIDR/CTRL-STAT reads and ABORT writes FAULT. The same state machine runs in
  synth() and, passively, in limits() to know which rising edges are host bits.
- **Messages (17).** reset, DPIDR, CTRL/STAT write (power-up requests + random writable
  bits), SELECT (APSEL 0x00, 0xFF or random; random bank), 4 AP writes to all four A[3:2]
  with data 0x00000000, 0xFFFFFFFF, an odd-parity and an even-parity random word, 3 posted
  AP reads, RDBUFF, ABORT (random 0..31), a second line reset + DPIDR, RESEND, and a final
  CTRL/STAT read, which shows WDATAERR if any write had a bad parity (a bad parity on a final
  write would otherwise go unseen). Lengths vary (36-bit writes, 4-bit reads, resets).
  Not used: DP write to 0xC (reserved in DPv1), CTRLSEL = 1 (DLCR) and ORUNDETECT = 1
  (they change the decoder's and the target's ACK handling; never needed for OK transfers).
- **Payload bits.** read 4 (APnDP, RnW, A[3:2]); write 36 (+32 data); reset 1 (only which
  operation). Budgets: 5, 9, 5 host words.
- **MAX_CLOCKS 4,000,000.** The synth trace is ~47,000 clocks; a slow host loading firmware
  over SPI on the RTL could add a few 100k; 4 M is a > 2x margin with any of that.
  **TAIL_CLOCKS 20,000** (= 200 SWCLK cycles) holds trailing idle cycles a hand-in clocks
  out after finish(); the decoder needs no idle to close a transfer.

## Limits (limits())
1. SWCLK high and low phases >= 25 clocks (B4.3 clocking + the 1 MHz setting).
2. Host-driven bits steady from one clock before each rising edge to the next falling edge
   (B4.3: host writes on the falling edge, target samples on the rising edge).
3. Turnaround: SWDIO not low from the park edge to the first ACK edge, and from 2 clocks after
   the target's release (edge 12 write, 45 read) to the falling edge after the turnaround
   cycle (edge 13 / 46) (B4.2: nobody drives in a turnaround; the pull-up holds it high).
4. Line reset followed by >= 2 idle cycles (B4.3). (>= 50 high cycles is enforced by the
   target: with fewer it never leaves its locked state, so nothing is decoded.)
5. **>= 8 idle cycles after every transfer, the last included: a test setting**, stated in
   TASK.md. Why: (a) the decoder re-aligns after a read only by pattern search over the bits it
   collects, and it collects the turnaround cycle's pulled-up 1; with 1-6 idle cycles before
   the next request, "1, idle zeros, first request bits" can look like a request header
   (e.g. 2 idle cycles before a RESEND read did, in my first synth), so a spec-correct host
   could be misread. With >= 8 idle cycles that cannot happen. (b) Hosts commonly clock idle
   cycles after transfers (CMSIS-DAP has a setting for it) and ADIv5 asks for idle clocks
   after the last transfer so it completes (I recall 8; unsure of the exact wording). Unsure
   whether this is "tighter than the spec": the spec allows 0 idle cycles between transfers,
   so I made it an explicit setting rather than a spec limit.
Not checked: host driving SWDIO during ACK/read data (contention): the bench's contention
semantics are unknown to me; a host that does it corrupts the target's bits, which the
decoder then shows wrongly.

## Broken waveforms (all FAIL in selftest)
- data_msb_first: write data MSB first (texts differ).
- write_without_turnaround: no turnaround between write ACK and data (texts differ).
- request_parity_wrong: inverted request parity: target never replies (texts differ).
- line_reset_too_short: 40 high cycles: target stays locked (texts differ).
- swclk_2mhz: SWCLK 12/13-clock phases (decodes fine; limit 1).
- swdio_changes_on_rising_edge: host changes SWDIO on the rising edge (decodes fine; limit 2).
- no_idle_cycles: no idle cycles after transfers (decodes fine; limit 5).
I also checked (scratch script, deleted) that a different correct host passes: 40/27-clock
uneven phases, SWDIO changed mid low phase, SWCLK stopped high for 3000 clocks between
messages, a line reset of exactly 50 cycles; 49 cycles fails.
