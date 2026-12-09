# am230x on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py am230x`):

    am230x: PASS  (2329640 clocks, decoder am230x)

sigrok-cli is not installed in this sandbox, so I could not run the second
judge (`--export` + `pemu.sigrok_cli compare`). The decoder only times edges,
so I expect it to give the same result.

## Programs

| File | Engine | Instructions |
|------|--------|-------------:|
| `am230x_ctrl.pasm` | 0: controller (MCU) start signal | 6 |
| `am230x_sensor.pasm` | 1: sensor response, 40 data bits, checksum | 39 |

There is one open-drain line on pin 0 (uio[0]). PIN_OUT stays 0, and each
engine writes `pindirs` (1 pulls the line low; released, the pin reads as
pulled up). Both engines use CLKDIV 99, so a tick is 2 µs at 50 MHz.

- Controller: pulls the line low for 1.028 ms, releases it, then waits on
  event flag 0 (the sensor sets it at the end of the frame).
- Sensor: waits for the start pulse to end, and 32 µs later sends the
  response: 80 µs low, then 80 µs high. While the response is on the line,
  it pulls the two words and computes the checksum. Then it sends the 40
  bits MSB first: low 46 µs (50 µs at word boundaries), then high 30 µs for
  a 0 or 66 µs for a 1. A last 50 µs low and a release end the frame.
  Measured on the trace, every width is inside the decoder's windows; the
  tightest is a 0-bit's low after a word boundary, 86 µs against a 90 µs
  maximum.
- **The checksum is computed in firmware** (sum of the four bytes mod 256):
  - `mov y, y + osr` adds each whole word. Only Y[7:0] matters, so this
    adds its low byte.
  - `mov isr, osr` + `in null, 8` (with IN_RIGHT) gives the high byte,
    which is then added with `mov y, y + isr`.
  - Bits are sent with `out pindirs, 1` from the inverted word (pindir =
    ~bit): a 0 pulls the line low 30 µs into the high phase, and a 1 leaves
    it high. `jmp !osre` ends each 16-bit or 8-bit loop, so X and Y stay
    free (X holds the second word, Y the checksum).

## What the host does

The host only feeds data:
- it loads and configures both engines and starts them;
- per reading, it pushes `[humidity, temperature]` (two random 16-bit
  words from rng) to engine 1, then one request word to engine 0;
- at the end, it polls engine 0's TX level and runs one more frame's time.

The host computes nothing the protocol needs. The expected texts are the
`byte` annotations, `Byte: 0x..` × 5 per frame. I also checked: every
frame's `checksum` annotation is "Checksum: OK", and each frame shows "End".

## Hard, unclear or decided

- **Who is the "sending side".** On this one wire, the controller sends
  only the start pulse and the sensor sends all the data. I emulated both
  sides in firmware, on two engines sharing the open-drain line: the start
  signal is the controller's job, and the data is the transmitter's.
- **Which annotation class.** I used `byte`: it carries all 40 bits,
  including the checksum. `humidity` and `temperature` would hide the
  checksum byte.
- **Data range.** Humidity and temperature are full random 16-bit words,
  not realistic sensor values. The wire format accepts any bits, and this
  tests more patterns.
- **Default option.** The decoder's default `device` is `'am230x'`, which
  is not in its own values list (`'am230x/rht'`, `'dht11'`). I left OPTIONS
  empty. The 16-bit decode path is the same either way, and the `byte`
  texts do not depend on it.
- **Manual: OUT ISR.** isa.md §3, "OUT destinations", says only "ISR (count
  becomes n)". It does not say where the n bits land, so I avoided OUT ISR.
  The clarification list (point 9, "OUT zero-extends") is about OUT in
  general.
- **Manual: ADD with ISR.** Whether `mov y, y + isr` accepts ISR as a
  source is only implied: §2.5 says "add a source", and the source table
  includes ISR. It assembled and worked.
- **Manual: dht22.pasm.** programming.md's examples table names
  `dht22.pasm` (which handles this protocol), but it is absent from
  sw/programs (expected, per the test rules).
- **Inter-frame gap.** The gap between frames is only about 8 µs; the
  controller starts the next request as soon as the flag arrives. A real
  sensor needs about 2 s between readings. The decoder does not check this,
  so I left it short to keep the trace small.
- **Missing data.** If the sensor's words are not queued before the request,
  `pull` would stall inside the response and break its timing. The host
  always queues the data first.
