"""The one set of headline numbers used by every site page and the meta description.

Each value is shown inside <span class="num" data-num="KEY">. Change a number here and every page follows;
tools/selfcheck.py checks README.md against these values.
Sources are the lock-candidate documents (README.md, docs/verification.md) unless noted.
"""
import json
import re

from components import REPO

RUNS = f"{REPO}/actions/runs/"

# The one statement of the claim (panel fix, 10 Dec: judge 3's 7-instruction SKIP program shows the data can choose which
# of the listed edges occur, so the claim is about the instants, not about each edge). Used verbatim as the first sentence
# of the datasheet (docs/info.md) and the playground, followed there by STORY_CONDITION. info.yaml carries INFO_DESCRIPTION.
# The write-up and the README are free to word their openings (see WRITEUP_LEAD_NUMS below).
STORY_CLAIM = "The program fixes the instants at which a pin can change; the data only chooses whether it does."
STORY_SENTENCE = "Chronium runs hardware protocols as firmware. " + STORY_CLAIM
# Panel round 3 (judge 3): the tool now checks flags and FIFO levels (docs/timing-soundness.md), so the old
# "assumes flags and FIFO levels are data-independent" was stale.
STORY_CONDITION = ("This holds for programs whose branches and waits do not depend on the data. A timing tool flags programs "
                   "that fail this; it is tested, not proved.")
# The owner's short form (10 Dec): a big line in the pixel font and one plain line under it. The precise claim is STORY_SENTENCE.
STORY_SHORT = "Same timing, whatever the data."
# Search and social previews show about 160 characters: the claim and its condition, whole.
LANDING_DESC = ("A programmable protocol chip that keeps time: pins change on the clock ticks the program lists, "
                "for programs whose timing ignores the data.")
assert len(LANDING_DESC) <= 160, len(LANDING_DESC)
# Panel round 3 (judges 1 and 5): the line carries the condition; it holds only for programs the tool does not flag.
STORY_LINE = "The data can't move an edge."
STORY_SMALL = "For programs that don't branch or wait on data. A checker tells you which ones."
# Fix round 1 after judge round 6 (judge 4, owner approved via the coordinator, 10 Dec): the landing page's first line says
# plainly what the chip is. Since judge round 7 the problem, the fix, three results and three limits follow it, and STORY_SHORT
# and STORY_LINE close the block as the short brand line. tools/selfcheck.py checks the order.
# Owner, 10 Dec (site review): the tagline leans on trust. The page under it says why drift matters and how the timing was checked.
LANDING_WHAT = "A programmable protocol chip that keeps time."
# The Why page's video (owner, 20 Dec): YouTube, unlisted, shown only after a click (front.why_video). Until the final
# upload this is "" and the slot plays the Mac keyboard clip (owner, 27 Dec). Set it to the video's id (the 11 characters after "v=") and
# add the line tools/selfcheck.py asks for under <!-- video --> in docs/judges.md.
WHY_VIDEO_ID = ""
WHY_VIDEO_CAPTION = "The story in 9 minutes"
# Review fixes, 11 Dec (five harsh reviews and the live review): the claim was worded six ways and the same count carried
# different numbers on different pages. From here on the site's own pages (landing, judges, verification, results) use
# these sentences verbatim. STORY_CLAIM stays as the long form in info.yaml, docs/info.md and the playground.
LANDING_IS = "Load a short program over SPI to change the protocol. Three engines can run at once."
CLAIM_ONE = "Data cannot move a pin change to another clock tick."
# The one statement of what the timing proofs cover (owner OK 21 Dec, after mock judge J1: "one precise theorem box,
# reused verbatim on every page"). Pages that state the guarantee use THEOREM word for word: generated pages take it from
# here, and tools/selfcheck.py checks the markdown pages (THEOREM_PAGES) contain it. Labels as docs/verification.md:
# the per-program proofs (ni-proved-total), the whole-chip rule proof (b3-controls) and the pad proof (pad-neg-caught).
THEOREM_CLAIM = "Of my 48 pin programs, 17 never branch or wait on message data, so that data cannot move a pin write to another clock tick."
# owner OK 22 Dec (judges: say which of the brief's nine are covered, and why the other seven cannot be): I²C, USB, Ethernet, CAN, JTAG, SWD, PS/2
# (docs/verification.md, table of flagged required protocols; PS/2 is clocked by the device)
THEOREM_BASIS = ("Solvers proved each, including UART transmit and SPI controller. "
                 "The other seven competition protocols let the bus, a length or the data set their timing, and the tool shows where. "
                 "Proofs cover the chip's hardware description up to its pad signals, within stated limits.")
THEOREM = THEOREM_CLAIM + " " + THEOREM_BASIS
THEOREM_PAGES = ["docs/writeup.md", "docs/judges.md", "README.md"]
assert all(len(s.split()) <= 25 for s in re.split(r"(?<=\.) ", THEOREM)), "THEOREM: sentences of 25 words at most"
# Owner decision, 11 Dec: the tagline stays, with one line under it that states the condition. The judges page uses the
# same sentence.
INFO_CONDITION = ("For programs whose branches and waits ignore the data, a solver proves that d" + CLAIM_ONE[1:])
# GPT review, 19 Dec: the proof compares two runs with the same host commands and outside signals, so the landing page says so.
# info.yaml (submission metadata) keeps the first sentence alone.
# Harsh judges, 21 Dec (J4: "unreadable to a non-specialist", "like fine print"): one plain sentence that keeps the
# condition. What the two runs must share (host commands, outside signals) is on the page front.hero() links beside it,
# the write-up's "What it leaves out".
LANDING_CONDITION = "If a program never branches or waits on its data, a proof shows the data can’t change when its pins switch."
# Owner decision, 11 Dec: say what the programmers had and did not have instead of "blind". stranger/README.md rule 2:
# each could read the manual, the example programs in sw/programs/, the assembler, the model, the judge and its decoder's
# source. So "never saw the chip's own programs" would be false. What none of them saw is a program for its own
# protocol: 50 decoders had none, and Rounds 3 and 4 withheld the rest (stranger/ROUND3.md, "what is withheld").
WHO_HAD = "They had the manual, example programs, the model, the judge and the decoder’s source."
# Owner decision, 11 Dec: info.yaml's one-line description carries the same claim wording (tools/selfcheck.py checks it).
# docs/info.md and the playground keep STORY_SENTENCE and STORY_CONDITION.
INFO_DESCRIPTION = ("A programmable protocol chip: each protocol is a short program. " + INFO_CONDITION
                    + " A tested timing tool reports which programs qualify.")
WHO_AGENTS = ("Fresh AI agents wrote each one without seeing any program for its protocol. " + WHO_HAD)
CLAIM_SCOPE = ("That holds when the host and outside signals stay the same, for programs whose branches and waits ignore the data. "
               "Of the 48 shipped programs that drive pins, 17 qualify. "
               "For the other 31, the timing tool names each line where data can move a pin change.")
# Edge times count from an anchor (docs/timing-table.md, first paragraph): a blocking pull waits for the host.
CLAIM_HOST = ("Edge times count from the moment the program takes its data. When that moment comes depends on the host.")
# One sentence per count, reused verbatim (docs/verification.md, "Counting programs"; the matrix rows for mutation and chip tests).
COUNT_PROGRAMS = ("72 programs ship: 68 full programs and 4 shortened variants of them (2 by a solver, 2 by hand). 48 of the 72 drive pins, "
                  "and 17 of those carry the timing guarantee.")
COUNT_MUTATION = ("A tool planted 300 bugs in the RTL. The tests caught 271 in the run declared in advance, and 279 of the same "
                  "300 after 5 tests were written against the survivors. Rerun on the final RTL, the same seed's 300 caught 282.")
COUNT_TESTS = ("There are 184 chip tests. On the RTL 183 pass and 1 optional test is skipped. 178 of them run on the gates "
               "with cell delays, and all 178 pass.")
# Overnight results, 11 Dec (docs/media/overnight-2026-12-11/summary.json). The N keys are defined below; the asserts at the
# end of this file tie these sentences to them.
COUNT_ENUM = ("A bounded exhaustive check ran 3,738,048 program variants built from six instruction sets. The timing tool "
              "passed 2,384,378 of them, and the data changed the timing of none. The tool could not finish 52,992 variants, "
              "and those count as not qualified.")
COUNT_GL60 = "At 60 MHz with cell delays, 181 of 181 chip tests pass at each of the slow, typical and fast corners."
COUNT_GLWIRES = ("With wire delays and setup and hold checks added, 181 of 181 chip tests pass at the typical corner and 50 MHz. "
                 "The simulator reported 507 timing violations. Every one falls while reset is asserted or on the first "
                 "flip-flop of an input synchroniser.")
COUNT_SOAK2 = ("A second overnight soak on the board ran 357,000 lockstep ticks with 0 mismatches. It sent 1,004,191,077 "
               "loopback bits with 0 errors. It lost 0 USB replies, and the first soak lost 11.")
SOAK2_LIMIT = ("The two board soaks used different USB drivers on a laptop that ran other jobs, so the drop from 11 lost replies "
               "to 0 cannot be put down to the driver alone. The second soak's link answered in about 12 ms, against about 16 ms in the first. "
               "In it, 4 of 238 bit-error runs stopped on an assertion in the host tool and gave no count.")
COUNT_DECODERS = ("sigrok has 68 logic-level decoders. The chip had no program for 50 of them: 43 protocols and 7 measurement "
                  "decoders. It already ran the other 18.")
# The blind headline: one switch, two variants (panel round 2). "strict" puts the pre-registered count in the big number
# (stranger/ROUND4.md:197: "The headline is the strict count"); "68" counts ir_irmp's labelled follow-up in it.
# Owner chose "strict" (10 Dec). The 60 are cumulative: test 1: 9, test 2: 10, sweep: 22, Round 3: 19, each at its first
# attempt (stranger/ROUND3-RESULTS.md:85-87). Round 4 counted 7 (stranger/ROUND4-RESULTS.md, "Counts"); ir_irmp passed with
# host help in the follow-up run 48418378555 after a fix to our own CI step (ca510af1), not counted.
HEADLINE_MODE = "strict"
# Beside every "all nine protocols met a real device" (settled 15 Dec). The declared rule: the first complete run is the
# result of record; a rerun is allowed after a FAIL "whose cause is found and fixed". Rerun 2 fixed the typing error but
# the LED command errors were not explained until 19 Dec (most likely the keyboard bridge lost a byte), after the rerun.
BRIEF_PS2 = "PS/2 failed once, then passed on a rerun. I made a typo, and the board’s keyboard chip most likely lost a command."
_HEADLINES = {
    # Panel round 3 (judges 1, 4, 5): "decoders accept" (not "every decoder has"), Round 4's seven are second attempts,
    # Test 1's nine were written for an earlier manual, and two counted passes use host help.
    "strict": ("67 of 68",
               "sigrok logic-level decoders accept a transmitter written blind by a fresh AI agent: 60 of 68 at the first "
               "attempt, 67 with retries; the 68th passed in a labelled follow-up (ir_irmp, after a rig fix).",
               "Counted under the rules fixed before Round 3: 60 by the end of Round 3 (tests 1 and 2, the sweep and Round 3, "
               "each at its first attempt; Test 1's nine were written for an earlier manual and pass unchanged on this "
               "chip's model) and 7 in Round 4 (second attempts by fresh agents: five after an access breach, two after a "
               "harness fault or a failed first attempt). Two counted passes use host help (morse, usb_power_delivery). "
               "Judged by sigrok on the reference model, transmitters only."),
    "68": ("68 of 68",
           "every sigrok logic-level decoder has a transmitter written blind by a fresh AI agent that sigrok accepts.",
           "60 counted by the end of Round 3 (tests 1 and 2, the sweep and Round 3, each at its first attempt); 7 in Round 4; "
           "ir_irmp passed with host help in a labelled follow-up after a rig fix, not counted. Judged by sigrok on the "
           "reference model, transmitters only."),
}
BLIND_TOTAL, BLIND_HEADLINE, BLIND_SUBLINE = _HEADLINES[HEADLINE_MODE]
# What was run on the RTL, said next to the headline on the Results page and in the README.
# Panel round 3: the 60 counted through Round 3 were rerun on the RTL in stranger-rtl set=blind60 (run 48399534695,
# docs/blind-controls.md); Round 4's seven and the follow-up were not.
BLIND_RTL = ("All 68 attempts were rerun on the frozen RTL with every host access over SPI: 65 decode, and the RTL "
             "equals the model on every clock of all 68. The FlexRay attempt and test 1's LFAST attempt fail because SPI cannot feed them fast enough as written; "
             "dcf77, at its declared 10 kHz clock, misses its first minute marker.")
# The canonical limits, pasted verbatim on the Verification page and at the top of docs/verification.md section 4
# (tools/selfcheck.py checks; they were in the README until it became the judges' front door, 18 Dec). The long list
# follows them there. The write-up words its own limits section
# ("What it does not do", six bullets); selfcheck checks its numbers.
LIMITS = [
    "No silicon. The same RTL runs on a Basys 3 FPGA board. A XIAO RP2040's hardware UART received 1 MiB from it byte-exact at 115,741, 231,481 and 1,562,500 Bd; the other way, 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (glitches on the pin are the likely cause, not proven) leave that witness a FAIL. An SGTL5000 audio codec and an RP2040's I²C block have answered over I²C. A Raspberry Pi Pico's hardware SPI port exchanged data with it on 14 Dec: Chronium as device passed on its first run, and as controller it failed once and passed on the second rerun. A Mac enumerated the board as a low-speed USB keyboard and took the text it typed: two runs on one Mac, with the descriptors and key codes chosen by Python on that Mac. An lwIP network stack answered pings over two 3.3 V logic wires, with frames built by the host, not through an Ethernet transformer.",
    # Program qualification comes from the assembler. The ni-all run tests the qualifying set separately.
    "The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits do not depend on the data. Which shipped programs qualify comes from the tested, unproved timing tool (17 of the 48 programs that drive pins), and all 17 are proved end to end: 9 in the first counted run and 8 in a declared follow-up that added helper invariants, themselves proved.",
    # Numbers from N (round7c, round7d and their -new counts), filled in after N below.
    "The blind transmitters were judged in simulation, apart from 37 rerun on an FPGA board. There one judge decoded {round6} in Round 6, and both judges passed {round7c} in Round 7c, the result of record, and {round7d} in the partial rerun 7d, which ran {round7d-ran}. Of the 26 new targets among the 37, {round7c-new} passed in 7c and {round7d-new} in 7d. Fed from packet RAM by DMA in Round 8, {round8} decoded. Those 37 came from earlier rounds, whose agents could read the decoder source. Round 5's agents could not.",
    # Fable site review, 16 Dec: the proofs carry their limits here too (docs/certify-results.md). Since 18 Dec the whole-chip
    # proof has the pad loop and the line decoders (formal/oblivious-chip-loop/RESULTS-2026-12-18.md, "What it does not
    # support"), and the tool's per-word check is bound to its rule (formal/rule-binding/RESULTS-2026-12-18.md).
    "The proof for every program leaves out the multiply unit's instructions, the SPI port's serial timing and output, the memories, and anything below the RTL. It covers pins that read back the chip's own outputs, inside the chip or over a straight wire from an output to its own input, but not outside circuits that echo an output. For every instruction word, the toolchain's check matches the proved rule. Its code for whole programs is tested, not proved. Each per-program certificate uses one pin map, clock divider 0 and one engine. Of the 77 programs the timing tool accepted on 16 Dec, {certify-unresolved} are unresolved: {certify-timeout} ran out of solver time and {certify-cover} proofs closed without completing their check that the program moves a pin, so they could be empty. None is refuted.",
    "Through SPI a register write takes 204 clocks, too slow to feed the blind FlexRay attempt and test 1's LFAST attempt as written. A later LFAST attempt that makes no host reads passes on the RTL.",
    # Fix round 3 after judge round 8 (judge 2): 50 MHz is the guaranteed clock; what misses above it is said here, in Limits.
    "The design clock is 50 MHz, where every setup check passes. Under our own timing constraints, 60 MHz passes with 5 ns pads at a 50% duty cycle (+0.733 ns) and misses by 0.101 ns at the slow corner when the clock is high for 55% of the period (a local run, signoff/sta-60mhz-local.txt). 66 MHz passes with 4 ns pad delays and misses by up to 0.8 ns with 5 ns pads, on falling-edge-to-pad paths. Those are setup checks. Worst input hold slack is {input-hold}, if an input changes exactly at the clock edge. Every data input enters a two-flop synchroniser, so that change lands at most one clock early.",
]

N = {
    # Layout sign-off: gds run 48342849016 on the lock commit. Its GDS equals that of the first sign-off run 48222617918 (f9978367)
    # byte for byte apart from timestamps (compared 9 Dec, sha256 of the timestamp-zeroed stream 9e4d6b2a). Docs assume 50 MHz.
    "signoff-clock": "66 MHz",
    "signoff-slack": "+0.617 ns",
    "signoff-run": "48342849016",
    "run-clock": "50 MHz",
    "tile": "8 × 4 tiles",
    # Pad-timing proof: formal-pads run 48342880770 on the lock commit 05ab6850 (48/48 counterexamples), formal/ni_pad_sanity.sh.
    "pad-outputs": "15",
    "pad-neg": "48",
    "pad-run": "48342880770",
    # Blind coverage of sigrok's 68 logic-level decoders: blind-total follows HEADLINE_MODE (above). 60 counted by the end of
    # Round 3 (cumulative over tests 1 and 2, the sweep and Round 3; stranger/ROUND3-RESULTS.md, 86728abd) and 7 in Round 4
    # (sigrok run 48389448499, drand 34682212); ir_irmp was not judged there (harness fault, fixed in ca510af1) and passed with
    # host help in the follow-up run 48418378555, not counted. "blind-counted" (67) is the pre-registered tally.
    "blind-total": BLIND_TOTAL,
    "blind-first": "60",
    "blind-second": "7",
    "blind-followup": "1",
    # All attempts through SPI on the RTL, including the uncounted follow-up.
    "rtl-all68": "65 of 68",
    "rtl-all68-run": "48439202059",
    # The same rerun, counted over the 50 decoders the chip had no program for. The three RTL failures (lfast, flexray,
    # dcf77: stranger/RTL-SPI-ALL-RESULTS.md) are all among the 49 counted new ones (none is in stranger/SWEEP.md's list of
    # the 18 shipped), so 49 - 3 = 46. ir_irmp, the uncounted follow-up, also decodes on the RTL and is not in the 46.
    "rtl-new-pass": "46 of 50",  # intersection with the counted model passes
    "rtl-new-decoded": "47 of 50",  # includes ir_irmp
    "round6-new": "9 of 26",
    # Rounds 7c and 7d (docs/lab-2026-12-14.md, "Blind transmitters"): the same 37 on the Basys 3, both judges (the stand-in and
    # sigrok-cli 0.7.2 on GitHub). 7c is the first complete run and the result of record; 7d is a partial rerun after the input
    # grounds were added (35 run; i2c and wiegand passed in 7c and were not rerun). New targets: the 37 less the 11 of
    # stranger/SWEEP.md's 18 shipped decoders among them (am230x, dali, graycode, i2c, ir_nec, onewire_link, ps2,
    # rgb_led_ws281x, uart, usb_signalling, wiegand) = 26, which include ir_irmp-r4 (excluded from the model score; it passed
    # in both rounds). Shipped passes: 9 of 11 in 7c (graycode, rgb_led_ws281x failed) and 9 of 11 in 7d (i2c, wiegand not run).
    "round7c": "21 of 37",
    "round7c-new": "12 of 26",
    "round7c-run": "49268770868",
    "round7d": "27 of 37",
    # Round 8 (files: round6b), 15 Dec: the same 37 on the Basys 3 with send() carried by packet RAM and DMA, both judges
    # (stranger/ROUND6B-RESULTS.md; second judge run 49646688995). Never added to Rounds 6, 7c or 7d. The count and the
    # prediction (round8, round8-predicted) are read from the results page below.
    "round8-run": 49646688995,
    "round7d-new": "18 of 26",
    "round7d-ran": "35",
    "round7d-run": "49287676525",
    # Round 8 (stranger/ROUND6B-RESULTS.md, 15 Dec): the same 37 on the Basys 3, send() carried by packet RAM and DMA, both
    # judges. Owner's prediction 34, range 30 to 36. Never added to rounds 6, 7c or 7d. Added for the 1,500-word trial write-up.
    "round8": "36 of 37",
    "round8-predicted": "34",
    # Bring-up ladder on the Basys 3, 15 Dec, off-record (test/board/2026-12-15-bringup/README.md): first run + 10 repeats
    # all passed; the 10-minute soak ran the ladder 168 times with 0 failures. Added for the 1,500-word trial write-up.
    "bringup-pass": "11",
    "bringup-soak": "168",
    # Round 6 (stranger/ROUND6-BOARD-RESULTS.md): the earlier attempts on a Basys 3, pins recorded by a logic analyser,
    # 10 Dec. Stand-in judge only: the second judge did not run, so no attempt is a PASS under the pre-registered rule.
    "round6": "19 of 37",
    "round6-fail": "14",
    "round6-harness": "4",
    "round6-predicted-pass": "31",
    "round6-predicted-fail": "6",
    "round6-unexpected": "9",
    "round6-shown": "6",
    "round6-link-ms": "16 ms",
    "round6-misnamed": "4",
    "round6-prereg-rev": "0212cd9b",  # on branch round6-board, pushed before the board run
    "blind-counted": "67 of 68",
    "round3-strict": "60",
    "round3-raw": "65",
    "irmp-run": "48418378555",
    "irmp-fix-rev": "ca510af1",
    # stranger/SWEEP.md pre-registers 7 measurement decoders that never count as protocols; 6 of them passed (jitter broke a rule).
    "blind-split": "61 protocols and 7 measurement decoders",
    "blind-new": "43 protocols and 7 measurement decoders",  # reconciliation: z80 was never shipped; ir_irmp is new
    "blind-shipped": "18",         # stranger/SWEEP.md, "already shipped by PEMU": 18 decoders named; all 18 are among the 67 counted
    "blind-shipped-of68": "18 of 68",
    # Fix round 5 after judge round 10 (judge 4): the headline counts the targets the chip had no program for.
    # stranger/SWEEP.md ("They split as follows") lists the 18 decoders already shipped; the other 50 are draws 1 and 2 (20),
    # the sweep (28), z80 and ir_irmp. Round 3 passed all 18 shipped ones and z80 (stranger/ROUND3-RESULTS.md, 19 of 19);
    # the one decoder not counted is ir_irmp (stranger/ROUND4-RESULTS.md, "67 of 68 strict"), which is new. So 49 of 50.
    "blind-new-count": "50",
    "blind-new-pass": "49 of 50",
    "round4": "7 of 8",
    "round4-run": "48389448499",
    "round4-drand": "34682212",
    "round4-rev": "aaf311b7",
    "round3": "19 of 19",
    # What the blind agents had (stranger/README.md rules, SWEEP-RESULTS.md); same words on every page.
    "blind-access-short": "written by fresh AI agents, who could read the decoder's source",
    "lockstep-ci": "150 random programs x 3,000 clocks",
    "blind-access": "Fresh AI agents had the manual, the example programs, the assembler, the reference model, the judge and the sigrok decoder's source, and no project history; it is not a hidden test.",
    "round3-breaches": "0",
    "round3-drand": "34676212",
    "round3-run": "48287347261",
    "round3-rev": "86728abd",
    # Draws 1 and 2 rerun on the RTL through the SPI pins (docs/verification.md:35): 18 of 20.
    "draw-rtl-total": "18 of 20",
    # Blind-judge controls (docs/blind-controls.md; generated page docs/blind-controls-results.md).
    # stranger-rtl.yaml set=controls run 48421981714 (blind-controls c3866cdc): wire faults and one-place firmware changes.
    "controls-wire": "150 of 178",
    "controls-program": "118 of 238",
    "controls-clean": "60 of 60",
    "controls-run": "48421981714",
    # stranger-rtl.yaml set=blind60 run 48399534695: all 60 blind passes on the RTL of the lock commit 05ab6850
    # (src/ and model identical, checked in the run); 60 of 60 equal the model every clock; dcf77, flexray, lfast do not decode.
    "blind60-rtl": "57 of 60",
    "blind60-rtl-lockstep": "60 of 60",
    "blind60-rtl-clocks": "126.8 million",
    "blind60-rtl-run": "48399534695",
    "draw2-model": "10 of 10",
    "draw2-rtl": "9 of 10",
    "draw-run": "48377566561",
    # Lockstep: docs/verification.md:20.
    "seeds": "150",
    "coverage": "34",
    "long-clocks": "20 million",
    "long-run": "48377560550",  # lockstep-long on the lock commit 05ab6850, 20 x 50 seeds x 20,000 clocks
    # Chip tests over SPI: test run 48342849103 on the lock commit 05ab6850, TESTS=184 PASS=183 SKIP=1
    # (148 scenarios + 36 directed; test_vga_frame needs VGA_FRAME). docs/verification.md, matrix.
    "chip-tests": "184",
    "chip-tests-pass": "183 of 184",
    "test-run": "48342849103",
    # Assembler timing table: docs/timing-table.md summary, regenerated on release-prep (python3 -m pemu.timing --doc).
    "timing-configs": "73",
    "timing-edges": "210,925",
    "timing-mismatches": "0",
    "timing-nowrite": "25",
    "timing-fixed": "17",
    "timing-flagged": "31",
    "timing-writers": "48",  # 73 configurations less the 25 that write no pin
    "firmware-proofs": "Eight",
    "mutants": "81 of 81",
    "eq-points": "2,813",
    "eq-run": "48392034294",
    # Layout read-back (docs/layout-eq.md, branch layout-eq c5500813): KLayout extracts the submitted GDS (sha256 620bb361...),
    # matches pnl.v net for net and instance for instance, and formal/gates_eq.sh proves the read-back netlist equal to the RTL.
    "layout-eq-run": "48418705299",
    "layout-eq-nets": "40,492",
    "layout-eq-instances": "94,829",
    "layout-eq-checks": "2,412",
    "layout-eq-faults": "2 of 2",
    "outside-tests": "180",
    "outside-pass": "164",
    "outside-fail": "16",
    "gl-clocks": "41,221",
    "gl-timed-count": "178 of 178",  # per corner (typ, slow, fast), 3 BERT tests left out
    "gl-timed-run": 48388480514,
    "gl-timed-clock": "50 MHz",   # run 48388480514 logs CLK_NS: 20 in every shard
    # Timed gate level at the sign-off clock (CLK_NS 15.15): gl-timed run 48442610619 (docs/signoff-extra.md section 1),
    # 181/181 at typ, slow and fast; the 3 long BERT tests left out.
    "gl-timed-66-run": 48442610619,
    "gl-timed-66-count": "181 of 181",
    # Our own constraints (signoff/chronium_signoff.sdc): signoff-extra run 48443093657, docs/signoff-extra.md section 2.
    # 50 MHz: worst setup over all corners, pad scenarios and duty cycles +1.399 ns (slow, 5 ns pads, 55% high).
    # 66 MHz slow: +0.616 ns with 4 ns pads (0.000 at 55% high); with 5 ns pads -0.026 ns (50%) and -0.783 ns (55%).
    # 60 MHz: local run, signoff/sta-60mhz-local.txt (same container and inputs; its 66 MHz rows equal the CI run's).
    "sdc-run": 48443093657,
    "sdc-50-worst": "+1.399 ns",
    "hold-fast": "+0.110 ns",     # lock layout, register to register, fast corner; hold repaired at the slow corner only (docs/v5-layout-notes.md, Lock layout sign-off)
    "sdc-66-miss": "0.8 ns",
    "sdc-60-tt10": "+0.733 ns",   # slow, 5 ns pads, 50% duty
    "sdc-60-miss": "0.101 ns",    # slow, 5 ns pads, 55% high: -0.101 ns
    "input-hold": "-1.37 ns",     # worst input hold, slow corner (ui_in[6]); -1.00 typ, -0.78 fast
    # IR drop, signoff-extra run 48443093657 job irdrop: 1.08 V, slow liberty, 26 sources per net at the strap tops.
    "ir-sources": "26",
    "ir-worst": "10.9 mV (1.01%)",   # VCD of power_eth_loopback
    "ir-vectorless": "9.6 mV",
    # Pad outputs launch on the falling edge (half-cycle paths): worst pad slack at the slow corner, gds run 48342849016
    # (_45913_, pin_neg[11] -> uo_out[3]); assumes a 50% duty cycle.
    "pad-slack": "+0.975 ns",  # gl-timed on the lock RTL with the SDF fix (branch gl-timed-sdffix ab4d648d): 178/178 at typ/slow/fast, 0 SDF errors
    # Area of the signed-off layout: final "Cell type report" and STA summary in the gds job log of run 48342849016 (lock commit).
    # Core area 1,208,172.67 um^2 (DPL-0006); die 1,724.16 x 710.64 um. Percentages are of the core area.
    "area-util": "61.4%",          # util 0.613941 with the SRAM macros
    "area-util-std": "53.0%",      # stdcell 0.530083: standard cells in the area the macros leave
    "area-core": "1,208,173",
    "area-cells": "40,549",        # placed instances without fill: 4 macros + 40,545 standard cells
    "area-macros": "215,602",      # 4 SRAM macros, 17.8%
    "area-logic": "24,309",        # multi-input combinational cells and inverters (tie cells included), 232,009 um^2, 19.2%
    "area-flops": "2,430",         # sequential cells, 119,097 um^2, 9.9%
    "area-repair": "13,079",       # timing-repair buffers, 159,898 um^2, 13.2%
    "area-otherbuf": "616",        # buffers 173, clock buffers 413, clock inverters 30: 14,537 um^2, 1.2%
    "area-fill": "35.0%",          # 54,280 fill cells, 422,525 um^2
    # Power estimate (docs/power.md): power run 48387097837, OpenSTA report_power on gate-level VCDs of the lock layout
    # (gds run 48342849016), typ corner 1.20 V 25 C, 50 MHz. An estimate, not a measurement; pads excluded.
    "power-run": 48387097837,
    "power-typ": "13 mW",
    "power-idle": "12.99",
    "power-uart": "13.13",
    "power-vga": "13.62",
    "power-eth": "14.18",
    # Shipped programs on the signed-off netlist (docs/gl-programs.md): gl-programs run 48646348452 (branch gl-68-reset, merged to main as 3a4dd021; green; its summary.json: 68 of 68 shipped programs, 156 of 156 jobs, missing none), typ corner, 20 ns. The same run holds the reset-release sweep (test/test_reset_release.py): rst_n released at every 0.1 ns of the 20 ns clock, RTL and timed gates.
    "glp-programs": "68",          # all 68 programs that are not superoptimiser variants
    "reset-sweep": "200 of 200",   # release instants, on the RTL and on the timed gates (typ corner)
    "reset-sweep-run": 48646348452,
    "ni-all-run": 48915501079,     # ni-all counted run, 12 Dec: 9 PASS, 8 UNKNOWN (6 induction not closed at k = 96, 2 step time cap), 0 FAIL; docs/ni-all-results.md, formal/niall/RULES.md (run at 6ad9b957 on branch ni-all)
    "ni-all-pass": "9 of 17",
    # Receive round (stranger/RECEIVE-PREREG.md, pre-registered at 71baeea0; results stranger/RECEIVE-RESULTS.md): 8 drawn by
    # drand quicknet 34706812; model verdicts stranger/results-receive/model-verdicts.txt; RTL reruns and both sigrok-cli
    # builds in receive.yaml run 48807536113 on 43ed1cf7 (all 8 PASS, RTL = model on every clock). Prediction 3 of 8.
    "receive-run": 48807536113,
    "receive-drawn": "8",
    "receive-pass": "8",
    "receive-predicted": "3",
    "recogniser-run": 48981304254,  # test run on nn-round9 cb6ce5dc (r9_n1 weights): test_recogniser_* incl. vote_v9 on the RTL
    "ni-all-unknown": "8",
    # ni-all2 declared follow-up, 15 Dec (docs/ni-all2-results.md, formal/niall2/PRENOTE.md): run 49629359931 on main c6b5fd5f,
    # the 8 ni-all UNKNOWN programs all PASS at k = 6 with helper invariants that are asserted and proved, not assumed.
    "ni-all2-run": 49629359931,
    "ni-all2-pass": "8 of 8",
    "ni-proved-total": "17 of 17",   # ni-all-pass + ni-all2-pass
    # Theorem T, 16 Dec (formal/oblivious-all/RESULTS-2026-12-16.md): the taint rule proved sound for every program at engine
    # level, unbounded; counted home-PC runs 49754911073 and 49757925047 (private runner, results JSON in the repo).
    "taint-controls": "40 of 40",
    # Theorem T at chip level (B2), 16 Dec (formal/oblivious-chip/RESULTS-2026-12-16.md): the whole chip, src/ unchanged, unbounded;
    # counted home-PC run 49842609310 (private runner, results JSON in the repo). Keep taint-controls for the engine proof.
    # History since 18 Dec: the current whole-chip proof is B3, with the pad loop (b3-controls, read from its results file below).
    "taint-chip-controls": "43 of 43",
    # Certify every pass, 16 Dec (docs/certify-results.md, formal/certify/RULES-2026-12-16.md): home-PC run 49759697511.
    "certify-proved": "67 of 77",
    # The ten not certified (docs/certify-results.md, the NOT CERTIFIED table): 5 UNKNOWN (no proof in the 60-minute budget, no
    # counterexample) and 5 whose proof closed but whose cover "the program moves a pad" was not reached (4) or timed out (1).
    "certify-unresolved": "10",
    "certify-timeout": "5",
    "certify-cover": "5",
    "certify-sw": "23 of 23",
    # Units, stated once (docs/verification.md, "Counting programs"): a program is one .pasm file in sw/programs (72: 68
    # plus four shorter variants: two found by the superoptimiser, two by hand and checked by it); a configuration is a program with the engine settings the
    # timing table lists (73: pulse_bits is listed twice). The timing counts (18, 30, 25, 48) are configurations.
    "programs": "72",
    "programs-gl": "68",
    "glp-jobs": "156",
    "glp-clocks": "12,915,518",
    "glp-edges": "145,302",
    "glp-mismatches": "0",
    "glp-decoders": "27 of 27",
    "glp-run": 48646348452,
    # 66 MHz cell-delay gate level at the slow and fast corners (docs/gl-slow66.md): chip tests run 48419321349 (its 24 test
    # shards and their merge are green; the run is red because its fuzz-merge job compared pins sampled before reset, fixed
    # and rerun green as 48445320927, the random programs). The green record of the chip tests at 66 MHz is gl-timed-66-run. Power-on with every flop and SRAM word X (docs/gl-xprop.md): run 48445324960.
    "gl-slow66-count": "178 of 178",
    "gl-slow66-run": "48419321349",
    "gl-slow66-random": "200 of 200",
    "gl-slow66-random-run": "48445320927",
    "gl-xprop-sims": "212",
    "gl-xprop-run": "48445324960",
    # Overnight board soak, 9-10 Dec (docs/board-soak.md; docs/media/board-soak-2026-12-10/status.md line 50): Basys 3,
    # three-engine lockstep and on-chip-loopback BERT, 23:56:59 to 08:01:52 GMT; host tool board-counterparty 38eb562b.
    "soak-lockstep-runs": "196",
    "soak-ticks": "294,000",
    "soak-mismatches": "0",
    "soak-bert-runs": "185",
    "soak-bert-bits": "1,204,253,046",
    "soak-bert-errors": "0",
    "soak-reruns": "11",
    # Second overnight soak, 11 Dec (docs/board-soak-2026-12-11.md; docs/media/overnight-2026-12-11/summary.json): the same
    # board, bitstream and host tool over pyftdi/libusb, 00:12:15 to 07:31:21 GMT. The link's latency timer was about 12 ms
    # during check, lockstep and BERT (pyftdi resets it), so no page calls this a 1 ms link.
    "soak2-lockstep-runs": "238",
    "soak2-ticks": "357,000",
    "soak2-mismatches": "0",
    "soak2-bert-runs": "234 of 238",   # 4 runs ended in a host-side assertion and gave no count
    "soak2-bert-bits": "1,004,191,077",
    "soak2-bert-errors": "0",
    "soak2-reruns": "0",
    "soak2-host-errors": "4",
    "soak2-link-ms": "12 ms",
    # Overnight CI, 10-11 Dec (docs/media/overnight-2026-12-11/summary.json).
    # Timing-tool enumeration on GitHub, six alphabets (fb n=8, regs n=9, prov n=10, full n=2, reduced n=3, micro n=4):
    # runs 48676541472, 48676546147, 48676551217, 48676555437, 48676560287, 48676564344.
    "enum-alphabets": "six",
    "enum-programs": "303,468",
    "enum-variants": "3,738,048",
    "enum-qualified": "2,384,378",
    "enum-runs": "581,448,960",
    "enum-holes": "0",
    "enum-incomplete": "52,992",       # full n=2: 3,245; reduced n=3: 49,747; counted as not qualified (sw/pemu/timing.py)
    "enum-run-fb": 48676541472, "enum-run-regs": 48676546147, "enum-run-prov": 48676551217,
    "enum-run-full": 48676555437, "enum-run-reduced": 48676560287, "enum-run-micro": 48676564344,
    # 60 MHz timed gate level (CLK_NS 16.667, cell delays, three corners): gl-timed run 48647611197 on gl60-fix a36a67b6.
    "gl60-count": "181 of 181",
    "gl60-clock": "60 MHz",
    "gl60-run": 48647611197,
    # Timed gate level with wire (interconnect) delays and setup/hold checks, typ corner, 20 ns: gl-timed run 48674232422
    # on gl-wires-classify 10ca8489. 507 violations = 252 reset-asserted first edge + 74 + 181 on input synchroniser stage 1.
    "glw-count": "181 of 181",
    "glw-violations": "507",
    "glw-run": 48674232422,
    # The five "Check it yourself" commands on clean machines (docs/repro-check.md): run 48473470266, all five pass on
    # Ubuntu 24.04 (container and runner, both jobs green); on macOS four pass and check 3 is skipped (needs Icarus 12),
    # and the macOS job's compare step counts that skip as a failure, so the run as a whole shows red. No green rerun yet.
    "repro-check-run": "48473470266",
    # Private container replays of the sigrok-cli judges (stranger/REPLAYS-RESULTS.md, private run 48444487290).
    "judge-replays": "28 agree, 0 differ",
    # Bounded exhaustive check of the timing tool (docs/timing-soundness.md): full N = 2, reduced N = 3, micro N = 4.
    "timing-enum-variants": "1,984,944",
    # FlexRay drains a 16-bit FIFO word every 100 clocks, LFAST every 160 (docs/writeup.md, Protocol draw results).
    "flexray-clocks": "100",
    # 204 = 24 SCK periods of 8 clocks plus CS_N set-up and release (stranger/RTL-SPI-ALL-RESULTS.md, "Per attempt";
    # test/rtl_bench.py transfer; docs/programming.md). "About 220" was the estimate in the rerun's rules and the task sheets.
    "spi-write-clocks": "204",
    "protocols": "27",
    # FPGA: basys3 run 48274166148 bitstream; check reads chip ID 0x5045 at 50.000 MHz, selftest PASSED (9 Dec).
    "fpga": "Runs on a Basys 3 FPGA board: self-tests pass, VGA runs, timing measured with a 5 ns probe and, on 10 Dec, a lab scope; ten one-pin protocol captures decode in sigrok-cli; an audio codec, an I²C target and an lwIP network stack have answered it, and a Mac took it as a USB keyboard.",
    # Board probe, 9 Dec (board-probe ca01aff5, docs/board-probe.md; docs/media/board/*.json).
    "reflex-band": "20.0 ns",
    "board-pad": "12.4 ns",
    "bridge-board": "5,000 of 5,000",
    "board-probe-rev": "ca01aff5",
    "vga-fix-rev": "f9ef1c4b",
    # Defined once; README and docs use the same values (tools/selfcheck.py).
    "gds-lock-run": "48342849016",  # gds on the lock commit: gds and precheck green; same metrics.csv as the sign-off run
    "sigrok-replay-run": "48380874842",  # every stranger attempt through sigrok-cli built from source: 68/68 identical
    "sweep-strict": "22 of 28",
    "sweep-raw": "27 of 28",
    "rtl-rerun-clocks": "100.6 million",  # stranger/README.md rule 8: 30 attempts
    "rtl-rerun-attempts": "30",
    "can-rx-line": "45",  # sw/programs/can_rx_line.pasm: 45 words since the DLC cap of 14 Dec (pemu.asm; docs/new-protocols.md); can_rx.pasm: 64
    "can-rx": "64",
    "eth-tx-fcs": "31",
    "eth-rx-line": "31",
    "usb-dev": "346",
    "usb-hid": "363",  # sw/programs/usb_ls_hid.pasm; VID:PID 1209:0002 is a pid.codes test PID
    "sigrok-checks": "28",  # python3 -m pemu.independent: 28/28 (usb_hid_keyboard added)
    # 10 Dec 2026: a Mac enumerated the keyboard from the Basys 3 and took typed text (test/board/2026-12-10-usb-keyboard-mac-session).
    "usb-status": "enumerates as a vendor device and as a keyboard in simulation (model and RTL); from the FPGA board, the keyboard has typed text to a Mac",
    "repro-full": "about 2 hours",
    "repro-run": "48274160339",  # reproduce --full on 269e657b
    "pad-minutes": "28 and 19 minutes",  # formal-pads 48342880770 jobs formal-pads and formal-pads-ct
    "mutate-yosys": "282 of 300",
    "mutate-blind": "271 of 300",
    "mutate-blind-run": "47550608043",  # pre-declared score, run 47550608043 (test/MUTATION_AUTO_RESULTS.md); 282 after 5 tests written against survivors
    "mutate-run": "48342886656",
    "cleanroom": "650 of 650",
    # ISA conformance proof (formal/isa.sh, branch formal-isa 5ccaf573): run 48385506852, BMC + k-induction, 4/4 covers, 15/15 mutations
    "isa-run": "48385506852",
    "isa-mutations": "15 of 15",
    "isa-scope": "one engine's RTL matches a spec written from docs/isa.md, tick by tick from any reachable state, for any instruction word; excluded: clocks where the host or DMA touches that engine, when ticks happen, and pe_core arbitration, packet RAM, DMA and MAC.",
    # Tool-chosen mutants, triaged (docs/verification.md section 4a, branch mut-triage bca862a2): 18 survivors of mutate-run.
    "mutate-survivors": "18",
    "mutate-equivalent": "15",     # 12 proved by equiv_simple/equiv_induct, 3 by argument (test/mutation-lock/classify.txt)
    "mutate-proved": "12",         # classify.txt lines marked "equivalent": 9 by equiv_simple/equiv_induct, 3 at the top-level pins
    "mutate-argued": "3",          # mutants 71, 134 and 253: the tool says "unproven"; docs/verification.md section 4a gives the argument
    "mutate-gaps": "3",
    "mutate-open": "0",
    # Board-run witness folders (test/board/README.md, branch board-witness 0cbeaf73): python3 tools/check_witness.py.
    "witness-folders": "13",       # 10 of 9 Dec, the lab I2C witness of 10 Dec (test/board/2026-12-10-lab/i2c/witness) and the two USB keyboard runs of 10 Dec: 9 PASS, 4 FAIL
    "witness-recorded-fail": "4",
    # WS2812 on the board (test/board/2026-12-09-capture/README.md): low times outside the datasheet's +-150 ns; fixed in d41a6622,
    # recaptured PASS in test/board/2026-12-09-capture-ws2812 (T0L 835 to 840 ns, T1L 470/475 to 480 ns).
    # That T1L is under the WS2812B V5 minimum (580 ns); the shipped program (equal-length 11-tick bits) has a 600 ns T1L and 960 ns T0L, timed on the board in the 14 Dec live-reload run (test/board/2026-12-14-lab/swap3), no LED attached.
    # XIAO hardware UART (board-witness 9f687732): test/board/2026-12-09-xiao-uart-hw-forward PASS, -reverse FAIL.
    # These two keys are the FIRST firmware's measured low times in the 9 Dec capture, both a recorded FAIL
    # (test/board/2026-12-09-capture/README.md rows T0L and T1L). They are not the shipped program's timing (T1L 600 ns).
    "ws2812-t0l": "955 to 960 ns",
    "ws2812-t1l": "355 to 360 ns",
    "ws2812-fix-rev": "d41a6622",
    "usb-reply-clocks": "117",
    "board-capture-run": 48370602267,  # sigrok-cli on the board captures (branch board-capture 4777d9f1)
    "fpga-run": "48274166148",
    # Bridge (branch bridge, docs/bridge.md, commit 0d698c6b).
    "bridge-window": "1,982 to 1,988 clocks",
    "bridge-us": "39.64 to 39.76 µs",
    "bridge-frames": "1,160",
    # Ratios the pages state that are fixed by the keys above (asserts at the end of this file tie them together), so that
    # every "X of Y" on a headline page is a value here (tools/check_numbers.py).
    "blind-first-of68": "60 of 68",
    "timing-fixed-of": "17 of 48",
    "timing-flagged-of": "31 of 48",
    "pad-neg-caught": "48 of 48",   # formal-pads run 48342880770: 48/48 counterexamples
    "gl-zero-delay": "181 of 184",  # gds run 48342849016, zero-delay gate level, 3 skipped
    "round6-shipped": "10 of 11",
    "round7c-shipped": "9 of 11",
    "reflex-late": "8 of 20,000",
    "timing-writers-of-configs": "48 of 73",
    "blind-new-of68": "50 of 68",
    "round6-shown-of": "6 of 9",
    "witness-fail-of": "4 of 13",   # 9-10 Dec board records (docs/writeup.md, "What the checks caught")   # docs/board-probe.md: program-memory writes, one clock later
    # Board witness folders (test/board/README.md, branch final fa297072): python3 tools/check_witness.py reports
    # "84 of 84 witnesses hold" (each recorded verdict, PASS or FAIL, recomputes from its raw data; 84th = 2026-12-15-board-all). CI's floor stays 73.
    "witness-count": "84",
    "witness-hold": "84 of 84",
    # The nine protocols the brief names, each exchanging data with a real device on the Basys 3 (docs/lab-2026-12-14.md,
    # the bench page, docs/writeup.md "The nine protocols in the brief").
    # A count of protocols that exchanged data, not of passing results: PS/2's result of record is the FAIL of rerun 1
    # (docs/lab-2026-12-14.md, "PS/2"; record rule in test/board/declarations/2026-12-14-ps2-basys-hid.md), so every
    # page that states it carries BRIEF_PS2 beside it.
    "brief-board": "9 protocols",   # owner, 21 Dec: back from "9+" (no test record of VGA, LEDs or MIDI against a real device)
    # sw/tests/TIMING-ALL72-RESULTS.md: a pre-registered run gave each of the 73 configurations a checked timing class
    # (tested, not proved); 6 were not driven far enough to judge.
    "timing-classed": "73",
    "timing-unexercised": "6",
    "timing-unexercised-of": "6 of 73",
    "engines": "three",
}
N["enum-holes-of"] = f"{N['enum-holes']} of {N['enum-qualified']}"


# ---------------------------------------------------------------------------------------------------------------------
# Numbers read from the results files themselves (added 15 Dec for the write-up rewrite, E brief items 1-22). Each key is
# parsed from the file its SOURCES entry names, so a results file and the pages cannot drift apart: if a file's wording
# changes, the import fails here instead of a page going stale. The pattern after each key says what is read.
_ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]


def _grab(rel, pattern, flags=0):
    """The groups of the first match of pattern in a repository file; fails loudly if the file no longer says it."""
    m = re.search(pattern, (_ROOT / rel).read_text(), flags)
    assert m, f"sitenums: {rel} no longer matches {pattern!r}"
    return m.groups()


def _c(n):
    """An integer as the pages write it: 10000 -> '10,000'."""
    return f"{int(n):,}"


# Round 5 (stranger/ROUND5-RESULTS.md): 68 transmitters written blind, judged by the model, sigrok-cli and the RTL.
_r5 = "stranger/ROUND5-RESULTS.md"
# The playable opening of the Summary (19 Dec): every byte through a UART sender that branches on each bit (docs/site/all_bytes.py).
_bytes = json.loads((_ROOT / "docs/site/uart-all-bytes.json").read_text())["programs"]
assert _bytes["shipped"]["misread"] == _bytes["balanced"]["misread"] == 0
N["bytes-misread"] = f"{_bytes['branching']['misread']} of 256"
_branchy, _fix = "docs/site/scrolly_branchy.pasm", "docs/site/how/make_tool.py"
N["uart-high-delay"], = _grab(_branchy, r"set pins, 1\s+\[(\d+)\]\n\s+jmp next")
N["uart-fixed-delay"], = _grab(_fix, r'fixed = src\.replace\(one, "set pins, 1\s+\[(\d+)\]"')
N["instruction-ticks"], = _grab("docs/isa.md", r"every instruction takes exactly `(\d+) \+ delay")
N["uart-high-ticks"], N["uart-fixed-ticks"] = _grab(_fix, r"Your fix: (\d+) to (\d+)")
for _arm in ("uart-high", "uart-fixed"):
    assert int(N[_arm + "-ticks"]) == int(N["instruction-ticks"]) + int(N[_arm + "-delay"])

_sq = "stranger/inv-squish/SPEC.md"
N["squish-date"] = _grab(_sq, r"on (\d+) Dec 2026")[0] + " December"
N["squish-longer"], N["squish-shorter"] = _grab(_sq, r"A (\d) bit makes the next symbol one unit longer, a (\d) bit one unit shorter")
N["squish-unit"], = _grab(_sq, r"Unit u = (\d+ ns)")
N["squish-reference"], = _grab(_sq, r"reference: length (\d+), no data")
N["squish-low"], N["squish-high"], _snap = _grab(_sq, r"length (\d+) or (\d+), the next symbol is a snap: length (\d+)")
assert _snap == N["squish-reference"]

_turn = "stranger/inv/f04b/SPEC.md"
N["turnstile-positions"] = _grab(_turn, r"(\w+) F steps in a row, or\nfour R steps in a row, is a full turn")[0].lower()
N["turnstile-forward"], N["turnstile-back"] = _grab(_turn, r"A data bit (\d) is an F step, a data bit (\d) is an R step")

N["round5"], = _grab(_r5, r"\*\*(\d+ of \d+) pass\*\* every judge")
N["round5-predicted"], N["round5-range"] = _grab(_r5, r"Prediction \(written before any session\): (\d+) of 68, range (\d+ to \d+)")
N["round5-fail"], _r5pass, N["round5-hosthelp"] = _grab(_r5, r"Grades: fail (\d+), pass (\d+), pass with host help (\d+)")
N["round5-breaches"], = _grab(_r5, r"Breaches: (\d+)")
N["round5-rtl-run"], = _grab(_r5, r"set=round5 run \[(\d+)\]")
N["round5-rtl-rerun"], = _grab(_r5, r"labelled rerun \[(\d+)\]")
N["round5-sigrok-run"], = _grab(_r5, r"set=round5 rerun \[(\d+)\]")
assert int(N["round5-fail"]) + int(_r5pass) + int(N["round5-hosthelp"]) == 68 and N["round5"] == f"{_r5pass} of 68"
# Round 5 per decoder (the Verdicts table): {decoder: (model PASS, RTL PASS, grade)}. The summary's figures draw these.
ROUND5_ROWS = {m[0]: (m[1].startswith("PASS"), m[2].startswith("PASS"), m[3]) for m in re.findall(
    r"^\| ([a-z0-9_-]+) \| (\w+)[^|]*\| [^|]*\| (\w+)[^|]*\| [^|]*\| [^|]*\| \*\*([a-z ]+)\*\* \|$",
    (_ROOT / _r5).read_text(), flags=re.M)}
assert len(ROUND5_ROWS) == 68 and sum(g == "pass" for *_, g in ROUND5_ROWS.values()) == int(_r5pass)
assert sum(g == "fail" for *_, g in ROUND5_ROWS.values()) == int(N["round5-fail"])
assert sum(g == "pass with host help" for *_, g in ROUND5_ROWS.values()) == int(N["round5-hosthelp"])
N["round5-model"] = f"{sum(m for m, _, _ in ROUND5_ROWS.values())} of 68"   # judge 1, the Python model
N["round5-rtl"] = f"{sum(r for _, r, _ in ROUND5_ROWS.values())} of 68"     # judge 4, the RTL (labelled rerun included)
# The Round 5 caveats the scorecard states (red team, 15 Dec): fail loudly if the record stops saying them.
_grab(_r5, r"three days after the registered schedule")
_grab(_r5, r"3 harness faults \(ac97, microwire, swd\); their labelled rerun")
_grab("stranger/ROUND5-PREREG.md", r"Every session is a fresh Claude Code session \(`claude -p`, model Claude\s+Opus")
# Round 5 controls (stranger/ROUND5-CONTROLS-RESULTS.md, prediction in stranger/ROUND5-CONTROLS.md).
_r5c = "stranger/ROUND5-CONTROLS-RESULTS.md"
N["round5-controls"], = _grab(_r5c, r"\*\*(\d+ of \d+) controls rejected\*\*")
_weak, _tol, _ign = _grab(_r5c, r"Accepted controls by reading: weakness (\d+), tolerance (\d+), ignored (\d+)\.")
N["round5-controls-weak"] = _weak
N["round5-controls-run"], = _grab(_r5c, r"GitHub run \[(\d+)\]")
_pred, _lo, _hi = _grab("stranger/ROUND5-CONTROLS.md", r"\| \*\*total\*\* \| \*\*\d+\*\* \| \*\*(\d+)\*\* \| \*\*(\d+)-(\d+)\*\*")
N["round5-controls-predicted"], N["round5-controls-range"] = _pred, f"{_lo} to {_hi}"
_rej, _run = map(int, N["round5-controls"].split(" of "))
assert _run - _rej == int(_weak) + int(_tol) + int(_ign), "round5-controls: accepted = weakness + tolerance + ignored"
N["round5-controls-accepted"] = str(_run - _rej)   # 93 = weakness 6 + tolerance 79 + ignored 8
# Cross-vendor round (stranger/XVENDOR-RESULTS.md): receivers written by OpenAI GPT agents from the manual.
_xv = "stranger/XVENDOR-RESULTS.md"
for _ph in ("a", "b"):
    _tot, _ok, _p, _plo, _phi = _grab(_xv, rf"\| {_ph.upper()} \| (\d+) \| \*\*(\d+)\*\* \| (\d+) \((\d+) to (\d+)\) \|")
    N[f"xvendor-{_ph}"], N[f"xvendor-{_ph}-predicted"], N[f"xvendor-{_ph}-range"] = f"{_ok} of {_tot}", _p, f"{_plo} to {_phi}"
N["xvendor-b-literal"], = _grab(_xv, r"would be \*\*(\d+ of \d+)\*\*\.")
N["xvendor-b-literal-rc6"], = _grab(_xv, r"phase B would be \*\*(\d+ of \d+)\*\* with the line above")
N["xvendor-run-a"], N["xvendor-run-b"] = re.findall(r"actions/runs/(\d+)", _grab(_xv, r"(\| RTL in lockstep \(Verilator\) \|[^\n]*)")[0])[:2]
# Invented protocols (stranger/INVENTED-RESULTS.md): 30 drawn from 36 sealed, each written by Claude and by GPT.
_inv = "stranger/INVENTED-RESULTS.md"
N["invented-claude"], N["invented-gpt"] = _grab(_inv, r"\*\*Claude (\d+ of \d+) pass, GPT (\d+ of \d+) pass\*\*")
N["invented-claude-predicted"], N["invented-claude-range"] = _grab(_inv, r"\| Claude passes \(of 30\) \| (\d+) \((\d+ to \d+)\)")
N["invented-gpt-predicted"], N["invented-gpt-range"] = _grab(_inv, r"\| GPT passes \(of 30\) \| (\d+) \((\d+ to \d+)\)")
N["invented-shared-predicted"], N["invented-shared"] = _grab(_inv, r"\| shared failures \(shared misses\) \| (\d+) \([^)]*\) \| (\d+) \|")
N["invented-controls"], = _grab(_inv, r"\| controls rejected \|[^|]*\|[^|(]*\((\d+ of \d+)\)")
N["invented-rtl"], = _grab(_inv, r"\*\*(\d+ of \d+) PASS\*\*, model and RTL equal")
N["invented-rtl-run"], = _grab(_inv, r"invented\.yaml run \[(\d+)\]")
N["invented-gl"], N["invented-gl-runs"] = _grab("stranger/INVENTED-GATELEVEL-RESULTS.md", r"\*\*(\d+ of \d+) hand-ins pass on the signed-off layout's gates, (\d+ of \d+) runs")
N["invented-pool"], N["invented-drawn"] = _grab(_inv, r"pool sealed \((\d+) eligible.*?drand round \d+; (\d+) entered", re.S)
N["invented-help"], = _grab(_inv, r"other (\d+) hand-ins are graded pass with host help")
# Count protocols separately from submissions. The RTL run covered both submissions for each task.
_inv_table = "stranger/results-invented/TABLE.md"
_tasks = re.findall(r"^\| (f\d+[ab]) \| [^|]+ \| (tx|rx) \| (PASS|pass with host help) \| (PASS|pass with host help) \|$",
                    (_ROOT / _inv_table).read_text(), re.M)
N["invented-working"] = str(len({task for task, *_ in _tasks}))
assert N["invented-working"] == N["invented-drawn"] == str(len(_tasks))
assert N["invented-rtl"] == f"{2 * len(_tasks)} of {2 * len(_tasks)}"
assert sum(c != "PASS" for _, _, c, _ in _tasks) == int(N["invented-shared"])
assert sum(c == g == "pass with host help" for _, _, c, g in _tasks) == int(N["invented-shared"])
N["invented-senders"] = str(sum(direction == "tx" for _, direction, _, _ in _tasks))
assert all(c == g == "PASS" for _, direction, c, g in _tasks if direction == "tx")
# The envelope every invented protocol fits (stranger/INVENTED-PREREG.md, "The envelope"): GPT fact audit, 20 Dec.
N["invented-max-wires"], = _grab("stranger/INVENTED-PREREG.md", r"Wires \| 1 to (\d+),")
N["invented-max-bits"], = _grab("stranger/INVENTED-PREREG.md", r"at most (\d+) payload bits")
N["invented-min-gap"], = _grab("stranger/INVENTED-PREREG.md", r"no wire changes twice within (\d+ ns)")
# The two-way round (stranger/DUPLEX-RESULTS.md, TALLYHOP), published 21 Dec with the owner's OK: 4 hand-ins, model and RTL.
_dx = "stranger/DUPLEX-RESULTS.md"
# Hand-ins that carry the timing guarantee (stranger/TIMING-HANDINS-2026-12-21.md), published 21 Dec with the owner's OK.
_th = "stranger/TIMING-HANDINS-2026-12-21.md"
N["th-date"] = _grab(_th, r"guarantee\? \((\d+) Dec 2026\)")[0] + " December"
N["th-qualify"], N["th-tx"] = _grab(_th, r"\*\*Transmitters \(the hand-ins that drive pins\): (\d+) of (\d+) qualify\*\*")
N["th-proved"], = _grab(_th, r"\*\*(\d+) of the \d+ also hold a solver certificate\*\*")
N["duplex"], = _grab(_dx, r"\*\*(\d+ of \d+) PASS\*\*, model and RTL equal")
N["duplex-window"] = " ".join(_grab(_dx, r"must start its reply (\d+ to \d+) us after")) + " µs"
_reply = r" \(the chip's replies\) \| \d+ \| [\d,]+ \((\d+\.\d+) us\) \| [\d,]+ \((\d+\.\d+) us\)"
N["duplex-claude-reply"] = " to ".join(_grab(_dx, r"\| duplex-answer-claude" + _reply)) + " µs"
_early, _late = _grab(_dx, r"\| duplex-answer-gpt" + _reply)
assert _early == _late
N["duplex-gpt-reply"] = _early + " µs"
# The ablation study (stranger/ABLATION-RESULTS.md): the "Beyond PIO" features off; the slow host run is exploratory.
_ab = "stranger/ABLATION-RESULTS.md"
N["ablation-sample"], = _grab(_ab, r"programmed all (\d+) sampled invented protocols")
N["ablation-handins"], = _grab(_ab, r"All (\d+) hand-ins pass the same judge")
N["ablation-slow-with"], N["ablation-slow-without"] = _grab(_ab, r"\| 1,000 clocks \(20 us\) \| (\d+ of \d+) \| (\d+ of \d+)")
N["pio-imem"], = _grab(_ab, r"a stock PIO\s+block shares (\d+)")
# The subset limits each engine separately. A real PIO block shares its instruction memory.
_pio = "stranger/ABLATION-PIO-RESULTS.md"
N["pio-words"], N["pio-plain"], N["pio-help"] = _grab(
    _pio, r"\| plain PIO, (\d+) words per engine \| \*\*(\d+ of \d+)\*\* \((\d+) work with host help\)")
N["pio-fit"], _shared = _grab(_pio, r"(\d+ of \d+)\s+would fit a real (\d+)-word block")
assert _shared == N["pio-imem"]
_plain, _total = map(int, N["pio-plain"].split(" of "))
assert _plain + int(N["pio-help"]) == _total  # No submission failed.
N["pio-drand"], = _grab(_pio, r"drand quicknet round (\d+)")
_indep = "stranger/INDEP-RESULTS.md"
N["indep"], = _grab(_indep, r"\*\*(\d+ of \d+) pass\*\*, on the model and on the RTL")
N["indep-drand"], = _grab("stranger/inv-indep/beacon-seed.txt", r"drand quicknet round (\d+)")
# Coverage sweep (sw/tests/sweep-protocols/record): 10,000 random variants of one parametrised program, not protocols.
_sw = "sw/tests/sweep-protocols/record/"
_v, _ok, _bad, _inf = _grab(_sw + "REPORT.md", r"Variants: (\d+)\. PASS (\d+), FAIL (\d+), INFEASIBLE (\d+)")
N["sweep-variants"], N["sweep-pass"], N["sweep-fail"], N["sweep-infeasible"] = _c(_v), _c(_ok), _bad, _c(_inf)
assert int(_ok) + int(_bad) + int(_inf) <= int(_v)
N["sweep-pairwise"], = (f"{p}%" for p in _grab(_sw + "REPORT.md", r"\(([\d.]+) %\)"))
N["sweep-rtl"], = _grab(_sw + "RTL-SAMPLE.md", r"\*\*Result: (\d+ of \d+) PASS")
N["sweep-rtl-run"], = _grab(_sw + "RTL-SAMPLE.md", r"Run: \[(\d+)\]")
N["sweep-controls"], = _grab(_sw + "ACCEPTED-CONTROL.md", r"gives (\d+ of \d+) controls rejected")
# Receive round's predicted range (stranger/RECEIVE-RESULTS.md) and the costs the owner approved on 15 Dec (docs/ai-usage.md,
# "Costs": the AI and CI figures are the owner's; the blind-round figure rounds the recorded list-price total there).
N["receive-range"], = _grab("stranger/RECEIVE-RESULTS.md", r"prediction: 3 of 8, range (\d+ to \d+)")
N["cost-ai"], = _grab("docs/ai-usage.md", r"\*\*AI: about (\$[\d,]+), my estimate\.\*\*")
N["cost-blind-list"], = _grab("docs/ai-usage.md", r"\*\*Blind-round sessions: about (\$[\d,]+) at list API prices\.\*\*")
N["cost-ci-list"], = _grab("docs/ai-usage.md", r"\*\*GitHub Actions: about (\$[\d,]+) at list price")
_cost_rows = re.findall(r"^\| [^|*]+\| (\d+) \| ([\d.]+) \|", (_ROOT / "docs/ai-usage.md").read_text().split("## Costs", 1)[1].split("\n## ", 1)[0], re.M)
_cost_total = _grab("docs/ai-usage.md", r"\| \*\*Total\*\* \| \*\*(\d+)\*\* \| \*\*([\d.]+)\*\* \|")
assert sum(int(n) for n, _ in _cost_rows) == int(_cost_total[0]) and f"{sum(float(c) for _, c in _cost_rows):.2f}" == _cost_total[1], "ai-usage.md cost table does not add up"
assert _grab("stranger/ROUND5-SESSIONS.md", r"\| \*\*total\*\* \| (\d+) \| \*\*([\d.]+)\*\*") in _cost_rows, "ai-usage.md Round 5 cost row differs from ROUND5-SESSIONS.md"
# Spec judges (docs/spec-judges.md) and the spec audit (docs/spec-audit.md): layer 1 of the timing story.
N["spec-within"], N["spec-violate"], N["spec-nospec"] = _grab(
    "docs/spec-judges.md", r"\*\*Summary: (\d+ of \d+) pin-driving programs meet every checked limit[^;]*; (\d+) violate[^;]*; (\d+) have no")
assert int(N["spec-within"].split()[0]) + int(N["spec-violate"]) + int(N["spec-nospec"]) == int(N["spec-within"].split()[-1]) == int(N["timing-writers"])
_neg = (_ROOT / "docs/spec-judges.md").read_text().split("## Negative controls", 1)[1].split("\n## ", 1)[0]
_rows = [l for l in _neg.splitlines() if l.startswith("| `")]
N["spec-controls"] = f"{sum('fails, as it must' in l for l in _rows)} of {len(_rows)}"
N["spec-audit-50"], N["spec-audit-protocols"] = _grab("docs/spec-audit.md", r"\*\*Summary: (\d+ of \d+) parameters within spec across (\d+) protocols at 50 MHz")
# Round 8 board replay (stranger/ROUND6B-RESULTS.md): the headline count and the owner's prediction.
N["round8"], = _grab("stranger/ROUND6B-RESULTS.md", r"\*\*(\d+ of \d+) capturable attempts decode")
N["round8-predicted"], = _grab("stranger/ROUND6B-RESULTS.md", r"The owner predicted \*\*(\d+) PASS")
# Live swap (test/board/declarations/2026-12-14-swap3.md, witness test/board/2026-12-14-lab/swap3/verdict.json).
N["swap3-reloads"], = _grab("test/board/declarations/2026-12-14-swap3.md", r"swapped from WS2812 to I2C and back (\d+) times")
_sv = __import__("json").loads((_ROOT / "test/board/2026-12-14-lab/swap3/verdict.json").read_text())
assert _sv["go"] is True
N["swap3-checks"] = f"{sum(c['ok'] for c in _sv['checks'])} of {len(_sv['checks'])}"
N["swap3-uart-frames"] = _c(next(c["value"] for c in _sv["checks"] if c["check"] == "UART: frames received"))
N["swap3-spi-words"] = _c(next(c["value"] for c in _sv["checks"] if c["check"].startswith("SPI: every word")).split(" of ")[1])
N["swap3-ws-bytes"] = _c(next(c["value"] for c in _sv["checks"] if c["check"].startswith("WS2812: every byte")).split(" of ")[1])
# Every UART start-to-start interval and every SCK period stayed within one checker sample of its mean.
_iv = {c["value"] for c in _sv["checks"] if c["check"].startswith(("UART: every start-to-start interval", "SCK: every period")) and c["ok"]}
assert len(_iv) == 1, "swap3-interval: UART and SCK checks must both pass with one bound"
N["swap3-interval"], = _iv
# One clock at the guaranteed clock (the swap's "did not change by one clock (20 ns)").
N["clock-ns"] = f"{1000 // int(N['run-clock'].split()[0])} ns"
# CAN receive of chosen frames from a TI C2000 (test/board/2026-12-14-lab/can-chosen-c2000-rerun1; run A FAILed first).
_cc = "test/board/2026-12-14-lab/can-chosen-c2000-rerun1/README.md"
assert _grab(_cc, r"Verdict: \*\*(\w+)\*\*") == ("PASS",)
_sent, = _grab(_cc, r"sender frames sent \('done N'\) \| \d+ to \d+ \| (\d+), n")
_miss, = _grab(_cc, r"\| frames missing \| 0 to 0 \| (\d+), n")
N["can-chosen"] = f"{int(_sent) - int(_miss)} of {_sent}"
# Board runs against real devices: one definition for every page (settled 15 Dec; docs/fpga.md, the bench page, README).
#   run of record   a run against a real device that wrote a witness folder and is not a diagnostic; FAILs and reruns
#                   count. On 14 Dec each was declared before it ran (test/board/declarations).
#   diagnostic      an undeclared, off-record run made to find the cause of a FAIL; published, never a result.
#   result of record  per declared row, its first complete run (the declarations' record rule); not a count of runs.
# 14 Dec (test/board/2026-12-14-lab/README.md): 26 runs of record = 23 in the matrix + 3 that evening (swap3, C2000 run A
# and rerun 1), 13 PASS and 13 FAIL (2 of the FAILs are harness faults whose witness records FAIL); 3 more matrix starts
# were harness faults that wrote no witness folder (LOG.md only, not counted); 41 diagnostics = 34 in the matrix session
# (3 bridge, 30 JTAG, 1 SWD) + 7 swap3 bring-up runs, 4 PASS and 37 FAIL.
# 9 to 14 Dec: 34 runs of record = those 26 + 8 of 9 to 11 Dec (2 XIAO UART, 1 I2C, 2 USB keyboard, 3 debugprobe UART:
# 5 PASS, 3 FAIL), so 18 PASS and 16 FAIL. The witness.json files are counted below; the pages must agree with them.
import json as _json  # noqa: E402
_wit = {p.parent.relative_to(_ROOT / "test/board").as_posix(): _json.loads(p.read_text())["verdict"]
        for p in (_ROOT / "test/board").rglob("witness.json")}
_lab = "2026-12-14-lab/"
_rec14 = [v for f, v in _wit.items() if f.startswith(_lab) and "/diag/" not in f]
_diag14 = [v for f, v in _wit.items() if f.startswith(_lab + "diag/")]
_EARLY_DEVICE = ["2026-12-09-xiao-uart-hw-forward", "2026-12-09-xiao-uart-hw-reverse", "2026-12-10-lab/i2c/witness",
                 "2026-12-10-usb-keyboard-mac-211723", "2026-12-10-usb-keyboard-mac-212332", "2026-12-11-uart-debugprobe",
                 "2026-12-11-uart-debugprobe-paced-57870", "2026-12-11-uart-debugprobe-paced-115741"]
_early = [_wit[f] for f in _EARLY_DEVICE]
assert set(_wit.values()) == {"PASS", "FAIL"} and len(_wit) == int(N["witness-count"]), len(_wit)
N["lab14-record-runs"], N["lab14-record-pass"], N["lab14-record-fail"] = (str(len(_rec14)), str(_rec14.count("PASS")), str(_rec14.count("FAIL")))
N["lab14-diag-runs"], N["lab14-diag-pass"], N["lab14-diag-fail"] = (str(len(_diag14)), str(_diag14.count("PASS")), str(_diag14.count("FAIL")))
_labrd = "test/board/2026-12-14-lab/README.md"
N["lab14-nowitness"] = str((_ROOT / _labrd).read_text().count("| HARNESS FAULT | none written"))
N["lab14-record-evening"] = "3"
N["lab14-record-matrix"] = str(len(_rec14) - int(N["lab14-record-evening"]))
N["lab14-diag-swap3"] = str(sum(1 for f in _wit if f.startswith(_lab + "diag/swap3-")))
N["lab14-diag-matrix"] = str(len(_diag14) - int(N["lab14-diag-swap3"]))
assert _grab(_labrd, r"14 Dec has (\d+) runs of record \((\d+) PASS, (\d+) FAIL, 2 of the FAILs harness faults\) and (\d+) off-record\s+diagnostics \((\d+) PASS, (\d+) FAIL\)") == (
    N["lab14-record-runs"], N["lab14-record-pass"], N["lab14-record-fail"], N["lab14-diag-runs"], N["lab14-diag-pass"], N["lab14-diag-fail"]), "lab README tally"
N["board-record-runs"] = str(len(_rec14) + len(_early))
N["board-record-pass"] = str(_rec14.count("PASS") + _early.count("PASS"))
N["board-record-fail"] = str(_rec14.count("FAIL") + _early.count("FAIL"))
N["board-record-early"] = str(len(_early))
assert _grab("docs/fpga.md", r"(\d+) runs of record, (\d+) PASS and (\d+) FAIL") == (
    N["board-record-runs"], N["board-record-pass"], N["board-record-fail"]), "docs/fpga.md run counts"
# board-all, 15 Dec (test/board/2026-12-15-board-all/witness.json; declaration test/board/declarations/2026-12-15-board-all.md,
# Amendment 1): every included unit on main at 800398b5 (248 units, 1 left out before the run because its player program does
# not fit) replayed on the Basys 3 and compared with the model's trace on every clock. Not a run against a real device, so it
# is not in board-record-runs. Counted from the witness file: one limit per unit, each "differences from the model", 0 to 0.
_ba = _json.loads((_ROOT / "test/board/2026-12-15-board-all/witness.json").read_text())
_ba_units = [lim for lim in _ba["limits"] if lim["measure"]["kind"] == "boardall_diff"]
assert _ba["verdict"] == "PASS" and len(_ba_units) == len(_ba["limits"])
N["boardall-units"] = f"{sum(lim['verdict'] == 'PASS' for lim in _ba_units)} of {len(_ba_units)}"
N["boardall-diffs"] = str(sum(lim["measured"]["max"] for lim in _ba_units))
assert N["boardall-units"] == "247 of 247" and N["boardall-diffs"] == "0", (N["boardall-units"], N["boardall-diffs"])
assert _grab("test/board/declarations/2026-12-15-board-all.md", r"\*\*all on `main`\*\* \| \*\*(\d+)\*\* \| \*\*(\d+)\*\*") == ("248", "247"), "board-all declaration units"
# One sentence for every page that counts board runs.
COUNT_BOARD_RUNS = (f"From 9 to 14 December the board made {N['board-record-runs']} runs of record against real devices: "
                    f"{N['board-record-pass']} PASS and {N['board-record-fail']} FAIL. {N['lab14-record-runs']} of them were on 14 December "
                    f"({N['lab14-record-pass']} PASS, {N['lab14-record-fail']} FAIL), each declared before it ran. "
                    f"A further {N['lab14-diag-runs']} off-record diagnostic runs that day are published and are not results.")
# Counts that follow from keys above, stated on their own in the write-up.
N["program-variants"] = str(int(N["programs"]) - int(N["programs-gl"]))   # shortened variants (COUNT_PROGRAMS)
N["blind-first-new"] = str(int(N["blind-first"]) - int(N["blind-shipped"]))  # new targets passed at the first attempt
_cls = (_ROOT / "test/mutation-lock/classify.txt").read_text().split("# python3 test/mutate_killcheck.py")[0]
assert len(re.findall(r"^\[ *\d+\] equivalent", _cls, re.M)) == int(N["mutate-proved"]), "mutate-proved"
assert len(re.findall(r"^\[ *\d+\] unproven", _cls, re.M)) == int(N["mutate-argued"]) + int(N["mutate-gaps"]), "mutate-argued"
assert int(N["mutate-proved"]) + int(N["mutate-argued"]) == int(N["mutate-equivalent"])
assert int(N["mutate-equivalent"]) + int(N["mutate-gaps"]) == int(N["mutate-survivors"])
N["mutate-added"] = "5"   # tests written against the survivors before the final-RTL rerun (COUNT_MUTATION)
# The XIAO hardware UART into uart_rx FAIL (test/board/2026-12-09-xiao-uart-hw-reverse; LIMITS[0]).
N["uart-rx-fail-rate"] = "1,562,500 Bd"
assert f"{N['program-variants']} shortened variants" in COUNT_PROGRAMS and f"after {N['mutate-added']} tests" in COUNT_MUTATION
assert N["uart-rx-fail-rate"] in LIMITS[0]
# Protocols demonstrated on the RTL (docs/protocol-coverage.md, generated by tools/protocol_count.py; check_numbers keeps it current).
_pc = "docs/protocol-coverage.md"
N["rtl-protocols"], N["rtl-protocols-tx"], N["rtl-protocols-rx"], N["rtl-protocols-both"] = _grab(
    _pc, r"\| real-world protocols \| \*\*(\d+)\*\* \| (\d+) \| (\d+) \| (\d+) \|")
N["invented-protocols"], N["invented-protocols-strict"] = _grab(_pc, r"\| invented protocols [^|]*\| \*\*(\d+)\*\* \((\d+) without host help\)")
N["rtl-protocols-blind-only"], = _grab(_pc, r"(\d+) only from blind hand-ins")
# Write-up rewrite, 18 Dec: the "At a glance" cards, the post-freeze programs, B3, B4 and the area paragraph. Each is read from
# the file its SOURCES entry names.
_pins = _grab("docs/fpga.md", r"\| Chronium's pins \| (\d+) pins \| (\d+) bidirectional, (\d+) outputs, (\d+) inputs")
N["pins-total"] = _pins[0]
assert int(_pins[0]) == sum(map(int, _pins[1:])) and int(_pins[1]) + int(_pins[2]) == int(N["pad-outputs"]), "pins-total"
N["imem-words"], = _grab("docs/isa.md", r"run their own program from a (\d+)-word memory")
# 27 Dec: two true numbers shown late. The Mac run of 10 Dec (run 212332) and the invented round's controls.
N["usb-mac-reports"], = _grab("test/board/2026-12-10-usb-keyboard-mac-session/README.md", r"\| 212332 \|[^\n]*?: ([\d,]+) key reports, all taken by the Mac")
N["invented-controls"], = _grab("stranger/INVENTED-RESULTS.md", r"\| controls rejected \|[^\n]*\((\d+ of \d+)\)")
N["spi-fast-clock"], = _grab("docs/new-protocols.md", r"SPI controller at (\d+ MHz) SCK")
_spi14 = (_ROOT / "docs/lab-2026-12-14.md").read_text().split("\n## SPI", 1)[1].split("\n### ", 1)[0]
N["spi-board-clock-max"] = max(re.findall(r"^\| Controller \| `spi_slave` \| [^|]+\| ([\d.]+) MHz \|", _spi14, re.M), key=float) + " MHz"
N["eth-rate"], = _grab("docs/figures/data/nine-protocols.md", r"^\| Ethernet \|[^|]*\|[^|]*\| (\d+ Mbit/s) \|", re.M)
for _p in ("onewire", "nec_ir", "ps2_host", "swd", "can_tx"):   # instruction counts; selfcheck matches them to the assembler
    N[f"size-{_p}"], = _grab("docs/new-protocols.md", rf"^\| \[`{_p}`\]\(\.\./sw/programs/{_p}\.pasm\) \| (\d+) \|", re.M)
_b3 = "formal/oblivious-chip-loop/RESULTS-2026-12-18.md"
N["b3-depth"], = _grab(_b3, r"clock: BMC depth \d+, k-induction k = (\d+) \|")
N["b3-short-fail"], = _grab(_b3, r"clock, k-induction k = (\d+) \| FAIL")
N["b3-short-pass"], = _grab(_b3, r"clock, k-induction k = (\d+) \| PASS")
N["b3-controls"], = _grab(_b3, r"controls each give a counterexample from reset \|[^\n|]*\| PASS, (\d+ of \d+) \|")
_b4 = "formal/rule-binding/RESULTS-2026-12-18.md"
N["b4-words"], = _grab(_b4, r"PASS, ([\d,]+) of \1 words, 0 mismatches")
# The write-up's first five checks on clean Ubuntu 24.04 machines, clone to last check, rounded to the minute.
_rp = _grab("docs/repro-check.md", r"\*\*Total, clone to last check\*\* \| \| \*\*(\d+) min (\d+) s\*\*[^|]*\| \*\*(\d+) min (\d+) s\*\*")
N["repro-five-minutes"] = " to ".join(str(m) for m in sorted(round(int(_rp[i]) + int(_rp[i + 1]) / 60) for i in (0, 2)))
N["b4-controls"], = _grab(_b4, r"\| (\d+ of \d+) caught, none in ERROR")
N["area-macros-share"], = _grab("docs/verification.md", rf"^\| SRAM macros [^|]*\| 4 \| {N['area-macros']} \| ([\d.]+%) \|", re.M)
N["area-repair-share"], = _grab("docs/v5-layout-notes.md", rf"^\| Repair buffers \| {N['area-repair']} cells, [\d,]+ µm², about (\d+%) of standard-cell area", re.M)
# The canonical limits carry N's board counts: {key} in a limit is N[key] ("{round7c-new}" is the first number of "12 of 26").
LIMITS = [re.sub(r"\{([a-z0-9-]+)\}", lambda m: N[m[1]].split(" of ")[0] if m[1].endswith("-new") else N[m[1]], lim) for lim in LIMITS]


def t(key, text=None):
    """A number from N (or the given text), tagged with its key."""
    return f'<span class="num" data-num="{key}">{text if text is not None else N[key]}</span>'


def run(key, label):
    return f'<a href="{RUNS}{N[key]}">{label}</a>'


# What the guarantee covers today, driven by docs/timing-table.md (rows whose "Data can move a write" is "no").
# Shown after STORY_CONDITION on the landing page. When a program moves into the qualifying set, regenerate the table.
_PROTOCOL_NAMES = [("uart_tx", "UART"), ("spi_", "SPI"), ("i2c_stream", "I²C (stream mode)"), ("i2s", "I²S"), ("mdio", "MDIO"),
                   ("irda_tx", "IrDA"), ("hdlc_tx", "HDLC"), ("dshot", "DShot"), ("pdm_", "PDM"), ("prbs_", "PRBS"),
                   ("vga_", "VGA"), ("sd_", "SD command")]
_FLAGGED_EXAMPLES = ["the main I²C program", "USB", "Ethernet", "CAN"]


def _qualifying_programs():
    import pathlib
    import re as _re
    table = (pathlib.Path(__file__).resolve().parents[1] / "timing-table.md").read_text()
    return [m.group(1) for m in _re.finditer(r"^\| \[([\w]+)\]\([^)]*\) \|[^|]*\|[^|]*\|[^|]*\| no \|", table, flags=_re.M)]


QUALIFYING = _qualifying_programs()
_proved, _attempted = map(int, N["ni-all-pass"].split(" of "))
assert _proved + int(N["ni-all-unknown"]) == _attempted == len(QUALIFYING) == int(N["timing-fixed"])
_proved2, _attempted2 = map(int, N["ni-all2-pass"].split(" of "))
assert _proved2 == _attempted2 == int(N["ni-all-unknown"])
assert N["ni-proved-total"] == f"{_proved + _proved2} of {_attempted}"
_covered = [name for prefix, name in _PROTOCOL_NAMES if any(p.startswith(prefix) for p in QUALIFYING)]
_others = [x for x in _FLAGGED_EXAMPLES if x not in _covered][:2]
COVERED_SENTENCE = (f"The guarantee holds today for {N['timing-fixed']} of the {N['timing-writers']} shipped programs "
                    f"that drive pins, among them the {', '.join(_covered[:-1])} and {_covered[-1]} programs; others, such as "
                    f"{' and '.join(_others)}, are flagged because the data or the bus can move an edge, and are checked by "
                    f"tests instead.")


# The write-up's opening is NOT pinned word for word (owner, 10 Dec, after judge round 6: pinned sentences made every
# review round add a clause and none remove one). tools/selfcheck.py checks numbers and length instead:
#   - the opening (everything above the first "## " heading) states WRITEUP_LEAD_NUMS (each key's digits must appear there);
#   - no sentence of the opening is longer than WRITEUP_LEAD_SENTENCE_MAX words, and none has a
#     parenthesis or a semicolon;
#   - the write-up's prose (tables, captions, code, headings and pictures not counted) is at most WRITEUP_PROSE_MAX words.
# The README's opening is checked the same way (README_LEAD_NUMS). The landing page, info.yaml, docs/info.md and the
# playground still carry STORY_SENTENCE and STORY_CONDITION.
# The flexibility number the opening must state. The E rewrite (15 Dec) switches it to "round5" (65 of 68).
WRITEUP_LEAD_FLEX = "round5"
WRITEUP_LEAD_NUMS = [WRITEUP_LEAD_FLEX, "timing-fixed", "timing-writers"]
# 18 Dec: the README became the judges' front door (about 600 words). Its opening is the compact scorecard, so it states
# Round 5's count; the old opening, with the 49 of 50, moved to docs/verification.md ("Headline results") and is checked
# there for the numbers the README's opening used to carry (README_DETAIL_LEAD_NUMS).
README_LEAD_NUMS = ["round5", "blind-counted", "timing-fixed", "timing-writers"]
README_DETAIL_LEAD_NUMS = ["blind-new-pass", "blind-counted", "timing-fixed", "timing-writers"]
# Where the README's detail sections went, word for word (only link paths changed). tools/selfcheck.py and
# tools/check_numbers.py read these sections with the README, so every phrase and ratio they checked in the README is
# still checked where it now lives. A missing section is a failure.
README_MOVED = [("docs/verification.md", ["Headline results", "Claims, evidence, rerun", "Pin timing is fixed by the program"]),
                ("docs/new-protocols.md", ["Required protocols"]),
                ("docs/signoff-extra.md", ["Clock"]),
                ("test/README.md", ["First five minutes", "Reproduce"])]


def readme_moved(root):
    """{"file, section": text} for every README section that moved (README_MOVED). Raises if one is missing."""
    import re as _re
    out = {}
    for rel, heads in README_MOVED:
        text = (root / rel).read_text()
        for head in heads:
            m = _re.search(rf"^## {_re.escape(head)}\n(.*?)(?=^## |\Z)", text, flags=_re.S | _re.M)
            if not m:
                raise KeyError(f"{rel}: no '## {head}' section (a README section that moved here)")
            out[f"{rel}, {head}"] = m[1]
    return out
# Every number in docs/writeup.md (prose, tables, headings and captions; not code, alt text, comments or the sections in
# WRITEUP_NUM_SKIP) must be one of these, checked by tools/selfcheck.py (check_writeup_numbers):
#   1. a sitenums value written out whole: "65 of 68" (also "65 of the 68", "65/68"), "50 MHz", "+1.399 ns", "3,738,048";
#      a value with a unit carries its unit, so "20 ns" never matches a bare "20";
#   2. a small bare count (under 1,000, no comma), or either side of a ratio, with a context word in its sentence: the key's
#      regex below must match in that sentence, cut to WRITEUP_NUM_WINDOW characters each side (prose), or in the table row
#      and its header row (tables); case is ignored;
#   3. inside a phrase on WRITEUP_NUM_ALLOW (dates, section numbers, figure sizes, product names, the worked example).
# A new number in a rewrite needs a sitenums value and, if it is a small bare count, a context entry here.
WRITEUP_NUM_WINDOW = 60
WRITEUP_NUM_SKIP = ["Check it yourself"]  # run word for word by tools/readme_literal.py and the repro-check workflow
WRITEUP_NUM_CONTEXT = {
    # Timing and programs.
    "timing-writers": r"programs|drive pins|pin-driving",
    "timing-fixed": r"qualif|guarantee|pad proof|never branch",
    "timing-flagged": r"flagged",
    "ni-all-pass": r"proved|end to end|qualif",
    "ni-all-unknown": r"inconclusive|solver limit|follow-up|the other",
    "ni-all2-pass": r"proved|follow-up|helper",
    "ni-proved-total": r"proved|end to end|qualif",
    "programs": r"programs|catalogue|ship",
    "protocols": r"protocols|catalogue",
    "program-variants": r"variants|shortened",
    "glp-programs": r"programs|firmware",
    "pad-outputs": r"pins|outputs",
    "engines": r"engines",
    # Verification records.
    "glw-violations": r"violations",
    "mutate-yosys": r"RTL|bugs|planted|tests",
    "mutate-blind": r"bugs|planted|caught|tests",
    "mutate-added": r"tests",
    "mutate-survivors": r"left|surviv",
    "mutate-equivalent": r"no output|equivalent|cannot change|behaviour",
    "mutate-gaps": r"gaps",
    "bridge-board": r"frames",
    # Earlier blind rounds (the text the E rewrite removes).
    "blind-new-count": r"new targets|New|new protocols",
    "blind-shipped": r"rewr|Rewritten|existing|shipped",
    "blind-first": r"first attempt",
    "blind-first-new": r"first attempt",
    "blind-new-pass": r"new|New|retries",
    "blind-counted": r"decoders|retries|All 68",
    "rtl-new-decoded": r"RTL",
    "rtl-new-pass": r"new targets|passed both",
    "rtl-all68": r"RTL|SPI pins",
    "round6": r"Round 6|decoded|Stand-in|analyser|unchanged transmitters",
    "round6-fail": r"rejected",
    "round6-harness": r"faults|rig",
    "round6-predicted-pass": r"predict",
    "round6-unexpected": r"predicted passes",
    "round6-shown": r"ran out|mid-frame",
    "round7c": r"7c",
    "round7d": r"7d",
    "round7d-ran": r"7d|ran|Attempts",
    "round8": r"replay|Round 8|transmitters",
    "round8-predicted": r"predict",
    "bringup-pass": r"ladder|bring-up|self-test",
    "bringup-soak": r"soak",
    "receive-drawn": r"drawn|draw|receivers",
    "receive-pass": r"hand-ins|receivers|All \d+ passed",
    "receive-predicted": r"predicted",
    "witness-folders": r"board records|witness",
    "witness-recorded-fail": r"FAIL",
    # E rewrite (15 Dec): new evidence.
    "round5": r"Round 5|blind|transmitters|first hand-in|every judge|submitted",
    "round5-predicted": r"predict",
    "round5-fail": r"fail|Verilog|RTL|reset",
    "round5-hosthelp": r"host help|host",
    "round5-breaches": r"breach|rule break",
    "round5-controls": r"broken|controls|rejected",
    "round5-controls-predicted": r"predict",
    "round5-controls-weak": r"weakness",
    "round5-controls-accepted": r"accepted",
    "xvendor-a": r"GPT|OpenAI|other vendor|another vendor|receivers",
    "xvendor-b": r"GPT|OpenAI|other vendor|another vendor|receivers",
    "xvendor-a-predicted": r"predict",
    "xvendor-b-predicted": r"predict",
    "xvendor-b-literal": r"literal",
    "invented-claude": r"Claude|invented",
    "invented-gpt": r"GPT|invented",
    "invented-claude-predicted": r"predict",
    "invented-gpt-predicted": r"predict",
    "invented-shared": r"shared",
    "invented-working": r"working program",
    "invented-shared-predicted": r"predict",
    "invented-drawn": r"invented|drew|drawn|draw",
    "invented-pool": r"invented|sealed|published",
    "invented-max-bits": r"bits",
    "invented-min-gap": r"between changes|twice",
    "duplex": r"TALLYHOP|both ends|passed",
    "th-qualify": r"pass the timing tool",
    "th-tx": r"transmitters",
    "th-proved": r"solver-proved",
    "ablation-sample": r"invented protocols",
    "ablation-handins": r"programs|hand-ins",
    "ablation-slow-without": r"slower host|exploratory",
    "pio-imem": r"instructions|shared words|PIO block",
    "pio-words": r"words per engine",
    "pio-plain": r"without host help",
    "pio-help": r"host help|host to reorder",
    "pio-fit": r"fit|PIO block",
    "pio-drand": r"drand",
    "indep": r"GPT|model and RTL",
    "indep-drand": r"drand",
    "invented-rtl": r"Verilog|RTL|clock for clock",
    "invented-gl": r"gates|layout",
    "invented-gl-runs": r"gate-level|gates",
    "invented-protocols": r"invented",
    "invented-protocols-strict": r"invented|host help",
    "rtl-protocols": r"protocols",
    "rtl-protocols-tx": r"transmit|TX",
    "rtl-protocols-rx": r"receive|RX",
    "rtl-protocols-both": r"both roles",
    "rtl-protocols-blind-only": r"only from blind|blind hand-ins",
    "sweep-rtl": r"sample|Verilog|RTL",
    "spec-within": r"meet|limit|spec",
    "spec-violate": r"break|violat",
    "spec-nospec": r"no checkable|no spec|no public",
    "swap3-reloads": r"reload|swap",
    "swap3-interval": r"interval|mean",
    "can-chosen": r"frames|C2000|CAN",
    "brief-board": r"brief|nine|real devices",
    "board-record-runs": r"runs of record|counted runs",
    "board-record-pass": r"runs of record|counted runs",
    "board-record-fail": r"runs of record|counted runs",
    "board-record-early": r"runs of record|earlier|9 to 11",
    "lab14-record-runs": r"runs of record|counted runs",
    "lab14-record-pass": r"runs of record|counted runs",
    "lab14-record-fail": r"runs of record|counted runs",
    "lab14-record-matrix": r"matrix",
    "lab14-record-evening": r"evening",
    "lab14-nowitness": r"harness fault|no witness",
    "lab14-diag-runs": r"diagnostic",
    "lab14-diag-pass": r"diagnostic",
    "lab14-diag-fail": r"diagnostic",
    "mutate-proved": r"proved|equivalence check",
    "mutate-argued": r"argu",
    "blind-shipped-of68": r"already|existing|shipped",
    "witness-count": r"witness|record|folders",
    # Write-up rewrite, 18 Dec.
    "pins-total": r"pins",
    "imem-words": r"instructions|program memory",
    "size-onewire": r"instructions",
    "size-nec_ir": r"instructions",
    "size-ps2_host": r"instructions",
    "size-swd": r"instructions",
    "size-can_tx": r"instructions",
    "b3-controls": r"\bcontrols\b",
    "boardall-units": r"board|FPGA|units|model",
    "boardall-diffs": r"differ|model",
}
WRITEUP_NUM_ALLOW = [
    r"\b\d{1,2}(?:–\d{1,2})? (?:December|Dec)\b", r"\b(?:December|Dec) 20\d\d\b",   # dates
    r"^#+ \d+(?:\.\d+)*\b", r"\bsection \d+\b",                                       # section numbers
    r"\b\d+ × \d+ µm\b",                                                              # figure sizes
    r"\b1-Wire\b",                                                                     # protocol name
    r"\bRound \d+\b", r"\bBasys 3\b", r"\bAtari 2600\b", r"\bPython 3\.\d+\b", r"\bIHP 130 nm\b",         # names
    r"\bclock divider 0\b",                                                          # a register setting (docs/certify-results.md)
    r"\bx⁸ \+ 1\b",                                                                   # the Maple Bus CRC polynomial
    # The worked UART example in "How it works": numbers read off the listing printed above them.
    r"\ba [01] takes (?:longer|as long)[^.]*\ba [01]\b", r"\bholds 512 instructions\b", r"‹code› to 7\b",
    # The build-along of 19 Dec: tick costs, the divider sum of docs/programming.md, and ticks the timing tool prints.
    r"\| 1(?:, plus any wait for a word)? \|", r"\b[Tt]ick (?:0|1|9|73)\b",
    r"\babout 115,200 baud\b", r"\bdivide 50,000,000 by\b", r"\bRound 53\.25 to 53\b", r"\b432 clocks\b", r"\b0\.47% fast\b",
    # The one list and the tool on the Why page's sender (19 Dec): docs/site/scrolly_branchy.pasm through the timing tool.
    r"\bone for a 0 and one for a 1\b", r"\bthe bit is a 0\b",
    r"\bchanging a 5 to a 4\b", r"\b5 changed to a 4\b", r"\bFlagged at line 12\b",
    r"\bEight bits take 64 ticks\b", r"\ba 1 took longer to send than a 0\b", r"\bcounterexample in 1\.3 seconds\b", r"\bprograms covered 27\b",
    r"\bforward for a 1 and back for a 0\b", r"\bso a 0 and a 1 take the same time\b",   # TURNSTILE, 19 Dec
    r"\b1 kHz and 10 kHz chip clocks\b",   # 29 Dec: stranger/r5/dcf77/TASK.md, stranger/r5/morse/TASK.md
    r"\band 66 on the RTL\b", r"\bleaving 65\b", r"\bto 68 AI agents\b",   # Round 5 caption: stranger/ROUND5-RESULTS.md
    r"\bbit \d+ starts at tick \d+, or [\d.]+ µs\b", r"\bticks 1, 9, 17 and so on through 73\b",
    # The fair PIO cards (22 Dec, judge 4): RP2040 datasheet facts, not Chronium results.
    r"\bPIO block has four state machines with 32-bit registers\b", r"\bthree 16-bit engines\b", r"\brated at 133 MHz\b",
]
# Phrases in the 14 Dec write-up that the cut plan (private/drafts/writeup-cut-plan-2026-12-15.md) removes. Delete this
# list with the rewrite; until then the old fixed patterns (selfcheck --legacy-writeup) still pin most of them.
WRITEUP_NUM_ALLOW_LEGACY = [
    r"^\| 6 \|", r"\b1 ms\b", r"\bLater runs have 3 more tests\b", r"\b10 kHz\b", r"\b8\.64 µs grid at 54 clocks\b",
    r"\b5 ns for sampling\b", r"\b39\.655 to 39\.775 µs\b", r"\b6 of its 11\b", r"\b28% of wires\b", r"\b97% of its\b",
    r"\b11-tick\b", r"\b4 stray bytes and 1 overflow\b", r"\b57,870 Bd\b",
]
# owner, 19 Dec 2026: the write-up teaches how and takes in the old summary page (it was 2,550 with tables, 2,700 prose).
WRITEUP_READER_MAX = 3700
WRITEUP_PROSE_MAX = 3200
WRITEUP_LEAD_SENTENCE_MAX = 25

# The clock and timing summary on the site's Verification and Reference pages (docs/info.md words the same facts).
# Fix round 1 after judge round 6 (judge 2): say exactly what the gate-level runs simulate, and lead with the run clock.
# Fix round 3 after judge round 8 (judge 2): 50 MHz is stated as the guaranteed clock. TIMING_CLAIM is what holds;
# TIMING_ABOVE is what misses above 50 MHz and goes in a limit column or the Limits list, never beside the claim.
GL_SCOPE = "cell delays from the sign-off SDF, SRAM macros untimed, no wire (interconnect) delays, no setup/hold checks"
# Which gate-level runs have which delays (settled 15 Dec; .github/workflows/gl-timed.yaml input "wires", test/sdf.mk WIRES):
#   cell delays only (SDF IOPATH)        50 MHz 178 of 178, 60 MHz and 66 MHz 181 of 181, each at slow, typical and fast
#   + wire delays (SDF INTERCONNECT)     50 MHz, typical corner only: 181 of 181 (glw-run), with setup/hold checks on
#   and setup/hold checks                and 507 violations, all in reset or on input synchronisers
# The SRAM macros are untimed in all of them. No page may say the three-corner runs had wire delays, or that no run did.
GL_WIRES = (f"One more run added the SDF's wire delays and setup and hold checks, at {N['run-clock']} and the typical corner only: "
            f"{N['glw-count']} tests passed")
TIMING_CLAIM = (f"The design clock is {N['run-clock']}: every setup check passes there under our own timing constraints (worst slack {N['sdc-50-worst']} over every corner, pad delay and duty cycle). "
                f"Gate-level simulation passes at {N['run-clock']}, {N['gl60-clock']} and {N['signoff-clock']} on all three corners with {GL_SCOPE}: "
                f"it shows the logic is right with cell delays, not that the layout meets a clock speed; speed rests on the static timing.")
TIMING_ABOVE = (f"Above {N['run-clock']} our own constraints can miss: at {N['signoff-clock']} they pass with 4 ns pad delays and miss by up to {N['sdc-66-miss']} with 5 ns pads (falling-edge-to-pad paths); "
                f"at 60 MHz they pass with 5 ns pads at a 50% duty cycle ({N['sdc-60-tt10']}) and miss by {N['sdc-60-miss']} at the slow corner if the clock is high for 55% of the period.")
TIMING_SUMMARY = TIMING_CLAIM + " " + TIMING_ABOVE
IR_SUMMARY = (f"IR drop with {N['ir-sources']} voltage sources per net at the strap tops: worst {N['ir-worst']} at 1.08 V with the "
              f"Ethernet loopback workload, {N['ir-vectorless']} without it.")

# The new-target headline follows from the full-set count: the shipped 18 all passed, so the one miss is among the new 50.
assert N["blind-new-count"] == str(68 - int(N["blind-shipped"])), "blind-new-count"
assert N["rtl-new-decoded"] == f"{int(N['rtl-all68'].split()[0]) - int(N['blind-shipped'])} of {N['blind-new-count']}"
assert N["rtl-new-pass"] == f"{int(N['blind-new-pass'].split()[0]) - (68 - int(N['rtl-all68'].split()[0]))} of {N['blind-new-count']}", "rtl-new-pass"
assert int(N["round7c"].split()[0]) - int(N["round7c-new"].split()[0]) == 9 == int(N["round7d"].split()[0]) - int(N["round7d-new"].split()[0])
assert int(N["round6"].split()[0]) + int(N["round6-fail"]) + int(N["round6-harness"]) == int(N["round6"].split()[2]), "round6"
assert N["blind-new-pass"] == f"{int(N['blind-counted'].split()[0]) - int(N['blind-shipped'])} of {N['blind-new-count']}", "blind-new-pass"

for _k, _s in [("enum-variants", COUNT_ENUM), ("enum-qualified", COUNT_ENUM), ("enum-incomplete", COUNT_ENUM), ("gl60-count", COUNT_GL60),
               ("glw-count", COUNT_GLWIRES), ("glw-violations", COUNT_GLWIRES), ("soak2-ticks", COUNT_SOAK2),
               ("soak2-bert-bits", COUNT_SOAK2), ("soak-reruns", COUNT_SOAK2), ("soak2-link-ms", SOAK2_LIMIT)]:
    assert str(N[_k]) in _s, _k

MEASUREMENT = {"counter", "guess_bitrate", "jitter", "numbers_and_state", "pwm", "signature", "timing"}  # stranger/SWEEP.md

# The description repeats blind-total in words; keep them in step.
DESCRIPTION = (f"{STORY_SHORT} {STORY_LINE} {STORY_SENTENCE} {STORY_CONDITION} A proof on the whole chip covers all {N['pad-outputs']} protocol outputs. "
               f"{BLIND_TOTAL} of sigrok's logic-level decoders accept a transmitter written blind by a fresh AI agent "
               f"under the pre-registered rules ({N['blind-first']} of 68 at the first attempt), judged on the reference model; the 68th in one "
               f"labelled follow-up. Runs on a Basys 3 FPGA board; setup timing passes at {N['run-clock']} under our own constraints; "
               f"gate-level simulation with cell delays only passes at {N['run-clock']}, {N['gl60-clock']} and {N['signoff-clock']} on three corners.")

# The derived ratios equal the counts they come from.
assert N["blind-first-of68"] == f"{N['blind-first']} of 68"
assert N["timing-fixed-of"] == f"{N['timing-fixed']} of {N['timing-writers']}"
assert N["timing-unexercised-of"] == f"{N['timing-unexercised']} of {N['timing-classed']}"
assert _grab("sw/tests/TIMING-ALL72-RESULTS.md", r"\| Not exercised \| [^|]*\| (\d+):") == (N["timing-unexercised"],)
assert N["timing-flagged-of"] == f"{N['timing-flagged']} of {N['timing-writers']}"
assert int(N["timing-fixed"]) + int(N["timing-flagged"]) == int(N["timing-writers"])
assert N["pad-neg-caught"] == f"{N['pad-neg']} of {N['pad-neg']}"
assert N["round6-shipped"] == f"{int(N['round6'].split()[0]) - int(N['round6-new'].split()[0])} of 11"
assert N["round7c-shipped"] == f"{int(N['round7c'].split()[0]) - int(N['round7c-new'].split()[0])} of 11"
assert N["timing-writers-of-configs"] == f"{N['timing-writers']} of {N['timing-configs']}"
assert N["blind-new-of68"] == f"{N['blind-new-count']} of 68"
assert N["blind-shipped-of68"] == f"{N['blind-shipped']} of 68"
_sw18 = _grab("stranger/SWEEP.md", r"already shipped by PEMU[^|]*\| (\d+) \| ([a-z0-9_, ]+) \|")
assert _sw18[0] == N["blind-shipped"] == str(len(_sw18[1].split(", "))), "blind-shipped"
assert N["round6-shown-of"] == f"{N['round6-shown']} of {N['round6-unexpected']}"
assert N["witness-fail-of"] == f"{N['witness-recorded-fail']} of {N['witness-folders']}"
assert N["witness-hold"] == f"{N['witness-count']} of {N['witness-count']}"
assert int(N["timing-classed"]) == int(N["timing-configs"])

# ---------------------------------------------------------------------------------------------------------------------
# Where each headline number comes from, and what it counts. Every number README.md, docs/writeup.md, docs/judges.md
# and the site's landing and judges pages state as a headline has an entry; tools/check_numbers.py fails if one is
# missing, if a source path does not exist, or if a page states a ratio that is not a value of N.
# A source is a repository path (a results file or a witness folder) or "run NNN" (a GitHub Actions run of this
# repository). The basis says what is counted, over what, and where.
SOURCES = {
    "bytes-misread": (["docs/site/all_bytes.py", "docs/site/uart-all-bytes.json"],
                      "byte values a mid-bit receiver misreads from a UART sender that branches on each bit at 8 ticks per bit; Python model; not a shipped program"),
    "instruction-ticks": (["docs/isa.md"], "ticks per instruction before delays or stalls"),
    "uart-high-delay": ([_branchy], "bracketed delay on the high data bit in the branching UART sender"),
    "uart-fixed-delay": ([_fix], "bracketed delay after compensating for the jump"),
    "uart-high-ticks": ([_branchy, _fix, "docs/isa.md"], "ticks for the high instruction including its delay"),
    "uart-fixed-ticks": ([_fix, "docs/isa.md"], "ticks for the corrected high instruction including its delay"),
    "squish-date": ([_sq], "date the owner invented SQUISH"),
    "squish-longer": ([_sq], "bit that lengthens the next gap by one unit"),
    "squish-shorter": ([_sq], "bit that shortens the next gap by one unit"),
    "squish-unit": ([_sq], "duration of one SQUISH unit"),
    "squish-reference": ([_sq], "length in units of the reference and each snap"),
    "squish-low": ([_sq], "shortest SQUISH gap in units, followed by a snap"),
    "squish-high": ([_sq], "longest SQUISH gap in units, followed by a snap"),
    "turnstile-positions": ([_turn], "wire states in a full turn of the dial"),
    "turnstile-forward": ([_turn], "data bit that advances the dial"),
    "turnstile-back": ([_turn], "data bit that reverses the dial"),
    # Blind transmitters (stranger/README.md rules; stranger/SWEEP.md fixes the 68 and the 18 already shipped).
    "blind-new-pass": (["stranger/ROUND3-RESULTS.md", "stranger/ROUND4-RESULTS.md", "stranger/SWEEP.md", "run 48389448499"],
                       "sigrok decoders the chip had no program for (50 of the 68 logic-level decoders) that accepted a transmitter "
                       "written by a fresh AI agent; Python model, after retries, counted under the rules fixed before Round 3"),
    "blind-new-count": (["stranger/SWEEP.md"], "sigrok's 68 logic-level decoders less the 18 the chip already had a program for"),
    "blind-new": (["stranger/SWEEP.md"], "the 50 new targets split into protocols and the 7 pre-registered measurement decoders"),
    "blind-counted": (["stranger/ROUND3-RESULTS.md", "stranger/ROUND4-RESULTS.md", "run 48389448499"],
                      "all 68 sigrok logic-level decoders; Python model; 60 at the first attempt plus 7 second attempts in Round 4; "
                      "ir_irmp's follow-up pass not counted"),
    "blind-total": (["stranger/ROUND4-RESULTS.md"], "as blind-counted (HEADLINE_MODE strict)"),
    "blind-first": (["stranger/ROUND3-RESULTS.md", "run 48380874842"], "first attempts that passed, cumulative over tests 1 and 2, the sweep and Round 3"),
    "blind-first-of68": (["stranger/ROUND3-RESULTS.md"], "blind-first over all 68 decoders"),
    "blind-split": (["stranger/SWEEP.md"], "the 68 decoders by kind"),
    "blind-shipped": (["stranger/SWEEP.md"], "sigrok logic-level decoders for protocols the chip already had a program for, named in the sweep's pool table"),
    "can-rx-line": (["sw/programs/can_rx_line.pasm", "docs/new-protocols.md"], "instruction words the assembler emits for can_rx_line"),
    "blind-shipped-of68": (["stranger/SWEEP.md"], "of sigrok's 68 logic-level decoders, the ones for protocols the chip already had a program for; all 18 were rewritten blind and are among the 67 counted"),
    "rtl-all68": (["stranger/RTL-SPI-ALL-RESULTS.md", "run 48439202059"],
                  "all 68 attempts (the uncounted follow-up included) rerun on the frozen RTL with every host access over SPI; decoded by sigrok"),
    "rtl-new-pass": (["stranger/RTL-SPI-ALL-RESULTS.md", "run 48439202059"], "new targets that passed on the model (counted) and on the RTL"),
    "round6": (["stranger/ROUND6-BOARD-RESULTS.md"], "the 37 attempts the analyser could capture, on a Basys 3, Round 6, stand-in judge only (no PASS under the rule)"),
    "round6-new": (["stranger/ROUND6-BOARD-RESULTS.md"], "round6 counted over the 26 new targets among the 37"),
    "round6-shipped": (["stranger/ROUND6-BOARD-RESULTS.md"], "round6 counted over the 11 already-shipped decoders among the 37"),
    "round7c-shipped": (["docs/lab-2026-12-14.md"], "round7c counted over the 11 already-shipped decoders among the 37"),
    "round8": (["stranger/ROUND6B-RESULTS.md", "run 49646688995"], "the same 37 on the Basys 3, Round 8, send() carried by packet RAM and DMA, both judges"),
    "round8-predicted": (["stranger/ROUND6B-RESULTS.md", "stranger/ROUND6B-PREREG.md"], "Round 8 passes predicted before any board run (range 30 to 36)"),
    "round7c": (["docs/lab-2026-12-14.md", "run 49268770868"], "the same 37 on the Basys 3, Round 7c (first complete run, result of record), both judges"),
    "round7c-new": (["docs/lab-2026-12-14.md", "run 49268770868"], "round7c counted over the 26 new targets among the 37 (ir_irmp-r4 included)"),
    "round7d": (["docs/lab-2026-12-14.md", "run 49287676525"], "partial rerun 7d with the inputs grounded, both judges; 35 run; i2c and wiegand passed in 7c, did not run in 7d and are not counted in it"),
    "round7d-new": (["docs/lab-2026-12-14.md", "run 49287676525"], "round7d counted over the 26 new targets"),
    "receive-pass": (["stranger/RECEIVE-RESULTS.md", "run 48807536113"],
                     "first hand-ins of the 8 drawn receive decoders that decoded the hidden signal; judged in simulation, on the model and the RTL"),
    "receive-drawn": (["stranger/RECEIVE-PREREG.md", "stranger/RECEIVE-RESULTS.md"], "decoders drawn by drand quicknet 34706812"),
    # Programs and protocols.
    "programs": (["sw/programs", "docs/new-protocols.md"], ".pasm files in sw/programs: 68 full programs and 4 shortened variants (2 by the superoptimiser, 2 by hand and checked by it)"),
    "protocols": (["docs/new-protocols.md"], "distinct protocols the shipped programs implement"),
    "usb-dev": (["sw/programs/usb_ls_dev.pasm"], "assembled instruction words"),
    "usb-hid": (["sw/programs/usb_ls_hid.pasm"], "assembled instruction words"),
    "eth-tx-fcs": (["sw/programs/eth_tx_fcs.pasm"], "assembled instruction words"),
    "eth-rx-line": (["sw/programs/eth_rx_line.pasm"], "assembled instruction words"),
    "usb-status": (["test/board/2026-12-10-usb-keyboard-mac-session/README.md"], "what the USB device programs have shown, in simulation and from the board"),
    # Timing.
    "timing-writers": (["docs/timing-table.md"], "shipped program configurations that write a pin (73 less the 25 that write none)"),
    "timing-fixed": (["docs/timing-table.md"], "configurations the assembler's timing tool does not flag (tested, not proved)"),
    "timing-flagged": (["docs/timing-table.md"], "pin-writing configurations the timing tool flags"),
    "timing-fixed-of": (["docs/timing-table.md"], "timing-fixed over timing-writers"),
    "timing-flagged-of": (["docs/timing-table.md"], "timing-flagged over timing-writers"),
    "timing-classed": (["sw/tests/TIMING-ALL72-RESULTS.md", "sw/tests/TIMING-ALL72.md"],
                       "configurations given a checked timing class by the pre-registered run (model, bounded data values; tested, not proved)"),
    "timing-unexercised": (["sw/tests/TIMING-ALL72-RESULTS.md"], "configurations that run did not drive far enough to judge"),
    "timing-unexercised-of": (["sw/tests/TIMING-ALL72-RESULTS.md"], "timing-unexercised over the 73 configurations"),
    "pad-outputs": (["formal/ni_pad.sh", "run 48342880770"], "protocol output pins the whole-chip pad proof covers"),
    "pad-neg-caught": (["formal/ni_pad_sanity.sh", "run 48342880770"], "deliberately broken proof versions that fail, as they must"),
    "ni-all-pass": (["run 48915501079"], "qualifying programs proved end to end (9 PASS, 8 UNKNOWN, 0 FAIL)"),
    "ni-all-run": (["run 48915501079"], "the ni-all counted run"),
    "ni-all-unknown": (["run 48915501079"], "qualifying programs not proved end to end: 6 did not close by induction up to 96 half clocks, 2 hit the 30-minute step cap (docs/ni-all-results.md)"),
    "ni-all2-run": (["run 49629359931", "docs/ni-all2-results.md"], "the declared ni-all2 follow-up run"),
    "ni-all2-pass": (["run 49629359931", "docs/ni-all2-results.md"], "ni-all UNKNOWN programs proved in the declared follow-up with proved helper invariants (8 PASS at k = 6, 0 FAIL)"),
    "ni-proved-total": (["run 48915501079", "run 49629359931"], "qualifying programs proved end to end: ni-all-pass plus ni-all2-pass"),
    "taint-controls": (["formal/oblivious-all/RESULTS-2026-12-16.md"], "broken versions of Theorem T (rule lines, assumptions, semantics) that fail, as they must"),
    "taint-chip-controls": (["formal/oblivious-chip/RESULTS-2026-12-16.md"], "16 Dec, superseded by b3-controls: broken versions of the whole-chip taint proof without the pad loop (assumptions, chip-level paths, a false claim, rule lines) that fail, as they must"),
    "certify-proved": (["docs/certify-results.md"], "accepted (program, configuration) pairs certified by a solver proof, of 77 real ones; 10 not certified, 0 failed"),
    "certify-sw": (["docs/certify-results.md"], "accepted programs under sw/ certified"),
    "certify-unresolved": (["docs/certify-results.md"], "accepted programs not certified: no certificate and no counterexample"),
    "certify-timeout": (["docs/certify-results.md"], "not certified with verdict UNKNOWN: the proof did not close in the 60-minute budget"),
    "certify-cover": (["docs/certify-results.md"], "not certified although the proof closed: the cover check was not reached (4) or timed out (1), so the proof could be vacuous"),
    "enum-holes": (["docs/timing-soundness.md", "docs/media/overnight-2026-12-11/summary.json"], "tool-approved variants whose timing the data changed"),
    "enum-qualified": (["docs/timing-soundness.md", "docs/media/overnight-2026-12-11/summary.json"], "variants the tool approved, six instruction sets"),
    "enum-incomplete": (["docs/timing-soundness.md"], "variants the tool could not finish (counted as not qualified)"),
    "enum-holes-of": (["docs/timing-soundness.md"], "enum-holes over enum-qualified"),
    # Gates, layout and clock.
    "gl-timed-count": (["run 48388480514"], "chip tests with cell delays at 50 MHz, per corner (slow, typical, fast); 3 long BERT tests left out"),
    "gl60-count": (["docs/gl-slow66.md", "run 48647611197"], "chip tests with cell delays at 60 MHz, each of three corners (later test list)"),
    "gl60-clock": (["run 48647611197"], "the clock of that run (CLK_NS 16.667)"),
    "gl-timed-66-count": (["docs/signoff-extra.md", "run 48442610619"], "chip tests with cell delays at 66 MHz (CLK_NS 15.15), each of three corners"),
    "glw-count": (["docs/gl-slow66.md", "run 48674232422"], "chip tests with wire delays and setup/hold checks, typical corner, 50 MHz"),
    "gl-zero-delay": (["run 48342849016"], "zero-delay gate-level chip tests in the sign-off run, 3 skipped"),
    "run-clock": (["docs/signoff-extra.md", "run 48443093657"], "the guaranteed clock: every setup check passes under our own constraints"),
    "signoff-clock": (["run 48342849016"], "the clock the layout passes the template STA at (generic I/O constraints, one RC corner)"),
    "signoff-slack": (["run 48342849016"], "worst setup slack, slow corner, template STA"),
    "tile": (["info.yaml", "run 48342849016"], "Tiny Tapeout tiles the layout fills"),
    "area-util": (["run 48342849016"], "placed cells, SRAM macros included, as a share of the core area"),
    "eq-points": (["run 48392034294"], "sequential equivalence comparison points, routed netlist against the RTL"),
    "isa-run": (["formal/isa.sh", "run 48385506852"], "ISA conformance proof run"),
    "lockstep-ci": (["run 48377560550"], "RTL against the model every clock in each CI run"),
    "long-clocks": (["run 48377560550"], "random clocks in the long lockstep run"),
    # Board.
    "brief-board": (["docs/lab-2026-12-14.md", "test/board/README.md"],
                    "protocols the competition brief names that exchanged data with a real device from the Basys 3 FPGA board"),
    "witness-count": (["test/board/README.md", "tools/check_witness.py"], "board witness folders on main, PASS and FAIL both kept"),
    "boardall-units": (["test/board/2026-12-15-board-all", "test/board/declarations/2026-12-15-board-all.md"],
                       "units (one run of the model each) replayed on the Basys 3 FPGA board, amendment 1 bitstream 88718f5f, that matched the model's trace on every clock; all units on main at 800398b5 less 1 whose player program does not fit"),
    "boardall-diffs": (["test/board/2026-12-15-board-all"], "differences from the model's trace, summed over the board-all units (output pins, output enables, MISO, every clock)"),
    "witness-hold": (["tools/check_witness.py"], "witness folders whose recorded verdict recomputes from the raw data"),
    "bridge-board": (["docs/bridge.md", "docs/board-probe.md"], "DMX-to-WS2812 frames timed by the probe on the board"),
    "soak2-bert-bits": (["docs/board-soak-2026-12-11.md", "docs/media/overnight-2026-12-11/summary.json"], "loopback bits in the second overnight soak"),
    "soak2-bert-errors": (["docs/board-soak-2026-12-11.md"], "bit errors in those bits"),
    "engines": (["src/pe_core.v", "test/test_cosim.py"], "engines on the chip; tests run all three at once"),
    # Added 15 Dec for the write-up rewrite (E brief). Each value is parsed from the first file listed (see the block after N).
    "round5": (["stranger/ROUND5-RESULTS.md", "run 49386267443", "run 49498730089", "run 49464691117"],
               "Round 5: 68 transmitters written blind by fresh agents, first hand-in, passing every judge (model, sigrok-cli, RTL) with no host help"),
    "round5-predicted": (["stranger/ROUND5-RESULTS.md", "stranger/ROUND5-PREREG.md"], "Round 5 passes predicted before any session (of 68)"),
    "round5-range": (["stranger/ROUND5-RESULTS.md"], "the predicted range for Round 5 passes"),
    "round5-fail": (["stranger/ROUND5-RESULTS.md", "stranger/ROUND5-DEVIATIONS.md", "stranger/ROUND5-STRAP-FOLLOWUP-RESULTS.md"],
                    "SPI and Wiegand failed in Round 5 and passed with matching reset levels in the follow-up. The grades stand."),
    "round5-hosthelp": (["stranger/ROUND5-RESULTS.md"], "Round 5 hand-ins graded pass with host help (avr_pdi)"),
    "round5-model": (["stranger/ROUND5-RESULTS.md"], "Round 5 hand-ins passing judge 1, the Python model (Verdicts table)"),
    "round5-rtl": (["stranger/ROUND5-RESULTS.md", "run 49386267443", "run 49498730089"],
                   "Round 5 hand-ins passing judge 4, the RTL, the labelled rerun of the three harness faults included (Verdicts table)"),
    "round5-breaches": (["stranger/ROUND5-RESULTS.md"], "Round 5 rule breaches found by the hand-in review"),
    "round5-controls": (["stranger/ROUND5-CONTROLS-RESULTS.md", "run 49435013498"],
                        "deliberately broken versions of the 68 Round 5 hand-ins (wire, message and program faults) that the judges rejected"),
    "round5-controls-predicted": (["stranger/ROUND5-CONTROLS.md"], "rejections predicted before the controls ran (total row)"),
    "round5-controls-range": (["stranger/ROUND5-CONTROLS.md"], "the predicted range of rejections"),
    "round5-controls-weak": (["stranger/ROUND5-CONTROLS-RESULTS.md"], "accepted controls read as real judge weaknesses"),
    "round5-controls-accepted": (["stranger/ROUND5-CONTROLS-RESULTS.md"], "controls no judge rejected: weakness + tolerance + ignored"),
    "xvendor-a": (["stranger/XVENDOR-RESULTS.md", "run 49412510915", "run 49504565904"], "phase A: 8 receivers written by OpenAI GPT agents passing every judge"),
    "xvendor-b": (["stranger/XVENDOR-RESULTS.md", "run 49504565904"],
                  "phase B: 30 receivers written by OpenAI GPT agents passing every judge, under the reviewer's rulings pushed before the seed"),
    "xvendor-a-predicted": (["stranger/XVENDOR-RESULTS.md", "stranger/XVENDOR-PREREG.md"], "phase A passes predicted beforehand"),
    "xvendor-b-predicted": (["stranger/XVENDOR-RESULTS.md", "stranger/XVENDOR-PREREG.md"], "phase B passes predicted beforehand"),
    "xvendor-b-range": (["stranger/XVENDOR-RESULTS.md"], "the predicted range for phase B passes"),
    "xvendor-b-literal": (["stranger/XVENDOR-RESULTS.md"], "phase B under the literal reading of host help (five name lookups count)"),
    "xvendor-b-literal-rc6": (["stranger/XVENDOR-RESULTS.md"], "phase B under the literal reading of both host help and the ir_rc6 breach"),
    "th-date": ([_th], "date of my count of agent-written transmitters"),
    "th-qualify": (["stranger/TIMING-HANDINS-2026-12-21.md"], "agent-written transmitters that pass the timing tool at their own configuration"),
    "th-tx": (["stranger/TIMING-HANDINS-2026-12-21.md"], "transmitters agents wrote across the test rounds"),
    "th-proved": (["stranger/TIMING-HANDINS-2026-12-21.md"], "of those, the ones with a solver certificate at their own configuration"),
    "duplex": (["stranger/DUPLEX-RESULTS.md", "stranger/inv-duplex/results/rtl/TABLE.md"], "TALLYHOP hand-ins (two answerers, two askers, Claude and GPT) passing on the model and the RTL in lockstep, no host help"),
    "duplex-window": (["stranger/DUPLEX-RESULTS.md", "stranger/inv-duplex/SPEC.md"], "TALLYHOP's reply window after the request's last rising edge"),
    "duplex-claude-reply": ([_dx], "earliest and latest Claude reply starts after the request’s last rising edge in the judged simulation"),
    "duplex-gpt-reply": ([_dx], "GPT reply start after the request’s last rising edge in the judged simulation, same earliest and latest"),
    "ablation-sample": ([_ab, _pio], "invented protocols sampled for both comparisons, excluding SQUISH"),
    "ablation-handins": (["stranger/ABLATION-RESULTS.md", "stranger/ablation/results/TABLE.md"], "ablation hand-ins passing the judge on the model and RTL with the five features off (one graded void for a breach line)"),
    "ablation-slow-with": (["stranger/ABLATION-RESULTS.md", "stranger/ablation/results/explore-host.md"], "exploratory, not pre-registered: earlier hand-ins (with the features) passing with 1,000 idle clocks per host access"),
    "ablation-slow-without": (["stranger/ABLATION-RESULTS.md", "stranger/ablation/results/explore-host.md"], "exploratory, not pre-registered: ablation hand-ins passing with 1,000 idle clocks per host access"),
    "pio-imem": (["stranger/ABLATION-RESULTS.md"], "instruction words a stock RP2040 PIO block shares"),
    "pio-words": ([_pio], "instruction words allowed per engine on the PIO-like subset"),
    "pio-plain": ([_pio, "stranger/ablation-pio/results/TABLE.md"], "subset submissions passing without host help on the model and RTL"),
    "pio-help": ([_pio, "stranger/ablation-pio/results/review.md"], "subset submissions needing host help to reorder bits"),
    "pio-fit": ([_pio], "subset submissions whose total instruction count fits one real PIO block"),
    "pio-drand": ([_pio, "stranger/ablation-pio/beacon-seed.txt"], "drand round that seeded the PIO subset tests"),
    "indep": ([_indep, "stranger/INDEP-PREREG.md", "stranger/inv-indep/results/rtl/table.txt"], "GPT programmers passing GPT-written tasks on the model and RTL"),
    "indep-drand": (["stranger/inv-indep/beacon-seed.txt"], "drand round that seeded the GPT-written tests"),
    "invented-claude": (["stranger/INVENTED-RESULTS.md", "stranger/results-invented/TABLE.md"], "30 invented protocols drawn after sealing, written blind by Claude, passing with no host help"),
    "invented-gpt": (["stranger/INVENTED-RESULTS.md", "stranger/results-invented/TABLE.md"], "the same 30 written blind by OpenAI GPT, passing with no host help"),
    "invented-claude-predicted": (["stranger/INVENTED-RESULTS.md", "stranger/INVENTED-PREREG.md"], "Claude passes predicted before the draw"),
    "invented-gpt-predicted": (["stranger/INVENTED-RESULTS.md", "stranger/INVENTED-PREREG.md"], "GPT passes predicted before the draw"),
    "invented-shared": (["stranger/INVENTED-RESULTS.md"], "protocols where both vendors missed a full pass (all host help)"),
    "invented-working": ([_inv, _inv_table], "distinct protocols with working programs on the model and RTL, including those requiring host help"),
    "invented-drawn": ([_inv], "protocols selected by public draw for the invented round"),
    "invented-senders": ([_inv_table], "sending tasks passed without host help by both vendors"),
    "invented-controls": (["stranger/INVENTED-RESULTS.md", "stranger/results-invented/controls.txt"], "invented-round controls rejected"),
    "invented-rtl": (["stranger/INVENTED-RESULTS.md", "run 49539663737"], "invented-round hand-ins passing on the RTL in lockstep with the model"),
    "invented-help": ([_inv, "stranger/INVENTED-GATELEVEL-RESULTS.md"], "receivers with host help, included in the gate simulation"),
    "invented-max-wires": (["stranger/INVENTED-PREREG.md"], "maximum wires per invented protocol"),
    "invented-max-bits": (["stranger/INVENTED-PREREG.md"], "maximum payload bits per message"),
    "invented-min-gap": (["stranger/INVENTED-PREREG.md"], "minimum interval between changes on the same wire"),
    "invented-gl": (["stranger/INVENTED-GATELEVEL-RESULTS.md", "stranger/results-invented-gl/TABLE.md"], "invented-round hand-ins passing on the signed-off netlist at all three corners, cell delays only"),
    "invented-gl-runs": (["stranger/INVENTED-GATELEVEL-RESULTS.md", "stranger/results-invented-gl/results.jsonl"], "gate-level runs of the invented round that passed"),
    "sweep-variants": (["sw/tests/sweep-protocols/record/REPORT.md"], "random protocol variants drawn by the coverage sweep (not protocols)"),
    "sweep-pass": (["sw/tests/sweep-protocols/record/REPORT.md"], "sweep variants the generator could build that passed on the model (all of them)"),
    "sweep-infeasible": (["sw/tests/sweep-protocols/record/REPORT.md"], "sweep variants the test generator could not build"),
    "sweep-rtl": (["sw/tests/sweep-protocols/record/RTL-SAMPLE.md", "run 49452956239"], "sampled sweep variants passing on the RTL in lockstep, from the verdict files"),
    "sweep-controls": (["sw/tests/sweep-protocols/record/ACCEPTED-CONTROL.md", "sw/tests/sweep-protocols/record/controls.txt"], "sweep controls rejected"),
    "spec-within": (["docs/spec-judges.md"], "pin-driving programs meeting every checked published limit at 50 MHz"),
    "spec-violate": (["docs/spec-judges.md"], "pin-driving programs breaking at least one published limit (uart_tx, vga_sync)"),
    "spec-nospec": (["docs/spec-judges.md"], "pin-driving programs with no checkable public timing specification"),
    "spec-controls": (["docs/spec-judges.md"], "spec-judge negative controls that fail, as they must (rows of its table)"),
    "spec-audit-50": (["docs/spec-audit.md"], "timing parameters within spec at 50 MHz across the audited protocols"),
    "swap3-reloads": (["test/board/declarations/2026-12-14-swap3.md", "test/board/2026-12-14-lab/swap3"], "live reloads of engine 2 while engines 0 and 1 ran, run of record"),
    "swap3-interval": (["test/board/2026-12-14-lab/swap3/verdict.json"], "bound on every UART start-to-start interval and SCK period around its mean, one checker sample, run of record"),
    "swap3-checks": (["test/board/2026-12-14-lab/swap3/verdict.json"], "checks of the swap3 GO rule that passed in the run of record"),
    "clock-ns": (["docs/signoff-extra.md"], "one clock period at the guaranteed clock run-clock"),
    "can-chosen": (["test/board/2026-12-14-lab/can-chosen-c2000-rerun1/README.md", "test/board/declarations/2026-12-14-can-chosen-c2000.md"],
                   "declared frames from a TI C2000 received exactly by can_rx on the Basys 3, rerun 1 after run A FAILed"),
    "board-record-runs": (["docs/fpga.md", "test/board/README.md"], "board runs of record against real devices, 9 to 14 Dec: witness folders that are not diagnostics, FAILs and reruns included"),
    "lab14-record-runs": (["test/board/2026-12-14-lab/README.md", "test/board/declarations/2026-12-14-matrix.md"],
                          "14 Dec runs of record: declared runs that wrote a witness folder, 23 in the matrix and 3 that evening, FAILs and reruns included"),
    "lab14-diag-runs": (["test/board/2026-12-14-lab/README.md"], "14 Dec off-record diagnostic runs with a witness folder (34 in the matrix session, 7 for swap3); not results"),
    "lab14-nowitness": (["test/board/2026-12-14-lab/LOG.md"], "14 Dec matrix starts that stopped in the harness before a witness folder was written; not counted as runs of record"),
    "board-record-pass": (["docs/fpga.md", "test/board/README.md"], "of those runs, the ones that passed"),
    "board-record-fail": (["docs/fpga.md", "test/board/README.md"], "of those runs, the ones that failed (all published)"),
    "rtl-protocols": (["docs/protocol-coverage.md", "tools/protocol_count.py"], "distinct real-world protocols a program passed its judge for on the RTL"),
    "invented-protocols": (["docs/protocol-coverage.md", "tools/protocol_count.py"], "invented protocols passing on the RTL, counted apart from real-world ones"),
    # Write-up rewrite, 18 Dec.
    "pins-total": (["docs/fpga.md", "info.yaml"], "Chronium's protocol pins: 8 bidirectional, 7 outputs, 5 inputs"),
    "imem-words": (["docs/isa.md"], "instruction words in each engine's program memory"),
    "usb-mac-reports": (["test/board/2026-12-10-usb-keyboard-mac-session/README.md", "test/board/2026-12-10-usb-keyboard-mac-212332/README.md"], "key reports the Mac took from the FPGA board in run 212332, none refused"),
    "invented-controls": (["stranger/INVENTED-RESULTS.md"], "broken or damaged control signals the invented round's tests rejected"),
    "spi-fast-clock": (["docs/new-protocols.md", "sw/programs/spi_fast.pasm"], "SCK of spi_fast at 50 MHz, CLKDIV 0, in simulation"),
    "spi-board-clock-max": (["docs/lab-2026-12-14.md"], "highest controller clock set by divider on the Basys 3 against a Pico, 14 Dec; not measured at the pins"),
    "eth-rate": (["docs/figures/data/nine-protocols.md", "test/board/2026-12-10-lab/README.md"], "Ethernet line rate on the Basys 3 against a XIAO running lwIP"),
    "size-onewire": (["docs/new-protocols.md", "sw/programs/onewire.pasm"], "assembled instruction words of onewire, written after the first freeze"),
    "size-nec_ir": (["docs/new-protocols.md", "sw/programs/nec_ir.pasm"], "assembled instruction words of nec_ir, written after the first freeze"),
    "size-ps2_host": (["docs/new-protocols.md", "sw/programs/ps2_host.pasm"], "assembled instruction words of ps2_host, written after the first freeze"),
    "size-swd": (["docs/new-protocols.md", "sw/programs/swd.pasm"], "assembled instruction words of swd, written after the first freeze"),
    "size-can_tx": (["docs/new-protocols.md", "sw/programs/can_tx.pasm"], "assembled instruction words of can_tx, written after the first freeze"),
    "repro-five-minutes": (["docs/repro-check.md", "run 48473470266"], "minutes for the write-up's first five checks, clone to last check, on two clean Ubuntu 24.04 machines"),
    "b3-depth": ([_b3], "matching clocks used for induction in the counted run"),
    "b3-short-fail": ([_b3], "matching clocks in the unsuccessful induction step"),
    "b3-short-pass": ([_b3], "matching clocks in the shorter successful induction step"),
    "b3-controls": (["formal/oblivious-chip-loop/RESULTS-2026-12-18.md"], "B3 controls caught in the counted run, each with a counterexample from reset"),
    "b4-words": (["formal/rule-binding/RESULTS-2026-12-18.md"], "instruction words on which the timing tool's verdict was compared with the proved rule, 0 mismatches"),
    "b4-controls": (["formal/rule-binding/RESULTS-2026-12-18.md"], "B4 negative controls caught in the counted run, none in ERROR"),
    "area-macros-share": (["docs/verification.md", "run 48342849016"], "the 4 SRAM macros' area as a share of the core area, lock layout"),
    "area-repair-share": (["docs/v5-layout-notes.md", "run 48342849016"], "timing-repair buffers' area as a share of standard-cell area (SRAMs excluded), lock layout"),
}

# ---------------------------------------------------------------------------------------------------------------------
# The scorecard: five numbers at the top of the README (compact: number, one line, link), in docs/verification.md
# ("Headline results", with each basis) and on the landing page.
# tools/check_numbers.py --write regenerates the README and docs/verification.md blocks from this list; the site renders it
# (front.scorecard_html). Each entry: the big number (an N key), a short head, one sentence, its basis (what is counted,
# over what) and the link to the evidence. "slots" name unmerged branches whose results will update the entry once merged;
# a slot is never shown on a page and states no result.
_SIX = {"6": "Six"}[N["round5-controls-weak"]]   # stranger/ROUND5-CONTROLS-RESULTS.md: accepted controls that were wrong
SCORECARD = [
    dict(key="round5", head="Blind test (Round 5)",
         # Harsh judges, 21 Dec (J3): the card says who wrote the tasks and tests, and links the write-up's Limits (more=).
         # stranger/ROUND5-PREREG.md, "Who writes what": examiner sessions wrote hidden.py and TASK.md; every session Claude Opus.
         say="Claude agents wrote transmitters for 68 sigrok decoders from the manual. Claude also wrote the tasks and tests.",
         more=("writeup.html#limits", "Limits"),
         # Red team, 15 Dec: the caveats travel with the headline. stranger/ROUND5-RESULTS.md (judged three days after the
         # schedule; ac97, microwire and swd passed judge 4 in the labelled rerun 49498730089 after a harness fault) and
         # stranger/ROUND5-PREREG.md ("Every session is a fresh Claude Code session ... Claude Opus 5.5").
         basis=(f"Task sheet per decoder, public random seed, no host help. Three passed the RTL judge only on a "
                f"rerun after a harness fault. Judging ran 3 days late. {_SIX} wrong control copies still passed. "
                f"Predicted {N['round5-predicted']} beforehand."),
         link="stranger/ROUND5-RESULTS.md", slots=[]),
    # Owner OK, 20 Dec: the invented protocols lead with Round 5 (stranger/INVENTED-RESULTS.md).
    dict(key="invented-claude", head="Invented protocols",
         say=f"In simulation, Claude passed {N['invented-claude'].split()[0]} of 30 tasks on protocols invented after the design froze. GPT passed {N['invented-gpt'].split()[0]}.",
         basis=(f"On the model and the RTL. One-way tasks, 15 sending and 15 receiving. Every transmitter passed. The other ten attempts, all receivers, passed with host help. Predicted {N['invented-claude-predicted']} "
                f"and {N['invented-gpt-predicted']}. Claude agents invented the protocols and reviewed the hand-ins."),
         link="stranger/INVENTED-RESULTS.md", slots=[]),
    dict(key="brief-board", head="Real devices",
         # Harsh judges, 21 Dec (J1, J2, J3): "met real devices" read as nine passes. docs/lab-2026-12-14.md: all nine
         # exchanged data; PS/2's result of record is the FAIL of rerun 1.
         say="On an FPGA, nine protocols the brief asks for exchanged data with real devices. PS/2’s counted run failed.",
         # Red team, 15 Dec (docs/lab-2026-12-14.md): PS/2 as BRIEF_PS2; JTAG's BYPASS check passed only as a new row with
         # the host tool changed to 8-cycle commands; the Ethernet peer was a XIAO running our eth_pico firmware (lwIP).
         basis=("PS/2's counted run failed; its pass came on a partly allowed rerun. JTAG passed after a host-tool change. "
                "Ethernet's peer ran our firmware over logic wires. The host did CAN CRC, stuffing, USB descriptors and Ethernet framing."),
         link="docs/lab-2026-12-14.md", slots=[]),
    dict(key="timing-fixed-of", head="Timing guarantee",
         # Harsh judges, 21 Dec (J1, J3, J4, J5): beside "keeps time" the bare 17 of 48 read as a failure. The card names
         # the brief protocols among the 17 (docs/verification.md, "Pin timing is fixed by the program": UART transmit and
         # the SPI controller qualify, the other required protocols are flagged) and what the tool does for all 48
         # (verification matrix, "Timing table (assembler)": it lists every pin write's tick).
         say=f"Proved for {N['ni-proved-total'].split()[0]} programs, UART transmit and SPI controller included. The tool lists pin writes for all {N['timing-writers']}.",
         # Theorem T on the whole chip with the pad loop, 18 Dec (formal/oblivious-chip-loop/RESULTS-2026-12-18.md), and
         # certify-every-pass, 16 Dec (docs/certify-results.md).
         basis=(f"Of the brief's nine, UART transmit and the SPI controller qualify. Whole-chip proof of the rule: {N['b3-controls']} broken versions fail. "
                f"Each of the {N['ni-proved-total'].split()[0]} is proved, {N['ni-all-unknown']} in a declared follow-up. "
                f"{N['certify-proved']} accepted configurations are certified."),
         link="docs/verification.md#pin-timing-is-fixed-by-the-program", slots=[]),
    dict(key="boardall-units", head="Board against model",
         # Owner, 18 Dec: board-all merged (6a3dd08a); declaration test/board/declarations/2026-12-15-board-all.md.
         say="Test runs of shipped programs and hand-ins from earlier rounds matched the model on every FPGA clock.",
         basis=("Basys 3 at 50 MHz, not the chip. One more unit was left out and two long runs cut short, as declared. "
                f"Output pins, enables and MISO compared on every clock: "
                f"{N['boardall-diffs']} differences."),
         link="test/board/2026-12-15-board-all/README.md", slots=[]),
    dict(key="programs", head="Programs shipped", big=f"{N['programs']} programs",
         say=f"They cover {N['protocols']} protocols. Each protocol is code, not a circuit.",
         basis=f"Files in sw/programs: {N['programs-gl']} full programs and 4 shortened variants. {N['timing-writers']} of them drive pins.",
         link="docs/new-protocols.md#every-program-with-its-size", slots=[]),
    dict(key="blind-counted", head="Earlier rounds, open book",
         # Red team, 15 Dec: not one round and not a hidden test. Tests 1 and 2, the sweep and Rounds 3 and 4 summed, with
         # Round 4's second attempts, on the model, decoder source readable (stranger/README.md); 18 already had a program.
         say="Decoders that accepted a transmitter, across five earlier rounds. Those agents could read the decoder source.",
         basis=(f"On the Python model. {N['blind-shipped']} already had a program. {N['blind-first']} passed first time, "
                f"{N['blind-second']} on a second attempt. New decoders: {N['blind-new-pass']} on the model, {N['rtl-new-pass']} on both. "
                "The 68th needed a rig fix and is uncounted."),
         link="docs/verification.md#blind-tests-rounds-and-counts", slots=[]),
]
SCORECARD_SLOTS = {  # branch -> what it may change once merged (no result is stated until then)
    "board-all": "every shipped program on the board",
}
for _e in SCORECARD:
    _e.setdefault("big", N[_e["key"]])
    _e.setdefault("more", None)   # (site-relative url, label): a second link on the site's card, e.g. to Limits
    assert _e["key"] in SOURCES, _e["key"]
    assert all(s in SCORECARD_SLOTS for s in _e["slots"]), _e["slots"]
    # Owner, 19 Dec: a box holds one or two short sentences, so it reads at a glance.
    assert len(_e["say"].split()) <= 18 and len([x for x in _e["say"].split(". ") if x]) <= 2, _e["key"]
    assert len(_e["basis"].split()) <= 40, _e["key"]


def scorecard_md(repo_root_rel="", compact=False):
    """The scorecard as markdown. Generated: do not edit by hand. compact (README.md, ""): the number, one line and the
    link. Full (docs/verification.md, "../"): the same rows with each number's basis."""
    if compact:
        rows = ["| Result | What it counts |", "|---|---|"]
        for e in SCORECARD:
            rows.append(f"| **{e['big']}** | **{e['head']}.** {e['say']} [Evidence]({repo_root_rel}{e['link']}) |")
    else:
        rows = ["| | Result | Basis |", "|---|---|---|"]
        for e in SCORECARD:
            rows.append(f"| **{e['big']}** | {e['head']}. {e['say']} | {e['basis']} [Evidence]({repo_root_rel}{e['link']}) |")
    slots = sorted({s for e in SCORECARD for s in e["slots"]})
    return ("<!-- scorecard: generated from docs/site/sitenums.py SCORECARD by tools/check_numbers.py --write; do not edit -->\n"
            + "\n".join(rows) + "\n"
            + f"<!-- scorecard slots, filled only when merged: {', '.join(slots)} -->")
