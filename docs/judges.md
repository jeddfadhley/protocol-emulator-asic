# For judges: a ten-minute tour of PEMU

*About ten minutes: two to read what PEMU is, five to try it in your
browser, three to see why the results can be trusted. Nothing to install.
The full story is in the [write-up](writeup.md).*

<!-- VIDEO: docs/site/build_site.py puts the video here when VIDEO_URL is set -->

<!-- START -->

## The idea

**PEMU is a chip that speaks hardware protocols in firmware.** Most chips
that talk to the outside world have each protocol built in: a UART block,
an SPI block, an Ethernet block. PEMU has none of them. It has two small
engines that switch and sample pins on exact clock ticks, and every
protocol is a short program, from 2 instructions (an SPI controller) to
64 (a CAN receiver that acknowledges frames). A new protocol is a new
program, not new silicon: 17 of its 27 protocols were written after the
hardware was frozen.

**Its one promise is that data cannot move an edge.** Data decides
whether a pin changes, never when, except through a branch, wait or FIFO
check the program makes on that data. This is proven on the RTL, at the
pads, to the half clock, for every program and every input. (The proof is
about the RTL that was synthesised; gate-level simulation and static
timing cover the layout.) It is what makes a 9.70 µs Ethernet reply
arrive at exactly 9.70 µs, and what lets PEMU measure other chips (below).

![Animation: the UART waveforms of two different bytes, then 160 bytes drawn on top of each other; every edge falls on the same 8.64 µs grid](media/clips/promise-data-never-moves-an-edge.gif)

*Different data, different edges, same grid (simulation: the real
`uart_tx` firmware on the reference model).*

It fits in an 8×4-tile [Tiny Tapeout](https://tinytapeout.com) slot on IHP
130 nm: 29,100 cells, 0.46 mm², about 10 mW, 50 MHz.

## See it work

Each of these runs in your browser on a simulator that is checked against
the chip's reference model on every clock.

**New to hardware?** Start with the five-minute [guided tour](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#tour): six short steps, from one program to writing your own.

**A video signal from a protocol chip.** Open the
[VGA example](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#vga):
two programs, and no video hardware, produce a full 640×480 picture. Change
the text and press Run.

![Screen recording of the playground's VGA example: new text is typed, Run is pressed and the 640×480 picture redraws](media/clips/playground-vga.gif)

*The VGA example in the playground (simulation, in the browser; the
recording is slowed down).*

Then try the
[RGB LEDs](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#leds),
driven by a 4-instruction program, or the
[serial example](https://jeddfadhley.github.io/protocol-emulator-asic/playground/index.html#uart),
where one engine sends text and the other reads it back. The **Your own
program** tab starts from a blank square wave if you want to write one.

**Measuring another chip by its timing.** Because PEMU's timing is exact,
it can send a receiver deliberately damaged signals and see exactly where
it stops understanding. The shape of that map gives away how the receiver
is built inside. Open the
[timing X-ray on a receiver that takes a 3-sample vote](https://jeddfadhley.github.io/protocol-emulator-asic/xray-explorer/index.html#dev=16x-3vote&tick=8&err=1.5):
the flat floor of the "V" is the vote, and the shift between the two maps
is the receiver's clock error. Move the sliders and the map changes. Then
choose PEMU's own `uart_rx`: its whole map was predicted in advance from
its instruction timing, and the counter shows every cell matching. (This
runs on simulated receivers; no real part has been measured yet.)

![Screen recording of the X-ray explorer: switching between simulated receivers with their sample instants shown, then moving the sample-tick and clock-error sliders](media/clips/xray-receivers-sliders.gif)

*Simulated receivers in the X-ray explorer: the map follows the hidden
sample point and clock error as the sliders move (slowed recording).*

**The chip itself.** [Tiny Tapeout's 3D viewer](https://jeddfadhley.github.io/protocol-emulator-asic/viewer.html)
shows the signed-off layout; the [write-up](writeup.md#6-the-chip) has a
labelled picture.

## Why you can believe it

The claims above are checked in several independent ways, and each can be
rerun from a link.

- **The promise is a proof, not a test.** Two copies of the whole chip
  run the same program on different data. A solver proves that, whenever
  the program's branches, waits and FIFO checks go the same way, each pad
  can change only in the same half clocks in both, for runs of any length.
  The shipped UART transmitter is proven with no such condition at all.
  Breaking any assumption makes the proof fail (35 of 35 checks), which
  shows each one is needed.
  [Proof and its limits](verification.md#at-the-pads-on-the-whole-chip-formalni_padsh) ·
  [engine-level CI run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47508646008/job/145638604008)
- **Code we did not write agrees with ours.** sigrok's open-source protocol
  decoders read PEMU's pins and agree with what each test sent: 26
  cross-checks over 21 protocols. On every CI run, the real, unmodified
  sigrok-cli produces exactly the same annotations as our runner (33 of 33
  decoder runs).
  [CI sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47516794077)
- **Another company's AI tested it from the spec alone.** OpenAI's ChatGPT
  agent, which never saw our code or tests, wrote 180 tests from the public
  spec: 60 blind, then 120 aimed at areas we named. Run unmodified, all 180
  pass on the RTL. Its questions about the spec found 14 unclear places,
  now clarified in the spec and pinned by tests.
  [Results and received files](../sealed/README.md)
- **The tests are tested.** 129 tests run real firmware against device
  models that enforce each protocol's rules, through the chip's real SPI
  pins. 59 realistic bugs were planted in the hardware by hand, one at a
  time: our checks catch all 59, and the outside AI's tests alone catch 56.
  A tool then chose 300 bugs we did not pick. The pre-declared blind run
  caught 271 (90.3%). Five tests written after seeing the survivors raise
  that to 93.0%, and every bug still missed is equivalent: it changes
  nothing the pins or the bus can show. (We used to say "60 of 60": the
  old script listed one bug twice and counted three that never ran. It is
  fixed.)
  [Mutation results](verification.md#5-mutation-testing-testmutatepy) ·
  [CI mutation run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043)
- **The laid-out chip behaves the same.** 126 of the 129 tests also pass on
  the routed netlist with its cell delays at the typical, fast and slow
  corners (the other 3 are very long runs, done on the RTL). The layout is
  DRC, LVS and precheck clean.
  [Gate-level notes](verification.md#timed-gate-level-simulation-testsdfmk) ·
  [CI layout run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/46779093346)
- **Two implementations, one behaviour.** The RTL and a separately written
  Python model agree on every register, pin and RAM word over random
  programs, including 100 million clocks on a second simulator
  (Verilator). On a Basys 3 FPGA the hardware matches the model over
  18,000 single-stepped ticks.
  [FPGA results](fpga.md#10-what-has-been-tested)

Smaller results: two firmware programs proven correct against their
protocol specs on the RTL (`uart_tx` for every byte, `eth_tx` to 10 ns for
every 18-bit frame); a solver that found a shorter edge timestamper than
ours and showed our LED driver cannot be shortened. Details are in
[verification.md](verification.md).

## What it does not do yet

- **No silicon, and little outside equipment so far.** The chip has not
  been manufactured. On the FPGA its self-tests pass, but it has not yet
  talked to a real laptop, sensor or transceiver.
- **Some results are simulation only:** the timing X-ray and the
  bit-error-rate tester, Ethernet answering a laptop, the fixed-time
  trigger reply, and the learning infrared remote. Outside its model family
  the X-ray said "unknown" for 59 of 80 receivers and misnamed the other 21.
- **"What is this wire?" is much weaker on real signals.** It is right on
  99.2% of clean simulated signals, but on held-out public logic-analyser
  captures only 46.1% of the time (when it answers, 64% of the time, it is
  right 72% of the time), and it rejects only 64% of wires with no
  protocol on them. A neural recogniser that does better on real captures
  is v5 work in progress, not part of this chip.
- **About 49.5 MHz at the slowest corner** (1.08 V, 125 °C), against 50 MHz
  on typical silicon. Ethernet needs exactly 50 MHz, so it needs typical
  conditions; the other protocols run at 45 MHz with a recomputed divider.
- **Scope:** CAN acknowledges standard data frames only; USB is low speed
  and cannot enumerate; Ethernet is half duplex with frames up to 124 bytes
  in and 117 out; CRC-32 and IP checksums run on the host.

## Check it yourself

[Open the repository in a GitHub Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1),
which has every tool installed, and run:

```
./reproduce.sh            # every check, at reduced scale (about 10 minutes on a laptop)
./reproduce.sh --full     # the same at CI scale
```

It reruns the tests, the proofs, the co-simulation, the 129 chip tests,
the planted bugs and the sigrok checks, and ends with a table of the
numbers on this page. Docker works too:
`docker build -f .devcontainer/Dockerfile -t pemu . && docker run --rm -v "$PWD":/work -w /work pemu ./reproduce.sh`.

The [latest full run on GitHub](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47523455856)
passed every stage. Only the layout flow (it needs the IHP process kit),
the FPGA check (it needs the board) and the superoptimiser (it needs z3)
are outside the script; their results are linked above.
