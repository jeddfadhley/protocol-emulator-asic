# The band on the Basys 3, into a guitar amp (16 December 2026)

**What ran.** `python3 -m pemu.fpga band` played *Smooth Grooves* (the owner's composition) live on the FPGA board: chords on engine 0, bass, melody and counter-melody on engine 1, drums on engine 2. The PC kept two rings in the packet RAM topped up over the 1 Mbaud link. Code: `sw/pemu/band.py` and `sw/pemu/fpga.py` (`cmd_band`), band-board commit e5fde4c3.

**Board.** Basys 3, bitstream `pemu_basys3.bit` from run 48342849115 (sha256 350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f, the 10 December lab bitstream), loaded to SRAM with openFPGALoader. `python3 -m pemu.fpga check`: chip ID 0x5045, version 5, clocked at 50 MHz.

**Wiring (owner's home bench).** Nine pins, each through its own resistor into one breadboard row; that row to the white wire of a 3.5 mm cable, Basys GND (JA5) to its ground wire, into a Fender Frontman 10G guitar amp. JA10 (the melody's second pin) was left off for lack of a tenth resistor.

| Pmod pin | Part | Resistor |
|---|---|---|
| JA1, JA2, JA3 | chord notes | 10 kΩ each |
| JA4 | chord note | 4.7 kΩ |
| JA7 | melody | 1 kΩ |
| JA8 | bass | 1 kΩ |
| JA9 | counter-melody | 4.7 kΩ |
| JB1 | kick | 2.2 kΩ |
| JB2 | snare and hat | 2.2 kΩ |

**Runs (the command's own summary lines).** Every run played the whole 20.3 s song.

| Volume | PC visits | Longest gap | Fewest ring words left | Underruns |
|---|---|---|---|---|
| 1 (full) | 673 | 48 ms | 377 of 512 | none |
| 1 (full) | 675 | 48 ms | 384 of 512 | none |
| 0.1 | 668 | 53 ms | 383 of 512 | none |
| 0.05 | 675 | 51 ms | 380 of 512 | none |
| 0.02 (the clip) | 676 | 48 ms | 384 of 512 | none |

The PC must come back within 168 ms; the busiest 50 ms of the song uses 11% of the link.

**`--volume`.** The guitar input was far too loud at full level. `--volume` narrows the tonal parts' pulses (the drums are fixed programs and do not change). It was added for this session.

**The clip.** `docs/media/board/band-basys3-amp.mp4` (sha256 16faf363c8eb9b382661c39f12c8f68ffa4ae376d3b0e20cdcfd02f3bb9824a7), filmed on the owner's phone during the 0.02 run, re-encoded to 720p with metadata stripped. The sound is the phone's microphone in the room.

**What this does not show.** The result is judged by ear and by the command's ring counters. The pins were not captured by a logic analyser or scope in this session, so note timing on the board is not measured here.
