# swim (STM8 SWIM) receive test: examiner's notes

## Spec relied on
ST UM0470, "STM8 SWIM communication protocol and debug module" (no network here; cited
from memory by section title, since I cannot check the section numbers of the current
revision): SWIM entry sequence; synchronization frame; low-speed / high-speed bit format;
frame format (start bit, data MSB first, parity, ACK/NACK); SWIM commands SRST (000),
ROTF (001), WOTF (010) with N, @E/@H/@L. STM8 datasheets for the HSI RC tolerance.

## Settings
- Decoder `swim`, channel `swim` on ui_in[0] (bit 16), option debug = no.
- Low-speed mode: the mode the target is in after entry and after every sync frame
  (SWIM_CSR.HS = 0); it is the spec's default. High speed is optional, needs a CSR write
  and is not what the pinned decoder assumes after a sync, so not used.
- Clock 50 MHz. Signal is ~0.85-1.1 M clocks, far under 40 M; nothing lowered.

## Annotation class
`byte-write`: emitted for every frame sent by the host (start bit 0), i.e. the command
code, byte count, the three address bytes and every WOTF data byte. That is the most
message content of any single class (the protocol-level classes split it in four).
ROTF data are sent by the target, so they appear in `byte-read`, not in the judged class;
the framing of those frames is still proved (every later host frame would shift if a
read frame were malformed), and I checked separately (scratch script) that `byte-read`
shows exactly the ROTF data for random and both corners, every frame ACKed, no NACK.

## Messages
One message = one SWIM command (a dict, see TASK.md). 11-14 per test: at least 2 SRST,
3 ROTF, 4 WOTF, shuffled. First command is a 1-byte WOTF to 0x007F80 (SWIM_CSR), as a
real session begins; byte value random. Extremes per test: address 0x000000 and
0xFFFFFF, one command with N = 255 (maximum count), one with N = 1, other counts 1-24;
data bytes random with 25 % drawn from {00, FF, 55, AA, 01, 80}. N = 0 not used: the
spec's count is 1..255 (and the decoder would treat 0 as endless).
Payload bits: 3 (command) + 8 (count) + 24 (address) + 8 per data byte. The count is
redundant with len(data) but is a field on the wire, so counted.

## Receiver replies (chip only listens)
The signal is what a monitor sees when every frame gets the normal reply: one ACK bit
('1') after each frame's parity, from the receiving side (target for host frames, host for
ROTF data frames). The target's sync frame after entry and the ROTF read data are also
target-driven and included, since a monitor sees them and the decoder needs the frames.

## Timing parameters (stimulus), range, corners (fast / slow)
- Target SWIM clock: 8 MHz +-5 % (HSI 16 MHz / 2; HSI RC accuracy over temperature and
  supply, STM8 datasheets; the decoder's comment also assumes +-5 %). Drawn once per
  session (an RC oscillator does not jump between commands). fast 8.4 / slow 7.6 MHz.
- Host bit clock vs the target's: +-1 % per command. The spec gives no number; the host
  measures the 128-clock sync frame to learn the target clock, and real hosts (timer
  based, e.g. ST-LINK) match it to about that. fast +1 % / slow -1 %.
- Edge jitter +-10 ns uniform per edge (examiner's choice: clocked logic, well under one
  SWIM clock). Corners use 0 jitter (deterministic edges at the extreme frequency).
- Entry pulses 1 kHz / 2 kHz +-1 % (host crystal; spec gives no tolerance): fast +1 %, slow -1 %.
- Initial entry low 50-500 us (fast 50, slow 500). UNSURE: I recall an initial low before
  the pulses but not its required length; I keep it above 35 us so it cannot look like a
  sync frame (128 clocks of a slow oscillator), and at most one 1 kHz half period.
- Entry end -> sync frame 1-8 us (target's response delay; spec value not remembered).
- Turnaround before the ACK bit 0-2 SWIM clocks (unsure of the spec's exact figure).
- ACK end -> next start bit within a command 0-2 us; between commands 2-10 us
  (spec has no maximum; chosen as real hosts do it, not padded). fast = shortest.
- Bit shape: low 20 or 2 SWIM clocks of a 22-clock bit (spec, low speed), exact.

## Unsure / decisions
- Entry pulse phase: I made each pulse "high half then low half" after an initial low;
  the pinned decoder measures rising-to-rising pairs and recognises exactly this shape
  (4 pairs of 1 ms then 4 of 0.5 ms). The decoder's comment says "2 kHz then 1 kHz" but
  its code checks 1 kHz first, which matches the spec as I remember it.
- Parity: XOR of the data bits only (start bit excluded). For host frames the start bit
  is 0 so it makes no difference; for target frames it might, but the decoder does not
  check parity and TASK.md tells the receiver every frame is good.
- SWIM stays active after SRST (it resets the MCU core, not the SWIM link), so commands
  continue after an SRST without a new entry sequence.
