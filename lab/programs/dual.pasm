.program dual
; Same image and start clock on engines 0/1, separate output pins and FIFOs.
.side_set 1
    pull side 1
    set x, 7 side 1
bits:
    out y, 1 side 1
    mov pins, y late side 1    ; falling system clock, even with CLKDIV > 0
    jmp x--, bits side 1
.wrap_target
park: nop side 0
.wrap
