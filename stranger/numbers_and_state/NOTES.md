# numbers_and_state on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py numbers_and_state`):

    numbers_and_state: PASS  (491 clocks, decoder numbers_and_state)

I could not run the second judge (real sigrok-cli) here: `--export` worked,
but `python3 -m pemu.sigrok_cli compare` failed with
`FileNotFoundError: 'sigrok-cli'`, because sigrok-cli is not installed in this sandbox.

## Design

The decoder reads a set of logic inputs as a number. I used it as a clocked
parallel bus: 14 data bits (`bit0`..`bit13` = pins 0-13, LSB on pin 0),
`clk` = pin 14, sampled on the rising edge. The decoder is set with
`count=14` and `interp=signed`, so each word appears as a signed decimal in
the `number` annotation class.

Firmware `parallel_tx.pasm` has **3 instructions** (`pull` / `out pins, 14` /
`nop`, with a side-set clock). With CLKDIV = 1, each word takes 3 ticks
(6 clocks). The data changes while the clock is low, one tick before the
rising edge, and holds for one tick after it. All bus signalling (data pins
and clock) comes from the firmware.

## What the host does

- It configures the engine and sets `PIN_OE` = 0x00FF so pins 0-7 are driven
  (pins 8-14 are always driven).
- It feeds the words: 48 random 14-bit signed values from `rng`, then one
  final 0.
- It computes nothing that the protocol needs.

## Decisions I was unsure about

The decoder reports **state changes**. A state is annotated only when the
next, different state starts on a clock edge. So the expected list is not
simply the values sent:

1. **First annotation = the power-up bus state, 255.** Before the host
   enables pins 0-7, they are released and read high (isa.md section 1:
   "a released pin reads as pulled up"). Pins 8-13 are low, so the decoder's
   first sample is 0x00FF, and it reports it as `255` when the first word is
   clocked in. I put that in the expected list because it is the real bus
   state, not a fudge. I first assumed 0 and the judge showed 255. The manual
   documents this for loopback mode, but it does not say what the trace's
   wires show for undriven uio pins in normal mode (section 1). I learned it
   from the judge.
2. **A word equal to the previous one is the same state**, so the decoder
   merges it. `_states()` in attempt.py collapses runs of equal states. This
   is how the decoder is defined, not a loss of data on the wire. I tested it
   with forced repeated sequences (e.g. `255,255,-1,-1,...`,
   `0,3,3,0,...`) and both passed.
3. **The last state is never closed** until the bus changes again, so the
   firmware is sent a final idle word 0 to close the last data state.
   If the last value is itself 0, it merges with this idle word, and
   `_states()` handles that.

## Manual notes

- isa.md section 1 says pins 0-7 float until `PIN_OE` is set, but it does
  not say what level they read in normal mode (only loopback says "pulled
  up").
- PINCFG `OUT_COUNT` is 4 bits, with 0 meaning 16 (isa.md register map), so
  `out pins, 14` with `OUT_COUNT = 14` was clear.
- Pin 15 has no output, so a clocked bus can carry at most 15 data bits. I
  used 14 (pins 0-13) and put the clock on pin 14.
