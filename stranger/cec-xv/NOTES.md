# Chronium CEC monitor

**Claimed grade — pass.** `cec.pasm` assembles to **12 instructions** on
engine 0. It only reads the bus. Both IN_BASE and JMP_PIN select pin 8,
the input side of which is ui_in[0] (ISA §1). No side-set or output writes.

## Wire to message

Setup lets the first falling-edge wait see idle high. On the first fall
after idle, the program checks that start is still low 60 ticks later.
It then waits for each data falling edge separately. X starts at 8 so
`jmp x--` gives nine samples, MSB first. PUSH sends the assembled byte
in bits 8 through 1 and EOM in bit 0. X keeps a copy across PUSH. The
engine consumes the ACK falling edge and uses the saved EOM to choose
between another block and a new start. Either ACK width works.

I assumed complete frames beginning on an idle bus, as specified. The
start check is for this position in the frame. It does not try to acquire
a frame halfway through traffic or recover from malformed pulses.

RX DMA starts at address 0 and has room for five frames of 16 blocks
each, inside the short DMA window of 128 words. No other RAM client
runs during collection. DMA can take the word one clock after PUSH and
the next PUSH is over a million clocks away. The host waits for playback,
reads the DMA end address and collects exactly that many words. It groups
the bytes by the firmware's end marker, splits the header nibbles and
places the remaining bytes into opcode and operands. An empty data
section gives a null opcode.

For B blocks, receive uses B + 1 reads and one RAM address write. The
specified five frames have at most 26 blocks, so even 28 accesses at
about 220 clocks each take only about 6,200 clocks after playback.

## Timing bounds

At 50 MHz, CLKDIV 1749 gives a 35 µs tick. Both WAIT and IN see the
same two-clock input delay. Relative to the synchronized fall, the
edge wait completes within one tick. Its [29] delay puts IN exactly
30 ticks after completion. Thus the effective sample lies from 1.050
to under 1.085 ms after each fall, between the latest one rise (0.800 ms)
and the earliest zero rise (1.300 ms). There is no accumulated drift.

- The start check is at 2.100 to under 2.135 ms, inside even a 3.5 ms
  start low. The next wait begins two ticks after the check. Even a
  3.9 ms low followed by a fall at 4.3 ms leaves 400 µs high to arm it.
- After a data fall the next edge wait begins at tick 32 after detection,
  or tick 34 for EOM to ACK. Even with divider phase this is under
  1.225 ms. After ACK the next wait begins within four ticks of detection.
  A wait entered while low arms on the subsequent high. The shortest
  high is 2.05 − 1.70 = 0.35 ms, ten ticks. Both allowed frame gaps give
  much more time.
- The last PUSH is at tick 33 after EOM detection, before even the start
  of the last ACK. Collection needs no trailing edge or extra idle time.

## Manual feedback and decisions

The tricky part was rearming while the previous low might still be in
progress. ISA §3, “WAIT sources”, says the opposite level must be seen
during the same wait. I used that property to skip the ACK without
timing its rise. ISA §§2.1 and 2.5 together imply that cancelling the
jump at WRAP_TOP still wraps. That interaction would make a useful
example. I checked it on final blocks, including polls.

The “Host side” section in programming.md shows register writes but
doesn't describe the async bench helpers. I used sw/pemu/hostapi.py
to check the argument order and the (address, remaining count) result
of dma_state. TASK.md describes info["clocks"] as signal length while
the kit includes the lead time. I wait the supplied count once.
Even with the lead excluded, the last word is already in RAM by then.

## Checks

Run from the repository root. The sender writes SIGNAL.txt and MSGS.json
beside itself. Each invocation replaces those two generated inputs.

```sh
python3 -B stranger/cec/sender.py fast --poll
python3 -B stranger/kit/run_receive.py cec stranger/cec/SIGNAL.txt stranger/cec/MSGS.json
python3 -B stranger/cec/sender.py mixed
python3 -B stranger/kit/run_receive.py cec stranger/cec/SIGNAL.txt stranger/cec/MSGS.json --slow 220
PYTHONPATH=sw python3 -B stranger/cec/check_ticks.py
```

- The cycle-by-cycle runner returned the answered poll exactly at minimum
  timings, with two reads, one write and all rules OK.
- The mixed signal (seed 42) has an allocation poll, direct and broadcast
  frames, both initiator gap rules, and a 16-block frame. Low times and
  periods are drawn separately from their endpoints and interior. The
  cycle-by-cycle runner with `--slow 220` returned all five messages
  exactly in order over 33,691,586 signal clocks. All rules passed with
  26 of 244 allowed reads and 1 of 61 allowed writes.
- The supplemental check passed 218 five-frame replays. It uses the
  assembled engine's execute method on synchronized input levels and
  checks every pushed word, absence of pin writes and readiness for
  the next start. For all-minimum, all-maximum and nominal timings it
  covers every distinct divider phase pattern by testing the phase
  boundaries where an edge changes tick. It also tests 32 seeded sets
  of variable messages with mixed extremes and uniform clock-level
  jitter. This check omits DMA and host traffic. Only the kit runs above
  exercise the complete path. I did not run RTL.
