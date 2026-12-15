# Examiner notes: lfast (Round 5)

## Sources
No network in this session, so everything comes from what I know of the public documents:
- [UM] Infineon AURIX TC27x D-Step User's Manual v2.2, ch. 20 (HSCT, the LFAST
  physical layer): 20.3 frame format, Figure 20-47 (frame: sync, header, payload, sleep
  bit; header: 3-bit payload size, 4-bit logical channel type, CTS), Table 20-10 (payload
  sizes), Table 20-11 (channel types); low-speed mode 5 Mbit/s, high speed 320 Mbit/s.
- [AN] NXP AN5134, Zipwire introduction, LFAST section: the same frame, NRZ, MSB first,
  and a reference clock shared by master and slave.
I could not check section numbers or tolerances against the PDFs. The frame layout also
matches the decoder's own comments (it cites the same UM tables). I give no decoder names
or texts in TASK.md.

## Settings
- **Bit rate 5 Mbit/s (low-speed mode).** This is the rate every LFAST link starts in, and
  it is one of the rates in the spec's interface-control commands. 320 Mbit/s cannot be done
  at 50 MHz, and 20 Mbit/s is only a slave-to-master option. At 5 Mbit/s a bit is exactly 10
  clocks. **Clock 50 MHz**: the longest frame is 537 bits = 5,370 clocks, so there is no
  reason to lower it.
- **One wire.** The decoder reads TXP only. I did not require TXN, because the judge could
  only check it through limits(), and it is not what is being tested. Logic level, idle
  0: the decoder needs a rising edge for the first sync bit (sync starts with 1), and
  uo_out resets low.
- **Data channels A..H only.** Only data-channel frames carry the payload bytes in one
  annotation class. Control channels (PING, ICLC commands) are shown as command names,
  and only their first byte matters.
- **Sleep bit fixed at 0.** A 1 asks the far side to put its LVDS pads into sleep, which
  ends normal traffic. A test of a data stream should not do that.
- **CTS is a message field.** It is one header bit set by the sender. Its meaning (flow
  control for the other direction) does not change the frame.

## Annotation class
`payload`: one hex text per payload byte, so it covers 8 x n of the 8n + 4 information
bits. The size code is covered indirectly: a wrong size changes the number of bytes. The
4 header bits that are left (channel, CTS) and the sleep bit are not visible in that
class. limits() therefore reads the header and sleep bit at bit centres and compares
them with the message. **This goes beyond "timing only".** I chose it deliberately:
otherwise `ch` and `cts` would be message fields the judge never checks. TASK.md states
it.

## Messages
12 per draw. Every payload size (1, 4, 8, 12, 16, 32, 36, 64 bytes) appears once, plus 4
drawn from 1/4/36/64. Every channel A..H appears once, and both CTS values appear. The
data patterns are: all-0x00 body, all-0xFF body, 0x55/0xAA, a walking bit, extreme bytes
(00 01 7F 80 FE FF), and random bytes.
**Decoder limitation (not in TASK.md):** after the sync, the pinned decoder times out
after 9.4 bit times while it is still in the header state. A run of equal bits that
starts at a header bit boundary and runs more than 9 bits into the payload makes it drop
the frame. A run of 1s is also read back as 0s on that timeout path. So all-0x00 or
all-0xFF payloads longer than one byte, though valid LFAST, are undecodable.
messages() rejects such draws (`_decodable`): it flips CTS or the channel, and as a last
resort it redraws only byte 0. The extreme bodies (e.g. 0x80 followed by 63 x 0x00)
stay in the test. I checked the rule exhaustively: 8 sizes x 8 channels x 2 CTS x 10
patterns. Every frame it accepts decodes. It rejects 4 frames that would decode, which
is conservative and harmless.

## Limits (limits())
1. **Bit grid.** Every edge from the frame's first sync edge to the end of the sleep bit
   must be within +-1 clock (0.1 UI) of start + 10k. Both ends share one reference clock
   [UM 20, AN], so there is no rate offset, and an error accumulates over a frame of up to
   537 bits. **Uncertain:** I do not remember a numeric low-speed TX jitter figure in the
   spec, so 0.1 UI is my decision. Note that the decoder takes the bit length from the
   first sync bit, so in practice that bit must be exactly 10 clocks. A 30-seed test with
   random +-1 jitter on every other edge passes both the decoder and limits().
2. **Idle 0 before, between and after frames.** No stray edges. Sleep bit 0.
3. **Gap of at least 10 bit times (100 clocks)** from the end of the sleep bit to the next
   sync. **My setting, not a spec number:** I know of no inter-frame minimum in the spec.
   The decoder needs up to ~8 bit times after a sleep bit to close a frame that ends in 0s.
   It loses the next frame if the next sync starts sooner. I chose 10 so that it is a stated
   rule, not a data-dependent decoder failure. synth() uses exactly 100 clocks (and 101) for
   some gaps.
4. **Header and sleep bit match the message** (see Annotation class).

## Clocks
MAX_CLOCKS = 10,000,000. Wire time is ~70k clocks for 12 frames. Host time is at most
69 words a message: at ~260 clocks a word over SPI on the RTL, ~215k, plus the firmware
load. That is far more than 2x what a correct hand-in needs, and still stops a hung one.
TAIL_CLOCKS = 10,000, against the decoder's ~80 clocks needed to close the last frame.

## Broken waveforms (all FAIL on 3 seeds)
- `slow_bit_11clk`: 11 clocks a bit (-9 %), a wrong clock divider. The decoder adapts;
  limits() rejects it.
- `lsb_first`: header and payload bytes LSB first.
- `short_gap`: frames 2 bit times apart (sync starts too soon after the sleep bit).
- `no_sleep_bit`: the sleep bit left out (the frame is one bit short), minimum idle after it.
- `wrong_channel`: channel field ignored (always A, or B for A messages).
- `cts_inverted`: the CTS bit inverted.

## Host words
Payload bits = 8 x bytes + 3 + 1, so the budget is n + 5 words. The size code is implied
by len(data) and is not counted.
