# HEXPAIR receiver

**Claimed grade — pass.** Firmware delivers one word per payload symbol and
a 0xffff delimiter for each verified message. The host waits for playback
and the last timeout, reads the firmware error flag and DMA pointer, and
groups words into lists. All timing, decoding, framing and CRC work runs
on the chip.

| Engine | Program | Assembled words | Job |
| --- | --- | ---: | --- |
| 0 | `slots.pasm` | 61 | Measure intervals, check windows and positions, enforce maximum width and gap |
| 1 | `pairs.pasm` | 81 | Form symbols, check length and CRC, recognize END, push results |
| 2 | `minimum.pasm` | 6 | Reject initial high and short pulses |

Counts are `len(assemble_file(path))`, including both words of each `ljmp`.
All engines run at CLKDIV 0. The only pin sampled is input 8. No pins are driven.

## Timing and framing

- Offsets are relative to a rise as seen through the input synchronizer.
  Its fixed two clocks cancel in differences. Engine 2 waits for a fall
  on every tick +1 through +32. A timeout on +32 goes to a normal fall
  wait at +33. Wrap immediately watches for the next rise. Engine 0
  requires low at +47. A second rise before or on +47 would either be
  caught by that test or include a pulse too short for engine 2.
- Engine 0 arms its next high wait at +49. A rise at +48 still high at
  +49 gives an invalid short interval. The earliest legal next rise is
  +90. Adding TIME at +1 to the saved complement of TIME at the previous
  rise +2 gives m−2 modulo 65536. Adding the constant 52 in CRC gives
  z = m+50. Only in-frame differences need to fit in TIME.
- The MAC computes q = (10486 × z) >> 20. This equals floor(z/100).
  For z ≤ 3046 the upward error before flooring is under 0.001, and the
  closest non-integer hundredth below an integer is 0.01 away. RAM at q
  and 1023−q holds biased inclusive lower and exclusive upper limits.
  The comparisons enforce 96k−6 ≤ m ≤ 104k+6. Bins 1..11 use k=q.
  Bin 12 uses k=11 so it admits exactly m=1150. All other reachable
  bins reject. Adding k to the saved position minus six gives the new
  position, checked unsigned against six. LEAD starts at position 0.
- Flags 0..2 carry this position, flag 3 signals ready at +45. Engine 1
  consumes it at +46 and clears the data flags. It computes 6a+b by
  doubling and adding, rejects 32..34, and sets flag 4 on END. Flag 5
  indicates an open frame. Flag 6 marks a pending symbol in CRC_X. Each
  new ordinary symbol releases the previous one to RX DMA. Thus the last
  pending symbol at END is CHECK and never reaches the host.
- Five MSB-first one-bit OUTs per symbol, CHECK included, drive CRC-5.
  Feeding the register's own five bits shifts in zeros with no feedback.
  Only the correct CHECK gives zero residue because the polynomial has
  a nonzero constant term. The remaining pair budget must be 0..24 at
  END, starting from 26.
- After END the same rise wait guards the gap. A rise before the END flag
  is visible at +68 already fails the minimum interval. TIMEOUT 2947
  starting at +49 traps at +2996 if no rise occurs. Missing END then sets
  the error flag. With END, the handler checks low at +2999 and wraps to
  an unlimited LEAD wait at +3000. A rise during the handler must still
  be high at +2999 or fail engine 2. There is no maximum gap or initial idle.
- MAC RAM reads finish by +20. Engine 1 only pushes after the second
  position arrives at +46 and finishes before +90. DMA therefore cannot
  delay those reads. The host leaves RAM alone throughout capture.
  DMA writes words 32..447 at most, enough for 16 × (25 symbols + delimiter).
  Receive uses two register reads plus one RAM read per symbol and delimiter,
  and one RAM address write. Even at 220 extra clocks per access the largest
  test needed under 100,000 extra clocks after playback.

## Checks

I wrote `sender.py` from TASK.md, including the bitwise CRC and the two
worked CRC values. These batches all returned the exact list in order with
`rules: OK` on the reference model. Together they exercised all payload
lengths 1..25, all 32 values and all 11 interval classes.

| Mode | Seed | Messages | Extra clocks per access | Coverage |
| --- | ---: | ---: | ---: | --- |
| nominal | 1 | 2 | 0 and 220 | [7,20] and [7] |
| lower | 1 | 8 | 0 | All lower interval limits, width 33, gap 3000 |
| upper | 1 | 8 | 220 | All upper limits including 1150, width 47, gap 3000 |
| fast | 116 | 12 | 220 | Rate factor 0.97, independent ±2 clock edge jitter |
| slow | 217 | 12 | 220 | Rate factor 1.03, same jitter range |
| random | 853 | 12 | 0 | Random factors 0.97..1.03, jitter and gaps |
| mixed | 702 | 8 | 220 | Independently chosen in-window intervals, every width 33..47 |
| max | 483 | 16 | 220 | 400 payload symbols, 418/1344 reads, 1/336 writes |

Reproduce from the repository root, changing the mode, seed and slow option
to match the table.

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 stranger/f02a/sender.py upper --seed 1
python3 stranger/kit/run_receive.py f02a stranger/f02a/SIGNAL.txt stranger/f02a/MSGS.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/f02a/check_cases.py
```

The last command passed 70 separate captures through the kit's
`rxcommon.run`. They include each window endpoint and one clock outside
on both sides, illegal positions, all reserved codes, length and CRC
errors, short and long pulses, high endpoints, truncation, gaps 2996..3000
and 65537, and all idle. I used the kit directly because the command-line
runner rejects an all-zero signal and expects valid messages. I also
checked the quotient and window arithmetic against the spec for every
integer m from 49 through 2996 in Python. I did not run RTL or the hidden test.

## Manual feedback and decisions

- The hardest point was combining ISA §2.2 **Wait timeouts** with §2.1
  **Next PC** and §3 **WAIT sources**. A diagram showing the first
  evaluation, trap tick, handler and wrap would help. I counted the first
  stalled evaluation as zero and the handler's first instruction as the
  tick after the trap. I used level waits since an edge wait needs an
  earlier opposite sample during that same instruction.
- ISA §2.3 **CRC unit** specifies single-bit feeds. The **Appendix** in
  programming.md says IN/OUT feed the CRC bit by bit, which left me unsure
  whether a wider OUT would work. I used five explicit one-bit OUTs and
  used the otherwise idle low CRC half as storage via swap.
- The programming guide's **Host side** section illustrates register
  writes. A matching async example for wide RX DMA and reading just the
  written words would help. I used ISA §3a and `sw/pemu/hostapi.py` for
  that, and the kit's `info["clocks"]` which already includes the idle lead.
- I took the explicit receiver windows as decisive even at limits beyond
  ordinary rate and jitter variation. TASK.md gives no JSON error format.
  Any fault latches flag 7 and the host returns
  `[{"error": "invalid HEXPAIR capture"}]` to distinguish it from valid
  all-idle `[]`. The kit holds the first and last levels outside playback,
  so an initial high is visible at startup and a cut-off high fails the
  maximum-width test. The 3100 extra clocks also let an open frame time out.
