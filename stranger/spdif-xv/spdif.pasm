.program spdif
; CLKDIV = 0, IN_BASE = JMP_PIN = 8 (ui_in[0]).
; Shift right with autopush at 16. Each subframe produces two words.
.wrap_target
    wait 1 pin 0        ; start of Z, X or Y after idle or parity
    wait 0 pin 0        ; end of 3 UI high
    wait 1 pin 0        ; stalls here on the trailing partial preamble
    wait 0 pin 0        ; last falling edge before slot 4
    set y, 27           ; 28 slots including parity

slot:
    wait any edge 0 [3] ; +0  slot boundary, relative to synchronized input
    mov x, pins     [5] ; +4  first half, X bit 0 is the input
    skip !pin           ; +10 second half
    mov x, ~x           ; +11 flip first sample iff second sample is high
    in x, 1             ; +12 unequal levels give 1, equal levels give 0
    jmp y--, slot       ; +13 next wait arms at +14, before boundary at +15..17

    in null, 4          ; +14 finish second word with four high zeros
.wrap
