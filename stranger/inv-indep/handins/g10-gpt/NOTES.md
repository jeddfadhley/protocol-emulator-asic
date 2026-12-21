# Patch Panel receiver

Claimed grade **pass** for the specified 8–16 messages. The receiver
buffers one capture, then decodes it on the chip. It can also receive
shorter captures. The host never sees the edge timestamps.

| Engine | Program | Assembled 16-bit words, including both words of each ljmp |
| --- | --- | ---: |
| 0 | capture.pasm | 9 |
| 1 | decode.pasm | 305 |
| 2 | guard.pasm | 8 |

## How it works

All engines tick every clock. Engine 0 waits for alternating levels on
pin 8. It pushes TIME on the next tick and RX DMA stores the stamps at
RAM address 256 and up. A frame has at most 40 transitions including
its first fall, so 16 frames need at most 640 of the 704 reserved words.
Engine 2 tests the pin on the ticks engine 0 spends pushing. A one-clock
run therefore causes an error even if engine 0 misses the return edge.
There is no pin output or attempt to reacquire a damaged stream.

The guard times out on a long low. After the first fall, a high that
times out on engine 0 can only be trailing idle. Any subsequent fall
causes an error. Both timeouts are above the maximum valid nonfinal
width and well below 65536, so adjacent stamp differences can use
16-bit arithmetic even across counter wrap. A timeout on the final
high is latched when decoding begins, before a short high could time
out just from the host access delay.

Engine 1 uses the MAC's RAM port. For each nonfinal width d it subtracts
204 repeatedly from d-5 until negative. That gives the first k with
d <= 204k+4. It requires k <= 19 and compares d+4 against 196k using the
multiplier. It replaces timestamps with counts in place. For the final
high, subtracting 50 repeatedly from the sum of earlier counts until
negative gives minus the number of ones required. The firmware checks
that count, the available samples and the 16-frame limit.

The low bit of a run's RAM address gives its level. The OSR count
groups expanded bits in tens. Four groups are checked as 8N1, then the
fifth must be all ones. Firmware extracts socket nibbles and clears a
four-entry RAM table and next-label counter for each frame. A first end
stores a marker bit, a and the high setting bits. A second appends the
low setting bits and b. The marker position distinguishes a closed
record and prevents a third end. Eight sockets with at most two uses of
each of four labels force exactly two of each. Engine 1 pushes records
in label order to DMA1 at RAM address 128.

The host supplies two words of capture metadata to engine 1, the low
word of the runner's clock count and the unchanged DMA0_ADDR snapshot.
It polls flags and reads the result buffer only on success. Each word
already contains a in bits 9..7, s in 6..3 and b in 2..0. The host
extracts those fields and groups four records per message. It does no
protocol decoding and does not use the expected message count.

## Checks

I wrote the sender in check.py from TASK.md and checked its nominal edge
list against the worked example. I used the reference model, including
the kit's playback and host guard. I did not have the RTL runner.

- Seven 16-message captures covered all 105 pairings, random and repeated
  settings, the example, nominal timing, scales 0.98 and 1.02 with
  alternating two-clock jitter, random rate and jitter, both extremes
  of the independent windows and random widths within those windows.
  These also passed with randomized initial SRAM contents.
- Two more captures exercised every possible nonfinal run size at both
  exact limits, 1..9 and 11..19. A character run is at most nine bits
  and the gap always joins the stop bit, so ten cannot occur. I also
  tried 65536 clocks of leading and trailing high.
- The example's 2348-sample final high passed, and 2347 failed. With
  slow accesses the 19-bit final high passed at 3720 and failed at 3719.
  A nonfinal 19-bit high failed at 3719 and 3881. I checked all-high,
  missing initial high, one-clock pulses, overly long and short runs,
  counter wrap, ending low, partial frames, bad starts/stops/gaps,
  label order, third occurrences and discarding a good prefix on error.
- run_receive.py returned 16/16 in order with rules OK for a jittered
  capture with --slow 220 and for minimum widths at normal host speed.
  Both used 75 of 512 reads and 3 of 128 writes.
- I also simulated 204-clock host calls with writes landing 0, 10 and
  20 clocks before return. All three received eight frames at the
  lower timing limits. This tests the timing assumption below on the model.

To reproduce the main checks from the repository root, run

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=sw:stranger/kit
python3 stranger/g10/check.py
python3 stranger/g10/check.py --files
python3 stranger/kit/run_receive.py g10 stranger/g10/signal.txt stranger/g10/msgs.json --slow 220
python3 stranger/g10/check.py --files --low
python3 stranger/kit/run_receive.py g10 stranger/g10/signal.txt stranger/g10/msgs.json
```

## Manual feedback and decisions

- **Programming, Test bench, Time** and **ISA §§1, 2.1 and 4**. The
  tricky part was locating the capture end precisely because playback
  holds the last sample forever. I used the kit's clock count including
  its 2000-clock lead. On the model a write lands on the last call
  clock w, even with --slow. TIME starts at w+2. Playback selects sample
  t at w+1+t, the bench presents it on the next clock, the synchronizer
  adds two clocks and IN follows WAIT by one. Thus stamp t+3 corresponds
  to sample t. The host initializes Y with this time origin.
- The manual gives the RTL SPI call duration but I couldn't find the
  exact number of clocks from the write taking effect to the call
  returning. I used the documented equal read and write call lengths
  to identify framed accesses in setup. For those, I add the largest
  possible remaining time after 23 SCK periods at eight clocks each
  (20 clocks for a 204-clock call). This avoids rejecting a valid
  minimum final high. On SPI a malformed final high short by up to
  that margin could be accepted. Only the final endpoint has this
  uncertainty. The direct and padded model buses have exact endpoints.
- **ISA §3, WAIT sources**. An edge WAIT first has to see the other
  level. I used level waits with alternating polarity instead, plus the
  guard so a timestamp instruction cannot hide a single-sample pulse.
  **Programming, Assembler** and **ISA §3, Program memory and pages**.
  Keeping conditional jumps in page as code moved was fiddly, especially
  because SKIP cancels just the first word of LJMP. I used short jumps
  to local error exits and checked page boundaries with the assembler.
- **TASK.md, Errors and Host**. There is no error object in the return
  format. I report failure with sticky flag 0 and return an empty list,
  including when a later frame invalidates an earlier one. An idle-only
  capture returns an empty list with flag 0 clear. The kit cannot play
  an empty sample array, and a hardware input bit is inherently binary.
