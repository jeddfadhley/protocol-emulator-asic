.program squish
    set pindirs, 1          ; DATA starts at the reset level, low
message:
    pull                    ; byte count
    mov isr, osr
    in null, 3              ; ISR = bits remaining
    pull                    ; first payload word, MSB first, autopull thereafter
    set x, 7
idle:
    jmp x--, idle [31]      ; at least 256 clocks still between messages

    mov pins, ~pins [3]     ; opening flip, then the same length as a snap
snap:
    set y, 4 [7]            ; Y = length - 8
    jmp time_symbol

.wrap_target
    mov pins, ~pins         ; t=0, end previous symbol via DATA loopback
    set x, 8
    jmp x!=y, check_low
    jmp snap                ; t=3, upper wall
check_low:
    jmp !y, snap            ; t=3, lower wall, including after last bit
    mov x, isr              ; t=4, check for more data
    jmp x--, bit
    push                    ; acknowledge completion with the zero count
    jmp message
bit:
    mov isr, x              ; t=6, save decremented count
    out x, 1
    jmp !x, shorter
    mov y, ~y               ; t=9, increment by complementing around decrement
    jmp y--, restore
restore:
    mov y, ~y
    jmp time_symbol
shorter:
    jmp y--, time_symbol [3] ; t=9, match the four clocks for increment
time_symbol:
    mov x, y [21]           ; t=13 on every symbol, including reference and snap
unit:
    jmp x--, unit [4]       ; t=35, spend 5*(Y+1) clocks, wrap to flip
.wrap
