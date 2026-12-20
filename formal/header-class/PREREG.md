# Pre-registration: the header class on jtag, swd, eth_tx and eth_tx_fcs

STATUS: SEALED 2026-12-20

Sealed in the private repository `jeddfadhley/pemu-builds`, branch `proof-class`, before the run. The seal is the commit
that adds this file; it is not public, so an outside reader has only our word and that repository's record for the order.

Harness commit: 20eb78af74 on branch proof-class. Written 20 December 2026.

## The claim to be tested

Two whole chips run the same shipped program in its shipped configuration. The host does the same
things on the same clocks. The header bits below are the same in both; every other host word and
input pin is free. Then data cannot move a pin change to another half clock, in a run of any length.

| Program | Instruction that takes the header | Bits held equal |
|---|---|---|
| `sw/programs/jtag.pasm` | word 0, `pull` | all 16: TCK cycles minus 1 |
| `sw/programs/swd.pasm` | word 0, `pull` | the low 7 (first out, shift right): bit count minus 1, read or write |
| `sw/programs/eth_tx.pasm` | word 1, `pull` | all 16: bits in the frame minus 1 |
| `sw/programs/eth_tx_fcs.pasm` | word 8, the third `pull` | all 16: bits in the frame minus 1 |

## The assumption, exactly

On each clock where engine 0 of chip A takes a word from its TX FIFO with the `pull` named above,
the words at the head of both FIFOs agree on the bits named above.

- **Later messages:** it applies again at every such take, for the whole run. Message k has the
  same header in both chips. Headers may differ from one message to the next.
- **Payload:** nothing is assumed about any other word, in any message. The 9 unused bits of the
  SWD command word are free. So is the CRC preset of `eth_tx_fcs`.
- **Not assumed:** that chip B takes the word on the same clock, or that any branch agrees.
- **Checked:** a helper (`h_n2_hdr_trig`) proves that whenever the assumption fires, chip A really
  loaded that word. If the solver run drops it, the program does not pass.
- X, Y, CRC and the CRC polynomial before the start are free, the same in both chips. This
  includes the shipped values.

## Disclosed before this note

- **These four were chosen after the exploratory result.** On 20 December eight candidates were
  tried. These four, and `mdio`, were proved with equal headers. `mdio` was left out because its
  header is half of a write's host bits and goes on the wire. `onewire` and `qspi_read` did not get a
  finished proof (both stopped by hand), and `usb_ls_tx` was rejected because its header is the
  whole packet.
- **The exploratory runs of these four had already passed** (k = 6, 18 to 34 s). They used a
  harness that shifts left, with a fixed pin map and divider 0, and without CRC32 for
  `eth_tx_fcs`. The shipped programs shift right. So this run is a confirmation on a corrected
  harness, not a blind test.
- The exploratory controls also failed as they should: `jtag` without a header, `jtag` with 13 of 16
  bits, `swd` with 6 of 7 bits, and a leaking `jtag` variant.
- **The new harness has not been run on these four programs or their controls.** It was tried on two
  toys only (`formal/header-class/toys`): both
  passed with all covers reached, at k = 6 and 12 (37 s and 177 s), and their 5 controls gave
  counterexamples. A self-test that forces equal payloads was not accepted: no payload cover was
  reached in 20 minutes, against 20 s normally. A first version of that self-test was faulty (it took
  effect after the covers) and was replaced. Nothing else in the harness changed.
- Without a solver: the configurations equal the ones the scenarios set up, the tool flags every
  control, and the four leak controls move edges on the Python model.

## Configurations

From the scenarios in the repository. `run.py --check` compares every field.

| Program | Divider | Shift | Pins and other settings |
|---|---|---|---|
| jtag | 1 | right, both ways | TCK 8, TMS 9, TDI 10, TDO 8 (input), autopull, autopush |
| swd | 0 | right, both ways | SWDIO 1, SWCLK 8, autopull, autopush |
| eth_tx | 0 | right, out | TD+ 0, TD- 1 (pair), autopull, timeout 65535 |
| eth_tx_fcs | 0 | right, out | as eth_tx, with CRC_OUT, CRC32, CRC_FCS, polynomial 0x04C11DB7 |

The header comment of `swd.pasm` suggests divider 1. The scenario, used here, runs at 0.

## Method and limits

Command, from the repository root: `python3 formal/header-class/run.py --note NOTE.md`

1. **Controls first** (9): bounded search from reset for a counterexample to the claim, depth = host
   writes + 122 clocks, 45 minutes each.
   - `noheader` (4): the same program with the assumption removed.
   - `leak` (4): the header is equal, but one payload bit adds a tick (`formal/header-class/controls`).
   - `short` (1): `swd` with 6 of the 7 bits, which frees read or write.
2. **Proofs** (4): search from reset, then k-induction, at k = 6, 12, 24, 48, 96 half clocks. 60
   minutes per program, cover included. One induction step gets at most 30 minutes. Helpers that fail
   are dropped and listed, as in `formal/niall/RULES.md`.
3. **Covers** (per program, within host writes + 202 clocks, 20 minutes). All must be reached.
   - In one message: equal headers, a payload word that differs, then both chips change a pad on the
     same clock to different values.
   - The same in a later message whose header differs from the one before.
   - The two covers of the earlier harness: a pad moves, and data reaches a pad.

Engines: Yosys, yosys-smtbmc and Yices 2, one process at a time. Machine: the
owner's Mac (Apple M1 Max, macOS 14.5). Versions: Yosys 0.69+post (143eb14f9cc5), Yices 2.7.0, Python 3.12.9,
the same as in the toy test.

## Pass rule

A program passes if its proof closes at some k, all its covers are reached and `h_n2_hdr_trig` was
kept. **The run passes only if all 9 controls give a counterexample and all four programs pass.**

- A counterexample to a claim from reset is a FAIL. It is published as it fell.
- No closed proof within the limits is UNKNOWN. It is not a pass, and not a counterexample.
- A cover not reached is not a pass, even with a closed proof.
- The run happens once. The runner refuses if the result folder exists.

## What counts as a harness fault

- A control gives no counterexample. The runner stops before any proof.
- A tool error or crash, a full disk, or the machine stopping.
- An input whose hash is not the one below. The runner refuses to start.

A fault is reported as a fault. Repairing it needs a new note that says what changed. A FAIL,
an UNKNOWN or an unreached cover on one of the four programs is a result, not a fault.

## Prediction

All 9 controls give a counterexample and all four programs pass, at k = 6 or 12, in under an hour
in all. The likeliest trouble is an Ethernet cover: two frames have to fit in 202 clocks.

## What a pass will not mean

- It says nothing about two runs with different headers. Their edges can all differ.
- It does not add to the 17 programs in the main class. The two are never added together.
- It does not prove the timing tool's `--same` option.
- It is on the RTL, with the SPI slave, memories, MAC and line decoders cut to free inputs, and one
  engine running.

## What a sceptic will say

1. *"You fixed the length, so of course the timing is fixed."* Partly fair. For these programs the
   length is what timing should depend on. The proof adds that nothing else does, on two whole chips,
   and the `leak` controls show programs where it fails.
2. *"You picked the header after seeing the flag."* Yes, and this note says so. In these four the
   header never reaches a pin, which is why `mdio` is out.
3. *"You picked the four that passed."* Yes. This is not a success rate, and the eight tried are
   listed above.
4. *"Real hosts react."* A debugger reads the SWD reply and then picks its next command. The proof
   assumes the same host actions on the same clocks.
5. *"Your assumption hides the bug."* It restricts two host words, not any branch. The `noheader`
   controls show it is needed, and the covers show it can be met.

## The one sentence that may be used after a pass

> For four more programs (JTAG, SWD and the two Ethernet transmitters), timing depends on a length
> or read/write word but not on the rest of the data: with that word fixed, changing the rest moves
> no pin change.

Nothing may be used if the run does not pass. If it has not run by 28 December, it is dropped.

## To seal

1. Fill in the machine and versions. Run `run.py --manifest` and check it equals the table below.
2. Replace the status line with `STATUS: SEALED 2026-12-DD`.
3. In the note's folder: `shasum -a 256 NOTE.md > NOTE.md.sha256`. Any later edit stops the runner.

## Inputs

| File | sha256 |
|---|---|
| `formal/counterexample.sh` | f5822a90c5138f146124ba2c7104fc1f4418d15ba236fb4f85f9bf08faa9f875 |
| `formal/header-class/controls/eth_tx_fcs_leak.pasm` | 3bba95ff04b43a51e595661cb5f78a4d7631f11ebc92b09415b7b04f9d621c7a |
| `formal/header-class/controls/eth_tx_leak.pasm` | 3c0be87176fa15638ec921e656470193cea27253e44f9ff7e7344d7098fa84b8 |
| `formal/header-class/controls/jtag_leak.pasm` | 7231be702927126c439dfbadbe5e737069c17f3cf694754adc08175eaca7a5c6 |
| `formal/header-class/controls/swd_leak.pasm` | 76555babd6791305f0bf391dc579523f05a03f35f6df5167746d2af507476b9b |
| `formal/header-class/run.py` | f8771ca24f63d948d764bd64b9c3186493d12393df4d456de8d571839b7a40b1 |
| `formal/ni_pad.sh` | b51a428f4b946d80e69f5ae1d0310f228897c3cd4afebdb9a78044ac4320e6b1 |
| `formal/ni_pad_chip.vh` | bcf0a1c3b19dd36a9d8f4a7911b79cc231ad67a17ac64d85b61389db04acd659 |
| `formal/ni_pad_lib.v` | ef71a230107641857359d3abff50761c269607f3684cd8786f69288ceecf46fc |
| `formal/niall/gen.py` | b7b8a8e0507a311dc0891c1e225a98f5f47d57e3c3aaecc9d18a61f2321927c8 |
| `formal/niall/jobs.py` | 5ffcf2dc33da4309975f667423f9229043c53dcac05f2673b01ff55ef821a8d4 |
| `formal/niall/run.py` | f7c6b5ff877f38a07b252fb3aa6d4cb1a57f5c3ccc92d3f4525dc15dfeab4ba7 |
| `formal/niall2/build.py` | d09186ba24dc8486798623501abf57360399f2f9b99b0afa03b43aed9dda6609 |
| `formal/niall2/extra.py` | 42fd3957e675c82e56ea7fb84a29813917b6f3215e06b13b1fee5e7758205896 |
| `formal/niall2/gen2.py` | d60f762a0169d5733c01e84c58b56196e70a6d48141e3e933501a262cce29211 |
| `formal/niall2/inv.py` | 8bcfa9dacf47b3a277679867416b058c294ddf0f132f65eced7d8a393691bfe4 |
| `formal/niall2/prove.py` | 5b01cdcdf02b307d2bb2ba14522db15fee0a4de26fbb4697e150fc84c0654bf5 |
| `src/RM_IHPSG13_1P_1024x16_c2_bm_bist.v` | 996c0866afbd55a289962f55544b648048226d636f558bd2b0b65104b8f7b352 |
| `src/RM_IHPSG13_1P_512x16_c2_bm_bist.v` | 02d2813672fe9dbd8aad97e53bf1708614211649ffe76d911dd34163ea45e417 |
| `src/pe_core.v` | 551d5e34a7056d8979d7524f80948c65bfa0f3f14ca1a008a3fb98c221032f3a |
| `src/pe_dma.v` | 77b1ec1efa5bdd3c002c267339e73a5a63c435f48eddc08891f0fac8393f7d6f |
| `src/pe_engine.v` | 15094e3f5cd202b0317eb94e6cccb01870942b0739fa315a8c1ff0dde8da0aa7 |
| `src/pe_fifo.v` | 4f58537f57aa1d0e6ad59896e4f270e77494c76d606c65a5f25020a28bb6ee92 |
| `src/pe_line.v` | 745bb79fd451d82f190a81c8c48f3f17ab3e8d6828558e453c4f2d11a1441d3c |
| `src/pe_mac.v` | 098b72de5192b6f75dfb7094cf1d43375de8725c7e6acd8a812565396562a62e |
| `src/pe_spi.v` | 2583d8d7d9e3c3e85ff1190cdceb8d6893d1eeb46e8afbb758c12d850b3aa9dc |
| `src/pe_sram.v` | 110ca732429c973909c4f5bf00ff6e641171e848868e6e1c302ccfd79b97430f |
| `src/project.v` | 51faeffea2c0184778ca74080c1e95f1fc6105b1c3d3ccf1c5657ef548e5ac9b |
| `sw/pemu/asm.py` | 9c53fae8b9c87ed776d250a69956ffa5ba26bf15bc63a0da85410aee1324750c |
| `sw/pemu/certify.py` | 5b78073e7bb4d803a43e3f8cd1d912d79704c1686d7325de19f53292c81690ba |
| `sw/pemu/host.py` | 0d664e40927fce7612d7c983d4e3af48658134c971de7e466191d88255564d9e |
| `sw/pemu/model.py` | 7edefc7b1e4dbe2050307c92fbdfbe234df9597e73628fcf25c2ad9fd21c66e3 |
| `sw/pemu/timing.py` | d57f776d90325b53e3cfaec962ab5df51a5adca053dc89827de74e497d5cf193 |
| `sw/programs/eth_tx.pasm` | d921e00656372f0b0e46ebe1146107f2d83820b547fda55e1bf317ed72d2b82b |
| `sw/programs/eth_tx_fcs.pasm` | 2273cc09712303c429ec3376be070b22e5e3a72495b615d6f395fc71d80767cd |
| `sw/programs/jtag.pasm` | f804c2cbe4e35b93d14624e4bc5e24de30637b6926c9a39165aaaa35bca0051c |
| `sw/programs/swd.pasm` | ebcd4292448672204603043b0353857199e434f4f782131b86b237f5a8a2ab64 |
