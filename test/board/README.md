# Board runs as witness folders

Each folder is one run of Chronium on a board: the raw captures and logs, sigrok-cli's decodes, the exact commands (`run.txt`), the commit, bitstream SHA-256, board and probe (`ledger.txt`), each datasheet or protocol limit next to the value measured from the raw files (`witness.json`, `README.md`), and `SHA256SUMS`. Format: `sw/pemu/witness.py`.

```
python3 tools/check_witness.py             # every folder here
python3 tools/check_witness.py --control   # and copies broken on purpose, which must fail
```

The check re-hashes every file, re-measures every limit, re-decodes every capture with sigrok-cli (with the decoders at the pinned commit: `SIGROKDECODE_DIR`, see `.github/workflows/witness.yaml`) and recomputes every verdict. Without sigrok-cli it says so and judges the recorded decodes.

| Folder | Run | Verdict |
|---|---|---|
| [2026-12-09-suite](2026-12-09-suite/) | self-tests, X-ray, demo-all with lockstep, BERT (2 x 65M bits) | PASS |
| [2026-12-09-suite-hostbug](2026-12-09-suite-hostbug/) | the first X-ray runs, failed on a host-tool bug since fixed (kept) | FAIL |
| [2026-12-09-capture](2026-12-09-capture/) | ten protocols decoded by sigrok-cli; payloads all PASS; WS2812 low times outside the datasheet's +-150 ns (firmware fixed in d41a6622; recaptured in 2026-12-09-capture-ws2812) | FAIL |
| [2026-12-09-capture-ws2812](2026-12-09-capture-ws2812/) | WS2812 recaptured after the fix, two runs: colours match, T0H/T1H/T0L/T1L inside the WS2812 and WS2812B windows (360/720/835-840/475-480 ns); recorded decodes from the stand-in, re-decoded identically by sigrok-cli 0.8.0-git built from source (decoders at the pinned commit) | PASS |
| [2026-12-09-audio](2026-12-09-audio/) | tone engine pitch, sound-card stream | PASS |
| [2026-12-09-probe](2026-12-09-probe/) | reflex band and bridge window, 5 ns samples | PASS |

The device commands (`pemu.bme280`, `pemu.w25q`, `pemu.xiao_uart`, `pemu.fpga usb-keyboard`) write new folders here in the same format.
