# Sealed outside tests: round1-on-v5

- Run: 2026-12-07T20:07:59
- Chip revision: `stranger-test-2-prereg-10-g80041b8-dirty` (VERSION register: 0x0004 on v4, 0x0005 on v5)
- Received from: `sealed/received/round1/files`
- Assembler behind bench.assemble() identical to the kit's tools/pemu_asm.py: NO (the assembler changed since the kit was made; see README)
- Manifest: `sealed/received/round1/MANIFEST.sha256` (sha256 of the manifest: `6f15bb2b3eb302228ea4531a723380e92916d87cf1f7973ddeab6803e67ad6b0`)
- Tests run unmodified: 60
- Backends: model: 4 fail, 54 pass, 2 skip, rtl: 4 fail, 56 pass

Status: pass, FAIL (an assertion in the test failed), ERROR (the test raised something else, or ran out of clocks/time), SKIP (the test needs a feature the backend does not have, e.g. raw SPI on the model).

| Test | Conf. | Spec cited | model | rtl | Message |
|---|---|---|---|---|---|
| `tests/test_01_tick_max_delay_divider.py` | high | isa.md 2.1 "With `CLKDIV = N`, a tick happens every N+1 clocks."; "So every instruction takes exactly `1 + delay` ticks, plus any stall ticks." | pass | pass |  |
| `tests/test_02_tick_time_before_increment.py` | high | isa.md 2.1 "`TIME` increments on every tick. An instruction that reads `TIME` sees the value from before its own tick's increment." | pass | pass |  |
| `tests/test_03_tick_wrap_nonzero_bottom.py` | high | isa.md 2.1 "if the instruction does not jump and `PC == WRAP_TOP`, the next PC is `WRAP_BOTTOM`. Otherwise it is `PC + 1` (mod 64). Wrapping costs no cycles." | pass | pass |  |
| `tests/test_04_jmp_origin_relative.py` | high | isa.md 2.1 "Otherwise the instruction at `(ORIGIN + PC) mod 64` in the engine's own instruction memory executes." | pass | pass |  |
| `tests/test_05_jmp_both_opcode_ranges.py` | high | isa.md 3 "Opcodes 000 and 110 are the same JMP; the opcode supplies bit 5 of the target, so a jump reaches any of the 64 words." | pass | pass |  |
| `tests/test_06_jmp_pc_rollover.py` | high | isa.md 2.1 "Otherwise it is `PC + 1` (mod 64)." | pass | pass |  |
| `tests/test_07_jmp_mov_out_pc.py` | high | isa.md 3 "`OUT PC` and `MOV PC` take the low 6 bits of their value." | pass | pass |  |
| `tests/test_08_jmp_decrement_on_zero.py` | high | isa.md 3 JMP conditions "X != 0 (X is decremented either way)"; "Y != 0 (Y is decremented either way)" | pass | pass |  |
| `tests/test_09_sideset_split_delay_priority.py` | high | isa.md 3; 2.1 "The top `SIDE_COUNT` bits of [12:8] are the side-set value. The rest are the delay (0-31 with no side-set)."; "Within one engine, side-set wins o ... | pass | pass |  |
| `tests/test_10_sideset_reassert_stalled.py` | high | isa.md 2.1 "**Side-set** pins are written on every tick on which the instruction is evaluated, including stalled ticks. They are not written during delay ticks. ... | pass | pass |  |
| `tests/test_11_sideset_not_during_delay.py` | medium | isa.md 2.1 "They are not written during delay ticks." | pass | pass |  |
| `tests/test_12_sideset_direction_priority.py` | high | isa.md 1; 3 Pin writes "Open-drain behaviour (I2C) is done by keeping `PIN_OUT` at 0 and toggling `PIN_OE`."; "Within one engine, side-set wins over the instruc ... | pass | pass |  |
| `tests/test_13_wait_absolute_relative_gpio.py` | high | isa.md 3 WAIT sources "absolute pin `index` == pol"; "pin `IN_BASE + index` == pol" | pass | pass |  |
| `tests/test_14_wait_flag_clear_polarity.py` | high | isa.md 3 WAIT sources "event flag `index[2:0]` == pol. When pol = 1, the flag is cleared as the wait completes." | pass | pass |  |
| `tests/test_15_wait_any_edge_arms_current_level.py` | high | isa.md 3 WAIT sources "The first evaluation of an any-edge WAIT records the pin level and arms the wait, so it never completes on that evaluation. An edge that  ... | pass | pass |  |
| `tests/test_16_wait_edge_requires_opposite.py` | high | isa.md 3 WAIT sources "the pin has been seen at `!pol` and is now `pol`, both during this WAIT." | pass | pass |  |
| `tests/test_17_wait_input_synchronizer.py` | low | isa.md 1; API.md 5 "Inputs pass through a 2-flop synchronizer, so engines see a pin change two clocks after it happens." | pass | pass |  |
| `tests/test_18_trap_timeout_plus_one_no_delay.py` | high | isa.md 2.2 "The trap therefore fires on evaluation number `TIMEOUT + 1`."; "the engine jumps to `TRAP` (relative address) with no delay, and sets the sticky `TI ... | pass | pass |  |
| `tests/test_19_trap_zero_timeout_condition_first.py` | high | isa.md 2.2 "On a stall tick where the counter equals `TIMEOUT`, the engine jumps to `TRAP` (relative address) with no delay, and sets the sticky `TIMED_OUT` sta ... | pass | pass |  |
| `tests/test_20_trap_counter_cleared_after_success.py` | high | isa.md 2.2 "The counter and the edge-armed bit clear whenever any instruction completes." | pass | pass |  |
| `tests/test_21_trap_sticky_w1c.py` | high | isa.md 2.2; 4 register map "sets the sticky `TIMED_OUT` status bit."; "Write 1 to bits 12-14 to clear them." | pass | pass |  |
| `tests/test_22_skip_numeric_conditions.py` | high | isa.md 2.5 Conditions "`skip` and `wake` take a 5-bit condition code: bit 4 negates it, bits 3-0 select it."; "X < Y, unsigned (`x>=y` is its negation)"; "X bit ... | pass | pass |  |
| `tests/test_23_skip_flag_conditions_0_to_3.py` | high | isa.md 2.5 Conditions "event flag n (0-7) is set. The flag is not cleared."; "Write `!` before a condition to negate it" | pass | pass |  |
| `tests/test_24_skip_flag_conditions_4_to_7.py` | high | isa.md 2.5 Conditions "event flag n (0-7) is set. The flag is not cleared."; "Write `!` before a condition to negate it" | pass | pass |  |
| `tests/test_25_skip_io_conditions.py` | high | isa.md 2.5 Conditions "the TX FIFO holds at least one word"; "the RX FIFO is full"; "input pin `JMP_PIN` (absolute) is 1"; "OSR count >= `PULL_THRESH`" | pass | pass |  |
| `tests/test_26_skip_cancelled_wait_keeps_timing.py` | high | isa.md 2.5 "it does nothing (no jump, no register, pin, FIFO or flag change, and a cancelled WAIT does not wait), but it still takes its `1 + delay` ticks and s ... | pass | pass |  |
| `tests/test_27_skip_jmp_equal_path_time.py` | high | isa.md 2.5 "`skip` + `jmp` is a conditional jump on any condition, and both outcomes reach their next instruction after the same number of ticks." | pass | pass |  |
| `tests/test_28_wake_wait_own_condition_first.py` | high | isa.md 2.5 "The wait's own condition is checked first, so a flag it waits for is still cleared when it is the reason." | pass | pass |  |
| `tests/test_29_wake_persists_then_drops.py` | high | isa.md 2.5 "The armed condition is dropped when the next instruction completes or traps, and by restart; a stalled WAIT keeps it." | pass | pass |  |
| `tests/test_30_wake_trap_drops_wake.py` | high | isa.md 2.5 "The armed condition is dropped when the next instruction completes or traps, and by restart" | pass | pass |  |
| `tests/test_31_dma_rx_channel_priority.py` | medium | isa.md 3a "At most one transfer happens per clock: channel 0 goes first if it can transfer, otherwise channel 1."; "RX FIFO held at least one word at the start  ... | pass | pass |  |
| `tests/test_32_wake_timeout_zero_wake.py` | high | isa.md 2.5; 2.2 "If that instruction is a WAIT, it also completes on any evaluation where the armed condition holds, as if its own condition had held (same dela ... | pass | pass |  |
| `tests/test_33_add_modulo_and_time.py` | high | isa.md 2.5 "add a source to the register, modulo 2^16."; "measure a pulse with `mov x, ~time` at one edge and `mov x, x + time` at the next (X = width - 1 ticks ... | pass | pass |  |
| `tests/test_34_shift_input_directions.py` | high | isa.md 2.4; 3 Sources "`IN` shifts bits into `ISR`, by default MSB-first (shift left, new bits at bit 0). `SHIFT.IN_RIGHT` shifts right instead (new bits enter  ... | pass | pass |  |
| `tests/test_35_shift_out_msb_lsb.py` | high | isa.md 2.4 "`OUT` takes bits from `OSR`, by default from bit 15 (shift left)." | pass | pass |  |
| `tests/test_36_shift_out_isr_count.py` | high | isa.md 3 OUT destinations "`6 ISR` (count becomes n)" | pass | pass |  |
| `tests/test_37_shift_mov_isr_clears_count.py` | high | isa.md 3 MOV destinations "`6 ISR` (count = 0)" | pass | pass |  |
| `tests/test_38_shift_mov_osr_count_and_cond_pull.py` | high | isa.md 3 MOV destinations; 3 PUSH / PULL "`7 OSR` (count = 0)"; "with if-empty, does nothing unless the OSR count is at least `PULL_THRESH`." | pass | pass |  |
| `tests/test_39_shift_autopush_full_atomic.py` | high | isa.md 2.4 "after an `IN` that brings the ISR count to `PUSH_THRESH` or more, the ISR is pushed and cleared in the same instruction. If the RX FIFO is full, the ... | pass | pass |  |
| `tests/test_40_shift_autopull_empty_atomic.py` | high | isa.md 2.4 "before an `OUT`, if the OSR count is at least `PULL_THRESH`, the OSR is refilled from the TX FIFO in the same instruction. If the FIFO is empty, the ... | pass | pass |  |
| `tests/test_41_shift_autopush_zero_threshold.py` | high | isa.md 2.4 "A threshold field of 0 means 16." | pass | pass |  |
| `tests/test_42_shift_nonblocking_pull_x.py` | high | isa.md 3 PUSH / PULL "If the TX FIFO is empty it stalls when blocking; otherwise `OSR = X`. The OSR count is cleared." | pass | pass |  |
| `tests/test_43_fifo_nonblocking_push_drop.py` | high | isa.md 3 PUSH / PULL "If the RX FIFO is full it stalls when blocking; otherwise the data is dropped and `RX_OVERFLOW` is set. The ISR and its count are cleared. ... | pass | pass |  |
| `tests/test_44_fifo_tx_full_drop_order.py` | high | isa.md 4 engine register map "write: push to the TX FIFO (dropped and `TX_OVERFLOW` set when full)."; 2 "TX FIFO    \| 4x16" | pass | pass |  |
| `tests/test_45_fifo_flush_both_levels.py` | high | isa.md 4 register map "**Flush** empties both FIFOs of an engine." | pass | pass |  |
| `tests/test_46_ram_stream_wrap.py` | high | isa.md 3a "a write stores the word at `RAM_ADDR` and increments it; a read returns the word at `RAM_ADDR` and increments it when the word commits (an aborted re ... | FAIL | FAIL | **model**: AssertionError: (130, [45351, 49152, 53249], 130)  [line 18: assert (a,words,b)==(2,[0xB127,0xC000,0xD001],2),(a,words,b)] / **rtl**: AssertionError: (130, [45351, 49152, 53249], 130)  [line 18: assert (a,words,b)==(2,[0xB127,0xC000,0xD001],2),(a,words,b)] |
| `tests/test_47_dma_tx_stream_no_stall.py` | high | isa.md 3a "A TX DMA keeps up to 4 words queued, so an engine can stream one word per 16 clocks or slower without ever stalling."; "Each transfer moves one word, ... | FAIL | FAIL | **model**: AssertionError: [(76, 1), (92, 0)]  [line 40: assert len(e)==6 and [v for _,v in e]==[1,0,1,0,1,0] and [b[0]-a[0] for a,b in zip(e,e[1:])]==[16]*5,e] / **rtl**: AssertionError: [(3107, 1), (3123, 0)]  [line 40: assert len(e)==6 and [v for _,v in e]==[1,0,1,0,1,0] and [b[0]-a[0] for a,b in zip(e,e[1:])]==[16]*5,e] |
| `tests/test_48_dma_rx_ring_wrap.py` | high | isa.md 3a "A `COUNT` of 255 never decrements: the channel runs forever as a ring buffer, and the host follows `ADDR`"; "increments `ADDR` (mod 128)" | FAIL | FAIL | **model**: AssertionError: (12, '0xff82', [7, 12, 0, 0])  [line 47: assert (s&0x700,d,got)==(0,0xFF82,[7,12,19,28]),(s,hex(d),got)] / **rtl**: AssertionError: (12, '0xff82', [7, 12, 0, 0])  [line 47: assert (s&0x700,d,got)==(0,0xFF82,[7,12,19,28]),(s,hex(d),got)] |
| `tests/test_49_crc_in_one_bit_only.py` | high | isa.md 2.3 "When `SHIFT.CRC_IN` is set, every completed `IN src, 1` feeds its bit."; "CRC = (CRC << 1) ^ (fb ? CRCPOLY : 0)" | pass | pass |  |
| `tests/test_50_crc_out_one_bit_only.py` | high | isa.md 2.3; 2.4 "When `SHIFT.CRC_OUT` is set, every completed `OUT dst, 1` feeds its bit."; "`OUT` takes bits from `OSR`, by default from bit 15 (shift left)." | pass | pass |  |
| `tests/test_51_pins_wrapped_set_count_saturation.py` | high | isa.md 3 Pin writes; 4 register map "Writing n bits at base b sets pin `(b + k) mod 16` to bit k of the value."; "`SET_COUNT` values 6 and 7 act as 5." | pass | pass |  |
| `tests/test_52_late_half_clock_and_clear.py` | high | isa.md 1 Half-clock timing "the pads change half a clock later, on the falling clock edge."; "Any other value write, by an engine or the host, clears that." | pass | pass |  |
| `tests/test_53_diff_mirror_value_direction_late.py` | high | isa.md 1 Differential pairs; Half-clock timing "The mirrored write replaces any other write by that engine to `OUT_BASE + 1` in the same tick."; "the value inve ... | pass | pass |  |
| `tests/test_54_loopback_no_sync_and_released_pins.py` | high | isa.md 1 Loopback mode; Half-clock timing "pins 0-7 read `PIN_OE ? PIN_OUT : 1` (a released pin reads as pulled up), and pins 8-15 read `PIN_OUT`. There is no s ... | pass | pass |  |
| `tests/test_55_flags_engine_priority_shared.py` | medium | isa.md 3 Event flags "There are 8 shared flags. Engines change them with `SET FLAG` and `WAIT flag` (auto-clear). Engine 0 applies first, then engine 1, then a  ... | pass | pass |  |
| `tests/test_56_restart_preserve_and_reset.py` | high | isa.md 4 register map "**Restart** resets PC, the delay counter, ISR, OSR (count 16, empty), the timeout counter, the edge-armed bit and recorded level, the arm ... | pass | pass |  |
| `tests/test_57_spi_aborted_fifo_read.py` | high | isa.md 4 Host interface "For reads, `MISO` carries the word starting on the SCK falling edge after the command byte. No dummy bytes are needed."; "A read that i ... | SKIP | pass | **model**: Unsupported: raw SPI transactions are not available on this backend |
| `tests/test_58_spi_burst_increment_ports.py` | high | isa.md 4 Host interface "The address then increments, except for the streaming ports (the FIFO port at offset `0xF` of an engine block, and `RAM_DATA`), so a bu ... | SKIP | pass | **model**: Unsupported: raw SPI transactions are not available on this backend |
| `tests/test_59_reset_high_strap_reset_map.py` | high | isa.md 1 Pins; 4 register map "`PIN_OE` resets to 0, so pins 0-7 float until configured. `PIN_OUT` resets to 0, except that pins 8-14 (`uo_out[6:0]`, which are  ... | FAIL | FAIL | **model**: AssertionError: [32512, 0, 3, 20549, 5]  [line 13: assert got==[0x7F00,0,3,0x5045,4],got] / **rtl**: AssertionError: [32512, 0, 3, 20549, 5]  [line 13: assert got==[0x7F00,0,3,0x5045,4],got] |
| `tests/test_60_regs_imem_sel_isolation.py` | high | isa.md 4 register map "write only: instruction memory word `addr`, of the engines selected by `IMEM_SEL`. Reads return 0."; "[0] engine 0, [1] engine 1: the ins ... | pass | pass |  |

Triage of every FAIL/ERROR: `sealed/results/round1-on-v5-triage.md`.
