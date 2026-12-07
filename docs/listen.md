# Hear PEMU play

PEMU makes sound the same way it makes every other signal: short programs
drive pins with exact timing. Here its three engines play one song as a
band:

- **Chords** on engine 0: up to four notes at once, each on its own pin.
  They are true chords, never an arpeggio.
- **Melody, bass and a counter-melody** on engine 1: three lines at once.
- **Drums** on engine 2: a kick, a snare and a hat.
- **The mix:** ten pins, one resistor each, into one speaker.

**Who does what.** For the chords, the bass and the two melodies, the host
(the PC) works out every edge of every note: the pitch, the attack and
decay, and the vibrato. The chip plays those pin changes back, four at a
time, exact to the microsecond. The drums are made by the chip itself, from
one word per hit:

- the kick is a falling pitch;
- the snare and the hat are noise from the chip's CRC unit, with a
  fade-out.

The details, the measurements and what is not solved yet are on
[the band page](band.md).

**This recording is SIMULATION.** It was rendered from the simulated
chip's pin output: the reference model (`sw/pemu`) ran the real firmware
on the real data. No chip, FPGA or board was recorded, and v5 has not run
on a board yet. The renderer,
[`sw/board/midi2pemu.py`](../sw/board/midi2pemu.py), also checks that every
pin played exactly what it was given.

## Smooth Grooves

*Smooth Grooves* is an original composition of mine: 8 bars at 95 bpm,
about 20 s.

- **Chords:** an electric piano part, four notes at a time.
- **Melody:** the trumpet part.
- **Counter-melody:** the baritone sax part.
- **Bass:** the bass part.
- **Drums:** **transcribed by a script from a drum loop recording** into a
  kick, snare and hat pattern. The drum engine plays one sound at a time,
  so where a kick and a snare were struck together, it plays the kick.

<div class="listen">
<p><b>The band</b> (<i>v5, simulation</i>): rendered from the reference model's pins with the real <code>edges</code> and <code>drums</code> firmware, through the resistor mixer on the band page. Not played on a board.<br>
<audio id="sg-band" controls preload="none" src="media/audio/smooth-grooves-band.mp3"></audio></p>
</div>

![Which engine plays what in the band](figures/v5-band.svg)

## Play it yourself

To turn your own MIDI file into the band:

`python3 sw/board/midi2pemu.py --band song.mid --wav out.wav`

- **Channel 10** is the drum kit.
- **Separate files**, one per part, also work:
  `--chord-part`, `--bass-part`, `--drum-part`, `--melody-part` and
  `--counter-part`.
- **A drum recording** can be turned into a drum part with
  `sw/board/drums2midi.py`.
- **Output:** the converter prints how many words each engine needs, and
  with `--wav` it renders the preview from the model.

Live playback on a board is not ready yet: see
[the band page](band.md#can-a-real-host-keep-up).
