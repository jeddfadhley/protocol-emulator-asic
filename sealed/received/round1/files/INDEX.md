# Independent PEMU v4 tests — round 1

All tests are derived from the supplied sealed specification. No chip implementation or existing project tests were accessed.

| File | Area | Claim | Spec section | Confidence | What a failure would mean |
|---|---|---|---|---|---|
| test_01_tick_max_delay_divider.py | tick | Delay 31 at CLKDIV=6 consumes exactly 224 clocks. | 2.1 | high | Divider off by one, maximum delay misdecoded, or an extra tick at wrap. |
| test_02_tick_time_before_increment.py | tick | TIME reads the pre-increment tick counter, including delay ticks. | 2.1 | high | TIME sampled after increment or not incremented on delay ticks. |
| test_03_tick_wrap_nonzero_bottom.py | tick | Nonzero WRAP_BOTTOM repeats without an extra tick. | 2.1 | high | Nonzero wrap bottom ignored or extra wrap cycle inserted. |
| test_04_jmp_origin_relative.py | jmp | Relocated jump targets are relative to ORIGIN. | 2.1 | high | ORIGIN treated as absolute jump base incorrectly. |
| test_05_jmp_both_opcode_ranges.py | jmp | Both JMP opcodes address the full six-bit relative PC. | 3 | high | High JMP opcode not decoded as bit 5, or low JMP fails. |
| test_06_jmp_pc_rollover.py | jmp | Fall-through from PC 63 wraps to PC 0 modulo 64. | 2.1 | high | PC rollover or STATUS high PC bit incorrectly implemented. |
| test_07_jmp_mov_out_pc.py | jmp | MOV PC and OUT PC select low six bits, including targets above 31. | 3 | high | Computed jump truncates to five bits, misdecodes destination or extracts wrong OSR bits. |
| test_08_jmp_decrement_on_zero.py | jmp | JMP X-- and Y-- decrement even when their branch is not taken. | 3 JMP conditions | high | Zero-counter branch decrements omitted or tests post-decrement value. |
| test_09_sideset_split_delay_priority.py | sideset | Three side-set bits leave two delay bits and override overlapping SET. | 3; 2.1 | high | Side-count field split or overlapping-write precedence wrong. |
| test_10_sideset_reassert_stalled.py | sideset | Side-set is reasserted on every stalled WAIT evaluation. | 2.1 | high | Stalled instruction does not reapply side-set. |
| test_11_sideset_not_during_delay.py | sideset | Side-set must not reassert during delay ticks. | 2.1 | medium (assumes simultaneous divider-zero restart gives aligned first ticks; both engines share the clock and restart pulse) | Delay ticks write side-set, or engine start phases differ. |
| test_12_sideset_direction_priority.py | sideset | SIDE_PINDIR overrides an instruction direction write. | 1; 3 Pin writes | high | Side-set direction selected incorrectly or instruction direction wins. |
| test_13_wait_absolute_relative_gpio.py | wait | GPIO WAIT uses an absolute pin whereas PIN WAIT adds IN_BASE. | 3 WAIT sources | high | GPIO index treated as relative, PIN index treated as absolute, or WAIT polarity wrong. |
| test_14_wait_flag_clear_polarity.py | wait | WAIT flag clears a set flag only for polarity 1. | 3 WAIT sources | high | Flag polarity 0/1 auto-clear or flag index wrong. |
| test_15_wait_any_edge_arms_current_level.py | wait | Any-edge WAIT ignores a transition that occurred before first evaluation. | 3 WAIT sources | high | Any-edge WAIT reuses old arm state or triggers on its first sample. |
| test_16_wait_edge_requires_opposite.py | wait | Rising-edge WAIT must see low during the current WAIT before high completes it. | 3 WAIT sources | high | Rising edge wait treats already-high as a new edge. |
| test_17_wait_input_synchronizer.py | wait | A normal input transition is delayed by the two-flop synchronizer. | 1; API.md 5 | low (synchronizer update vs engine sampling convention is not explicitly fixed) | Synchronizer/sample-edge convention differs; may be spec interpretation rather than hardware bug. |
| test_18_trap_timeout_plus_one_no_delay.py | trap | Timeout trap fires on evaluation TIMEOUT+1 and ignores WAIT delay. | 2.2 | high | Timeout off by one, trap delay incorrectly applied, or sticky bit not set. |
| test_19_trap_zero_timeout_condition_first.py | trap | TIMEOUT=0 traps on the first false evaluation, not on a true WAIT. | 2.2 | high | Timeout is tested before a satisfied condition or fires on the wrong tick. |
| test_20_trap_counter_cleared_after_success.py | trap | A completed WAIT clears the stall counter before the next WAIT. | 2.2 | high | Stall counter not reset on successful WAIT completion. |
| test_21_trap_sticky_w1c.py | trap | TIMED_OUT persists after successful instructions and clears only on its W1C bit. | 2.2; 4 register map | high | Sticky timeout lost or W1C bits incorrectly decoded. |
| test_22_skip_numeric_conditions.py | skip | Numeric SKIP conditions and their negations use unsigned comparison and individual bits. | 2.5 Conditions | high | Comparison signedness, bit test or condition inversion incorrect. |
| test_23_skip_flag_conditions_0_to_3.py | skip | SKIP selects flags 0–3 and negates them without clearing any flag. | 2.5 Conditions | high | Flag selector/negation wrong or flag read consumes state. |
| test_24_skip_flag_conditions_4_to_7.py | skip | SKIP selects flags 4–7 and negates them without clearing any flag. | 2.5 Conditions | high | Upper flag selector/negation wrong or flag read consumes state. |
| test_25_skip_io_conditions.py | skip | SKIP tests TX availability, RX fullness, absolute pin and OSR empty threshold. | 2.5 Conditions | high | FIFO, pin or OSR condition semantics/inversion incorrect. |
| test_26_skip_cancelled_wait_keeps_timing.py | skip | A cancelled WAIT cannot stall or trap but keeps delay and side-set. | 2.5 | high | Annulled WAIT still stalls/traps, loses side-set or changes delay. |
| test_27_skip_jmp_equal_path_time.py | skip | A skipped JMP and executed JMP take the same ticks to the next instruction. | 2.5 | high | SKIP changes branch path timing, or cancels incorrect instruction. |
| test_28_wake_wait_own_condition_first.py | wake | WAIT flag auto-clear wins when both its own and WAKE conditions hold. | 2.5 | high | WAKE overrides satisfied WAIT and prevents flag auto-clear. |
| test_29_wake_persists_then_drops.py | wake | WAKE persists on stalled WAIT and is dropped on completion. | 2.5 | high | WAKE lost while stalled or leaks into following WAIT. |
| test_30_wake_trap_drops_wake.py | wake | Timeout drops the armed WAKE condition before entering the handler. | 2.5 | high | WAKE not cleared on trap. |
| test_31_dma_rx_channel_priority.py | dma | When both RX channels become eligible together, channel 0 transfers before channel 1. | 3a | medium (shared restart aligns both pushes) | DMA arbitration order differs, both channels transfer together, or first ticks are not aligned. |
| test_32_wake_timeout_zero_wake.py | wake | A true WAKE condition completes a WAIT rather than taking its zero-timeout trap. | 2.5; 2.2 | high | Zero timeout wins over a satisfied wake condition. |
| test_33_add_modulo_and_time.py | add | MOV add wraps modulo 65536 and supports the timestamp subtraction idiom. | 2.5 | high | MOV add arithmetic or TIME-based subtraction is incorrect. |
| test_34_shift_input_directions.py | shift | IN uses low source bits and inserts at the selected end of the ISR. | 2.4; 3 Sources | high | IN right shift, source bit selection or placement incorrect. |
| test_35_shift_out_msb_lsb.py | shift | Default OUT extracts most significant bits, shifting OSR left. | 2.4 | high | Default OUT MSB extraction or OSR shift incorrect. |
| test_36_shift_out_isr_count.py | shift | OUT ISR sets the ISR count to n rather than adding to the old count. | 3 OUT destinations | high | OUT ISR count is accumulated, otherwise mis-set, or PUSH IFFULL miscompares the threshold. |
| test_37_shift_mov_isr_clears_count.py | shift | MOV ISR resets count without clearing the written value. | 3 MOV destinations | high | MOV ISR does not reset count or changes the assigned value. |
| test_38_shift_mov_osr_count_and_cond_pull.py | shift | MOV OSR resets count; PULL IFEMPTY uses the programmed count threshold. | 3 MOV destinations; 3 PUSH / PULL | high | MOV OSR count or PULL IFEMPTY comparison incorrect. |
| test_39_shift_autopush_full_atomic.py | shift | A threshold-crossing IN stalls atomically when RX FIFO is full. | 2.4 | high | Autopush changes ISR while stalled, loses/repeats the threshold bit, or reorders RX. |
| test_40_shift_autopull_empty_atomic.py | shift | Autopull with threshold zero waits at the empty OSR and resumes the same OUT. | 2.4 | high | Autopull emptiness threshold, stall retry or shift order wrong. |
| test_41_shift_autopush_zero_threshold.py | shift | Autopush threshold zero means 16, not zero. | 2.4 | high | Zero threshold interpreted as zero or 16-bit IN count wrong. |
| test_42_shift_nonblocking_pull_x.py | shift | Nonblocking PULL from empty TX uses X and clears the OSR count. | 3 PUSH / PULL | high | Empty nonblocking pull fails to copy X or reset count. |
| test_43_fifo_nonblocking_push_drop.py | fifo | Nonblocking PUSH into full RX drops the new word, clears ISR and sets overflow. | 3 PUSH / PULL | high | Overflow replaces queued data, loses sticky overflow or fails to clear ISR. |
| test_44_fifo_tx_full_drop_order.py | fifo | TX FIFO has depth four, drops fifth host write and sets TX_OVERFLOW. | 4 engine register map | high | TX depth, overflow reporting or FIFO order incorrect. |
| test_45_fifo_flush_both_levels.py | fifo | FLUSH empties both FIFOs, including when engine is disabled. | 4 register map | high | Flush pulse fails to clear either FIFO. |
| test_46_ram_stream_wrap.py | ram | RAM_DATA streams across the 127-to-0 address boundary. | 3a | high | RAM port addressing, wrap or streaming semantics incorrect. |
| test_47_dma_tx_stream_no_stall.py | dma | TX DMA sustains one word every 16 clocks, without stalls, across RAM wrap. | 3a | high | DMA TX stalls at specified rate, misorders data or fails terminal count/address update. |
| test_48_dma_rx_ring_wrap.py | dma | RX DMA ring count 255 does not decrement and its address wraps. | 3a | high | Ring count decrements, address fails to wrap or RX data corrupts. |
| test_49_crc_in_one_bit_only.py | crc | CRC_IN advances the left-justified LFSR only for completed one-bit IN instructions. | 2.3 | high | CRC input bit gate, feedback recurrence or left-justified width incorrect. |
| test_50_crc_out_one_bit_only.py | crc | CRC_OUT feeds the actual shifted-out bit and ignores multi-bit OUT. | 2.3; 2.4 | high | CRC output bit gate, bit selection or feedback recurrence incorrect. |
| test_51_pins_wrapped_set_count_saturation.py | pins | SET_COUNT 6 and 7 act as five, with pin indices wrapping at 16. | 3 Pin writes; 4 register map | high | SET count saturation or modulo pin mapping wrong. |
| test_52_late_half_clock_and_clear.py | late | Late MOV changes the pad on the falling edge, and a normal value write clears the late flag. | 1 Half-clock timing | high | Pad transition not late or ordinary host write fails to clear late flag. |
| test_53_diff_mirror_value_direction_late.py | diff | DIFF overrides other writes to the paired pin, copies direction, and copies the late flag. | 1 Differential pairs; Half-clock timing | high | Differential value/direction/late mirror or precedence incorrect. |
| test_54_loopback_no_sync_and_released_pins.py | loopback | Loopback reads released bidirectional pins high and internal outputs immediately, even for late writes. | 1 Loopback mode; Half-clock timing | high | Loopback reads external pads, uses synchronizer, or ignores output enable. |
| test_55_flags_engine_priority_shared.py | flags | Conflicting same-tick engine flag writes resolve engine 0 then engine 1. | 3 Event flags | medium (assumes common restart pulse aligns divider-zero evaluations) | Same-clock flag precedence differs or engine tick phases are not aligned. |
| test_56_restart_preserve_and_reset.py | restart | Disabled-engine RESTART resets the execution state and preserves scratch registers, CRC, configuration, and DMA. | 4 register map | high | Restart fails to clear execution state or clobbers preserved state/DMA configuration. |
| test_57_spi_aborted_fifo_read.py | spi | A partial SPI FIFO read must not pop a word; a full read begins immediately after command. | 4 Host interface | high | Partial FIFO read consumes data, first word is shifted, or empty FIFO returns stale data. |
| test_58_spi_burst_increment_ports.py | spi | SPI bursts increment ordinary register addresses but keep RAM_DATA streaming. | 4 Host interface | high | Ordinary burst address increment or streaming exception incorrect. |
| test_59_reset_high_strap_reset_map.py | reset | High reset strap initializes dedicated output values high and OE disabled. | 1 Pins; 4 register map | high | Reset strap, OE reset, identity register or IMEM_SEL reset mismatch. |
| test_60_regs_imem_sel_isolation.py | regs | IMEM_SEL isolates engine instruction memories and IMEM reads return zero. | 4 register map | high | IMEM selection not isolated or IMEM read leaks instruction data. |
