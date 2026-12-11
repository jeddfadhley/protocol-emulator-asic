; PWM fan-control transmitter (4-wire PC fan PWM input), engine 0, CLKDIV 0.
; Pin: SET_BASE = 8 (uo_out[0]), SET_COUNT = 1.
; Period = 100 units of 20 clocks = 2000 clocks = 25.000 kHz at 50 MHz.
; High = d units = 20*d clocks, low = (100-d) units, exact to the clock.
;
; Host word per message: (d << 8) | n, MSB-first OUT.
; Registers: ISR = d, CRC = periods left after the current one,
;            Y = ~100 (constant), X = loop counter.
;
; Timing of every path is counted in the comments (1 tick = 1 clock).

init:
    set x, 25
    mov isr, x              ; ISR = 25, count 0
    in null, 2              ; ISR = 100
    mov y, ~isr             ; Y = ~100 = 0xFF9B
    mov crc, null           ; no periods left: the first rise goes to newmsg
    set pins, 0             ; line low
idle:
    skip txdata             ; wait (line low) until the first message is queued
    jmp idle
    ; falls into period with CRC = 0: rise, then pull the message

; ---- high phase: rising edge at t = 0, falling edge at t = 20*d ----
period:
    set pins, 1             ; t=0  RISE (1)
    mov x, crc              ; (1)
    jmp !x, newmsg          ; (1)  last period of the message was just sent
    jmp x--, dec            ; (1)  X = left - 1
dec:
    mov crc, x              ; (1)
    mov x, isr              ; (1)  X = d
    jmp x--, hl      [12]   ; (13) X = d - 1      -> prefix 1+1+1+1+1+1+13 = 19
hl:
    jmp !x, fall            ; (1)  exit after d-1 full units: t = 19 + 20(d-1) + 1 = 20d
    jmp x--, hl      [18]   ; (19) one unit = 20 clocks

newmsg:                     ; reached at t=3 (set, mov, jmp !x)
    pull block              ; (1)  stalls here, line high, after the last message
    out isr, 8              ; (1)  ISR = d
    out x, 8                ; (1)  X = n
    jmp x--, n2             ; (1)  X = n - 1
n2:
    mov crc, x              ; (1)
    mov x, isr              ; (1)  X = d
    jmp x--, hl      [9]    ; (10) X = d - 1      -> prefix 3+1+1+1+1+1+1+10 = 19

; ---- low phase: falling edge at t = 0, next rise at t = 20*(100-d) ----
fall:
    set pins, 0      [15]   ; (16) FALL
    mov x, ~isr             ; (1)  X = ~d
    jmp x--, lchk           ; (1)  X = ~d - 1 = ~(d+1)  (never 0) -> prefix 18
lchk:
    jmp x!=y, lbody         ; (1)  X == ~100 after 99-d units: exit
    jmp period              ; (1)  -> RISE at 18 + 20(99-d) + 1 + 1 = 20(100-d)
lbody:
    jmp x--, lchk    [18]   ; (19) one unit = 20 clocks (X never 0 here)
