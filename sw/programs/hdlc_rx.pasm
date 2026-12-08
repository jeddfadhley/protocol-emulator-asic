.program hdlc_rx
.pipelined
; HDLC / PPP-style synchronous framing receiver (ISO 13239), clock + data
; (NRZ): the partner of hdlc_tx. Written after the hardware was frozen:
; firmware only (v4 skip).
;
; DATA is sampled on each rising CLK edge. The program tracks consecutive ones
; and turns received bits into 2-bit symbols:
;   0 = a data 0, 1 = a data 1, 2 = a flag, 3 = an abort (seven 1s).
; It removes the stuff bits (a 0 after five 1s) and finds the flags
; (six 1s and a 0) itself. The sixth 1 of a flag or abort is not reported;
; the flag's first five bits (0 1 1 1 1 1) are reported as data before the
; flag symbol is known, so the host drops the 6 data bits before each
; flag. The host collects bytes and checks the FCS (sw/pemu/more/hdlc.py).
; After an abort, further 1s report nothing (an idle line).
;
; Each state represents the count of consecutive ones on the line. A rising
; edge is followed by a JMP and the symbol write when the bit produces a
; symbol. Even the longest path (returning to the zero-ones state) arms the next WAIT by E+6,
; while the clock is still low on a ten-clock bit with 50% duty.
; Pins: DATA = in_base = jmp_pin, CLK = in_base + 1.
; Config: in_right, autopush at 16. Words: 8 symbols, oldest in bits [1:0].
    set x, 1                    ; symbol for a data one
    set y, 2                    ; flag
    mov osr, ~null              ; low two bits = abort

ones_0:
    wait 1 edge 1
    jmp pin, bit1_0
    in null, 2                  ; data zero
    jmp ones_0
bit1_0:
    in x, 2                     ; data one

ones_1:
    wait 1 edge 1
    jmp pin, bit1_1
    in null, 2                  ; data zero
    jmp ones_0
bit1_1:
    in x, 2                     ; data one

ones_2:
    wait 1 edge 1
    jmp pin, bit1_2
    in null, 2                  ; data zero
    jmp ones_0
bit1_2:
    in x, 2                     ; data one

ones_3:
    wait 1 edge 1
    jmp pin, bit1_3
    in null, 2                  ; data zero
    jmp ones_0
bit1_3:
    in x, 2                     ; data one

ones_4:
    wait 1 edge 1
    jmp pin, bit1_4
    in null, 2                  ; data zero
    jmp ones_0
bit1_4:
    in x, 2                     ; data one

ones_5:
    wait 1 edge 1
    jmp pin, bit1_5
                                ; drop stuffed zero
    jmp ones_0
bit1_5:
                                ; sixth one is a delimiter bit

ones_6:
    wait 1 edge 1
    jmp pin, bit1_6
    in y, 2                     ; closing zero of a flag
    jmp ones_0
bit1_6:
    in osr, 2                   ; seventh one is an abort

ones_7:
    wait 1 edge 1
    jmp pin, bit1_7
    in null, 2                  ; zero after an abort
    jmp ones_0
bit1_7:
    jmp ones_7                  ; further ones stay idle
