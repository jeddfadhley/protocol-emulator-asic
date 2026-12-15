# TWO-OF-FOUR receiver

I claim **pass** for the specified receive test. Each program fits one
page at origin 0. Counts are 16-bit words from `len(assemble_file(...))`.

| Engine | Program | Instructions | Job |
|---|---|---:|---|
| 0 | `runs.pasm` | 31 | Measure and classify runs, enforce gaps |
| 1 | `frame.pasm` | 64 | Check groups, assemble words, check length and CRC, push results |
| 2 | `guard.pasm` | 12 | Catch short glitches while engine 0 computes |

All run at CLKDIV 0. Only pin 8 is observed, with no pin writes.

## Timing and decoding

Engine 0 timestamps edges relative to the first falling edge after idle.
At edge +2 it saves complemented TIME. At the next edge +1, adding TIME
gives n-2, even across 16-bit wrap. It tests unsigned n-33 < 15 and,
failing that, n-53 < 15. This implements exactly 33..47 and 53..67.
It sets READY at +13 and arms the next any-edge wait at +15. Engine 1
sees READY the next tick and consumes LONG well before it can change.

Engine 2 waits for each alternating level. Immediately after seeing it,
it waits for the opposite level with TIMEOUT 19. Success means a run of
1..20 samples and sets a sticky error. Otherwise it traps and rearms by
+23. This covers the initial blind interval of engine 0, including a
glitch that has already ended when its any-edge wait begins.

Engine 0 waits from +15 through +154, so TIMEOUT is 139. Only an SSL
prefix recognized by engine 1 permits that timeout. LINE must still be
high at +159, and +160 can begin another START. Any excursion that
begins after +154 and ends before +159 trips the guard. No timer runs
out on an arbitrarily long idle.

Engine 1 requires LLSS, then decodes the first two runs LS/SL as 0/1
and the next two SL/LS as 0/1. SS in the first pair selects the END
path. Every bit enters the ISR and CRC together, MSB first. Feeding the
transmitted CRC after the payload gives zero residue exactly when it
matches, since each incoming CRC bit cancels the feedback bit.
The counters require 2..9 complete words including CRC. A full ISR is
pushed only once another symbol starts. At END the held CRC is replaced
with the payload count.

RX DMA 1 stores each payload followed by its count. The host reads
firmware status, the DMA cursor and the stored words, then splits the
buffer backwards at those counts and restores message order. For P
payload words in k messages, at most P+k+4 reads and one write are used.
The largest judged capture needs only 144 RAM words.

## Checks

I generated signals in `sender.py` using the six specified patterns and
Python's `binascii.crc_hqx` over big-endian bytes with initial 0xffff.
The example decoded as [[4660]]. I used the kit runner with and without
`--slow 220` and seed 401. Reproduce from the repository root with

```sh
python3 -B stranger/f01b/sender.py sweep
python3 -B stranger/kit/run_receive.py f01b stranger/f01b/signal.txt stranger/f01b/msgs.json --slow 220
PYTHONPATH=sw:stranger/kit python3 -B stranger/f01b/check_errors.py
```

| Sender case | Coverage |
|---|---|
| example | Nominal 40/60, gap 200 |
| fast, slow | Duration scales 0.97 and 1.03 with alternating blocks of ±2 clocks of edge jitter |
| random | 15 messages, random rate per frame, jitter per edge, variable gaps |
| min, max | 33/53 and 47/67 with gaps of 160 |
| sweep | All 15 widths of each class with gaps of 160 |
| maximum | 16 messages of 8 words, independently drawn legal widths and gaps of 160 |

All 16 runs returned the exact message lists and reported rules OK.
The maximum case used 148 reads of 1344 allowed and one write of 336
allowed. The eight-message cases span payload lengths 1..8. The longest
capture crosses TIME wrap several times. The error checks use the same kit
playback and host guard. They include initial and final low, idle,
glitches, forbidden widths, 159 versus 160, a gap over 65536 clocks,
incomplete frames, wrong patterns, wrong CRC and invalid lengths. They
also check that errors reject earlier good frames in the same capture.

## Manual feedback and decisions

- The tricky timing was in ISA 2.2 (Wait timeouts) and 3 (WAIT sources).
  The first any-edge evaluation arms the wait and also counts as a
  stalled evaluation. I used the inclusive TIMEOUT+1 rule and checked
  the boundary widths in the model. The guard makes the arming delay safe.
- ISA 2.4 and 3 (PUSH / PULL) describe different parts of conditional
  push. I took “does nothing” to preserve both the partial ISR and its
  count. The multi-symbol tests rely on this.
- Programming, Host side, shows register sequences. I used
  `sw/pemu/hostapi.py` for the async equivalents, especially `dma_wide`.
  ISA 3a's short DMA would wrap at 128. I chose wide DMA because a
  maximum capture exceeds that.
- TASK, Host, describes only a list of messages, while Errors asks for
  a problem string. I return a one-element list containing a diagnostic
  on rejection. The kit includes the 2,000 lead clocks in info["clocks"]
  and holds the last sample indefinitely. I used that length directly.
  The kit cannot play zero samples. An idle-only input returns [].
- There is no on-wire indication that a recording stopped. To distinguish
  a cut-off final high from later idle, engine 0 supplies ACTIVE until
  gap offset +158 and checks the last required high at +159 separately.
  With the playback step and two input flops, a status read starting one
  clock after playback sees ACTIVE through exactly the required boundary
  on ModelBench. I measure the model port's leading idle cost with one
  flags read during the lead and start collection that much earlier.
  The firmware and interpretation of status are identical on both ports.
  I checked final and internal gaps of 1, 159 and 160 on the padded model.
  ISA 4 places a real SPI snapshot after the command byte, so the full
  transaction cost cannot be subtracted as leading idle. On SPI a recording
  artificially cut short during its final high could be accepted if the
  line stays high through the snapshot. A real falling edge before 160 is
  rejected in firmware regardless of host speed. I did not run RTL.
