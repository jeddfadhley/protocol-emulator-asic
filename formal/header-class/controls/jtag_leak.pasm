.program jtag_leak
; Failing control, wrong on purpose: jtag.pasm with one payload bit that adds a tick.
; The header take (word 0) is where jtag.pasm has it.
.side_set 1
.wrap_target
    pull                side 0
    out x, 16           side 0 [1]  ; x = n - 1; the next OUT autopulls data
cycle:
    out pins, 2         side 0      ; TMS, TDI change while TCK is low
    nop                 side 1      ; TCK rises: the TAP samples TMS and TDI
    out y, 1            side 1      ; leak: one more payload bit
    jmp !y, even        side 1
    nop                 side 1
even:
    in pins, 1          side 1      ; sample TDO (set at the last falling edge)
    jmp x--, cycle      side 0      ; TCK falls: the TAP changes TDO
    push                side 0      ; the last, partial word
.wrap
