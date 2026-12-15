# CEC (HDMI-CEC initiator) on PEMU

## Claimed grade: pass

Judge's last output line (`python3 stranger/judge.py cec`, dry-run seed):

    cec: PASS  (43010043 clocks, decoder cec)

The real sigrok-cli is not installed on this machine (`which sigrok-cli`
finds nothing), so only the stand-in judge was run. The second judge has not
been run.

## Firmware

`cec_tx.pasm`: **24 instructions**, engine 0 only. Tick = 0.1 ms (CLKDIV 4999
at 50 MHz). Pin uio[0] is an open-drain line: PIN_OUT stays 0, the program
pulls the line low with `set pindirs, 1` and releases it with `set pindirs, 0`.
SET_BASE = IN_BASE = 0, SET_COUNT = 1.

- Before each frame (SOF flag): 168 ticks (7 bit periods) of bus-free time, then the
  start bit (37 ticks low, 45 total = 3.7 / 4.5 ms).
- 8 data bits + EOM: '0' = 15 low, '1' = 6 low, 24 ticks total (1.5 / 0.6 / 2.4 ms).
  Every path through the bit loop takes exactly 24 ticks.
- ACK slot: the initiator sends a '1' (0.6 ms low), releases the line, and samples it at
  1.0 ms with `in pins, 1`. After the EOM byte (`skip !xodd` on the EOM bit still in X) it
  pushes the frame's ACK bits to the RX FIFO.

I checked the widths on the trace: lows of 0.6 / 1.5 / 3.7 ms and periods of
2.4 / 4.5 ms, exact to the clock.

## What the host does

- Configures the engine and starts it. Reset leaves PIN_OUT/PIN_OE at 0, which is the
  released (idle-high) line.
- Feeds one TX word per byte: bit 15 = start-of-frame, bits 14..7 = the byte, bit 6 = EOM
  (set on the last byte). Marking the first and last byte is framing information, not
  computation; the firmware produces every bit and its timing, including the EOM and ACK
  slots.
- Reads one RX word per frame (the sampled ACK bits) and checks that they are what the
  follower should have given. It waits for that word before sending the next frame.
- The scenario sends 4 frames of 1-16 random bytes from `rng` (header byte random too, so
  destination 0xF broadcast frames and 1-byte pings can occur). Expected texts are the
  decoder's `frame` annotation: the bytes as `xx:yy:...` in lower-case hex.

Stimulus (the other side): `CecFollower` in attempt.py is a device model on the wire. For
directly addressed frames (destination != 0xF) it pulls the line low from the ACK slot's
falling edge to 1.5 ms. For broadcast frames it stays silent, because a '1' there means
accepted. A separate run with broadcast frames, pings and unicast frames (`4f:82:10:00`,
`40`, `ff:36`, `0f`) decoded correctly with "R: ACK" and no warnings.

## Hard, unclear or decided without certainty

- Speed of the simulation, not of the chip: CEC is slow (24 ms per byte = 1.2M clocks),
  so a run is ~43M clocks and takes ~4.5 minutes. To keep it bounded I send 4 frames per
  run instead of more.
- `HostApi.send`/`drain` default to 100k polls, which is far too few for a protocol this
  slow. I passed `polls=10_000_000`. The manual does not document these helpers
  (programming.md "Host side" only shows the register writes); I read `sw/pemu/hostapi.py`.
- The manual has no worked open-drain example with `set pindirs`. isa.md section 1 ("Open-drain
  behaviour ... keeping PIN_OUT at 0 and toggling PIN_OE") and the programming.md tip were
  enough. How an external device pulls a uio pin low (`bench.gpio`, `dev_low`) is
  only in `sw/pemu/bench.py` / `periph.py`, not in the manual.
- I decided the ACK sample point is 1.0 ms. CEC's nominal is 1.05 ms, and the follower holds
  the line to 1.5 ms while the initiator releases at 0.6 ms, so 1.0 ms is safely inside.
- The firmware does not stop a frame early on NACK (a real initiator would). It reports the
  ACK bits to the host instead. The follower always acknowledges, so that path is never
  exercised. It would cost a few more instructions: a broadcast flag and a discard loop
  until the next SOF word.
- No arbitration or retransmission: one initiator on the bus. The firmware waits a fixed
  7-bit-period bus-free time but does not check that the line has been high for that time.
