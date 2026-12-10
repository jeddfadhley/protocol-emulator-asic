# A Mac takes Chronium as a USB keyboard, 10 December 2026

Chronium on the Basys 3 FPGA board ran the shipped keyboard program,
[`usb_ls_hid`](../../../sw/programs/usb_ls_hid.pasm). A Mac enumerated it as "Chronium USB keyboard" at low speed
(1.5 Mbit/s) and took the text it typed into TextEdit. This is an FPGA, not silicon. The session was at the owner's
home, on the owner's Mac.

| Run | What happened | Records |
|---|---|---|
| 211723 | Enumerated (17 control requests, address 1). Typed `hello from chronium`: 38 key reports, all taken by the Mac | [witness](../2026-12-10-usb-keyboard-mac-211723/) PASS · [macOS records](../2026-12-10-usb-keyboard-mac-211723-macos/) · [console](console-211723.log) |
| 212051 | Enumerated. The cable was unplugged about 40 s later and the run was stopped. The tool wrote no witness, so what it typed, if anything, is not recorded. The next run used a longer delay before typing | [macOS records](../2026-12-10-usb-keyboard-mac-212051-macos/) · [console](console-212051.log) |
| 212332 | Enumerated (17 control requests, address 1). Typed the 530 characters of [`art.txt`](art.txt): 1,060 key reports, all taken by the Mac | [witness](../2026-12-10-usb-keyboard-mac-212332/) PASS · [macOS records](../2026-12-10-usb-keyboard-mac-212332-macos/) · [console](console-212332.log) |

Check the two witness folders (commands, raw results, limits, hashes) with
`python3 tools/check_witness.py test/board/2026-12-10-usb-keyboard-mac-211723 test/board/2026-12-10-usb-keyboard-mac-212332`.

Pictures of run 212332: the owner's [screenshot of TextEdit](../../../docs/media/board/usb-keyboard-mac-textedit.png)
and a [29 s clip](../../../docs/media/board/usb-keyboard-mac.mp4) cut from the owner's phone video.

## Who did what

| Job | Done by |
|---|---|
| The USB wire protocol: NRZI, bit stuffing, CRC-16, end of packet, bit timing | One Chronium engine, running `usb_ls_hid` (363 instructions) |
| Every real-time answer: token match, ACK, NAK, DATA0/1, the reply delay, the address switch | The same engine |
| Reading each request and choosing the descriptor bytes | Python on the Mac ([`sw/pemu/usbhid.py`](../../../sw/pemu/usbhid.py)), through the board's USB serial bridge |
| Turning each character into a press report and a release report, and staging them one at a time | The same Python |
| USB host | The same Mac, on another port |

So the Mac played two parts. Its USB port was the host. Its Python stood in for the microcontroller that would sit
next to the chip. The Python is slow next to USB, and the engine answers NAK until a packet is staged.

## Setup

- **Bitstream.** The lock design with one wrapper change: no FPGA pull-ups on JA8, JA9 and JA10
  ([`fpga/basys3/basys3_usb.xdc`](../../../fpga/basys3/basys3_usb.xdc)). The chip's RTL is unchanged. Built by CI
  run 48626628404 on branch `usb-bitstream`. SHA-256 of the file loaded:
  `35fabcd0be4ce2ba9d9860b22b67b4d7df5f01157093185b534127184cf2e1d0`. The command line did not pass `--bit`, so
  the witness ledgers say "not given".
- **Wiring.** D− on JA9, D+ on JA10, GND on JA11, through a USB-C plug with bare wires. VBUS was left unconnected.
  The pull-up from D− to 3.3 V was 1.43 kΩ, made from 2 kΩ and 5 kΩ in parallel. The tool's log prints the nominal
  1.5 kΩ. There were no series resistors beyond the board's own 200 Ω per Pmod pin.
- **Host tool.** Commit 70b4b149, [`tools/usb_keyboard_mac.sh`](../../../tools/usb_keyboard_mac.sh). Procedure:
  [usb-device.md](../../../docs/usb-device.md#bench-procedure-keyboard-on-a-mac).
- **Mac.** Apple silicon, macOS 14.5.

## Limits

- One Mac and one board. The Mac enumerated the board at all three plug-ins. Two runs typed their text and one was stopped. That is not a repeat count.
- An FPGA, not silicon.
- Low speed only. Chronium has no full-speed device program.
- No logic analyser or scope was on the wires. The evidence is what macOS recorded and what TextEdit showed.
- The signal is not USB-compliant: 3.3 V logic pins with fast edges and a single-ended receiver
  ([limits](../../../docs/usb-device.md#limits)).
- The vendor and product IDs, 0x1209 and 0x0002, are a pid.codes test pair. They are for testing only.
- Whether TextEdit shows exactly the text sent was checked by eye, from the screenshot. The witness checks that the
  Mac took every report, not what the Mac did with it.

## What was changed for publication

- The two witness folders are unchanged.
- `*-macos/`: `ioreg-full.txt` is not published (it holds the user name and other devices' serial numbers).
  `system-profiler-usb.txt` and `hidutil-list.txt` keep only the Chronium entries. The Mac's host name is removed
  from `mac.txt`. An empty `system-profiler-usbhost.txt` is left out. `usb-log.txt`, `ioreg-before.txt`
  and `ioreg-after.txt` are as recorded.
- Console logs and `console.txt`: private scratch paths were made relative and colour codes removed.
- The clip: the phone video is 33 s. The clip keeps its first 0.7 s, which shows the board, then the typing from
  4.6 s to the end, cropped to the TextEdit window. The pan across the desktop is cut and the sound is removed.
  Nothing is sped up. The screenshot is as taken, with its metadata removed.
- The bitstream file itself is not in the repository.
