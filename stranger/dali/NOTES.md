# DALI on PEMU: notes

**Claimed grade: pass**

Judge's last output line (stand-in decoder, `python3 stranger/judge.py dali`):

    dali: PASS  (7750838 clocks, decoder dali)

The second judge (real sigrok-cli via `--export` + `pemu.sigrok_cli compare`)
could not be run here: `sigrok-cli` is not installed in this sandbox. The
trace has clean edges at exact multiples of Te, so I expect the same result,
but I have not checked it.

## Firmware

`dali_tx.pasm`: **12 instructions**, engine 0, one program.

- The controller sends forward frames: a start bit (1), then 16 bits MSB first
  (address byte, then data byte), Manchester coded. The line is active-low and
  idles high. Bit 1 is a low half then a high half; bit 0 is high then low.
  After each frame the line stays idle for 24 Te: 2 stop bits plus the
  22 Te settling time between forward frames.
- Te (half bit) = 32 ticks × (CLKDIV 650 + 1) = 20832 clocks = 416.64 µs at
  50 MHz. That is the decoder's own `halfbit` (int(50e6 × 833.3 µs / 2)),
  so 1200 bit/s, within DALI's ±10 %.
- Each half bit is `mov pins, ~x` / `mov pins, x` (out_count = 1) with the bit
  in X from `out x, 1`. Every path is counted so each half bit takes exactly
  32 ticks (see the comments in the source).

## Host

The host only sets up and feeds data. It loads and configures the engine,
drives the pin high (PIN_SET) as the idle level, and pushes one 16-bit word
per frame: `(address << 8) | data`, both bytes from `rng`. It does not
compute anything the protocol needs. To avoid polling STATUS through a
26 ms frame, the host waits one frame time between pushes.

Expected texts use the `raw` annotation class. For each frame these are
`Startbit: 1`, `Raw data: <address hex>` and `Raw data: <data hex>`. I chose
`raw` because it shows every bit that was sent and does not depend on the
decoder's command tables or its device-type state. There are 6 frames with
fully random address and data bytes, so every address type is covered
(short, group, broadcast and special/extended).

## What was hard, unclear or decided

- **The decoder's start-up**, not the manual: the pin is low at reset, so
  the decoder sees the PIN_SET rise as the start of a frame. It only resets
  after about 2.5 Te of idle. When the first frame followed at once, the
  decoder lost it. Fix: idle for 8 Te before the first frame.
- **Simulation speed:** DALI is slow (about 1.2 M clocks per frame at 50 MHz),
  and the model runs at about 20 k clocks/s here, so one judge run takes
  about 7 minutes. That is why I used 6 frames, not more.
- **`bench.send` polls only 100 000 times** (sw/pemu/hostapi.py). At three
  clocks per poll that is about 300 k clocks, less than one DALI frame, so
  a queued `send` of many words could raise TimeoutError. I used
  `push` + `run` instead. The manual does not cover this; it belongs to the
  host API.
- **docs/isa.md**, "MOV destinations": `mov pins` writes `OUT_COUNT` bits,
  so `mov pins, ~x` with out_count = 1 drives only the one pin. The manual
  states this clearly.
- **docs/isa.md, register map:** CLKDIV's width is not stated next to the
  register. I assumed 16 bits, and 650 worked.
- Not done: backward frames (the replies from a control gear). The task
  asks for the sending side, and replies are not needed to show it.
