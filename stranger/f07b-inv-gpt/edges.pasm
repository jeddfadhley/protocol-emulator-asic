.program edges
; Engine 0. IN_BASE = A, JMP_PIN = B. Flags published on strobe 0:
; 1 = B (else A), 2 = bad timing/levels, 3 = end of frame.
; The two dispatch tables use ISR = 1:old[1:0] then 1:old:new.
.trap silence

    mov isr, x              ; X starts at 1
    in pins, 2
    ljmp initial_levels

; 4..7, indexed by the two levels (B,A)
    jmp t00
    jmp t01
    jmp t10
    jmp t11
t00:
    wake pin
    wait 1 pin 0 timeout
    in pins, 2
    jmp edge [3]
t01:
    wake pin
    wait 0 pin 0 timeout
    in pins, 2
    jmp edge [3]

; 16..31. A wait followed by no net change also means a short pulse.
    jmp double
    jmp wire_a
    jmp wire_b
    jmp double
    jmp wire_a
    jmp double
    jmp double
    jmp wire_b
    jmp wire_b
    jmp double
    jmp double
    jmp wire_a
    jmp double
    jmp wire_b
    jmp wire_a
    jmp double

t10:
    wake !pin
    wait 1 pin 0 timeout
    in pins, 2
    jmp edge [3]
t11:
    wake !pin
    wait 0 pin 0 timeout
    in pins, 2
    jmp edge [3]

edge:
    mov x, x + time         ; +6. X = interval - 18
    mov osr, isr
    skip x>=y               ; minimum is 30 within frame, 500 after EOF
    jmp early
    mov pc, isr
wire_a:
    clr flag, 1             ; +12
    jmp publish [3]
wire_b:
    set flag, 1
    jmp publish [3]
double:
    set y, 2                ; +12, both or neither changed
bad:
    mov isr, y              ; +13. A short interval logs its biased limit
    skip flag 2             ; 12 within a frame, 482 in a gap
    push noblock
    set flag, 2
publish:
    clr flag, 3             ; +17
    set flag, 0
    out x, 2                ; +19, OUT_RIGHT, keep new levels
    set y, 4
    mov x, x + y
    mov isr, x
    mov x, ~time            ; +23
    set y, 12
    mov pc, isr             ; +25, jump / wake / wait at +28
early:
    jmp bad [2]

; Page 1. Wait indefinitely for the first edge. Engine 1 clears
; flag 3 after a long silence, before the elapsed time can wrap.
idle:
    set y, 0
    mov pc, isr
    nop
    nop
    jmp i00
    jmp i01
    jmp i10
    jmp i11
i00:
    wake pin
    wait 1 pin 0
    in pins, 2
    skip flag 3
    set y, 0
    ljmp edge
i01:
    wake pin
    wait 0 pin 0
    in pins, 2
    skip flag 3
    set y, 0
    ljmp edge
i10:
    wake !pin
    wait 1 pin 0
    in pins, 2
    skip flag 3
    set y, 0
    ljmp edge
i11:
    wake !pin
    wait 0 pin 0
    in pins, 2
    skip flag 3
    set y, 0
    ljmp edge

silence:
    mov osr, x
    mov x, isr              ; history at the timeout, not the live pins
    set y, 4
    jmp x!=y, high_end
end_event:
    set flag, 3
    set flag, 0 [7]         ; allow engine 1 to sample error flag
    clr flag, 2
    mov y, crc              ; constant 500 - 18
    mov x, osr
    mov pc, isr

high_end:
    skip !flag 2
    jmp end_event
    set flag, 2
    set y, 6
    mov isr, y
    push noblock
    mov isr, x
    jmp end_event

initial_levels:
    mov x, isr
    set y, 4
    jmp x!=y, high_start
    jmp idle
high_start:
    set y, 1
    mov isr, y
    push noblock
    mov isr, x
    set flag, 2
    jmp idle
