.program lpc
; Engine 0, CLKDIV=0, IN_BASE=8 (LAD0), JMP_PIN=10 (LAD2).
; Shift left, autopush every 16 bits. Each read emits three words:
; ADDR[31:16] (zero for I/O), ADDR[15:0], CYCTYPE+DIR << 8 | DATA.

.wrap_target
    set x, 0                ; I/O type unless LAD2 says memory
    set y, 3                ; four nibbles in the low address word
    wait 0 gpio 0           ; START
    wait 1 gpio 0           ; released during the final START high phase
    wait 1 edge 7           ; CYCTYPE+DIR on the next LCLK rise
    jmp pin, memory
    push                    ; ISR is empty, supply the zero high word

low_word:
    wait 1 edge 7
    in pins, 4
    jmp y--, low_word

    wait 1 edge 7           ; TAR
    wait 1 edge 7           ; TAR
    wait 1 edge 7           ; ready SYNC
    in x, 8                 ; upper byte of the last word
    wait 1 edge 7
    mov y, pins             ; save DATA[3:0] until DATA[7:4] arrives
    wait 1 edge 7
    in pins, 4
    in y, 4                 ; autopush, rearm during final TAR
.wrap

memory:
    set x, 4
    wait 1 edge 7           ; high word, MS nibble first
    in pins, 4
    wait 1 edge 7
    in pins, 4
    wait 1 edge 7
    in pins, 4
    wait 1 edge 7
    in pins, 4
    jmp low_word
