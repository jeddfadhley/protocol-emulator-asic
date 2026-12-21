.program turn
; One tick = 2 clocks. A step is 25 ticks.
start:
    wait 1 flag 2
    set x, 31
idle:
    jmp x--, idle [24]       ; 32 us
    set pins, 2 [24]         ; (A,B) = (0,1)
    set pins, 0 [24]
    set pins, 1 [24]
    set pins, 3 [14]

; Each command takes ten ticks before the pin write. The next
; command can be queued as soon as the direction has been latched.
step:
    wait 1 flag 1
    jmp pin, park
    mov osr, pins
    out null, 2
    out x, 1                 ; pin 2 = forward
    mov isr, pins
    mov osr, ~pins
    out null, 1
    in osr, 1                ; forward (A',B') = (~B,A)
    jmp !x, reverse
    mov pins, isr [13]
    jmp step
reverse:
    mov pins, ~isr [13]      ; reverse (A',B') = (B,~A)
    jmp step

park:
    set y, 3
check:
    mov osr, pins
    out x, 2
    jmp x!=y, advance
    jmp start
advance:
    mov isr, pins
    mov osr, ~pins
    out null, 1
    in osr, 1
    mov pins, isr [16]
    jmp check
