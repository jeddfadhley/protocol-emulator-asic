# onewire_link on PEMU: notes

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py onewire_link`):

    onewire_link: PASS  (1063030 clocks, decoder onewire_link)

The same attempt also passed 8 other seeds (`seeds_check.py s1 … s8`, a scratch
script that is not part of the attempt). Across those seeds there were resets with
and without a presence pulse, and four entries into and exits from overdrive speed.

**Second judge not run.** `sigrok-cli` is not installed in this sandbox, so
`python3 -m pemu.sigrok_cli compare` failed with "sigrok-cli not found". The
export (`--export`) itself worked. Every timing is far from the decoder's limits
(see below), so I expect the real decoder to agree, but I could not check that.

## Firmware

`onewire_master.pasm`: **61 instructions** (one page, engine 0). It is a 1-Wire bus
controller on uio pin 0. It drives the bus open-drain: `PIN_OUT` stays 0 and
`set pindirs` pulls the bus low or releases it.

- The tick is 0.5 us (CLKDIV = 24 at 50 MHz).
- **Reset:** the bus is low for 497 us. The firmware samples presence with
  `jmp pin` 70.5 us after it releases the bus, then keeps the bus high for more than 550 us.
- **Standard-speed write slot:** 80 us. A 1 is low for 7.5 us, a 0 is low for 62 us.
- **Overdrive write slot:** 11 us. A 1 is low for 1.5 us, a 0 is low for 6 us.
- **Speed tracking is done in the firmware.** A reset that sees a presence pulse
  sets flag 0, which marks the next byte as the ROM command. The firmware compares
  that byte with 0x3C and 0x69, building the constants in the ISR because
  `set` only takes 5-bit immediates. On a match it sets flag 1, and the bytes
  that follow go out in overdrive slots. Every reset clears both flags. This is
  the same rule the decoder follows.

## Host

The host loads and configures the engine. It then pushes one word per action:
`1` for a reset, or `byte << 1` for a byte. It computes nothing for the protocol.
The attempt's stimulus includes the other side of the bus: a `PresenceSlave`
device model on the wire. It answers some resets (chosen by rng) by pulling the
bus low from 30 us to 150 us after the reset ends.

## Messages and expected texts

The scenario runs 3–5 transactions. Each one is a reset followed by 1–6 bytes.
The first byte is a ROM command: either one of the real ROM commands, which
include the overdrive ones, or a random byte. The other bytes are random.
Expected texts are the `bit` annotations, `Bit: 0` / `Bit: 1`, LSB first.

## What was unclear, and decisions

- **Which annotation to judge.** The decoder emits bit, reset, presence and
  overdrive annotations, but the judge compares only one class. I chose `bit`
  because it carries the data. Resets and presence still appear in the trace,
  and the judge's PASS confirms none of them is a warning or error.
- **Write slots only.** A link-layer controller also does read slots. On the wire,
  a read slot looks like a write-1 slot unless a slave holds the bus low, so I
  left read slots out.
- **Shift fill.** isa.md §2.4 and clarification 9 say "an empty OSR gives
  zeros", but not plainly that a right shift (`OUT_RIGHT`) fills the top with
  zeros. I relied on it for `mov x, osr` holding exactly the byte, and the model
  behaves that way.
- **`clr flag`.** The syntax is in programming.md's instruction table. isa.md's SET table
  describes it only as an encoding (imm[4] = 1).
- **Wiring an open-drain pin to a device model.** Nothing in the manual explains
  how to do this. I learned it from `sw/pemu/periph.py` (`resolve`) and
  `bench.gpio`.
- There was no fit problem. The program needs 61 of 64 words in one page, and
  delay loops give the long reset times.
