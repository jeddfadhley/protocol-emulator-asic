; Engine 2. One tick = 16 clocks, one unit = 8 ticks.
.program wires
.wrap_target
    wait 1 flag 1 [31]      ; together with the delay on flag 3, guard idle
    set pins, 2 [31]
    set pins, 0 [31]
    set pins, 1 [31]
    set pins, 3 [31]
    nop [7]                 ; 32 + 8 + 8 ticks to first lead
cell:
    ; Both paths take 8 ticks from here to the lead. Pins are EOF,w,d1,d0.
    mov osr, pins
    out x, 2                ; d = lag in units minus one
    out y, 1                ; w = lead wire
    mov osr, ~pins          ; save complementary delay and active-low EOF
    set flag, 2             ; feeder may build next cell now
    jmp pin, fall           ; A high means both edges will be falling
    mov isr, ~null          ; rising pair ends at 11
    jmp !y, one
two:
    set pins, 2 [5]         ; lead leaves BA = 10
    jmp lag
fall:
    mov isr, null           ; falling pair ends at 00
    jmp !y, two
one:
    set pins, 1 [6]         ; lead leaves BA = 01
lag:
    jmp !x, done            ; 7 ticks before this loop, then 8*d + 1
    jmp x--, lag [6]
done:
    mov pins, isr [1]       ; lag edge
    out y, 2                ; 3 - d
    out null, 1
    out x, 1                ; 0 for EOF
tail:
    jmp !y, test
    jmp y--, tail [6]
test:
    ; Only test EOF after a rising cell, guaranteeing even cell count.
    jmp pin, high
    jmp cell
high:
    jmp x--, cell
    set flag, 3 [31]
.wrap
