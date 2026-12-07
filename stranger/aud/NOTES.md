# AUD (sigrok `aud`, branch-trace mode) on PEMU

**Claimed grade: pass**

The judge's last output line: `aud: PASS  (3225 clocks, decoder aud)`

I also ran the stand-in decoder on 30 other seeds by pointing the judge's
`BEACON_FILE` at a temporary file. All 30 passed. sigrok-cli is not
installed on this machine, so I could not run the second judge
(`pemu.sigrok_cli compare` fails with FileNotFoundError: 'sigrok-cli').
The decoder has no timing options and acts only on rising AUDCK edges.
The signals hold steady for at least one tick (2 clocks) on each side of
every rising edge, so I expect the real sigrok-cli to give the same result.

## Firmware

`aud_tx.pasm` is 17 instructions on engine 0, with 1 side-set bit and
CLKDIV=1.

| Signal          | Pin              | How it is driven                          |
|-----------------|------------------|-------------------------------------------|
| AUDCK           | 8 (uo_out[0])    | side-set                                  |
| nAUDSYNC        | 9                | `set pins` (SET_BASE=9, SET_COUNT=5, bit 0) |
| AUDATA0..3      | 10..13           | `out pins, 4` (OUT_BASE=10, OUT_RIGHT)    |

For each message, the firmware:

1. Pulls a header word holding the command nibble (8, 9, A or B).
2. Drives SYNC=1 with the command on the data pins, then raises AUDCK.
3. Works out the nibble count, 1 << (cmd & 3), with a loop of `mov y, y + y`.
4. Sends that many address nibbles with SYNC=0, least significant first. Each nibble is set while AUDCK is low and sampled on the rising edge. Autopull fetches the second word of an 8-nibble address.
5. Sends one idle cycle (SYNC=1, data=0x3). The decoder only emits an address at the next rising edge with SYNC=1, so this cycle makes it report the message straight away.

## What the host does

The host only sets up the engine and feeds data. For each message it pushes
the command nibble, then the address value in 16-bit words (two words for
command B). The firmware does all the framing: SYNC, the clock, the nibble
count and the nibble order. The host computes nothing the protocol needs.
It does keep the decoder's "last address" in Python, but only to build the
expected texts: commands 8, 9 and A replace only the low 1, 2 or 4 nibbles
of the previous address.

The messages are 16 commands (four of each kind, so every kind is tested),
plus 8 commands chosen at random by rng. The order is shuffled by rng, and
every address value comes from rng.

## Manual notes, and what I decided when unsure

- isa.md §2.4 / §3 (MOV dst OSR): when `mov osr, x` sets the count to 0, it
  means "full, 16 bits available". I relied on that to re-read the header
  with `out x, 2` after already sending its nibble.
- isa.md §2.4 (autopull): mixing an explicit `pull` with autopull was not
  spelled out. I read it as: an explicit `pull` always reloads and throws
  away whatever is left in the OSR, which my per-message `pull` depends on.
  The model agreed.
- The protocol has no timing requirements: the decoder only reacts to
  rising AUDCK edges. So the clock can be stretched freely while the
  firmware computes or waits for the FIFO, and the clock idles high.
- SET_COUNT=5 lets a single `set` write SYNC and all four data pins, which
  gives the idle pattern (SYNC=1, data=3) in one instruction. The manual
  covers this clearly (§3 SET, PINCFG).
- Nothing in the manual was missing for this protocol.
