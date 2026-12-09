# Hear PEMU play

PEMU's three engines play *Smooth Grooves* as a band: chords, melody, bass
and counter-melody, and drums, ten pins into one speaker. A simulation,
rendered from the chip model's pins.

<div class="listen">
<audio id="sg-band" controls preload="none" data-title="Smooth Grooves" src="media/audio/smooth-grooves-band.mp3"></audio>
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

PEMU makes sound the same way it makes every other signal: short programs
drive pins with exact timing.

- **Chords** on engine 0: up to four notes at once, each on its own pin.
  They are true chords, never an arpeggio.
- **Melody, bass and a counter-melody** on engine 1: three lines at once.
- **Drums** on engine 2: a kick, a snare, a hat, and a kick and snare together.
- **The mix:** ten pins, one resistor each, into one speaker.

![Which engine plays what in the band](figures/v5-band.svg)

**Who does what.** For the chords, the bass and the two melodies, the host
(the PC) works out every edge of every note: the pitch, the attack and
decay, and the vibrato. The chip plays those pin changes back, four at a
time, exact to the microsecond. The drums are made by the chip itself, from
one word per hit:

- the kick is a tone with a falling pitch, a fade and a click;
- the snare is a short tone body plus noise from the chip's CRC unit;
- the hat is noise;
- every fade is computed on the chip's multiply-accumulate unit, and the
  volume of a 1-bit pin comes from pulse width at 29 kHz.

The details, the measurements and what is still untested are on
[the band page](band.md).

**This recording is SIMULATION.** It was rendered from the simulated
chip's pin output: the reference model (`sw/pemu`) ran the real firmware
on the real data. No chip, FPGA or board was recorded, and v5 has not run
on a board yet. The renderer,
[`sw/board/midi2pemu.py`](../sw/board/midi2pemu.py), also checks that every
pin played exactly what it was given.

## The song

*Smooth Grooves* is an original composition of mine: 8 bars at 95 bpm,
about 20 s.

- **Chords:** an electric piano part, four notes at a time.
- **Melody:** the trumpet part.
- **Counter-melody:** the baritone sax part.
- **Bass:** the bass part.
- **Drums:** **transcribed by a script from a drum loop recording** into a
  kick, snare and hat pattern. Where a kick and a snare were struck
  together, the drum engine plays its kick + snare sound.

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

Live playback over the Basys 3 link should now keep up: in the model, a
host that acts only every 2 ms, up to 3 ms late, still plays every pin
change on time. It has not been tried on a board yet: see
[the band page](band.md#can-a-real-host-keep-up).
