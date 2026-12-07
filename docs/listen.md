# Hear PEMU play

**[MIDI to PEMU →](midi/index.html)** Drop in any MIDI file and hear it
the way PEMU's pins would play it, with a piano roll of which voice plays
which note and a scope on the pins (it runs in your browser; the file stays
on your computer).

PEMU makes sound the same way it makes every other signal: a short program
drives a pin with exact timing. Each song below is played two ways:

- **Three voices**: three engines each run `tone`, which turns one word
  into one square-wave note on its own pin. Each voice holds one steady
  note (no arpeggio): the melody, the bass, and the chord's most important
  other note. Notes that do not get a voice are left out (hollow in the
  piano roll). Three engines need v5; today's chip (v4) has two.
- **Sound card**: the host mixes *every* note (softer waveforms with
  envelopes, at their exact times), turns the mix into a stream of single
  bits, and `dac.pasm` puts one bit on pin 7 every 1.28 µs (781,250 a
  second). A resistor and a capacitor after the pin turn the bits back
  into sound. This runs on v4 as it is.

- **The band** (v5, three engines): chords on engine 0, bass and melody on
  engine 1, drums on engine 2, ten pins mixed by equal resistors. Several
  notes sound at once, each on its own pin; nothing is an arpeggio. How it
  works and what we measured: [the band](band.md).

**Every recording on this page is SIMULATION.** Each one was rendered
from the simulated chip's pin output: the reference model (`sw/pemu`) ran
the real programs on the real data, and the pins were turned into audio
(the sound card's through the RC filter, 1 kΩ and 10 nF). No chip or FPGA
was recorded. The renders are made by
[`sw/board/midi2pemu.py`](../sw/board/midi2pemu.py), which also checks that
each pin played exactly what it was given; the tests check that the sound
card's pin is its stream, bit for bit.

<div class="listen">
<p><b>Can the host keep up with the sound card?</b> It needs 97,656 bytes a second. The Basys 3's link (a 1 Mbaud serial line, 100,000 bytes a second) can carry it in real time, with 2% to spare: worked out and simulated, not yet run on the board. The Tiny Tapeout demo board's link, bit-banged from MicroPython, manages only a few kB/s, so there the sound card cannot play in real time (with the RP2040's hardware SPI it could, but that is untested).</p>
</div>

## The band: Gut Genug

*Gut Genug* again, now as a full band: up to four chord notes at once,
the bass and the melody, and a kick, snare and hat (a plain backbeat of
ours; the tune has no drums of its own). Notes have a pulse-width
attack and decay, and the melody a vibrato.

<div class="listen">
<p><b>Three engines</b> (<i>v5, planned, simulation</i>): rendered from the reference model's pins with the real `edges` and `drums` firmware; 10 pins mixed through equal resistors, as for the other previews. Not played on a board.<br>
<audio id="gg-band" controls preload="none" src="media/audio/gut-genug-band.mp3"></audio></p>
</div>

![Which engine plays what in the band](figures/v5-band.svg)

## Smooth Grooves

*Smooth Grooves*, an original composition of mine: 8 bars at 95 bpm,
about 20 s, played by hand, up to 6 notes at once.

<div class="listen">
<p><b>Three voices</b> (<i>v5, planned</i>): melody, bass and one inner voice, each holding one note; the rest of each chord is left out.<br>
<audio id="sg-v5" controls preload="none" src="media/audio/smooth-grooves-v5-3voice.mp3"></audio></p>
<div data-song="smooth-grooves" data-mode="voices" data-voices="3" data-audio="sg-v5"></div>
<p><b>Sound card</b> (v4, <code>dac.pasm</code>): every note, as played. Live, the Basys 3 can stream it in real time; the demo board's bit-banged link cannot.<br>
<audio id="sg-dac" controls preload="none" src="media/audio/smooth-grooves-dac.mp3"></audio></p>
<div data-song="smooth-grooves" data-mode="dac" data-audio="sg-dac" data-offset="0.05"></div>
</div>

## Gut Genug

*Gut Genug*, an original composition of mine: the whole 8-bar tune, 122
bpm, up to 4 notes at once.

<div class="listen">
<p><b>Three voices</b> (<i>v5, planned</i>): melody, bass and one inner voice, each holding one note.<br>
<audio id="gg-v5" controls preload="none" src="media/audio/gut-genug-v5-3voice-noarp.mp3"></audio></p>
<div data-song="gut-genug" data-mode="voices" data-voices="3" data-audio="gg-v5"></div>
<p><b>Sound card</b> (v4, <code>dac.pasm</code>): every note. Live, the Basys 3 can stream it in real time; the demo board's bit-banged link cannot.<br>
<audio id="gg-dac" controls preload="none" src="media/audio/gut-genug-dac.mp3"></audio></p>
<div data-song="gut-genug" data-mode="dac" data-audio="gg-dac" data-offset="0.05"></div>
</div>

## Ode to Joy

Beethoven (public domain), in our own three-part arrangement: the tune,
a bass and an inner voice, one chord every half bar.

<div class="listen">
<p><b>Three voices</b> (<i>v5, planned</i>).<br>
<audio id="ode-v5" controls preload="none" src="media/audio/ode-to-joy-v5-3voice.mp3"></audio></p>
<div data-song="ode-to-joy-3" data-mode="voices" data-voices="3" data-audio="ode-v5"></div>
<p><b>Sound card</b> (v4, <code>dac.pasm</code>). Live, the Basys 3 can stream it in real time; the demo board's bit-banged link cannot.<br>
<audio id="ode-dac" controls preload="none" src="media/audio/ode-to-joy-dac.mp3"></audio></p>
<div data-song="ode-to-joy-3" data-mode="dac" data-audio="ode-dac" data-offset="0.05"></div>
<p><b>The chip alone</b> (v4, one voice): the music box demo that ships with PEMU. The tune comes from the packet RAM and the chip plays it with no help from the host.<br>
<audio controls preload="none" src="media/audio/ode-to-joy-v4-musicbox.mp3"></audio></p>
</div>

<script src="midi/midi2pemu.js"></script>
<script src="midi/songs.js"></script>
<script src="midi/viz.js"></script>
<script>PemuViz.attachAll();</script>

## Play it yourself

On the Basys 3 FPGA board (see [the FPGA page](fpga.md#pictures-music-and-midi)):
`python3 -m pemu.fpga dac --song smooth-grooves` streams the sound card to
Pmod JA10 (through the RC filter on that page), `python3 -m pemu.fpga music
--song gut-genug` plays the music box on JA10, and `--voices 2` adds the
bass on JA9 (each pin through a 1 kΩ resistor to the speaker or amplifier
input). On the Tiny Tapeout demo board, `Pemu.music("GUT_GENUG")` and
`Pemu.music2("SMOOTH_GROOVES")` do the same from MicroPython.

How the notes are shared out between voices: the highest note is the
melody (voice 0) and the lowest the bass (voice 1). A third voice takes the
chord's most important other note: its 3rd or 7th, then a colour note (9th,
11th, 6th), then the root, then the 5th, and last a note that doubles one
already playing an octave away. Between equally important notes, the one
nearest to what the voice played before wins, so the inner voice moves by
small steps. With `--arp`, the left-out notes are arpeggiated on the last
voice instead (the 8-bit way, which buzzes at its switching rate).

How the sound card works: the mix goes through a 4th-order sigma-delta
modulator, which pushes the rounding noise of using a single bit up to
hundreds of kHz, where the RC filter (and the ear) removes it; within 20 Hz
to 10 kHz the filtered pin is about 64 dB cleaner than the music (about as
good as 10-bit audio). PWM would carry the same number of bytes a second;
sigma-delta was chosen because it is one instruction, so the pin is the
stream bit for bit, and it has no strong whistle at a PWM carrier
frequency. The details are in [`sw/pemu/dac.py`](../sw/pemu/dac.py).
