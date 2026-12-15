# swim (Round 5): examiner's notes

## Sources
- ST UM0470, "STM8 SWIM communication protocol and debug module" (user manual), from
  memory (no network here). Sections relied on, by title (I am not sure of their numbers
  in the current revision, so TASK.md names them by title only):
  - "SWIM entry sequence": SWIM low >= 16 us, 4 pulses at 1 kHz, 4 pulses at 2 kHz; the
    target answers with a synchronization frame of 128 SWIM clocks (16 us).
  - "SWIM communication protocol" / "Bit format": low speed, bit = 22 SWIM clocks;
    0 = 20 low + 2 high, 1 = 2 low + 20 high (high speed: 10 clocks, 8+2; not used).
  - "Frame format": start bit (0 from the host, 1 from the target), data MSB first,
    parity = sum mod 2 of the data bits, then an ACK (1) / NACK (0) bit from the receiver.
    Commands are 3 bits, everything else 8 bits.
  - "SWIM commands": SRST 000, ROTF 001, WOTF 010; WOTF = cmd, N, @E, @H, @L, N data.
  - SWIM clock = HSI/2 = 8 MHz by default; a low longer than 64 SWIM clocks resets SWIM
    communication.
- The decoder (decoder/swim/pd.py) was read only to pick the annotation class and to see
  how it frames bits; nothing from it is in TASK.md.

## Choices
- Role: SWIM host doing WOTF, the command every STM8 programmer/debugger uses to write
  memory and registers. One message = one WOTF `{"addr": 24-bit, "data": 1..255 bytes}`.
  The entry sequence is part of the wire (a real host must do it before any command).
- Settings: the default after entry: SWIM clock 8 MHz (HSI 16 MHz / 2), low speed.
- Clock: 50 MHz. The shortest trace (~0.95 M clocks incl. the 6 ms entry) fits easily.
- Pin: uio[0], open drain (the target drives the same wire: sync frame, ACKs).
- Annotation class: `byte-write`. It is emitted for every host frame (command, N, three
  address bytes, every data byte), so it carries the whole message; the per-field classes
  carry only parts. Texts are `0x%02x` of the frame value (command 0x02).
- Payload bits: 24 + 8 per data byte. N and the command follow from the message.
- Messages: 10-14 per draw; lengths always include 255 (max N), 1, 1, 2, 3 and random 4..32;
  addresses include 0x000000, 0xFFFFFF, 0x7FFFFF, 0x800000, 0x555555, 0xAAAAAA, SWIM_CSR
  0x007F80, flash/EEPROM/IO starts; data includes 0x00, 0xFF, 0x55/0xAA, 0x80/0x01, 0x7F/0xFE.
- MAX_CLOCKS 4,000,000: worst case ~550 data bytes + 14x5 header frames ~ 1.2 M clocks with
  short gaps; the drawn traces are 0.95-1.02 M; >3x margin. TAIL_CLOCKS 10,000 (the
  decoder closes the last ACK bit ~138 clocks after its edge).

## Target model (peers + synth)
SwimTarget is shared by peers() and synth()/BROKEN (co-simulated one clock at a time):
entry detection (4 lows of 375..750 us then 4 of 125..375 us), sync 10 us later
(800 clocks), bit = 1 if low < 11 SWIM clocks, ACK/NACK 22 SWIM clocks after the parity
bit's falling edge (or 12 clocks after the line rises, if later), ACK low 12 clocks (2 SWIM
clocks, 12.5 rounded), NACK 125. NACK if start bit is 1, parity wrong, or command not
WOTF/SRST. My decisions (spec gives no number I remember): the 10 us sync delay and the
exact ACK start. The target's clock is exactly 8 MHz, so the host needs no resync.

## Limits (all in limits(), none checked by the decoder)
- Tolerance +-5 % on every duration. I do not remember UM0470 stating a host tolerance;
  +-5 % is the HSI accuracy budget the SWIM target times with (STM8 datasheets, HSI
  +-5 % over the full range), so it is the most a host can be off and still be read as the
  target's own clock. At 6.25 clocks/SWIM clock it admits 6.0..6.5 clocks/SWIM clock
  (verified), rejects 5.9 and 6.6. Short phase 12.5 +-5 % = 12 or 13 clocks.
- Entry: activation low >= 800 (16 us, an "at least", no tolerance below); each high/low
  half of the 1 kHz / 2 kHz pulses 25,000 / 12,500 +-5 %.
- Bits: low part of every host bit and high part of every non-parity bit within +-5 %;
  bit values (incl. parity) checked against the message.
- Gaps: first start bit >= 2 SWIM clocks after the sync ends; later start bits >= 22 SWIM
  clocks -5 % (131) after the ACK's falling edge (the ACK bit must be complete).
  No maximum gap: I know of none in the spec.
- Sync and ACKs must be undisturbed (sync 800 +-2, ACK 12 +-2 clocks low); every frame ACKed;
  no extra low pulses after the last message.

## Broken waveforms
- lsb_first: data/address/N bytes sent LSB first.
- odd_parity: inverted parity; the target NACKs, the host carries on.
- swim_clock_7: 7 clocks per SWIM clock (6.25 rounded up): bits 12 % long.
- ignores_ack: next frame starts right when the target's ACK would (UART-style).
- early_after_ack: next frame starts as soon as the ACK's low part ends (26 clocks after
  its edge). The decoder accepts it; only limits() catches it.
- entry_reversed: 2 kHz pulses first; the target never syncs or ACKs.

## Unsure
- Section numbers of UM0470; whether the activation low is formally part of the entry
  sequence (the decoder's period check needs a low before the first 1 kHz high, which
  matches it); the spec's own host tolerance (chose +-5 %, above); the target's sync delay.
- The bench's peer API (bench.gpio, step(wires) -> pins pulled low) is taken from the
  template docstring (step(wires) at clock t, its pull assumed applied from t + 1). Not
  run on a real bench here; if the bench applies the pull on the same clock, the ACK and
  sync move by one clock, which the limits' +-2 clock windows absorb (not verified).
