# SAE J1850 VPW receiver

**Claimed grade is pass.** Engine 0 runs `vpw.pasm`, 12 assembled
instructions in one page. Engines 1 and 2 are unused. Engine pin 8 reads
`ui_in[0]`. No instruction writes pins or directions and there is no side-set.

## Wire to FIFO

I assumed valid frames as specified in TASK.md. The first high after idle
is SOF. The firmware waits for its falling edge to start the first passive
bit. It does not validate SOF duration, header flags or CRC, or try to
recover from noise. The host may drop check fields, so the firmware
receives the CRC as an ordinary byte.

The firmware times each symbol separately. At its **ending** edge, the
new level is 1 for a passive symbol and 0 for an active symbol. That
level is already the decoded bit for a long symbol. For a short one the
program inverts it. Both pin reads happen within four ticks of the edge,
well before the next transition. Left shifts with autopush at eight bits
produce one zero-extended byte per FIFO word in wire order.

At 50 MHz, CLKDIV 49 gives a 1 us tick. Take tick 0 to be the tick that
sees a symbol start, and D the tick that sees it end.

- The delay on the SOF wait and the six instructions after each data edge
  put `mov x, ~time` at tick 7 in both cases. A skipped MOV costs a tick too.
- `wait any edge` arms at tick 8. The add reads TIME at D + 1, so
  X = (D + 1) - 7 - 1 = D - 7 modulo 65536, even across TIME wrap.
  Comparing X with 89 selects long for D >= 96.
- The two synchronizer clocks are common to both edges. Tick rounding
  changes the measured interval by less than 1 us. The allowed 49–79
  and 112–145 us windows remain well separated at every phase.
- With TIMEOUT 232 the first failed evaluation is at tick 8 and the
  233rd traps at tick 240. Only the passive gap after CRC can last this
  long. The trap pushes 0xffff at tick 242 and the engine waits for SOF
  again at tick 243, before the earliest next rise at 300 us. The sticky
  timeout bit needs no clearing because each trap resets the wait counter.

## Host and bounds

The host drains complete FIFO words. On the delimiter it takes the first
three bytes as header, the remaining bytes except the CRC as data, and
starts a fresh list. It stops after the requested number of delimiters.

Consecutive bytes are at least 8 × 49 us apart. The closest pushes are
CRC at tick 5 after the last edge and the delimiter at tick 242, a gap
of 11,850 clocks. With 30,000 idle clocks per poll and even 250 clocks
per access, the time from one status snapshot through the end of the
next drain is at most 30,000 + 10 × 250 clocks. At most three words
can arrive in that interval. Words present at the first snapshot are
all drained in that pass, so the four-word FIFO has room throughout.
The last delimiter needs at most one more polling interval to be read.

For n wire bytes including CRC, each frame contributes n + 3 to W and
n + 1 FIFO reads. Initial idle or preceding gap, SOF and all symbols
take at most 30,000 + 10,900 + 58,000 n clocks. Dividing by 30,000
bounds the polling cost, plus two polls overall for lead time, EOF and
rounding. Together these are below 4 W + 64. Receive writes nothing.

## Manual feedback and decisions

- The pulse timing recipe in programming.md, “Tips”, gives elapsed ticks
  minus one. The tricky part was accounting for *where* each timestamp
  sits relative to the pin wait. ISA sections 2.1, 2.2, 2.5 and 3 (“WAIT
  sources”) together gave enough detail to align the first and later
  symbols and place the timeout relative to the edge. A short example
  showing the first wait evaluation and the trap tick would help.
- The “Host side” section of programming.md uses synchronous Core calls.
  I used `sw/pemu/hostapi.py` for the async bench methods and engine mask,
  and the ISA register map for the RX level. In particular, engine 0 uses
  index 0 for setup and mask 1 for start.

## Checks

I used `make_signal.py` to generate pin changes and expected messages from
TASK.md. Its CRC-8 calculation matches the example (0x17). The example
alone passed with 220 clocks of extra host latency, 16 reads and no writes.

The 14-frame matrix covered the nominal example, all-minimum and
all-maximum widths, opposite extremes by polarity in both directions,
79 us shorts mixed with 112 us longs, and eight frames with independent
random widths at 20 ns resolution. The initial idle was 400 us and gaps
included 300 and 600 us. SOF included both 182 and 218 us. Data lengths
covered 1 through 8. Runs of 0x55 and 0xaa exercised consecutive short and
long symbols. The stream lasted 5,103,708 clocks and crossed TIME wrap
during a symbol.

| Reference model | Exact messages in order | Reads / limit | Writes / limit | Rules |
|---|---|---|---|---|
| Normal | 14/14 | 303/704 | 0/176 | OK |
| `--slow 220` | 14/14 | 300/704 | 0/176 | OK |

I also checked the arithmetic separately in Python over all integer clock
widths 2450–3950 and 5600–7250 and all 50 tick phases. With each edge
rounded up to the next tick or kept on an exact tick, and the timer
positioned to wrap during the pulse, all 157,600 combinations armed in
time, ended before timeout and classified correctly. Only the table above
and the example used the cycle model. I did not run RTL.

To regenerate the matrix and run both checks from the repository root
(use `example` in place of `matrix` for the single frame), run

```sh
export PYTHONDONTWRITEBYTECODE=1
d=stranger/sae_j1850_vpw
python3 "$d/make_signal.py" matrix
python3 stranger/kit/run_receive.py sae_j1850_vpw "$d/matrix.txt" "$d/matrix.json"
python3 stranger/kit/run_receive.py sae_j1850_vpw "$d/matrix.txt" "$d/matrix.json" --slow 220
```
