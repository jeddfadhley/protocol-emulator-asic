# DRAFT declaration: CAN receive, chosen frames, TI C2000 sender (written before the run, 14 Dec 2026)

**DRAFT.** It becomes the declaration once the owner has read it and it is pushed with the date and time it was
fixed. Until then nothing has run.

Why this row exists: the 14 Dec matrix row "CAN receive, chosen frames" ([can-rx](2026-12-14-can-rx.md)) was
**not run**, because no adapter in the kit could send frames of our choosing. This is a **new row** with a different
sender and a different tool, declared before it runs. The 12 Dec declaration stays as it is (not run).

Row: a real CAN controller sends a declared list of standard frames, and Chronium `can_rx.pasm` decodes and
acknowledges each one. The controller is the TMS320F28379D's CAN-A (TI D_CAN) on a LAUNCHXL-F28379D LaunchPad, at
logic level on a one-wire wired-AND bench bus with **no transceivers**. This is the topology of the 14 Dec CAN rows,
with a 2.2 kΩ pull-up where they used 4.7 kΩ. Tool: `pemu.can_chosen` (`sw/pemu/can_chosen.py`, branch
`can-chosen` @ `9fe341aa`).

**Limit, stated up front:** there is no differential physical layer (no CANH/CANL, no transceiver), which is outside
ISO 11898-2 for any controller, as on 14 Dec. The row shows Chronium's CAN protocol logic against a real
controller's. It does not show a CAN physical layer. The Chronium program is `can_rx.pasm`, unchanged, with setup and readback as in
`pemu.can_peer rx` (`setup_rx`, the packet-RAM readback, `pemu.can.rx_decode`).

Why `can_rx` and not `can_rx_line`: in `can_rx` the engine program does all of the receiving. It hard-syncs and
resyncs, removes stuff bits, checks the CRC-15 and the CRC delimiter, and drives the ACK. `can_rx_line` hands bit
timing and destuffing to the v5 line helper and does not check the CRC delimiter (its documented accepted subset).
`can_rx` is also the program the 12 Dec row named. Neither program takes extended or remote frames. Both kinds are
left out of the list: an unacknowledged frame would be retransmitted until the sender gives up.

- **Sender firmware: written for this row** (`sw/c2000_can_sender/`, TI C2000Ware 5.02.00.00 driverlib,
  ti-cgt-c2000 25.11.1.LTS; banner `chronium-can-sender 2 cana-gpio4-od`). Image `image/can_sender.out` (flashed)
  and `image/can_sender.hex`, the Intel-hex form of the same image. The hex is path-independent: SHA-256
  `bff4926c7e3c3a43bb4a5da168b38c2b30a6f98a033038bbc7a3dfd6eaaf9e44`. The `.out` at `9fe341aa`: SHA-256
  `4ffb8223974535ed1a8eed86a1242ebef9371516ec1c5f2307733ebcaa89057a`. The sending,
  the CRC, the stuffing, the ACK check and the retransmission are TI's CAN controller. The frame table and the
  reporting code are ours.
- **Frames:** 24 standard data frames from seed **20261214** (`can_chosen.declared()`, `can_chosen.py:84`),
  compiled into the firmware as `frames.h`. The test `tests/test_can_chosen.py` checks that the file equals the
  generator. DLC 0 to 8 each appear at least twice. The IDs are distinct and include 0x000 and 0x7EF. The data is
  random or stuff-heavy (00…, FF…, 55AA…, 00 01 02…). Before sending, the tool reads the firmware's table (`L`)
  and refuses to send unless it equals the declared list. The list, in order:

  ```
  562#0307CB0D  648#  000#000102030405  7E1#000000  42F#17CFC8AC7A1FB0  66C#FF  508#5794D19E2C  07F#BC634533FEB9
  610#55AA55AA55AA55AA  7CD#FFFFFFFFFFFFFF  795#000000  1BB#55AA  54E#00010203  199#0001020304  48C#8A  517#5023BC
  0E2#  284#35E49559  3A0#FF  72B#55AA55AA55AA55AA  589#  4E6#19A3  7EF#B8  1B9#55AA55AA55
  ```
- **Sender behaviour:** CANTXA on GPIO4 (J4 pin 36), open-drain; CANRXA on GPIO5 (J4 pin 35), no pull-up.
  500 kbit/s, sample point 80 %, automatic retransmission on. The frames go out in table
  order with a fixed **250 µs** gap after each acknowledged frame, and nothing is printed until the last one. A
  frame still unacknowledged after **20 ms** is given up and the run stops (`abort=k`). While each frame is pending,
  the firmware polls the transmit error counter (TEC, +8 per ACK error) and reports `done N tec_start tec_max
  tec_end rec_end abort`.
- **Bus** (`--bus logic-level`; wiring card in `sw/c2000_can_sender/README.md`): one bus wire. Chronium JA7
  (pin 4, TXD) and LaunchPad J4 pin 36 (GPIO4, CANTXA) each connect through a 1N5819 Schottky diode, cathode
  (stripe) at the TX pin and anode at the bus. A **2.2 kΩ** pull-up runs from the bus to 3.3 V (Basys 3 JA6). The
  bus goes to Chronium JC3 (pin 11, RXD) and to LaunchPad J4 pin 35 (GPIO5, CANRXA). GND: JA5 ↔ J2 pin 20. There are
  no other nodes, and J12 (the on-board transceiver) is unconnected. *Different from 14 Dec:* 2.2 kΩ instead of
  4.7 kΩ (those resistors are in use on the I2C bus). The stronger pull-up makes the recessive edge faster. Bit-timing
  check: with 2.2 kΩ and about 300 pF the edge reaches 2.0 V in about 0.55 µs, and Chronium samples at 1.48 µs. In
  the dry run with this edge modelled (`--dry-rise-ns`) the result is GO up to 1400 ns and NO-GO at 1600 ns. Static
  check before the run, as on 14 Dec: the bus idles at about 3.3 V, and JA7 low reads JC3 = 0. The note records the
  diode part, the pull-up value and the static check. The LaunchPad is powered from USB (JP1/JP2/JP3 fitted), S1 is
  set to boot from flash (1 up, 2 up, 3 down), and the board is reset with S3 just before the run.
- **Serial to the sender:** the XDS100v2 virtual COM port (SCI-A), or, if macOS shows no port for it, a 3.3 V
  USB-UART on SCI-B (J1 pin 3 = GPIO19 RX, pin 4 = GPIO18 TX). The firmware answers the same way on both. The note
  says which was used.

## Command (run A)

```
cd sw    # worktree at the commit named above
python3 -m pemu.can_chosen --bus logic-level --bit <lock .bit> --peer-port <LaunchPad serial port> \
    --peer-fw-image c2000_can_sender/image/can_sender.hex \
    --note "run A; LaunchPad reset (S3) before the run; serial via <XDS100 VCP | CP2102 on SCI-B>; diodes 1N5819, pull-up 2.2 kOhm; static check passed; HEAD <sha>"
```

`--peer-fw-image` hashes the hex into `run.json`, so the run is tied to the image. Flashing uses the `.out` from the
same commit; the hex is its byte image.

## GO rule (as the code implements it)

`can_chosen.py:397-399`:
`go = table_ok and done is not None and peer_sent == 24 and peer_abort == -1 and peer_tec_start == 0 and peer_tec_max == 0 and errors_reported == 0 and order_ok`

- `table_ok`: the firmware's `L` listing equals the declared list. If it does not, the tool stops before sending
  (`:366`).
- `done is not None`: the sender printed its `done` line within 2 s + 24 × 21 ms of `G` (`:181`).
- `peer_sent == 24`, `peer_abort == -1`: every frame was acknowledged, and none was given up.
- `peer_tec_start == 0`, `peer_tec_max == 0`: the transmit error counter was 0 at the start and never rose. The
  sender had no ACK error and no other transmit error, so nothing was retransmitted.
- `errors_reported == 0`: no `can_rx` record ended in the error status (0xFFFE) or failed to decode (`:386`).
- `order_ok`: the frames Chronium decoded, read from its packet RAM after `done`, equal the declared list exactly:
  IDs, DLC, data and order, with none missing and none extra (`:391`). A frame the sender repeated would show up
  here as extra.

`--dry` runs the same code on the Python model with a simulated retransmitting sender, and gives GO.
`--dry-miss-ack 5`, where the sender misses Chronium's ACK once on frame 5, gives NO-GO (TEC 8, one repeated
frame). Dry runs are not results; their witness says DRY.

## Table cell

GO → nine-protocols table, row **CAN**, receive role → `Real device`. What happened: "24 declared frames from a TI
C2000 CAN controller (TMS320F28379D) decoded and acknowledged on a logic-level bench bus (off-spec, no
transceivers), 500 kbit/s, no retransmission". The cell must not claim a CAN physical layer or transceivers. The cell must not claim extended IDs, remote frames, error frames or other bit rates. It must not
call the sender firmware stock (the table and reporting code are ours; the CAN controller is TI's). NO-GO → the
cell stays as the bridge row leaves it, and the write-up names the FAIL.

## Record rules (as every 14 Dec row, with the two additions marked)

- **Result of record:** the first *complete* run of the command above. A run is complete when the tool has printed
  its final `GO` or `NO-GO` line and written its witness folder. Every complete run is published, whatever it says.
- **Harness fault** (not a FAIL; the witness is kept and labelled `harness fault`): the run stopped on the Mac ↔
  Basys 3 USB link (`pemu.fpga.LinkError`, shown as "NO-GO: <message>"; the message decides, not the word NO-GO);
  a Python traceback before the verdict line; or the tool refused to start (argument error, serial port missing,
  bitstream load failed). *Addition:* "NO-GO: the sender's frame table is not the declared list" is also a refusal
  to start, because nothing was sent (wrong port or wrong image).
- **FAIL:** every other NO-GO. That includes a missing `done` line, an abort, a TEC above 0 (*addition:* a TEC that
  was not 0 at the start too: the LaunchPad was not reset), a can_rx error, a missing, extra or reordered frame, and
  a wiring mistake found afterwards.
- **Reruns:** allowed after a harness fault, or after a FAIL whose cause is found and fixed. Each rerun carries
  `--note "rerun N: <reason>"` and gets its own witness folder; the earlier folder stays published next to it. If
  the result of record is a FAIL and a rerun is GO, the write-up says both ("FAIL, then GO on rerun N after
  <cause>").
- **Changes:** a different command, GO rule, frame list, bitstream or sender image after the first run is a new row
  with a new declaration, not a rerun.
- **Bitstream:** the lock bitstream, SHA-256 `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f`, given
  with `--bit`.
- The tool's own code is the rule. Nothing in the tool or firmware changes between this declaration and the run
  (branch and commit named above). `git rev-parse HEAD` goes into `--note`.
