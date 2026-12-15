# example 8N1: organiser's harness example (not part of the round)

## Wires
Wire 0: TX, idle 1.
## Message
One byte, 0-255, as a JSON integer. 8 payload bits.
## Signalling
115,200 baud: start bit 0, eight data bits LSB first, stop bit 1.
## Framing
Bytes follow each other with 0 to 3 idle bit times.
## Timing tolerance
RATE_TOL 2 %, edges +-40 ns.
## Errors
Start or stop bit wrong, an edge more than 8 % of a bit off the grid, a cut-off frame.
## Example
0x55: low 8.68 us, then alternating bits LSB first, stop high.
