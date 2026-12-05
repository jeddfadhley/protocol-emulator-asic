# Hear PEMU play

PEMU makes sound the same way it makes every other signal: a short
program toggles a pin with exact timing. The `tone` program turns one word
into one square-wave note, and the `conductor` program on the other engine
steps through the song in the packet RAM, so the chip plays a tune with no
help from the host. With the host sending the notes, each engine can be a
separate voice.

**Every recording on this page is SIMULATION.** Each one was rendered
from the simulated chip's pin output: the reference model (`sw/pemu`) ran
the real programs on the real note words, and the pins were mixed and
turned into audio. No chip or FPGA was recorded. The renders are made by
[`sw/board/midi2pemu.py`](../sw/board/midi2pemu.py), which also checks that
each pin played exactly the notes it was given.

## Gut Genug

*Gut Genug*, an original composition of mine, bars 1–16 (the exported
file holds 8 bars of music; 122 bpm, up to 4 notes at once).

<div class="listen">
<p><b>v5, three voices</b> (<i>planned</i>: needs v5's third engine): melody, chord note and bass, each on its own pin. Where a chord has four notes, a note that doubles another an octave away is left out.<br>
<audio controls preload="none" src="media/audio/gut-genug-v5-3voice.mp3"></audio></p>
</div>

## Ode to Joy

The music box demo that ships with PEMU (Beethoven, public domain), played
by the chip on its own: v4, one voice, from the packet RAM.

<div class="listen">
<p><audio controls preload="none" src="media/audio/ode-to-joy-v4-musicbox.mp3"></audio></p>
</div>

## Play it yourself

**In your browser:** [MIDI to PEMU](midi/index.html) turns any MIDI file
into PEMU's note words with the same rules, and plays it the way the pins
would (your file stays on your computer).


On the Basys 3 FPGA board (see [the FPGA page](fpga.md#pictures-music-and-midi)):
`python3 -m pemu.fpga music --song gut-genug` plays the music
box on Pmod JA10, and `--voices 2` adds the second voice on JA9 (each pin
through a 1 kΩ resistor to the speaker or amplifier input). On the Tiny
Tapeout demo board, `Pemu.music("GUT_GENUG")` and `Pemu.music2("GUT_GENUG")`
do the same from MicroPython.

How the notes are shared out: the highest note is always the melody, on
voice 0. With two voices, the rest of the chord is arpeggiated on voice 1.
With three, voices 1 and 2 take one chord note each; if a chord has more
notes than that, a note that doubles another an octave away is dropped, and
anything still left over is arpeggiated on the last voice.
