# f07b SEESAW receiver: notes

**Claimed grade: pass.** The firmware does the edges, bursts, digits, silence,
end bursts, length check and CRC. The host pops words from one FIFO and puts
their hex digits into `tag` and `data`.

## Programs

| File | Engine | Words | Job |
|---|---|---|---|
| edges.pasm | 2 | 280 (66 are `nop` page padding) | polls both wires every 13 clocks, counts the running burst, reports each finished burst and the silence after a frame |
| crc.pasm | 1 | 37 | runs the check over the digits and sets flag 3 if C is right |
| frame.pasm | 0 | 60 | checks end bursts, levels, length and flag 3; packs and pushes words |

377 words in total. `edges.pasm` is written by `gen_edges.py` (a development
tool; the hand-in does not run it). `gen_signal.py` and `check.py` are the tests.

**Bus between the engines.** uio pins 0-6 are outputs that the other two
engines read back; flags 1 and 2 are the strobes. Pins 0-4 = burst count-1,
pin 5 = silence, pin 6 = a wire was not at 0. The signal pins are never driven.

**Words to the host.** They are never 0, so a pop that returns 0 means "empty"
and no STATUS polls are needed. The host makes no writes.

- `0x1ddd`: three hex digits of the frame
- `0x0001`, `0x001d`, `0x01dd`: the remaining digits after a leading 1
- `0x800n`: good frame with n data bytes
- `0xC000`: bad frame, drop its words

Data reaches the host before the CRC is known, because the chip has nowhere to
hold a whole frame in this run. The firmware's verdict word decides whether the
host keeps it.

**Silence.** 16 polls of 13 clocks = 208 clocks without an edge. The spec needs
more than 150 and less than 500.

**CRC without the CRC unit or an XOR.** The message with C is divisible by the
polynomial exactly when the last 8 bits of its quotient are 0. A quotient bit
is the XOR of the input bit and quotient bits 4, 5, 6 and 8 back. The low bit of
a sum is the XOR of the low bits, so `mov x, x + osr` does it. The starting
history 0xBF was found by trying all 256 values against the spec's CRC on 300
random messages; it is the only one that fits.

## Unavailable features I would have used

| Feature | For | Instead |
|---|---|---|
| CRC unit | C (poly 0x1D00, init 0xFF00) | the sum-parity division above, on its own engine |
| Wait timeout + trap | the silence after a frame | a polling loop counted by the OSR count |
| Packet RAM + DMA | holding a frame until C is checked, and relaxed host timing | words streamed through the 4-word FIFO, then a verdict word |

The line decoder and late pin writes would not have helped.

## How it was checked

All on the reference model, with `ablation_check.py` around `run_receive.py`.
`gen_signal.py` builds signals from TASK.md and has its own decoder that follows
the "Receiver procedure"; it confirms what each signal carries. Each signal ran
with host accesses slowed by 0, 204 and 220 clocks.

- `rand`: 8-16 messages, 0-14 data bytes, rate 0.97-1.03, jitter to +-2
  samples, gaps 1000-2500
- `fast`, `slow`: the rate held at 0.97 or 1.03
- `short`, `zeros`, `ff`: all messages empty; all 14 bytes 0x00 at the fast
  rate (the most words per second); all 14 bytes 0xFF at the slow rate
- `limit30`, `limit150`: every edge interval at the receiver's limit of 30 or
  150 samples, some gaps of 520
- `err`: damaged frames (wrong C, cut off, wrong counts, first burst on B, extra
  or missing bursts) between good ones, some gaps of about 520
- the worked example, typed in from its printed edge times, ending at the last edge

Result: 65 signals x 3 host speeds = 195 runs, all exact, host rule OK and
ablation rule OK in every run, plus the worked example at 220. To repeat, from
the top folder: `python3 stranger/f07b/check.py 1-3` (it writes to `.tmp/`).
Reads peaked at 69 % of the limit in the valid signals, in `limit150` (409 of
592), which is slower than a real sender may be.

**Not checked:** the RTL. It is not available here; `--slow` stands in for it.

**Not reported by the firmware:** a too-short gap (error 3: 151-499 samples) and
edges closer than 30 samples (error 2) are not flagged. Frames around a gap
of 151 to about 220 samples may be merged and rejected. Counts of 33 or more in
one burst wrap. None of this occurs in a valid capture.

**Host timing.** After an empty pop the host waits 500 clocks. In the fastest
case a full word comes every 291 clocks and a slow pop takes about 220, so the
4-word FIFO does not fill. A host that stopped for more than about 1,000 clocks
inside a frame could lose data; the length check in `handin.py` would then drop
the message.

## The manual: hard, missing or unclear

- **isa.md 2.5, `wake`.** A wait can watch two conditions. This protocol needs
  three (either wire, or silence), so without timeouts I had to poll.
- **isa.md, instruction set.** There is no XOR or AND, and the manual does not
  say so or suggest the sum-parity trick.
- **isa.md 1, input synchronizer.** It does not say outright that an engine
  reading a uio pin driven by another engine sees it through the same two
  flip-flops. I assumed so and left 3 extra clocks between the data and the flag.
- **isa.md 3, JMP.** `jmp y--` cancelled by `skip` leaves Y alone. That is
  stated only in general terms (2.5), and the burst counter relies on it.
- **programming.md, "Test bench".** It is easy to miss that reaching engine 2's
  FIFO costs two extra host writes per access (BANK). I kept the host's FIFO on
  engine 0.

## Decided while unsure

- Using uio 0-6 as an internal bus. TASK.md says "the chip only listens"; I read
  that as "never drive the signal's pins", which is what the runner checks.
- Frames with errors are dropped silently by `receive()`, because it can return
  only messages.
