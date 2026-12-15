# TALLY receiver

**Claimed grade — pass** for the judging task of receiving valid messages.
All payload lengths and all eight data symbols are supported. There is no
host decoding. See below for limitations on malformed captures.

| Engine | File | Assembled words |
| --- | --- | ---: |
| 0 | clock.pasm | 106 |
| 1 | frame.pasm | 109 |
| 2 | data.pasm | 10 |

Counts include both instructions of each `ljmp`. All engines run at one
tick per clock and use synchronized inputs. None drives pins.

## Decisions and timing

* I used the explicit receiver windows, including 600 for a boundary,
  even though nominal transmitted gaps start at 1000. After a rise R,
  engine 0 saves the complemented time at R+1. At F+3 after the fall,
  adding TIME and decrementing gives F-R. Conversely the complemented
  timestamp at F+1 plus TIME at the next R+2 gives R-F directly. Both
  work across a TIME wrap. The latest wait for a fall starts at R+39,
  and the wait for a rise starts at F+26.
* The first low wait times out on F+306. Another burst in this message
  is then impossible. The last burst must have value 8. Engine 0 sends
  an end indication and guards the rest of the boundary with another
  timed wait. It records a new complemented timestamp at F+345. A rise
  in this wait must give R-F-344 >= 256. After the second timeout the
  engine can wait indefinitely without comparing timestamps.
* Engine 0 reads DAT during the first high, by R+36, when it must still
  equal its level at R. Each subsequent pulse adds 2 to the initial DAT
  value in OSR. Flags 0 through 3 carry the value and flag 4 strobes it
  to engine 1 on the next burst or boundary. Engine 1 clears the flags
  as it consumes them. It expects 9 first and accepts 8 only at a boundary.
* Engine 1 shifts the three symbol bits MSB first into ISR. Y counts
  down from 7, so Y >= 5 and ISR = 0 at the end mean at most two extra
  bits, all zero. This also enforces the prescribed symbol count. The
  spare CRC half counts complete bytes down from zero.
* The latest byte stays in OSR. Only another complete byte makes it
  payload. With polynomial 0x0100 a one-bit OUT rotates the top CRC byte
  left and XORs in that bit. Feeding one leading zero and then eight
  payload bits MSB first implements the specified rotate and XOR. The
  intervening seven-bit OUT only aligns the byte. The final comparison
  uses the pending check byte directly.
* Engine 2 marks DAT activity in flag 6, tested on every same-burst
  rise. Engine 0's flag 5 is visible from R+4 through F+23. Testing it
  four ticks after a DAT edge detects changes during high or the first
  20 low samples. A CLK wake on a timed DAT wait checks setup through
  the 19th clock after the change.
* RX DMA on engine 1 writes one word per payload byte and 0xffff per
  validated message, at most 256 words for 16 messages. The host waits
  through playback and 700 clocks of idle to cover a final fall at the
  end of playback. It requests a final idle check via TX, reads flags
  and the DMA pointer, and splits the written records at the firmware
  tags. This takes two writes and two reads plus the record words.

## Verification

From the repository root, for example,

```sh
python3 stranger/f06a/sender.py fast 6
python3 stranger/kit/run_receive.py f06a stranger/f06a/signal.txt stranger/f06a/messages.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/f06a/check.py
```

I wrote the sender from TASK.md and checked its example against the
published symbol sequence. These reference model runs with seed 6 and
`--slow 220` returned the exact lists in order with all host rules met.

| Sender mode | Timing and payload | Result |
| --- | --- | --- |
| example | [12, 200], nominal | 1/1 |
| fast, slow, random | 0.97, 1.03 and random duration scale, independent integer jitter from -2 to +2 on each edge, varied message gaps | 16/16 each |
| min | high and short low 40, long low 160, boundary 600, setup 20 | 16/16 |
| max | high and short low 60, long low 240, boundary 627, hold 20 | 16/16 |
| full | 16 messages of 15 bytes including all zeros and all ones, nominal | 16/16 |

The five timing runs each included the example and every payload length,
taking 140 reads and two writes. The full run took 258 reads and two
writes. I also ran random seed 99 at normal host speed, 16/16. The
endpoints beyond the sender's rate range exercise the receiver windows.
I did not run RTL.

`check.py` uses the kit's playback and model directly, including idle with
an explicit two-pin mask. It checked gaps of 599, 600, 601, 626 through
629 and 65586, DAT changing every clock in a permitted interval, 19 versus
20 clocks of setup and hold, and rejection of bad widths, markers,
truncation, lengths, symbol count, padding, checksum and a nonidle final
sample. A good group followed by a bad one returned no messages.

## Error handling limits

TASK.md says to reject the capture on any error but defines only a list
of messages as the return type. I use sticky flag 7 for rejection and
return an empty list. I do not enumerate every error in a damaged capture.
The endpoint checks rely on the runner holding the first and last levels.

The timing monitors can miss glitches on malformed signals. Engine 2 can
miss additional DAT edges while rearming after a change. For example, I
verified that a one-clock glitch at R-20 returning at R-19 can go
unreported. A very short extra CLK excursion entirely during processing
of a preceding edge could also escape the level waits. Neither is needed
to represent a valid message. I do not claim exhaustive error detection.

## Manual feedback

* ISA 2.1, 2.2 and 3 (Event flags) were essential together. The hard
  part was accounting for the first stalled evaluation, trap entry and
  when another engine sees a flag. I counted the trap as the last failed
  evaluation, the handler as the following tick and a flag as visible
  on the tick after its write. The boundary tests exercise that timing.
* ISA 2.3 gives the recurrence. It took some work to see that a polynomial
  of 1 makes this a rotate and only single-bit shifts feed it. An example
  mixing one-bit and wider OUT instructions would help. I used the unused
  lower half as scratch with CRC32 off.
* Programming, Host side, gives the register-write route. I used
  sw/pemu/hostapi.py for the async equivalents, especially dma_wide and
  ram_read. The kit clarified that info["clocks"] includes the lead
  interval, so I used that duration once.
