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

*Gut Genug — original tune by the PEMU designer, bars 1–16* (the exported
file holds 8 bars of music; 122 bpm, up to 4 notes at once).

<div class="listen">
<p><b>v4 music box</b> (one voice, the chip on its own): the melody only. One voice plays one note at a time, and 127 notes fit in the packet RAM: the melody is 64, but with the chords woven in it would need 256.<br>
<audio controls preload="none" src="media/audio/gut-genug-v4-musicbox.mp3"></audio></p>
<p><b>v4, two voices</b> (the host sends the notes): the melody on one pin; the chord's other notes on a second pin as a fast arpeggio, taking turns every 20 ms, the trick 8-bit game consoles used.<br>
<audio controls preload="none" src="media/audio/gut-genug-v4-2voice.mp3"></audio></p>
<p><b>v5, three voices</b> (<i>planned</i>: needs v5's third engine): melody, chord note and bass on their own pins. Where a chord has four notes, a note that doubles another an octave away is left out.<br>
<audio controls preload="none" src="media/audio/gut-genug-v5-3voice.mp3"></audio></p>
<p><b>The original notes</b>, as ideal square waves (not PEMU), for comparison.<br>
<audio controls preload="none" src="media/audio/gut-genug-reference.mp3"></audio></p>
</div>

## Levels

*Levels — original tune by the PEMU designer* (4 bars; 128 bpm, up to 3
notes at once). Its bass goes down to F2 (87 Hz), below `tone`'s lowest
note at 1 µs ticks, so these play at 2 µs ticks (CLKDIV 99).

<div class="listen">
<p><b>v4 music box</b> (one voice, the chip on its own): the melody interleaved with the chord notes in 32nd notes (melody, bass, melody, middle...). This song is short enough that the whole thing fits: 121 words of the packet RAM's 128.<br>
<audio controls preload="none" src="media/audio/levels-v4-musicbox.mp3"></audio></p>
<p><b>v4, two voices</b> (the host sends the notes): the melody on one pin, the other two notes as a fast arpeggio on a second pin.<br>
<audio controls preload="none" src="media/audio/levels-v4-2voice.mp3"></audio></p>
<p><b>v5, three voices</b> (<i>planned</i>: needs v5's third engine): every note exactly, one voice each, no arpeggio.<br>
<audio controls preload="none" src="media/audio/levels-v5-3voice.mp3"></audio></p>
<p><b>The original notes</b>, as ideal square waves (not PEMU), for comparison.<br>
<audio controls preload="none" src="media/audio/levels-reference.mp3"></audio></p>
</div>

## Ode to Joy

The music box demo that ships with PEMU (Beethoven, public domain), played
the same way: v4, one voice, from the packet RAM.

<div class="listen">
<p><audio controls preload="none" src="media/audio/ode-to-joy-v4-musicbox.mp3"></audio></p>
</div>

## Play it yourself

**In your browser:** [MIDI to PEMU](midi/index.html) turns any MIDI file
into PEMU's note words with the same rules, and plays it the way the pins
would (your file stays on your computer).


On the Basys 3 FPGA board (see [the FPGA page](fpga.md#pictures-music-and-midi)):
`python3 -m pemu.fpga music --song gut-genug` (or `levels`) plays the music
box on Pmod JA10, and `--voices 2` adds the second voice on JA9 (each pin
through a 1 kΩ resistor to the speaker or amplifier input). On the Tiny
Tapeout demo board, `Pemu.music("LEVELS")` and `Pemu.music2("GUT_GENUG")`
do the same from MicroPython.

How the notes are shared out: the highest note is always the melody, on
voice 0. With two voices, the rest of the chord is arpeggiated on voice 1.
With three, voices 1 and 2 take one chord note each; if a chord has more
notes than that, a note that doubles another an octave away is dropped, and
anything still left over is arpeggiated on the last voice.
