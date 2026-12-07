# For judges: a ten-minute tour of PEMU

*About ten minutes: two to read what PEMU is, five to try it in your
browser, three to see why the results can be trusted. Nothing to install.
The full story is in the [write-up](writeup.md).*

<!-- VIDEO: docs/site/build_site.py puts the video here when VIDEO_URL is set -->

<!-- START -->

## The idea

**PEMU is a chip that speaks hardware protocols in firmware.** Most chips
that talk to the outside world have each protocol built in: a UART block,
an SPI block, an Ethernet block. PEMU has none of them. It has three small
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
130 nm and meets 50 MHz at the slow corner (1.08 V, 125 °C) after full
routing, with +2.13 ns of setup slack. Tiny Tapeout's own GDS, precheck and
gate-level checks pass
([run 47723215536](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)).
It is a submitted design: no chip has been made, and one is made only if
the entry places in the top 4.

**What this version (v5) adds** over v4 (tag `v4-final`): a third engine;
512-word instruction SRAMs (v4: 64 words); a 1,024-word packet RAM; a
shared multiply-accumulate unit, proven constant-time, that runs an
on-chip neural protocol recogniser as firmware; CRC-32, so the Ethernet
frame check is made and checked on the chip; and receive line decoding
with clock recovery for USB full speed, 10BASE-T and CAN receivers (tested
on the model and RTL, not on hardware). Every v4 program runs unchanged.
Results below marked (v4) were measured on v4 and not yet rerun on v5.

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
- **Code we did not write agrees with ours (v4).** sigrok's open-source protocol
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
- **The tests are tested (v4).** 144 tests run real firmware against device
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
- **The laid-out chip behaves the same.** On v5, Tiny Tapeout's GDS,
  precheck and gate-level test pass
  ([run 47723215536](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)),
  and the routed layout meets 50 MHz at the slow corner with +2.13 ns
  ([layout notes](v5-layout-notes.md)). (v4: all 144 tests also passed on
  the routed netlist with cell delays at three corners;
  [gate-level notes](verification.md#timed-gate-level-simulation-testsdfmk).)
- **Two implementations, one behaviour.** The RTL and a separately written
  Python model agree on every register, pin and RAM word over random
  programs, including 100 million clocks on a second simulator
  (Verilator). On a Basys 3 FPGA the hardware matches the model over
  18,000 single-stepped ticks (v4).
  [FPGA results](fpga.md#10-what-has-been-tested)
- **Protocols nobody prepared for.** In the stranger test, ten protocols drawn at random after the rules were published (drand round
  34613812) were given to fresh AI agents with only the manual. On v4 (the
  official run), 9 of 10 pass every required judge, including the real
  sigrok-cli; USB Power Delivery needed the host to compute its CRC-32, and
  swim could not be judged because the stand-in judge crashes on its decoder
  (a harness bug). A separately labelled v5 run of the same draw: also 9 of 10
  on every required judge, and USB Power Delivery passes with no host help
  thanks to v5's CRC-32.
  [Results, failures included](../stranger/README.md#results).

![Stranger test grid: ten protocols drawn at random. Official v4 run: nine of ten pass every required judge including the real sigrok-cli, USB Power Delivery and morse with host help, swim not judged because of a harness bug. Separate v5 run: nine of ten, USB Power Delivery a full pass using the CRC-32 unit.](figures/v5-stranger-grid.svg)

*Stranger test, grade by grade. The official result is the v4 run; the v5 run is separately labelled.*

![Slow-corner setup slack after routing: minus 7.50 nanoseconds at the start, minus 6.78 after the registered host decode and parallel line decoder, plus 2.13 nanoseconds after the early differential-pin decision, SRAM pin buffers and slow-corner repair.](figures/v5-timing.svg)

*Closing 50 MHz at the slow corner: four fixes took the worst slack from -7.50 ns to +2.13 ns.*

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
- **"What is this wire?" (v4's rule-based version) is much weaker on real signals.** It is right on
  99.2% of clean simulated signals, but on held-out public logic-analyser
  captures only 46.1% of the time (when it answers, 64% of the time, it is
  right 72% of the time), and it rejects only 64% of wires with no
  protocol on them.
- **The on-chip neural recogniser answers for only about half of messy
  real wires.** When it answers it is right about 98% of the time, but it
  answers for 44% of real wires (51% with the vote rule v5 ships). These
  numbers come from the set used to choose the vote rule, so they are
  optimistic; the final locked test on unseen captures has not been run
  yet ([round 7](../sw/pemu/nn/ROUND7.md)).
- **Scope:** CAN acknowledges standard data frames only; USB cannot
  enumerate (low speed sniffs and injects; full speed receives only);
  Ethernet is half duplex; IP checksums run on the host. v5's memories
  start undefined at power-up, so the host writes before use.

## Check it yourself

[Open the repository in a GitHub Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1),
which has every tool installed, and run:

```
./reproduce.sh            # every check, at reduced scale (about 10 minutes on a laptop)
./reproduce.sh --full     # the same at CI scale
```

It reruns the tests, the proofs, the co-simulation, the chip tests,
the planted bugs and the sigrok checks, and ends with a table of the
numbers on this page. Docker works too:
`docker build -f .devcontainer/Dockerfile -t pemu . && docker run --rm -v "$PWD":/work -w /work pemu ./reproduce.sh`.

The [latest full run on v5](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47708336149)
passed every stage. Only the layout flow (it needs the IHP process kit),
the FPGA check (it needs the board) and the superoptimiser (it needs z3)
are outside the script; their results are linked above.
