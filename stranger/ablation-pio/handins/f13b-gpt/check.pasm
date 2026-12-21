.program check
; During acquisition X=0,Y=5 on entry selects the high pulse monitor.
; After restart the loopback decoder dispatches to 0 (bus high)
; or 1 (low). OUT gave X the next data bit, LSB first.
    jmp x--, same        ; high and 1 match, high and 0 leaves X=-1
    jmp !x, same
    jmp y--, same        ; Y = 3 - number of mismatches
error:
    set flag, 3         ; four or two mismatches
keep:
    set pins, 0
    jmp reply
same:
    jmp !osre, compare
    jmp !y, repair       ; three mismatches
    set x, 1
    jmp x!=y, valid
    jmp error
valid:
    set x, 4
    jmp x!=y, keep       ; zero or one mismatch
monitor:
    wait 1 gpio 8 [31]
    nop [4]
    jmp pin, upper [24]  ; +37
invalid:
    set flag, 4
    wait 0 gpio 8
    jmp monitor
upper:
    jmp pin, invalid     ; +62
    jmp monitor
repair:
    set pins, 1
reply:
    set flag, 2
    set y, 3
collect:
    wait 1 flag 0
    in pins, 1
    jmp y--, collect
    mov osr, isr
    set y, 3
compare:
    wait 1 flag 1
    out x, 1
    mov pc, ~pins       ; loopback, IN_BASE=15, pins 0..4 released
