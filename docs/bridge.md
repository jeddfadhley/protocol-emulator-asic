# DMX512 to WS2812 bridge

Chronium receives DMX512 lighting data on one engine and drives a WS2812 LED
strip from a second engine. The kept channels pass from the receiver to the
transmitter through the packet RAM. After setup the host does nothing. The
delay from the DMX input to the LED output is fixed by the programs, and it
can be computed in advance:

**From the falling edge of the start bit of the last kept DMX slot to the
first rising edge on the WS2812 line: 1,982 to 1,988 clocks on a board,
which is 39.64 to 39.76 µs at 50 MHz, plus the pads' fixed delay.**

The model and RTL benches count 1,984 to 1,989 clocks for the same path.
Their count includes two clocks of the bench itself (see "The latency,
counted"). On the Basys 3 the window measured 39.652 to 39.772 µs over
5,000 frames: 1,982 to 1,988 clocks plus the board's fixed pad delay of about 12 ns
(`docs/board-probe.md`).

Files:
- programs: `sw/programs/dmx_bridge_rx.pasm` and
  `sw/programs/ws2812_bridge.pasm`;
- scenario and checks: `sw/pemu/dmx_bridge.py`;
- sigrok judge: `sw/pemu/dmx_bridge_judge.py`;
- board tools: `sw/pemu/bridge_measure.py`.

The pipe and its first feasibility test are described in
`docs/bridge-feasibility.md`.

## How it works

| | Engine 0 (receiver) | Engine 1 (transmitter) |
|---|---|---|
| Program | `dmx_bridge_rx` | `ws2812_bridge` |
| CLKDIV | 0 (one tick per clock) | 5 (120 ns ticks, 1.2 µs WS2812 bits) |
| Pin | DMX in: pin 10, `ui_in[2]` | WS2812 out: pin 13, `uo_out[5]` |
| DMA | channel 0, RX: FIFO to RAM | channel 1, TX: RAM to FIFO |

The host does the setup once:
- loads both programs;
- sets engine 0's CRC register to M (the channels kept) and writes N + M - 1
  to its TX FIFO, where N is the first channel kept;
- sets engine 1's CRC register to 8 M - 1 (the bits to send);
- writes 4 pad words at BASE;
- starts channel 1 at BASE and channel 0 at BASE + 4, both with COUNT
  0x7FF (forever);
- starts both engines with one CTRL write.

**Receiver.** `dmx_bridge_rx` is `dmx_rx` run at full clock speed. It waits
for each start bit at CLKDIV 0, so it catches the edge to the clock. It then
times the 200-clock bits with counted delay loops and samples each bit in
its middle (300 + 200 k clocks after the edge). Break detection is the same
as in `dmx_rx`: a low longer than TIMEOUT (40 µs) or a low stop bit. After
the last kept channel it pushes 4 pad words and then sets a flag. It sets
flag 1 after even frames and flag 2 after odd ones; bit 15 of OSR holds the
parity.

**Transmitter.** `ws2812_bridge` is `ws2812` with a frame loop around it.
It waits on flags 1 and 2 in the same alternation, and its ISR holds the
parity. It then drops the 4 pads with `out null, 16` (autopull) and sends
8 M bits. Its DMA reads at most 4 words ahead, so after the pads are dropped
it reads only words the receiver has already written. The bit timing is
`ws2812`'s own at CLKDIV 5:
- a 1.2 µs bit;
- a 0 high for 360 ns and low for 840 ns, a 1 high for 720 ns and low for 480 ns.

**Why two flags.** One flag is one bit, so two frames finished while the
transmitter is busy merge into one doorbell. The later frame then waits in
the RAM for the next doorbell (`test_doorbell_is_one_bit` in
`sw/tests/test_bridge.py`). With two flags the receiver can be two frames
ahead (`test_two_flags_do_not_merge`). In this bridge the transmitter is
never behind: a WS2812 byte takes 9.6 µs and a DMX slot 44 µs, and every
frame has the same M channels.

**Short frames.** A DMX frame may end early. If a break comes after the
first kept channel and before the last, the receiver fills the missing
channels with zeros (those LEDs off) and still sends the pads and the flag.
The pipe keeps its alignment (`test_short_frame_keeps_alignment`). If the
break comes before the first kept channel, nothing is sent for that frame.

## The latency, counted

All counts are clocks at the chip clock. `latency_window()` in
`sw/pemu/dmx_bridge.py` computes them.

| Step | Clocks |
|---|---|
| Bench only: the source sets the DMX level in one clock, and the bench drives it on the pin in the next (`bench.py`, `_cycle`) | 1 |
| The 2-flop synchronizer | 2 |
| Receiver: from the tick that sees the start bit to the stop-bit check (9.5 bits) | 1,900 |
| Receiver: keep the channel, 4 pads, choose the flag, `set flag` | 19 |
| The transmitter sees the flag on the next clock | 1 |
| The transmitter waits for its next tick | 0-5 |
| Transmitter: 10 ticks from its `wait` to the side-set that drives the line high | 60 |
| Bench only: the recorder sees the pin one clock after the edge that drives it (`bench.py`, `_cycle`) | 1 |
| **Total on the bench** | **1,984-1,989** |

The two bench-only clocks are the same on the RTL bench
(`test/rtl_bench.py`, `_pins`). On a board neither exists. The pad changes
on the clock edge that runs the side-set, and the DMX edge falls anywhere
in the clock before the edge that first samples it. So a board adds 0-1
clock where the bench adds 2:

| | Clocks |
|---|---|
| Bench total less the two bench-only clocks | 1,982-1,987 |
| The DMX edge falls 0-1 clock before the edge that samples it | 0-1 |
| **Total on a board** | **1,982-1,988** |

The window is 6 clocks wide (120 ns). All of it comes from the
transmitter's CLKDIV 5. The receiver adds nothing, because it waits for the
edge at CLKDIV 0. The window would only shrink further with a WS2812 program
that waits for the flag at CLKDIV 0.

The bench count was checked against the core directly: in three frames
on the model, the clock edges from the one that first loads the DMX edge
into the synchronizer to the one that drives the WS2812 pin high were
1,987, 1,982 and 1,985, each exactly 2 less than the bench's 1,989, 1,984
and 1,987. The reflex band (`docs/reflex-bench.md`) is counted on the
core in the same way, and on the board both sit about 12 ns late: one
pad delay, measured twice (exact fits in `docs/board-probe.md`).

## Evidence

**Model, quick tests** (`sw/tests/test_dmx_bridge.py`, run on every push):
- a random case: every frame's bytes on the strip, and every latency inside
  the window;
- sigrok agreement on 3 frames;
- a frame cut short by a break.

**Model, 1,160 frames** (`test.yaml`, jobs `dmx-bridge` (20 shards) and
`dmx-bridge-merge`). Each case picks a random N (1-12), a random M (3, 6, 9
or 12) and a random ring base. The source has random timing inside the
standard:
- break 90-140 µs;
- mark after break 9-18 µs;
- 0-6 µs between slots;
- bit time 3.92-4.08 µs, chosen per frame;
- at least 1,204 µs from break to break;
- 0-3 channels after the kept ones.

The RAM starts as junk (0xA000 | address), so a stale word would show. The
two lines are then read by sigrok's own decoders, unmodified (the stand-in,
`sw/pemu/sigrok.py`):
- `uart` with `dmx512` stacked on it reads the DMX pin;
- `rgb_led_ws281x` reads the strip.

For every frame, three things must agree byte for byte: the channels N to
N+M-1 that sigrok reads on the DMX pin, the bytes sigrok reads on the strip,
and the bytes the source sent. Every latency must lie inside the window, and
the merge job prints the histogram. The real `sigrok-cli` then decodes the
first case of each shard from the exported `.sr` files, and its annotations
must match the stand-in's exactly.

Result (2026-12-09): 60 cases and 1,160 frames (71.2 M clocks). Every frame
agreed byte for byte, and every latency was inside 1,984-1,989. Each value
of the window occurred:

| Latency (clocks) | 1,984 | 1,985 | 1,986 | 1,987 | 1,988 | 1,989 |
|---|---|---|---|---|---|---|
| Frames | 189 | 194 | 189 | 206 | 193 | 189 |

Where the shards ran: 19 of the 20 passed on GitHub (test.yaml run
48279900800). Shard 10 and the merge job were cancelled with the rest of
that run. Shard 10 and the merge were also run on the Mac, with the same
commands. The real `sigrok-cli` comparison has not run yet. It runs in the
`dmx-bridge-merge` job.

**RTL.** The RTL tests run on Icarus:
- `test/test_bridge_rtl.py` (`make COCOTB_TEST_MODULES=test_bridge_rtl`),
  2 cases of 3 frames;
- `test_dmx_bridge` in `test/test.py`, 2 frames, in the default chip run.

Both benches start the DMX source the same number of clocks after the
engines' restart pulse. The RTL's WS2812 line must then equal the model's
change for change, to the clock, and it does. The latencies are
[1985, 1989, 1984] for case 101 and [1988, 1984, 1987] for case 102.

**Gate level.** `test_dmx_bridge` also runs on the routed netlist:
- workflow `gl-timed.yaml`, filter `test_dmx_bridge`;
- the netlist from the v5 layout run 48222617918, whose RTL is the same as
  this branch's;
- the data and the window are checked. The restart pulse cannot be seen in
  the flattened netlist, so the clock-for-clock comparison with the model is
  RTL only.
- Result: passed at the typical corner with the layout's delays (SDF), at a
  20 ns clock (gl-timed run 48279906796).

## Board measurement (FPGA now, the chip later)

The analysis is checked end to end on the model by
`sw/tests/test_bridge_measure.py`:
1. The generated Pico program's bit stream drives the DMX pin.
2. The trace is saved as a sigrok session file.
3. `analyse` reads it back, matches every frame and puts every latency in
   the window.

**What you need:**
- the FPGA board with the Chronium image (docs/fpga.md);
- a Raspberry Pi Pico or Pico 2 with MicroPython;
- a logic analyser that sigrok supports. An fx2lafw board at 24 MS/s
  (42 ns a sample) is enough; faster is better against a 120 ns window;
- optionally a WS2812 strip with a 74AHCT125 level shifter.

**Wiring.** Basys 3 names; other boards in docs/fpga.md, section 1.

| From | To |
|---|---|
| Pico GP2 (DMX out, 3.3 V logic) | Pmod JC2 (chip pin 10, `ui_in[2]`) |
| Pico GND | Pmod JC5 (GND) |
| analyser channel 0 | JC2 (DMX) |
| analyser channel 1 | JB8 (chip pin 13, `uo_out[5]`, WS2812) |
| analyser GND | JB5 |
| strip DIN (optional, through the level shifter) | JB8 |

**Steps** (from the `sw` directory):

```
python3 -m pemu.bridge_measure pico --first 1 --count 30 > dmx_send.py
    # copy dmx_send.py to the Pico as main.py (Thonny or mpremote): it sends
    # DMX frames, every channel value changing each frame
python3 -m pemu.bridge_measure setup --first 1 --count 30
    # the board: load both engines, start them; the PC then does nothing
# capture both lines for 1-2 s in PulseView or sigrok-cli and save as .sr:
sigrok-cli -d fx2lafw --config samplerate=24m --time 2s -o capture.sr
python3 -m pemu.bridge_measure analyse capture.sr --dmx D0 --led D1 \
    --first 1 --count 30 --png latency.png
```

`analyse` decodes both lines with the same sigrok decoders. It checks that
every strip frame carries exactly the channels of the DMX frame before it.
It then prints the latency of each frame as a histogram against the
predicted window, and with `--png` it draws the histogram over the window
as a shaded band. It exits non-zero if any frame is wrong or outside the
window.

**What the board should show.** The window on a board is 1,982 to 1,988
clocks (39.64 to 39.76 µs at 50 MHz; see "The latency, counted"), plus the
pads' fixed delay (about 12 ns on the Basys 3) and ±1 analyser sample.
`analyse` allows up to 15 ns of pad delay (`--pad-ns`). The Pico's clock is
not locked to the board's, so over a few hundred frames the histogram should
fill that window and never leave it. Two assumptions sit behind this
prediction:
- **Input registers.** If a board adds its own input registers between the
  pin and the design, each one adds a clock. docs/fpga.md lists the board
  wrappers.
- **Clock.** The prediction assumes the board clock is 50 MHz. At another
  clock, give `--clock`.

## Limits

- **Frame length.** M is at most 512 - N + 1. Each frame takes M + 4 words
  of the 1,024-word ring. The transmitter must have finished frame k before
  the receiver finishes frame k + 3. For fixed-length DMX this always holds
  (see "Why two flags").
- **No error handling.** The start code is not checked: every frame is
  treated as dimmer data, as in `dmx_rx`. A frame with a framing error in a
  kept slot is cut short (see "Short frames").
- **WS2812 bit timing.** At 50 MHz, `ws2812`'s 10 ticks give 1.2 µs bits.
  This is 833 kbit/s against the nominal 800. A 0 is 360 ns high and 840 ns
  low, a 1 720 ns high and 480 ns low: inside the +-150 ns windows of the
  WS2812 datasheet (350/800, 700/600 ns) and the WS2812B (400/850,
  800/450 ns).
