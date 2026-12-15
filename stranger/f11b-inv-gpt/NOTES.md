# SKEW-PAIR transmitter

**Claimed grade — pass** for all messages with 0 to 15 bytes.

| Engine | Source | Assembled 16-bit instructions | Clocks per tick |
|---|---|---:|---:|
| 0 | `bits.pasm` | 32 | 1 |
| 1 | `wires.pasm` | 44 | 10 |

I counted words with `len(assemble_file(path))`, including the three instructions
after the wrap point in `bits.pasm`. Engine 2 is unused.

## Division of work

I took the list length to be a message value because N is defined as the
number of integers. The host writes the ordinary integer N followed by one
unmodified integer per data byte to packet RAM. Including the RAM address
and DMA start this costs N + 3 writes. The host reads one completion token
before reusing RAM. All data is in RAM before DMA starts, so SPI speed affects
when a message can start, with no deadline during the frame.

Engine 0 initializes the CRC to 0xFF00 with polynomial 0x3100. A single
eight-bit OUT discards the upper half of a RAM word without clocking the
CRC. Four one-bit OUTs feed the upper zeros of the N byte only to the CRC.
The next four bits and all payload bits go to both the CRC and engine 1.
Engine 0 copies the finished CRC into OSR and sends its top eight bits.
Further CRC steps during those eight OUTs cannot change the snapshot.

Engine 1 clears BIT and requests each bit with NEXT. The response is set
for a one within four core clocks, including the one-clock flag visibility
delay. The earliest sample is 20 clocks after the request, and the shortest
request spacing is 50 clocks. The next word is available well before a
byte boundary because DMA can fill the four-word FIFO during the announce
and has no RAM competition during the message.

After the check, engine 0 sets DONE and stops responding. Each further
request reads zero. Engine 1 checks DONE only after a rising cell, so it
rounds the stream up to a multiple of six bits. FIN releases engine 0,
which clears any pending padding request before acknowledging the message.

## Timing

I chose U = 100 clocks, matching the worked example. Each announce interval
is 40 engine 1 ticks. The B rise and each lead start a 60-tick interval.
The next cell is prepared at ticks 46 through 59. During a cell, X selects
the lead state and Y alternates between all zeros and all ones for the lag.
The high lag bit selects one of two paths. The low bit selects one of two
pin writes on that path. A skipped write retains its delay, so the lag is
at tick 10, 20, 30 or 40 and both paths meet at tick 42. After the final
pair a four-iteration delay loop alone guarantees 1,000 idle clocks.

## Waveform checks

Run `python3 -B stranger/f11b/check.py` from the repository root. The script
runs `stranger/kit/run_tx.py` with its default tail and clock limit. It
uses the reported setup boundary, masks the trace to A and B, and checks
idle, announce, each lead and lag, and the inter-message gaps. It requires
exact offsets at U = 100, which is stricter than the receiver windows.
It derives N and the cell count from the received bits, compares decoded
bytes with the inputs, recalculates CRC-8 by the task's byte algorithm,
checks zero padding and rejects leftover edges. I also compared the [167]
trace with the worked offsets through the final B rise at 6,100 clocks.

All three 16-message runs passed the host rule and waveform checks.
They covered every length, all byte values, consecutive empty messages,
constant and alternating patterns, seeded random bytes, and all eight
symbols in both directions. Across 3,492 edges the shortest gap was 1,090
clocks. The run of 16 maximum-length messages took 564,575 clocks including
setup and tail.

I also ran eight messages on ModelBench with single accesses stretched to
220 clocks and a RAM burst cost of 64 clocks plus 128 per word. I checked
both output enables throughout capture and decoded all 400 edges. This
was a host latency simulation. I did not run RTL or the hidden decoders.

## Manual feedback and decisions

- In `docs/isa.md` §3, “Event flags” uses `set flag` and `clr flag` in
  prose. I initially wrote `set flag FRAME` and got “list index out of
  range”. The “Instructions” table in `docs/programming.md` shows the
  required comma. I used `set flag, FRAME`, while `wait 1 flag FRAME` and
  `skip flag BIT` take no comma. A complete example together would help.
- The tricky part of §2.3, “CRC unit”, was using the same OSR for raw
  right-aligned bytes and a left-aligned check. I interpreted the one-bit
  rule literally, so a wider OUT has no CRC effect. The CRC tests support
  this reading. A mixed-width example would make this easier to see.
- The “Host side” example in `docs/programming.md` uses a dedicated output.
  For bidirectional pins I followed §1 of `docs/isa.md` and set both idle
  values high before enabling their drivers. The bench helpers for packet
  RAM, DMA and completion reads came from `sw/pemu/hostapi.py`.
