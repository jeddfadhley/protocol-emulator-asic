# A USB low-speed device on Chronium

## At a glance

- Chronium is a USB 1.1 low-speed device (1.5 Mbit/s) on two general pins, with no USB hardware. It has endpoint 0 only and uses the vendor class.
- One engine (`sw/programs/usb_ls_dev.pasm`, 346 words) makes every real-time decision. It matches each token's address and endpoint, checks the CRC-16 of received data, and chooses ACK, NAK, STALL or DATA0/1. It encodes its own packets: NRZI, bit stuffing, CRC-16 and the end of packet.
- The host (the RP2350, or a PC through the FPGA bridge) only reads each 8-byte request and stages the descriptor bytes. Until it has done so, the chip answers NAK.
- Every reply starts **117 clocks (3.51 bit times)** after the host's end of packet. The allowed window is 2 to 6.5 bit times. The 117 is the same in every run on the model and on the RTL.
- Tested in simulation with a reference host that follows Linux's enumeration order. sigrok's USB decoders check the result independently. It has **not yet been plugged into a real PC**: the bench procedure below is the next step.

## Overview

A PC enumerates a new USB device in a fixed order. It resets the port and
asks for the device descriptor at address 0. It resets the port again,
gives the device an address with SET_ADDRESS, then reads the device
descriptor, the configuration descriptor and the strings at the new address,
and ends with SET_CONFIGURATION. Each of these is a control transfer: a
SETUP packet with 8 bytes of request, IN packets for the answer, and a
status stage. For every token the host sends, the device must answer within
6.5 bit times (USB 2.0 specification, section 7.1.18.1). At low speed that
is 4.3 µs, or 216 clocks at 50 MHz. No SPI round trip to a host
microcontroller fits in that, so the chip makes every decision itself:

| Job | Where | How |
|-----|-------|-----|
| NRZI decoding, bit unstuffing, SE0 detection | the line decoder (`LINECFG`) | `RX_PIN` = D- (pin 6), `STUFF 6`, `ONES`, `SE0` (D+ is `RX_PIN + 1`) |
| Is this token for me? | engine 0 + MAC unit | one CRC-16 compare (below) checks the address, the endpoint and the CRC-5 together |
| Is this data packet intact? | engine 0 | the CRC unit (`CRC_IN`) checks the CRC-16 residue `0x800D` |
| ACK / NAK / STALL / DATA0/1, in time | engine 0 | a fixed delay after the host's EOP, then the reply from RAM or the TX FIFO |
| NRZI, bit stuffing, CRC-16, EOP of replies | engine 0 | three cycle-exact send loops, 33 clocks per bit |
| Switch to the new address after SET_ADDRESS | engine 0 | at the host's ACK of the status packet, with no host involved |
| Requests and descriptor bytes | the host, at its own pace | `sw/pemu/usbdev.py` (`Rp2350`), over the SPI registers |

## How it works

**Token match.** A token carries 16 bits after its PID: a 7-bit address,
a 4-bit endpoint and a 5-bit CRC. Rather than check them one by one, the
engine runs its CRC-16 unit over the 16 bits, starting from a preset P
chosen so that the right token (this address, endpoint 0, a correct CRC-5)
leaves the CRC-16 residue `0x800D`. Any other address or endpoint, or any
flipped bit, leaves a different value (`sw/tests/test_usbdev.py`,
`test_token_preset`, checks all 16 single-bit errors for five addresses).
The host computes P once per address (`token_preset` in
`sw/pemu/usbdev.py`, the CRC run backwards) and writes it to the packet
RAM. The MAC unit holds it in its accumulator, so the engine does not need
a spare register for it.

**Replies.** The engine reads the PID's 4 bits, then jumps through a
16-entry table. For IN it checks, in this order:

- a SETUP the host has not handled yet (flag 0): NAK;
- a STALL request from the host (flag 2): STALL;
- nothing staged in the TX FIFO: NAK;
- otherwise: the staged DATA packet.

For a SETUP or an OUT, it checks the data packet's CRC-16 and answers ACK.
It stores the 8 bytes of each SETUP in RAM and counts it. Every reply then
waits in one place (`turn`) for the J that ends the host's EOP and starts a
fixed 72-tick delay. The first K appears on the pins 117 clocks after that J
was on the wires.

**Sending.** One loop per part of the packet (SYNC and PID, the data, the
CRC). Each loop starts at a page boundary, so `out pc, 1` picks the code for
a 0 bit or a 1 bit. Each bit takes exactly 33 clocks:

- X counts consecutive 1 bits and inserts the stuffed 0 after six of them;
- Y counts the bits left in the current part;
- ISR holds the line state, so `mov isr, ~isr` is the NRZI transition.

The EOP is 66 clocks of SE0 and 33 of J. The engine then releases the
pins.

**Host contract.** `sw/pemu/usbdev.py` documents it in full. The host polls
three counters in RAM (SETUPs, host ACKs, bus resets).

- After a SETUP it reads the request, stages the first packet of the answer
  (or sets the STALL flag), then clears flag 0.
- After each host ACK it stages the next packet.
- For SET_ADDRESS it writes the new address's P to RAM 2 and sets flag 1
  before it stages the empty status packet. The engine switches to the new
  address when the host ACKs that packet, so the host's speed never
  matters.

A staged packet is RAM words `[SYNC | PID << 8, payload bits, payload bytes
two per word, low byte first]`. TX DMA moves it to the engine.

**Descriptors.** The device descriptor is USB 1.10, vendor class
(`0xFF`), with an 8-byte endpoint 0. VID `0x1209` / PID `0x0001` is a
pid.codes test ID, for testing only. The configuration (18 bytes) is one
vendor interface with no endpoints beyond endpoint 0, bus powered, 100 mA.
The strings are "Chronium project", "Chronium USB low-speed device" and
"0001" (`sw/pemu/usbdev.py`).

## Timing, measured

All numbers are at 50 MHz (20 ns a clock). Each is checked on every run of
`check_enumeration` in `sw/pemu/usbdev.py` unless another source is given.

| Quantity | Measured | Allowed (USB 2.0) | Margin |
|----------|----------|-------------------|--------|
| Reply start, from the J that ends the host's EOP to the device's first K | 117 clocks = 3.51 bit times (2.34 µs), the same in every run | 2 to 6.5 bit times = 66.7 to 216.7 clocks (7.1.18.1) | 50.3 clocks above the minimum, 99.7 below the maximum |
| Decision done before the host's EOP ends | the engine waits at `turn` for 21-40 clocks per reply (seed 3, all 83 replies) | - | the test requires at least 15 for every reply (`test_decision_slack`) |
| Bit time of the device's packets | 33 clocks = 1.515 Mbit/s (+1.0 %) | 1.5 Mbit/s ± 1.5 % (7.1.11) | 0.5 % |
| EOP the device sends | 66 clocks of SE0 (1.32 µs), then 33 of J | 1.25 to 1.50 µs of SE0 (7.1.13.2) | 3.5 clocks above the minimum, 9 below the maximum |
| Bus reset detected | SE0 still there 100 ticks (2 µs) after it was seen | a reset is SE0 for at least 2.5 µs; an EOP is at most 1.5 µs (7.1.7.5, 7.1.13.2) | between the two |

The 117 clocks are the 72-clock delay loop (`usb_ls_dev.pasm`, `turn`) plus
45 clocks for the input path and the instructions before and after the loop. It does not depend on the
packet, the host's clock or the data, because every reply waits for the
same edge.

## Using it

On the FPGA board the PC plays the RP2350's part through the UART bridge:

```
python3 -m pemu.fpga usb-device
```

It loads the program, then prints each request as the PC (the one
enumerating the device) sends it. The host in `sw/tests/test_fpga_host.py`
(`test_cli_usb_device_enumerates`) runs the whole enumeration through this
command and the bridge model.

On a Chronium board with the RP2350, the same host steps are
`usbdev.usb_dev_start` and `usbdev.Rp2350.poll`, as plain register reads
and writes.

## Bench procedure (FPGA board on a Linux PC)

Not yet done; this is the procedure.

**Before you start: the pull-up on D+.** `fpga/basys3/basys3.xdc` turns on
the FPGA's internal pull-up on every Pmod JA pin. On D+ (JA10) it fights
the PC's 15 kΩ pull-down (USB 2.0 section 7.1.5) and can leave D+ between
the logic thresholds. Build the bitstream with `PULLTYPE PULLUP` removed
from `JA[7]` (package pin G3) for this test. The internal pull-up on D-
(JA9) does no harm, because the external 1.5 kΩ is far stronger.

**Wiring.** Use a USB cable with a type A plug, cut, with its four wires
bared, or a USB A breakout board. Pmod JA pins 5 and 11 are GND, 6 and 12
are 3.3 V.

```
 PC USB port                                Basys 3 Pmod JA
   D+ (green)  ──[ 33 Ω ]─────────────────── JA10  (Chronium pin 7, uio[7])
   D- (white)  ──[ 33 Ω ]──────────┬──────── JA9   (Chronium pin 6, uio[6])
                                   └─[ 1.5 kΩ ]── JA12 (3.3 V)
   GND (black) ───────────────────────────── JA11  (GND)
   VBUS (red)  not connected (the board has its own supply)
```

- The 1.5 kΩ pull-up on D- tells the PC that a low-speed device is
  attached (USB 2.0 section 7.1.5). Fit it last, or plug the cable in
  last.
- Series resistors of 27-68 Ω soften the FPGA's fast edges a little and
  limit the current if both sides drive at once. 33 Ω is a common value.
- Nothing else may drive pins 6 and 7. On a Chronium board, the RP2350's
  lines to these pins must stay inputs.
- Keep the cable short: under 1 m, ideally a few cm from the cut end to
  the board.

**Run.**

1. Load the bitstream and start `python3 -m pemu.fpga usb-device`, then
   plug the cable into the Linux PC.
2. `sudo dmesg -w` should show `new low-speed USB device number N using
   ...`, then `New USB device found, idVendor=1209, idProduct=0001`, with
   the product and manufacturer strings.
3. `lsusb -v -d 1209:0001` lists the device and configuration descriptors.
   They should match `DEVICE` and `CONFIG` in `sw/pemu/usbdev.py`.
4. The `usb-device` window lists the requests in Linux's order: the device
   descriptor (64 bytes), SET_ADDRESS, the device descriptor (18), the
   configuration (9, then 18), the strings, SET_CONFIGURATION 1.
5. If it fails, dmesg shows the error code:
   - `-71` (EPROTO): bad bits or timing on the wire. Check the wiring,
     GND, the D+ pull-up fix and the 50 MHz clock (`fpga check` warns if
     the clock is wrong).
   - `-110` (ETIMEDOUT): no answer at all. Check the 1.5 kΩ pull-up and
     that `usb-device` is running.
   - `device descriptor read/64, error`: the first request failed.
6. Optional: put the scope's logic pod (or any sigrok-supported analyser)
   on D+, D- and GND and decode with sigrok's `usb_signalling` (low speed)
   → `usb_packet` → `usb_request` stack. The reply gap should measure
   2.34 µs from the end of the host's EOP to the first K.

## Limits

- **Single-ended receive.** The chip reads D+ and D- as two logic inputs.
  A real USB receiver uses a differential comparator. This is fine on a
  short cable, but not robust against noise or common-mode offset.
- **Fast edges.** The FPGA's (and the chip's) pins switch in a few
  nanoseconds. Low speed asks for rise and fall times of 75-300 ns (USB 2.0
  section 7.1.2), so the signal is not compliant. Keep cables short. This
  is a bench demonstration, not a certified device.
- **3.3 V levels.** Logic-level 3.3 V signalling is within the USB
  high-level range (2.8-3.6 V, USB 2.0 Table 7-7).
- **Endpoint 0 only, 8-byte packets.** OUT data longer than 8 bytes would
  run past the 8-word OUT buffer in the packet RAM (RAM 24-31). A host does
  not send such packets to a device whose endpoint 0 maximum is 8.
- **The PID check bits are not verified.** The engine dispatches on a
  PID's first 4 bits only. A corrupted PID most often decodes as an
  unexpected one and is ignored, but this is weaker than a full PID check.
- **The counters saturate** at 65,535 (the MAC unit's `inc`). The host
  only looks for a change, so a device stops answering after 65,535
  SETUPs, host ACKs or bus resets until the next start.
- **50 MHz only.** The bit time is 33 clocks. The bit rate stays within
  the required ±1.5 % for clocks from 48.76 to 50.24 MHz (-2.5 % / +0.5 %),
  so a board must make 50 MHz with its PLL, as `docs/fpga.md` asks.
- **Waits shortened in the long simulations.** The RTL runs use 0.1 ms
  port resets and 2 ms after SET_ADDRESS (`SHORT_TIMING`). Linux's own
  waits (10 ms resets, 10 ms recovery, 10 ms after SET_ADDRESS,
  `LINUX_TIMING`) run on the model (`test_enumeration_linux_timing`). The
  device's timing does not depend on these waits.

## Verification

- **Reference host** (`sw/pemu/usbhost.py`). It drives D+ and D- like a
  PC's root port:
  - its clock is off by up to ±0.25 %, with ±3 ns of jitter on every edge;
  - its gaps are random within what a host may do;
  - it sends a keep-alive every 1 ms.
  For every reply it checks the turnaround window, the bit rate, the EOP
  width, NRZI, stuffing, PID and CRC. It follows Linux's enumeration order
  and retries NAKed transfers.
- **Scenarios** `usb_device_enum` and `usb_device_robust` run with every
  other scenario on the model and on the RTL (`test/test.py`).
  - `usb_device_enum` enumerates fully, with the RP2350 answering after a
    random delay, so the NAK path is exercised.
  - `usb_device_robust` checks that the device stays silent for tokens to
    another address or endpoint, a bad CRC-5, a bad data CRC and a
    truncated packet, then that it answers normally.
  - Both check the clock-exact numbers in the table above.
- **More model runs** (`sw/tests/test_usbdev.py`): seeds 2-4, the host
  clock at -0.25 % and +0.25 %, the token check values, the decision slack,
  and Linux's real waits (`PEMU_REAL_TIMING=1`, about 3 minutes).
- **Independent decode** (`check_usb_device` in `sw/pemu/independent.py`,
  run by the sigrok workflow). sigrok's `usb_signalling` → `usb_packet` →
  `usb_request` decoders, pinned at libsigrokdecode `71f4514`, decode the
  whole enumeration from the pin trace. They must report:
  - every control transfer with the same request and data bytes the host
    logged;
  - the STALLed vendor request;
  - both bus resets;
  - no errors.
  On the model: 12 control transfers and 2 resets, from about 400,000 samples.
- **Through the FPGA bridge** (`test_cli_usb_device_enumerates`). The same
  enumeration runs with the PC as the host over the UART bridge model, so
  a slow host is covered.
