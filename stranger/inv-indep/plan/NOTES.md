# Why these ten

The set gives programmers several different jobs even when the electrical interface is familiar. A sender might keep a four-bit circular register, schedule two overlapping characters, track a shrinking list, infer pixels or search for two balancing points. Receivers range from two small bit masks to independent sampling schedules and reconstruction in two directions. Every message resets the relevant state. None needs a reply or a previous good message.

The difficulty estimates refer to the assigned side. The table gives upper bounds before the 40 µs idle interval. Payload counts are for host values, counting four two-bit station IDs for the visit order in g04 and eight two-bit labels for the pairing in g10.

| ID | Build | Estimate | Payload bits | Longest active frame |
|---|---|---|---:|---:|
| g01 | send | plain | 12 | 68 µs |
| g02 | receive | plain | 8 | 64 µs |
| g03 | send | intermediate | 16 | 106 µs |
| g04 | receive | intermediate | 32 | 200 µs |
| g05 | send | intermediate | 12 | 132 µs |
| g06 | receive | demanding | 11 | 120 µs |
| g07 | send | demanding | 16 | 100 µs |
| g08 | receive | demanding | 24 | 152 µs |
| g09 | send | demanding | 16 | 120 µs |
| g10 | receive | intermediate | 32 | 160 µs |

## Common timing choices for the spec writers

Use push-pull outputs driven only by the sender. All times in the plan are nominal. Use a common rate tolerance of ±2% and independent ±40 ns jitter per edge, with 20 ns samples. Allow for both endpoints of any measured interval to move. Specify the acceptance rule at the sample boundaries, including the first and last idle intervals. A timing violation, an illegal structure or check, and a capture ending inside a frame must each produce an error. All the checks here are for rejection only.

- On the ordinary clocked links set data at cell start, clock high from 1 to 3 µs, sample on the rise and restore data low at the end of the last cell. Count the cells dictated by the grammar. Keep both wires idle between frames.
- For Manchester use low-high for zero and high-low for one. The high sync run lasts three half cells, longer than any data run. The final low-high bit guarantees a falling edge to idle. For 8N1 use a low start, eight data bits least significant first and a high stop. Adjacent characters on a single lane need only the specified stop.
- Common Read has the tightest cross-wire spacing. The clocks have edges at even and odd integer microseconds respectively. A data update 400 ns before a rise has at least 400 ns nominal separation from any clock edge. The worst margin is 0.98 × 400 − 80 = 312 ns. Shingle Ring staggers its lanes by half a bit modulo the bit period. Across the set the smallest nominal same-wire spacing is 2 µs, leaving at least 1.88 µs.
- Even budgeting 200 µs per frame and seventeen idle intervals of 40 µs, sixteen messages at the slow limit take under 4 ms, about 200,000 samples. A gap carries no payload. Specify a complete final idle interval so a missing stop or final clock can be diagnosed.

## Nearest designs and differences

### g01 — Pocket Argument

SPI and Microwire supply the familiar clocked command model. Here the opcode is still being parsed when the argument starts. Only opcode bits create slots. With two ones, two argument bits arrive inline and two at the end. With six ones, the last two slots repeat the first two argument bits. This changes both the length and the redundancy as a function of the command. No delimiter needs escaping.

### g02 — Change Portrait

DNP3 double-bit binary inputs and Modbus coil reads are close in subject matter. Manchester is familiar from DALI. A portrait describes two successive samples of the same switches. The two maps encode the lower and upper values of each pair. Only a mixed pair consumes a direction bit, and that bit determines both samples. Equal snapshots need no direction field. An impossible pair of maps is detectable before parity.

### g03 — Shingle Ring

The lanes use UART characters. PCI Express lane striping also distributes a stream over several lanes. Here adjacent characters share a nibble, and the second character starts before the first finishes. Put the first nibble of each pair in the low half of its character. Starts at 0, 22, 44 and 66 µs give each lane 4 µs of extra idle between characters. The last character closes the ring by carrying the first nibble again.

### g04 — Threaded Scan

Modbus RTU register reads give ordered values over a serial link. Linked lists give the closer analogy for the frame contents. Each physical slot identifies a station by position, freeing the ID field to point to its successor. The head selects where to begin reporting visits. A short cycle, even two disjoint perfect two-cycles with a valid XOR, is an error. All 24 possible visit orders are available.

### g05 — Last Standing

Compare the 1-Wire Search ROM procedure, where participants leave a search as decisions accumulate, and interleaved unary coding. Here one sender simulates all retirements. Begin with indices in ascending order. For counts [0, 2, 1, 0], the rounds are 0110, 01, 0. The middle round visits index 2 before index 1. Runs of identical data can cross round boundaries, so counting pulses or measuring runs cannot identify a counter. The receiver derives each new roster from the previous round.

### g06 — Common Read

SPI normally has one sampling clock. I²S uses a bit clock and a word selector. Here both periodic signals sample the same data pin directly, each at its own cadence. The first two rises share zero. Of the eight and four readings left after excluding starts and parity, one belongs to both sequences, giving eleven independent payload bits. Assign these in time order and hold the bit set at 59.6 µs through both reads. The next update opportunity is 71.6 µs. Each parity includes the shared bit once. There is no parallel data bus or clock selection signal.

### g07 — Crosshatch

Modbus packs every coil in a requested range. Sparse bitmap formats such as Roaring use containers for occupied regions. Here the two projections impose obligations on individual rows and columns during reconstruction. At each visited pixel, infer one if either its row or column still needs a one and has no later visited position. An inferred pixel satisfies both entries. A single occupied row requires no explicit pixels, as the columns determine them all. One empty map with a nonempty partner is illegal. The decision to consume a bit depends on pixels already decoded.

### g08 — Trailheads

Compare DPCM telemetry and FLAC's use of initial samples and prediction residuals. The complete difference map arrives first. Cuts partition the sample positions, with one anchor for each part, including singletons. Within a right-anchored part subtract the forward differences while walking left. For [2, 3, 9, 8, 7, 1] the anchors are 2, 7 and 1. Recompute every cut from its two reconstructed neighbours using ordinary integer arithmetic. This catches a gratuitous restart even if parity passes.

### g09 — Even Halves

Knuth's prefix inversion balances a word. Ethernet 1000BASE-X uses 8b/10b with running disparity. This frame combines whole-word balancing with a second reversible exchange that preserves total weight while balancing each byte, plus a balanced description of both cuts. Count prefixes from the first bit sent, allowing zero. As the inverted prefix grows, the weight moves in unit steps from w to 16 − w, so it reaches eight by length 15. After that, exchanging byte prefixes moves the first byte's weight by at most one per step from v to 8 − v, reaching four by length seven. If the endpoints are equal, zero already works. Undo the exchange before the inversion and re-encode to reject later valid cuts.

### g10 — Patch Panel

MIDI Note On and Note Off associate separated events by key. Double-occurrence words describe pairings in combinatorics. Here the host gives unordered cables between numbered sockets, each with its own setting. The physical scan assigns the next unused label at the lower socket of each cable, and the two appearances carry complementary halves of its value. For labels 0, 1, 0, 2, 3, 2, 1, 3 the mates of sockets 0 and 1 are 2 and 6. Return pairs with lower socket first, sorted by that socket, so crossed and nested cables have one host representation.
