# Examiner notes: pwm (sigrok "pwm" decoder)

## Spec
PWM itself has no single standard. I picked the most common real device with a
published PWM-input spec: the 4-wire PC fan, Intel "4-Wire Pulse Width
Modulation (PWM) Controlled Fans", Rev. 1.3, Sept 2005, section "PWM Control
Input Signal". From memory (no network): target frequency 25 kHz, acceptable
operational range 21-28 kHz; duty cycle 0-100 %; the fan pulls the line up and
runs at full speed with no signal, so high = "on" (active-high). It also gives
electrical levels (VIL max 0.8 V, 5.25 V open-circuit max, 5 mA short-circuit
current), which a logic trace cannot check.
**Unsure:** the exact section *number* in Rev. 1.3 (I cite the section by title),
and the canonical URL (Intel has moved the PDF; mirrors exist). The 21-28 kHz
range and the 25 kHz target I am confident of.

## Settings
- Decoder option polarity = active-high, the spec's sense (and the decoder default).
- Pin 8 = uo_out[0]. Electrically the motherboard output is open-collector/drain
  into the fan's pull-up, but the fan never drives the line, so it is a
  chip-only line. I used a plain output, not a uio pin.
- Clock 50 MHz: a 25 kHz period is 2000 clocks, and the longest test is a few
  million clocks, far below the 40 M limit.

## Annotation class
"duty-cycle" (one text per period, the duty in percent). It carries the
message content (the duty), and the number of texts carries the period count.
"period"/"frequency" would only show the constant carrier.

## Messages
`{"duty": 1..99, "cycles": 1..100}`. Integer percent is the unit fan
controllers and BIOS fan curves use. With whole percents, every period that
is a multiple of 100 clocks in range (1800..2300) gives exact ratios, so the
spec's frequency tolerance is a real freedom, not just a nominal one. I checked
that 1800- and 2300-clock streams PASS and 1700/2400 FAIL. 0 % and 100 % are
in the spec's range, but they have no edges, so the edge-based decoder cannot
show them as periods. I left them out of the messages and used them only as
the idle states (low before, high after: high is the spec's full-speed/no-signal
state). The drawn set always includes duty 1 and 99 (20-clock high or low
pulses at 25 kHz), 50, one 2..9 and one 91..98, cycles 1 and 100, a short
1..3, and a long 60..100; the rest are random, 10-16 messages, shuffled.
Payload bits: 7 (duty, 1..99) + 7 (count, 1..100) = 14, so 6 host words per message.
Messages are back to back with no gap. A gap is a period of the wrong length
and duty, which a fan would see as a glitch.

## Expected texts
For each message, `cycles` copies of the decoder's percent format of
duty*2000/100 / 2000. Any exact ratio formats the same way to 6 decimals.

## Limits (hidden.py limits())
- Every rising-to-rising period must be 1786..2380 clocks (28 kHz = 1785.7
  clocks, rounded up; 21 kHz = 2380.95 clocks, rounded down). Spec "PWM Control
  Input Signal", acceptable operational range. The decoder does not check frequency.
- I could find no other timing limit in the spec (no minimum pulse width, no
  gap rule). Exact duty and no gaps are enforced through the decoder texts.
- limits() does not check the idle levels before and after. Extra or missing
  periods show up as extra or missing texts. A single trailing falling edge
  after the last closing rise would go unseen; TASK.md still forbids it.
- MAX_CLOCKS 10 M is more than 2x the worst case (16 x 100 x 2380 = 3.81 M).
  TAIL_CLOCKS 10,000 is more than 4 periods.

## Broken waveforms
- half_rate_12k5: prescaler off by two, 4000-clock periods, duty exact. Only the
  frequency limit catches it.
- double_rate_50k: 1000-clock periods, duty exact. Only the frequency limit.
- gap_between_messages: one idle-low period inserted between messages
  (firmware fetching the next message too late). The texts and the limit both fail.
- inverted_polarity: high for (100-d) % (uncompensated inverting stage). Texts fail.
- cycles_off_by_one: n+1 periods per message (loop counter). Texts fail.
