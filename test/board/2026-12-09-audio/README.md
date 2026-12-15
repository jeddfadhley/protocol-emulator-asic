# Music and sound-card stream from the board, recorded on pin 7, 2026-12-09

Chronium on a Basys 3 plays music on pin 7 (Pmod JA10); a XIAO RP2040 on GP3 records the pin. Two runs of the tone engine (`pemu.fpga music`) are kept as raw captures; the pitch of every note is measured from them. The sound-card run (`pemu.fpga dac`, a 1-bit stream from the PC) is kept as the rendered WAV and the analysis numbers only.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-09-audio` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| ode-to-joy: note pitch error | -5 to 5 cents | -0.6586 to 0.1091 cents, n = 15 | PASS | A4 = 440 Hz (ISO 16), equal temperament; no tolerance is standardised, 5 cents is the bar chosen here (about the smallest pitch step listeners notice) |
| smooth-grooves: note pitch error | -5 to 5 cents | -1.419 to 0.914 cents, n = 27 | PASS | A4 = 440 Hz (ISO 16), equal temperament; no tolerance is standardised, 5 cents is the bar chosen here (about the smallest pitch step listeners notice) |
| dac stream: XIAO buffer overruns | 0 to 0 | 0, n = 1 | PASS | the XIAO's stream mode reports each lost buffer |
| dac stream: music length in the recording | 20 to ... s | 20.34 s, n = 1 | PASS | the song is 20.1 s (analysis/dac_stream_result.json music_s) |
| dac stream: correlation with the PC's stream, worst window | none | 0.9649, n = 1 | INFO | recorded only (raw dump not kept) |

## Notes

- captures/*.sr hold the XIAO's raw samples (one bit per sample, channel uio7), converted from the capture script's bit dump without change.
- The sound-card run's raw bit dump was not kept (the file was empty after the run). Its correlation numbers (analysis/dac_stream_result.json: median 0.981, minimum 0.965 over 19 one-second windows, against the stream the PC rendered) cannot be recomputed from this folder; only the WAV length can.
- wav/*.wav are rendered from the captures (low-pass and resampled to 48 kHz); they are for listening, the limits use the raw captures.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
