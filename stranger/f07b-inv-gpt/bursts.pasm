.program bursts
; Engine 1. X = number of edges in this burst minus one. CRC holds 1.
; Flag 4 strobes a digit (6:5), or a frame boundary (7, with 5 = reject).
.trap long_idle
start:
    wait 1 flag 0 timeout
    skip !flag 2
    jmp drop
    skip !flag 1
    jmp wrong_wire
new_a:
    set x, 0
a:
    wait 1 flag 0
    skip !flag 2
    jmp drop
    skip !flag 3
    jmp incomplete
    skip !flag 1
    jmp to_b
    mov x, x + crc
    set y, 6
    skip x<y
    jmp malformed
    jmp a

new_b:
    set x, 0
b:
    wait 1 flag 0
    skip !flag 2
    jmp drop
    skip !flag 3
    jmp incomplete
    skip flag 1
    jmp to_a
    mov x, x + crc
    set y, 4                ; D must be even, first end can only be A
    skip x<y
    jmp malformed
    jmp b

to_b:
    set y, 4
    skip x<y
    jmp last_b
to_a:
    clr flag, 7
    clr flag, 5
    skip !xodd
    set flag, 5
    clr flag, 6
    set y, 2
    skip x<y
    set flag, 6
    set flag, 4
    skip flag 1
    jmp new_a
    jmp new_b

last_b:
    ljmp tail_start
wrong_wire:
    set y, 4
    ljmp drain
malformed:
    set y, 6
    ljmp drain
drop:
    ljmp discard
incomplete:
    ; B cannot reach 5 here. An A with 5 or 6 is missing its partner.
    set y, 4
    skip x<y
    jmp no_second
    set y, 5
    ljmp report
no_second:
    set y, 6
    ljmp report

tail_start:
    set x, 0
tail:
    wait 1 flag 0
    skip !flag 2
    jmp discard
    skip !flag 3
    jmp verify
    skip flag 1
    jmp extra
    mov x, x + crc
    set y, 6
    skip x<y
    jmp extra
    jmp tail
extra:
    set y, 6
drain:
    wait 1 flag 0
    skip flag 3
    jmp drain
report:
    mov isr, y
    push noblock
    jmp reject

; Engine 0 already logged the fault. Ignore edges through EOF.
discard_more:
    wait 1 flag 0
discard:
    skip flag 3
    jmp discard_more
    jmp reject

short_tail:
    set y, 6
    jmp report
verify:
    set y, 4
    skip x>=y
    jmp short_tail
    clr flag, 5
    jmp boundary
reject:
    set flag, 5
boundary:
    set flag, 7
    set flag, 4
    ljmp start

; Release the gap check once elapsed time is well above 500.
; The event flag latches a first edge even during the trap.
long_idle:
    clr flag, 3
    ljmp start
