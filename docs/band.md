# The PEMU band

Three engines play together: **chords** on engine 0, **bass and melody** on
engine 1 and **drums** on engine 2. It needs v5 (three engines). This page
says what each engine does, what we measured, and what is simulated.

![The three engines of the band and the ten pins that go to one speaker](figures/v5-band.svg)

**Everything audible here is SIMULATION.** The recording on
[Listen](listen.md) was rendered from the reference model's pin output
(`sw/pemu`, running the real firmware on the real data); no chip, FPGA or
board played it. v5 has not run on the board yet.

## In plain English

- **No arpeggio.** A chord is several notes at once, each on its own pin,
  and the pins are mixed by equal resistors (wiring below). Nothing
  swaps notes quickly.
- Each engine runs a **tiny program that plays a list of words**. The list for
  the chord and for the bass and melody is worked out by the host (the PC,
  or the converter script) and sent to the chip's packet RAM; the chip then
  plays it with exact timing. The drums need almost no data: one word a hit.
- The **volume envelope** is the pulse width: a note starts narrow, opens to
  a full 50% square wave within a few milliseconds (attack) and then narrows
  again (decay). A narrow pulse is quieter. The melody also gets a gentle
  **vibrato** (5.5 Hz, 17.5 cents deep, starting 160 ms into a note). Both are
  worked out by the host and are part of the words; the firmware does not
  need to know about them.

## What each engine runs

| Engine | Program | What it plays | Pins |
|---|---|---|---|
| 0 | `edges` | the chord: up to 4 notes at once | 0-3 (`uio[0..3]`) |
| 1 | `edges` | melody and bass, each on two pins (louder) | 4 and 6 melody, 5 and 7 bass |
| 2 | `drums` | kick, snare, hat | 8 kick, 9 noise (`uo_out[0]`, `uo_out[1]`, always driven) |

`edges` (3 instructions): each word is `[15:12]` the levels of 4 pins and
`[11:0]` X, the stretch lasts X + 3 ticks. The pins hold their levels, so a
voice is exactly its edge times. `drums` (224 words, 4 pages of 64 words, one
routine per page): each word is `[15:14]` kind (rest, kick, snare, hat) and
`[13:0]` a gap of that many 1,027-tick units before the hit.

- **Kick:** one pin, a square wave whose half period grows from 1,600 to
  7,936 ticks in steps of 400 (312 Hz down to 63 Hz, about 147 ms): the fast
  pitch drop.
- **Snare and hat:** noise from the **CRC unit** used as a 16-bit LFSR
  (polynomial `0x8005`, stepped by `in null, 1`). The pin follows the noise
  for w ticks of each sample and is low for the rest, and w shrinks every 15
  samples, so the burst fades out (a decay envelope). Snare: 124-tick samples
  starting at w = 62, 132 ms. Hat: 48-tick samples starting at w = 36, 35 ms.
- A hit that arrives while the previous hit is still playing is dropped; the
  converter reports how many.

## Measured on the reference model

These numbers are from `sw/tests/test_band.py`, which fails if any changes.

| What | Value |
|---|---|
| `edges`: instructions per word (one pin change for all voices) | 3 |
| `edges`: shortest stretch | 3 ticks (3 us at CLKDIV 49), so one engine can change its pins every 3 us |
| `edges`: longest stretch | 4,098 ticks (the host splits longer ones) |
| `drums`: instruction memory | 224 of 512 words |
| `drums`: time from a word to the next word | rest 5, kick 147,443, snare 131,939, hat 34,760 ticks (1 us each) |
| `drums`: gap unit | 1,027 ticks |
| Gut Genug, words sent | chord 28,944 + bass/melody 17,965 + drums 64, in 15.8 s |
| Gut Genug, data rate to stream | about 5.9 kB a second (3.7 + 2.3) |
| Pins against plan | every pin change of the chord and of the bass/melody lands exactly where planned, one constant tick late (checked in the test) |

**Why the host merges the voices, and the numbers that decided it.** Software
voices *inside* an engine would need, for each note, a counter and a reload
value. An engine has seven 16-bit places to keep things (`X`, `Y`, `ISR`,
`OSR`, the two halves of the CRC, and `TIME`, which cannot be written), no
memory it can address except through the shared MAC, and no AND or XOR. That
leaves room for about two voices per engine, not four, and none for an
envelope. So the engines are pin players; the voices are mixed into the
stretches by the host. The sound-card route (`dac.pasm`) mixes everything
into one pin but needs 97,656 bytes a second; the edge words need about 6.
(This is reasoning from the instruction set, not a measurement: we did not
build the in-engine version.)

**Rounding.** Every edge time is rounded to a whole microsecond, so a cycle
is at most 2 us off: 1.7 cents at 1 kHz (less below it). Vibrato is on purpose.

**Streaming.** The chord and the melody words go through two 128-word halves
of the packet RAM per engine, the host re-arming the DMA channel when it runs
out and topping the other half up (`band.play`). The model's host polls every
40 clocks; the FIFO holds 4 words, which at the densest moment of Gut Genug is
well over 40 us. The Basys 3's 100,000 bytes a second link (docs/fpga.md) is
far above the 5.9 kB. The demo board's bit-banged link manages a few kB a
second, so there it is on the edge: untested.

## Wiring (not tried on a board)

Ten pins, one resistor each, all joined at the far end; that join goes to the
amplifier or powered speaker (see docs/fpga.md for the speaker and the
two-voice wiring, which this extends). Equal resistors mix the pins as the
preview does: every pin counts the same, so the bass and melody (two pins each)
are twice as loud as one chord note.

## The MIDI converter

`sw/board/midi2pemu.py --band song.mid [--wav out.wav]` maps a MIDI file onto
the band:

- **General MIDI channel 10 is the drum kit.** Notes 35 and 36 are the kick;
  37, 38, 39 and 40 the snare; 42, 44, 46 and the cymbals 49, 51-53, 55, 57,
  59 the hat. Other drum notes are ignored.
- With **three or more tracks** the lowest track (by average pitch) is the
  bass, the highest is the melody and all the others make the chord. With
  **two**, those two, and the chord is made of both. With **one track** (as
  in the Gut Genug export) it is split by pitch: at each moment the highest
  note is the melody, the lowest the bass, and the chord is all the sounding
  notes (the most important four when there are more).
- **Simultaneous notes are always true chords** on their own pins. A note that
  goes on keeps its pin.
- A file with no channel 10 gets a plain backbeat of ours (`--drums pattern`:
  kick on 1 and 3, snare on 2 and 4, off-beat hats); `--drums none` for none.
- Without `--wav` it prints the word counts and the data rate; with it, it
  runs the model and writes the preview, checking the pins against the plan.
  `--render GUT_GENUG --band` does the same for a song in `sw/pemu/songs.py`.

The older modes (`--voices`, `--dac`, `--reference`, `--module`) are
unchanged. The in-browser [MIDI page](midi/index.html) is also unchanged: it
shows the one-pin-per-voice and sound-card modes and does not use the band's
words.

Gut Genug has no drums, so its band version uses our backbeat. The tune is
ours; the preview is `docs/media/audio/gut-genug-band.mp3`.
