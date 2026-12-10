# Examiner notes: am230x (round 5)

## Spec relied on
Aosong AM2302 datasheet ("Digital-output relative humidity & temperature
sensor/module AM2302"): "Single-bus communication" (start / response / bit
sequence), "Single-bus data format" (40 bits, MSB first, 16 RH + 16 T + 8 check,
temperature sign in bit 15, check = low byte of the sum of the 4 data bytes), and
the table "Single-bus signal characteristics" (Tbe 0.8/1/20 ms, Tgo 20/30/200 us,
Trel and Treh 75/80/85 us, TLOW 48/50/55 us, TH0 22/26/30 us, TH1 68/70/75 us,
Ten 45/50/55 us). The AM2320 datasheet, section 7 (single-bus communication),
has the same table. I worked from memory (no network); I am confident of the
format and of the table's values, less of the exact section numbering, so
TASK.md names sections by title.

## Choices
- **Role.** The message (a reading) is carried by the SENSOR, so the chip is the
  sensor; the host MCU is a device model (`peers()`), which drives the start
  low. synth() includes those starts.
- **Device / option.** AM2302 (DHT22), the most common AM230x part:
  `device = am230x/rht` (16-bit 0.1-unit fields). DHT11 format not used.
- **Pin.** uio[0], open drain, pulled up: both sides drive SDA.
- **Annotation class `byte`.** It carries all 40 bits, including the check byte;
  the humidity/temperature classes carry 16 bits each and the checksum class
  only OK/NOK. Expected texts: 5 per message, `Byte: 0x..`.
- **Clock.** 50 MHz. A frame is ~6.6 ms max (330k clocks), far under 40M.
- **Messages.** Exactly 12 per run (the host model must know how many starts to
  issue; 12 is inside 8-16). A message is the raw field values: rh 0..65535,
  t -32767..32767 (sign-magnitude on the wire; -0 excluded as ambiguous).
  Fixed extremes: all-zero frame, all-ones fields (0xFFFF/0xFFFF, check wraps
  to 0xFC), the sensor's range ends (100.0 %RH / -40.0 degC, 0 %RH / +80.0 degC),
  -0.1 degC (sign bit with tiny magnitude); two full-field random readings (one
  positive, one negative T) and five random in-range readings; shuffled.
  Including full-width values beyond a real sensor's range is deliberate: the
  wire format is 16-bit and every bit position should be exercised.
- **Payload bits.** 32 (RH 16 + T 16); the check byte is derived, not counted.
  Host budget 8 words per message.
- **Host schedule.** Start k at clock 500,000 + k*500,000 (10 ms, then every
  10 ms), low for exactly 1 ms (Tbe typical). The datasheet tells hosts to
  read no more often than every 2 s; at 50 MHz that would be 1.2e9 clocks for
  12 readings, so I deviate (host-side rule only, the sensor's wire timing is
  unchanged) and say so in TASK.md. 10 ms leaves >= 3.3 ms between a worst-case
  frame end and the next start; the first 10 ms cover setup() even on the RTL.
- **MAX_CLOCKS** = 2*(last start + 6625 us worst frame + tail) + 1M = 13,682,500
  (a correct run ends at ~6.33M clocks + tail). **TAIL_CLOCKS** = 10,000 (200 us):
  the decoder emits the last byte on the Ten fall and closes on the rise.

## Limits (all from the "Single-bus signal characteristics" table, inclusive)
Tgo 20..200 us, Trel 75..85, Treh 75..85, TLOW 48..55 (every bit), TH0 22..30 /
TH1 68..75 (chosen by the expected bit), Ten 45..55. The decoder itself accepts
much wider windows (e.g. 45..90 low, 65..80 for a 1, Tgo >= 10 us), so these are
genuinely extra. Also checked: the host's start low has the length the host gave
it (+-1 us), i.e. the sensor did not pull the line during the start or before
Tgo; no low pulse outside the 12 frames (bus idles high, sensor only replies);
each frame has exactly 42 sensor lows; line released at the end.
Frames are located by the schedule (start must begin within 20 us of its
scheduled clock), to tolerate a clock or so of offset between the model's peer
step count and the recording. I assumed the peer's step() is called once per
clock from clock 0 and that `step` returns a bitmask of uio pins pulled low.

## Broken waveforms
- `lsb_first`: bytes sent LSB first (texts differ).
- `xor_checksum`: check byte = XOR instead of sum (texts differ).
- `slow_clock_10pct`: every sensor time x1.1 (wrong divider): the decoder still
  reads it, limits reject Trel/Treh 88 us and TH1 77 us.
- `no_end_low`: no Ten low after the last bit, so bit 40 is never closed.
- `early_response`: Tgo 12 us (decoder accepts >= 10 us, spec min 20 us).

## Unsure
- Section titles/numbering of the AM2302 datasheet vary between revisions.
- Whether real hosts would use 1 ms or longer Tbe: any 0.8..20 ms is valid;
  1 ms is the datasheet's typical value and inside the decoder's 750 us minimum.
