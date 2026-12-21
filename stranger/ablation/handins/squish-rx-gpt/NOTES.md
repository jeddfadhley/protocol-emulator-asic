# SQUISH receive

**Claimed grade — pass.** Firmware recovers and checks the messages. The
host supplies the capture boundary, pops tagged bytes, groups them as
marked by firmware and reports the firmware error flag. It never sees pin
samples, timestamps or individual bits.

| Engine | Program | Assembled words | Work |
| --- | --- | ---: | --- |
| 0 | bytes.pasm | 45 | Shift in bits, count bytes, mark final bytes and detect long idle |
| 1 | symbols.pasm | 93 | Measure edges, validate timing, skip references and snaps, recover bits |
| 2 | guard.pasm | 104 | Detect short pulses during symbol processing |

Counts include both words of each far jump. All engines run at CLKDIV 0.
The programs only listen to input 8.

## Timing and checks

The symbol engine waits for either polarity. X at the wait holds the
complement of TIME two ticks after the previous flip. Adding TIME one
tick after the current flip gives d − 2 modulo 65536. For a reference or
snap, subtracting 57 must leave 0..2. For data, the ISR holds −5p − 2.
Adding it gives d − 5p − 4, which must be 0..2 for a one. Adding another
10 gives d − 5p + 6, which must be 0..2 for a zero. The unsigned tests
also reject negative results. Updating the predictor by exactly five
keeps jitter out of the next prediction. Reaching −42 or −82 requires a
snap. A boundary with a reference or snap outstanding is an error.

If neither bit fits, adding the complemented predictor and decrementing
gives d + 6. A value of at least 256 starts a new message. For gaps long
enough to wrap TIME, engine 0 sets LONG after about 1,620 polling ticks
without a bit or boundary at a byte boundary. It also bounds the wait
inside a byte, where the longest legal interruption is a snap and a bit.
OUT shifts one dummy bit per byte. The OSR empty test prevents byte 17.

The longest ordinary data path arms the next edge wait by tick 30.
The gap path can take 37 ticks and is followed by a 59..61 tick reference.
The guard tests the first 30 high or 38 low samples after a flip, then
waits for the opposite level. Even a falling edge at tick 31..37 missed
during gap processing would have to stay low for at least 39 ticks to
escape the guard, putting the next edge beyond the reference window.

One completed byte stays in the ISR until another bit or a boundary.
The low two FIFO bits are 1 for continuation, 2 for final. An empty read
is distinguishable from every payload including zero. The last message
closes via a TX word that wakes the symbol engine after the capture.
Firmware checks the last spacing, sends END and raises the same boundary
flag it uses between messages. The task gives no error return format.
I chose sticky flag 7 and a host ValueError for invalid captures. The kit
treats any exception as a failed receive, so the negative tests check for
that specific report.

## Disabled features and limits

I would have used a WAIT timeout to detect silence and DMA into packet
RAM to hold the capture until the host was ready. Instead engine 0 times
inactivity, engine 1 uses TIME and a TX wake, and the host services the
four-word FIFO during playback. The predictor uses the symbol engine's
ISR in place of a spare CRC register. There is no checksum. Neither line
decoding nor half-clock output is needed.

After a nonempty pop the host immediately reads again. After an empty
pop the usual interval between read starts is 1,100 clocks, allowing
four FIFO slots for incoming bytes. Even 32 minimum-size data symbols
take at least 1,328 clocks since adjacent data symbols cannot both be
length 8. Gaps and snaps add time. The host reserves one read per byte,
a final empty read and a flag read. For k messages it initially budgets
19k + 62 empty polls and earns three more per byte beyond the first in
each message. This stays within 4W + 64. There are two receive writes.

There is no maximum idle in TASK.md. If the remaining capture is too long
for that poll budget the host spreads the polls out. I cannot guarantee a
burst at an arbitrary point in arbitrarily long silence. A burst that
fills the FIFO before the next service can stall the assembler and lose
bits. The read budget is finite and the bench has no blocking host wait
for FIFO data without polling. I tested gaps through 131,132 samples.

## Manual and decisions

* ISA §3, “WAIT sources”, was important. An any-edge wait takes its
  baseline on the first evaluation, so a flip already present then can
  be missed. That motivated the separate guard. The lack of alignment
  directives in Programming, “Syntax”, made fitting the high guard and
  its final wait into one page the hardest part.
* ISA §4, “Host interface”, specifies the empty-read snapshot and commit
  behavior needed for direct pops. Programming, “Test bench”, describes
  drain but its repeated status polls would consume the read budget.
* Programming, “Test bench”, gives whole-call durations. I could not
  find the exact write commit tick inside an RTL call. I treated the
  kit's info clocks as including the lead, as in rxcommon.run. A playback
  change drives the input on the next clock in ModelBench, then ISA §1
  adds two clocks. The end marker carries its delivery offset from this
  hypothetical next flip, using the measured write duration on the
  model. With equal-duration SPI reads and writes I use a conservative
  23 bit intervals at 8 clocks each before write commit. This avoids
  rejecting a valid minimum tail if the write lands before return.
  Rejection of a slightly truncated tail on actual SPI is uncertain.
  I tested the model and slow model only.

## Reproduction

Run from the repository root, for example,

```sh
d=stranger/squish-rx
python3 "$d/signals.py" "$d/test" random 44
python3 stranger/kit/ablation_check.py stranger/kit/run_receive.py squish-rx "$d/test.txt" "$d/test.json" --slow 220
python3 "$d/check_errors.py"
python3 "$d/check_errors.py" --slow 220
```

I ran example, fast, slow, alternate, random, dense, short, still, all
and long with seed 11 at normal speed and seed 44 with --slow 220. All
20 returned the exact list, with both rule checks OK. These include the
two task examples, both idle levels, all 256 byte values, lengths 1..16,
repeated wall hits, snaps on the last bit, and dense 16-byte messages.
The timing cases include all nine nominal lengths, −1 throughout, +1
throughout, alternating and independent errors, 250-sample gaps and
tails, and gaps across counter wrap. The all-values runs used 381 and
330 reads respectively out of 1,344. I also ran the saved wrap.txt and
wrap.json at both speeds with a 131,132-sample gap and 35,000-sample
tail. Both returned 8/8 under the limits.

At each speed all 43 negative tests raised the intended error with the
ablation check OK. They include ±2 samples on each example spacing,
glitches, gaps of 82, 120 and 249, bad transitions, missing or bad snaps,
partial and overlong messages, a wrapped interval and a 249-sample tail.
The 249 gap case caught an arithmetic error in my first gap comparison.
I fixed it and reran the valid and invalid suites.
