.program sle44xx
; IN_BASE = I/O (10), JMP_PIN = CLK (9), shift right, autopush at 16.
.define CLK 9

.wrap_target
search:
    wait 0 edge 0       ; falling I/O, including possible card data
    skip pin            ; only START falls with CLK still high
    jmp search

    set x, 23
bitloop:
    wait 0 gpio CLK     ; leave the START or preceding bit's high phase
    wait 1 gpio CLK
    in pins, 1          ; first push after 16 bits: address | control
    jmp x--, bitloop
    in null, 8          ; second push: zero high byte, data low byte

    wait 0 gpio CLK
    wait 1 gpio CLK     ; STOP clock
    wait 1 pin 0        ; I/O released high, ready for next falling edge
.wrap
