# Microwire receiver

Claimed grade **pass**. `microwire.pasm` is 17 instructions on engine 0
(assembled length, wrap 1 through 12). No other engines are used.

## Receiver

The chip listens on absolute inputs 8 (CS), 9 (SK) and 10 (DI). No pin
writes, direction changes, side-set or loopback. DO is irrelevant to DI,
including during reads and status polls.

I took the first SK rise under CS as the guaranteed start bit. There is no
search for a later 1 or validation of malformed frames. If CS falls before
that rise, the engine returns to idle without a push. For each subsequent
rise it shifts DI into the ISR, MSB first. CS falling ends the frame.
The message definition makes all post-start bits significant, including
don't-care address bits and READ zeros. I didn't try to infer the device
size, split the address from the data, or interpret the opcode.

The firmware starts each chunk with a 1 in an otherwise clear ISR. After
15 data bits it pushes a full word and starts a fresh chunk. On deselect it
pushes the last 0 to 14 bits with their prefix. Thus bit 15 means more to
come. Even zero data bits in the last chunk have an unambiguous terminator
(word 1). The host removes the first digit of each word's binary
representation and concatenates until bit 15 is clear. This preserves
leading zeros with no separate length word. The host handles no samples,
edge timing or protocol decoding.

## Timing and buffering

- At CLKDIV 0 the synchronizers delay SK, CS and DI equally by two clocks
  (ISA §1). All times below refer to the synchronized signals.
- The first SK wait is armed two clocks after CS rises, within the minimum
  five. After each SK fall the engine waits for SK high or CS low two
  clocks later. Even if CS fell just one clock after SK, the level is
  still low. A payload rise completes the wait, then `jmp pin` checks CS,
  then `in pins, 1` samples DI two clocks after the rise. DI is held for
  at least 13 clocks. On the longest path, including a full-word push,
  the engine reaches the low wait eight clocks after that rise.
- For an ordinary end, even the one-clock hold case gets to the final
  push within three clocks of CS falling. The next CS wait starts one
  clock later. I rounded 250 ns up to 13 clocks in the tests. Even a
  12-clock gap leaves room. No timeouts are needed for long polls.
- Wide RX DMA drains the four-word FIFO into a 1,024-word ring. Engine 0
  is the only RAM user besides host reads. A pre-read can delay DMA by a
  clock but the FIFO easily holds both a full word and an immediate
  terminator. I allow 16 extra clocks after playback for input latency,
  the last push and DMA.
- At the specified minimum times an n-bit payload takes at least
  26n + 32 clocks including the start and interframe gap (13 clocks CS
  low). An 8-bit control takes 240 clocks for one RAM word. A 17-bit x8
  READ takes 474 for two. Longer READs need at most three words. The host
  sleeps up to 100,000 clocks after small batches (under 64 words), about
  422 words at the fastest sustained rate. It drains successive large
  batches without sleeping. Even with 223 clocks per read and 221 per
  write, a 64-word batch costs under 230 clocks per word including the
  DMA pointer read and RAM address write. The ring gives room for the
  backlog while draining. As with any ring, this assumes the host keeps
  servicing it before a full lap.
- Each word costs one data read and at most one address write. Each
  batch of 64 or more pays for one additional pointer read on the next
  iteration. Other pointer reads are spaced by 100,000 idle clocks apart
  from the final check. Even a 15 ms busy cycle adds only about eight
  polls. There are at most three data words per message and the minimum
  host allowance per message is 20 reads and five writes, plus the fixed
  allowances.

## Manual feedback

- ISA §2.5 and §3 (WAIT sources) were important together. An edge wait
  has to see both levels during that instruction, and its relative index
  only spans 0 through 7. SK is one pin *below* DI, my IN_BASE. Alternating
  absolute GPIO level waits avoids both issues. I used `wake !pin` and
  rechecked CS because WAKE doesn't record which event won.
- The hardest part was choosing a buffer and polling interval for both
  host speeds. Programming, “Tips” under continuous capture, says to follow
  ADDR. A worked reader showing how to handle a wrap and budget the time
  between reads would help. ISA §3a distinguishes the short 128-word
  window from the wide ring. I used the wide register directly for the
  producer position because the bench's `dma_state` uses the short form.
- Programming, “Host side”, shows register writes but doesn't document
  the asynchronous bench methods. I checked `sw/pemu/hostapi.py` for
  `setup`, `start`, `dma_wide` and `ram_read`. I took the runner's
  `info["clocks"]` to include the 2,000-clock lead as in
  `stranger/kit/rxcommon.py`.

## Checks

I ran each generated signal through the supplied reference-model runner
with normal host access and again with `--slow 220`. All 12 runs returned
the exact lists and reported `rules: OK`. Counts below are per run.
I did not run RTL or the hidden test.

| Generator mode | Messages | Normal reads / writes | Slow reads / writes |
| --- | ---: | ---: | ---: |
| fast | 40 | 66 / 1 | 66 / 1 |
| slow | 40 | 67 / 2 | 67 / 2 |
| mixed | 42 | 72 / 2 | 72 / 2 |
| poll | 5 | 21 / 4 | 21 / 4 |
| stream | 1,150 | 1,155 / 5 | 1,154 / 4 |
| wrap | 551 | 1,106 / 5 | 1,104 / 3 |

Fast and slow exercised SK half-periods of 13 and 100 clocks, tCSS of
5 and 205, tCSH of 1 and 100, tCSL of 13 and 500, and idle of 20 and
40 microseconds. DI changed at SK fall in fast and five clocks before
SK rise in slow. Mixed randomized the settings and individual halves
within ±10% clipped to 13–100. These runs covered 6–11 address bits,
x8 and x16, EWDS, EWEN, one- and two-word READs with changing DO, and
payload lengths from 8 to 44. Mixed added x8 WRITE and x16 WRAL.

Poll included the task's WRITE example, ERASE, ERAL and WRAL, each
followed by a clockless status poll (busy times 1, 6, 1 and 15 ms),
then a READ. Stream used minimum gaps and 8-bit messages. Wrap used one
short command followed by 550 minimum-timing x8 READs so that a single
message crossed RAM addresses 1023 and 0.

To repeat from the repository root, substitute any mode in the first line.

```sh
python3 stranger/microwire/make_signal.py fast
d=stranger/microwire
python3 stranger/kit/run_receive.py microwire "$d/signal.txt" "$d/messages.json"
python3 stranger/kit/run_receive.py microwire "$d/signal.txt" "$d/messages.json" --slow 220
```
