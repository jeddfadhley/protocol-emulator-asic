# Extras

Explore the routed chip, listen to music made from its simulated pins, or use its firmware to measure a signal.

## 3D layout renders

Gold power straps cross the v5 tile above the signal wiring. The top view shows three instruction memories along the lower edge and the taller packet memory at the lower right. Both views were rendered from the GDS, with layer heights exaggerated.

[Layout notes](v5-layout-notes.md) · [Sign-off run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918)

## Music

### The band

The ten output pins in *Smooth Grooves* play four chord voices, melody, bass, counter-melody and drums. The host prepares the pitched parts. The third engine makes the kick, snare and hi-hat. The recording and piano roll come from the reference model.

[Arrangement and measurements](band.md) · [Recording method](listen.md) · [Band renderer](../sw/board/midi2pemu.py)

### MIDI instruments

The music box plays a melody from note words in packet memory. The browser converter can arrange a MIDI file for separate square-wave voices or mix all its notes into a one-bit audio stream. Select a point in *Gut Genug* to see the simulated pins at that moment.

[MIDI conversion code](midi/midi2pemu.js) · [Instrument firmware](new-protocols.md#after-sign-off-video-music-and-midi)

## Signal instruments

### Neural signal recogniser

Three firmware programs use the shared multiplier to classify pulse lengths. On the 293 selection wires, the shipped five-window vote gave an answer for 51.2% of wires and was correct on 98.7% of its answers. The project used this set to select the vote rule. Its sealed evaluation is pending in the recorded results.

[Selection results for the shipped vote](../sw/pemu/nn/ROUND7.md#part-b-listening-rules-r6_ft) · [Firmware and tests](verification-details.md#v5-stage-3-shared-mac-and-the-on-chip-recogniser-branch-v5-c) · [UART demo with earlier weights](verification-details.md#v5-stage-3-shared-mac-and-the-on-chip-recogniser-branch-v5-c)

### Timing X-ray explorer

Move a short glitch through a UART frame and watch where the receiver starts reading the wrong bit. The explorer tests a simulated receiver and compares its answers with the predicted sampling times. Changing the receiver changes the shape of the map.

[Experiment and maps](instruments.md#1-the-timing-x-ray) · [Explorer model](xray-explorer/xray.js)

### Bit-error-rate tester

One engine sends a repeating pseudorandom bit sequence and another checks what comes back. In simulation the tester finds single errors, adjacent errors and bursts. The highlighted bits below come from the test that flips known positions and checks every reported position.

[Instrument and limits](instruments.md#2-bit-error-rate-tester) · [Bit-flip test](../sw/pemu/more/bert.py#L541-L550)

### What is this wire?

PEMU records the time between edges. Software on the host tries candidate decoders and can report a protocol, an ambiguous result or an unknown signal. After tuning on separate captures, it identified the correct signal family on 46.1% of 362 held-out windows from public logic-analyser recordings.

[Capture results](instruments.md#3-what-is-this-wire) · [Host detector](../sw/pemu/autodetect.py)

## More firmware

### CAN bus receiver

The firmware catalogue includes a CAN receiver that fits in 64 instructions. It removes the extra bits inserted in the frame, checks the CRC and acknowledges a valid frame by driving the bus for one bit. The waveform shows the sender, the receiver and the resulting bus level in simulation.

[Receiver and test cases](new-protocols.md#v4-the-can-receiver-that-did-not-fit) · [Receiver program](../sw/programs/can_rx.pasm)

### VGA video

One engine generates the monitor timing and another reads a 64 × 32 picture from packet memory. Together they produce a 640 × 480 VGA signal. This frame was decoded from the RTL simulation. In the playground you can change the lettering and run it again.

[Video programs and tests](new-protocols.md#after-sign-off-video-music-and-midi) · [Frame checks](../sw/tests/test_vga.py)

### Record and replay

One engine records the gaps between edges, then another plays them back from the same memory. A version for a learning remote adds a 38 kHz carrier to a recorded infrared command. The simulation checks the replayed edge times and decodes the remote’s button press.

[Recording format and limits](new-protocols.md#record-and-replay-protocols-nobody-wrote) · [Replay tests](../sw/pemu/more/replay.py)

### Ethernet and a timed reply

The Ethernet transmitter makes a 10BASE-T signal on a pair of pins. A second program checks the start of an incoming frame and triggers a reply already in memory. In the documented simulations, the reply began 485 clocks after the matching frame’s last edge.

[Transmitter and receiver](ethernet.md) · [Trigger latency tests](../sw/pemu/more/ethtrigger.py)

### The shortest edge recorder

A solver searched for a shorter program to stamp each edge with its arrival time. It found a three-instruction version of the four-instruction recorder. The search record gives the instruction subset, starting conditions and bounded checks behind the result.

[Search results](../tools/superopt/RESULTS.txt) · [Three-instruction program](../sw/programs/edge_stamp_min.pasm)

## Bench and design notes

### FPGA bench

The Basys 3 guide covers loading the design and connecting its pins. The printable lab card pairs scope settings and pin connections with planned checks for timing, serial decoding, the X-ray and Ethernet.

[FPGA guide](fpga.md) · [Bench plan](bench-plan.md) · [Wiring and scope settings](lab-wiring.md)

### Chip art

An emu, its egg and the letters PEMU are drawn in the top metal of the earlier v4 layout. The artwork generator splits the drawing into strips to fit between the power straps. This close-up is from v4.

[Artwork generator](../art/make_art.py) · [v4 layout record](writeup-v4.md)

### Closing timing

The layout notes follow the slowest path through a series of v5 builds. They record which changes helped the design meet its 50 MHz target and the setup and hold margins measured after routing.

[Timing experiments](v5-layout-notes.md) · [Sign-off run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918)

### Design and review log

The owner set requirements and reviewed the results. AI agents wrote and reviewed code, and the engineering log records what the tests caught. One entry follows a recorder that could start inverted and the change that checks every starting phase.

[Engineering log](engineering-log.md) · [Review account and bug ledger](ai-usage.md#where-the-ai-was-wrong-and-what-caught-it)
