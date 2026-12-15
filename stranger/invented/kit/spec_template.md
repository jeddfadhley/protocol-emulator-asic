# <NAME>: <one line on what it is>

At most 90 lines. A reader with this page alone must be able to build a
sender and a strict receiver that agrees with yours on every capture,
valid or damaged. Keep these headings; replace the text under them.

## Wires

Wire 0: <name>, idle <0|1>. (Wire 1..3 likewise, if any.)

## Message

The JSON form of one message, every field's range, and the payload bits
one message carries (how to count them).

## Signalling

How bits or symbols are put on the wires, with every duration's nominal
value. Bit and field order.

## Framing

How a message starts and ends; preambles, gaps between messages, stuffing,
checks (exactly how to compute them, with a worked example).

## Timing tolerance

RATE_TOL (all durations together) and the per-edge jitter a receiver must
accept; anything else a receiver must accept.

## Errors

Everything a receiver reports as an error (at least: timing outside the
tolerance, failed checks, a message cut off at the end of the capture).

## Example

One message and its signal, edge by edge, with times.
