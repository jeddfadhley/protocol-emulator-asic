# For judges: a ten-minute tour of PEMU

*The hands-on part of the entry: about ten minutes, nothing to install.
Two minutes on the idea, five trying the chip in your browser, three on why
the results can be trusted, and commands for rerunning the checks locally. The
argument in full is the [write-up](writeup.md).*

<!-- VIDEO: docs/site/build_site.py puts the video here when VIDEO_URL is set -->

<!-- START -->

## The idea in two minutes

**PEMU is a chip that speaks hardware protocols in firmware.** It has no
UART block, no SPI block, no Ethernet block. It has three small engines
that switch and sample pins on exact clock ticks, and every protocol is a
short program: 2 instructions for the `spi_fast` transmitter, 64 for a CAN receiver
that acknowledges frames. 17 of its 27 protocols were written after the
hardware was frozen.

**Its one promise: data cannot move an edge.** Data decides whether a pin
changes, never when (except through a branch or wait the program makes on
it). This is proven on the whole chip, at the pads, to the half clock. It
is why a 9.70 µs Ethernet reply arrives at exactly 9.70 µs, and why PEMU
can measure other chips (below).

![Animation: the UART waveforms of two different bytes, then 160 bytes drawn on top of each other; every edge falls on the same 8.64 µs grid](media/clips/promise-data-never-moves-an-edge.gif)

*Different data, different edges, same grid (simulation: the real
`uart_tx` firmware on the reference model).*

It fits an 8×4-tile [Tiny Tapeout](https://tinytapeout.com) slot on IHP
130 nm and passes Tiny Tapeout's precheck and gate-level test
([gds run 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918)).
The layout is constrained and signed off at 66 MHz (setup slack +0.617 ns slow, +1.80 ns typical, +2.27 ns fast; hold +0.110 ns fast; [src/config.json](../src/config.json)); run it at 50 MHz, so the difference is margin.
It is a submitted design: a chip is made only if the entry is selected.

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
shows the signed-off layout; the [write-up](writeup.md#hardware-and-area) explains how the area is used.

## Why you can believe it

Each claim is checked in an independent way, and each check links to the
run that shows it.

- **Protocols nobody prepared for: 10 of 10, sigrok-confirmed (on the reference model).** In the stranger test, a
  public random beacon drew ten protocols after the rules were published,
  and fresh AI agents wrote them for v5 with only the manual. All ten pass
  with no host help: the host only loads the programs and feeds data.
  That includes FlexRay, a 10 Mbit/s car network with two checksums, both
  made on the chip. Every required judge, including the real, unmodified sigrok-cli, says PASS ([sigrok run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47897966685)).
  Rerun on the chip's RTL: 18 of 20 also pass; two (lfast, FlexRay) need a faster host link than the real SPI port, a limit of our test bench, now fixed for future tests ([rule 8 reruns](../stranger/README.md#rule-8-reruns-on-the-rtl)).
  [Results, transcripts and grades](../stranger/README.md#results-of-test-2)
- **The promise is a proof, not a test.** Two copies of the whole chip
  run the same program on different data. A solver proves that, whenever
  the program's branches and waits go the same way, each pad changes only
  in the same half clocks in both, for runs of any length. The negative
  checks weaken assumptions or change the harness. Each must produce a
  counterexample ([run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47858421343)).
  [Proof and its limits](verification-details.md#at-the-pads-on-the-whole-chip-formalni_padsh)
- **The laid-out chip meets timing.** Tiny Tapeout's GDS flow, precheck
  and gate-level test pass
  ([gds run 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918)),
  and the layout is constrained and signed off at 66 MHz (setup slack +0.617 ns slow, +1.80 ns typical, +2.27 ns fast; hold +0.110 ns fast); it
  runs at 50 MHz, so the difference is margin.
- **Two implementations, one behaviour.** The RTL and a separately written
  Python model agree on every register, pin and RAM word over random
  programs, about 700,000 compared clocks per run, and the run fails
  unless every opcode and 34 named situations actually happened. The RTL chip
  tests run real firmware against device models through the chip's SPI
  pins, also with memories that start full of random junk.
- **Checks from outside.** Another company's AI wrote 180 tests from the
  spec alone: 164 pass unchanged on this design, and each of the other 16
  is a documented change from the spec they were written for, not a bug.
  The quick run samples 12 planted bugs. The full run checks every entry in `test/mutate.py`.
  [All checks, in three kinds: formal, constrained random, AI-assisted](writeup.md#verification)

![How the stranger test works: rules committed first, a public random beacon picks ten protocols, fresh AI agents write one program each from the manual alone, two judges decode the pins, and everything is published.](figures/v5-stranger-flow.svg)

![Stranger test 2 grid: ten protocols drawn at random on 7 December 2026, with their instruction counts; all ten pass every judge, the real sigrok-cli included, with no host help.](figures/v5-stranger-grid.svg)

*Stranger test 2, protocol by protocol.*

![Slow-corner setup slack after routing: minus 7.50 nanoseconds at the start, minus 6.78 after the registered host decode and parallel line decoder, plus 2.13 nanoseconds after the early differential-pin decision, SRAM pin buffers and slow-corner repair.](figures/v5-timing.svg)

*Closing 50 MHz at the slow corner on an earlier layout: four fixes took the worst slack from -7.50 ns to +2.13 ns. The submitted layout is signed off at 66 MHz at every corner (run 48222617918).*

Smaller results: two firmware programs proven correct against their
protocol specs on the RTL (`uart_tx` for every byte, `eth_tx` to 10 ns for
every 18-bit frame); a solver that found a shorter edge timestamper than
ours and showed our LED driver cannot be shortened. Details are in
[verification.md](verification.md).

## Verify it yourself

<div class="verify">
<p class="lbl">Rerun the verification suite</p>
<p>In the repository's <a href="https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1">GitHub Codespace</a>, the tools and Python packages are already installed. Run <code>./reproduce.sh -j4</code>.</p>
<p>For a native install on macOS, run <code>brew install python@3.12 icarus-verilog yosys yices2 node sigrok-cli</code>.
On Ubuntu 24.04, run <code>sudo apt install python3-venv python3-pip python3-dev build-essential git iverilog nodejs sigrok-cli</code>.
For the Linux formal tools, unpack <a href="https://github.com/YosysHQ/oss-cad-suite-build/releases">OSS CAD Suite</a> and append its <code>bin</code> directory to <code>PATH</code>.
Then run these commands from the repository root.</p>
<pre><code>python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r test/requirements.txt
./reproduce.sh -j4</code></pre>
<dl>
<dt>Quick run</dt><dd>Allow about 30–45 minutes on four cores for the model and firmware tests,
RTL module and engine timing proofs, 40-seed co-simulation, chip tests over SPI, a sample of 12 mutations and the sigrok checks. A busy shared machine can take longer.</dd>
<dt>Full run</dt><dd><code>./reproduce.sh --full -j4</code> uses 150 seeds, checks every mutation and adds the program proofs.
An <a href="https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47708336149">earlier four-core CI run</a> took about 4.6 hours.</dd>
<dt>Whole-chip pad proof</dt><dd>Add <code>--pads</code> to either run, or use <code>./reproduce.sh --only pads -j4</code> for the pad proof alone.
Allow roughly another hour for <code>formal/ni_pad.sh</code> and its negative checks in <code>formal/ni_pad_sanity.sh</code>.</dd>
<dt>Results</dt><dd>The summary lists PASS, FAIL or SKIP for each selected stage. A failed stage gives a nonzero exit status. Logs are in <code>build/reproduce/</code>.</dd>
</dl>
<p>To rerun a stranger verdict on the reference model, use <code>python3 stranger/judge.py maple_bus</code> or substitute another protocol name. Allow at least 30 minutes to rerun the second draw in full.</p>
<pre><code>python3 stranger/judge.py sle44xx em4305 ir_sirc ir_rc6 tdm_audio t55xx maple_bus xy2-100 flexray dsi</code></pre>
<p>For Docker, allow 5–15 minutes for a cold build. To compare just the real sigrok-cli decoders, append <code>--only sigrok-cli</code> to the run command.</p>
<pre><code>docker build -f .devcontainer/Dockerfile -t pemu .
docker run --rm -v "$PWD":/work -w /work pemu ./reproduce.sh -j4</code></pre>
</div>

## What it does not do yet

- **No silicon, and little outside equipment so far.** The chip has not
  been manufactured. On the FPGA its self-tests pass, but it has not yet
  talked to a real laptop, sensor or transceiver.
- **Some results are simulation only:** the timing X-ray and the
  bit-error-rate tester, Ethernet answering a laptop, the fixed-time
  trigger reply, and the learning infrared remote. Outside its model family
  the X-ray said "unknown" for 59 of 80 receivers and misnamed the other 21.
- **The host-side, rule-based "What is this wire?" is much weaker on real signals.** It is right on
  99.2% of clean simulated signals, but on held-out public logic-analyser
  captures only 46.1% of the time (when it answers, 64% of the time, it is
  right 72% of the time), and it rejects only 64% of wires with no
  protocol on them.
- **The on-chip neural recogniser answers for only about half of messy
  real wires.** When it answers it is right about 98% of the time, but it
  answers for 44% of real wires (51% with the vote rule it ships). These
  numbers come from the set used to choose the vote rule, so they are
  optimistic; the final locked test on unseen captures has not been run
  yet ([round 7](../sw/pemu/nn/ROUND7.md)).
- **Scope:** CAN acknowledges standard data frames only; USB cannot
  enumerate (low speed sniffs and injects; full speed receives only);
  Ethernet is half duplex; IP checksums run on the host. Memories
  start undefined at power-up, so the host writes before use.

