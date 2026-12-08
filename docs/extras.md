# Extras

Explore the routed chip, listen to music made from its simulated pins, or use its firmware to measure a signal.

## 3D layout renders

Gold power straps cross the v5 tile above the signal wiring. The top view shows three instruction memories along the lower edge and the taller packet memory at the lower right. Both views were rendered from the GDS, with layer heights exaggerated.

[Layout notes](v5-layout-notes.md) · [Sign-off run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)

## Music

### The band

The recording is the full eight bars of *Smooth Grooves*, rendered from the reference model’s ten output pins. Engine 0 plays four chord notes at once. Engine 1 plays bass, melody and counter-melody. The host computes every pin change for these pitched parts, including the attack, decay and vibrato. Engine 2 makes the drums from one word per hit. Its kick falls from 244 Hz to 48 Hz. Its CRC unit generates the noise for the snare and hi-hat.

Engines 0 and 1 read two DMA rings in the same packet memory, starting half a ring apart. The converter keeps the streams in lockstep by splitting intervals without changing the pin levels. The host refills each region between reads. In simulation the whole song played without a refill glitch. The pitched parts followed the planned edges with a fixed one-tick offset. Playback on a board remains untested.

[Arrangement and measurements](band.md) · [Band renderer](../sw/board/midi2pemu.py)

### MIDI instruments

To arrange a MIDI file for the band, the host converter assigns pitched tracks to the chords, bass and melody and reads drum hits from General MIDI channel 10. It can also take a separate file for each part, as it did for *Smooth Grooves*. The browser converter lets you try individual square-wave voices or mix the notes into a one-bit stream. Move the playhead in *Gut Genug* to see the three simulated voices.

[Band MIDI converter](../sw/board/midi2pemu.py) · [Browser conversion code](midi/midi2pemu.js)

## Signal instruments

### Neural signal recogniser

The recogniser measures the time between edges on one wire. From those pulse lengths it can identify NRZ serial, Manchester, pulse codes, pulse-width bits, 1-Wire or a periodic signal. It can also answer “not sure”.

| Engine | What its program does |
| --- | --- |
| 0 | Times the edges, counts pulse lengths and estimates the basic time unit. |
| 1 | Counts pulse patterns, then combines the window decisions into a vote. |
| 2 | Normalises the features and runs the neural network to score each class. |

The engines share one multiply-accumulate unit, which computes the network’s weighted sums. Each engine hands it to the next and sets a flag so that engine can continue.

The shipped rule takes five windows. It gives an answer when at least two windows name the same class and none names a different one. On the 293 wires used to choose the rule, it answered 51.2% and was correct on 98.7% of its answers. The sealed evaluation on unseen captures is pending.

[Selection results](../sw/pemu/nn/ROUND7.md#part-b-listening-rules-r6_ft) · [Three engine programs](../sw/pemu/nn/firmware.py) · [Shipped classes and weights](../sw/pemu/nn/recogniser.json)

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

[Receiver tests](../sw/pemu/scenarios_ext.py#L413-L436) · [Receiver program](../sw/programs/can_rx.pasm)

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
