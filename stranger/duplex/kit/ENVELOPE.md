# The envelope: what the invented two-way protocol must fit

Your protocol will be built by other people, on hardware you know nothing
about, from your SPEC.md alone: one team builds the device that asks, another
the device that answers. These limits are fixed for the round.

## Two devices, a request and a timed reply

- Two devices. The **asker** sends a request; the **answerer** must reply
  inside a reply window. Name them as you like.
- The answerer's reply must depend on the request: at the least it accepts or
  rejects the request by a check that the answerer has to compute (a positive
  and a negative reply, or a reply and silence), and it may carry values.
- **The reply window.** The spec names one edge of the request (usually its
  last) and gives the earliest and the latest time, measured on the wires
  from that edge, at which the reply's first edge may come. The latest time
  is a hard deadline: a later reply is an error. You choose the numbers; the
  earliest is at least 1 us after the named edge and the window is at least
  2 us wide. The spec also says when the answerer must stay silent.
- **When it goes wrong.** A request damaged on the way (its check fails) and
  a reply that never comes are normal operation, not capture errors: the
  spec says exactly what the answerer does with a bad request, and what the
  asker does after a negative reply and after no reply (for example: send it
  again, how soon, how many times, and what marks a repeat). The asker's
  user is told the outcome of each message; the spec gives that outcome's
  JSON form.

## Wires and levels

- 1 to 3 wires. Each wire is one of:
  - **one-way**: driven push-pull by one device only (say which), or
  - **shared**: open-drain with a pull-up. It idles at 1; a device may only
    pull it to 0 or release it; a released wire reads 1 at once. If both
    pull, it reads 0. The spec says who may pull when (the turnaround).
- Each wire has an idle level, shown before the first request, between
  exchanges, and after the last.

## Time

- Captures are sampled at 50 MHz: one sample every 20 ns.
- No wire changes twice within 500 ns (25 samples), at any timing the spec
  allows, whoever drives it.
- Every duration has a nominal value and a tolerance. Each device has its
  own clock: **all of one device's durations together** may be off by up to
  `RATE_TOL` (at least 2 %, your choice above that), independently for the
  two devices, and **each edge** by a further jitter of at least 40 ns (2
  samples). A receiver of either side must accept anything inside the
  tolerance, and the spec must say what is outside it.
- Where the spec relates edges on different wires, the margin is at least
  200 ns.

## Messages

- A request is what the asker's user wants to carry: values, not wire bits.
  The spec defines its JSON form exactly. At most 64 payload bits per
  request and at most 32 per reply.
- A test is 8 to 16 messages; with every repeat and gap the whole session
  fits in 4,000,000 samples (80 ms).

## What a capture decoder returns

A capture holds every wire for a whole session. A strict decoder returns
`(exchanges, problems)`. `exchanges` has one entry per request seen on the
wires, in order, repeats included; the spec defines the entry's JSON form
exactly. It must show the request's values (or that its check failed) and
what reply followed (which reply, its values, or none). `problems` is empty
only if everything in the capture is allowed by the spec.

## Errors

The spec must say what a decoder reports as an error, at least: timing
outside the tolerance, a reply before the window opens or after the
deadline, a reply the spec does not allow for that request (accepting a
request whose check fails, rejecting a good one, replying where silence is
required), anything driven when the spec says the device is silent, and a
request or reply cut off at the end of the capture.

## Novelty

The protocol must not be an existing one, or an existing one with only its
constants changed. Name the nearest known protocols in NOTES.md and say how
yours differs.
