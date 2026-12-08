# Project-written DMA retries

These retries were written by the project with knowledge of the SPI
starvation reported in [rule 8](../README.md#rule-8-reruns-on-the-rtl).
They are separate from the blind stranger attempts and their published
scores.

Both retries keep the original frame generators, packing, assembly and
judge settings. The host stages a whole frame in packet RAM before arming
finite TX DMA, then waits for the wire transmission and its delimiter
or idle interval before writing the next frame. The engine gets each
word from DMA through its TX FIFO. The project runner sends the host
operations through the chip's actual SPI slave.

- [FlexRay](flexray/attempt.py) stages the transmitter words and the
  header-CRC inputs in separate RAM ranges, then arms DMA1 for the header
  engine and DMA0 for the transmitter. The engines still compute both CRCs.
- [LFAST](lfast/attempt.py) stages the length word and packed frame for
  DMA0. The engine still emits the sync word, sleep bit and idle interval.

From the repository root, run both uncapped retries through the SPI slave.

```sh
python3 test/stranger_rtl.py --sim icarus --dir stranger/retries --out /tmp/pemu-retry-icarus flexray lfast
python3 test/stranger_rtl.py --sim verilator --dir stranger/retries --out /tmp/pemu-retry-verilator flexray lfast
```

### Verification on v5-final (`3c950a6`)

| Retry | Standalone model clocks | RTL clocks matched to model, per simulator | Expected payload annotations decoded | Total annotations per capture |
|---|---:|---:|---:|---:|
| FlexRay | 20,749 | 78,523 | 296/296 | 4,120 |
| LFAST | 20,038 | 44,207 | 192/192 | 1,963 |

The standalone model accepts register writes directly. Icarus 12.0 and
Verilator 5.052 serialize the writes over SPI. Each RTL run matched the
model's outputs and output enables on every compared clock. Both retries
only write host registers, so the lockstep monitor observed zero read strobes.

Native `sigrok-cli` 0.7.2 and the Python stand-in decoded the standalone
model capture and both RTL captures for each retry with the pinned
decoders (`71f4514`). On each capture they agreed on every annotation,
including its sample range, class and text. All six captures produced the
expected payload in order, with zero decoder warnings or errors.

The original Icarus runs stopped when a write selected `RAM_DATA` before
packet RAM had done its first read. The RAM's read-data register still
held X, and the lockstep monitor tried to convert it to an integer with
the read strobe low. The monitor now converts read data only when it
compares a strobed read.
