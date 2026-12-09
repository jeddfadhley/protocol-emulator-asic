# AC'97 on PEMU

**Claimed grade: pass**

Judge's last output line: `ac97: PASS  (6472 clocks, decoder ac97)`

I also ran 40 extra rng seeds through the same stand-in decode path, and
every one matched. The second judge, the real sigrok-cli, could not be run
here because `sigrok-cli` is not installed in this sandbox. The `--export`
step worked, but `pemu.sigrok_cli compare` stopped with FileNotFoundError.

## Firmware

`ac97_out.pasm` runs on engine 0 and is **16 instructions** long: a 6-word
preamble and a 10-word frame loop (wrap 6..15). It uses `.side_set 2`, where
side bit 0 is BIT_CLK (pin 8) and side bit 1 is SYNC (pin 9). SDATA_OUT is
`out pins, 1` on pin 10. Data is sent MSB first, with autopull at 16. One bit
takes 2 ticks: on the rising tick the data and SYNC change, and on the falling
tick the receiver samples. With CLKDIV = 1, BIT_CLK is 12.5 MHz (the nominal
rate is 12.288 MHz). Each frame is 256 bits, made of 16 FIFO words. SYNC is
high for 16 bit times: bit 255 of the previous frame (or the preamble's lead
bit before the first frame) and bits 0-14. This follows the decoder's rule
"SYNC sampled 0 then 1 means the next bit is slot 0, bit 0". The 240-bit
low-SYNC stretch is one loop with X loaded from Y (= 238, set by the host as
a constant), because `set` takes only 5 bits. After the last frame the engine
stalls on autopull with BIT_CLK high, which gives the decoder the rising edge
it needs to end the final bit.

## Host

The host only sets the chip up and supplies data:
- It loads and configures the engine (Y = 238 is a fixed loop constant).
- It clears the three pins to low.
- It writes the frames as 16-bit words into the packet RAM, then starts DMA
  channel 0 to feed the TX FIFO.

The host does not compute anything the protocol needs: AC'97 has no checksum.
Building the frames (TAG valid bits, command address and data, audio samples,
all from rng) is the message content itself.

## Decisions (unsure points)

- **BIT_CLK source.** In real AC'97 the codec drives BIT_CLK. Here there is
  no codec, so the same firmware generates it with side-set. It could have
  been a separate "codec" engine instead. I chose this because every
  protocol signal then comes from the firmware, and the controller's
  SYNC/SDATA_OUT stay locked to the clock exactly.
- **Annotation class.** I chose `slot-out-raw`, which shows every slot of
  every frame in hex: 13 per frame, 78 per run. That carries all the frame
  content.
- **Frame content.** Frames are built to stay clear of the decoder's error
  annotations:
  - The TAG reserved bit is 0.
  - Command addresses are even.
  - Slot 1's low 12 bits and slot 2's low 4 bits are 0.
  - Read commands send data 0.
  - Invalid slots are zero-stuffed.
  - Slots 1 and 2 are always valid together, since AC'97 commands are atomic.

## Manual notes

- docs/programming.md "Syntax" does not say how side-set bits map to pins
  (bit 0 to SIDE_BASE). I inferred this from `i2s.pasm`'s comment and the
  ISA "Pin writes" rule, and the trace confirms it.
- isa.md §2.4 says what autopull does on an empty FIFO (it stalls), and
  §2.1 says side-set is still driven on stalled ticks. I relied on both to
  end the stream cleanly. They are clear.
- `EngineConfig` (sw/pemu/host.py) is not described in the manual beyond
  one example. I read the source to learn the field names (`y`,
  `pull_thresh`, `out_count`).
- Nothing was missing for this protocol. It fits easily: 16 instructions,
  one engine, three pins.
