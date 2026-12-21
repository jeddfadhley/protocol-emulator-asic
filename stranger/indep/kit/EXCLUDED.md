# What is already taken

The protocols of this round must be new: none of the published protocols
below, and none of the mechanisms already used in this project's earlier
tests. A reviewer checks this and a near-copy is dropped.

## Published protocols already used (sigrok decoder names)

ac97, am230x, aud, avr_pdi, caliper, can, cec, cjtag, counter, dali, dcf77, dsi, em4100, em4305, flexray, graycode, guess_bitrate, i2c, i2s, ieee488, ir_irmp, ir_nec, ir_rc5, ir_rc6, ir_sirc, jitter, jtag, lfast, lpc, maple_bus, mcs48, mdio, microwire, miller, morse, numbers_and_state, onewire_link, ook, parallel, pjdl, ps2, pwm, qi, rc_encode, rgb_led_ws281x, sae_j1850_vpw, sda2506, sdcard_sd, sdq, seven_segment, signature, sle44xx, spdif, spi, st7735, stepper_motor, swd, swim, t55xx, tdm_audio, timing, tlc5620, uart, usb_power_delivery, usb_signalling, wiegand, xy2-100, z80.

## Briefs given to the inventors of earlier invented protocols

Thirty protocols were already invented for this project, one or two from
each brief below. You cannot see them. A new protocol may reuse known
building blocks, but it must not be the plain, obvious answer to one of
these briefs: bring a mechanism, or a combination of mechanisms, of your
own. The reviewer compares every new spec with the thirty old ones.

- new line code: a new way to put bits on ONE wire with the clock recoverable from the signal itself: a new rule for which levels and transitions mean 0 and 1 (not NRZ, NRZI, Manchester, biphase, Miller, AMI-style or 8b/10b in disguise)
- pulse position: symbols carried by WHERE a pulse falls inside a time slot (one or two wires), with more than two positions per slot
- pulse width alphabet: symbols carried by the DURATIONS of pulses and/or gaps, with an alphabet of three or more durations
- framing with stuffing: an unusual frame delimiter and a stuffing or escaping rule that keeps the delimiter out of the data (bit-, symbol- or run-level), on one or two wires
- odd check: frames protected by an unusual error check (a non-standard checksum, a weighted or position-dependent sum, an unusual CRC construction or bit order), carried on any simple signalling of your design
- clock and data, new clocking: two wires, a clock and a data line, with a clocking rule unlike SPI, I2C, I2S or a shift register (for example data valid on alternate edges, clock gaps or clock bursts that carry framing)
- clockless two-wire: two wires and no clock: each bit or symbol is marked by a change on one or both wires (delay-insensitive or transition-signalled), not Wiegand, not dual-rail return-to-zero as published
- parallel with strobe: three or four wires carrying data nibbles or symbols in parallel, with a strobe or timing rule that frames them
- run-length self-clocking: the receiver recovers the bits from the lengths of runs between transitions, under a run-length constraint of your design
- multi-wire state: the value is carried by WHICH of several wires changes, or by the sequence of wire states (one-hot, Gray-like or other state-machine signalling), on two to four wires
- announced rate: each message begins with a training or rate-announcing part from which the receiver learns the bit time; the rest of the message is at that rate, which can differ from message to message within a stated range
- time-slotted channels: one wire carries several logical channels in time slots, with a sync marker; a message is the content of one frame across the channels
- error-correcting on the wire: the wire carries a forward-error-correcting code of your design (beyond a single parity bit); the receiver must correct (or reject, as your spec says) damaged symbols
- gap semantics: the durations of the idle gaps between bursts carry meaning (field boundaries, field values or message types), not only the bursts themselves
- edge direction: meaning carried by the direction of edges (rising versus falling) and their spacing, on one or two wires, decodable without knowing the line's starting level
- prefix-code symbols: the bit stream is cut into variable-length symbols by a prefix-free code of your design (not Huffman tables of a known standard), each symbol with its own waveform
- ratio coding: values carried by the RATIO of two durations (so the coding works at any rate inside a wide range), not by absolute durations
- pulse counting: values carried by the NUMBER of pulses (or edges) in bursts, with bursts and fields separated by timing rules of your design

## Also taken

- A one-wire code where each symbol's length is one unit longer or shorter
  than the symbol before it (bits carried by the step up or down), with a
  snap back to the middle length at the limits.
- Plain UART-like start/stop framing with a parity or sum byte.
