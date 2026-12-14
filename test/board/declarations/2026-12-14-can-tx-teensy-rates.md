# Declaration: CAN TX at 250 kbit/s and 1 Mbit/s, Teensy 4.0 FlexCAN peer (written before the runs, 14 Dec 2026)

Why this row exists: the [Teensy CAN TX row](2026-12-14-can-tx-teensy.md) ran at 500 kbit/s only. It went GO on rerun 3, after a reversed diode and shifted breadboard rows; those FAILs stay published. `pemu.can_peer` also supports **250 kbit/s and 1 Mbit/s** (`RATES`, `can_peer.py:59`; 125 kbit/s is not in the tool, so it is not run). These are two new runs at those rates, declared before they run.

Everything is as the Teensy CAN TX row (tool `pemu.can_peer` on main, the same worktree and commit as that row's runs, lock bitstream, 20 random standard frames, the same GO rule: every frame ACKed as Chronium sees it, and the peer logged exactly the frames sent, in order), except:

- **Peer images:** `can2_peer.ino` with only the bit rate changed (the `setBaudRate` argument and the ready line). Each is written for this row and published with the witness.

  | Rate | Image | SHA-256 |
  |---|---|---|
  | 250 kbit/s | `can2_peer_250000.ino.hex` | `726e02441bec0f54d89339404bb696c58def8c1bf48d8957f623b533a5bc06a3` |
  | 1 Mbit/s | `can2_peer_1000000.ino.hex` | `297373ce78b1a9769eedc7dd62a8bae507f3244a05882c362f37d14a136d509d` |

  Sources: `can2_peer_250000.ino` `33ef402e…98a88f`, `can2_peer_1000000.ino` `ab9c70f9…c30ba`.
- **Bus:** the logic-level diode bus (1N5819 ×2, 4.7 kΩ pull-up to 3.3 V), wired as before. An off-record static check (Chronium drives JA7 low and high, JC3 must follow) runs before the first run, as it did before rerun 3.
- **Prediction, stated before the runs:** 250 kbit/s GO. 1 Mbit/s **at risk**: the bus rises through the 4.7 kΩ pull-up into the diodes' and the wires' capacitance, and at 1 µs per bit (sample point at 76 %) a slow rising edge can be read as dominant. A 1 Mbit/s FAIL from rise time is a FAIL of this bench bus. It is published, and the resistor is not changed for a rerun (a different bus is a new row).

## Commands (in this order; Teensy reflashed with the matching image before each)
```
cd sw
python3 -m pemu.can_peer tx --frames 20 --rate 250000 --bus logic-level --bit <lock .bit> --peer-serial <teensy port> \
    --peer-fw-sha 726e02441bec0f54d89339404bb696c58def8c1bf48d8957f623b533a5bc06a3 --note "250 kbit/s; peer Teensy 4.0 FlexCAN can2_peer_250000 (written for this row); diode part: 1N5819, 4.7 kOhm pull-up; HEAD <sha>"
python3 -m pemu.can_peer tx --frames 20 --rate 1000000 --bus logic-level --bit <lock .bit> --peer-serial <teensy port> \
    --peer-fw-sha 297373ce78b1a9769eedc7dd62a8bae507f3244a05882c362f37d14a136d509d --note "1 Mbit/s; peer Teensy 4.0 FlexCAN can2_peer_1000000 (written for this row); diode part: 1N5819, 4.7 kOhm pull-up; HEAD <sha>"
```

## Table cell
Each GO adds its rate to the CAN transmit cell's real-device evidence ("on a logic-level bench bus (off-spec)"). A NO-GO adds nothing, and the FAIL is published.

## Record rules
The same as every 14 Dec row (see the [Teensy bridge row](2026-12-14-can-uart-bridge-teensy.md#record-rules-the-same-for-every-14-dec-row)).
