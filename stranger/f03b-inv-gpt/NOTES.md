# TESSERA receiver

**Claimed grade — pass.** All decoding and checks run on the chip. I tested
on the reference model, including the slow host simulation. I did not run
RTL. There is a limitation for a truncated capture on a delayed host, below.

| Engine | Program | Assembled instructions | Job |
|---|---|---:|---|
| 0 | `timing.pasm` | 60 | START, low widths, periods and GAP |
| 1 | `fields.pasm` | 64 | Channel, values, count and weighted check |
| 2 | `guard.pasm` | 50 | Reject short glitches during arithmetic |

Counts are from `len(assemble_file(...))`. Each engine uses one page and
ticks every clock. LINE is input 8. No program writes pins or directions.

## How it works

Engine 0 times synchronized edges with TIME. With F and R denoting the
fall and rise, it adds the complement of TIME at F+1 to TIME at R+1 to
get low width minus one, modulo 65536. The bounds on active waits keep
these differences unambiguous across counter wrap. The three other
unsigned tests compare START low minus 372 against 57, START high minus
88 against 25, and period minus 186 against 29. Underflow fails each test.

Setup loads a constant table in packet RAM words 0 through 169. Engine 0
bounds the index, looks up low width minus one with MAC.RD, rejects a
zero entry, and sends the digit on flags 1 and 0 with strobe 2. Engine 1
clears these flags. Flag 3 signals the end, 4 distinguishes a possible
gap timeout, 5 and 6 track work in progress, and 7 latches an error.

The tight path is a 170-clock low in a 186-clock period. The falling
edge wait starts at R+16. If still high at R+592, the wait traps.
The handler tests LINE at R+599 and can see the next START at R+600.
A low starting during the handler must either still be low at R+599 or
be a runt. Engine 2 checks the first 16 samples of every low and every
following high, so even a single-clock excursion during arithmetic is
an error. I used 600 as the receive threshold per TASK.md "Timing
tolerance", including when testing closer spacing than a sender's 800.

Engine 1 shifts in two bits per digit and adds the odd weight once per
unit of that digit. After the channel and each complete value it saves
the sum in CRC. The next two digits could be the check or the start of
another value. On GAP it requires exactly two such digits, compares them
with the saved low nibble, and requires 1 through 9 complete values.
The OSR bit count tracks field length, and its contents distinguish
two trailing digits. The other CRC half holds the complemented count.

Rising edges are at least 16 + 33 = 49 clocks apart. A strobe at R+13
can cause a PUSH at R+39 and DMA at R+40. The next MAC.RD is no earlier
than R+53. The count is pushed in the gap. This keeps RX DMA out of the
lookup slot. No host RAM traffic occurs during reception.

Engine 1's wide RX DMA stores records starting at word 256. Even 16
nine-value messages take only 176 words. The host supplies an
end-of-capture token, reads receiver status and the DMA pointer, and
collects the RAM words. Each record is channel, values in order, then
count. Walking the records backwards lets the host use the firmware's
counts directly. It reverses the message list for delivery. Receive uses
two writes and two reads plus one read per record word on valid input.

## Checks

From the repository root, run `python3 -B stranger/f03b/check.py`. This
generates run lists and JSON under this directory and invokes
`stranger/kit/run_receive.py` for each case. The separate `example.txt`
and `example.json` transcribe the worked example with one initial high
sample and 600 final high samples.

- Idle and the worked example passed. Eight 16-message runs matched
  exactly with host rules OK. They cover all channels, all lengths,
  zero and 4095, alternating patterns and seeded random values.
- I tested both endpoints of every low, START and period window,
  maximum lows with minimum periods, and repeated 600-clock gaps.
  Sender-style tests scaled edge times by 0.97, 1.03 and random factors
  between them with independent integer jitter from -2 to +2 clocks.
  One gap was 70,000 clocks.
- I repeated the 16 maximum-length tight frames and the mixed-rate
  capture with `--slow 220`. The largest run used 178 of 1216 reads and
  2 of 304 writes.
- On the normal model the receiver returned `[]` for out-of-window
  lengths just beyond each boundary, START inside a frame, periods 185
  and 215, gaps 592, 593 and 599, zero and ten values, 9 and 11 digits,
  errors in either check digit, single-clock glitches and truncated
  final low and high runs.

## Manual feedback and decisions

- ISA 2.1 and 2.2 were precise. The hard part was counting the first
  wait evaluation and the first handler tick separately. A receive
  example with a last-legal-clock edge would help. I used TIMEOUT =
  592 - 16 because a successful wait wins on the last evaluation.
- ISA 3a and 8.2–8.3 describe the shared RAM timing in different places.
  I treated an uncontended read as two busy clocks after issue, so the
  result can be taken three ticks after issue. I used the wide DMA
  helper because the short form wraps at 128.
- The "Host side" section of programming.md shows register writes.
  For the async bench and its RAM helpers I used `hostapi.py`. I took
  `info["clocks"]` to include the lead as implemented by `rxcommon.run`.
- The wire has no capture-end indication. Playback holds its last
  sample, so the host sends a constant FIFO token when playback ends.
  The R+597 test accounts for one clock of bench input staging and
  two synchronizer clocks. On the normal model a final high of 599
  failed and 600 passed. With `--slow 220` the token arrives late.
  In a separate negative test a capture cut off after 599 final high
  clocks returned the message. This affects detection of an invalid
  file ending in high. I also tested two frames with `--slow 220`.
  A falling edge after 599 high clocks caused rejection, and both
  frames passed at 600. TASK.md leaves the return value on invalid
  captures unspecified.
