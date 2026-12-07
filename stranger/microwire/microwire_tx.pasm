.program microwire_tx
; Microwire controller (sending side), MSB first.
; Pins: CS = SET_BASE (active high), SK = SIDE_BASE, SI = OUT_BASE = SET_BASE + 2.
; Config: set_count = 3 (CS, SK, SI), out_count = 1, autopull, pull_thresh 16,
; shift left (MSB first).
; Host per packet: one word N-1 (N = data bits after the start bit), then
; ceil(N/16) words of data, left-aligned (first bit in bit 15).
; SK period = 2 * (1 + HALF) ticks; SI changes only while SK is low, and CS
; rises and falls only while SK is low.
.define HALF 3
.side_set 1
.wrap_target
    pull            side 0          ; new packet: count word (discards any leftover bits)
    out x, 16       side 0          ; X = N - 1
    set pins, 5     side 0 [HALF]   ; CS high, SI = 1 (start bit), SK low
    nop             side 1 [HALF]   ; SK high: start bit clocked
bitloop:
    out pins, 1     side 0 [HALF]   ; SK low, SI = next data bit (autopull)
    jmp x--, bitloop side 1 [HALF]  ; SK high: device samples SI
    nop             side 0 [HALF]   ; SK low before CS falls
    set pins, 0     side 0 [HALF]   ; CS low, SI low: end of packet
.wrap
