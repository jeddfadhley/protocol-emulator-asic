.program data
    set x, 24
    mov isr, x
    in null, 5
    mov x, ~isr                 ; complement of next DMA address
    set y, 7
    mov isr, y
    in null, 5
    mov y, isr                  ; 224 free entries
    ; A already high before the gate means sample zero was held
    ; throughout startup. Only a port with a trailing write phase
    ; leaves any uncertainty in the time of that implicit first edge.
    mov crc, null
    skip !pin
    mov crc, y
    wait 1 flag 0
    skip flag 6
    mov crc, null
rise:
    wake flag 1
    wait 1 gpio 10
    in time, 16
    skip !flag 1
    jmp end_data
    jmp !y, bad
    push
    jmp x--, fall
fall:
    wake flag 1
    wait 0 gpio 10
    in time, 16
    skip !flag 1
    jmp bad
    push
    jmp x--, count
count:
    jmp y--, count2
count2:
    jmp y--, rise
bad:
    set flag, 2
    jmp bad
end_data:
    wait 1 flag 4
    set y, 9
    mput mac.pw, y
    mov x, ~x
    mput mac.wr, x
    mov y, crc
    jmp !y, handoff
    set flag, 3                 ; B has consumed A's completion flag
handoff:
    set x, 0
    mput mac.give, x
    set flag, 5
    wait 1 flag 6

    ; A gap of g ticks requires 10*f <= (g+5)/230.
    set x, 12
    mput mac.rd, x
    set x, 6
    mget y, mac.rdq
    mov y, y + x                ; (g-1)+6
    set x, 28
    mov isr, x
    set x, 6
    in x, 3                     ; 230

; RAM[0:4] holds -denL, numL, denU, -numU for bounds on 10*f.
; Use the sign of the high half of a full signed cross difference.
gap_bound:
    set x, 2
    mput mac.rd, x
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.mul, x
    set x, 3
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.mula, x
    mput mac.macc, isr
    mget x, mac.acc1
    skip !xneg
    jmp new_gap
    ljmp begin_pairs
new_gap:
    set x, 2
    mput mac.pw, x
    mput mac.wr, isr
    mov y, ~y
    set x, 1
    mov y, y + x
    mput mac.wr, y
begin_pairs:
    set x, 20
    mov isr, x
    in null, 2                     ; event list at 80
    set x, 17
    mput mac.pw, x
    mput mac.wr, isr            ; outer cursor
outer:
    set x, 17
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.rd, x
    set y, 1
    mov x, x + y
    mget y, mac.rdq
    mov isr, y
    mov y, ~y
    ljmp !y, check_interval
    mput mac.rd, x
    set y, 1
    mov x, x + y
    mov osr, x                  ; inner cursor
    mov y, ~isr
    set x, 1
    mov y, y + x
    mov crc, y                  ; -n_i
    mov crc, crc swap
    mget y, mac.rdq
    mov y, ~y
    set x, 3
    skip !flag 3
    set x, 19                   ; implicit first edge may be 0..16 later
    mov x, ~x
    mov y, y + x
    mov crc, y                  ; -t_i - 5
    mov crc, crc swap
    set x, 17
    mput mac.pw, x
    mov x, osr
    mput mac.wr, x

; Visit all j > i, with no division or rounding.
inner:
    mov x, osr
    mput mac.rd, x
    set y, 1
    mov x, x + y
    mget y, mac.rdq
    mov isr, y
    mov y, ~y
    ljmp !y, next_outer
    mput mac.rd, x
    mov y, crc
    mov y, y + isr
    mov isr, y                  ; d = n_j - n_i
    mov crc, crc swap
    mget y, mac.rdq
    mov y, y + crc              ; h - 5
    mov crc, crc swap

    ; Lower bound. Tighten when numL*d - denL*(h-5) < 0.
    set x, 0
    mput mac.rd, x
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.mul, x
    set x, 1
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.mula, x
    mput mac.macc, isr
    mget x, mac.acc1
    skip xneg
    jmp upper
    set x, 0
    mput mac.pw, x
    mov x, isr
    jmp x--, negate_d           ; d > 0
negate_d:
    mov x, ~x
    mput mac.wr, x
    mput mac.wr, y

upper:
    ; Upper bound. Tighten when denU*(h+5) - numU*d < 0.
    set x, 10
    skip !flag 3
    set x, 26                   ; h+5 uses earliest possible first edge
    mov y, y + x
    set x, 2
    mput mac.rd, x
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.mul, x
    set x, 3
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.mula, x
    mput mac.macc, isr
    mget x, mac.acc1
    skip xneg
    jmp advance
    set x, 2
    mput mac.pw, x
    mput mac.wr, isr
    mov y, ~y
    set x, 1
    mov y, y + x
    mput mac.wr, y
advance:
    set x, 2
    mov x, x + osr
    mov osr, x
    ljmp inner

next_outer:
    clr flag, 3
    ljmp outer
check_interval:
    ; denL*numU - numL*denU must remain nonnegative. Equality is OK.
    set x, 0
    mput mac.rd, x
    mget y, mac.rdq
    set x, 3
    mput mac.rd, x
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.mul, x
    set x, 1
    mput mac.rd, x
    mget y, mac.rdq
    mov y, ~y
    mov y, y + x
    set x, 2
    mput mac.rd, x
    mput mac.mula, y
    mget x, mac.rdq
    mput mac.macc, x
    mget osr, mac.acc1
    out x, 1
    ljmp !x, handoff
    ljmp bad

