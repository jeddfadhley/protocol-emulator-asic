.program gray_tx
; 4-bit absolute Gray-code encoder (the sending side of sigrok's "graycode").
; Each TX FIFO word carries a binary position 0-15 in its low 4 bits; the
; program converts it to Gray code (g = b ^ (b >> 1)) with a jump table and
; drives the 4 code bits on SET_BASE..SET_BASE+3 at once (one SET, one clock).
; Each position is held for 7 + HOLD ticks (longer if the FIFO runs dry).
; Config: set_base = first code pin, set_count = 4, out_right.
;
; The table is at words 0-31 (two words per position), the main loop at 32.
; The engine starts at PC 0: entry 0 drives code 0 and enters the loop.
.define HOLD 13

table:
    set pins, 0   [HOLD]   ; 0  -> 0000
    jmp main
    set pins, 1   [HOLD]   ; 1  -> 0001
    jmp main
    set pins, 3   [HOLD]   ; 2  -> 0011
    jmp main
    set pins, 2   [HOLD]   ; 3  -> 0010
    jmp main
    set pins, 6   [HOLD]   ; 4  -> 0110
    jmp main
    set pins, 7   [HOLD]   ; 5  -> 0111
    jmp main
    set pins, 5   [HOLD]   ; 6  -> 0101
    jmp main
    set pins, 4   [HOLD]   ; 7  -> 0100
    jmp main
    set pins, 12  [HOLD]   ; 8  -> 1100
    jmp main
    set pins, 13  [HOLD]   ; 9  -> 1101
    jmp main
    set pins, 15  [HOLD]   ; 10 -> 1111
    jmp main
    set pins, 14  [HOLD]   ; 11 -> 1110
    jmp main
    set pins, 10  [HOLD]   ; 12 -> 1010
    jmp main
    set pins, 11  [HOLD]   ; 13 -> 1011
    jmp main
    set pins, 9   [HOLD]   ; 14 -> 1001
    jmp main
    set pins, 8   [HOLD]   ; 15 -> 1000
    jmp main
main:
    pull block             ; next binary position (low 4 bits, OUT_RIGHT)
    mov isr, null          ; ISR = 0
    in osr, 4              ; ISR = position
    in null, 1             ; ISR = 2 * position: its table entry
    mov pc, isr            ; jump into the table
