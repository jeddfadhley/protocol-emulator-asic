# em4305 on PEMU

**Claimed grade: pass**

Judge's last output line:

    em4305: PASS  (5889961 clocks, decoder em4305)

The real sigrok-cli is not installed in this sandbox, so the second judge
(`--export` + `pemu.sigrok_cli compare`) could not be run here. The trace
uses no edge-case behaviour: the line is low at sample 0, there are no
glitches, and every interval is a whole number of 200-clock half periods.

## Programs

| file | engine | instructions | role |
|---|---|---|---|
| `em4305_mod.pasm` | 0, CLKDIV 19 | 18 | 125 kHz carrier on pin 8 (side-set), and the gaps |
| `em4305_enc.pasm` | 1, CLKDIV 0 | 62 | frame builder: FFS, leading 0, command, address, data, row and column parity, stop bit |

The two engines talk through event flags. At the start of each slot
(16 carrier pulses) engine 0 raises flag 3. Engine 1 answers with flag 0
(this slot is a "0": cut the field for 20 fc after the 16th pulse), flag 1
(first field stop: 45 fc), or no flag (a "1", or idle carrier). Engine 1
answers within a few dozen clocks, and engine 0 reads the flags about 6200
clocks later, so the timing is always exact.

## What the host does

It loads and configures both engines and starts them. Per message it pushes
one header word (the 3 command bits, a has-address bit, and the 6-bit address
LSB first, all in wire order) and then one word per data byte. **The host
computes nothing.** Engine 1 computes the row parities (ISR toggled between
0 and 0xFFFF) and the column parity (the CRC unit with poly 0x0100, which is an
8-stage XOR delay line, so CRC[15:8] holds the XOR of the 4 bytes). The
decoder reports "Row parity OK" / "Column parity OK" / "Stop bit" for every
frame.

Messages: 8 per run, each a random choice of Login, Write word (random
address 0-15), Disable, or Protect, with 4 random data bytes. The expected
texts are those of the decoder's `address` class: `Addr: n` (Write word only),
then `Data: %X` for each byte.

## How the decoder reads the line (what I decided)

- The data channel is the raw carrier. A "gap" is an edge-free stretch longer
  than `w_gap` (12 fc). At the edge that ends a gap, the field-on time since the
  end of the previous gap decides the bits. 15-27 fc means one 0. Each
  `w_one_max` of field-on time means a 1. After ones, a trailing 0 is counted
  only if the gap itself lasts 15-27 fc.
- So on the wire: every bit is 16 carrier periods. A "0" is followed by a 20 fc
  gap, so the field-on time is 15.5 fc for a lone 0, or 16·k + 15.5 fc after k
  ones. A FFS is a 45 fc gap after at least 20 idle slots (> 300 fc), which
  also makes the decoder close the previous frame ("Write mode exit").
- **Decoder option changed: `w_one_max = 16` (default 32).** The decoder
  drops a frame once 300 fc pass without a gap (`nogap`, hard-coded). With
  32 fc ones, a run of 9 or more ones goes past it. Random data can make runs
  of 16 (e.g. a byte 7F, its parity 1, then FF), so with the defaults no
  firmware could pass arbitrary messages. With 16 fc ones the worst run is
  271.5 fc. This makes a "1" half as long as a real EM4305's (32 fc); the
  frame structure (a gap for every 0 and only for 0s, the FFS, parities, stop
  bit) is unchanged. I tested the worst case (7F FF 7F FF) separately, and it
  decodes. The other option I could see was to keep the defaults and add extra
  13 fc "flush" gaps that the decoder ignores. I rejected it, because a real
  tag would read those gaps as zeros.
- Data bytes are sent so that the decoder (which reads 8 bits MSB-first)
  shows the byte the rng drew. The address is sent LSB first, because that is
  how `get_4_bits` reads it.

## Manual: hard, missing or unclear

- isa.md section 3, *Event flags*, says "Engine 0 applies first, then
  engine 1", while the revision note at the top says engine 2 comes too. That
  is fine, but nothing says how a `wait 1 flag` auto-clear on one engine and a
  `set flag` on another interact in the same clock. Clarification 12 helps.
  I designed so the two never meet: each flag has only one setter and one
  clearer, and they are separated in time.
- isa.md 2.4 / PUSH-PULL: `jmp !osre` uses `PULL_THRESH` even with autopull
  off. I relied on that (PULL_THRESH = 8 ends a byte loop, and an 8-bit
  column-parity loop after `mov osr, crc`). It is stated under JMP conditions
  but is easy to miss.
- isa.md 2.3: the CRC unit as a general XOR register (here poly x^8 + 1 as a
  column-parity accumulator) is not mentioned, but the stated update rule is
  precise enough to derive it.
- The whole encoder fits in one 64-word page only just (62 words), because
  there is no call/return. I avoided needing one by using `jmp !osre` as the
  byte bit counter, which leaves Y free as the byte counter.
- Neither the manual nor the judge says that the decoder's own option values
  are fair to change. I took the judge's `OPTIONS` field to mean they are, the
  same way the UART example sets the baud rate.
