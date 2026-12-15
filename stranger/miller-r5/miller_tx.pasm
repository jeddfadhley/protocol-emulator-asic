; ISO/IEC 14443 Type A PCD->PICC, 106 kbit/s, modified Miller, 100 % ASK.
; Engine 0, CLKDIV = 1: one tick = 2 clocks (40 ns at 50 MHz).
; Half bit = 118 ticks = 236 clocks (64/fc with fc = 13.5593 MHz, within
; 13.56 MHz +/- 7 kHz); bit = 236 ticks. Pause = 63 ticks = 126 clocks
; (2.52 us; t1 allows 2.07-2.99 us).
;
; Config: out_base = set_base = 8 (uo_out[0]), out_count = set_count = 1,
; OUT_RIGHT (LSB first), PULL_THRESH = 8, CRC_OUT with CRCPOLY = 0x8000
; (a 1-bit CRC = running XOR of the data bits, for the odd parity bit).
;
; Host words per frame: header n (1..256 = standard frame of n bytes, then
; n words with one byte each) or header 0 (short frame, then one word v).
;
; Registers during a frame:
;   X   the bit being sent (0/1)
;   Y   bytes still to load; 0xFFFF once E has been sent
;   OSR the current byte (count = bits used; osre after 8)
;   ISR 0xFFFE | previous bit: `mov pc, isr` goes to word 62 (prev 0) or 63
;   CRC[15] XOR of the current byte's bits so far
;   flag 0  the current byte's parity bit is still to be sent
;
; Per bit (T0 = tick of the first-half pin write):
;   T0      first half: pause iff bit 0 after a 0 (state A: pin = x),
;           nothing after a 1 (state B)
;   T0+63   pin high
;   T0+118  second half: pause iff bit 1 (pin = ~x)
;   T0+181  pin high, then fetch the next bit (every path: 52 ticks)
;   T0+234  mov pc, isr ; T0+235 word 62/63 ; T0+236 next T0

        set pins, 1
idle:   pull block              ; header
        out y, 16               ; Y = n (0 = short frame); OSR empty
        jmp !y, short
        jmp gap
short:  pull block              ; v (7 bits)
        mov isr, osr
        in null, 1              ; ISR = v << 1
        mov osr, isr
        out null, 1             ; OSR = v with count 1: 7 bits until osre
gap:    set x, 31               ; >= 1024 ticks (2048 clocks, 4.3 bits) of
l1:     jmp x--, l1     [31]    ; carrier before S; gives the host time for byte 0
begin:  set x, 0                ; S is sent as a 0 after a 0 (Z)
        mov isr, ~null
        in x, 1
        jmp disp

; ---- emitter ----
emA:    mov pins, x             ; T0 (state A: pause iff x = 0)
        jmp em2         [29]    ; T0+31
.wrap_target
em2:    nop             [31]    ; T0+31
        set pins, 1     [31]    ; T0+63  end of first-half pause
        nop             [22]    ; T0+95
        mov pins, ~x    [31]    ; T0+118 second half: pause iff x = 1
        nop             [30]    ; T0+150
        set pins, 1             ; T0+181 end of second-half pause

; ---- fetch the next bit (X = the bit just sent); tick counts from T0+182 ----
fetch:  mov isr, ~null          ; 1
        in x, 1                 ; 2  ISR = 0xFFFE | bit: the state for the next bit
        jmp !osre, data         ; 3
        skip !flag 0            ; 4
        jmp parity              ; 5
        jmp !y, doE             ; 6
        mov x, ~y               ; 7
        jmp !x, idle            ; 8  Y = 0xFFFF: E was sent, the frame is done
        jmp y--, load           ; 9  (Y != 0 here: always jumps)
load:   pull block              ; 10
        mov crc, null           ; 11
        set flag, 0             ; 12
        out x, 1        [7]     ; 20
        jmp disp        [31]    ; 52
data:   out x, 1        [16]    ; 20
        jmp disp        [31]    ; 52
parity: mov x, ~crc             ; 6  bit 15 = the odd parity bit
        mov osr, ::x            ; 7  ... now in bit 0
        out x, 1                ; 8
        out null, 15            ; 9  OSR empty again
        clr flag, 0     [10]    ; 20
        jmp disp        [31]    ; 52
doE:    set x, 0        [12]    ; 19  E: a logic 0
        jmp y--, doE2           ; 20  Y: 0 -> 0xFFFF (never jumps)
doE2:   jmp disp        [31]    ; 52
disp:   mov pc, isr             ; T0+234

pad:    nop                     ; never executed: places the two states at 62, 63
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        nop
        jmp emA                 ; word 62: previous bit 0 (state A)
        set pins, 1     [31]    ; word 63: previous bit 1 (state B); wraps to em2
.wrap
