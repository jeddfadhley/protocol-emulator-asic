.program em4100
.trap idle

; One tick = 20 clocks. After each mid-bit edge, ignore the boundary
; transition. Arm the wait for either polarity about 19,100 clocks later.
; Each delay loop runs 31 times, 30 ticks per iteration.
.wrap_target
idle:
    wait 1 pin 0
    wait 0 pin 0              ; first header 1 after idle or a stop
    set y, 7
header:
    set x, 30 [21]
header_delay:
    jmp x--, header_delay [29]
    wait any edge 0 timeout   ; a cut header traps back to idle
    jmp pin, idle             ; all eight more mid-bit edges must fall
    jmp y--, header

    clr flag, 0                ; sticky row error for this frame
    set x, 15
    mov crc, ::x              ; 0xf000 offsets eleven inverted nibbles
    mov isr, ~null            ; pad the customer byte with inverted zeros
    set y, 9                  ; rows remaining after this one

; Post-edge levels are complemented data. IN also feeds the four-bit CRC.
; Toggle Y on each logical one, including the parity bit, so that an odd
; row has bit 15 set. Unroll the nibble to keep OSR free for data.
row:
    set x, 30 [12]
delay3:
    jmp x--, delay3 [29]
    wait any edge 0 timeout
    in pins, 1
    skip pin
    mov y, ~y

    set x, 30 [20]
delay2:
    jmp x--, delay2 [29]
    wait any edge 0 timeout
    in pins, 1
    skip pin
    mov y, ~y

    set x, 30 [20]
delay1:
    jmp x--, delay1 [29]
    wait any edge 0 timeout
    in pins, 1
    skip pin
    mov y, ~y

    set x, 30 [20]
delay0:
    jmp x--, delay0 [29]
    wait any edge 0 timeout
    in pins, 1
    skip pin
    mov y, ~y

    set x, 30 [20]
delay_parity:
    jmp x--, delay_parity [29]
    wait any edge 0 timeout
    skip pin
    mov y, ~y
    mov x, y
    skip !xneg
    set flag, 0
    skip !xneg
    mov y, ~y

    set x, 8
    jmp x!=y, check_high
    mov crc, crc swap
    mov crc, ~isr             ; keep customer in CRC_X between swaps
    mov crc, crc swap
check_high:
    set x, 4
    skip x!=y
    mov osr, ~isr             ; upper 16 data bits
    jmp y--, row

    mov y, ~isr               ; lower 16 data bits
    mov isr, null

; IN four more times to XOR in the received column parity nibble.
    set x, 30 [12]
delay_col3:
    jmp x--, delay_col3 [29]
    wait any edge 0 timeout
    in pins, 1
    set x, 30 [22]
delay_col2:
    jmp x--, delay_col2 [29]
    wait any edge 0 timeout
    in pins, 1
    set x, 30 [22]
delay_col1:
    jmp x--, delay_col1 [29]
    wait any edge 0 timeout
    in pins, 1
    set x, 30 [22]
delay_col0:
    jmp x--, delay_col0 [29]
    wait any edge 0 timeout
    in pins, 1

    set x, 30 [22]
delay_stop:
    jmp x--, delay_stop [29]
    wait any edge 0 timeout
    skip pin                  ; stop 0 must rise
    jmp discard
    mov x, crc
    jmp !x, check_rows
    jmp discard
check_rows:
    skip !flag 0
    jmp discard
    mov crc, crc swap
    mov isr, crc
    push
    mov isr, osr
    push
    mov isr, y
    push
discard:
    nop
.wrap
