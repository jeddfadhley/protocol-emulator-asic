.program spi
.side_set 2                    ; bit 0 = frame, bit 1 = SCK
    pull side 1
    set x, 7 side 1
bits:
    out pins, 1 side 1 [1]     ; data settles for two ticks
    jmp x--, bits side 3 [1]   ; rising SCK samples MOSI
    nop side 1                 ; final falling SCK
.wrap_target
park: nop side 0
.wrap
