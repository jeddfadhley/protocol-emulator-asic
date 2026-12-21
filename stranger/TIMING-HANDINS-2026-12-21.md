# How many hand-ins carry the timing guarantee? (21 Dec 2026)

A reviewer asked how many of the agents' hand-ins carry the timing guarantee the 17 shipped programs carry. This file answers that. It is an analysis of existing hand-ins, not a pre-registered round.
Repo: `main` at `00cf0b27`. Scripts, per-hand-in rows and the certificate JSON are in
[`timing-handins/`](timing-handins/).

## Headline

- **Transmitters (the hand-ins that drive pins): 43 of 175 qualify** under the rule used for the 17 shipped programs. **40 of the 43 also hold a solver certificate** at the configuration the hand-in really uses.
- **Receivers: 78 of 78 write no output pins.** There are no pin edges to time, so the guarantee does not apply to them. It is neither met nor broken.
- **Round 5 plus the invented round (128 hand-ins): 22 qualify.** That is Round 5 19 of 68 and invented transmitters 3 of 30. The other 30 invented hand-ins are receivers with no output pins. 20 of the 22 are certified (not em4100-r5 or ps2-r5).
- Why the other 132 transmitters fail: in 100 of them, the timing is steered by a value taken from the message. Usually that is a loop count taken from it (a byte or bit count, a length, a delay), 56 cases. Next is a zero test on a message value (`jmp !x`, end of frame or "is this bit 1"), 35 cases. Then a `skip` on a data bit, 9 cases. These programs give the message's length or bit values a say in when edges happen. For pulse-width and pulse-distance codes (NEC IR, Morse, PWM, DALI-style timing) that is the protocol itself. Another 15 got no verdict: the tool's search hit its state limit, and that counts as flagged. The rest: 9 computed jumps (`out pc` / `mov pc`), 4 waits on a pin the program itself drives with data, 3 `jmp pin`, and 1 using a CRC32 setting the tool does not model. Three of the 132 fail on a helper engine and are counted here by that engine's reason.
- Whether a hand-in qualifies depends on how the agent wrote it, not only on the protocol. 27 of sigrok's 68 decoders have at least one qualifying transmitter across Rounds 1 to 5. For 15 decoders, one round's hand-in qualifies and another's does not. Two examples: guess_bitrate fails in Round 1 and passes in Round 5, and sda2506 goes the other way. No task sheet or prompt asked for the property: a search for `pemu.timing`, "timing tool" and "oblivious" in the Round 5, invented and SQUISH prompts and templates found nothing.

## Method

1. **Same rule as the 17.** A (program, configuration) qualifies when `pemu.timing.analyse` finds that it writes pins, the search completes, and it raises no flag (`writes_pins and not flagged`). This is the "accepted" rule of `formal/certify/RULES-2026-12-16.md` and the rule behind the 17 in `docs/timing-table.md` and `docs/gl-claim.md`. It means data cannot move a pin write to another tick relative to the last anchor (restart, a wait, a blocking FIFO access). Waits on input pins are allowed: they belong to the environment. So "qualifies" means edges at fixed offsets from the last wait or FIFO event. It does not mean fixed absolute times. The tool is "tested, not proved"; certificates (step 4) are the proofs.
2. **The configuration each hand-in really uses.** The tool needs the engine configuration: autopull and autopush, thresholds, CRC, the X/Y/CRC values the host sets, and the pin map. The shipped table took it from the scenarios. I did the same for the hand-ins: I ran each hand-in's `attempt.py` scenario on the model (`ModelBench`, fixed seed) with `pemu.host.load_writes` / `config_writes` wrapped, and recorded every (engine, program, EngineConfig) it loaded. Runs stop after 20 s; setup is complete by then. All 253 captured. The exception is `stranger/ir_rc5`, which needs a sigrok file that is not in the repo, so I read its config from `attempt.py` and ran the tool by hand. X, Y and CRC are the host's constants. The pin map is the one the hand-in sets (OUT_BASE, OUT_COUNT, IN_BASE, JMP_PIN, DIFF). One hand-in depends on the pin map: parallel-r5 qualifies with it and is flagged without it, because its `out pins` overlap pins it waits on. It is certified with its pin map (below).
3. **Hand-in level.** A hand-in qualifies when at least one engine writes pins and **every** engine it loads passes the tool. A flagged helper engine that writes no pins can still move flag and FIFO timing for the pin engine, so it disqualifies the hand-in. This affects 3 hand-ins whose pin engine passes on its own: dcf77-r5 (helper incomplete), usb_power_delivery-r5 (helper uses CRC32) and f07a-inv-claude (helper `mov pc, isr`). They count as not qualifying. The host's own pacing counts as environment, as it does for the 17.
4. **Formal check.** Rule A ("certify every pass") already ran on every tracked `stranger/` `.pasm` on 16 Dec (run 49759697511, `docs/certify-results/`), but under the tool's default configuration. I matched each qualifying pin engine to those results by code SHA-256 and FIFO/CRC setting. Where the setting differed, or no certificate existed, I ran `python3 -m pemu.certify FILE --config <captured> --budget-min 30` on this Mac. That was 10 programs plus one control, run one at a time, about 12 minutes in total (local Yosys 0.69, Yices 2.7.0).
5. **Independent syntactic check** (`pemu.oblivious`). It agrees with the tool on all 17 shipped programs, but disagrees on 12 of the 43 qualifying hand-ins: it reports a "jump on data" that the tool clears. The reason is that it taints a register for the whole program, ignoring order. Example: X is loaded from data in one place and used as a constant counter elsewhere. Of those 12, 11 are certified, so the solver backs the tool's verdict. The 12th is em4100-r5, which has no certificate. So the "both checks agree" line from the shipped table does not carry over to hand-ins.

Not included: TALLYHOP and the features-off hand-ins. Neither is on `origin/main` when this was run. r5pwb-r5 (a practice hand-in that is not among the 68) and the dry-run hand-ins are also left out.

## Tables

### Transmitters

| Round | Hand-ins | Qualify | Certified at its own config | Not qualifying: first reason (count) |
|---|---:|---:|---:|---|
| Tests 1-2, sweep, Round 3 (the counted 60) | 60 | **18** | 17 | count from data 21, zero test 10, skip on data 1, computed jump 5, `jmp pin` 2, wait on own data pin 2, incomplete 1 (42) |
| Earlier attempts on Round 4 decoders (not counted) | 7 | 1 | 1 | count 2, zero test 1, skip 2, incomplete 1 (6) |
| Round 4 | 8 | 2 | 2 | count 2, zero test 3, wait on own data pin 1 (6) |
| **Round 5** | 68 | **19** | 17 | count 19, zero test 18, skip 4, incomplete 2, computed jump 2, `jmp pin` 1, wait on own data pin 1, helper engine flagged 2 (49) |
| **Invented round, tx** | 30 | **3** | 3 | count 11, zero test 2 (both `ljmp`), skip 2, incomplete (no verdict) 10, computed jump 1, helper engine flagged 1 (27) |
| SQUISH, tx | 2 | 0 | - | `jmp !x` end of message 1, `jmp x--` count 1 (2) |
| **All transmitters** | **175** | **43** | **40** | 132 |

(Reasons are each hand-in's first flag; a hand-in can have several. "Count" = `jmp x--/y--` on a count taken from the message; "zero test" = `jmp !x/!y` on a message value; "skip" = `skip` on a data bit.)

### Receivers

| Round | Hand-ins | Write output pins | Note |
|---|---:|---:|---|
| Receive round | 8 | 0 | guarantee does not apply |
| Cross-vendor receive round (GPT) | 38 | 0 | 5 would be "incomplete" and 1 uses CRC32, which does not matter without pins |
| Invented round, rx | 30 | 0 | same |
| SQUISH, rx | 2 | 0 | same |
| **All receivers** | **78** | **0** | |

Receivers wait on input and branch on received bits by design (`jmp pin`, `in pins`). That is fine: the guarantee is about when the chip moves a pin, and a receiver moves none.

### The 43 qualifying transmitters

- Counted 60: ac97, caliper, dali, dcf77, dsi, em4305, i2s, ir_rc6, mcs48, mdio, numbers_and_state, ps2, sda2506, sle44xx, tdm_audio, tlc5620, uart, xy2-100.
- Earlier attempt: ir_rc5.
- Round 4: ir_rc5-r4, st7735-r4.
- Round 5: dali, dsi, em4100, em4305, guess_bitrate, i2s, ir_rc5, ir_rc6, mcs48, parallel, ps2, rc_encode, sdcard_sd, seven_segment, t55xx, tdm_audio, tlc5620, uart, xy2-100.
- Invented: f04b-inv-gpt, f11b-inv-gpt, f16a-inv-gpt. All three are GPT, and every Claude invented transmitter is flagged.

## Formal-check results

| Source | Programs | Result |
|---|---:|---|
| 16 Dec counted run, same FIFO/CRC setting (X/Y free, equal in both chips, which is stronger than the hand-in's constant) | 30 | 30 certified |
| Run today at the captured config | 10 | **10 of 10 certified** (PASS at k = 6, cover reached): parallel-r5 (with pin map), xy2-100-r5 and xy2-100 (CRC_OUT), i2s-r5, ac97, tdm_audio-r5 (autopull), sdcard_sd-r5 (autopull, CRC_OUT), sle44xx (autopull at 8), mdio (autopush), ps2 (CRC_OUT, X = 0x8000). Each took 22-30 s, except tdm_audio-r5 at 323 s |
| Control today | 1 | uart-r5 under default config: PASS, k = 6, matching the counted run |
| Not certified | 3 | em4100-r5 (UNKNOWN after 60 min on 16 Dec); dcf77 and ps2-r5 (PASS on 16 Dec, but the cover was not reached: both start with long delays). Not rerun |

Limits: multi-engine hand-ins are certified per pin engine, with engine 0 alone in the harness. Their helper engines pass the tool but have no proof of their own. The certificates are on the RTL, not gate level. Today's runs used the Mac's older Yosys and Yices, not the counted run's versions, and they are not a counted run under the 16 Dec rule.

A first attempt with `--budget-min 15` returned UNKNOWN in about 20 s for every program, including the control. The prover reserves 20 minutes for the cover, so the ladder never ran. With 30 minutes the results above came out. That attempt is not a result.

## Suggested public sentences (first person, 25 words or fewer)

1. "Of the 175 transmitters agents wrote blind, 43 meet my timing rule; most others loop on a message's length or branch on its bits." (24 words)
2. "In Round 5 and the invented round, 22 of 98 transmitters meet my timing rule, 20 solver-proved; the 30 receivers drive no pins." (23 words)

Avoid "carry the guarantee" for receivers, and avoid implying the property was asked for: the agents were not told about it.

## Per hand-in (first flag)


**Tests 1-2, sweep, Round 3 (the counted 60)**

- ac97 (tx): qualifies
- am230x (tx): flagged: `wait 0 pin 0` (line 11)
- aud (tx): flagged: analysis incomplete (state limit)
- avr_pdi (tx): flagged: `skip !xneg side 1` (line 20)
- caliper (tx): qualifies
- can (tx): flagged: `jmp pin, D1eq` (line 33)
- cec (tx): flagged: `jmp !x, bits` (line 19)
- counter (tx): flagged: `jmp x--, toggle side 1` (line 14)
- dali (tx): qualifies
- dcf77 (tx): qualifies
- dsi (tx): qualifies
- em4100 (tx): flagged: `jmp !x, nextrow` (line 50)
- em4305 (tx): qualifies
- flexray (tx): flagged: `jmp !x, crc` (line 72)
- graycode (tx): flagged: `mov pc, isr` (line 51)
- guess_bitrate (tx): flagged: `jmp x--, dly` (line 19)
- i2c (tx): flagged: `jmp x--, held side 0` (line 48)
- i2s (tx): qualifies
- ieee488 (tx): flagged: `wait 1 gpio 8 side 1` (line 33)
- ir_nec (tx): flagged: `jmp !x, z3` (line 84)
- ir_rc6 (tx): qualifies
- ir_sirc (tx): flagged: `jmp y--, bitloop` (line 27)
- jtag (tx): flagged: `jmp x--, shift side 1` (line 45)
- lfast (tx): flagged: `jmp x--, bitloop` (line 35)
- lpc (tx): flagged: `jmp x--, addr side 1 [3]` (line 26)
- maple_bus (tx): flagged: `jmp y--, word` (line 48)
- mcs48 (tx): qualifies
- mdio (tx): qualifies
- microwire (tx): flagged: `jmp x--, bit side 3 [1]` (line 20)
- miller (tx): flagged: `jmp y--, conta` (line 24)
- morse (tx): flagged: `jmp !y, wgap [31]` (line 30)
- numbers_and_state (tx): qualifies
- onewire_link (tx): flagged: `jmp pin, nopres` (line 44)
- ook (tx): flagged: `jmp x--, bit` (line 33)
- parallel (tx): flagged: `jmp x--, byte side 3 [1]` (line 15)
- ps2 (tx): qualifies
- pwm (tx): flagged: `jmp y--, lo` (line 15)
- rc_encode (tx): flagged: `jmp !x, zero` (line 15)
- rgb_led_ws281x (tx): flagged: `jmp !x, byte` (line 23)
- sae_j1850_vpw (tx): flagged: `jmp x--, as` (line 51)
- sda2506 (tx): qualifies
- sdcard_sd (tx): flagged: `jmp x--, rbit side 1` (line 66)
- sdq (tx): flagged: `jmp !x, bits` (line 12)
- seven_segment (tx): flagged: `mov pc, x` (line 20)
- signature (tx): flagged: `jmp x--, bit side 0 [1]` (line 18)
- sle44xx (tx): qualifies
- spdif (tx): flagged: `jmp !x, isB` (line 27)
- spi (tx): flagged: `jmp x--, bit side 1` (line 18)
- stepper_motor (tx): flagged: `jmp x--, step` (line 22)
- swd (tx): flagged: `jmp x!=y, notrd side 1` (line 57)
- t55xx (tx): flagged: `jmp y--, bitloop side 0` (line 40)
- tdm_audio (tx): qualifies
- timing (tx): flagged: `jmp x--, down` (line 20)
- tlc5620 (tx): qualifies
- uart (tx): qualifies
- usb_power_delivery (tx): flagged: `mov pc, x` (line 31)
- usb_signalling (tx): flagged: `out pc, 1` (line 92)
- wiegand (tx): flagged: `jmp x--, scan` (line 33)
- xy2-100 (tx): qualifies
- z80 (tx): flagged: `out pc, 3` (line 15)

**Earlier attempts on the Round 4 decoders (7, not counted)**

- cjtag (tx): flagged: `jmp x--, pkt_t0 side 0` (line 61)
- ir_rc5 (tx): qualifies
- jitter (tx): flagged: `jmp x--, dly side 1` (line 13)
- pjdl (tx): flagged: `skip !xodd` (line 12)
- qi (tx): flagged: `skip !xodd` (line 64)
- st7735 (tx): flagged: `jmp !x, idle side 0` (line 21)
- swim (tx): flagged: analysis incomplete (state limit)

**Round 4 (8)**

- cjtag-r4 (tx): flagged: `jmp y--, data side 1 [1]` (line 85)
- ir_irmp-r4 (tx): flagged: `jmp !x, zero` (line 28)
- ir_rc5-r4 (tx): qualifies
- jitter-r4 (tx): flagged: `jmp x--, dly` (line 11)
- pjdl-r4 (tx): flagged: `jmp !x, byte` (line 16)
- qi-r4 (tx): flagged: `jmp !x, more` (line 65)
- st7735-r4 (tx): qualifies
- swim-r4 (tx): flagged: `wait 0 pin 0` (line 56)

**Round 5 (68)**

- ac97-r5 (tx): flagged: `jmp !x, 62 side 0` (line 288)
- am230x-r5 (tx): flagged: `jmp !x, zero [1]` (line 60)
- aud-r5 (tx): flagged: `skip x==y side 1` (line 40)
- avr_pdi-r5 (tx): flagged: analysis incomplete (state limit)
- caliper-r5 (tx): flagged: `jmp x--, gap side 0 [1]` (line 38)
- can-r5 (tx): flagged: `jmp !y, st0_2` (line 185)
- cec-r5 (tx): flagged: `jmp !y, eof` (line 55)
- cjtag-r5 (tx): flagged: `jmp y--, shift side 1` (line 137)
- counter-r5 (tx): flagged: `jmp x--, loop side 0b10 [1]` (line 14)
- dali-r5 (tx): qualifies
- dcf77-r5 (tx): pin engine passes; helper engine flagged: analysis incomplete (state limit)
- dsi-r5 (tx): qualifies
- em4100-r5 (tx): qualifies
- em4305-r5 (tx): qualifies
- flexray-r5 (tx): flagged: `jmp !y, fin` (line 187)
- graycode-r5 (tx): flagged: `jmp x--, step3` (line 22)
- guess_bitrate-r5 (tx): qualifies
- i2c-r5 (tx): flagged: `jmp y--, bit side 0` (line 32)
- i2s-r5 (tx): qualifies
- ieee488-r5 (tx): flagged: `jmp !x, data side 1` (line 44)
- ir_irmp-r5 (tx): flagged: `jmp !x, idle side 1` (line 71)
- ir_nec-r5 (tx): flagged: `jmp !x, idle` (line 104)
- ir_rc5-r5 (tx): qualifies
- ir_rc6-r5 (tx): qualifies
- ir_sirc-r5 (tx): flagged: `skip x!=y` (line 22)
- jitter-r5 (tx): flagged: `jmp !y, R1` (line 24)
- jtag-r5 (tx): flagged: `jmp x--, sh side 0b01 [2]` (line 33)
- lfast-r5 (tx): flagged: `jmp x--, data` (line 68)
- lpc-r5 (tx): flagged: `jmp !x, ready side 1` (line 18)
- maple_bus-r5 (tx): flagged: `jmp y--, oh [5]` (line 67)
- mcs48-r5 (tx): qualifies
- mdio-r5 (tx): flagged: `jmp !y, write side 1 [4]` (line 48)
- microwire-r5 (tx): flagged: `out pc, 4 side 0` (line 26)
- miller-r5 (tx): flagged: analysis incomplete (state limit)
- morse-r5 (tx): flagged: `jmp !y, up` (line 36)
- numbers_and_state-r5 (tx): flagged: `jmp x--, wloop side 0` (line 17)
- onewire_link-r5 (tx): flagged: `jmp x--, bitloop side 0` (line 23)
- ook-r5 (tx): flagged: `jmp !x, csum` (line 53)
- parallel-r5 (tx): qualifies
- pjdl-r5 (tx): flagged: `jmp y--, byte` (line 34)
- ps2-r5 (tx): qualifies
- pwm-r5 (tx): flagged: `jmp !x, newmsg` (line 28)
- qi-r5 (tx): flagged: `jmp !y, checksum` (line 88)
- rc_encode-r5 (tx): qualifies
- rgb_led_ws281x-r5 (tx): flagged: `jmp y--, pixel` (line 50)
- sae_j1850_vpw-r5 (tx): flagged: `jmp x--, P [7]` (line 50)
- sda2506-r5 (tx): flagged: `jmp !y, wr side 0` (line 13)
- sdcard_sd-r5 (tx): qualifies
- sdq-r5 (tx): flagged: `jmp y--, byte` (line 40)
- seven_segment-r5 (tx): qualifies
- signature-r5 (tx): flagged: `jmp x--, bit side 1` (line 22)
- sle44xx-r5 (tx): flagged: `jmp pin, idle side 0 [5]` (line 89)
- spdif-r5 (tx): flagged: `jmp !x, halt` (line 42)
- spi-r5 (tx): flagged: `jmp x--, byte side 0` (line 16)
- st7735-r5 (tx): flagged: `jmp y--, dobyte side 0` (line 23)
- stepper_motor-r5 (tx): flagged: `jmp x--, step side 0 [8]` (line 24)
- swd-r5 (tx): flagged: `jmp !y, wcall side 0` (line 113)
- swim-r5 (tx): flagged: `wait 0 pin 0` (line 37)
- t55xx-r5 (tx): qualifies
- tdm_audio-r5 (tx): qualifies
- timing-r5 (tx): flagged: `jmp x--, lloop side 0` (line 18)
- tlc5620-r5 (tx): qualifies
- uart-r5 (tx): qualifies
- usb_power_delivery-r5 (tx): pin engine passes; helper engine flagged: CRC32 not modelled by the tool
- usb_signalling-r5 (tx): flagged: `skip !xodd` (line 31)
- wiegand-r5 (tx): flagged: `skip x!=y` (line 31)
- xy2-100-r5 (tx): qualifies
- z80-r5 (tx): flagged: `out pc, 3 side 0` (line 30)

**Invented round (60)**

- f02b-inv-claude (tx): flagged: `ljmp !x, docheck side 1` (line 67)
- f02b-inv-gpt (tx): flagged: `jmp y--, next_word` (line 72)
- f04b-inv-claude (tx): flagged: `ljmp !y, gap` (line 62)
- f04b-inv-gpt (tx): qualifies
- f05a-inv-claude (tx): flagged: analysis incomplete (state limit)
- f05a-inv-gpt (tx): flagged: analysis incomplete (state limit)
- f07a-inv-claude (tx): pin engine passes; helper engine flagged: `mov pc, isr` (line 45)
- f07a-inv-gpt (tx): flagged: analysis incomplete (state limit)
- f08b-inv-claude (tx): flagged: `jmp y--, prep` (line 58)
- f08b-inv-gpt (tx): flagged: `jmp y--, next_byte` (line 39)
- f09a-inv-claude (tx): flagged: analysis incomplete (state limit)
- f09a-inv-gpt (tx): flagged: `mov pc, isr` (line 60)
- f09b-inv-claude (tx): flagged: `jmp y--, Mbit_1 [0]` (line 112)
- f09b-inv-gpt (tx): flagged: analysis incomplete (state limit)
- f10b-inv-claude (tx): flagged: analysis incomplete (state limit)
- f10b-inv-gpt (tx): flagged: analysis incomplete (state limit)
- f11b-inv-claude (tx): flagged: `jmp x--, olp2 [2]` (line 207)
- f11b-inv-gpt (tx): qualifies
- f12a-inv-claude (tx): flagged: `jmp x--, d3 [24]` (line 40)
- f12a-inv-gpt (tx): flagged: `jmp x--, check_hold [24]` (line 51)
- f12b-inv-claude (tx): flagged: `jmp x--, Rmore side 1` (line 51)
- f12b-inv-gpt (tx): flagged: analysis incomplete (state limit)
- f14b-inv-claude (tx): flagged: `jmp y--, more` (line 26)
- f14b-inv-gpt (tx): flagged: `jmp y--, prepare` (line 15)
- f15b-inv-claude (tx): flagged: analysis incomplete (state limit)
- f15b-inv-gpt (tx): flagged: analysis incomplete (state limit)
- f16a-inv-claude (tx): flagged: `skip x!=y` (line 97)
- f16a-inv-gpt (tx): qualifies
- f17b-inv-claude (tx): flagged: `skip !xneg` (line 98)
- f17b-inv-gpt (tx): flagged: `jmp y--, next_data` (line 63)
- Receivers, all write no output pins: f01b-inv-claude, f01b-inv-gpt, f02a-inv-claude, f02a-inv-gpt, f03a-inv-claude, f03a-inv-gpt, f03b-inv-claude, f03b-inv-gpt, f04a-inv-claude, f04a-inv-gpt, f05b-inv-claude, f05b-inv-gpt, f06a-inv-claude, f06a-inv-gpt, f07b-inv-claude, f07b-inv-gpt, f08a-inv-claude, f08a-inv-gpt, f11a-inv-claude, f11a-inv-gpt, f13a-inv-claude, f13a-inv-gpt, f13b-inv-claude, f13b-inv-gpt, f15a-inv-claude, f15a-inv-gpt, f17a-inv-claude, f17a-inv-gpt, f18b-inv-claude, f18b-inv-gpt.

**SQUISH (4)**

- squish-rx-claude (rx): no output pins
- squish-rx-gpt (rx): no output pins
- squish-tx-claude (tx): flagged: `jmp !x, done` (line 39)
- squish-tx-gpt (tx): flagged: `jmp x--, load` (line 26)

**Receive round (8)**

All write no output pins: ir_rc5-rx, maple_bus-rx, microwire-rx, sae_j1850_vpw-rx, sda2506-rx, st7735-rx, tlc5620-rx, usb_power_delivery-rx.

**Cross-vendor receive round, GPT (38)**

All write no output pins: ac97-xv, aud-xv, avr_pdi-xv, caliper-xv, cec-xv, cjtag-xv, dcf77-xv, dsi-xv, em4100-xv, em4305-xv, flexray-xv, ir_rc5-xv, ir_rc6-xv, ir_sirc-xv, lfast-xv, lpc-xv, maple_bus-xv, microwire-xv, miller-xv, morse-xv, ook-xv, pjdl-xv, qi-xv, rc_encode-xv, sae_j1850_vpw-xv, sda2506-xv, sdq-xv, seven_segment-xv, sle44xx-xv, spdif-xv, st7735-xv, stepper_motor-xv, swim-xv, t55xx-xv, tdm_audio-xv, tlc5620-xv, usb_power_delivery-xv, xy2-100-xv.
