"""Songs for PEMU's music demos, as chords on a grid of steps.

Made from MIDI files by sw/board/midi2pemu.py --module; played by
sw/pemu/arrange.py (the music box's melody, or several host-driven voices).
"""

# "Gut Genug": an original composition of mine. Bars 1-16 of my
# Logic export (sw/board/songs/gut-genug.mid), which holds 8 bars of notes.
# 122 bpm, 4/4, C major, up to 4 notes at once; steps are 16th notes.
# python3 sw/board/midi2pemu.py sw/board/songs/gut-genug.mid --bars 1-16 \
#     --module GUT_GENUG --title "Gut Genug"
GUT_GENUG = {
    "title": 'Gut Genug',
    "bpm": 122,
    "steps_per_beat": 4,
    "tick_us": 1,     # tone's tick: CLKDIV 49
    # (start step, length in steps, MIDI notes); from gut-genug.mid
    "chords": [
        (0, 2, (48, 55, 60, 64)),
        (2, 2, (48, 55, 60, 64)),
        (4, 2, (48, 55, 60, 64)),
        (6, 2, (48, 55, 60, 64)),
        (8, 2, (48, 55, 60, 71)),
        (10, 2, (48, 55, 60, 71)),
        (12, 2, (48, 55, 60, 64)),
        (14, 2, (48, 55, 60, 64)),
        (16, 2, (50, 57, 62, 66)),
        (18, 2, (50, 57, 62, 66)),
        (20, 2, (50, 57, 62, 66)),
        (22, 2, (50, 57, 62, 66)),
        (24, 2, (50, 57, 62, 69)),
        (26, 2, (50, 57, 62, 69)),
        (28, 2, (50, 57, 62, 71)),
        (30, 2, (50, 57, 62, 71)),
        (32, 2, (52, 59, 67)),
        (34, 2, (52, 59, 67)),
        (36, 2, (52, 59, 67)),
        (38, 2, (52, 59, 67)),
        (40, 2, (52, 59, 69)),
        (42, 2, (52, 59, 69)),
        (44, 2, (52, 59, 67)),
        (46, 2, (52, 59, 67)),
        (48, 2, (55, 62, 71)),
        (50, 2, (55, 62, 71)),
        (52, 2, (55, 62, 71)),
        (54, 2, (55, 62, 71)),
        (56, 2, (55, 62, 69)),
        (58, 2, (55, 62, 69)),
        (60, 2, (55, 62, 67)),
        (62, 2, (55, 62, 67)),
        (64, 2, (48, 55, 60, 64)),
        (66, 2, (48, 55, 60, 64)),
        (68, 2, (48, 55, 60, 64)),
        (70, 2, (48, 55, 60, 64)),
        (72, 2, (48, 55, 60, 71)),
        (74, 2, (48, 55, 60, 71)),
        (76, 2, (48, 55, 60, 64)),
        (78, 2, (48, 55, 60, 64)),
        (80, 2, (50, 57, 62, 66)),
        (82, 2, (50, 57, 62, 66)),
        (84, 2, (50, 57, 62, 66)),
        (86, 2, (50, 57, 62, 66)),
        (88, 2, (50, 57, 62, 69)),
        (90, 2, (50, 57, 62, 69)),
        (92, 2, (50, 57, 62, 71)),
        (94, 2, (50, 57, 62, 71)),
        (96, 2, (52, 59, 67)),
        (98, 2, (52, 59, 67)),
        (100, 2, (52, 59, 67)),
        (102, 2, (52, 59, 67)),
        (104, 2, (52, 59, 66)),
        (106, 2, (52, 59, 66)),
        (108, 2, (52, 59, 67)),
        (110, 2, (52, 59, 67)),
        (112, 2, (55, 62, 71)),
        (114, 2, (55, 62, 71)),
        (116, 2, (55, 62, 71)),
        (118, 2, (55, 62, 71)),
        (120, 2, (55, 62, 69, 74)),
        (122, 2, (55, 62, 69, 72)),
        (124, 2, (55, 62, 67, 71)),
        (126, 2, (55, 62, 67, 69)),
    ],
}


# "Smooth Grooves": an original composition of mine. The whole of my
# export (sw/board/songs/smooth-grooves.mid): 8 bars, 95 bpm, 4/4, about
# 20 s, up to 6 notes at once (MIDI 46-77). Played by hand, so the notes are
# rounded to 16th-note steps here (the sound card version keeps the exact
# timing). Its B-flat bass needs 2 us ticks.
# python3 sw/board/midi2pemu.py sw/board/songs/smooth-grooves.mid \
#     --module SMOOTH_GROOVES --title "Smooth Grooves"
SMOOTH_GROOVES = {
    "title": 'Smooth Grooves',
    "bpm": 95,
    "steps_per_beat": 4,
    "tick_us": 2,     # tone's tick: CLKDIV 99
    # (start step, length in steps, MIDI notes); from smooth-grooves.mid
    "chords": [
        (0, 13, (50, 53, 57)),
        (0, 14, (46,)),
        (6, 1, (76,)),
        (6, 4, (77,)),
        (10, 1, (75,)),
        (11, 2, (74,)),
        (14, 6, (75,)),
        (16, 13, (46, 50, 53, 56)),
        (20, 2, (77,)),
        (22, 6, (72,)),
        (28, 2, (74,)),
        (30, 6, (70,)),
        (32, 12, (55, 58, 62)),
        (32, 13, (51,)),
        (38, 1, (73,)),
        (38, 4, (74,)),
        (42, 2, (72,)),
        (44, 3, (70,)),
        (46, 6, (66,)),
        (48, 12, (61,)),
        (48, 13, (51, 54, 58)),
        (54, 1, (73,)),
        (54, 4, (74,)),
        (58, 1, (72,)),
        (59, 3, (70,)),
        (62, 8, (65,)),
        (64, 12, (57, 60)),
        (64, 13, (50, 53)),
        (68, 2, (65,)),
        (70, 1, (67,)),
        (71, 3, (69,)),
        (74, 2, (70,)),
        (78, 1, (71,)),
        (78, 4, (72,)),
        (80, 14, (50, 53, 55, 58)),
        (82, 4, (70,)),
        (86, 5, (74,)),
        (96, 14, (48, 51, 55, 58)),
        (106, 1, (76,)),
        (107, 1, (77,)),
        (108, 2, (75,)),
        (110, 10, (74,)),
        (112, 14, (48, 51, 53, 57)),
    ],
}


SONGS = {"gut-genug": GUT_GENUG, "smooth-grooves": SMOOTH_GROOVES}


# "Ode to Joy" (Beethoven, Symphony No. 9; public domain), arranged by us in
# three parts: the melody of music.ODE_TO_JOY, a bass and an inner voice,
# one chord every half bar. Steps are 8th notes (2 a beat), 120 bpm.
_ODE_HARMONY = [   # (bass, inner) per half bar (4 steps)
    (48, 60), (47, 62), (48, 60), (43, 59), (48, 55), (52, 55), (43, 59), (43, 59),   # bars 1-4
    (48, 60), (47, 62), (48, 60), (43, 59), (48, 55), (52, 55), (43, 53), (48, 52),   # 5-8
    (43, 59), (48, 55), (43, 59), (48, 55), (43, 59), (45, 60), (50, 54), (43, 47),   # 9-12
    (48, 60), (47, 62), (48, 60), (43, 59), (48, 55), (52, 55), (43, 53), (48, 52),   # 13-16
]


def _ode_three():
    from .music import ODE_TO_JOY, note_number
    chords, t = [], 0
    for name, steps in ODE_TO_JOY:
        chords.append((t, steps, (note_number(name),)))
        t += steps
    for i, (bass, inner) in enumerate(_ODE_HARMONY):
        chords.append((4 * i, 4, (bass, inner)))
    return sorted(chords)


ODE_TO_JOY_3 = {
    "title": "Ode to Joy (three voices)",
    "bpm": 120,
    "steps_per_beat": 2,
    "chords": _ode_three(),
}


SONGS["ode-to-joy-3"] = ODE_TO_JOY_3
