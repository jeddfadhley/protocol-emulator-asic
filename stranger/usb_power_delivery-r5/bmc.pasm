; USB PD BMC transmitter, engine 1: the line engine. CC = pin 8 (uo_out[0]).
; CLKDIV 0 (one tick = one 20 ns clock). OUT_BASE = SET_BASE = 8, counts 1.
; One bit cell = 166 ticks (3.32 us, 301.2 kbit/s), halves of 83 + 83.
; Every cell starts 166 ticks after the previous one as long as engine 0
; has the next bit ready (it has ~150 ticks after flag 3 to do so).
;   flag 0: send 0      flag 1: send 1      flag 2 + flag 0: end of frame
;   flag 3: bit taken (set once the token flags are cleared)
; X bit 0 = the line level.
.program pd_bmc
    set pins, 0
    set x, 0
cell:
    wake flag 1                ; t-1
    wait 1 flag 0              ; t     (a 0 clears flag 0 here)
    mov x, ~x                  ; t+1
    mov pins, x                ; t+2   EDGE: start of the bit cell
    skip !flag 2               ; t+3
    jmp endf                   ; t+4
    skip flag 1                ; t+5
    jmp zero                   ; t+6
one:
    clr flag, 1                 ; t+7
    set flag, 3 [31]            ; t+8  .. t+39
    nop [31]                   ; t+40 .. t+71
    nop [11]                   ; t+72 .. t+83
    mov x, ~x                  ; t+84
    mov pins, x                ; t+85  EDGE: middle of a 1 (83 ticks after the start)
    nop [31]                   ; t+86 .. t+117
    nop [31]                   ; t+118 .. t+149
    jmp cell [14]              ; t+150 .. t+164; wake at t+165, wait at t+166
zero:
    set flag, 3 [31]            ; t+7  .. t+38
    nop [31]                   ; t+39 .. t+70
    nop [31]                   ; t+71 .. t+102
    nop [31]                   ; t+103 .. t+134
    jmp cell [29]              ; t+135 .. t+164
endf:                          ; the edge at t+2 was the trailing edge
    clr flag, 2 [31]            ; t+5  .. t+36
    nop [31]                   ; t+37 .. t+68
    nop [31]                   ; t+69 .. t+100
    nop [31]                   ; t+101 .. t+132
    nop [31]                   ; t+133 .. t+164
    nop [2]                    ; t+165 .. t+167
    set pins, 0                ; t+168: low again, 1 UI after the trailing edge
    set x, 0
    set y, 31                  ; inter-frame gap: 32 x 64 ticks more
gap:
    nop [31]
    jmp y--, gap [31]
    set flag, 3                 ; let engine 0 start the next frame
    jmp cell
