# Seven-segment receiver

**Claimed grade — pass.** The assembler reports 11 instructions for
`display.pasm`, running on engine 0. Each pushed word is the complete
zero-extended message. The host waits for playback, reads the DMA end
address and returns the words from packet RAM in order.

## Decisions and timing

I took the simultaneous changes in TASK.md literally. One `mov osr, pins`
captures all eight lines together, so a direct switch cannot mix two
patterns. With IN_BASE 8 the low bits in order are a–d, three SPI inputs,
then e, f, g, dp. Rightward OUT saves a–d in X, discards the SPI inputs
and loads the high nibble into ISR. Leftward IN appends a–d. This ignores
every unused pin. No instruction writes pins or directions, and PIN_OE
stays at its reset value of zero.

Y starts at zero and tracks the last byte, including blank. A change
updates Y and only a nonzero change pushes a word. Thus blank rearms
the receiver even for a repeat, and a long hold produces just one word.
There is no character table, debounce interval or timeout.

At CLKDIV 0 the intervals between snapshots are 8 clocks for no change,
9 on entering blank and 10 on entering a new nonzero pattern. The two
synchronizer clocks shift all edges equally. Every 50-clock blank and
every hold of at least 25,000 clocks is therefore sampled. A new pattern
sampled at the pads at clock k is visible at k+2, captured by k+11,
pushed by k+20 and stored by k+21. RX DMA has the RAM port to itself
during playback and drains each push the following clock, so PUSH cannot
stall. This also leaves ample time before reading the last word.

I chose a 32-word DMA transfer starting at zero. With at most 16 messages
the short-form address never wraps and equals the actual number received.
Reading that many words avoids unwritten RAM and makes any extra or
missing words visible. Receive uses one DMA read, one RAM address write
and one read per message. SPI speed does not affect sampling.

## Checks

To reproduce the runner tests from the repository root, use each case
name in place of `direct` below.

```sh
d=stranger/seven_segment
python3 -B "$d/generate.py" direct
python3 -B stranger/kit/run_receive.py seven_segment "$d/SIGNAL.txt" "$d/MSGS.json"
python3 -B stranger/kit/run_receive.py seven_segment "$d/SIGNAL.txt" "$d/MSGS.json" --slow 220
```

All durations below are clocks. All cases end with 50 clocks of blank.

| Case | Messages | Initial idle | Holds | Between messages |
| --- | --- | --- | --- | --- |
| direct | 12, including each bit alone, 0xCF and 0x06 | 1,000 | 25,000 | direct switches only |
| repeat | 16 copies of 0xFF | 1,000 | 25,000–25,015 | 50 |
| mixed | 15, seeded random with a forced repeat | random | random within range | direct and random blanks |
| long | 16, including repeats | 5,000 | 100,000 | 2,500 |

All four cases returned exact lists with rules OK on both the normal
model and `--slow 220`. The largest receive used 17 reads and 1 write.
The slow option simulates host latency. I did not run RTL. Each runner
case lights every line at least once because the CLI infers its driven
pin mask from bits that go high. An omitted uio line would float high
on the model bench.

I also ran 136 short model trials using the kit's `rxcommon.run` with
the full signal mask 0x8F0007. I grouped values 1–255 into 17 groups of
15 and repeated the seventh value in each. For each group I added 0–7
clocks to a 1,000-clock idle and set the three ignored SPI inputs to
that same number. Holds were shortened to 50 clocks for this extra
packing and sampling-phase check, with 50-clock blanks before messages
4, 8 and 13 and direct switches elsewhere. All lists matched.

## Manual feedback

The hardest part was confirming the bit order across pin 15 to pin 0.
I combined ISA §1 (pin indices), §3 (PINS rotation for MOV) and §2.4
(narrow OUT zero-extension and IN bit order). A worked example in
“FIFOs and shift registers” using both directions on one snapshot would
have helped. I verified the interpretation with the single-bit cases.

“Host side” in programming.md shows register writes but doesn't describe
the async bench calls. I checked `sw/pemu/hostapi.py` for the engine index
in `setup` versus the enable mask in `start`, and for the DMA and RAM
helpers. ISA §3a explains why the DMA address gives the word count here.
No protocol assumptions beyond the specified clean static drive were needed.
