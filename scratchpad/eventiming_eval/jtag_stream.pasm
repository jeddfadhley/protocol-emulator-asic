.program jtag_stream
.side_set 1
.wrap_target
    out pins, 2         side 0      ; TMS, TDI (autopull: 8 cycles a word)
    nop                 side 1      ; TCK rises
    in pins, 1          side 1      ; TDO (autopush at 8)
    nop                 side 0      ; TCK falls
.wrap
