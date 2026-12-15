; CAN 2.0 (classic) transmitter: bit timing, bit stuffing and CRC-15 on chip.
;
; The host sends, per frame: one word N-1 (N = number of unstuffed frame bits
; from SOF through the last data bit), then those N bits MSB-first packed in
; 16-bit words (last word padded). The engine
;   - sends every bit as one cell of B = 20 ticks (CLKDIV 4: 100 clocks,
;     500 kbit/s at 50 MHz), every path through a cell exactly 20 ticks,
;   - inserts a stuff bit after 5 equal bits (SOF through CRC sequence),
;   - feeds every data bit to the CRC unit (SHIFT.CRC_OUT, CRCPOLY 0x8B32,
;     CRC-15/CAN) and then sends the 15-bit CRC, stuffed,
;   - sends 13 recessive bits (CRC delimiter, ACK slot, ACK delimiter, EOF,
;     intermission) and waits for the next frame.
;
; Pins: OUT_BASE = SET_BASE = JMP_PIN = the CAN line (a GPIO, driven). The
; last level sent is known by the code path (states "1" and "0"); the new
; bit's level is read back from the pin with `jmp pin` one tick after it is
; driven (the synchronizer needs 2 clocks; a tick is 5).
; Y = equal bits still allowed before a stuff bit (3 after a level change).
; X = remaining bits of the current phase - 1. Flag 0 = CRC phase.

; B = 20 ticks per bit (delays below are written as numbers: 15 = B-5, etc.)

new:
    clr flag, 0
    mov crc, null
    pull block              ; N-1
    out x, 16
    jmp D1                  ; idle level is recessive (1); SOF changes it

; ---- data cell, last level 1 ------------------------------------------
D1:
    out pins, 1             ; t0
    jmp pin, D1eq           ; t1
    set y, 3                ; t2 changed to 0
    jmp x--, D1go           ; t3
    jmp PE0                 ; t4 -> PE at t5
D1go:
    jmp D0 [15]            ; t4 -> D0 at t20
D1eq:
    jmp y--, D1ok           ; t2
    jmp S1 [16]            ; t3 fifth 1: stuff cell at t20
D1ok:
    jmp x--, D1go2          ; t3
    jmp PE1                 ; t4
D1go2:
    jmp D1 [15]            ; t4

; ---- data cell, last level 0 ------------------------------------------
D0:
    out pins, 1             ; t0
    jmp pin, D0ch           ; t1
    jmp y--, D0ok           ; t2 equal
    jmp S0 [16]            ; t3 fifth 0: stuff cell
D0ok:
    jmp x--, D0go2          ; t3
    jmp PE0                 ; t4
D0go2:
    jmp D0 [15]            ; t4
D0ch:
    set y, 3                ; t2 changed to 1
    jmp x--, D0go           ; t3
    jmp PE1                 ; t4
D0go:
    jmp D1 [15]            ; t4

; ---- stuff cells (the data bit's X step was deferred to here) ---------
S1:
    set pins, 0             ; t0 stuff bit after five 1s
    set y, 3                ; t1
    jmp x--, S1go           ; t2
    jmp PE0 [1]             ; t3 -> t5
S1go:
    jmp D0 [16]            ; t3
S0:
    set pins, 1             ; t0 stuff bit after five 0s
    set y, 3                ; t1
    jmp x--, S0go           ; t2
    jmp PE1 [1]             ; t3
S0go:
    jmp D1 [16]            ; t3

; ---- phase end (entered at t5) ----------------------------------------
PE1:
    skip flag 0             ; t5 CRC already sent: go to the trailer
    jmp PE1c                ; t6
    jmp TR [12]            ; t7 -> TR at t20
PE1c:
    mov osr, crc            ; t7 CRC-15 left-justified, OSR count 0
    set x, 14               ; t8 15 bits
    set flag, 0             ; t9
    jmp D1 [9]           ; t10
PE0:
    skip flag 0             ; t5
    jmp PE0c                ; t6
    jmp TR [12]            ; t7
PE0c:
    mov osr, crc            ; t7
    set x, 14               ; t8
    set flag, 0             ; t9
    jmp D0 [9]           ; t10

; ---- trailer: 13 recessive bits (260 ticks or more), then idle --------
TR:
    set pins, 1             ; t0 CRC delimiter onwards
    set x, 8
TRL:
    jmp x--, TRL [31]       ; 9 x 32 ticks
    jmp new
