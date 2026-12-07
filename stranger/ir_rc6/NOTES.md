# ir_rc6 on PEMU: notes

## Grade claimed

**pass** (no host help).

Judge's last output line (dry-run seed, 8 frames):

    ir_rc6: PASS  (13656649 clocks, decoder ir_rc6)

The real sigrok-cli is not installed in this sandbox, so I could not run the
second judge (`--export` + `pemu.sigrok_cli compare`). The stand-in emulates
libsigrokdecode's `wait()`, and the decoder only uses edge and skip
conditions, so I expect the same result.

## Firmware

`rc6_tx.pasm`: one program on engine 0, **22 instructions**. It sends RC-6
mode-0 frames as the demodulated envelope (active high: mark = 1, idle low,
no 36 kHz carrier, which is what the decoder expects) on pin 12 (`uo_out[4]`).

- Timing: CLKDIV = 1388, so one tick is 1389 clocks. T = 16 ticks =
  22224 clocks = 444.5 us at 50 MHz. RC-6 T is 444.4 us, and the
  decoder's halfbit is 22225 samples.
- The firmware makes every part of the frame: the 6T leader mark and 2T
  space, the start bit, the 3 mode bits, the double-width (2T + 2T) toggle
  bit, and 16 Manchester bits (1 = mark then space). Then it holds at least
  20T of space before the next frame.
- Every half bit is exactly 16 ticks on every path. The loop-exit paths are
  padded too (a `pull` or a `nop` takes the place of the loop's `out`).

## What the host does

It only sets up and feeds data. It loads and configures engine 0
(out/set base = pin 12, count 1, MSB first). Then for each frame it pushes
two words back to back:

- A = toggle << 15 | 0b1000 | mode (start bit 1, mode 0)
- D = address << 8 | command

It pushes a pair only when the TX FIFO has room for both, so the
firmware's second `pull` never stalls. It also waits for the last frame to
finish. Toggle, address and command come from rng. The expected texts are
the decoder's `command` class, `Data: %02X`.

## What was hard, unclear, or decided

- **The decoder, not the chip, was the hard part.**
  - In DATA state the decoder treats its 6-halfbit `skip` timeout as an
    edge. Depending on the edge parity, the last bit closes on that fake
    edge, and the frame is reported only at a second fake edge 12T after
    the last real edge.
  - If the next leader starts about 11.5–12.25T or 13.5–14.25T after the
    last real edge, the frame is lost or the next one is corrupted (I
    scanned this with synthetic traces).
  - My first version (an 8T gap, inside the safe 6.25–11.25T window)
    worked synthetically, but the real trace sits near rounding
    boundaries, so I chose a 20T gap (20.3T or 21.3T from the last edge).
    300 random synthetic frames at that gap all decode. Real RC-6 repeats
    every 106.7 ms, so a 20T (8.9 ms) gap is within the protocol.
- I decided to check the `command` annotation class (`Data: XX`). The
  judge compares one class. The sync, startbit, field and togglebit
  annotations are emitted twice per frame (a decoder quirk), so they make a
  poor check. Address and toggle are random too, and they decode correctly
  (seen in my debug runs), but the judge does not compare them.
- Polarity: I set `polarity = active-high`. "auto" also works for this
  signal.
- Manual:
  - isa.md section 2 says `PC` is 6 bits; section 3 (v5 pages) says
    9 bits. That was not a problem here.
  - `programming.md`'s host example and `hostapi.send` poll the FIFO for
    only 100k status reads (~300k clocks). That is far shorter than one
    RC-6 frame (~1.6M clocks), so `send` timed out. I poll `status` myself
    and run 5000 clocks between polls.
  - Nothing in the manual explains how long the model takes. About
    60k clocks/s, so 8 frames (~13M clocks) take a few minutes to judge.
- I kept the chip at 50 MHz (SAMPLERATE = 50e6) and did not lower the
  clock to speed up the simulation.
