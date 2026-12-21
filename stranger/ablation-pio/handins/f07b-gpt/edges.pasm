.program edges
; X = last AB sample. uio[7:6] = inverted sample before that.
; uio[5:3] = toggles minus one. The other engines see the same pads.
start:
    wait 1 gpio 8
    set x, 1
    set pins, 24
.wrap_target
    mov osr, null
poll:
    mov isr, null
    in pins, 2
    mov y, isr
    jmp x!=y, edge
    out null, 1
    jmp !osre, poll [4]  ; 16 probes, 10 clocks apart

; Silence. Check both pins low and high two bits of final digit = 10
; (5 or 6 toggles). Report 6 for an error and 7 for a clean stop.
    jmp !x, check
bad:
    set pins, 6 [2]
    jmp report
check:
    mov osr, pins
    out null, 2
    out y, 2
    set x, 2
    jmp x!=y, bad
    set pins, 7 [2]
report:
    set flag, 0
    jmp start

edge:
    mov isr, x
    mov osr, ~pins
    out x, 2
    jmp x!=y, turn
    out x, 3             ; complemented digit, so decrement adds a toggle
    jmp x--, update
turn:
    set flag, 0 [14]     ; keep the finished digit stable for the packer
    set x, 7
update:
    in x, 3
    mov pins, ~isr
    mov x, y
.wrap
