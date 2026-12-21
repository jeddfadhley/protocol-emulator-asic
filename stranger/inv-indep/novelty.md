# Novelty review

I compared each complete wire format with known protocols and codes, all 32 earlier specs and the other nine entries in this set. I discounted changes to constants, including bit order, and looked for differences in what the receiver must parse, reconstruct or check. The comparisons below do not rely on differences in jitter tests.

## g01 — Pocket Argument

SPI mode 0 is the closest clocking model. HDLC and earlier **f04a** (QUARUN) also insert symbols conditionally. HDLC inserts a zero after five ones. QUARUN inserts a short run after each longest data run. Both discard the inserted material.

Here each opcode one consumes the next argument bit, and only opcode bits can trigger insertion. The receiver takes missing argument bits from a tail and checks any fifth through eighth insertions against the first four. All copies count toward parity. Earlier **f12b** (PLAID) interleaves fields on a fixed grid. Even **g05** and **g07**, which share g01's clock cells and trailing parity, have no field that schedules cyclic replays of another.

## g02 — Change Portrait

DALI uses Manchester signalling. A closer match for the data is 1-Wire Search ROM. With two devices still participating, the two wired-AND reads give AND and complemented OR. At a discrepancy the master chooses a branch, eliminating devices before the next position. Here one sender transmits both entire maps for the same two snapshots, then the earlier state at every disagreement. The receiver rejects AND=1 with OR=0 and derives the tail length from the maps.

Earlier **f12b** (PLAID) sends bit planes of several values directly with row and column parity. **f16a** (TESSERA-1) has variable-length groups but maps each local prefix to a pulse and gap. Neither defers one ambiguity bit per changed position. **g08** shares even the raw start, Manchester convention, parity and stop, but its suffix holds absolute readings for stretches.

## g03 — Shingle Ring

The characters are standard UART 8N1, exactly the unit in **xuart**. The redundancy resembles a two-copy repetition code. The left lane carries ABCD and the right lane carries BCDA in nibble order. Each character's high nibble must equal the next character's low nibble in start order, including the wrap from DA to AB.

The two lanes also have a required relative phase. Starts alternate every 5½ cells, so consecutive ten-cell characters overlap. In earlier **f07b** (SEESAW) the other wire taking over ends a burst whose toggle count carries a digit. In **g04** and **g10** all UART characters occupy one wire in succession. Neither has the staggered copy or the cyclic equality check.

## g04 — Threaded Scan

**xuart** supplies the 8N1 character. Modbus RTU likewise uses silence between serial frames, with a CRC for integrity. The closest data structure is an array-backed circular linked list. In g04 the header combines the head ID with the XOR of the readings. Each record's position identifies its owner and its low bits point to the next owner. A receiver must visit every station once and return to the head, even when the XOR passes.

Earlier **f10b** (ORDINAL-4) ranks the actual order of four wire transitions to recover a nibble. Here transmission order stays fixed while the links encode visit order. **g03** checks copies around a fixed ring. **g10** pairs equal labels, so following one directed cycle would give the wrong decoding rule.

## g05 — Last Standing

The individual counts use textbook unary coding, one 1 per unit followed by 0, clocked like SPI. Earlier **f18b** counts consecutive pulses per digit. **f12b** (PLAID) is closer to the multiplexing, with a slot for each channel in every data row.

In g05 a zero permanently removes its index from subsequent rounds. The remaining indices take one cell apiece in alternating ascending and descending order, with no placeholders. Thus the bits already read determine both the width and membership of the next round. Even ignoring scan direction, **g01** inserts cells into a fixed opcode scan and **g07** omits pixels according to line occupancy. Neither maintains a shrinking set of unary counters.

## g06 — Common Read

SPI samples data on a clock edge. I²S uses a bit clock and a word-select signal. Earlier **f12b** (PLAID) interleaves channels under one clock, and **f13b** (WEAVE-8) samples both edges of one clock. Each of those arrangements assigns a bit time to one place in a serial stream.

Here two periodic clocks with different periods sample the same wire on their respective rises. One setting of D must span the reads at 60 and 61 µs. That shared payload bit enters both parity equations, while each row also has private bits. Even **g03**, which also overlaps two streams, uses separate data wires and sends separate copies.

## g07 — Crosshatch

The clocking resembles SPI. EM4100 and earlier **f12b** (PLAID) transmit a data grid with row and column parity. HEVC coefficient coding offers a closer example of inference, where a known nonempty coefficient group can imply a significant coefficient.

Here both line maps are ORs. Only intersections of flagged rows and columns are visited. A last opportunity to satisfy either line forces a one without consuming a cell, and that one can satisfy both lines. The receiver recomputes both maps and counts only flags and literals toward parity. In **g02** the maps alone determine the suffix length. In g07 the tiles `[12,12,0,0]` and `[4,8,0,0]` both have maps `1100 1100`, yet require four and two literal bits respectively.

## g08 — Trailheads

The signalling matches the Manchester family used by DALI. The data resemble differential PCM and Steim compression, which uses differences with forward and reverse integration constants. Earlier **squish** steps a physical run length up or down and snaps to a fixed midpoint at a limit. **f09b** (TRIWALK) steps cyclically between run classes.

Here the differences describe readings. Five codes first specify −1, 0, +1 or a mandatory cut for a larger change. Each resulting stretch gets one absolute anchor in a separate suffix. Successive stretches alternate between reconstruction from the left and from the right, counting singletons too. The receiver checks the jump across every cut. **g02** uses the same Manchester framing but resolves individual switch disagreements without integrating differences.

## g09 — Even Halves

The first stage is Knuth's prefix inversion for balanced binary words. The 8b/10b code selects encodings using running disparity. Earlier **f01b** (TWO-OF-FOUR) selects fixed patterns with two long runs per group. **f13b** (WEAVE-8) sends clocked nibble codewords with syndrome correction.

After global balancing, g09 exchanges equal-length prefixes between halves until each byte contains four ones. This preserves the whole word's weight while redistributing ones between bytes. It sends both lengths as complementary pairs, then the raw transformed bytes. The receiver undoes both operations and rejects even balanced alternatives if either length was not the first solution. **g01**, **g05** and **g07** share the clock waveform but use variable-length bodies with a parity cell.

## g10 — Patch Panel

UART 8N1 and **xuart** account for the characters. The labels form a textbook restricted growth string for a partition into pairs. Earlier **f10b** (ORDINAL-4) also constrains occurrences, but each wire appears once per group and its position contributes to a permutation rank.

Here each label must occur exactly twice and new labels must appear in numerical order. Socket positions give the endpoints. The first occurrence carries the upper half of a setting and the second carries the lower half, even when cables close out of order. **g04** uses positions as IDs too, but requires a head and successor links. **g03** repeats nibbles at predetermined positions. In g10 matching positions are themselves payload and the two setting fragments may differ.

VERDICT g01 NOVEL | nearest: SPI, HDLC, f04a, f12b, g05 | Opcode ones schedule argument cells, with a completion tail or checked cyclic replays.
VERDICT g02 NOVEL | nearest: DALI, 1-Wire Search ROM, f12b, f16a, g08 | The AND and OR maps select a deferred direction bit for each disagreement.
VERDICT g03 NOVEL | nearest: UART 8N1, repetition code, xuart, f07b, g04 | Overlapping characters on staggered lanes must agree around a cyclic chain of nibbles.
VERDICT g04 NOVEL | nearest: UART 8N1, Modbus RTU, circular linked list, xuart, f10b, g10 | A head and successor table must form one complete visit cycle in addition to passing the reading XOR.
VERDICT g05 NOVEL | nearest: SPI, unary code, f12b, f18b, g07 | Unary terminators remove slots from later rounds as the scan reverses direction.
VERDICT g06 NOVEL | nearest: SPI, I2S, f12b, f13b, g03 | Two clocks sample one data wire and one held payload bit contributes to both parity checks.
VERDICT g07 NOVEL | nearest: SPI, EM4100, HEVC, f12b, g02 | Row and column OR maps and pixels already placed jointly determine which ones consume no cell.
VERDICT g08 NOVEL | nearest: DALI, differential PCM, Steim, squish, f09b, g02 | Cut codes partition the readings and a separate anchor list alternates reconstruction direction.
VERDICT g09 NOVEL | nearest: Knuth balancing, 8b/10b, f01b, f13b, g07 | The receiver verifies the shortest prefix for both global inversion and exchange between halves.
VERDICT g10 NOVEL | nearest: UART 8N1, restricted growth strings, xuart, f10b, g04 | Labels numbered by first appearance pair sockets and join the two halves of each setting in encounter order.
