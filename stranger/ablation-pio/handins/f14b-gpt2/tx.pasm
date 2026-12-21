.program seesaw
; One tick = 5 clocks. SET drives A/B, MOV uses the loopback byte bus.
.wrap_target
    pull
    mov y, osr
    mov pins, y
    set flag, 0             ; length ready for check engine
    set x, 19
idle:
    jmp x--, idle [31]      ; 3200 clocks of idle, also allows FIFO prefill

next_byte:
    jmp !y, check
    pull
    mov pins, osr
    set flag, 1             ; data ready for check engine
align:
    out null, 8             ; discard upper half, send MS pair first
pair:
    set pins, 1 [7]
    set pins, 0 [9]
    out x, 2
gap_ab:
    jmp x--, add_ab

    set pins, 2 [7]
    set pins, 0 [1]
    out x, 2
gap_ba:
    jmp x--, add_ba
    jmp !osre, more         ; two symbols left in this byte
    jmp !y, last            ; just sent the check byte
    jmp y--, next_byte
last:
    nop [5]
    set pins, 1 [7]
    set pins, 0
.wrap

check:
    mov osr, pins           ; check in low byte, like a pulled byte
    jmp align [1]
more:
    jmp pair [6]
add_ab:
    jmp gap_ab [13]         ; return and test again in 15 ticks total
add_ba:
    jmp gap_ba [13]
