# More firmware

Short entries for firmware that is not one of the front-page demos, and the layout renders. Each links to its programs and tests.

## 3D layout renders
Power straps, lit pink to amber, cross the tile above the cyan, pink and purple signal wiring. The four lavender blocks are the SRAM macros: three engine instruction memories along the lower edge and the taller packet RAM at the lower right. All three views were rendered from the signed-off GDS, with layer heights exaggerated.

[Layout notes](v5-layout-notes.md) · [Sign-off run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918)

## CAN bus receiver
The firmware catalogue includes a CAN receiver that fits in 42 instructions (`can_rx_line`, using the line decoder; `can_rx` is 64 without it). It removes the extra bits inserted in the frame, checks the CRC and acknowledges a valid frame by driving the bus for one bit.

[Receiver tests](../sw/pemu/scenarios_ext.py#L413-L436) · [Receiver program](../sw/programs/can_rx.pasm)

## VGA video
Three engines make a 640 × 480 VGA signal with 64 colours. Engine 0 makes the sync pulses, engine 1 draws the sky, sun and road from packet memory, and engine 2 draws the car. The playground has a two-engine version you can edit and run.

[Video programs and tests](new-protocols.md#after-sign-off-video-music-and-midi) · [Frame checks](../sw/tests/test_vga.py)

## Record and replay
One engine records the gaps between edges, then another plays them back from the same memory. A version for a learning remote adds a 38 kHz carrier to a recorded infrared command. The simulation checks the replayed edge times and decodes the remote’s button press.

[Recording format and limits](new-protocols.md#record-and-replay-protocols-nobody-wrote) · [Replay tests](../sw/pemu/more/replay.py)

## Ethernet and a timed reply
The Ethernet transmitter makes a 10BASE-T signal on a pair of pins. A second program checks the start of an incoming frame and triggers a reply already in memory. In the documented simulations, the reply began 485 clocks after the matching frame’s last edge.

[Transmitter and receiver](ethernet.md) · [Trigger latency tests](../sw/pemu/more/ethtrigger.py)

## USB low-speed device
A USB 1.1 low-speed device on two general pins, with no USB hardware: one engine matches tokens, checks CRCs and answers ACK, NAK, STALL or data within the turnaround window. In simulation every reply starts 117 clocks after the host's end of packet, and sigrok's USB decoders check the traffic. It has not yet been tried with a real host.

[Design and test results](usb-device.md) · [Device program](../sw/programs/usb_ls_dev.pasm)
