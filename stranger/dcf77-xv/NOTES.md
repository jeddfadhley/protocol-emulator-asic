# DCF77 receiver

**Claimed grade — pass.** Engine 0 runs `dcf77.pasm`, **64 instructions**
as counted by `len(assemble_file(...))`. No other engine runs. The host
waits for playback, reads eight 16-bit words per minute from RAM and names
the fields. Only the five single-bit flags share a word. The host separates
them with shifts and masks. The firmware converts every BCD field to an
ordinary integer.

## How it receives

- Logical pin 8 is the input from `ui_in[0]` (ISA §1). There are no output
  or direction instructions and no side-set.
- At 50 kHz, CLKDIV 249 gives a 5 ms tick. After seeing low, the engine
  waits for high with TIMEOUT 239. On the 240th unsuccessful evaluation
  it traps to `start`. This recognizes about 1.2 s of low. An ordinary low
  lasts at most 1.020 − 0.080 = 0.940 s. The initial low lasts at least
  1.70 s and the low after s58 at least 1.980 − 0.220 = 1.760 s. The
  intentional timeout sets TIMED_OUT, which does not prevent later traps.
- All 59 rises have their own edge wait. For each payload bit,
  `wait 1 edge 0 [29]` puts `in pins, 1` exactly 30 ticks after detection.
  Relative to the synchronized input the sample falls 150 to under 155 ms
  after the rise. The two-clock input latency applies to both observations.
  Every zero has ended by 120 ms and every one lasts at least 180 ms.
  Even the longest field processing path (after weekday, with 13 padding
  bits) reaches the next edge wait within 80 ticks of detection, well
  before the next possible rise at 980 ms. The wait can arm during the low
  even if it starts while the previous pulse is still high.
- Shifting right and padding with zeros to 16 bits places the first bit
  at bit 0. For the six time and date fields the engine extracts two
  nibbles and adds the units to twice and eight times the tens. Weekday
  has zero tens. With automatic CRC updates disabled, the CRC register
  holds the field index for the jump table at words 0 through 6.
- I assumed the valid frames specified by TASK.md. The firmware consumes
  the fixed marks and parity marks without validating them. It waits for
  the long low again after s58. There is no correction for extra or
  missing pulses or support for an inserted leap second.

## Buffer and host limits

RX DMA 0 drains the FIFO to packet RAM starting at word 0. The final word
is pushed just after decoding s57, well before playback ends. I chose to
buffer the entire run because 40 million clocks allow at most 13 complete
minutes at 3 million clocks each. Those use at most 104 of 1,024 words.
The DMA channel can wrap after 128 minutes if used beyond the task.
During receive there are 8 reads per message and one RAM address write
in total. At 220 clocks per access even 105 accesses take only about
23,100 clocks of the 2,000,000-clock allowance.

## Manual feedback and choices

- The **Host side** section in `docs/programming.md` shows register writes
  and synchronous Core calls. I had to read `sw/pemu/hostapi.py` for the
  async bench equivalents, particularly the difference between `dma`
  (128-word window) and `dma_wide` (full RAM) and how `ram_read` streams
  the result. An RX example using these calls would help.
- I checked **Ticks and timing**, **Wait timeouts** and **WAIT sources**
  (ISA §§2.1, 2.2, 3) together. The important distinction was that the
  bracket delay starts on successful completion, while a timeout takes
  the trap with no delay. I chose edge waits for successive marks because
  a high level can persist past the sample.
- **Assembler** in `docs/programming.md` describes constants and labels
  but doesn't specify where a label can stand for a number. In
  `sw/pemu/asm.py` I found that SET immediates cannot use labels. I put
  the jump table first so its indices are consecutive and the entries
  themselves can use symbolic JMP targets.

## Checks

I generated the pulse trains in `sender.py` from TASK.md, including the
three even parity bits and a silent second 59. I checked the generated
widths and inter-rise intervals in clocks, the parity sums, and the BCD
values against bit weights 1, 2, 4, 8, 10, 20, 40, 80. The following runs
used `stranger/kit/run_receive.py` on the reference model at 50 kHz.

| Case | Timing | Host | Exact messages | Reads / writes |
| --- | --- | --- | --- | --- |
| early | First rise 1.70 s, −10 ms offsets, 80/180 ms highs | default | 1/1 | 8 / 1 |
| late | First rise 1.75 s, +10 ms offsets, 120/220 ms highs | slow 220, random SRAM seed 77 | 1/1 | 8 / 1 |
| close | 120/180 ms highs, alternating 980/1020 ms intervals, 1980 and 2020 ms across minute marks | slow 220 | 3/3 | 24 / 1 |
| random | Independent offsets drawn from ±10 ms and widths drawn from 80–120 or 180–220 ms, seed 77 | slow 220 | 2/2 | 16 / 1 |

All four lists matched exactly and the runner reported `rules: OK` in
each case. I left the random case in SIGNAL.txt and MSGS.json. I did
not run RTL.

I also ran `sweep.py` on the reference model's engine alone, driving its
synchronized input and inspecting PUSH effects directly. All 250 possible
tick phases passed at the closest pulse widths. Across the 250 frames I
covered every value of each individual time and date field, all valid
flag combinations and each of the 14 special bits in isolation. This test
omits the host, DMA and input synchronizer, which the full runner exercises.

To reproduce from the repository root, select a case from the table.
Omit `--slow 220` for early and set `PEMU_MEMINIT=random:77` for late.

```sh
d=stranger/dcf77
python3 "$d/sender.py" close
python3 stranger/kit/run_receive.py dcf77 "$d/SIGNAL.txt" "$d/MSGS.json" --slow 220
PYTHONPATH=sw python3 "$d/sweep.py"
```
