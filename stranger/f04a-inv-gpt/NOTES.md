# QUARUN receive hand-in

I claim **pass**. Firmware finds edges, classifies runs, resolves stuffing
and flags, assembles bytes and checks the frame. The host waits for capture
and timeout handling, reads status and the DMA position, and groups payload
words using the end markers in packet RAM.

| Engine | Program | Assembled words | Job |
| --- | --- | ---: | --- |
| 0 | `runs.pasm` | 52 | Edge timing, class windows and idle |
| 1 | `frame.pasm` | 82 | Framing, byte assembly, length, CRC and tail |
| 2 | `guard.pasm` | 91 | Catch even one-sample glitches during edge processing |

Counts are from `len(assemble_file(path))`, including both words of each
`ljmp`. All engines run at CLKDIV 0 and only listen. DATA is input 8.

## Timing and data flow

* For an edge seen at tick E, engine 0 saves the complement of TIME at
  E+2. Adding TIME at the next edge plus one gives n-2 modulo 65536.
  ISR holds -41 and the unused CRC register holds -48. The unsigned
  comparisons are n-43 < 15, n-91 < 19, n-139 < 23 and n-187 < 27.
  Underflow fails each comparison. Long runs time out before they can
  alias short runs, including across a TIME wrap.
* Flags 0..3 carry a one-hot class. Engine 0 sets flag 4 at E+19,
  engine 1 consumes it at E+20 and tests the last possible class bit by
  E+29. Clearing starts at E+31. Even the byte completion path returns
  to waiting before the next possible strobe, at least 43 clocks later.
* The next any-edge wait arms at E+40. Engine 2 checks samples 2..43
  of each run with zero-timeout level waits. It sets flags 6 and 7 on
  a glitch. Flag 6 requests resynchronization, flag 7 stays set.
* A wait starting at E+40 with TIMEOUT 553 traps at E+593 if still
  waiting. The handler checks for high at E+594, distinguishes a fall
  on that tick, then provisionally reports idle with flags 5 and 4.
  It checks through E+599 and can take the next rise at E+600. An
  early rise cancels idle before the frame is committed. Engine 1 waits
  indefinitely outside frames and uses TIMEOUT 590 during reception.
  The largest normal interval between strobes is 579 clocks from the
  last run report to idle.
* Engine 1 resolves 4U by looking at the following class. It samples
  the new level after the closing pair to decide if a tail is due.
  Y counts down by two from 7, so its low bit supplies a one for
  every symbol. Each single-bit IN feeds the MSB-first CRC unit with
  polynomial 0x2F00. Feeding the received check byte must reduce the
  CRC to zero. Keeping two bytes in ISR lets the engine release the
  previous byte only when the next one is complete. The check byte
  stays behind. A checked frame ends with a 0xFFFF word.
* Wide RX DMA on engine 1 starts at word 0. At most 16 × 17 = 272
  words are needed for the stated test. For B payload bytes and K
  frames, a valid capture takes B + K + 2 reads and one write in
  receive. The extra 650 clocks allow for synchronization, final idle
  or watchdog and DMA. Playback holds the final level, so one final
  low sample suffices.

## Checks performed

I built `sender.py` from TASK.md using its bytewise CRC algorithm. I
checked both published CRCs and the complete [242] run sequence. To
reproduce from the repository root, select a mode and run the kit.

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 stranger/f04a/sender.py mixed
python3 stranger/kit/run_receive.py f04a stranger/f04a/signal.txt stranger/f04a/msgs.json --slow 220
PYTHONPATH=sw:stranger/kit python3 stranger/f04a/checks.py
```

* The runner returned both examples exactly in `nominal` mode with
  normal accesses and with `--slow 220`. Each of `min`, `max`, `fast`,
  `slow` and `mixed` returned all 16 messages exactly with slow accesses
  and passed the host rules (151 reads, 1 write). I used seed 404.
  Min and max use every class endpoint on the corresponding side and
  gaps of 600. Fast and slow scale the nominal times by 0.97 and 1.03,
  rounding edge times and adding independent integer jitter from -2
  through +2 samples. Mixed draws independently across each full window.
* `checks.py` uses the kit's `rxcommon.run` on the model. It passed a
  16-frame slow-host capture containing all 256 byte values and every
  integer width in all four windows (274 reads, 1 write). It also passed
  lengths 1..16 with a 66136-sample gap, one-sample initial and final
  lows, and all idle. The CLI cannot infer a wire from all zeros, so
  the test supplies the DATA mask directly.
* All 29 malformed cases set flag 7 and returned an empty list. They
  included both adjacent out-of-window widths for each class, short
  gaps through 599, bad opening, stuff, tail, CRC, length, incomplete
  bodies, glitches, very long high and high capture boundaries.
  For 14 more cases I inspected RAM after the guarded run and found
  the next valid frame after 600 low samples following an invalid
  high run. The capture remained invalid. I did not run RTL.

## Decisions and manual feedback

* TASK.md specifies no JSON error object. I use sticky flag 7 as the
  error report and return no messages from an invalid capture. A valid
  all-idle capture also returns an empty list with flag 7 clear. Bytes
  can reach RAM speculatively, so the host checks the flag first.
* I used the normative receiver windows and 600-sample interframe
  threshold even where they exceed sender tolerances. Initial low may
  be arbitrarily short. The runner holds the first level through setup,
  so the firmware can also flag an initially high capture.
* The hardest part was combining ISA 2.2 (Wait timeouts), section 3
  (WAIT sources) and section 3 (Event flags). The first any-edge
  evaluation only arms, the timeout counts that evaluation, and another
  engine sees a flag one clock later. A timing diagram combining these
  rules would help. I tested gaps around the cutoff and recovery after
  high runs ending around the trap clock.
* The programming guide's Tips cover continuous DMA and the short
  form. For a finite capture beyond 128 words I needed ISA 3a and
  `sw/pemu/hostapi.py` to find `dma_wide` and the full address readback.
  A finite RX example showing that distinction would be useful.
* ISA 2.3 only feeds CRC on single-bit transfers. I used two INs for
  each pair and kept the check byte in the same bit stream to avoid
  a separate comparison with a left-justified CRC. The worked CRCs
  and the corrupted-check test agreed with this interpretation.
