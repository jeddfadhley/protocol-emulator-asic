; SEESAW pulser (engine 1): pulses, gaps and the end gap. 1 tick = 1 clock.
; Pins: OUT_BASE 0, OUT_COUNT 2. Y = 1 (A) or ~1 (B) in its low two bits.
; Token flags: see framer.pasm.
.program seesaw_pulser
    set x, 2
    mov isr, x          ; constant 2
idle:
    set y, 1            ; every message starts on A
.wrap_target
    wait 1 flag 2       ; idle: first token. In a message: last clock of the gap
    mov pins, y         ; t = 0: pulse starts
    mov y, ~y           ; the other wire next
    set x, 0            ; X = symbol
    skip !flag 0
    set x, 1
    skip !flag 1
    mov x, x + isr
    skip !flag 4
    jmp last
    set flag, 3  [30]   ; t = 9: token read
    mov pins, null [31] ; t = 40: gap starts
    nop [25]            ; 32 + 26 + jmp + wait = 60 (symbol 0)
gap:
    jmp x--, more
.wrap
more:                   ; +75 clocks per symbol step: 1 + 32 + 32 + 10
    nop [31]
    nop [31]
    jmp gap [9]
last:
    clr flag, 4 [30]    ; t = 9
    mov pins, null      ; t = 40: the end gap starts
    set x, 31
eloop:                  ; 32 * 80 = 2560 clocks
    nop [31]
    nop [31]
    jmp x--, eloop [15]
    set flag, 3         ; the framer may start the next message
    jmp idle
