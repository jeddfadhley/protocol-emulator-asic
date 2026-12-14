# Wiegand receiver

**Claimed grade — pass.** Engine 0 runs `receiver.pasm`, 17 instructions
as counted by `len(assemble_file(...))`. The other engines are unused.

## Reception and host work

The first wait has no timeout. `wake !pin` watches DATA1 (absolute pin 9)
while `wait 0 pin 0` watches DATA0 (IN_BASE 8). Either low starts a bit.
Exactly one line goes low, so sampling DATA0 directly gives 0 for a DATA0
pulse and 1 for a DATA1 pulse. The firmware waits for both lines to return
high before arming the next low wait. It never writes pins or directions.

X counts bits. The ISR shifts left and pushes every 16 bits. After the
idle timeout, the firmware sets Y to 40 and shifts in a zero for each
decrement down to X. It appends X in eight bits, completing exactly three
words even for a four-bit key of zero. The last autopush clears the ISR.
The next frame starts with the untimed wait again.

RX DMA stores the words at RAM address 0 and up. Ten frames use 30 of
128 words, so the DMA address cannot wrap. The host waits for playback,
reads that address as the word count and fetches the records. It joins
each record's 40 data bits and uses the low byte as the string length.
There is no host timing measurement, parity check or format lookup.

## Timing margin at 5 MHz

- With CLKDIV 9 a tick is 10 clocks (2 us). Allow two clocks for input
  synchronization and up to nine more for tick alignment. The first bit
  is sampled one tick after detection and subsequent bits two ticks
  after detection. Even 31 clocks is inside the shortest 100-clock pulse.
- The release waits start while the pulse is still low. After release,
  allow 11 clocks for observation, one more tick to check the other line,
  then two ticks for WAKE and WAIT. That is at most 41 clocks out of at
  least 500 high clocks before the next pulse.
- TIMEOUT 14999 traps on the 15000th failed evaluation, about 30 ms
  after release. I chose this inside the unused interval between 20 ms
  and 40 ms because a legal 20 ms spacing must still be received.
  The timeout starts after release, so include up to 500 clocks of low
  time. Padding takes at most 36 iterations of three ticks each.
  Including trap entry, the final push, DMA and rearming, the receiver is
  ready within 152000 clocks (30.4 ms) of the last fall. Even the shortest
  trailing gap is 200000 clocks.

## Checks

All four runs with `stranger/kit/run_receive.py` returned the exact list
of 10 messages in order. Each reported rules OK, 31 reads (limit 376)
and 1 write (limit 94). These are reference model results. The slow
option adds 220 clocks per host access. I did not run RTL.

`make_signal.py` generates the ten frames and the expected strings. They
include the task example, zero and all-ones fields, long runs on either
line, alternating bits and both keypad lengths. The generator uses even
and odd parity on the two halves, sharing the middle data bit for 37 bits.
This choice only supplies test bits. The receiver keeps all bits as sent.

Run from the repository root with `d=stranger/wiegand`. For each case
in the table, set `case` to that name and run

```sh
python3 "$d/make_signal.py" "$case"
python3 stranger/kit/run_receive.py wiegand "$d/$case.txt" "$d/$case.json" --slow 220
```

Omit `--slow 220` for the normal model host.

| Case | Initial idle | Pulse width | Fall spacing | Interframe and final gap | Host |
| --- | ---: | ---: | ---: | ---: | --- |
| fast | 1 ms | 20 and 100 us | 200 us | 40 ms | slow 220 |
| phase | 1.0002 ms | 20 us | 200.2 us | 40.0002 ms | slow 220 |
| mixed | 3.7526 ms | 29.2–96.6 us | 200.2–19977.4 us | 40.0872–59.2068 ms | normal |
| slow | 5 ms | 20 and 100 us | 20 ms | 60 ms | slow 220 |

Mixed uses a fixed seed and up to 5% independent variation per pulse
around each frame's nominal width and interval. Phase uses a second set
of messages, starting and ending with keypad bursts. It moves each fall
one clock later within the tick while keeping pulses at minimum width.
In both tests I checked that each line saw falls at all ten tick phases.

## Manual feedback and decisions

- The difficult part was waiting for either falling edge without losing
  the identity of the line. In ISA sections 2.5 and 3 (WAIT sources),
  `pin` in a WAKE condition is absolute JMP_PIN, while `pin 0` in WAIT
  is relative to IN_BASE. The distinction is documented, but a two-input
  active-low example in Programming, Tips would make it easier to spot.
  Level waits work here because the initial state and the state after
  each release are both known to be high.
- ISA section 2.2 gives the exact timeout count. I used the trap as a
  normal frame delimiter and left the sticky TIMED_OUT status set.
  The wait counter resets on a trap independently of that status.
- Programming, Host side shows register writes but does not describe
  the async bench methods. I used `sw/pemu/hostapi.py` for the setup,
  DMA and RAM calls and ISA section 3a for address wrap and transfer timing.
- I measured frame gaps from falling edge to falling edge as specified
  in TASK.md, including the last pulse in the gap. The margin also covers
  a gap measured from release. Only the specified valid pulses and frame
  lengths are in scope.
