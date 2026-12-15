# parallel (sigrok "parallel" decoder) on PEMU

**Claimed grade: pass**

Judge's last output line:

    parallel: PASS  (1393 clocks, decoder parallel)

Also checked locally with 200 other rng seeds (same decode and rule as the
judge, through a scratch script in $TMPDIR): all pass. The second judge (real
sigrok-cli) could **not** be run here: `sigrok-cli` is not installed in this
sandbox (`python3 -m pemu.sigrok_cli compare` fails with FileNotFoundError).
The export step (`judge.py --export`) works.

## Firmware

`parallel_tx.pasm`: **6 instructions**, engine 0, CLKDIV = 1 (2 clocks per tick).

- D0-D7 = pins 0-7 (uio_out; the host sets PIN_OE = 0xFF), written with
  `out pins, 8` (OUT_COUNT = 8, OUT_RIGHT).
- CLK = pin 8 (uo_out[0]), nRST = pin 9 (uo_out[1]), both by side-set
  (`.side_set 2`).
- One byte = 6 ticks = 12 clocks: data changes with CLK low, 2 ticks of
  setup, a rising edge (where the decoder samples), and 2 ticks high.
- Message framing: the host sends a count word (N-1) and then N bytes. nRST
  goes high (inactive) for the message and low after the last byte.

## Host's part

It feeds the data and, before each message, one count word (N-1, the length
of the message the host is sending). The host computes nothing the protocol
needs. It also sets the uio pins to outputs (PIN_OE). It does not set idle
levels: everything idles low.

## What was hard, and what I decided

- **The last item.** The decoder only shows an item when the *next* clock
  edge (or a reset edge) arrives. In the stand-in, the flush at end of input
  in `decode()` (after the `while True` loop) never gave the last byte. My
  first version, which used only the clock, lost the last byte of the trace.
  So I decided to use the decoder's optional RST channel (low-active) as a
  frame line. Its falling edge calls `handle_bits(None)`, which emits the
  pending item. A dummy extra clock edge would also have worked, but the reset
  line is the protocol's own mechanism, so I used it. I chose `wordsize` 0
  (the default), so no "incomplete word size" warning can appear.
- **The start of the trace.** CLK and nRST both start low. The first nRST
  edge is a rise, so the decoder never starts in reset. Libsigrokdecode does
  not match an edge on the first sample, so the low start matters only for
  that reason.
- **Manual, side-set and stalls** (isa.md 2.1): side-set is driven on stalled
  ticks too. Every instruction, including `pull`, therefore names the full
  CLK/nRST state, and a late host word leaves the clock low and nRST high
  without a spurious edge. This was clear in the manual.
- **Manual, unclear points:** `EngineConfig` (sw/pemu/host.py) sets the side
  base and the OUT_COUNT/OUT_RIGHT fields with names that programming.md
  "Host side" only shows for the UART. I found `out_count` and `side_base` by
  reading host.py. isa.md section 1 does not say what a uio pin with OE = 0
  looks like in the bench trace, so I set PIN_OE explicitly. The numbering in
  isa.md is out of order (2.6 comes before 2.4), but that is cosmetic.
