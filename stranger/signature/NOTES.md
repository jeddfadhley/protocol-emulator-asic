# signature (sigrok "signature", HP 5004A signature analysis)

**Claimed grade: pass**

Judge's last output line (dry-run seed):

    signature: PASS  (6045 clocks, decoder signature)

I also ran the judge's own `judge()` with 30 other seeds (all PASS), and
`--export`, which writes the sigrok-cli call
`signature:start=uo0:stop=uo1:clk=uo2:data=uo3:clk_edge=f`. sigrok-cli is not
installed here, so I could not run the second judge.

## Firmware

`signature_tx.pasm`: **8 instructions**, engine 0, CLKDIV 1.

- Pins: START = 8, STOP = 9 (SET pins, count 2), CLOCK = 10 (side-set), DATA = 11
  (OUT pins, LSB first, autopull at 16). These are uo_out[0..3], which are
  always driven, so the host never writes PIN_OE or any pin.
- For each message the firmware pulls a count word (bits - 1) into X and raises
  START. It then sends each bit with DATA changing while CLOCK is high and CLOCK
  falling one tick later (2 ticks high, 2 low). After the last bit it drops START,
  raises STOP and gives one more falling CLOCK edge to close the gate. Then it
  drops STOP.
- When the TX FIFO is empty the engine stalls with CLOCK high. That only makes
  that clock period longer, which a clocked protocol allows, so how fast the
  host feeds data does not matter.

## Host

The host only loads and configures the engine, then feeds one count word per
message followed by the message bits packed 16 per word. It computes no part of
the protocol: the signature is computed by the receiving side, the
analyser/decoder. attempt.py has its own model of the 16-bit signature register
(taps 7, 9, 12, 16), which it uses only to work out the texts the decoder should
show. Messages are random bit strings from rng. The 12 lengths are 1, 2, 16 and
17 plus 8 random ones from 1 to 199, in shuffled order.

## Decisions and unclear points

- **Decoder option `clk_edge`.** The decoder's default `'falling'` goes straight
  into `self.wait({CLOCK: 'falling'})`. The judge's stand-in for libsigrokdecode
  (`sw/pemu/sigrok.py`, `wait`) only accepts the one-letter terms
  `h l r f e n` and raises `unknown condition 'falling'`. Real
  libsigrokdecode reads only the first character of the term, which is why the
  upstream decoder works there. I set `OPTIONS = {"clk_edge": "f"}`, which means
  "falling edge" to both judges. It is outside the option's listed values
  (`rising`/`falling`). As far as I know libsigrokdecode checks only an option's
  type (string), not whether the value is in that list, but I could not confirm
  this with sigrok-cli here. This is the one risk to the second judge.
- When START rises, the decoder samples DATA on that same falling clock edge.
  On the falling edge where STOP is seen, it does not sample DATA. The firmware
  follows this: START rises before the first data edge, and STOP gets its own
  extra edge.
- Manual: nothing was missing for this protocol. Two points took some reading:
  side-set taking a pin field of its own (`side_base`, isa.md section 3
  "PINMAP"), and the rule that with `.side_set 1` the delay field shrinks to 4
  bits (programming.md "Syntax"). Both are stated clearly. isa.md's
  section order (2.3, 2.6, 2.4, 2.5) is a little confusing but harmless.
