.program measure
; uio[4:0] = 16 - length, or 16 for idle. Flag 1 strobes it.
    set pins, 16
    set pindirs, 31
.wrap_target
    wait 1 flag 0           ; t + 13 for a flip seen on DATA at t
    set x, 8 [1]
    jmp pin, high [21]      ; +16, next instruction at +38

low:
    jmp pin, bad [2]        ; +5n-2: must still be low
    jmp pin, symbol         ; +5n+1: high means a legal transition
    jmp x--, low
    set y, 27 [3]           ; +83
low_gap:
    jmp pin, bad            ; +87, +93, ..., +249
    jmp y--, low_gap [4]
    jmp idle
high:
    jmp pin, check [2]
    jmp bad
check:
    jmp pin, longer
    jmp symbol
longer:
    jmp x--, high
    set y, 27 [3]
high_gap:
    jmp pin, still
    jmp bad
still:
    jmp y--, high_gap [4]
    nop
idle:
    ; At +256, X has wrapped to 0xffff. A queued zero means
    ; the capture ended before the idle interval was complete.
    pull noblock
    mov x, osr
    jmp !x, bad
    set pins, 16 [1]
    jmp send
bad:
    set flag, 7
    jmp bad
symbol:
    mov pins, x [2]
send:
    set flag, 1
.wrap
