; graycode.pasm - quadrature (2-bit Gray code) encoder output, engine 0.
; Pins: SET_BASE = 8, SET_COUNT = 2 -> bit0 = A (pin 8), bit1 = B (pin 9).
; CLKDIV = 49: one tick = 50 clocks = 1 us at 50 MHz.
; The position mod 4 is held by where the PC is (blocks idle0..idle3).
; Host word: the message as 16-bit two's complement.
;   Y = sign bit (0 = forward, A leads B), X = |n| - 1 (loop count).
; Each count: jmp !y (1) + set pins [17] (18) + jmp x-- (1) = 20 ticks
; = 1000 clocks = 20 us between edges. After the last edge of a move the
; 18-tick set + jmp + the next message's parse keep the rest >= 20 us.
idle0:                  ; resting at position 0 mod 4, pins = 0
    pull block
    mov x, osr [15]      ; margin: first edge >= 15 us after the word arrives
    out y, 1             ; sign bit: 0 forward, 1 backward
    skip xneg
    jmp x--, pk0         ; positive: X = n - 1 (jumps to next either way)
pk0:
    skip !xneg
    mov x, ~x            ; negative: X = ~n = |n| - 1
step0:
    jmp !y, fwd0
    set pins, 2 [17]     ; -1 count: to position 3
    jmp x--, step3
    jmp idle3
fwd0:
    set pins, 1 [17]     ; +1 count: to position 1
    jmp x--, step1
    jmp idle1
idle1:                  ; resting at position 1 mod 4, pins = 1
    pull block
    mov x, osr [15]      ; margin: first edge >= 15 us after the word arrives
    out y, 1             ; sign bit: 0 forward, 1 backward
    skip xneg
    jmp x--, pk1         ; positive: X = n - 1 (jumps to next either way)
pk1:
    skip !xneg
    mov x, ~x            ; negative: X = ~n = |n| - 1
step1:
    jmp !y, fwd1
    set pins, 0 [17]     ; -1 count: to position 0
    jmp x--, step0
    jmp idle0
fwd1:
    set pins, 3 [17]     ; +1 count: to position 2
    jmp x--, step2
    jmp idle2
idle2:                  ; resting at position 2 mod 4, pins = 3
    pull block
    mov x, osr [15]      ; margin: first edge >= 15 us after the word arrives
    out y, 1             ; sign bit: 0 forward, 1 backward
    skip xneg
    jmp x--, pk2         ; positive: X = n - 1 (jumps to next either way)
pk2:
    skip !xneg
    mov x, ~x            ; negative: X = ~n = |n| - 1
step2:
    jmp !y, fwd2
    set pins, 1 [17]     ; -1 count: to position 1
    jmp x--, step1
    jmp idle1
fwd2:
    set pins, 2 [17]     ; +1 count: to position 3
    jmp x--, step3
    jmp idle3
idle3:                  ; resting at position 3 mod 4, pins = 2
    pull block
    mov x, osr [15]      ; margin: first edge >= 15 us after the word arrives
    out y, 1             ; sign bit: 0 forward, 1 backward
    skip xneg
    jmp x--, pk3         ; positive: X = n - 1 (jumps to next either way)
pk3:
    skip !xneg
    mov x, ~x            ; negative: X = ~n = |n| - 1
step3:
    jmp !y, fwd3
    set pins, 3 [17]     ; -1 count: to position 2
    jmp x--, step2
    jmp idle2
fwd3:
    set pins, 0 [17]     ; +1 count: to position 0
    jmp x--, step0
    jmp idle0
