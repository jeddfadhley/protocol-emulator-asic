# PJDL on PEMU: notes

**Claimed grade: pass**

Judge's last output line: `pjdl: PASS  (680122 clocks, decoder pjdl)`

I also ran 16 more rng seeds (a–p) through the judge's code path, and one run
with fixed edge-case bytes (00 ff 80 01 7f fe 55 aa 0f f0, 10-byte frames).
All of them passed. The second judge (real sigrok-cli) could not run here
because `sigrok-cli` is not installed. `--export` wrote the manifest, but the
compare step stopped with "sigrok-cli not found". The real-sigrok verdict is
therefore unverified.

## Firmware

`pjdl_tx.pasm`: **17 instructions**, one engine (engine 0), pin 12 (`uo_out[4]`).

- PJDL mode 1 (the decoder's default): data bit 44 us, pad bit 116 us. With
  CLKDIV = 99 at 50 MHz, 1 tick = 2 us, so a data bit is exactly 22 ticks
  and a pad is 58 ticks. Every path is tick-counted (delays, `skip` +
  `set`), so all bits come out exact, including across the `pull` between
  bytes.
- TX word format: bit 0 = "send the frame init (3 sync pads) first",
  bits 8..1 = the byte. The byte is sent LSB first (`out_right`).
- Each byte is a sync pad (high 58 ticks, low 22 ticks) followed by 8 data
  bits.
- After a byte's last bit, `skip txdata` / `set pins, 0` drives the line low
  (idle) if the host has queued nothing. This happens 18 ticks into the last
  bit, which still covers its mid-bit sample point. Without it, a trailing 1
  bit would hold the line high forever. If a word arrives late, the result is
  only a low gap before the next pad. The decoder accepts a low gap after a
  data byte, but a gap longer than the idle time (516 us) would end the frame.

## What the host does

- Loads the program and configures the engine (set/out base 12, count 1,
  out_right, CLKDIV 99).
- Pushes one word per byte with `bench.send`.
- Between frames, it polls STATUS until the engine is stalled at `pull`
  (PC 0, TX FIFO empty). It then lets the line idle for 30,000 clocks
  (600 us). The decoder needs more than 516 us of low (its IDLE) to flush a
  frame's `frame_bytes` annotation.
- The host computes nothing the protocol needs. PJDL itself has no checksum
  (PJON's CRC belongs to the layer above, and this decoder does not look at
  content).

Messages: 3–5 frames, each 1–10 random bytes from rng. The expected text per
frame is `INIT xx xx ...` (lower-case hex), which is the `frame_bytes`
annotation.

## Hard, missing or unclear

- The manual was enough for this protocol: section 2.1 (tick timing), the
  SET/OUT and `skip`/`txdata` sections (2.5), and the engine-block register
  table.
- The hard part was not in the chip. The decoder reports a frame only when
  it sees IDLE (or the next frame's INIT). My first host waited a fixed time
  after the TX FIFO emptied. That failed for a 1-byte frame, because the
  engine pulls the word *before* it sends the 3-pad init. I fixed it by
  waiting on STATUS (STALLED and PC = 0).
- STATUS (isa.md register table): the PC is split across bits [4:0] and
  [15]. This is documented, but easy to miss. I tested `st & 0x801F == 0`.
- `programming.md` documents `skip <cond>` with the condition list, but the
  instruction table there does not show that `skip txdata` reads the TX FIFO,
  not the OSR. Section 2.5 of isa.md makes it clear.
- I chose mode 1 (the decoder's default), the 50 MHz sample rate used by the
  example, and pin 12, which is always driven and resets low, the PJDL idle
  level. I did not attempt PJDL's synchronous ACK (that needs a receiving
  side). The decoder does not require it.
