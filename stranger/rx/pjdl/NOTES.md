# Examiner notes: pjdl (receive round)

## Sources
- PJDL v4.1 spec, https://www.pjon.org/PJDL-specification-v4.1.php (also shipped in the PJON
  repository as `src/strategies/SoftwareBitBang/specification/PJDL-specification-v4.1.md`),
  from memory (no network): sections Communication modes, Byte transmission, Frame
  transmission, Medium access control, Synchronous response.
- PJON defaults (not part of PJDL): mode 1 is the SoftwareBitBang default; maximum packet
  length 50 bytes (`PJON_PACKET_MAX_LENGTH`).
- The sigrok decoder (decoder/pjdl/pd.py) was used only to check the signal and pick the
  annotation; nothing from it is in TASK.md.

## Settings
- `mode = 1` (data bit 44 us, padding bit 116 us): the spec's first/default mode and the
  PJON default. `idle_add_us = 4` (decoder default; only affects when the decoder declares
  the line idle, so it never changes the texts here).
- One channel, `data` on ui_in[0] (bit 16). Idle low.
- Clock 50 MHz: signals are about 3.9 to 4.9 M clocks, far below 40 M.

## Annotation
`frame_bytes`: one text per frame, "INIT" followed by every data byte in hex. It carries the
whole message (every byte of a frame and the frame boundaries); `byte` carries the same bytes
but not where frames start and end.

## Messages
A message is one PJDL frame = the list of its data bytes. PJDL is a link layer and does not
interpret frame content (the decoder does not either), so bytes are arbitrary; the receiver
must find the frame end from the line (no next sync pad), which is what PJDL itself defines.
12 frames per test (about 160 bytes):
- one 1-byte frame (an extreme value), one 50-byte frame (PJON's default maximum),
- one frame of 2..8 x 0x00 (longest lows: 9 data bits inside a frame),
- one frame of 2..8 x 0xFF (bit 7 = 1 runs straight into the next pad: longest highs and
  pads with no rising edge in front of them),
- one frame of all of 00 FF 01 80 55 AA 7F FE (shuffled),
- seven frames of 2..24 random bytes. Order shuffled.
Payload bits = 8 x bytes.

## Reply / ACK
PJDL's synchronous response (receiver answers with an ACK byte after the sender's
"keep busy" pulses) is only used when the PJON header asks for it. Our sender does not ask,
so the wire carries frames and idle only: what a monitor sees with no reply. Decision: frame
bytes are arbitrary at link level; no WAIT/ACK phase is ever generated.

## Timing (the spec gives no tolerances; decisions)
The spec gives nominal durations only. I used what real PJDL senders do (AVR/ESP boards,
crystal or ceramic resonator clocks, bits timed by software delays, interrupts off):
- Rate factor s per frame, uniform in 1 +- 1.5 %, scaling every duration of the frame
  (pad, data bits, byte time of the following idle). Per frame because PJDL is multi-master:
  successive frames can come from different devices. 1.5 % covers resonator tolerance
  (+-0.5 %) plus delay-calibration residue; PJDL itself cannot carry much more, since 8 bits
  are sampled from one sync edge (at 2 % plus jitter the decoder's pad check fails when a
  high bit 7 runs into the next pad, and a real reference receiver loses margin the same way).
- Edge jitter: each edge independently uniform +-1 us around its ideal time (not cumulative:
  the sender's delays are referenced to its own clock). Pulses can change by up to 2 us.
- Idle before each frame and after the last: one byte time (512 us x s) plus uniform 0..500 us
  (Medium access control: "one byte plus a small random time"; the spec gives no number for
  the random part, so I chose up to about one more byte time). The signal starts with this
  idle, so the first 1,000 samples are idle. TAIL_CLOCKS = 50,000 (1 ms) because the decoder
  only closes a frame after it sees more than one byte time of idle.

## Corners
Every parameter at one end:
- `fast`: s = 0.985, rising edges +1 us / falling -1 us (highs 2 us shorter), idle extra 0.
- `slow`: s = 1.015, highs 2 us longer, idle extra 500 us.
- `fast-wide`: s = 0.985, highs 2 us longer (lows shortest), idle extra 0.
- `slow-narrow`: s = 1.015, highs 2 us shorter (lows longest), idle extra 500 us.
All pass the decoder for the three selftest seeds.

## Unsure
- Spec text was recalled from memory; mode table and frame structure match the decoder.
- The "small random time" in medium access has no number in the spec; 0..500 us is my choice.
- The 50-byte maximum is PJON's default, not a PJDL limit.
