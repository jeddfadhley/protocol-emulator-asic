# tlc5620 on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py tlc5620`):

    tlc5620: PASS  (3430 clocks, decoder tlc5620)

I also ran 40 other seeds through the same judge (I patched `beacon_for` in a
throwaway script in $TMPDIR, and changed no files): 40/40 PASS. The second
judge (real sigrok-cli) could not be run here. `--export` works, but
`pemu.sigrok_cli compare` fails with "No such file or directory:
'sigrok-cli'". The trace is plain logic levels, and the decoder logic is the
same in both judges, so I expect it to pass, but I have not checked this.

## Firmware

`tlc5620.pasm`: 7 instructions, engine 0, CLKDIV 3 (4 clocks per tick).

- Pins: CLK = 8 (side-set), DATA = 9 (`out`), LOAD = 10 and LDAC = 11 (`set`,
  set_count 2), all on uo_out.
- For each TX FIFO word the program sends 11 bits, MSB first (A1 A0 RNG
  D7..D0). DATA changes on the CLK rising edge and is sampled on the falling
  edge (2 ticks high, 2 low). Then LOAD goes low for 2 ticks and back high.
- `set pins` writes LOAD and LDAC together, so the firmware also holds LDAC
  low. Each load therefore updates the output at once, and the decoder
  reports a `voltage-update` annotation ("Setting DACx voltage to y.yyV").
  This annotation class is the one judged.

## Host

- The host loads and configures the engine. It sets LOAD's idle level high
  with PIN_SET, as the example does for the UART idle level. It does not need
  to set CLK or LDAC, because the outputs reset low.
- It sends one word per command: `(A<<9 | RNG<<8 | D) << 5`, which puts the
  command at the top of the word for MSB-first shifting. This is only
  packing. The host computes nothing the protocol needs.
- Expected texts: the decoder's formula, `3.3 * (D/256) * (1+RNG)` formatted
  as `%.2f`, using the default vref of 3.3 V.
- Messages: 16 random (DAC, gain bit, value) triples from rng.

## Manual notes

- programming.md "Syntax": with `.side_set n`, every instruction needs a
  `side` value. That is clear. I used side-set for CLK so that CLK and DATA
  change in the same tick.
- isa.md 2.1: side-set is not written during delay ticks, so the pin holds
  its level through the delay. The manual says this, but it took a second
  read to be sure.
- The trailing `b.run` has to cover the commands still queued after `send`
  returns: up to 4 in the FIFO plus 1 in the OSR. My first run ended one
  frame short. The manual doesn't cover how long to wait after `send`, which
  is the host API's business. I picked a fixed 1200 clocks; each frame takes
  about 50 ticks (about 200 clocks).
- Decision: I did not use the other LDAC mode (LDAC high, then a separate
  LDAC pulse). That mode gives `reg-write` and `voltage-update-all`
  annotations instead. Only one annotation class is judged, and the
  immediate-update mode covers the whole serial format.
