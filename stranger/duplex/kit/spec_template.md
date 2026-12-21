# <NAME>: <one line on what it is>

At most 120 lines. A reader with this page alone must be able to build the
asker, the answerer, and a strict capture decoder that agrees with yours on
every capture, valid or damaged. Keep these headings; replace the text.

## Wires

Wire 0: <name>, <one-way, driven by ... | shared open-drain>, idle <0|1>.
(Wire 1, 2 likewise, if any.)

## Request, reply, outcome, exchange

The JSON form of one request (what the asker's user gives), every field's
range, and its payload bits (how to count them). The JSON form of a reply.
The JSON form of the outcome the asker's user gets for each message. The
JSON form of one exchange entry in a decoder's list.

## Signalling

How bits or symbols are put on the wires, with every duration's nominal
value. Bit and field order. The same for the reply.

## Framing and checks

How a request and a reply start and end; checks (exactly how to compute
them, with a worked example).

## Reply window and turnaround

The edge the window is measured from; earliest and latest reply start;
who drives which wire when; when the answerer stays silent.

## Retries

What the asker does after a negative reply and after no reply; gaps
between exchanges; what marks a repeat; when it gives up.

## Timing tolerance

RATE_TOL for each device, the per-edge jitter, and anything else a
receiver must accept.

## Errors

Everything a decoder reports as an error.

## Example

One exchange edge by edge, with times, and one that is retried.
