# On-grid: results (PARTIAL, engine-level harness only)

Status: engine-level run finished (engine.json, table.py output below).
Still running when this was written: scenario runs on the model (chip.py,
run_all.sh / run_chip2.sh) and the 5-scenario RTL cross-check (run_rtl.sh,
ongrid_rtl.py). Re-run `python3 scratchpad/ongrid/table.py` when chip.json,
chip2.json and rtl_crosscheck.json exist.

Verdict rule: DEFINITION.md (B from the program text, |Phi| <= min(3, B/2)
per anchor site and channel). "env" = environment anchors only; "frame" =
also re-anchored at each explicit pull (meaningful for clocked buses and
byte-framed lines only).

Engine-level counts (47 configurations):
- pass at env anchors, B >= 4: can_rx, can_rx_line, can_tx, dht22, hdlc_tx,
  irda_tx, irda_tx_min, pdm_mic, prbs_tx, spi_master, swd, uart_tx,
  uart_tx_min, vga_plasma, vga_sync (15)
- pass only with frame anchors: dali, dshot, eth_tx, eth_tx_fcs, jtag,
  vga_pixels (6); lin passes with frame anchors in the LIN scenarios
- fine grid (B <= 3, true but says nothing): dac, i2s, qspi_read, spi_fast,
  usb_ls_tx, vga_scene, replay_ir; followers (fixed latency after the
  input event they wait on): ps2_host, reflex, spi_device
- fail, data is a time (by design): drums, edges, replay, synth, tone
- fail, bit length depends on the data: ws2812 (a 1 is 11 ticks, a 0 is 10),
  ws2812_bridge, onewire (reset command inserts a non-multiple of the slot)
- fail with constant data too (cadence not a uniform B grid, not data):
  i2c_master, smbus_pec (9-tick bit when SCL is not stretched, plus byte
  overhead; the harness's SCL input is not tied to the output, so the
  scenario run is needed), mdio (preamble-to-header shift), sd_cmd (byte
  overhead; data cannot move its edges at all per timing.py)
- not driven by the engine harness (0 edges): usb_ls_dev, usb_ls_hid,
  vga_car, lin; usb_ls_dev produced ~4200 edges per enumeration in the
  scenario run, verdict pending.

Static check (sketch, not implemented): timing.py already gives, per anchor
and write site, offsets as constants and c + g*k terms over all data paths.
Residues mod B follow directly (g % B == 0 gives one residue). Missing:
edge-awareness (side-set is written every tick, so the state must carry the
last constant side/set value to tell an edge from a rewrite) and chaining
across stall-capable instructions that do not stall (arrival residue must be
single-valued). Estimate 1-2 days with tests against this harness.
