; Sony SIRC transmitter (demodulated envelope, active low) on pin 8.
; CLKDIV = 2999: one tick = 3000 clocks = 60 us at 50 MHz, so T = 600 us = 10 ticks.
; Config: SET_BASE = 8, SET_COUNT = 1, OUT_RIGHT (LSB first), no autopull.
; Host pushes per message, one field per word: bits (12/15/20), command,
; address, [extended]. The firmware decides the field widths from `bits`.
; Storage while sending: CRC = address bit count - 1, ISR = bits
; (CRC_IN/CRC_OUT off and no autopush, so both are plain registers).
;
; Tick counts in the comments run from the last pin change. Every bit is
; mark (10 or 20 ticks) then space (10 ticks); every path through a space
; is exactly 10 ticks.

.program sirc_tx
.wrap_target
idle:
    pull block              ; bits word (line high, idle)
    mov x, osr              ; X = bits
    mov isr, x              ; keep bits in ISR
    set y, 15
    skip x==y               ; bits == 15: keep X = 15
    set x, 4                ; 12/20-bit frame: address has 5 bits
    skip x!=y               ; X still 15 -> 8-bit address
    set x, 7
    mov crc, x              ; CRC = address bits - 1 (4 or 7)
    pull block   [9]        ; command word (the delay is margin for the host's later words)
    set y, 6                ; command: 7 bits

; ---- start burst: mark 40 ticks (2.4 ms), space 10 ticks (0.6 ms) ----
    set pins, 0  [19]       ; 20
    nop          [19]       ; 40
    set pins, 1  [8]        ; 9
    jmp c_mark              ; 10

; ---- command field: Y = 6, OSR = command ----
c_head:
    nop          [7]        ; space 3..10 (loop path)
c_mark:
    set pins, 0  [7]        ; mark 8
    out x, 1                ; 9
    jmp !x, c_sp            ; 10: a 0 ends here (0.6 ms)
    nop          [9]        ; 20: a 1 ends here (1.2 ms)
c_sp:
    set pins, 1             ; space 1
    jmp y--, c_head         ; 2
    mov y, crc              ; 3  (exit) address bits - 1
    pull block              ; 4  address word
    jmp a_mark   [5]        ; 10

; ---- address field: Y = 4 or 7, OSR = address ----
a_head:
    nop          [7]        ; 3..10
a_mark:
    set pins, 0  [7]
    out x, 1
    jmp !x, a_sp
    nop          [9]
a_sp:
    set pins, 1             ; space 1
    jmp y--, a_head         ; 2
    mov x, isr              ; 3  (exit) X = bits
    set y, 20               ; 4
    jmp x!=y, done          ; 5  not 20-bit: frame over, line stays high
    pull block              ; 6  extended word
    set y, 7                ; 7  extended: 8 bits
    jmp e_mark   [2]        ; 10

; ---- extended field (20-bit frames): Y = 7, OSR = extended ----
e_head:
    nop          [7]
e_mark:
    set pins, 0  [7]
    out x, 1
    jmp !x, e_sp
    nop          [9]
e_sp:
    set pins, 1
    jmp y--, e_head

; ---- gap: 25 x 20 = 500 ticks (30 ms) high, so frames start >= 46.8 ms apart ----
done:
    set y, 24
gap:
    jmp y--, gap [19]
.wrap
