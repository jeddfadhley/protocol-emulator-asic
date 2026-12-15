# Examiner notes: cjtag (receive round)

## Sources
- IEEE Std 1149.7-2009 (cJTAG): escape sequences (deselection 4-5, selection 6-7,
  reset >= 8 TMSC edges while TCKC is high), online activation (OAC, EC, CP, 4 bits
  each, LSB first; CP = OAC xor EC), OScan1 scan format (3-bit packets nTDI, TMS, TDO,
  TMSC sampled on TCKC rising edges, TDO slot driven by the target).
- IEEE Std 1149.1, clause 6: TAP controller state diagram (TMS sampled per TCK).
- Clause *numbers* of 1149.7 are not cited: I have no copy here and did not want to
  quote numbers from memory. TASK.md names the topics instead.
- OAC = 1100b / EC = 1000b / CP = 0100b are from memory of the standard and of
  probe implementations (OpenOCD's OScan1 activation). The decoder does not check the
  values, only that the 8th bit (EC MSB) is 1 (short 12-bit form); EC = 1000b fits.

## Settings
- Pins: TCKC = ui_in[0] (bit 16), TMSC = ui_in[1] (bit 17). Idle: TCKC low, TMSC high.
- Decoder has no options. Annotation class `bitstring-tdi`: it carries register
  (IR/DR), every TDI bit and the count, i.e. the whole message. `bitstring-tdo` carries
  only the target's reply, which is not part of a message.
- Clock 50 MHz. Signals are ~66k-121k clocks for 12 messages, far under 40M.

## What one message is, and why
The sender is the probe (DTS). What it puts on the wire per scan is: IR or DR, the
number of bits, the TDI bits. Message = `{"reg", "bits", "tdi"}`. payload = n + 1.
The TDO slot is the target's reply. Rule "sender does not wait for the reply; signal is
what a monitor sees with the normal reply": inside Shift packets the TDO slot carries
random target data; outside Shift no one drives it and the bus keeper holds the TMS
slot's level. Neither is in the message and the sheet says the slot is any level.
nTDI outside Shift states is don't-care; drawn at random so a receiver cannot use it.

## Message ranges (12 per test)
Forced: IR 2 bits (1149.1 minimum IR length), IR 32 all-ones, IR 5 (RISC-V), DR 1 bit
all-ones and all-zeros, DR 128 random, DR 32 zeros (IDCODE length), DR 41 alternating
(RISC-V DMI). Rest: random IR 2..32 / DR 1..128, random values. Shuffled.
DR up to 128 rather than boundary-scan lengths of hundreds: keeps the signal short;
128 already spans several 16/32-bit words.

## Wire sequence
idle -> reset escape (8..10 edges) -> selection escape (6 edges) -> 12 activation bits
-> OScan1: 5..8 packets TMS=1 (TLR) -> 1..4 packets TMS=0 (RTI) -> scans.
Scan: TMS 1, [1 for IR], 0, 0, n shift packets (last TMS=1), 1 (Update), then 0..4
TMS=0 RTI packets (>=1 after the last), next scan.
Decisions forced by the decoder (both legal for a sender):
- Selection escape uses exactly 6 edges; spec allows 6 or 7, the decoder only takes 6.
- No Pause-xR: the decoder would add the Exit1 packet's TDI as a spurious bit.
- A TAP reset (TMS=1 x5+) after activation: the decoder assumes TLR after activation
  (Nuclei behaviour); a real probe resets anyway, so spec and decoder agree on state.
- The 13th rising edge after the selection escape is the first nTDI slot; the decoder
  ignores its value, harmless because that packet is in TLR.

## Timing (1149.7 gives no TCKC frequency or duty; probe tolerances used)
1149.7 leaves TCKC rate to the DTS/TS capability, so I used a common probe setting
(1 MHz, OpenOCD's usual `adapter speed 1000`) with the variation of a bit-banging
probe. All in 20 ns clocks, drawn per edge from the timing rng:
| parameter | range | fast corner | slow corner |
|---|---|---|---|
| TCKC high time, low time (each cycle) | 400-600 ns | 400 | 600 |
| TMSC change after TCKC fall | 20-200 ns | 200 (least setup) | 20 |
| escape: TMSC edge spacing, first/last margins | 400-600 ns | 400 | 600 |
| extra TCKC-low stop between scans | 0-20 us | 0 | 20 us |
| RTI packets between scans | 0-4 (>=1 last) | 0 (1) | 4 |
| TMS=1 reset packets / first RTI packets | 5-8 / 1-4 | 5 / 1 | 8 / 4 |
| reset escape edges | 8-10 | 8 | 10 |
| lead idle | 20-40 us | 20 us | 40 us |
Corners: `fast` = every parameter at its short/fast end; `slow` = the long end.
Unsure: whether real targets need more than 400 ns for escape detection; 1149.7
detects escapes asynchronously, so a TCKC-high of >= 2.8 us (6 edges) is ample.
