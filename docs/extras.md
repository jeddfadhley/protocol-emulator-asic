# More firmware

Short entries for firmware that is not one of the front-page demos, and the layout renders. Each links to its programs and tests.

## 3D layout renders
Gold power straps cross the v5 tile above the signal wiring. The top view shows three instruction memories along the lower edge and the taller packet memory at the lower right. Both views were rendered from the GDS, with layer heights exaggerated.

[Layout notes](v5-layout-notes.md) · [Sign-off run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47723215536)

## CAN bus receiver
The firmware catalogue includes a CAN receiver that fits in 64 instructions. It removes the extra bits inserted in the frame, checks the CRC and acknowledges a valid frame by driving the bus for one bit. The waveform shows the sender, the receiver and the resulting bus level in simulation.

[Receiver tests](../sw/pemu/scenarios_ext.py#L413-L436) · [Receiver program](../sw/programs/can_rx.pasm)

## VGA video
One engine generates the monitor timing and another reads a 64 × 32 picture from packet memory. Together they produce a 640 × 480 VGA signal. This frame was decoded from the RTL simulation. In the playground you can change the lettering and run it again.

[Video programs and tests](new-protocols.md#after-sign-off-video-music-and-midi) · [Frame checks](../sw/tests/test_vga.py)

## Record and replay
One engine records the gaps between edges, then another plays them back from the same memory. A version for a learning remote adds a 38 kHz carrier to a recorded infrared command. The simulation checks the replayed edge times and decodes the remote’s button press.

[Recording format and limits](new-protocols.md#record-and-replay-protocols-nobody-wrote) · [Replay tests](../sw/pemu/more/replay.py)

## Ethernet and a timed reply
The Ethernet transmitter makes a 10BASE-T signal on a pair of pins. A second program checks the start of an incoming frame and triggers a reply already in memory. In the documented simulations, the reply began 485 clocks after the matching frame’s last edge.

[Transmitter and receiver](ethernet.md) · [Trigger latency tests](../sw/pemu/more/ethtrigger.py)
