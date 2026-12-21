.program frame
; Header has the data length and the total byte count (tag through check).
    pull
    out y,8
    out isr,8
feed:
    out pins,8              ; reverse pass to check, pins 4..11
    set flag,0
    wait 1 flag 1
    jmp y--,feed [4]        ; leave time for check to save its new index

    in y,1                  ; underflow left Y all ones, so ISR = 2*m + 1
    mov y,isr               ; groups remaining after the current group
    wait 1 flag 4           ; check ready and forward FIFO primed
sof:
    set x,11                ; V = 2*11 + 1
    mov osr,~null
    out null,15             ; one bit before autopull
    jmp group
eof:
    set x,9                 ; V = 2*9 + 0
    mov osr,null
    jmp group
data:
    jmp !y,eof
    set x,2
    jmp x!=y,nibble
    mov osr,pins            ; check byte is in 15..8, discard any padding
nibble:
    out x,3                 ; X = L = V >> 1
group:
    wait 1 flag 3 [31]      ; scanner finished all four edges
    set flag,2 [12]
    set pins,1
pulse:
    jmp x--,pulse [1]       ; scanner samples L ones followed by a zero
    set pins,0
    mov pins,y [31]         ; bit 4 now holds polarity, 1 for falling
    out isr,1 [21]          ; c = V & 1
    in y,1
    mov pins,isr [31]       ; send c after b was consumed, retain polarity
    jmp y--,data
