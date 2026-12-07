# The PEMU band

Three engines play together: **chords** on engine 0, **bass and melody** on
engine 1 and **drums** on engine 2. It needs v5's three engines. This page
says what the chip does, what the host does, what we measured and what is
only simulated.

![The three engines of the band, what the host computes, and the ten pins that go to one speaker](figures/v5-band.svg)

**Everything audible here is SIMULATION.** The recording on
[Listen](listen.md) was rendered from the reference model's pin output
(`sw/pemu`, running the real firmware on the real data). No chip, FPGA or
board played it, and v5 has not run on a board yet.

## Who does what

**The chip does:**

- **Drums: all of the sound.** Engine 2 synthesises the drums itself
  from one 16-bit word per hit (which drum, and how long to wait). It makes
  the kick's falling pitch, and it makes the snare and hat noise with the
  CRC unit used as a random-number generator, including each sound's fade-out.
- **Chords, bass and melody: the timing only.** Engines 0 and 1 replay a list
  of pin changes at exact microsecond times, four pins per engine and all
  four at once. Each pin carries one note, so a chord is several notes
  sounding together, never an arpeggio.
- **Fetching its own data** from the packet RAM by DMA.

**The host computes:**

- **Every edge of every chord, bass and melody note.** The host is the PC,
  or the converter script.
- **The notes' pitch, envelope (attack and decay) and the melody's
  vibrato.** These are part of those edges. The firmware (`edges.pasm`,
  3 instructions) does not know what a note is.
- **Streaming those words** to the chip while the song plays, at about
  6.1 kB a second for the song on [Listen](listen.md).

In plain words: for the chords, bass and melody, the host is the
synthesiser and the chip is a precise player of the pin changes, four
voices at a time with timing exact to 1 µs. The drums are synthesised by
the chip.

## What each engine runs

| Engine | Program | What it plays | Pins |
|---|---|---|---|
| 0 | `edges` | the chord: up to 4 notes at once | 0-3 (`uio[0..3]`) |
| 1 | `edges` | melody (on two pins), bass and a counter-melody: three lines at once | 4 and 7 melody, 5 bass, 6 counter-melody (the bass again if there is none) |
| 2 | `drums` | kick, snare, hat | 8 kick, 9 noise (`uo_out[0]`, `uo_out[1]`, always driven) |

`edges` (3 instructions) works word by word:

- `[15:12]` are the levels of the 4 pins;
- `[11:0]` is X, and the stretch lasts X + 3 ticks;
- the pins hold their levels, so a voice is exactly its edge times.

`drums` takes 224 words: 4 pages of 64 words, one routine per page. Each word
is:

- `[15:14]` the kind (rest, kick, snare, hat);
- `[13:0]` a gap of that many 1,027-tick units before the hit.

The sounds:

- **Kick:** one pin, a square wave whose half period grows from 1,600 to
  7,936 ticks in steps of 400. That is 312 Hz down to 63 Hz in about
  147 ms: the fast pitch drop.
- **Snare and hat:** noise from the **CRC unit** used as a 16-bit LFSR
  (polynomial `0x8005`, stepped by `in null, 1`).
  - The pin follows the noise for w ticks of each sample and is low for the
    rest.
  - w shrinks every 15 samples, so the burst fades out (a decay envelope).
  - Snare: 124-tick samples, starting at w = 62, 132 ms long.
  - Hat: 48-tick samples, starting at w = 36, 35 ms long.
- A hit that arrives while the previous hit is still playing is dropped. The
  converter reports how many.

**The envelope is the pulse width.** A note starts at 10% and opens to a 50%
square wave within a few milliseconds, then narrows again. The loudness of
the note's fundamental goes as sin(π × width), so:

| Voice | Width, start to end | Decay |
|---|---|---|
| chord | 50% to 14% | about 8 dB over a second, like a plucked string |
| bass | 50% to 20% | about 5 dB |
| melody | 50% to 24% | about 4 dB, plus a 5.5 Hz vibrato 17.5 cents deep, from 160 ms into a note |

A narrower pulse is also brighter. The mixer's low-pass (below) keeps that
from turning into buzz. This is a coarse envelope. There is no real volume
control per pin: a pin is either high or low.

## Could the chip do more of it?

**Could the engines make the chord tones themselves?** We checked the
instruction set (docs/isa.md) and the answer is no.

- A tone needs a counter and a reload value per note. Each engine has
  `X` and `Y`, plus `ISR` and `OSR` as spare storage.
- `MOV` can invert, bit-reverse and add (`mov x, x + y`), but it has **no
  AND, OR or XOR between registers**. The only XOR is inside the CRC unit:
  a shift with a conditional XOR of the polynomial. That is what makes the
  drum noise.
- Memory is reachable only through the shared MAC unit (`mac.rd`), which one
  engine owns at a time.
- That is enough for one, at most two, self-running tones per engine. Four
  chord notes plus envelopes do not fit.

This is reasoning from the instruction set. We did not build the in-engine
version.

**What would fit:**

- An engine-made bass or melody tone (one word per note instead of two per
  cycle). This would cut the data rate a lot.
- An on-chip decay for that tone.

Neither is built.

## Measured on the reference model

The firmware numbers come from `sw/tests/test_band.py`, which fails if any
of them changes. The song numbers are the converter's output for *Smooth
Grooves*.

| What | Value |
|---|---|
| `edges`: instructions per word (one pin change for all 4 voices) | 3 |
| `edges`: shortest stretch | 3 ticks (3 µs at CLKDIV 49) |
| `edges`: longest stretch | 4,098 ticks (the host splits longer ones) |
| `drums`: instruction memory | 224 of 512 words |
| `drums`: time from a word to the next word | rest 5, kick 147,443, snare 131,939, hat 34,760 ticks (1 µs each) |
| Smooth Grooves, words sent | chord 25,384 + bass/melody/counter-melody 36,566 + drums 60, in 20.3 s |
| Smooth Grooves, data rate | about 6.1 kB a second on average, peaks of 9.3 kB a second (over 50 ms) |
| Pins against plan | every pin change of the chord and of the bass/melody lands exactly where planned, one constant tick late |

Every edge time is rounded to a whole microsecond, so a cycle is at most
2 µs off: 1.7 cents at 1 kHz, and less below it. The vibrato is on purpose.

## Can a real host keep up?

**Bandwidth: yes, on paper.**

- **Basys 3 bridge.** The 1 Mbaud serial line carries 100,000 bytes a
  second, and `RAM_DATA` takes a burst of words at 2 bytes each. 6.1 kB a
  second is about 6% of the line (9% at the peaks).
- **Tiny Tapeout demo board.** The RP2040's bit-banged MicroPython SPI
  manages only a few kB a second. That is **not enough**. The RP2040's PIO
  or hardware SPI would be, but that is untested.

**Latency: not solved yet.** This is the weak point.

- The model streams each engine's words through two 128-word halves of the
  packet RAM.
- When a half runs out, the host must point the DMA channel at the other
  half before the engine's 4-word FIFO empties. At the densest moment of
  Smooth Grooves that is **0.3 ms** for the bass/melody engine and 0.5 ms
  for the chord engine.
- The model's host checks every 40 µs, so the preview never misses.
- A PC behind a USB serial adapter cannot promise 0.3 ms. Every DMA status
  read is a round trip of a millisecond or more, so **live playback over
  the Basys 3 link would glitch**.
- An RP2040 running a tight C or PIO loop probably could keep up.
- The fix is a ring buffer, as the sound card uses (DMA count 255). The host
  then only has to stay ahead, which gives tens of milliseconds of slack.
  The catch: the v5 ring spans the whole 1,024-word RAM, so only one engine
  can stream that way. Two streamed engines would need a different layout.
  This is not built.

## Wiring (not tried on a board)

Ten pins, one resistor each, all joined at the far end. From the join:

- a **33 nF** capacitor goes to ground;
- the join goes on to a high-impedance amplifier input or a powered speaker
  (see docs/fpga.md for the speaker).

The resistors set the balance, and the preview uses exactly these values:

| Pins | Resistor | Why |
|---|---|---|
| melody 4 and 7 | 10 kΩ each | the loudest voice |
| bass 5 | 6.8 kΩ | just under the melody |
| counter-melody 6 | 12 kΩ | under the melody, so the two lines do not compete |
| chord 0-3 | 20 kΩ each | the four notes together sit about 6 dB under the melody, so a full chord does not drown the tune |
| kick 8 | 4.7 kΩ | the drums are one pin each, so they need lower resistors to be heard |
| noise 9 | 3.9 kΩ | as for the kick |

The ten resistors in parallel are 909 Ω. With the 33 nF that is a 5.3 kHz
low-pass, which takes the edge off the square waves.

We chose these levels from the render. With equal resistors (the first
version), the melody, the bass and the whole chord came out equally loud,
and the kick and the noise came out 8 and 15 dB under them.

## The MIDI converter

To convert one MIDI file:

`sw/board/midi2pemu.py --band song.mid [--wav out.wav]`

- **General MIDI channel 10 is the drum kit.**
  - Kick: notes 35 and 36.
  - Snare: notes 37, 38, 39 and 40.
  - Hat: notes 42, 44 and 46, and the cymbals 49, 51-53, 55, 57 and 59.
  - Other drum notes are ignored.
- **Three or more tracks.** The lowest track (by average pitch) is the bass,
  the highest is the melody, and all the others make the chord.
- **Two tracks.** Those two are the bass and the melody, and the chord is
  made of both.
- **One track.** The notes are split by pitch. At each moment the highest
  note is the melody, the lowest is the bass, and the chord is all the
  sounding notes (the most important four when there are more).
- **A file with only drums** plays only the drums.

To convert separate files, one per part:

`--band --chord-part chords.mid --bass-part bass.mid --drum-part drums.mid [--melody-part melody.mid] [--counter-part counter.mid]`

- The files should come from one project. Bar 1 is the bar of the first
  note of any pitched part, so a part that comes in late stays in place.
  The drums file starts at the bar of its own first hit.
- Notes are rounded to 64th notes (`--grid 16`), so a hand-played line
  keeps its feel.
- The bass, melody and counter-melody are single lines. When a player's
  notes overlap (legato), a new note cuts the one before it, as on a
  one-note synthesiser.
- Every note of the drums file is a drum (GM numbers, any channel).
- Without a melody file, the chords' top note is also the melody on
  engine 1.

**Drums from a recording.** `sw/board/drums2midi.py loop.wav --out drums.mid
--tempo 95 --repeat 2` turns a drum loop (audio) into such a drums file.

1. It finds the hits.
2. It sorts each hit into kick, snare or hat by its spectrum. A hit whose
   crack sounds like a snare and whose body like a kick is written as both.
3. It works out the loop's tempo and rounds the hits to 16th notes.
4. It writes the pattern at the song's tempo, as many times as asked.

Only the pattern is kept, not the recording's sound or its exact timing.

For every input:

- **Simultaneous notes are always true chords** on their own pins. A note
  that goes on keeps its pin.
- **Drums.** A file with no drums gets a plain backbeat of ours
  (`--drums pattern`: kick on 1 and 3, snare on 2 and 4, off-beat hats).
  Use `--drums none` for no drums.
- **Output.** Without `--wav`, the converter prints the word counts and the
  data rate. With it, the converter runs the model, writes the preview
  through the mixer above and checks the pins against the plan.

## The song: Smooth Grooves

*Smooth Grooves* is an original composition of mine: 8 bars at 95 bpm,
about 20 s. The files are in `sw/board/songs/smooth-grooves-band/`.

| Part | From | Engine and pins | Notes |
|---|---|---|---|
| chords | the chords file (electric piano) | 0, pins 0-3 | 32 notes, four at a time; none dropped |
| melody | the trumpet file | 1, pins 4 and 7 | 32 notes; overlapping notes are cut where the next one starts |
| counter-melody | the baritone sax file | 1, pin 6 | 29 notes; cut the same way |
| bass | the bass file | 1, pin 5 | 40 notes; none dropped |
| drums | **transcribed from a drum loop recording** by `drums2midi.py` | 2, pins 8 and 9 | see below |

**The drums.** The loop is 4 bars long. It turns out to be at 95 bpm, the
song's tempo, so it fits the grid to within 2% of a 16th note.

- The transcription found 30 hits per loop: 19 kicks, 10 snares and
  8 hats.
- On 7 of the hits, a kick and a snare are struck together.
- The loop plays twice: 74 hits.
- The drum engine plays one sound at a time, and the kick wins. So the
  14 snares under a kick are dropped. The engine plays 38 kicks, 6 snares
  and 16 hats.
- The transcribed part is `drums.mid`. The recording itself is not
  published.
