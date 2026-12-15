# aud receive test: examiner's notes

## Sources
- Renesas "SH7058 Group Hardware Manual", REJ09B0046, section "Advanced
  User Debugger (AUD)": pin functions (AUDCK, AUDSYNC#, AUDATA3-0), branch
  trace mode output format, AC characteristics. I had no network, so the
  facts below come from what I know of that document; I cite sections by
  title because I cannot check the section numbers.
- The sigrok decoder (decoder/aud/pd.py) was used only to prove the
  signal, not as a source for TASK.md.

## What I took from the spec
- Branch trace mode: the MCU outputs, on AUDATA3-0 clocked by AUDCK, a
  command nibble with AUDSYNC# = 1 (1000/1001/1010/1011 = 4/8/16/32 address
  bits follow), then the address nibbles with AUDSYNC# = 0, least
  significant nibble first. Idle: AUDSYNC# = 1, AUDATA = 0011.
- Address compression: only the low bits that differ from the previously
  output destination are sent; the size is the smallest of 4/8/16/32 that
  covers the change. A branch to the same address is sent as 4 bits.
- Outputs change on the AUDCK falling edge and are taken on the rising edge.

## Decisions
- **Message** = `{"dest": full 32-bit address, "bits": B}`. The full
  address is what a trace monitor knows (it rebuilds it from the previous
  one), and B is on the wire (command nibble). `payload_bits` = B, the
  address bits actually sent: honest information on the wire, not framing.
  Budget is ample either way (W >= 5 per message).
- **First message is always 32 bits.** I am not sure what the MCU does with
  its "previous address" register at trace start; a full output is the
  only choice under which a monitor that starts at trace start can know
  the destination. TASK.md says so.
- **Address values**: full 32-bit range including odd values and extremes
  (0, 0xFFFFFFFF, 0xFFFF0000, 0x0000FFFF, 0x80000001, 0x7FFFFFFE,
  0xF0F0F0F0, 0x0F0F0F0F). Real SH branch targets are even (16-bit
  instructions); the wire format carries all 32 bits, so the test exercises
  bit 0 too rather than letting a receiver drop it. Each message's size is
  forced: every size appears at least twice, one repeated destination
  (4 bits, same nibble), 10-16 messages.
- **Annotation class** `dest`: the decoder's only class; it shows the full
  32-bit destination per branch. ("bits" is not in the text but is implied
  by consecutive dests, and min_size() asserts it.)
- **Pins**: AUDATA0..3 on ui_in[0..3] (a nibble on adjacent pins), AUDCK on
  ui_in[7], AUDSYNC# on uio[0] (six lines, five ui_in pins usable).
- **Clock 50 MHz**: signals are ~3,000-4,300 clocks.
- **Start/stop**: selftest requires 1,000 constant samples first and the
  last sample equal to the first, so AUDCK is stopped (low, outputs idle)
  for 1,200 clocks before trace starts and after it ends; it is a monitor
  attached before trace mode is enabled. 1-16 idle cycles after start,
  1-8 before stop (at least one so the last message is closed by a
  AUDSYNC# = 1 cycle, as the format requires).

## AUDCK rate (the main judgement call)
In branch trace mode AUDCK is driven by the MCU from its own clock (a
fraction of the system clock: tens of MHz on a full-speed SH7058). The
chip samples at 50 MHz and may not run faster, and a 20+ MHz source-
synchronous bus gives 2-3 samples per cycle: no sampler at 50 MHz (logic
analyser or engine) can follow it. Real AUD trace captures with sampling
analysers (the use the sigrok decoder was written for) run the target
from a slower clock. I chose **5 MHz nominal** (10 chip clocks per cycle),
the rate a 50 MHz sampler can capture with the usual >= 10x margin
for a clocked bus. This is the one setting not set by the spec; I did not
pick it to make the task easy or hard, only to be capturable at all.

## Timing parameters (drawn from rng; corners hold them at one end)
| parameter | range | basis | fast | slow |
|---|---|---|---|---|
| AUDCK frequency | 5 MHz +-2 % (per signal) | crystal/PLL clock; manual gives no tolerance, +-2 % is wider than real parts | 5.1 MHz | 4.9 MHz |
| AUDCK high time | 40-60 % of period, per cycle | AC characteristics: high/low width >= 0.4 tcyc typical of Renesas clock outputs | 60 % (shortest low = least setup) | 40 % (shortest high = least hold) |
| output delay after falling edge | 0-40 ns, per cycle | AC characteristics: AUDATA/AUDSYNC# output delay | 40 ns | 0 ns |
| edge jitter | +-2 ns per edge, plus random sub-clock phase | PLL clock jitter | 0 | 0 |
| idle cycles between messages | 0-8 | the MCU outputs branches as they occur; back-to-back is legal | 0 | 8 |
| idle cycles after start / before stop | 1-16 / 1-8 | | 1 / 1 | 16 / 8 |

Worst case setup (fast): low time 0.4 x 196 ns - 40 ns delay - 2 ns =
36-38 ns (about 2 chip clocks); worst hold (slow): high time 0.4 x 204 =
82 ns.

## Unsure
- Exact branch-trace AUDCK ratio to the system clock, the AC numbers, and
  the MCU's behaviour at trace start (see above).
- Whether the command nibble may last more than one cycle; I send one.
