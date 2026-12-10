# A USB low-speed device on Chronium

## At a glance

- Chronium is a USB 1.1 low-speed device (1.5 Mbit/s) on two general pins, with no USB hardware. It has endpoint 0 only and uses the vendor class.
- One engine (`sw/programs/usb_ls_dev.pasm`, 346 words) makes every real-time decision. It matches each token's address and endpoint, checks the CRC-16 of received data, and chooses ACK, NAK, STALL or DATA0/1. It encodes its own packets: NRZI, bit stuffing, CRC-16 and the end of packet.
- The host (the RP2350, or a PC through the FPGA bridge) only reads each 8-byte request and stages the descriptor bytes. Until it has done so, the chip answers NAK.
- Every reply starts **117 clocks (3.51 bit times)** after the host's end of packet. The allowed window is 2 to 6.5 bit times. The 117 is the same in every run on the model and on the RTL.
- Tested in simulation with a reference host that follows Linux's enumeration order. sigrok's USB decoders check the result independently. As a keyboard it has typed to a Mac from the FPGA board: two runs on one Mac, 10 Dec 2026 ([records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)). The vendor device has not been plugged into a real PC.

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

## HID keyboard

`sw/programs/usb_ls_hid.pasm` (363 words) makes the same device a USB
boot keyboard that types text. It is `usb_ls_dev` with an interrupt IN
endpoint 1. The host side is `sw/pemu/usbhid.py`. No chip change.

**Endpoint 1 in the engine.** The token check value P for an address makes
that address's endpoint 0 token leave `0x800D`. The same P makes its
endpoint 1 token leave `0x8623`, for every address: the CRC is affine, so
the difference between the two tokens maps to a fixed difference in the
residue (`test_endpoint1_residue` checks six addresses and every single-bit
error). The engine therefore needs one more compare:

- While the token's bits arrive, the PID handler reads RAM 7 (`0x8623`)
  into the MAC unit's RDQ for an IN, or RAM 1 (`0x800D`) for a SETUP or
  an OUT. The `0x800D` value never matches here, because the first compare
  has already ruled it out, so only an IN can reach endpoint 1.
- After the EOP, a residue that is not `0x800D` is compared with RDQ.
- An IN to endpoint 1 gets the staged packet only if flag 6 is set (the
  host says "the staged packet is endpoint 1's"), the TX FIFO holds it, and
  no SETUP is pending. Otherwise it gets NAK, which is the normal answer of
  a keyboard with no key change.
- An IN to endpoint 0 gets NAK while flag 6 is set.

Endpoint 1 replies take the same 117 clocks. The engine still waits at
`turn` for at least 19 clocks before every reply. The test requires 15.
On seed 3 the smallest wait for an endpoint 1 DATA reply is 29 clocks
(`test_decision_slack` in `sw/tests/test_usbhid.py`).

**Host side.** One TX FIFO serves both endpoints, so the host never stages
for both at once.

- **Staging a report.** A key report goes out only when the device is
  configured and nothing for endpoint 0 is staged or waiting for its ACK.
  The host sets flag 6 first, then moves the words.
- **Report taken.** A host ACK while flag 6 is set belongs to endpoint 1.
  The report has been taken, so the DATA0/DATA1 toggle flips.
- **SETUP while a report is staged.** The engine NAKs every IN while the
  SETUP is pending, so the report cannot leave any more. The host flushes
  it, answers the SETUP, and sends the same report later with the same
  toggle.

Each character is a press report followed by an all-zero release report,
in the US layout. Upper case and shifted symbols use left Shift.

**Descriptors.**

- Device: class 0 (the class is given at the interface), bMaxPacketSize0 8.
- Configuration (34 bytes): one interface (class 3, subclass 1 boot,
  protocol 1 keyboard), the HID descriptor (HID 1.11), and endpoint `0x81`
  (interrupt, 8 bytes, bInterval 10 ms).
- Report descriptor: the 63-byte boot keyboard descriptor of HID 1.11,
  Appendix E.6.
- Strings: "Chronium project", "Chronium USB keyboard", "0001".

**The VID/PID is a placeholder.** `0x1209`/`0x0002` is a pid.codes test
PID, reserved for private testing. It must not be used on a device that is
redistributed. Replace `PID_` in `sw/pemu/usbhid.py` with an allocated PID
before the keyboard is shown in public.

**Requests answered.**

| Request | Answer |
|---|---|
| GET_DESCRIPTOR device, configuration, string | the descriptor, cut to wLength |
| GET_DESCRIPTOR HID (`0x21`) or report (`0x22`), at the interface | the descriptor, cut to wLength |
| SET_ADDRESS, SET_CONFIGURATION, SET_IDLE, SET_PROTOCOL, SET_INTERFACE, CLEAR_FEATURE (endpoint) | empty status. SET_CONFIGURATION and CLEAR_FEATURE on `0x81` reset the toggle to DATA0 |
| SET_REPORT | the engine ACKs the 1-byte LED report; empty status. The host reads the LED byte from RAM 24 |
| GET_STATUS, GET_CONFIGURATION, GET_INTERFACE, GET_IDLE, GET_PROTOCOL, GET_REPORT | 2 bytes of zero, the configuration, 0, 0, 1 (report protocol), no keys down |
| anything else (device qualifier, vendor requests) | STALL |

**Tests.**

- **Scenario `usb_hid_keyboard`.** It runs with every other scenario on the
  model and on the RTL (`test/test.py`). The reference host's
  `hid_keyboard` script does the following:
  - reads the device descriptor with 8 bytes first, then all of it;
  - reads each string with wLength 2, then in full;
  - sends the HID class requests and SET_REPORT;
  - checks that an unknown request STALLs;
  - polls endpoint 1 every 1 ms until "Chronium" has been typed, sending
    a second SET_REPORT in the middle of the typing;
  - checks that the next two polls are NAKed.

  The reports must be exactly the press/release pairs for the text, each
  taken once, with alternating toggles. Every reply must start 117 clocks
  after the host's EOP. A real host polls every 8-10 ms. The 1 ms period
  only keeps the RTL run short.
- **`sw/tests/test_usbhid.py`.** Seeds 2 and 3 run with a slower RP2350.
  Each must find a report staged when a SETUP arrives. The file also checks
  the endpoint 1 residue, the descriptors, the key map, the program layout
  and the decision slack. With `PEMU_REAL_TIMING=1` it also runs Linux's
  10 ms waits with 10 ms polling (about 2 minutes).
- **Independent decode.** `check_usb_hid` in `sw/pemu/independent.py`
  runs sigrok's `usb_request` decoder. It must decode every control
  transfer (the HID requests included), the STALL, and the 16 key reports
  (sigrok labels interrupt INs "BULK").
- **Through the FPGA bridge.** `test_cli_usb_keyboard_types` runs
  `pemu.fpga usb-keyboard Hi` against the bridge model.

## Bench procedure: keyboard on a Mac

Done on 10 Dec 2026: the Mac enumerated the keyboard and took the text it typed, in two runs
([records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)). The enumeration of the vendor device (above) was skipped. It needs the same wiring.

**Wiring.** Use the wiring shown above, with three differences for the
Basys 3:

- **No extra series resistors.** The board already has 200 Ω in series
  with every JA pin (`docs/fpga.md`, section on pins). With 200 Ω, D-
  driven low against the 1.5 kΩ pull-up sits at about 0.38 V
  (3.3 × 200 / 1700). Adding 33 Ω would raise it further.
- **The D+ pull-up.** Build the bitstream without `PULLTYPE PULLUP` on
  `JA[7]` (G3): `make XDC=basys3_usb.xdc` in `fpga/basys3` uses a copy of the constraints with no pull-up on JA8 to JA10.
- **Use a hub.** Put a cheap USB 2.0 hub between the Mac and the cut
  cable, so that a wiring mistake damages the hub and not the Mac. VBUS
  (red) stays unconnected.
- **A USB-C port needs a CC resistor.** A Mac's USB-C port turns on 5 V
  and its USB data lines only after it sees a 5.1 kΩ pull-down (Rd) from
  CC to GND in the plug (USB Type-C specification, "Rd"). A USB-C
  plug to bare-wire adapter made for powering things usually has one: with
  only the adapter plugged in, red to black should read about 5 V. If it
  reads 0 V, the Mac will never see the device; use a USB-C hub or a USB-C
  to USB-A adapter and a cut USB-A cable instead.
- **The pull-up from parts to hand.** 1 kΩ + 1 kΩ in series, in parallel
  with 10 kΩ ∥ 10 kΩ, is 1.43 kΩ, inside the 1.425-1.575 kΩ of USB 2.0
  section 7.1.5.

Unplug the cable before the Mac sleeps.

**One command.** `tools/usb_keyboard_mac.sh --bit FILE.bit "text"` does
steps 1 to 7 below: it checks the board, the chip ID and the clock, records
the macOS USB log, runs `usb-keyboard`, closes the Keyboard Setup
Assistant and brings a TextEdit window to the front once the Mac has
configured the keyboard, then saves `ioreg`, `system_profiler` and
`hidutil` output next to the witness folder (as `<folder>-macos`).

**Run.**

1. Load the bitstream and run `python3 -m pemu.fpga check`. The clock must
   be 50 MHz.
2. Open TextEdit with a new document.
3. Run `python3 -m pemu.fpga usb-keyboard "Chronium typed this" --delay 10`,
   then plug the cable into the hub. The window lists each request as
   macOS sends it. After SET_CONFIGURATION it waits 10 s before typing.
4. On a Mac laptop with Apple silicon, macOS first asks "Allow accessory
   to connect?" for a new USB device (System Settings, Privacy & Security).
   Nothing enumerates until you click Allow.
   macOS may then open the Keyboard Setup Assistant for an unknown keyboard.
   Close it (or film it: it shows that macOS saw a keyboard). Then click
   into the TextEdit window before the 10 s are over.
5. The line should appear in TextEdit. The command then prints
   `typed 'Chronium typed this': 38 reports taken ...`. Run it three
   times: the test passes if all three lines appear with no wrong or
   missing character.
6. Check how macOS sees the device:
   - `system_profiler SPUSBDataType` (on macOS 15 and later also
     `system_profiler SPUSBHostDataType`) should list "Chronium USB
     keyboard", Vendor ID `0x1209`, Product ID `0x0002`, speed "Up to
     1.5 Mb/s", manufacturer "Chronium project".
   - System Information (Apple menu, About This Mac, More Info, System
     Report, USB) shows the same.
   - `ioreg -p IOUSB -l -w0 | grep -i -A25 "Chronium USB keyboard"` shows
     the descriptors macOS read.
   - `hidutil list | grep -i 0x1209` lists it as a HID device (keyboard
     usage page 1, usage 6).
7. For the record, capture the system log while plugging in:
   `log stream --style compact --info --predicate 'senderImagePath CONTAINS[c] "IOUSBHost" OR senderImagePath CONTAINS[c] "AppleUSB"'`
   (no `sudo` needed). Afterwards, `log show --last 5m` with the same
   predicate recovers it.
   Save it with the `usb-keyboard` window, the date, the commit and the
   bitstream hash.

**If it fails.**

- **Nothing in the window.** Check the 1.5 kΩ, the D+ pull-up fix, and
  swap D+/D-.
- **A STALL for a request macOS needs.** The window shows a request that
  ends in "(STALLed)" and the device is not configured. Add the request to
  `HidKeyboard.answer` in `sw/pemu/usbhid.py`. This is host-side only.
- **Enumerates but types nothing.** Check that the window reached
  "configured" and that TextEdit had the focus.
- **Repeated letters.** macOS's key repeat started because a release
  report was late (see Limits). Lengthen the key repeat delay in System
  Settings, Keyboard, and retry.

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
- **Keyboard: one report in flight, at the host's speed.** The PC (over
  the UART bridge) or the RP2350 stages each report after the previous
  one's ACK. If the bridge is slow, a key stays down until its release
  report is staged. If that takes longer than macOS's key repeat delay,
  the letter repeats. The bridge's round-trip time on the Mac has not
  been measured. The keyboard does not retransmit a report whose ACK was
  lost, and it has no remote wakeup.
- **Endpoint 0 only, 8-byte packets** (`usb_ls_dev`). OUT data longer than 8 bytes would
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
