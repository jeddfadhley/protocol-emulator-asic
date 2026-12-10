# Audio demo

Chronium's three engines play *Smooth Grooves* as a band: chords, melody, bass
and counter-melody, and drums, ten pins into one speaker. A simulation,
rendered from the chip model's pins.

<div class="listen" id="smooth-grooves">
<audio id="sg-band" controls preload="metadata" aria-label="Smooth Grooves" src="media/audio/smooth-grooves-band.mp3"></audio>
<div data-band="smooth-grooves" data-audio="sg-band"></div>
</div>

<script src="midi/band-smooth-grooves.js"></script>
<script src="midi/band-viz.js"></script>
<script>PemuBand.attachAll();</script>

The piano roll follows the recording: each note in the colour of its part,
on the pin and engine that plays it, and the drum hits the drum engine
plays (hollow: the hits it drops). The scope shows what the ten pins do at
the playhead. Both are drawn from the band's own plan
(`sw/board/band2viz.py`), the same one the recording was rendered from.

## How the band plays

![Which engine plays what in the band](figures/v5-band.svg)

Engine 0 plays up to four chord notes, engine 1 the melody, bass and
counter-melody, and engine 2 the drums: ten pins, one resistor each, into
one speaker. The host works out every edge of the pitched parts and the
chip plays them back on time; the drums come from the chip itself, one
word per hit, with noise from its CRC unit. *Smooth Grooves* is an
original composition by the project owner. Details and what is still
untested: [the band page](band.md).

**This recording is a simulation.** It was rendered from the simulated
chip's pin output: the reference model (`sw/pemu`) ran the real firmware
on the real data. No chip, FPGA or board was recorded. The renderer,
[`sw/board/midi2pemu.py`](../sw/board/midi2pemu.py), also checks that every
pin played exactly what it was given.
