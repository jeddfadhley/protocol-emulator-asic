# TALLYHOP asker

**Claimed grade — pass.** The host writes the array length, tag and bytes as individual values. It paces the FIFO writes, polls for one final word, and unpacks result, tries and (on success) total. It never sees a failed intermediate attempt. There is no host-generated table, check, sum, run list or retry decision.

| Engine | Source | Assembled 16-bit words |
| --- | --- | ---: |
| 0 | `ask.pasm` | 348 |
| 1 | `idle.pasm` | 11 |

Counts are from `len(assemble_file(...))` including alignment and both words of each long jump. Engine 2 is unused. Both active engines run at one tick per sample.

## Design and decisions

Engine 0 owns the MAC and uses packet RAM words 0 through 66. It saves the message, adds the data bytes, and on **each** try builds a new ASK run list and two expected reply lists. For YES there is exactly one allowed total and exactly one R given that total and the C sent. Starting at class zero, every digit determines the next class uniquely. Matching the entire received sequence of ten measured widths against those classes checks both fields, including leading zeroes. NO requires its own mark and all four widths. The receiver also waits for the end of the burst. Only an accepted YES allows the saved sum to be returned.

The check recurrence uses the full MAC product P = 37 times the current residue. For modulus m, take q = floor(P / 1024) for C or floor(P / 256) for R via MAC.RES. Accumulate q times negative m, add the digit plus one and subtract m until the next subtraction would go negative. The estimate never overshoots. Even for the first R digit with C as large as 1020 the intermediate after adding the digit is at most 255 + 147 × 5 + 4 = 994. For C it is at most 1023 + 36 × 3 + 4 = 1135. This keeps the signed test safe even when the original product exceeds 32767.

LINE stays open-drain. PIN_OUT is zero from reset and only direction changes. The ASK mark takes 14 + 2 + 15 × 32 + 4 = 500 samples. The run loop has 11 fixed ticks including the final decrement test, so its counter starts at nominal width minus 11. No other user accesses packet RAM during transmission.

I used the device thresholds in TASK.md for firmware and the tighter wire thresholds for checking captures. At an exact midpoint between adjacent classes the device rule leaves the tie unspecified. I accept the expected class at distance 30. A valid wire run is always unambiguous. For damage tests I selected extensions that actually change the final class without repeating its predecessor. Some arbitrary extensions would instead be malformed, which would violate the specified test scenario.

## Window and turnaround

The release instruction is followed by the sentinel branch and a pin wait for high. The synchronizer still sees the previous low when that wait begins. Thus the timestamp follows the **observed** E, even when the peer holds the final low for another 80 samples. The input latency is common to both edges. If E is tick zero at the engine, it reads complemented TIME at 1, starts waiting for low at 2 and can complete through tick 5200 inclusive (TIMEOUT = 5198). It reads TIME again at the falling edge plus two, giving the exact difference modulo 65536. The lower bound is 970. The same timestamp offsets measure marks and individual data runs. The next edge wait is armed well before even the shortest allowed data run.

Engine 1 watches the high interval independently. A timed wait for low covers high samples 2 through 600. Its trap sets flag 7 for burst completion. Four more intervals qualify about 3000 continuous high samples for the next ASK (flag 6). A fall resets qualification. Engine 0 tests the idle flag and pin before driving. A window timeout also incurs 3072 ticks of delay before rebuilding, so silence leaves at least 8000 samples from E. New messages always reset the try counter.

## Model checks

I used the supplied runner and my own `peer.py`, which observes LINE each clock, decodes requests, injects the planned low extensions and schedules replies from the actual E. The separate `check.py` splits trace edges at high gaps of at least 600, recovers digits, verifies C and R as polynomials, checks message values, try order, reply type, windows, gaps, final idle and returned outcomes. It checks the planned exchanges, not every possible decoder diagnostic.

* `test.json` ran normally and with `--slow 220`. Each run covered 16 messages, 34 attempts, 11 YES, 9 NO and 14 missing replies. It included lengths 1 through 7, sums 0 and 1785, identical consecutive messages, successful repeats, refusal and silence. Starts included 1000 and 5000. I used nominal timing, rates 0.975 and 1.025 with alternating edge jitter of ±5, and separate direct tests at the inclusive wire limits of ±35 for marks and ±20 for data. Noise extensions were 40, 60 and 80 samples.
* Both traces passed. Retry gaps were 9436–10766 after silence and 3013–3015 after replies. The runner reported host rule OK, at most 9 writes and 21 reads per message. Normal setup ended at 392 clocks and the whole run at 619794. Slow setup ended at 86632 and the run at 721192.
* `checks.json` passed with slow accesses. Eight further messages covered C values 0, 1, 1019 and 1020 and R values 0, 1, 249 and 250, with intermediate rates and gaps.
* `probes.json` passed on the normal model. These are deliberately outside the legal capture range. I checked device acceptance at 970 and 5200, rejection at 969 and 5201, including NO after an 80-sample extension, and cases with wrong sum, wrong R, short or extra runs, mark offsets up to 66 and data offsets up to 31. Probe mode checks the injected faults and expected outcomes without requiring wire legality for those replies.

These are selected cases across the range. I did not run RTL or the final judge. The receiver assumes the stated peer and noise model. I have not tested arbitrary sub-run glitches during the few ticks of processing between edge waits.

From the repository root, the following reproduces the runs. `cases.py` regenerates the included JSON files when run from this directory.

```sh
export PYTHONDONTWRITEBYTECODE=1
D=stranger/duplex-ask
python3 stranger/kit/run_duplex.py duplex-ask "$D/peer.py" "$D/test.json" --trace "$D/trace.txt" > "$D/run.txt"
python3 "$D/check.py" "$D/test.json" "$D/trace.txt" "$D/run.txt"
python3 stranger/kit/run_duplex.py duplex-ask "$D/peer.py" "$D/test.json" --slow 220 --trace "$D/slow.txt" > "$D/spi.txt"
python3 "$D/check.py" "$D/test.json" "$D/slow.txt" "$D/spi.txt"
python3 stranger/kit/run_duplex.py duplex-ask "$D/peer.py" "$D/checks.json" --slow 220 --trace "$D/values.txt" > "$D/valuelog.txt"
python3 "$D/check.py" "$D/checks.json" "$D/values.txt" "$D/valuelog.txt"
python3 stranger/kit/run_duplex.py duplex-ask "$D/peer.py" "$D/probes.json" --trace "$D/probe.txt" > "$D/probelog.txt"
python3 "$D/check.py" "$D/probes.json" "$D/probe.txt" "$D/probelog.txt" --probes
```

## Manual feedback

* ISA §§2.1–2.2 give the input reflex latency and exact timeout rule. The hard part was combining direction release, pull-up, input synchronization and the first timed evaluation. A timing diagram for reading back a released open-drain pin with another device holding it low would help. I used the common input delay and tested the two adjacent samples at each deadline.
* Programming, “Assembler”, and ISA §3, “Program memory and pages”, explain the boundary rules. Keeping local branches within a page by hand was awkward. An alignment directive or an address listing with page boundaries would have helped. I used explicit padding and inspected assembled label addresses.
* ISA §§2.3 and 8.2–8.4 were useful for scarce scratch registers and arithmetic. I used CRC swap to keep the message index in the other half while CRC holds the class, and used signed MAC operands with a shifted full product. The distinction between RES and truncating to ACC0 before shifting was important for large C. I found no missing instruction for this task.
