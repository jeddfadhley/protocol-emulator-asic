# Timing with a fixed header: results

Two runs on 20 December 2026, under [PREREG.md](PREREG.md) and then [PREREG-2.md](PREREG-2.md).

**The second run passed: 4 of 4 programs proved, and 9 of 9 controls rejected. The first run did not
pass: 3 of 4.** Both are reported here.

For four more programs (JTAG, SWD and the two Ethernet transmitters), timing depends on a length or
read/write word but not on the rest of the data: with that word fixed, changing the rest moves no pin
change.

| Program | What is held fixed | First run | Second run |
|---|---|---|---|
| `jtag` | the number of clock cycles | proved | proved |
| `swd` | the bit count, and read or write | proved | proved |
| `eth_tx` | the number of bits in the frame | proved | proved |
| `eth_tx_fcs` | the number of bits in the frame | **unknown** | proved |
| Broken versions that had to fail | | 9 of 9 failed | 9 of 9 failed |

## How it works

A solver compares two copies of the whole chip running the same program. The host does the same things
on the same clocks in both. The header word is equal, and every other word is free. The solver then
shows that no choice of data moves a pin change, in a run of any length.

The controls show that the method can fail. Some leave the header free, and some let one data bit add
a tick. The solver found a moved pin change in every one.

## What went wrong in the first run

`eth_tx_fcs` ended with no proof in 60 minutes, and no counterexample. The chip and the program
did not change afterwards. Two things in my proof setup were wrong, both for this program only:

1. **A helper was false.** It said one setting is always 0. This program's setup changes it for three
   writes, to load the long checksum. The helper now says when it changes, and is itself proved.
2. **One check could not be met.** It asked to see a second message within 218 clocks. The
   second message first shows at clock 226. The limit is now 300, and this check uses one fixed
   example of a host. The proof does not.

I tried the repair once on this program before sealing the second rules, and they say so. The proof
files of the other three programs are the same, byte for byte, in both runs.

## Limits

- **These four are not added to the 17.** The 17 need nothing held fixed. Here, two runs with different
  headers can differ on every edge.
- The four were chosen after trying eight, so this is not a success rate. The rules list all eight.
- It is a proof about the RTL with one engine running, not the layout or silicon. The SPI port, memories, multiply
  unit and line decoders are cut to free inputs.
- The host acts on the same clocks in both copies. A real debugger reacts to what it reads.
- It does not prove the timing tool's `--same` option, which is a separate experiment.

## Order of events

| Step | When (UTC, 20 Dec) |
|---|---|
| First rules sealed, `2120b0ec` | pushed by 11:53:10 |
| First run finished, not passed | 12:58:10 |
| Second rules sealed, `d6e67903` | pushed by 13:32:15 |
| Second run finished, passed | 13:41:39 |
| Published here, with both sealing commits in this repository's history | later the same day |

**Both seals were private until the results were known.** An outside reader has only my word, and the
private repository's record, that the rules came first.

## Records

| | First run | Second run |
|---|---|---|
| Summary | [summary.json](results/run-1/summary.json) | [summary.json](results/run-2/summary.json) |
| Log | [run.log](results/run-1/run.log) | [run.log](results/run-2/run.log) |
| Seal | [SEAL.txt](results/run-1/SEAL.txt) | [SEAL.txt](results/run-2/SEAL.txt) |
| Proof files and solver logs | [run-1](results/run-1) | [run-2](results/run-2) |

The waveform files are too large to keep here. Their hashes are in each run's `TRACES.sha256`, and
[run.py](run.py) makes them again.
