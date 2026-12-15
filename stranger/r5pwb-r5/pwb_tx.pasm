; PWB transmitter, engine 0, CLKDIV 49: one tick = 50 clocks = 1 us at 50 MHz.
; DATA = pin 8 (uo_out[0]) via SET (SET_BASE 8, SET_COUNT 1). Idles low.
; Host words per frame: the byte count n (1..16), then n words, one data byte
; each in bits 7..0. PULL_THRESH 16, shift left (MSB first), no autopull.
; Tick counts (high/low) are given in the comments; each instr = 1 + delay.
.program pwb_tx
.wrap_target
frame:
    pull block              ; byte count n (DATA idles low while waiting)
    out x, 16               ; X = n; OSR now empty (count 16)
    set pins, 1 [31]        ; start pulse: 32 ...
    nop [7]                 ; ... + 8 = 40 us high
lo:
    set pins, 0 [4]         ; low phase: 5
    jmp !osre, pad          ; 1   bits left in this byte?
    jmp x--, nextbyte       ; 1   bytes left in the frame?
    jmp gap                 ;     frame done
pad:
    jmp nextbit [2]         ; 3   bit path: 5+1+3+1 = 10 us low
nextbyte:
    pull block              ; 1   byte path: 5+1+1+1+1+1 = 10 us low
    out null, 8             ; 1   drop the unused top 8 bits
nextbit:
    out y, 1                ; 1   next bit, MSB first
    set pins, 1 [8]         ; high: 9
    jmp !y, lo              ; 1   bit 0: 10 us high
    nop [8]                 ; 9
    jmp lo                  ; 1   bit 1: 20 us high
gap:                        ; after the last fall: 5+1+1+1 = 8 so far
    nop [31]
    nop [31]
    nop [31]
    nop [31]
    nop [31]                ; +160, then pull + out = 170 us low before next start
.wrap
