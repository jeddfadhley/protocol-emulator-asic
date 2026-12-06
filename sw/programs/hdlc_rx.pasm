.program hdlc_rx
.pipelined
; HDLC / PPP-style synchronous framing receiver (ISO 13239), clock + data
; (NRZ): the partner of hdlc_tx. Written after the hardware was frozen:
; firmware only (v4 skip).
;
; DATA is sampled on each rising CLK edge. The engine counts 1s in a row
; (X counts down from 5) and turns the bits into 2-bit symbols:
;   0 = a data 0, 1 = a data 1, 2 = a flag, 3 = an abort (seven 1s).
; It removes the stuff bits (a 0 after five 1s) and finds the flags
; (six 1s and a 0) itself. The sixth 1 of a flag or abort is not reported;
; the flag's first five bits (0 1 1 1 1 1) are reported as data before the
; flag symbol is known, so the host drops the 6 data bits before each
; flag. The host collects bytes and checks the FCS (sw/pemu/more/hdlc.py).
; After an abort, further 1s report nothing (an idle line).
; X: 5..1 = 1s still allowed, 0 = five 1s seen, 0xFFFF = six (a flag if a
; 0 follows), 0xFFFE = after an abort.
;
; After each rising edge the engine is waiting for the next one within 9
; ticks, so a bit may be as short as 10 ticks (CLK low for at least 2):
; CLKDIV = 0 receives up to 5 Mbit/s at 50 MHz (tested), hdlc_tx's
; 2.5 Mbit/s with room. Slower lines need no other setting.
; Timing under the v5 fetch pipeline (docs/isa.md 2.1a: a taken jump at
; CLKDIV 0 takes 2 ticks): ticks after the WAIT completes, until the next
; WAIT, at CLKDIV 0 (at CLKDIV >= 1 every path is shorter):
;   0 bit: stuff 6, data 0 8, flag 8.
;   1 bit: data 1 8, sixth 1 7, abort 8, later 1s 7.
; To fit, the data-1 path returns through `.wrap` (free), and the sixth-1
; and abort paths fall into their own copies of the WAIT and the 0-bit
; dispatch instead of jumping back.
; Pins: DATA = in_base = jmp_pin, CLK = in_base + 1.
; Config: in_right, autopush at 16. Words: 8 symbols, the oldest in bits [1:0].
    mov osr, ~null              ; all 1s, for `in osr, n`
    mov y, ~null                ; Y = 0xFFFF: X == Y after six 1s
    set x, 5
.wrap_target
sample:
    wait 1 edge 1               ; the rising clock edge
    jmp pin, one                ; 1 / 2 ticks
    jmp !x, reset               ; a 0 after five 1s: a stuff bit, dropped
    jmp x!=y, data0
    in null, 1                  ; six 1s and a 0: a flag (symbol 2)
    in osr, 1
    set x, 5
    jmp sample
data0:
    in null, 2                  ; a data 0 (symbol 0)
reset:
    set x, 5
    jmp sample
one:
    skip !xneg
    jmp neg                     ; after six 1s or an abort
    jmp !x, six                 ; the sixth 1: a flag or an abort, not data
    in osr, 1                   ; a data 1 (symbol 1)
    in null, 1
    mov x, x + y                ; X - 1
.wrap
six:
    mov x, y                    ; X = 0xFFFF
    wait 1 edge 1               ; a copy of sample:
    jmp pin, one
    jmp !x, reset
    jmp x!=y, data0
    in null, 1                  ; a flag
    in osr, 1
    set x, 5
    jmp sample
neg:
    jmp x!=y, sample            ; the eighth or a later 1: nothing
    in osr, 2                   ; the seventh 1: abort (symbol 3)
    mov x, x + y                ; X = 0xFFFE
    wait 1 edge 1               ; a copy of sample:
    jmp pin, one
    jmp !x, reset
    jmp x!=y, data0
    in null, 1                  ; a flag
    in osr, 1
    set x, 5
    jmp sample
