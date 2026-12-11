; 6-bit synchronous parallel word bus transmitter (numbers_and_state).
; CLK = side-set pin 8, D0..D5 = OUT pins 9..14 (OUT_BASE 9, OUT_COUNT 6).
; Config: OUT_RIGHT, AUTOPULL, PULL_THRESH 16.
; Host FIFO words per message: header = n (1..16), then ceil(n/2) words,
; each holding two words as bytes (low byte first), the low 6 bits of each
; byte being the word's two's complement pattern.
.program bus6
.side_set 1
.wrap_target
    pull block        side 0    ; header: number of words n
    out x, 16         side 0    ; X = n, OSR now empty (autopull refills)
    jmp x--, wloop    side 0    ; X = n - 1 (n >= 1, always falls into wloop)
wloop:
    out pins, 6       side 0    ; D5..D0 <- word (tick t)
    out null, 2       side 0    ; skip the byte's top bits (tick t+1)
    nop               side 1    ; CLK rising edge (tick t+2)
    jmp x--, wloop    side 0    ; CLK low (tick t+3); next data change t+4
    mov pins, null    side 0    ; end of record: D5..D0 <- 0
    nop               side 0
    nop               side 1    ; CLK rising edge for the 0 word
.wrap                           ; pull (side 0) brings CLK low
